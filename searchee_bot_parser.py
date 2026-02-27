"""
Парсер Telegram каналов через @SearcheeBot (inline mode)

Ищет каналы по ключевым словам из Google Sheets через inline-запросы к @SearcheeBot,
парсит результаты и записывает обратно в таблицу.

Установка:
pip install -r requirements_searchee.txt

Настройка:
1. Получите api_id и api_hash на https://my.telegram.org
2. Создайте .env файл (см. SHEETS_SETUP.md)
3. Первый запуск потребует авторизацию Telethon (телефон + код)
"""

import asyncio
import os
import re
import logging

from dotenv import load_dotenv
load_dotenv()

import requests
import gspread
from oauth2client.service_account import ServiceAccountCredentials
from telethon import TelegramClient
from fastapi import FastAPI
from fastapi.responses import JSONResponse
import uvicorn

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Настройки из переменных окружения
API_ID = int(os.getenv('TG_API_ID', '0'))
API_HASH = os.getenv('TG_API_HASH', '')
SESSION_NAME = os.getenv('TG_SESSION_NAME', 'searchee_session')
SPREADSHEET_URL = os.getenv('SPREADSHEET_URL', '')
CREDENTIALS_FILE = os.getenv('CREDENTIALS_FILE', 'credentials.json')
FASTAPI_PORT = int(os.getenv('SEARCHEE_PORT', '5001'))

KEYWORDS_SHEET = 'Ключевые слова'
RESULTS_SHEET = 'Результаты'
SEARCH_DELAY = 2  # секунды между запросами


class SearcheeBotParser:
    def __init__(self, config: dict):
        self.spreadsheet_url = config['spreadsheet_url']
        self.credentials_file = config.get('credentials_file', 'credentials.json')
        self.api_id = config['api_id']
        self.api_hash = config['api_hash']
        self.session_name = config.get('session_name', 'searchee_session')

        self.gc = None
        self.spreadsheet = None
        self.tg_client = None

    def connect_sheets(self):
        """Подключение к Google Sheets через gspread + oauth2client"""
        logger.info("Подключаюсь к Google Sheets...")

        scope = [
            'https://spreadsheets.google.com/feeds',
            'https://www.googleapis.com/auth/drive'
        ]
        creds = ServiceAccountCredentials.from_json_keyfile_name(
            self.credentials_file, scope
        )
        self.gc = gspread.authorize(creds)
        self.spreadsheet = self.gc.open_by_url(self.spreadsheet_url)

        logger.info("Подключено к таблице: %s", self.spreadsheet.title)

    async def connect_telegram(self):
        """Подключение к Telegram через Telethon"""
        logger.info("Подключаюсь к Telegram...")

        self.tg_client = TelegramClient(
            self.session_name, self.api_id, self.api_hash
        )
        await self.tg_client.start()

        me = await self.tg_client.get_me()
        logger.info("Авторизован как: %s (id=%s)", me.first_name, me.id)

    async def search_channels(self, keyword: str) -> list[dict]:
        """
        Поиск каналов через inline-запрос к @SearcheeBot с пагинацией.
        Запрашивает все страницы результатов через offset.

        Returns:
            [{name, link, subscribers, keyword}, ...]
        """
        all_results = []
        seen_usernames = set()
        offset = ''

        while True:
            try:
                inline_results = await self.tg_client.inline_query(
                    'SearcheeBot', keyword, offset=offset
                )
            except Exception as e:
                logger.error("Ошибка inline-запроса для '%s': %s", keyword, e)
                break

            page_count = 0
            for r in inline_results:
                title = r.title or ''
                description = r.description or ''
                parsed = self._parse_result(title, description)
                if parsed is None:
                    continue
                name, username, subscribers = parsed
                if username.lower() not in seen_usernames:
                    seen_usernames.add(username.lower())
                    all_results.append({
                        'keyword': keyword,
                        'name': name,
                        'link': f'https://t.me/{username}',
                        'subscribers': subscribers,
                    })
                    page_count += 1

            next_offset = inline_results.result.next_offset if inline_results.result else None
            logger.info("'%s': страница +%d каналов (offset='%s', next='%s')",
                        keyword, page_count, offset, next_offset)

            if not next_offset:
                break

            offset = next_offset
            await asyncio.sleep(1)  # пауза между страницами

        logger.info("'%s': итого %d каналов", keyword, len(all_results))
        return all_results

    @staticmethod
    def _parse_result(title: str, description: str):
        """
        Парсинг inline-результата @SearcheeBot:
        - title: "LIS-SKINS | Магазин скинов CS2 и Dota 2"
        - description: "@lis_skins [267127 подписчиков]"

        Returns:
            (name, username, subscribers) или None
        """
        # Парсим description: "@username [12345 подписчиков]"
        match = re.match(r'^@(\w+)\s*\[(\d+)\s*подписчик', description)
        if match:
            username = match.group(1)
            subscribers = int(match.group(2))
            name = title.strip()
            return name, username, subscribers

        # Fallback: только username без подписчиков
        match = re.match(r'^@(\w+)', description)
        if match:
            username = match.group(1)
            name = title.strip()
            return name, username, 0

        return None

    @staticmethod
    def fetch_subscribers_from_page(username: str) -> int:
        """Парсинг реального числа подписчиков со страницы t.me/username"""
        url = f'https://t.me/{username}'
        try:
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
            }
            response = requests.get(url, headers=headers, timeout=10)
            if response.status_code != 200:
                return 0
            html = response.text

            match = re.search(r'"subscribers":\s*(\d+)', html, re.IGNORECASE)
            if match:
                return int(match.group(1))

            match = re.search(r'(\d[\d\s]*)\s*(?:subscribers|members)', html, re.IGNORECASE)
            if match:
                return int(match.group(1).replace(' ', ''))

            # tgme_page_extra содержит "N subscribers"
            match = re.search(r'tgme_page_extra[^>]*>([^<]*)', html)
            if match:
                sub_match = re.search(r'(\d[\d\s]*)', match.group(1))
                if sub_match:
                    return int(sub_match.group(1).replace(' ', ''))

        except Exception as e:
            logger.warning("Не удалось получить подписчиков для @%s: %s", username, e)
        return 0

    def get_keywords(self) -> list[str]:
        """Чтение ключевых слов из листа 'Ключевые слова', столбец A"""
        try:
            ws = self.spreadsheet.worksheet(KEYWORDS_SHEET)
        except gspread.WorksheetNotFound:
            logger.error("Лист '%s' не найден", KEYWORDS_SHEET)
            return []

        values = ws.col_values(1)  # столбец A
        # Пропускаем заголовок (первая строка) и пустые
        keywords = [v.strip() for v in values[1:] if v.strip()]
        logger.info("Загружено %d ключевых слов", len(keywords))
        return keywords

    def get_existing_links(self) -> set[str]:
        """Загрузка существующих ссылок из листа 'Результаты' для дедупликации"""
        try:
            ws = self.spreadsheet.worksheet(RESULTS_SHEET)
        except gspread.WorksheetNotFound:
            return set()

        links = ws.col_values(3)  # столбец C (Ссылка)
        # Пропускаем заголовок
        existing = {link.strip().lower() for link in links[1:] if link.strip()}
        logger.info("Существующих ссылок: %d", len(existing))
        return existing

    def write_results(self, results: list[dict]):
        """Запись новых (уникальных) результатов на лист 'Результаты'"""
        try:
            ws = self.spreadsheet.worksheet(RESULTS_SHEET)
        except gspread.WorksheetNotFound:
            ws = self.spreadsheet.add_worksheet(
                title=RESULTS_SHEET, rows=1000, cols=4
            )
            ws.update([['Ключевое слово', 'Название канала', 'Ссылка', 'Подписчики']], 'A1:D1')
            logger.info("Создан лист '%s'", RESULTS_SHEET)

        if not results:
            logger.info("Нет новых результатов для записи")
            return

        rows = [
            [r['keyword'], r['name'], r['link'], r['subscribers']]
            for r in results
        ]

        existing_rows = len(ws.col_values(1))
        start_row = max(existing_rows + 1, 2)  # минимум со 2-й строки
        end_row = start_row + len(rows) - 1
        cell_range = f'A{start_row}:D{end_row}'

        ws.update(rows, cell_range)
        logger.info("Записано %d новых результатов", len(rows))

    def sort_by_subscribers(self):
        """Сортировка листа 'Результаты' по столбцу D (подписчики) по убыванию"""
        try:
            ws = self.spreadsheet.worksheet(RESULTS_SHEET)
        except gspread.WorksheetNotFound:
            return

        all_data = ws.get_all_values()
        if len(all_data) <= 1:
            return

        header = all_data[0]
        data = all_data[1:]

        def sort_key(row):
            try:
                val = str(row[3]).replace(' ', '').replace(',', '')
                return int(val) if val.isdigit() else -1
            except (ValueError, IndexError):
                return -1

        data.sort(key=sort_key, reverse=True)

        ws.update([header] + data, 'A1')
        logger.info("Результаты отсортированы по подписчикам")

    async def run(self) -> dict:
        """Основной цикл: keywords -> search -> deduplicate -> write -> sort"""
        self.connect_sheets()
        await self.connect_telegram()

        keywords = self.get_keywords()
        if not keywords:
            msg = "Нет ключевых слов для поиска"
            logger.warning(msg)
            await self.tg_client.disconnect()
            return {'status': 'warning', 'message': msg}

        existing_links = self.get_existing_links()
        all_results = []

        for i, keyword in enumerate(keywords):
            logger.info("[%d/%d] Поиск: '%s'", i + 1, len(keywords), keyword)
            results = await self.search_channels(keyword)

            for r in results:
                if r['link'].strip().lower() not in existing_links:
                    all_results.append(r)
                    existing_links.add(r['link'].strip().lower())

            if i < len(keywords) - 1:
                await asyncio.sleep(SEARCH_DELAY)

        # Допарсить подписчиков для каналов с 0
        zero_subs = [r for r in all_results if r['subscribers'] == 0]
        if zero_subs:
            logger.info("Допарсиваю подписчиков для %d каналов с 0...", len(zero_subs))
            for r in zero_subs:
                username = r['link'].split('/')[-1]
                subs = self.fetch_subscribers_from_page(username)
                if subs > 0:
                    r['subscribers'] = subs
                    logger.info("  @%s: %d подписчиков", username, subs)
                await asyncio.sleep(1)

        self.write_results(all_results)
        self.sort_by_subscribers()

        await self.tg_client.disconnect()

        msg = f"Найдено {len(all_results)} новых каналов по {len(keywords)} ключевым словам"
        logger.info(msg)
        return {'status': 'success', 'message': msg, 'new_channels': len(all_results)}


# --- FastAPI ---

app = FastAPI(title="SearcheeBot Parser")


def _build_config() -> dict:
    return {
        'spreadsheet_url': SPREADSHEET_URL,
        'credentials_file': CREDENTIALS_FILE,
        'api_id': API_ID,
        'api_hash': API_HASH,
        'session_name': SESSION_NAME,
    }


@app.post('/search')
async def run_search():
    """Запуск поиска каналов (webhook для Google Sheets)"""
    try:
        parser = SearcheeBotParser(_build_config())
        result = await parser.run()
        return JSONResponse(content=result)
    except Exception as e:
        logger.exception("Ошибка при поиске")
        return JSONResponse(
            status_code=500,
            content={'status': 'error', 'message': str(e)}
        )


@app.get('/health')
async def health():
    return {'status': 'ok'}


if __name__ == '__main__':
    uvicorn.run(app, host='0.0.0.0', port=FASTAPI_PORT)
