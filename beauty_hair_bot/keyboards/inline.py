from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder

import config
from services.scheduler import get_available_dates, get_available_slots, get_masters_for_service


def consent_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    if config.PRIVACY_POLICY_URL:
        builder.row(InlineKeyboardButton(
            text="Политика конфиденциальности",
            url=config.PRIVACY_POLICY_URL
        ))
    builder.row(
        InlineKeyboardButton(text="✔️ Согласен", callback_data="consent_agree"),
        InlineKeyboardButton(text="✖️ Не согласен", callback_data="consent_disagree"),
    )
    return builder.as_markup()


def main_menu_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(InlineKeyboardButton(text="Записаться", callback_data="book"))
    builder.row(InlineKeyboardButton(text="Прайс-лист", callback_data="price_list"))
    builder.row(InlineKeyboardButton(text="Контакты и адрес", callback_data="contacts"))
    builder.row(InlineKeyboardButton(
        text="📞 WhatsApp",
        url=config.SALON_WHATSAPP
    ))
    builder.row(InlineKeyboardButton(text="Мои записи", callback_data="my_bookings"))
    return builder.as_markup()


def services_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for sid, s in config.SERVICES.items():
        text = f"{s['name']} — {s['price']} ₽ ({s['duration']} мин)"
        builder.row(InlineKeyboardButton(text=text, callback_data=f"service_{sid}"))
    builder.row(InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_menu"))
    return builder.as_markup()


def masters_keyboard(service_id: str) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    masters = get_masters_for_service(service_id)
    for m in masters:
        builder.row(InlineKeyboardButton(
            text=f"{m['name']}",
            callback_data=f"master_{m['id']}"
        ))
    builder.row(InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_services"))
    return builder.as_markup()


def dates_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    dates = get_available_dates()

    WEEKDAYS_RU = {
        "Mon": "Пн", "Tue": "Вт", "Wed": "Ср",
        "Thu": "Чт", "Fri": "Пт", "Sat": "Сб", "Sun": "Вс"
    }

    row_buttons = []
    for d in dates:
        weekday_ru = WEEKDAYS_RU.get(d["weekday"], d["weekday"])
        day_num = d["date"].split("-")[2]
        month_num = d["date"].split("-")[1]

        if d["available"]:
            text = f"{day_num}.{month_num} {weekday_ru}"
            cb = f"date_{d['date']}"
        else:
            text = f"✖️ {day_num}.{month_num}"
            cb = f"date_closed_{d['date']}"

        row_buttons.append(InlineKeyboardButton(text=text, callback_data=cb))

        if len(row_buttons) == 3:
            builder.row(*row_buttons)
            row_buttons = []

    if row_buttons:
        builder.row(*row_buttons)

    builder.row(InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_masters"))
    return builder.as_markup()


def time_slots_keyboard(date_str: str, duration_min: int,
                        master_id: str | None = None) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    slots = get_available_slots(date_str, duration_min, master_id)

    row_buttons = []
    for slot in slots:
        row_buttons.append(InlineKeyboardButton(
            text=f"🕐 {slot}",
            callback_data=f"time_{slot}"
        ))
        if len(row_buttons) == 3:
            builder.row(*row_buttons)
            row_buttons = []

    if row_buttons:
        builder.row(*row_buttons)

    if not slots:
        builder.row(InlineKeyboardButton(
            text="Нет свободных слотов",
            callback_data="no_slots"
        ))

    builder.row(InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_dates"))
    return builder.as_markup()


def confirm_booking_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="✔️ Подтвердить", callback_data="confirm_booking"),
        InlineKeyboardButton(text="✖️ Отменить", callback_data="cancel_booking"),
    )
    return builder.as_markup()


def share_phone_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(InlineKeyboardButton(
        text="📞 Ввести номер вручную",
        callback_data="enter_phone_manually"
    ))
    return builder.as_markup()


# ============ ADMIN KEYBOARDS ============

def admin_menu_keyboard(pending_masters: int = 0) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(InlineKeyboardButton(text="Входящие записи", callback_data="admin_pending"))
    builder.row(InlineKeyboardButton(text="Все предстоящие записи", callback_data="admin_all_bookings"))
    builder.row(InlineKeyboardButton(text="👤 Управление клиентами", callback_data="admin_clients"))
    masters_label = f"👤 Мастера" + (f" (заявок: {pending_masters})" if pending_masters else "")
    builder.row(InlineKeyboardButton(text=masters_label, callback_data="admin_masters"))
    builder.row(InlineKeyboardButton(text="✖️ Закрыть завтра", callback_data="admin_close_tomorrow"))
    builder.row(InlineKeyboardButton(text="✖️ Закрыть сегодня", callback_data="admin_close_today"))
    builder.row(InlineKeyboardButton(text="✖️ Закрыть день...", callback_data="admin_close_day"))
    builder.row(InlineKeyboardButton(text="⚙️ Управление расписанием", callback_data="admin_schedule"))
    builder.row(InlineKeyboardButton(text="📊 Аналитика мастеров", callback_data="admin_analytics"))
    builder.row(InlineKeyboardButton(text="🔚 Выйти из админки", callback_data="admin_exit"))
    return builder.as_markup()


def admin_analytics_period_keyboard(active_period: str = "30") -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    periods = [("7", "7 дней"), ("30", "30 дней"), ("all", "Всё время")]
    buttons = []
    for val, label in periods:
        mark = "» " if val == active_period else ""
        buttons.append(InlineKeyboardButton(
            text=f"{mark}{label}", callback_data=f"analytics_{val}"
        ))
    builder.row(*buttons)
    builder.row(InlineKeyboardButton(text="🔙 Назад", callback_data="admin_back"))
    return builder.as_markup()


def admin_cancel_booking_keyboard(booking_id: str) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(InlineKeyboardButton(
        text="✖️ Отменить запись",
        callback_data=f"admin_cancel_{booking_id}"
    ))
    return builder.as_markup()


def admin_booking_keyboard(booking_id: str) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="✔️ Подтвердить", callback_data=f"admin_confirm_{booking_id}"),
        InlineKeyboardButton(text="✖️ Отклонить", callback_data=f"admin_reject_{booking_id}"),
    )
    return builder.as_markup()


def close_reason_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(InlineKeyboardButton(text="Нет воды/света", callback_data="reason_no_utilities"))
    builder.row(InlineKeyboardButton(text="Выходной", callback_data="reason_day_off"))
    builder.row(InlineKeyboardButton(text="Праздник", callback_data="reason_holiday"))
    builder.row(InlineKeyboardButton(text="Другое (ввести)", callback_data="reason_custom"))
    builder.row(InlineKeyboardButton(text="🔙 Назад", callback_data="admin_back"))
    return builder.as_markup()


def admin_schedule_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(InlineKeyboardButton(text="Открыть закрытый день", callback_data="admin_open_day"))
    builder.row(InlineKeyboardButton(text="⚙️ Изменить часы работы", callback_data="admin_change_hours"))
    builder.row(InlineKeyboardButton(text="Список изменений", callback_data="admin_list_changes"))
    builder.row(InlineKeyboardButton(text="🔙 Назад", callback_data="admin_back"))
    return builder.as_markup()


def admin_clients_keyboard(clients: list[dict]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for c in clients:
        name = c.get("full_name") or c.get("username") or str(c.get("user_id"))
        trusted = "⭐" if str(c.get("is_trusted", "")).upper() == "TRUE" else ""
        builder.row(InlineKeyboardButton(
            text=f"{trusted} {name}",
            callback_data=f"admin_client_{c['user_id']}"
        ))
    builder.row(InlineKeyboardButton(text="🔙 Назад", callback_data="admin_back"))
    return builder.as_markup()


def admin_client_detail_keyboard(user_id: str, is_trusted: bool) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    if is_trusted:
        builder.row(InlineKeyboardButton(
            text="✖️ Снять статус постоянного",
            callback_data=f"admin_untrust_{user_id}"
        ))
    else:
        builder.row(InlineKeyboardButton(
            text="⭐️ Сделать постоянным",
            callback_data=f"admin_trust_{user_id}"
        ))
    builder.row(InlineKeyboardButton(text="🔙 Назад", callback_data="admin_clients"))
    return builder.as_markup()


def cancel_booking_client_keyboard(booking_id: str) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(InlineKeyboardButton(
        text="✖️ Отменить запись",
        callback_data=f"client_cancel_{booking_id}"
    ))
    return builder.as_markup()


def rebook_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(InlineKeyboardButton(text="Записаться заново", callback_data="book"))
    return builder.as_markup()


# ============ MASTER KEYBOARDS ============

def master_services_select_keyboard(selected: list[str]) -> InlineKeyboardMarkup:
    """Multi-select keyboard for choosing which services a master performs."""
    builder = InlineKeyboardBuilder()
    for sid, s in config.SERVICES.items():
        mark = "✔️ " if sid in selected else ""
        builder.row(InlineKeyboardButton(
            text=f"{mark}{s['name']}",
            callback_data=f"toggle_svc_{sid}"
        ))
    all_mark = "✔️ " if selected == list(config.SERVICES.keys()) else ""
    builder.row(InlineKeyboardButton(
        text=f"{all_mark}Все услуги",
        callback_data="toggle_svc_all"
    ))
    done_label = "✔️ Готово" if selected else "✔️ Готово (все)"
    builder.row(InlineKeyboardButton(text=done_label, callback_data="svc_select_done"))
    return builder.as_markup()


def master_register_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(InlineKeyboardButton(text="Подать заявку на доступ", callback_data="master_register"))
    return builder.as_markup()


def master_select_keyboard() -> InlineKeyboardMarkup:
    """Let a user choose which master they are."""
    import config as _config
    builder = InlineKeyboardBuilder()
    for mid, m in _config.MASTERS.items():
        builder.row(InlineKeyboardButton(text=m["name"], callback_data=f"master_apply_{mid}"))
    builder.row(InlineKeyboardButton(text="🔙 Назад", callback_data="master_register_back"))
    return builder.as_markup()


def master_menu_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(InlineKeyboardButton(text="Записи на сегодня", callback_data="master_today"))
    builder.row(InlineKeyboardButton(text="Ближайшие 7 дней", callback_data="master_upcoming"))
    builder.row(InlineKeyboardButton(text="🕐 Кто придёт скоро", callback_data="master_soon"))
    builder.row(InlineKeyboardButton(text="✖️ Заблокировать слот", callback_data="master_block_slot"))
    builder.row(InlineKeyboardButton(text="Мои блокировки", callback_data="master_my_blocks"))
    return builder.as_markup()


def master_block_dates_keyboard() -> InlineKeyboardMarkup:
    """14-day calendar for master slot blocking."""
    from services.scheduler import get_available_dates
    builder = InlineKeyboardBuilder()
    dates = get_available_dates()

    WEEKDAYS_RU = {
        "Mon": "Пн", "Tue": "Вт", "Wed": "Ср",
        "Thu": "Чт", "Fri": "Пт", "Sat": "Сб", "Sun": "Вс"
    }

    row_buttons = []
    for d in dates:
        if not d["available"]:
            continue
        weekday_ru = WEEKDAYS_RU.get(d["weekday"], d["weekday"])
        day_num = d["date"].split("-")[2]
        month_num = d["date"].split("-")[1]
        text = f"{day_num}.{month_num} {weekday_ru}"
        row_buttons.append(InlineKeyboardButton(
            text=text, callback_data=f"master_block_date_{d['date']}"
        ))
        if len(row_buttons) == 3:
            builder.row(*row_buttons)
            row_buttons = []
    if row_buttons:
        builder.row(*row_buttons)

    builder.row(InlineKeyboardButton(text="🔙 Назад", callback_data="master_menu"))
    return builder.as_markup()


def master_block_times_keyboard(date_str: str, master_id: str) -> InlineKeyboardMarkup:
    """Available slots for master to block (30-min view)."""
    from services.scheduler import get_available_slots
    builder = InlineKeyboardBuilder()
    slots = get_available_slots(date_str, 30, master_id)

    row_buttons = []
    for slot in slots:
        row_buttons.append(InlineKeyboardButton(
            text=f"🕐 {slot}", callback_data=f"master_block_time_{slot}"
        ))
        if len(row_buttons) == 3:
            builder.row(*row_buttons)
            row_buttons = []
    if row_buttons:
        builder.row(*row_buttons)

    if not slots:
        builder.row(InlineKeyboardButton(text="Нет доступных слотов", callback_data="noop"))

    builder.row(InlineKeyboardButton(text="🔙 Назад", callback_data="master_block_slot"))
    return builder.as_markup()


def master_blocks_list_keyboard(blocks: list[dict]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for b in blocks:
        date_parts = b["date"].split("-")
        formatted = f"{date_parts[2]}.{date_parts[1]}"
        builder.row(InlineKeyboardButton(
            text=f"✖️ {formatted} {b['time']}",
            callback_data=f"master_unblock_{b['id']}"
        ))
    builder.row(InlineKeyboardButton(text="🔙 Назад", callback_data="master_menu"))
    return builder.as_markup()


# ============ ADMIN MASTER MANAGEMENT KEYBOARDS ============

def admin_masters_keyboard(masters_auth: list[dict]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for m in masters_auth:
        display_name = m.get("display_name") or m.get("tg_name") or m.get("master_id", "?")
        status = m.get("status", "")
        user_id = str(m.get("user_id", "0"))
        if status == "active":
            builder.row(InlineKeyboardButton(
                text=f"✔️ {display_name}",
                callback_data=f"admin_deactivate_master_{user_id}"
            ))
        elif status == "inactive":
            builder.row(InlineKeyboardButton(
                text=f"✖️ {display_name} — неактивен",
                callback_data=f"admin_activate_master_{user_id}"
            ))
    builder.row(InlineKeyboardButton(text="➕ Добавить мастера", callback_data="admin_add_master"))
    builder.row(InlineKeyboardButton(text="🔙 Назад", callback_data="admin_back"))
    return builder.as_markup()


def admin_master_request_keyboard(user_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="✔️ Одобрить", callback_data=f"approve_master_{user_id}"),
        InlineKeyboardButton(text="✖️ Отклонить", callback_data=f"reject_master_{user_id}"),
    )
    return builder.as_markup()
