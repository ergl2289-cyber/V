import asyncio
from aiogram import Router, F, Bot
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery
from aiogram.fsm.context import FSMContext
from aiogram.exceptions import TelegramBadRequest
from datetime import datetime, timedelta
import pytz

from states.booking import AdminStates
from keyboards.inline import (
    admin_menu_keyboard, admin_booking_keyboard, close_reason_keyboard,
    admin_schedule_keyboard, admin_clients_keyboard,
    admin_client_detail_keyboard, rebook_keyboard, main_menu_keyboard,
    admin_cancel_booking_keyboard, admin_masters_keyboard,
    admin_master_request_keyboard, master_services_select_keyboard,
    admin_analytics_period_keyboard,
)
from services import sheets_service, calendar_service
from utils.helpers import format_booking_for_admin
import config

router = Router()

_admin_chat_ids: set[int] = set()


def get_admin_ids() -> set[int]:
    return _admin_chat_ids


async def safe_edit(callback: CallbackQuery, text: str, **kwargs):
    try:
        await callback.message.edit_text(text, **kwargs)
    except TelegramBadRequest as e:
        if "message is not modified" not in str(e):
            raise


# ============ ADMIN LOGIN ============

@router.message(Command("admin"))
async def cmd_admin(message: Message, state: FSMContext, bot: Bot):
    if message.from_user.id != config.MAIN_ADMIN_ID:
        await message.answer("Нет доступа.")
        return

    _admin_chat_ids.add(message.chat.id)
    if not hasattr(bot, "admin_chat_ids"):
        bot.admin_chat_ids = set()
    bot.admin_chat_ids.add(message.chat.id)

    await state.set_state(AdminStates.admin_menu)
    await message.answer(
        "🔐 Добро пожаловать!\n\n⚙️ <b>Админ-панель</b>",
        reply_markup=admin_menu_keyboard(),
        parse_mode="HTML",
    )


# ============ ADMIN MENU ============

@router.callback_query(F.data == "admin_back")
async def admin_back(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await state.set_state(AdminStates.admin_menu)
    await safe_edit(callback, "⚙️ <b>Админ-панель</b>", reply_markup=admin_menu_keyboard())


@router.callback_query(F.data == "admin_exit")
async def admin_exit(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    _admin_chat_ids.discard(callback.message.chat.id)
    await state.clear()
    await safe_edit(callback, "🔚 Вы вышли из админ-панели.", reply_markup=main_menu_keyboard())


# ============ PENDING BOOKINGS ============

@router.callback_query(F.data == "admin_pending")
async def admin_pending(callback: CallbackQuery):
    await callback.answer()
    await safe_edit(callback, "Загружаю записи...")

    bookings = await asyncio.to_thread(sheets_service.get_pending_bookings)

    if not bookings:
        await safe_edit(
            callback,
            "Нет записей, ожидающих подтверждения.",
            reply_markup=admin_menu_keyboard(),
        )
        return

    await safe_edit(callback, f"Ожидают подтверждения: {len(bookings)}", reply_markup=admin_menu_keyboard())
    for b in bookings:
        text = format_booking_for_admin(b)
        await callback.message.answer(
            text,
            reply_markup=admin_booking_keyboard(str(b["id"])),
        )


@router.callback_query(F.data.startswith("admin_confirm_"))
async def admin_confirm_booking(callback: CallbackQuery, bot: Bot):
    await callback.answer()
    booking_id = callback.data.replace("admin_confirm_", "")

    await safe_edit(callback, "Подтверждаем запись...")

    booking = await asyncio.to_thread(sheets_service.get_booking, booking_id)
    if not booking:
        await safe_edit(callback, "Запись не найдена.")
        return

    # Update calendar color to green
    if booking.get("gcal_event_id"):
        try:
            await asyncio.to_thread(
                calendar_service.update_event_color,
                booking["gcal_event_id"], calendar_service.COLOR_GREEN
            )
        except Exception:
            pass

    await asyncio.to_thread(sheets_service.update_booking_status, booking_id, "confirmed")

    await safe_edit(
        callback,
        f"✔️ Запись #{booking_id} подтверждена!\n\n"
        f"{booking['service_name']}\n"
        f"🕐 {booking['date']} в {booking['time']}",
    )

    # Notify client
    try:
        user_id = int(booking["user_id"])
        date_parts = booking["date"].split("-")
        formatted_date = f"{date_parts[2]}.{date_parts[1]}.{date_parts[0]}"
        await bot.send_message(
            user_id,
            f"✔️ Ваша запись подтверждена!\n\n"
            f"{booking['service_name']}\n"
            f"👤 Мастер: {booking['master_name']}\n"
            f"🕐 {formatted_date} в {booking['time']}\n"
            f"{config.SALON_ADDRESS}\n\nЖдём вас!",
        )
    except Exception:
        pass


@router.callback_query(F.data.startswith("admin_reject_"))
async def admin_reject_booking(callback: CallbackQuery, bot: Bot):
    await callback.answer()
    booking_id = callback.data.replace("admin_reject_", "")

    await safe_edit(callback, "Отклоняем запись...")

    booking = await asyncio.to_thread(sheets_service.get_booking, booking_id)
    if not booking:
        await safe_edit(callback, "Запись не найдена.")
        return

    if booking.get("gcal_event_id"):
        await asyncio.to_thread(calendar_service.delete_event, booking["gcal_event_id"])

    await asyncio.to_thread(sheets_service.update_booking_status, booking_id, "rejected")

    await safe_edit(
        callback,
        f"✖️ Запись #{booking_id} отклонена.\n\n"
        f"{booking['service_name']} | 🕐 {booking['date']}",
    )

    try:
        user_id = int(booking["user_id"])
        await bot.send_message(
            user_id,
            f"Ваша запись #{booking_id} была отклонена.\n\n"
            "Выберите другое время:",
            reply_markup=rebook_keyboard(),
        )
    except Exception:
        pass


# ============ ALL BOOKINGS (admin cancel) ============

@router.callback_query(F.data == "admin_all_bookings")
async def admin_all_bookings(callback: CallbackQuery):
    await callback.answer()
    await safe_edit(callback, "Загружаю все записи...")

    # Merge pending + confirmed upcoming
    pending = await asyncio.to_thread(sheets_service.get_pending_bookings)
    confirmed = await asyncio.to_thread(sheets_service.get_confirmed_upcoming_bookings)
    all_bookings = sorted(pending + confirmed, key=lambda b: (b.get("date", ""), b.get("time", "")))

    if not all_bookings:
        await safe_edit(
            callback,
            "Нет предстоящих записей.",
            reply_markup=admin_menu_keyboard(),
        )
        return

    await safe_edit(
        callback,
        f"<b>Все предстоящие записи: {len(all_bookings)}</b>",
        reply_markup=admin_menu_keyboard(),
    )

    for b in all_bookings:
        date_parts = str(b.get("date", "")).split("-")
        formatted_date = f"{date_parts[2]}.{date_parts[1]}.{date_parts[0]}" if len(date_parts) == 3 else b.get("date", "")
        status_emoji = "✔️" if b.get("status") == "confirmed" else "🕐"
        text = (
            f"{status_emoji} <b>#{b.get('id')}</b> — {b.get('service_name', '')}\n"
            f"👤 {b.get('master_name', '')} | 🕐 {formatted_date} {b.get('time', '')}\n"
            f"👤 {b.get('client_name', '?')} | 📞 {b.get('phone', '?')}"
        )
        await callback.message.answer(
            text,
            reply_markup=admin_cancel_booking_keyboard(str(b["id"])),
        )


@router.callback_query(F.data.startswith("admin_cancel_"))
async def admin_cancel_booking(callback: CallbackQuery, bot: Bot):
    await callback.answer()
    booking_id = callback.data.replace("admin_cancel_", "")

    booking = await asyncio.to_thread(sheets_service.get_booking, booking_id)
    if not booking:
        await callback.message.edit_text("❌ Запись не найдена.")
        return

    if booking.get("gcal_event_id"):
        try:
            await asyncio.to_thread(calendar_service.delete_event, booking["gcal_event_id"])
        except Exception:
            pass

    await asyncio.to_thread(sheets_service.update_booking_status, booking_id, "cancelled_by_admin")

    date_parts = str(booking.get("date", "")).split("-")
    formatted_date = f"{date_parts[2]}.{date_parts[1]}.{date_parts[0]}" if len(date_parts) == 3 else booking.get("date", "")

    await callback.message.edit_text(
        f"✖️ Запись #{booking_id} отменена.\n\n"
        f"{booking.get('service_name', '')} | 🕐 {formatted_date} {booking.get('time', '')}",
    )

    # Notify client
    try:
        user_id = int(booking["user_id"])
        await bot.send_message(
            user_id,
            f"Ваша запись #{booking_id} была отменена администратором.\n\n"
            f"{booking.get('service_name', '')}\n"
            f"🕐 {formatted_date} в {booking.get('time', '')}\n\n"
            "Запишитесь на другое удобное время:",
            reply_markup=rebook_keyboard(),
        )
    except Exception:
        pass


# ============ CLIENT MANAGEMENT ============

@router.callback_query(F.data == "admin_clients")
async def admin_clients(callback: CallbackQuery):
    await callback.answer()
    await safe_edit(callback, "Загружаю клиентов...")

    clients = await asyncio.to_thread(sheets_service.get_all_clients)
    if not clients:
        await safe_edit(
            callback,
            "Пока нет зарегистрированных клиентов.",
            reply_markup=admin_menu_keyboard(),
        )
        return

    await safe_edit(
        callback,
        "<b>Управление клиентами</b>\n\n⭐️ = постоянный клиент",
        reply_markup=admin_clients_keyboard(clients),
    )


@router.callback_query(F.data.startswith("admin_client_"))
async def admin_client_detail(callback: CallbackQuery):
    await callback.answer()
    user_id_str = callback.data.replace("admin_client_", "")

    client = await asyncio.to_thread(sheets_service.get_client, int(user_id_str))
    if not client:
        return

    trusted = str(client.get("is_trusted", "")).upper() == "TRUE"
    name = client.get("full_name") or client.get("username") or user_id_str

    text = (
        f"👤 <b>{name}</b>\n\n"
        f"ID: {user_id_str}\n"
        f"📞 Телефон: {client.get('phone', 'Не указан')}\n"
        f"Username: @{client.get('username', 'нет')}\n"
        f"⭐️ Постоянный: {'Да' if trusted else 'Нет'}\n"
        f"Согласие: {client.get('consent_date', 'Нет')}"
    )

    await safe_edit(
        callback, text,
        reply_markup=admin_client_detail_keyboard(user_id_str, trusted),
    )


@router.callback_query(F.data.startswith("admin_trust_"))
async def admin_trust_client(callback: CallbackQuery):
    await callback.answer()
    user_id_str = callback.data.replace("admin_trust_", "")
    await asyncio.to_thread(sheets_service.set_trusted, int(user_id_str), True)
    await safe_edit(
        callback,
        f"⭐️ Клиент отмечен как постоянный!\nЕго записи будут подтверждаться автоматически.",
        reply_markup=admin_menu_keyboard(),
    )


@router.callback_query(F.data.startswith("admin_untrust_"))
async def admin_untrust_client(callback: CallbackQuery):
    await callback.answer()
    user_id_str = callback.data.replace("admin_untrust_", "")
    await asyncio.to_thread(sheets_service.set_trusted, int(user_id_str), False)
    await safe_edit(
        callback,
        "Статус постоянного клиента снят.",
        reply_markup=admin_menu_keyboard(),
    )


# ============ QUICK DAY CLOSING ============

@router.callback_query(F.data == "admin_close_tomorrow")
async def admin_close_tomorrow(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    tz = pytz.timezone(config.TIMEZONE)
    tomorrow = (datetime.now(tz) + timedelta(days=1)).strftime("%Y-%m-%d")
    await state.update_data(close_date=tomorrow)
    await state.set_state(AdminStates.choosing_close_reason)

    date_parts = tomorrow.split("-")
    formatted = f"{date_parts[2]}.{date_parts[1]}.{date_parts[0]}"

    await safe_edit(
        callback,
        f"✖️ Закрыть <b>{formatted}</b>\n\nУкажите причину:",
        reply_markup=close_reason_keyboard(),
    )


@router.callback_query(F.data == "admin_close_today")
async def admin_close_today(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    tz = pytz.timezone(config.TIMEZONE)
    today = datetime.now(tz).strftime("%Y-%m-%d")
    await state.update_data(close_date=today)
    await state.set_state(AdminStates.choosing_close_reason)

    date_parts = today.split("-")
    formatted = f"{date_parts[2]}.{date_parts[1]}.{date_parts[0]}"

    await safe_edit(
        callback,
        f"✖️ Закрыть <b>{formatted}</b>\n\nУкажите причину:",
        reply_markup=close_reason_keyboard(),
    )


@router.callback_query(F.data == "admin_close_day")
async def admin_close_day(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await state.set_state(AdminStates.choosing_close_date)
    await safe_edit(
        callback,
        "✖️ Введите дату для закрытия в формате <b>ДД.ММ.ГГГГ</b>\n"
        "(например: 25.03.2026)",
    )


@router.message(AdminStates.choosing_close_date)
async def enter_close_date(message: Message, state: FSMContext):
    try:
        date = datetime.strptime(message.text.strip(), "%d.%m.%Y")
        date_str = date.strftime("%Y-%m-%d")
    except ValueError:
        await message.answer("Неверный формат. Введите дату в формате ДД.ММ.ГГГГ:")
        return

    await state.update_data(close_date=date_str)
    await state.set_state(AdminStates.choosing_close_reason)
    await message.answer(
        f"✖️ Закрыть <b>{message.text.strip()}</b>\n\nУкажите причину:",
        reply_markup=close_reason_keyboard(),
    )


CLOSE_REASONS = {
    "reason_no_utilities": "Нет воды/света",
    "reason_day_off": "Выходной",
    "reason_holiday": "Праздник",
}


@router.callback_query(F.data.startswith("reason_"), AdminStates.choosing_close_reason)
async def choose_close_reason(callback: CallbackQuery, state: FSMContext, bot: Bot):
    await callback.answer()
    if callback.data == "reason_custom":
        await state.set_state(AdminStates.entering_custom_reason)
        await safe_edit(callback, "Введите причину закрытия:")
        return

    reason = CLOSE_REASONS.get(callback.data, "Выходной")
    data = await state.get_data()
    await _close_day_and_notify(callback, state, bot, data["close_date"], reason, is_callback=True)


@router.message(AdminStates.entering_custom_reason)
async def enter_custom_reason(message: Message, state: FSMContext, bot: Bot):
    reason = message.text.strip()
    data = await state.get_data()
    await _close_day_and_notify(message, state, bot, data["close_date"], reason, is_callback=False)


async def _close_day_and_notify(msg_or_cb, state: FSMContext, bot: Bot,
                                date_str: str, reason: str, is_callback: bool):
    if is_callback:
        await safe_edit(msg_or_cb, "Закрываем день и уведомляем клиентов...")

    # Close the day in thread
    await asyncio.to_thread(sheets_service.close_day, date_str, reason)

    # Get bookings for this date in thread
    bookings = await asyncio.to_thread(sheets_service.get_bookings_for_date, date_str)
    cancelled_count = 0

    for b in bookings:
        if b.get("gcal_event_id"):
            await asyncio.to_thread(calendar_service.delete_event, b["gcal_event_id"])
        await asyncio.to_thread(sheets_service.update_booking_status, str(b["id"]), "cancelled_by_admin")
        cancelled_count += 1

        try:
            user_id = int(b["user_id"])
            date_parts = date_str.split("-")
            formatted = f"{date_parts[2]}.{date_parts[1]}.{date_parts[0]}"
            await bot.send_message(
                user_id,
                f"Запись на <b>{formatted}</b> отменена.\n"
                f"Причина: {reason}\n\n"
                "Приносим извинения. Запишитесь на другой день:",
                reply_markup=rebook_keyboard(),
            )
        except Exception:
            pass

    date_parts = date_str.split("-")
    formatted = f"{date_parts[2]}.{date_parts[1]}.{date_parts[0]}"

    result_text = (
        f"✖️ День <b>{formatted}</b> закрыт!\n"
        f"Причина: {reason}\n"
    )
    if cancelled_count > 0:
        result_text += f"\nОтменено записей: {cancelled_count}\nКлиенты уведомлены."
    else:
        result_text += "\nЗаписей на этот день не было."

    await state.set_state(AdminStates.admin_menu)

    if is_callback:
        await safe_edit(msg_or_cb, result_text, reply_markup=admin_menu_keyboard())
    else:
        await msg_or_cb.answer(result_text, reply_markup=admin_menu_keyboard())


# ============ SCHEDULE MANAGEMENT ============

@router.callback_query(F.data == "admin_schedule")
async def admin_schedule(callback: CallbackQuery):
    await callback.answer()
    await safe_edit(
        callback,
        "⚙️ <b>Управление расписанием</b>",
        reply_markup=admin_schedule_keyboard(),
    )


@router.callback_query(F.data == "admin_open_day")
async def admin_open_day(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await safe_edit(callback, "Загружаю закрытые дни...")

    changes = await asyncio.to_thread(sheets_service.get_all_schedule_changes)
    closed_days = [c for c in changes if c.get("type") == "closed"]

    if not closed_days:
        await safe_edit(
            callback,
            "Нет закрытых дней.",
            reply_markup=admin_schedule_keyboard(),
        )
        return

    from aiogram.utils.keyboard import InlineKeyboardBuilder
    from aiogram.types import InlineKeyboardButton

    builder = InlineKeyboardBuilder()
    for c in closed_days:
        date_parts = c["date"].split("-")
        formatted = f"{date_parts[2]}.{date_parts[1]}.{date_parts[0]}"
        builder.row(InlineKeyboardButton(
            text=f"{formatted} ({c.get('reason', '')})",
            callback_data=f"open_day_{c['date']}",
        ))
    builder.row(InlineKeyboardButton(text="🔙 Назад", callback_data="admin_schedule"))

    await safe_edit(callback, "Выберите день для открытия:", reply_markup=builder.as_markup())


@router.callback_query(F.data.startswith("open_day_"))
async def open_specific_day(callback: CallbackQuery):
    await callback.answer()
    date_str = callback.data.replace("open_day_", "")
    await asyncio.to_thread(sheets_service.open_day, date_str)

    date_parts = date_str.split("-")
    formatted = f"{date_parts[2]}.{date_parts[1]}.{date_parts[0]}"

    await safe_edit(
        callback,
        f"✔️ День <b>{formatted}</b> снова открыт для записи!",
        reply_markup=admin_menu_keyboard(),
    )


@router.callback_query(F.data == "admin_change_hours")
async def admin_change_hours(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await state.set_state(AdminStates.changing_hours_date)
    await safe_edit(
        callback,
        "Введите дату в формате <b>ДД.ММ.ГГГГ</b>\n"
        "(для которой нужно изменить часы работы):",
    )


@router.message(AdminStates.changing_hours_date)
async def enter_hours_date(message: Message, state: FSMContext):
    try:
        date = datetime.strptime(message.text.strip(), "%d.%m.%Y")
        date_str = date.strftime("%Y-%m-%d")
    except ValueError:
        await message.answer("Неверный формат. Введите дату в формате ДД.ММ.ГГГГ:")
        return

    await state.update_data(hours_date=date_str)
    await state.set_state(AdminStates.changing_hours_start)
    await message.answer("Введите время начала работы (например: 09:00):")


@router.message(AdminStates.changing_hours_start)
async def enter_hours_start(message: Message, state: FSMContext):
    time_str = message.text.strip()
    try:
        datetime.strptime(time_str, "%H:%M")
    except ValueError:
        await message.answer("Неверный формат. Введите время в формате ЧЧ:ММ:")
        return

    await state.update_data(hours_start=time_str)
    await state.set_state(AdminStates.changing_hours_end)
    await message.answer("Введите время окончания работы (например: 20:00):")


@router.message(AdminStates.changing_hours_end)
async def enter_hours_end(message: Message, state: FSMContext):
    time_str = message.text.strip()
    try:
        datetime.strptime(time_str, "%H:%M")
    except ValueError:
        await message.answer("Неверный формат. Введите время в формате ЧЧ:ММ:")
        return

    data = await state.get_data()
    date_str = data["hours_date"]
    start = data["hours_start"]

    await asyncio.to_thread(sheets_service.change_hours, date_str, start, time_str)

    date_parts = date_str.split("-")
    formatted = f"{date_parts[2]}.{date_parts[1]}.{date_parts[0]}"

    await state.set_state(AdminStates.admin_menu)
    await message.answer(
        f"✔️ Часы работы на <b>{formatted}</b> изменены:\n"
        f"🕐 {start} — {time_str}",
        reply_markup=admin_menu_keyboard(),
    )


@router.callback_query(F.data == "admin_list_changes")
async def admin_list_changes(callback: CallbackQuery):
    await callback.answer()
    await safe_edit(callback, "Загружаю...")

    changes = await asyncio.to_thread(sheets_service.get_all_schedule_changes)

    if not changes:
        await safe_edit(
            callback,
            "Нет изменений в расписании.",
            reply_markup=admin_schedule_keyboard(),
        )
        return

    text = "<b>Изменения расписания:</b>\n\n"
    for c in changes:
        date_parts = c["date"].split("-")
        formatted = f"{date_parts[2]}.{date_parts[1]}.{date_parts[0]}"
        if c.get("type") == "closed":
            text += f"✖️ {formatted} — закрыт ({c.get('reason', '')})\n"
        elif c.get("type") == "hours_changed":
            text += f"🕐 {formatted} — {c.get('new_start', '')}–{c.get('new_end', '')}\n"

    await safe_edit(callback, text, reply_markup=admin_schedule_keyboard())


# ============ MASTER MANAGEMENT ============

@router.callback_query(F.data == "admin_masters")
async def admin_masters_list(callback: CallbackQuery):
    await callback.answer()
    all_masters = await asyncio.to_thread(sheets_service.get_all_masters_auth)
    pending = [m for m in all_masters if m.get("status") == "pending"]
    active = [m for m in all_masters if m.get("status") == "active"]
    inactive = [m for m in all_masters if m.get("status") == "inactive"]

    text = "<b>Управление мастерами</b>\n\n"
    if pending:
        text += f"Заявки на регистрацию: {len(pending)}\n"
    text += f"Активных: {len(active)}  |  Неактивных: {len(inactive)}\n\n"
    text += "✔️ = активен (нажми чтобы деактивировать)\n✖️ = неактивен (нажми чтобы активировать)"

    non_pending = [m for m in all_masters if m.get("status") != "pending"]
    kb = admin_masters_keyboard(non_pending)

    from aiogram.utils.keyboard import InlineKeyboardBuilder as IKB
    from aiogram.types import InlineKeyboardButton as IKBut
    if pending:
        b2 = IKB()
        for p in pending:
            master_name = config.MASTERS.get(p.get("master_id", ""), {}).get("name", "?")
            tg = p.get("tg_name") or p.get("tg_username") or str(p.get("user_id"))
            text_req = f"Заявка: {tg} → {master_name}"
            await callback.message.answer(
                text_req,
                reply_markup=admin_master_request_keyboard(int(p["user_id"])),
                parse_mode="HTML",
            )

    await safe_edit(callback, text, reply_markup=kb)


@router.callback_query(F.data.startswith("approve_master_"))
async def approve_master_handler(callback: CallbackQuery, bot: Bot):
    await callback.answer()
    user_id = int(callback.data.replace("approve_master_", ""))
    master_data = await asyncio.to_thread(sheets_service.get_master_auth, user_id)
    await asyncio.to_thread(sheets_service.approve_master, user_id)

    master_name = config.MASTERS.get(master_data.get("master_id", ""), {}).get("name", "мастер") if master_data else "мастер"
    await callback.message.edit_text(f"✔️ Мастер {master_name} одобрен.")

    try:
        await bot.send_message(
            user_id,
            f"✔️ Ваша заявка одобрена!\nВы зарегистрированы как мастер <b>{master_name}</b>.\n\nВведите /master для входа.",
            parse_mode="HTML",
        )
    except Exception:
        pass


@router.callback_query(F.data.startswith("reject_master_"))
async def reject_master_handler(callback: CallbackQuery, bot: Bot):
    await callback.answer()
    user_id = int(callback.data.replace("reject_master_", ""))
    master_data = await asyncio.to_thread(sheets_service.get_master_auth, user_id)
    await asyncio.to_thread(sheets_service.reject_master, user_id)

    await callback.message.edit_text("✖️ Заявка отклонена.")

    try:
        await bot.send_message(user_id, "Ваша заявка на доступ отклонена администратором.")
    except Exception:
        pass


@router.callback_query(F.data.startswith("admin_deactivate_master_"))
async def admin_deactivate_master(callback: CallbackQuery, bot: Bot):
    await callback.answer("Мастер деактивирован")
    user_id = int(callback.data.replace("admin_deactivate_master_", ""))
    master_data = await asyncio.to_thread(sheets_service.get_master_auth, user_id)
    await asyncio.to_thread(sheets_service.deactivate_master, user_id)

    master_name = (master_data.get("display_name") or master_data.get("tg_name") or "") if master_data else ""
    try:
        await bot.send_message(user_id, "Ваш доступ мастера деактивирован администратором.")
    except Exception:
        pass

    all_masters = await asyncio.to_thread(sheets_service.get_all_masters_auth)
    non_pending = [m for m in all_masters if m.get("status") != "pending"]
    await safe_edit(callback, f"✖️ Мастер {master_name} деактивирован.", reply_markup=admin_masters_keyboard(non_pending))


@router.callback_query(F.data.startswith("admin_activate_master_"))
async def admin_activate_master(callback: CallbackQuery, bot: Bot):
    await callback.answer("Мастер активирован")
    user_id = int(callback.data.replace("admin_activate_master_", ""))
    master_data = await asyncio.to_thread(sheets_service.get_master_auth, user_id)
    await asyncio.to_thread(sheets_service.activate_master, user_id)

    master_name = (master_data.get("display_name") or master_data.get("tg_name") or "") if master_data else ""
    try:
        await bot.send_message(user_id, "✔️ Ваш доступ мастера восстановлен. Введите /master для входа.")
    except Exception:
        pass

    all_masters = await asyncio.to_thread(sheets_service.get_all_masters_auth)
    non_pending = [m for m in all_masters if m.get("status") != "pending"]
    await safe_edit(callback, f"✔️ Мастер {master_name} активирован.", reply_markup=admin_masters_keyboard(non_pending))


# ============ ADD MASTER FROM ADMIN ============

@router.callback_query(F.data == "admin_add_master")
async def admin_add_master_start(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await state.set_state(AdminStates.entering_new_master_name)
    await safe_edit(callback, "Введите имя нового мастера (как будет отображаться клиентам):")


@router.message(AdminStates.entering_new_master_name)
async def admin_add_master_name(message: Message, state: FSMContext):
    name = message.text.strip()
    if len(name) < 2:
        await message.answer("Имя слишком короткое. Введите ещё раз:")
        return

    await state.update_data(new_master_name=name, selected_services=[])
    await state.set_state(AdminStates.selecting_master_services)
    await message.answer(
        f"Имя: <b>{name}</b>\n\n"
        "Выберите услуги для этого мастера.\n"
        "Нажмите «Готово» чтобы сохранить:",
        reply_markup=master_services_select_keyboard([]),
    )


@router.callback_query(F.data.startswith("toggle_svc_"), AdminStates.selecting_master_services)
async def admin_toggle_service(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    svc = callback.data.replace("toggle_svc_", "")
    data = await state.get_data()
    selected: list = list(data.get("selected_services", []))

    if svc == "all":
        selected = list(config.SERVICES.keys())
    elif svc in selected:
        selected.remove(svc)
    else:
        selected.append(svc)

    await state.update_data(selected_services=selected)
    await callback.message.edit_reply_markup(
        reply_markup=master_services_select_keyboard(selected)
    )


@router.callback_query(F.data == "svc_select_done", AdminStates.selecting_master_services)
async def admin_master_services_done(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    data = await state.get_data()
    name = data.get("new_master_name", "")
    selected: list = data.get("selected_services", [])
    services_str = ",".join(selected) if selected else "all"

    await asyncio.to_thread(sheets_service.admin_add_master, name, services_str)
    await state.clear()

    services_label = (
        "Все услуги" if services_str == "all"
        else ", ".join(config.SERVICES[s]["name"] for s in selected if s in config.SERVICES)
    )
    all_masters = await asyncio.to_thread(sheets_service.get_all_masters_auth)
    non_pending = [m for m in all_masters if m.get("status") != "pending"]
    await callback.message.edit_text(
        f"✔️ Мастер <b>{name}</b> добавлен.\n"
        f"Услуги: {services_label}\n\n"
        "Клиенты уже могут записываться. "
        "Уведомления начнут приходить после регистрации мастера через /master.",
        reply_markup=admin_masters_keyboard(non_pending),
    )


# ============ ANALYTICS ============

def _format_analytics(data: list[dict], period_label: str) -> str:
    if not data:
        return f"📊 <b>Аналитика ({period_label})</b>\n\nНет данных за этот период."

    lines = [f"📊 <b>Аналитика ({period_label})</b>\n"]
    for m in data:
        lines.append(
            f"\n<b>{m['name']}</b>\n"
            f"  Выполнено: {m['completed']}\n"
            f"  Неявки: {m['no_show']}\n"
            f"  Отмены клиентами: {m['cancelled_by_client']}\n"
            f"  Заблокировано слотов: {m['blocked_slots']}\n"
            f"  Выручка: {m['revenue']:,} ₽".replace(",", " ")
        )
    return "\n".join(lines)


@router.callback_query(F.data == "admin_analytics")
async def admin_analytics(callback: CallbackQuery):
    await callback.answer()
    await safe_edit(callback, "📊 Загружаю аналитику...")
    data = await asyncio.to_thread(sheets_service.get_masters_analytics, 30)
    text = _format_analytics(data, "30 дней")
    await safe_edit(callback, text, reply_markup=admin_analytics_period_keyboard("30"))


@router.callback_query(F.data.startswith("analytics_"))
async def admin_analytics_period(callback: CallbackQuery):
    await callback.answer()
    period = callback.data.replace("analytics_", "")
    if period == "all":
        days = None
        label = "всё время"
    else:
        days = int(period)
        label = f"{days} дней"

    data = await asyncio.to_thread(sheets_service.get_masters_analytics, days)
    text = _format_analytics(data, label)
    await safe_edit(callback, text, reply_markup=admin_analytics_period_keyboard(period))
