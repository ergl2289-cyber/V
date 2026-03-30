import os, sys
sys.stdout.reconfigure(encoding='utf-8')
from dotenv import load_dotenv
load_dotenv()

CALENDAR_ID = os.getenv("GOOGLE_CALENDAR_ID")
CREDS_FILE = os.getenv("GOOGLE_CREDENTIALS_FILE", "credentials.json")

print(f"Calendar ID: {CALENDAR_ID}")
print(f"Creds file: {CREDS_FILE}")

from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build

creds = Credentials.from_service_account_file(
    CREDS_FILE, scopes=["https://www.googleapis.com/auth/calendar"]
)
print(f"Service account: {creds.service_account_email}")
service = build("calendar", "v3", credentials=creds)

print("\nCalendars available to this service account:")
cal_list = service.calendarList().list().execute()
items = cal_list.get("items", [])
if not items:
    print("  NONE - service account has no calendars shared with it!")
for cal in items:
    print(f"  OK: {cal.get('summary')} --- ID: {cal.get('id')}")

print(f"\nTesting write access to calendar from .env ...")
try:
    from datetime import datetime, timedelta
    import pytz
    tz = pytz.timezone("Europe/Moscow")
    now = datetime.now(tz)
    event = {
        "summary": "TEST DELETE ME",
        "start": {"dateTime": now.isoformat(), "timeZone": "Europe/Moscow"},
        "end": {"dateTime": (now + timedelta(minutes=30)).isoformat(), "timeZone": "Europe/Moscow"},
    }
    r = service.events().insert(calendarId=CALENDAR_ID, body=event).execute()
    print(f"  SUCCESS! Event created: {r['id']}")
    service.events().delete(calendarId=CALENDAR_ID, eventId=r['id']).execute()
    print("  Test event deleted. Calendar works!")
except Exception as e:
    print(f"  FAILED: {e}")
