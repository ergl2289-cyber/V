import gspread
from google.oauth2.service_account import Credentials
from datetime import datetime
import pytz

import config

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]


def _get_client():
    creds = Credentials.from_service_account_file(config.GOOGLE_CREDENTIALS_FILE, scopes=SCOPES)
    return gspread.authorize(creds)


def _get_spreadsheet():
    client = _get_client()
    try:
        if config.GOOGLE_SHEET_ID:
            sh = client.open_by_key(config.GOOGLE_SHEET_ID)
        else:
            sh = client.open(config.GOOGLE_SHEET_NAME)
    except gspread.SpreadsheetNotFound:
        raise RuntimeError(
            f"Таблица не найдена. Убедитесь что вы дали доступ "
            f"service account: desktop-bot-hair@bot-hair-490708.iam.gserviceaccount.com"
        )
    _ensure_sheets(sh)
    return sh


_sheets_checked: set[str] = set()


def _ensure_sheets(sh):
    """Create missing sheets with headers if they don't exist yet."""
    required = {"Clients", "Bookings", "Schedule_Changes", "Settings", "Masters_Auth", "Master_Blocks"}
    if required.issubset(_sheets_checked):
        return

    existing = [ws.title for ws in sh.worksheets()]
    _sheets_checked.update(existing)

    if "Clients" not in existing:
        if sh.sheet1.title == "Sheet1" or sh.sheet1.title == "Лист1":
            sh.sheet1.update_title("Clients")
            sh.sheet1.update("A1:G1", [["user_id", "username", "full_name", "phone", "is_trusted", "consent_date", "consent_version"]])
        else:
            ws = sh.add_worksheet("Clients", rows=1000, cols=7)
            ws.update("A1:G1", [["user_id", "username", "full_name", "phone", "is_trusted", "consent_date", "consent_version"]])

    if "Bookings" not in existing:
        ws2 = sh.add_worksheet("Bookings", rows=1000, cols=12)
        ws2.update("A1:L1", [["id", "user_id", "master_id", "master_name", "service_id", "service_name", "date", "time", "price", "status", "gcal_event_id", "created_at"]])

    if "Schedule_Changes" not in existing:
        ws3 = sh.add_worksheet("Schedule_Changes", rows=500, cols=6)
        ws3.update("A1:F1", [["date", "type", "reason", "new_start", "new_end", "created_by"]])

    if "Settings" not in existing:
        ws4 = sh.add_worksheet("Settings", rows=100, cols=2)
        ws4.update("A1:B4", [
            ["key", "value"],
            ["work_start", "10:00"],
            ["work_end", "18:00"],
            ["privacy_policy_version", "1.0"],
        ])

    if "Masters_Auth" not in existing:
        ws5 = sh.add_worksheet("Masters_Auth", rows=100, cols=8)
        ws5.update("A1:H1", [["user_id", "master_id", "tg_username", "tg_name", "status", "registered_at", "display_name", "services"]])

    if "Master_Blocks" not in existing:
        ws6 = sh.add_worksheet("Master_Blocks", rows=1000, cols=5)
        ws6.update("A1:E1", [["id", "master_id", "date", "time", "created_at"]])




def _now():
    return datetime.now(pytz.timezone(config.TIMEZONE))


# ============ CLIENTS ============

def get_client(user_id: int) -> dict | None:
    sh = _get_spreadsheet()
    ws = sh.worksheet("Clients")
    records = ws.get_all_records()
    for r in records:
        if str(r.get("user_id")) == str(user_id):
            return r
    return None


def save_consent(user_id: int, username: str):
    sh = _get_spreadsheet()
    ws = sh.worksheet("Clients")
    existing = get_client(user_id)
    if existing:
        # Update consent date
        records = ws.get_all_records()
        for i, r in enumerate(records):
            if str(r.get("user_id")) == str(user_id):
                ws.update_cell(i + 2, 6, _now().isoformat())
                ws.update_cell(i + 2, 7, "1.0")
                break
    else:
        ws.append_row([
            str(user_id), username or "", "", "", "FALSE",
            _now().isoformat(), "1.0"
        ])


def has_consent(user_id: int) -> bool:
    client = get_client(user_id)
    if not client:
        return False
    return bool(client.get("consent_date"))


def update_client_info(user_id: int, full_name: str, phone: str):
    sh = _get_spreadsheet()
    ws = sh.worksheet("Clients")
    records = ws.get_all_records()
    for i, r in enumerate(records):
        if str(r.get("user_id")) == str(user_id):
            ws.update_cell(i + 2, 3, full_name)
            ws.update_cell(i + 2, 4, phone)
            break


def is_trusted(user_id: int) -> bool:
    client = get_client(user_id)
    if not client:
        return False
    return str(client.get("is_trusted", "")).upper() == "TRUE"


def set_trusted(user_id: int, trusted: bool):
    sh = _get_spreadsheet()
    ws = sh.worksheet("Clients")
    records = ws.get_all_records()
    for i, r in enumerate(records):
        if str(r.get("user_id")) == str(user_id):
            ws.update_cell(i + 2, 5, "TRUE" if trusted else "FALSE")
            break


def get_trusted_clients() -> list[dict]:
    sh = _get_spreadsheet()
    ws = sh.worksheet("Clients")
    records = ws.get_all_records()
    return [r for r in records if str(r.get("is_trusted", "")).upper() == "TRUE"]


def get_all_clients() -> list[dict]:
    sh = _get_spreadsheet()
    ws = sh.worksheet("Clients")
    return ws.get_all_records()


# ============ BOOKINGS ============

def create_booking(user_id: int, master_id: str, master_name: str,
                   service_id: str, service_name: str, date: str,
                   time: str, price: int, status: str,
                   gcal_event_id: str = "") -> str:
    sh = _get_spreadsheet()
    ws = sh.worksheet("Bookings")
    records = ws.get_all_records()
    booking_id = str(len(records) + 1)
    ws.append_row([
        booking_id, str(user_id), master_id, master_name,
        service_id, service_name, date, time, str(price),
        status, gcal_event_id, _now().isoformat()
    ])
    return booking_id


def get_booking(booking_id: str) -> dict | None:
    sh = _get_spreadsheet()
    ws = sh.worksheet("Bookings")
    records = ws.get_all_records()
    for r in records:
        if str(r.get("id")) == str(booking_id):
            return r
    return None


def update_booking_status(booking_id: str, status: str):
    sh = _get_spreadsheet()
    ws = sh.worksheet("Bookings")
    records = ws.get_all_records()
    for i, r in enumerate(records):
        if str(r.get("id")) == str(booking_id):
            ws.update_cell(i + 2, 10, status)
            break


def update_booking_event_id(booking_id: str, event_id: str):
    sh = _get_spreadsheet()
    ws = sh.worksheet("Bookings")
    records = ws.get_all_records()
    for i, r in enumerate(records):
        if str(r.get("id")) == str(booking_id):
            ws.update_cell(i + 2, 11, event_id)
            break


def get_pending_bookings() -> list[dict]:
    sh = _get_spreadsheet()
    ws = sh.worksheet("Bookings")
    records = ws.get_all_records()
    return [r for r in records if r.get("status") == "pending"]


def get_user_bookings(user_id: int) -> list[dict]:
    sh = _get_spreadsheet()
    ws = sh.worksheet("Bookings")
    records = ws.get_all_records()
    today = _now().strftime("%Y-%m-%d")
    return [
        r for r in records
        if str(r.get("user_id")) == str(user_id)
        and r.get("date", "") >= today
        and r.get("status") in ("pending", "confirmed")
    ]


def get_bookings_for_date(date_str: str) -> list[dict]:
    sh = _get_spreadsheet()
    ws = sh.worksheet("Bookings")
    records = ws.get_all_records()
    return [
        r for r in records
        if r.get("date") == date_str
        and r.get("status") in ("pending", "confirmed")
    ]


def get_confirmed_upcoming_bookings() -> list[dict]:
    sh = _get_spreadsheet()
    ws = sh.worksheet("Bookings")
    records = ws.get_all_records()
    today = _now().strftime("%Y-%m-%d")
    return [
        r for r in records
        if r.get("status") == "confirmed"
        and r.get("date", "") >= today
    ]


# ============ SCHEDULE CHANGES ============

def close_day(date_str: str, reason: str, closed_by: str = "admin"):
    sh = _get_spreadsheet()
    ws = sh.worksheet("Schedule_Changes")
    ws.append_row([date_str, "closed", reason, "", "", closed_by])


def open_day(date_str: str):
    sh = _get_spreadsheet()
    ws = sh.worksheet("Schedule_Changes")
    records = ws.get_all_records()
    rows_to_delete = []
    for i, r in enumerate(records):
        if r.get("date") == date_str and r.get("type") == "closed":
            rows_to_delete.append(i + 2)
    for row in sorted(rows_to_delete, reverse=True):
        ws.delete_rows(row)


def change_hours(date_str: str, new_start: str, new_end: str):
    sh = _get_spreadsheet()
    ws = sh.worksheet("Schedule_Changes")
    # Remove existing hours change for this date
    records = ws.get_all_records()
    rows_to_delete = []
    for i, r in enumerate(records):
        if r.get("date") == date_str and r.get("type") == "hours_changed":
            rows_to_delete.append(i + 2)
    for row in sorted(rows_to_delete, reverse=True):
        ws.delete_rows(row)
    ws.append_row([date_str, "hours_changed", "", new_start, new_end, "admin"])


def get_schedule_change(date_str: str) -> dict | None:
    sh = _get_spreadsheet()
    ws = sh.worksheet("Schedule_Changes")
    records = ws.get_all_records()
    for r in reversed(records):
        if r.get("date") == date_str:
            return r
    return None


def is_day_closed(date_str: str) -> tuple[bool, str]:
    change = get_schedule_change(date_str)
    if change and change.get("type") == "closed":
        return True, change.get("reason", "Выходной")
    return False, ""


def get_work_hours(date_str: str) -> tuple[int, int]:
    change = get_schedule_change(date_str)
    if change and change.get("type") == "hours_changed":
        start = int(change["new_start"].split(":")[0])
        end = int(change["new_end"].split(":")[0])
        return start, end
    return config.WORK_START_HOUR, config.WORK_END_HOUR


def get_all_schedule_changes() -> list[dict]:
    sh = _get_spreadsheet()
    ws = sh.worksheet("Schedule_Changes")
    records = ws.get_all_records()
    today = _now().strftime("%Y-%m-%d")
    return [r for r in records if r.get("date", "") >= today]


# ============ MASTERS AUTH ============

def get_master_auth(user_id: int) -> dict | None:
    sh = _get_spreadsheet()
    ws = sh.worksheet("Masters_Auth")
    records = ws.get_all_records()
    for r in records:
        if str(r.get("user_id")) == str(user_id):
            return r
    return None


def get_all_masters_auth() -> list[dict]:
    sh = _get_spreadsheet()
    ws = sh.worksheet("Masters_Auth")
    return ws.get_all_records()


def create_master_request(user_id: int, master_id: str, tg_username: str, tg_name: str,
                          display_name: str = "", services: str = "all"):
    sh = _get_spreadsheet()
    ws = sh.worksheet("Masters_Auth")
    ws.append_row([
        str(user_id), master_id, tg_username, tg_name,
        "pending", _now().isoformat(), display_name or tg_name, services
    ])


def admin_add_master(display_name: str, services: str = "all") -> str:
    """Admin adds a master directly without a linked Telegram account."""
    import time as _time
    master_id = f"adm_{int(_time.time())}"
    sh = _get_spreadsheet()
    ws = sh.worksheet("Masters_Auth")
    ws.append_row(["0", master_id, "", display_name, "active", _now().isoformat(), display_name, services])
    return master_id


def get_display_name_for_master(master_id: str) -> str:
    """Returns display name for a master (from sheet or config fallback)."""
    for m in get_all_masters_auth():
        if m.get("master_id") == master_id:
            return m.get("display_name") or m.get("tg_name") or master_id
    return config.MASTERS.get(master_id, {}).get("name", master_id)


def get_active_masters_for_booking(service_id: str = None) -> list[dict]:
    """Returns active masters filtered by service_id (or all if service_id is None).

    Merges masters from Google Sheets (Masters_Auth) with config.MASTERS.
    Sheet masters take priority; config masters fill in any gaps.
    """
    active = get_active_masters()
    result = []
    seen_ids = set()

    # 1) Masters from sheet
    for m in active:
        mid = m.get("master_id", "")
        name = m.get("display_name") or m.get("tg_name") or mid
        services_str = str(m.get("services", "")).strip()

        if service_id and services_str and services_str.lower() != "all":
            allowed = {s.strip() for s in services_str.split(",")}
            if service_id not in allowed:
                continue

        if mid and mid not in seen_ids:
            result.append({"id": mid, "name": name})
            seen_ids.add(mid)

    # 2) Always merge config.MASTERS (skip if already in sheet)
    for mid, mdata in config.MASTERS.items():
        if mid in seen_ids:
            continue
        if service_id is None or mdata["services"] is None or service_id in mdata["services"]:
            result.append({"id": mid, "name": mdata["name"]})
            seen_ids.add(mid)

    return result


def _update_master_status(user_id: int, status: str):
    sh = _get_spreadsheet()
    ws = sh.worksheet("Masters_Auth")
    records = ws.get_all_records()
    for i, r in enumerate(records):
        if str(r.get("user_id")) == str(user_id):
            ws.update_cell(i + 2, 5, status)
            break


def approve_master(user_id: int):
    _update_master_status(user_id, "active")


def reject_master(user_id: int):
    sh = _get_spreadsheet()
    ws = sh.worksheet("Masters_Auth")
    records = ws.get_all_records()
    for i, r in enumerate(records):
        if str(r.get("user_id")) == str(user_id):
            ws.delete_rows(i + 2)
            break


def deactivate_master(user_id: int):
    _update_master_status(user_id, "inactive")


def activate_master(user_id: int):
    _update_master_status(user_id, "active")


def get_pending_master_requests() -> list[dict]:
    return [r for r in get_all_masters_auth() if r.get("status") == "pending"]


def get_active_masters() -> list[dict]:
    return [r for r in get_all_masters_auth() if r.get("status") == "active"]


def get_telegram_id_for_master(master_id: str) -> int | None:
    for m in get_active_masters():
        if m.get("master_id") == master_id:
            try:
                return int(m["user_id"])
            except (ValueError, KeyError):
                return None
    return None


def get_bookings_for_master(master_id: str, date_str: str = None) -> list[dict]:
    sh = _get_spreadsheet()
    ws = sh.worksheet("Bookings")
    records = ws.get_all_records()
    today = _now().strftime("%Y-%m-%d")
    result = []
    for r in records:
        if r.get("master_id") != master_id:
            continue
        if r.get("status") not in ("pending", "confirmed", "completed"):
            continue
        booking_date = r.get("date", "")
        if date_str:
            if booking_date != date_str:
                continue
        else:
            if booking_date < today:
                continue
        result.append(r)
    return sorted(result, key=lambda x: (x.get("date", ""), x.get("time", "")))


# ============ MASTER BLOCKS ============

def add_master_block(master_id: str, date_str: str, time_str: str) -> str:
    sh = _get_spreadsheet()
    ws = sh.worksheet("Master_Blocks")
    records = ws.get_all_records()
    block_id = str(len(records) + 1)
    ws.append_row([block_id, master_id, date_str, time_str, _now().isoformat()])
    return block_id


def remove_master_block(block_id: str):
    sh = _get_spreadsheet()
    ws = sh.worksheet("Master_Blocks")
    records = ws.get_all_records()
    for i, r in enumerate(records):
        if str(r.get("id")) == str(block_id):
            ws.delete_rows(i + 2)
            break


def get_master_blocks_for_date(master_id: str, date_str: str) -> list[dict]:
    sh = _get_spreadsheet()
    ws = sh.worksheet("Master_Blocks")
    records = ws.get_all_records()
    return [r for r in records if r.get("master_id") == master_id and r.get("date") == date_str]


def get_all_master_blocks(master_id: str) -> list[dict]:
    sh = _get_spreadsheet()
    ws = sh.worksheet("Master_Blocks")
    records = ws.get_all_records()
    today = _now().strftime("%Y-%m-%d")
    return sorted(
        [r for r in records if r.get("master_id") == master_id and r.get("date", "") >= today],
        key=lambda x: (x.get("date", ""), x.get("time", ""))
    )


def get_blocked_times_for_master(master_id: str, date_str: str) -> list[str]:
    blocks = get_master_blocks_for_date(master_id, date_str)
    return [r.get("time", "") for r in blocks if r.get("time")]


# ============ ANALYTICS ============

def get_masters_analytics(days: int | None = None) -> list[dict]:
    """Collect analytics per master for PAST dates only.

    days=None means all time.
    Only counts bookings/blocks where the date has already passed,
    so future (unfinished) bookings don't pollute the stats.

    Returns list of dicts with keys:
        master_id, name, completed, cancelled_by_client,
        rejected, revenue, blocked_slots
    """
    sh = _get_spreadsheet()
    bookings = sh.worksheet("Bookings").get_all_records()
    blocks = sh.worksheet("Master_Blocks").get_all_records()

    today = _now().strftime("%Y-%m-%d")

    cutoff = None
    if days:
        from datetime import timedelta
        cutoff = (_now() - timedelta(days=days)).strftime("%Y-%m-%d")

    stats: dict[str, dict] = {}

    def _ensure(mid: str):
        if mid not in stats:
            name = get_display_name_for_master(mid)
            stats[mid] = {
                "master_id": mid, "name": name,
                "completed": 0, "no_show": 0, "cancelled_by_client": 0,
                "rejected": 0, "revenue": 0, "blocked_slots": 0,
            }

    for b in bookings:
        mid = b.get("master_id", "")
        if not mid:
            continue
        bdate = b.get("date", "")
        # Only past dates
        if bdate >= today:
            continue
        if cutoff and bdate < cutoff:
            continue
        _ensure(mid)
        status = b.get("status", "")
        if status == "completed":
            stats[mid]["completed"] += 1
            try:
                stats[mid]["revenue"] += int(b.get("price", 0))
            except (ValueError, TypeError):
                pass
        elif status == "no_show":
            stats[mid]["no_show"] += 1
        elif status == "cancelled_by_client":
            stats[mid]["cancelled_by_client"] += 1
        elif status == "rejected":
            stats[mid]["rejected"] += 1

    for bl in blocks:
        mid = bl.get("master_id", "")
        if not mid:
            continue
        bdate = bl.get("date", "")
        if bdate >= today:
            continue
        if cutoff and bdate < cutoff:
            continue
        _ensure(mid)
        stats[mid]["blocked_slots"] += 1

    return sorted(stats.values(), key=lambda x: x["revenue"], reverse=True)
