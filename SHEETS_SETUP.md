# Настройка Google Sheets API для парсера Telegram

## 📋 Шаг 1: Создание проекта в Google Cloud

1. Перейдите на [Google Cloud Console](https://console.cloud.google.com/)
2. Создайте новый проект или выберите существующий
3. Нажмите "Select a project" → "New Project"
4. Введите название (например, "Telegram Sheets Parser")
5. Нажмите "Create"

## 🔌 Шаг 2: Включение Google Sheets API

1. В меню слева выберите **APIs & Services** → **Library**
2. Найдите **"Google Sheets API"**
3. Нажмите на него и кликните **"Enable"**
4. Также найдите и включите **"Google Drive API"**

## 🔑 Шаг 3: Создание Service Account

1. Перейдите в **APIs & Services** → **Credentials**
2. Нажмите **"+ Create Credentials"** → **"Service Account"**
3. Заполните форму:
   - Service account name: `telegram-parser`
   - Service account ID: (заполнится автоматически)
   - Description: `Парсер подписчиков Telegram`
4. Нажмите **"Create and Continue"**
5. В разделе "Grant this service account access to project" нажмите **"Continue"** (роли не нужны)
6. В разделе "Grant users access to this service account" нажмите **"Done"**

## 📥 Шаг 4: Скачивание ключа

1. На странице **Credentials** найдите созданный Service Account
2. Кликните на него (на email вида `telegram-parser@...`)
3. Перейдите на вкладку **"Keys"**
4. Нажмите **"Add Key"** → **"Create new key"**
5. Выберите формат **JSON**
6. Нажмите **"Create"** - файл скачается автоматически
7. **Переименуйте** скачанный файл в `credentials.json`
8. **Переместите** `credentials.json` в папку с проектом `/Users/abc/Desktop/tg-bot/`

## 📊 Шаг 5: Предоставление доступа к таблице

1. Откройте скачанный `credentials.json`
2. Найдите строку `"client_email"`, например:
   ```
   "client_email": "telegram-parser@project-123456.iam.gserviceaccount.com"
   ```
3. **Скопируйте** этот email
4. Откройте вашу Google Sheets таблицу
5. Нажмите **"Share"** (Поделиться)
6. **Вставьте** скопированный email
7. Убедитесь что выбрано **"Editor"** (Редактор)
8. **Снимите галочку** "Notify people" (не нужно отправлять уведомление)
9. Нажмите **"Share"**

## 🚀 Шаг 6: Установка зависимостей

```bash
cd /Users/abc/Desktop/tg-bot
pip install -r requirements_sheets.txt
```

Или через venv:
```bash
source .venv/bin/activate
pip install -r requirements_sheets.txt
```

## ▶️ Шаг 7: Запуск скрипта

```bash
python telegram_sheets_parser.py
```

## 📁 Структура файлов

```
/Users/abc/Desktop/tg-bot/
├── telegram_sheets_parser.py       # Парсер подписчиков каналов
├── searchee_bot_parser.py          # Поиск каналов через @SearcheeBot
├── google_sheets_telegram_parser.gs # Apps Script (парсер подписчиков)
├── searchee_bot_parser.gs          # Apps Script (поиск каналов)
├── requirements_sheets.txt          # Зависимости (парсер подписчиков)
├── requirements_searchee.txt        # Зависимости (поиск каналов)
├── credentials.json                 # Ключ Google API (не коммитить!)
└── SHEETS_SETUP.md                 # Эта инструкция
```

---

## 🔍 Настройка SearcheeBot парсера

Парсер ищет Telegram каналы через inline-бота @SearcheeBot по ключевым словам из Google Sheets.

### Шаг 1: Получение Telegram API credentials

1. Перейдите на [my.telegram.org](https://my.telegram.org)
2. Войдите под своим номером телефона
3. Перейдите в **"API development tools"**
4. Создайте приложение и скопируйте **api_id** и **api_hash**

### Шаг 2: Создание `.env` файла

Создайте файл `.env` в папке проекта:

```
TG_API_ID=12345678
TG_API_HASH=your_api_hash_here
SPREADSHEET_URL=https://docs.google.com/spreadsheets/d/YOUR_SPREADSHEET_ID/edit
CREDENTIALS_FILE=credentials.json
TG_SESSION_NAME=searchee_session
SEARCHEE_PORT=5001
```

### Шаг 3: Подготовка Google Sheets

1. В вашей таблице создайте лист **"Ключевые слова"** со столбцом A (ключевые слова)
2. Лист **"Результаты"** создастся автоматически при первом запуске

Структура листа **"Результаты"**:
| A (Ключевое слово) | B (Название канала) | C (Ссылка) | D (Подписчики) |

### Шаг 4: Установка зависимостей

```bash
pip install -r requirements_searchee.txt
```

### Шаг 5: Первый запуск (авторизация Telethon)

```bash
python searchee_bot_parser.py
```

При первом запуске Telethon попросит ввести номер телефона и код подтверждения. После авторизации создастся файл `searchee_session.session` (не коммитить!).

### Шаг 6: Установка Apps Script

1. Откройте таблицу → Расширения → Apps Script
2. Вставьте код из `searchee_bot_parser.gs`
3. Замените `SEARCHEE_WEBHOOK_URL` на адрес вашего сервера
4. Сохраните и обновите таблицу
5. В меню появится **"🔍 Поиск каналов"**

### Использование

- Сервер слушает на порту 5001 (по умолчанию)
- POST `/search` — запуск поиска
- GET `/health` — проверка доступности
- Из Google Sheets: меню **"🔍 Поиск каналов"** → **"🚀 Запустить поиск"**

---

## ⚠️ Важно!

- **НЕ коммитьте** `credentials.json` в Git!
- Добавьте в `.gitignore`:
  ```
  credentials.json
  ```

## 🎯 Использование

Скрипт автоматически:
1. ✅ Подключается к таблице
2. 🔄 Парсит подписчиков из столбца B
3. 💾 Записывает результаты в столбец C
4. 🔽 Сортирует по убыванию подписчиков

## 🐛 Решение проблем

### Ошибка: "Insufficient Permission"
→ Убедитесь, что дали доступ Service Account к таблице (Шаг 5)

### Ошибка: "File credentials.json not found"
→ Проверьте путь к файлу credentials.json

### Ошибка: "API has not been used"
→ Убедитесь что включили Google Sheets API и Google Drive API (Шаг 2)

## 📞 Контакты

При проблемах проверьте:
- Правильность URL таблицы
- Доступ Service Account к таблице
- Включены ли API в Google Cloud Console
