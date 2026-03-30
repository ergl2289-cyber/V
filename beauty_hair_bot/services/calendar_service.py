from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build
from datetime import datetime, timedelta
import pytz

import config

SCOPES = ["https://www.googleapis.com/auth/calendar"]

# Google Calendar color IDs
COLOR_GRAY = "8"     # Неподтверждённая запись
COLOR_GREEN = "2"    # Подтверждённая запись


def _get_service():
    creds = Credentials.from_service_account_file(config.GOOGLE_CREDENTIALS_FILE, scopes=SCOPES)
    return build("calendar", "v3", credentials=creds)


def create_event(summary: str, description: str, date_str: str,
                 time_str: str, duration_min: int,
                 color_id: str = COLOR_GRAY) -> str:
    """Create a calendar event. Returns event ID."""
    service = _get_service()
    tz = pytz.timezone(config.TIMEZONE)

    start_dt = datetime.strptime(f"{date_str} {time_str}", "%Y-%m-%d %H:%M")
    start_dt = tz.localize(start_dt)
    end_dt = start_dt + timedelta(minutes=duration_min)

    event = {
        "summary": summary,
        "description": description,
        "start": {
            "dateTime": start_dt.isoformat(),
            "timeZone": config.TIMEZONE,
        },
        "end": {
            "dateTime": end_dt.isoformat(),
            "timeZone": config.TIMEZONE,
        },
        "colorId": color_id,
    }

    result = service.events().insert(
        calendarId=config.GOOGLE_CALENDAR_ID, body=event
    ).execute()
    return result["id"]


def update_event_color(event_id: str, color_id: str):
    """Update the color of an existing event."""
    service = _get_service()
    event = service.events().get(
        calendarId=config.GOOGLE_CALENDAR_ID, eventId=event_id
    ).execute()
    event["colorId"] = color_id
    service.events().update(
        calendarId=config.GOOGLE_CALENDAR_ID, eventId=event_id, body=event
    ).execute()


def delete_event(event_id: str):
    """Delete a calendar event."""
    service = _get_service()
    try:
        service.events().delete(
            calendarId=config.GOOGLE_CALENDAR_ID, eventId=event_id
        ).execute()
    except Exception:
        pass  # Event may already be deleted


def get_events_for_date(date_str: str) -> list[dict]:
    """Get all events for a given date."""
    service = _get_service()
    tz = pytz.timezone(config.TIMEZONE)

    start_of_day = datetime.strptime(date_str, "%Y-%m-%d")
    start_of_day = tz.localize(start_of_day)
    end_of_day = start_of_day + timedelta(days=1)

    result = service.events().list(
        calendarId=config.GOOGLE_CALENDAR_ID,
        timeMin=start_of_day.isoformat(),
        timeMax=end_of_day.isoformat(),
        singleEvents=True,
        orderBy="startTime",
    ).execute()

    return result.get("items", [])


def get_busy_slots(date_str: str) -> list[tuple[str, str]]:
    """Get list of (start_time, end_time) for busy slots on a date."""
    events = get_events_for_date(date_str)
    busy = []
    for event in events:
        start = event.get("start", {}).get("dateTime", "")
        end = event.get("end", {}).get("dateTime", "")
        if start and end:
            start_time = datetime.fromisoformat(start).strftime("%H:%M")
            end_time = datetime.fromisoformat(end).strftime("%H:%M")
            busy.append((start_time, end_time))
    return busy
