from datetime import datetime, timedelta, date
import pytz

import config
from services import sheets_service, calendar_service


def get_holiday_message(check_date: date) -> str | None:
    """Returns holiday greeting if the date is a holiday, else None."""
    key = (check_date.month, check_date.day)
    return config.HOLIDAYS.get(key)


def is_day_available(date_str: str) -> tuple[bool, str]:
    """Check if a day is available for booking.
    Returns (is_available, reason_if_not).
    """
    check_date = datetime.strptime(date_str, "%Y-%m-%d").date()

    # Check holidays
    holiday_msg = get_holiday_message(check_date)
    if holiday_msg:
        return False, holiday_msg

    # Check admin-closed days
    closed, reason = sheets_service.is_day_closed(date_str)
    if closed:
        return False, f"{check_date.strftime('%d.%m')} — {reason}"

    # Check if date is in the past
    tz = pytz.timezone(config.TIMEZONE)
    now = datetime.now(tz)
    if check_date < now.date():
        return False, "Эта дата уже прошла"

    return True, ""


def get_available_dates(days_ahead: int = 14) -> list[dict]:
    """Get list of dates for the next N days with availability info.

    Fetches all schedule changes in ONE Sheets call, then checks each date
    in memory — avoids 14 separate API round-trips.
    """
    tz = pytz.timezone(config.TIMEZONE)
    today = datetime.now(tz).date()

    # Single Sheets call to get all closed/modified days
    try:
        all_changes = sheets_service.get_all_schedule_changes()
    except Exception:
        all_changes = []

    closed_dates: set[str] = set()
    closed_reasons: dict[str, str] = {}
    for ch in all_changes:
        if ch.get("type") == "closed":
            closed_dates.add(ch["date"])
            closed_reasons[ch["date"]] = ch.get("reason", "Выходной")

    dates = []
    for i in range(days_ahead):
        d = today + timedelta(days=i)
        date_str = d.strftime("%Y-%m-%d")

        # Check holiday
        holiday_msg = get_holiday_message(d)
        if holiday_msg:
            available, reason = False, holiday_msg
        elif date_str in closed_dates:
            available, reason = False, closed_reasons[date_str]
        else:
            available, reason = True, ""

        dates.append({
            "date": date_str,
            "display": d.strftime("%d.%m (%a)"),
            "weekday": d.strftime("%a"),
            "available": available,
            "reason": reason,
        })

    return dates


def get_available_slots(date_str: str, duration_min: int,
                        master_id: str | None = None) -> list[str]:
    """Get available time slots for a given date and service duration."""
    available, _ = is_day_available(date_str)
    if not available:
        return []

    work_start, work_end = sheets_service.get_work_hours(date_str)
    busy_slots = list(calendar_service.get_busy_slots(date_str))

    # Add master's own blocked slots as 30-min busy periods
    if master_id:
        try:
            blocked_times = sheets_service.get_blocked_times_for_master(master_id, date_str)
            for bt in blocked_times:
                parts = bt.split(":")
                bt_min = int(parts[0]) * 60 + int(parts[1])
                be_min = bt_min + 30
                busy_slots.append((bt, f"{be_min // 60:02d}:{be_min % 60:02d}"))
        except Exception:
            pass

    # Check if today — filter past times
    tz = pytz.timezone(config.TIMEZONE)
    now = datetime.now(tz)
    check_date = datetime.strptime(date_str, "%Y-%m-%d").date()
    is_today = check_date == now.date()

    slots = []
    current = work_start * 60  # minutes from midnight

    while current + duration_min <= work_end * 60:
        slot_start = f"{current // 60:02d}:{current % 60:02d}"
        slot_end_min = current + duration_min
        slot_end = f"{slot_end_min // 60:02d}:{slot_end_min % 60:02d}"

        # Skip past times if today
        if is_today:
            slot_hour = current // 60
            slot_minute = current % 60
            if slot_hour < now.hour or (slot_hour == now.hour and slot_minute <= now.minute):
                current += 30
                continue

        # Check conflicts with existing bookings
        conflict = False
        for busy_start, busy_end in busy_slots:
            # Convert to minutes for comparison
            bs_min = int(busy_start.split(":")[0]) * 60 + int(busy_start.split(":")[1])
            be_min = int(busy_end.split(":")[0]) * 60 + int(busy_end.split(":")[1])

            if current < be_min and slot_end_min > bs_min:
                conflict = True
                break

        if not conflict:
            slots.append(slot_start)

        current += 30  # Step by 30 minutes

    return slots


def get_masters_for_service(service_id: str) -> list[dict]:
    """Get masters who can perform a given service.

    Reads active masters from Google Sheets. Falls back to config.MASTERS
    only if the sheet has no active masters.
    """
    return sheets_service.get_active_masters_for_booking(service_id)
