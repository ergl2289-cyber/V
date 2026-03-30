import os
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
MAIN_ADMIN_ID = int(os.getenv("MAIN_ADMIN_ID", "0"))
GOOGLE_CREDENTIALS_FILE = os.getenv("GOOGLE_CREDENTIALS_FILE", "credentials.json")
GOOGLE_CALENDAR_ID = os.getenv("GOOGLE_CALENDAR_ID", "primary")
GOOGLE_SHEET_NAME = os.getenv("GOOGLE_SHEET_NAME", "BeautyHairBot")
GOOGLE_SHEET_ID = os.getenv("GOOGLE_SHEET_ID", "")
PRIVACY_POLICY_URL = os.getenv("PRIVACY_POLICY_URL", "")
TIMEZONE = os.getenv("TIMEZONE", "Europe/Moscow")

# Данные салона
SALON_NAME = "Beauty Hair"
SALON_ADDRESS = "г. Сочи, Измайловская ул., 2/7А"
SALON_PHONE = "+7 (988) 14-17-72"
SALON_CONTACT_NAME = "Дарья"
SALON_WHATSAPP = "https://wa.me/79881417772"

# Режим работы (по умолчанию)
WORK_START_HOUR = 10
WORK_END_HOUR = 18

# Мастера: {id: {name, services}}
# services = None означает все услуги
MASTERS = {
    "anna": {"name": "Анна", "services": None},
    "maria": {"name": "Мария", "services": None},
    "kristina": {"name": "Кристина", "services": ["coloring", "keratin"]},
}

# Услуги: {id: {name, price, duration_min}}
SERVICES = {
    "mens_haircut": {"name": "Мужская стрижка", "price": 1000, "duration": 45},
    "womens_haircut": {"name": "Женская стрижка", "price": 1500, "duration": 60},
    "coloring": {"name": "Покраска волос", "price": 3500, "duration": 120},
    "keratin": {"name": "Кератиновое выпрямление", "price": 5000, "duration": 150},
    "perm": {"name": "Химическая завивка", "price": 4000, "duration": 120},
    "styling": {"name": "Укладка", "price": 1200, "duration": 40},
}

# Предустановленные праздники (месяц, день)
HOLIDAYS = {
    (1, 1): "Новогодние каникулы! С Новым годом!",
    (1, 2): "Новогодние каникулы! С Новым годом!",
    (1, 3): "Новогодние каникулы! С Новым годом!",
    (1, 4): "Новогодние каникулы! С Новым годом!",
    (1, 5): "Новогодние каникулы! С Новым годом!",
    (1, 6): "Новогодние каникулы! С Новым годом!",
    (1, 7): "Новогодние каникулы! С Новым годом!",
    (1, 8): "Новогодние каникулы! С Новым годом!",
    (12, 31): "Новогодние каникулы! С наступающим Новым годом!",
    (2, 23): "23 февраля — День защитника Отечества. С праздником!",
    (3, 8): "8 Марта — Международный женский день. Поздравляем!",
    (5, 1): "1 Мая — Праздник Весны и Труда!",
    (5, 9): "9 Мая — День Победы! С праздником!",
}
