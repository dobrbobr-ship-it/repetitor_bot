import os
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))

if not BOT_TOKEN:
    raise ValueError("Не найден BOT_TOKEN в файле .env")

if ADMIN_ID == 0:
    raise ValueError("Не указан ADMIN_ID в файле .env")