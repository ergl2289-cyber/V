# Инструкция по настройке бота Beauty Hair

## 1. Установка зависимостей

```bash
cd beauty_hair_bot
pip install -r requirements.txt
```

## 2. Настройка Google Cloud

### 2.1 Создание проекта
1. Перейдите на https://console.cloud.google.com/
2. Создайте новый проект (например, "BeautyHairBot")
3. Выберите этот проект

### 2.2 Включение API
1. Перейдите в **APIs & Services → Library**
2. Найдите и включите:
   - **Google Calendar API**
   - **Google Sheets API**
   - **Google Drive API**

### 2.3 Создание Service Account
1. Перейдите в **APIs & Services → Credentials**
2. Нажмите **Create Credentials → Service Account**
3. Введите имя (например, "beauty-hair-bot")
4. Нажмите **Create and Continue** → **Done**
5. Нажмите на созданный аккаунт
6. Вкладка **Keys → Add Key → Create new key → JSON**
7. Скачанный файл переименуйте в `credentials.json`
8. Положите его в папку `beauty_hair_bot/`

### 2.4 Настройка Google Calendar
1. Откройте Google Calendar (calendar.google.com)
2. Настройки → Настройки календаря
3. В разделе «Интеграция» скопируйте **Идентификатор календаря**
4. Впишите его в `.env` как `GOOGLE_CALENDAR_ID`
5. В разделе «Общий доступ» добавьте email service account
   (из файла credentials.json, поле "client_email")
   с правами **Внесение изменений в мероприятия**

### 2.5 Настройка Google Sheets
- Таблица создастся автоматически при первом запуске бота
- Service account email нужно добавить как редактора
  (или таблица создастся под его аккаунтом)

## 3. Настройка Telegram бота

Если нужен новый токен:
1. Откройте @BotFather в Telegram
2. Отправьте `/newbot`
3. Следуйте инструкциям
4. Скопируйте токен в `.env` как `BOT_TOKEN`

## 4. Политика конфиденциальности

1. Создайте Google Doc
2. Вставьте текст из файла `privacy_policy_template.txt`
3. Замените [ДАННЫЕ] на актуальные
4. Откройте доступ: **Файл → Поделиться → Все, у кого есть ссылка → Читатель**
5. Скопируйте ссылку в `.env` как `PRIVACY_POLICY_URL`

## 5. Файл .env

Заполните все поля в файле `.env`:

```
BOT_TOKEN=ваш_токен_бота
ADMIN_PASSWORD=ваш_пароль_админа
GOOGLE_CREDENTIALS_FILE=credentials.json
GOOGLE_CALENDAR_ID=id_вашего_календаря
GOOGLE_SHEET_NAME=BeautyHairBot
PRIVACY_POLICY_URL=ссылка_на_google_doc
TIMEZONE=Europe/Moscow
```

## 6. Запуск

```bash
python bot.py
```

## 7. Использование

### Для клиентов:
- Отправьте `/start` боту
- Дайте согласие на обработку данных
- Выберите услугу, мастера, дату и время
- Подтвердите запись

### Для администратора:
- Отправьте `/admin`
- Введите пароль (по умолчанию: `beauty2024`)
- Подтверждайте/отклоняйте записи
- Управляйте расписанием и клиентами
