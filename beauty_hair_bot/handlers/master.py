import asyncio
from datetime import datetime, timedelta
import pytz

from aiogram import Router, F, Bot
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery
from aiogram.fsm.context import FSMContext
from aiogram.exceptions import TelegramBadRequest

from states.booking import MasterStates
from keyboards.inline import (
    master_register_keyboard,
    master_menu_keyboard, master_block_dates_keyboard,
    master_block_times_keyboard, master_blocks_list_keyboard,
    admin_master_request_keyboard, master_services_select_keyboard,
)
from services import sheets_service
import config

router = Router()


async def safe_edit(callback: CallbackQuery, text: str, **kwargs):
    try:
        await callback.message.edit_text(text, **kwargs)
    except TelegramBadRequest as e:
        if "message is not modified" not in str(e):
            raise


def _get_master_auth_for_user(user_id: int):
    """Returns master auth record if user is an active master, else None."""
    return sheets_service.get_master_auth(user_id)


# ============ /master COMMAND ============

@router.message(Command("master"))
async def cmd_master(message: Message, state: FSMContext, bot: Bot):
    await state.clear()
    user_id = message.from_user.id

    auth = await asyncio.to_thread(sheets_service.get_master_auth, user_id)

    if not auth:
        # Not registered — offer registration
        await message.answer(
            "У вас нет доступа к мастер-панели.\n\n"
            "Если вы мастер этого салона — подайте заявку на доступ:",
            reply_markup=master_register_keyboard(),
        )
        return

    status = auth.get("status", "")

    if status == "pending":
        await message.answer(
            "⏳ Ваша заявка на доступ находится на рассмотрении.\n"
            "Администратор уведомит вас о решении."
        )
        return

    if status == "inactive":
        await message.answer(
            "✖️ Ваш доступ к мастер-панели деактивирован.\n"
            "Обратитесь к администратору."
        )
        return

    if status == "active":
        master_id = auth.get("master_id", "")
        master_name = config.MASTERS.get(master_id, {}).get("name", "Мастер")
        await state.set_state(MasterStates.master_menu)
        await state.update_data(master_id=master_id, master_name=master_name)
        await message.answer(
            f"Добро пожаловать, {master_name}!\n\nМастер-панель:",
            reply_markup=master_menu_keyboard(),
        )


# ============ REGISTRATION FLOW ============

@router.callback_query(F.data == "master_register")
async def master_register(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    user_id = callback.from_user.id

    # Check if already has a request
    auth = await asyncio.to_thread(sheets_service.get_master_auth, user_id)
    if auth:
        status = auth.get("status", "")
        if status == "pending":
            await callback.message.edit_text(
                "⏳ Ваша заявка уже на рассмотрении. Ожидайте решения администратора."
            )
        elif status == "active":
            master_id = auth.get("master_id", "")
            master_name = config.MASTERS.get(master_id, {}).get("name", "Мастер")
            await state.set_state(MasterStates.master_menu)
            await state.update_data(master_id=master_id, master_name=master_name)
            await callback.message.edit_text(
                f"Добро пожаловать, {master_name}!\n\nМастер-панель:",
                reply_markup=master_menu_keyboard(),
            )
        elif status == "inactive":
            await callback.message.edit_text(
                "✖️ Ваш доступ деактивирован. Обратитесь к администратору."
            )
        return

    await state.set_state(MasterStates.entering_name)
    await callback.message.edit_text(
        "Введите ваше имя (как оно будет отображаться клиентам при записи):"
    )


@router.message(MasterStates.entering_name)
async def master_enter_name(message: Message, state: FSMContext):
    display_name = message.text.strip()
    if len(display_name) < 2:
        await message.answer("Пожалуйста, введите имя не короче 2 символов:")
        return

    user_id = message.from_user.id
    auth = await asyncio.to_thread(sheets_service.get_master_auth, user_id)
    if auth:
        await message.answer("Заявка от вас уже подана или вы уже зарегистрированы.")
        await state.clear()
        return

    await state.update_data(display_name=display_name, selected_services=[])
    await state.set_state(MasterStates.selecting_services)
    await message.answer(
        f"Имя: <b>{display_name}</b>\n\n"
        "Выберите услуги, которые вы выполняете.\n"
        "Нажмите на услугу чтобы отметить, затем «Готово»:",
        reply_markup=master_services_select_keyboard([]),
    )


@router.callback_query(F.data.startswith("toggle_svc_"), MasterStates.selecting_services)
async def master_toggle_service(callback: CallbackQuery, state: FSMContext):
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


@router.callback_query(F.data == "svc_select_done", MasterStates.selecting_services)
async def master_services_done(callback: CallbackQuery, state: FSMContext, bot: Bot):
    await callback.answer()
    data = await state.get_data()
    display_name = data.get("display_name", "")
    selected: list = data.get("selected_services", [])

    # Empty selection = all services
    services_str = ",".join(selected) if selected else "all"

    user_id = callback.from_user.id
    tg_username = callback.from_user.username or ""
    tg_name = callback.from_user.full_name or ""
    master_id = f"m{user_id}"

    await asyncio.to_thread(
        sheets_service.create_master_request,
        user_id, master_id, tg_username, tg_name, display_name, services_str
    )
    await state.clear()

    services_label = (
        "Все услуги" if services_str == "all"
        else ", ".join(config.SERVICES[s]["name"] for s in selected if s in config.SERVICES)
    )
    await callback.message.edit_text(
        f"✔️ Заявка отправлена!\n\n"
        f"Имя: <b>{display_name}</b>\n"
        f"Услуги: {services_label}\n\n"
        "Администратор рассмотрит заявку и уведомит вас о решении."
    )

    try:
        await bot.send_message(
            config.MAIN_ADMIN_ID,
            f"🔐 Новая заявка мастера\n\n"
            f"Имя: <b>{display_name}</b>\n"
            f"Услуги: {services_label}\n"
            f"Telegram: @{tg_username or 'нет'} ({tg_name})\n"
            f"ID: {user_id}",
            reply_markup=admin_master_request_keyboard(user_id),
        )
    except Exception:
        pass


# ============ MASTER MENU NAVIGATION ============

@router.callback_query(F.data == "master_menu")
async def master_menu(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    data = await state.get_data()
    master_name = data.get("master_name", "Мастер")
    await state.set_state(MasterStates.master_menu)
    await safe_edit(
        callback,
        f"{master_name} — мастер-панель:",
        reply_markup=master_menu_keyboard(),
    )


# ============ TODAY'S BOOKINGS ============

@router.callback_query(F.data == "master_today")
async def master_today(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    data = await state.get_data()
    master_id = data.get("master_id")
    if not master_id:
        await _require_auth(callback, state)
        return

    tz = pytz.timezone(config.TIMEZONE)
    now = datetime.now(tz)
    today = now.strftime("%Y-%m-%d")

    bookings = await asyncio.to_thread(sheets_service.get_bookings_for_master, master_id, today)

    if not bookings:
        await safe_edit(
            callback,
            "Сегодня записей нет.",
            reply_markup=master_menu_keyboard(),
        )
        return

    clients = await asyncio.to_thread(sheets_service.get_all_clients)
    clients_map = {str(c["user_id"]): c for c in clients}

    # Show text summary
    lines = [f"<b>Записи на сегодня ({len(bookings)}):</b>\n"]
    for b in bookings:
        client = clients_map.get(str(b.get("user_id", "")), {})
        client_name = client.get("full_name") or client.get("username") or "Клиент"
        phone = client.get("phone", "")
        status = b.get("status", "")
        if status == "completed":
            mark = "✔️"
        else:
            mark = "🕐"
        lines.append(
            f"{mark} <b>{b['time']}</b> — {b['service_name']}\n"
            f"   👤 {client_name}" + (f" · {phone}" if phone else "")
        )

    await safe_edit(callback, "\n".join(lines), reply_markup=master_menu_keyboard())

    # Send separate messages with "Complete" button for past, unfinished bookings
    for b in bookings:
        if b.get("status") == "completed":
            continue
        try:
            b_time = datetime.strptime(f"{today} {b['time']}", "%Y-%m-%d %H:%M")
            b_time = tz.localize(b_time)
        except ValueError:
            continue
        # Add service duration to check if appointment is over
        svc = config.SERVICES.get(b.get("service_id", ""), {})
        duration = svc.get("duration", 30)
        if now >= b_time + timedelta(minutes=duration):
            client = clients_map.get(str(b.get("user_id", "")), {})
            client_name = client.get("full_name") or client.get("username") or "Клиент"
            from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
            kb = InlineKeyboardMarkup(inline_keyboard=[[
                InlineKeyboardButton(text="✔️ Завершить (оплачено)", callback_data=f"master_complete_{b['id']}"),
                InlineKeyboardButton(text="✖️ Не пришёл", callback_data=f"master_noshow_{b['id']}"),
            ]])
            await callback.message.answer(
                f"🕐 <b>{b['time']}</b> — {b['service_name']}\n"
                f"👤 {client_name}\n"
                f"{b.get('price', '')} ₽",
                reply_markup=kb,
            )


# ============ COMPLETE / NO-SHOW ============

@router.callback_query(F.data.startswith("master_complete_"))
async def master_complete_booking(callback: CallbackQuery):
    await callback.answer("Запись завершена")
    booking_id = callback.data.replace("master_complete_", "")
    await asyncio.to_thread(sheets_service.update_booking_status, booking_id, "completed")
    await callback.message.edit_text(
        callback.message.text + "\n\n✔️ Завершено",
    )


@router.callback_query(F.data.startswith("master_noshow_"))
async def master_noshow_booking(callback: CallbackQuery):
    await callback.answer("Отмечено как неявка")
    booking_id = callback.data.replace("master_noshow_", "")
    await asyncio.to_thread(sheets_service.update_booking_status, booking_id, "no_show")
    await callback.message.edit_text(
        callback.message.text + "\n\n✖️ Клиент не пришёл",
    )


# ============ UPCOMING 7 DAYS ============

@router.callback_query(F.data == "master_upcoming")
async def master_upcoming(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    data = await state.get_data()
    master_id = data.get("master_id")
    if not master_id:
        await _require_auth(callback, state)
        return

    bookings = await asyncio.to_thread(sheets_service.get_bookings_for_master, master_id)

    tz = pytz.timezone(config.TIMEZONE)
    cutoff = (datetime.now(tz) + timedelta(days=7)).strftime("%Y-%m-%d")
    bookings = [b for b in bookings if b.get("date", "") <= cutoff]

    if not bookings:
        await safe_edit(
            callback,
            "На ближайшие 7 дней записей нет.",
            reply_markup=master_menu_keyboard(),
        )
        return

    clients = await asyncio.to_thread(sheets_service.get_all_clients)
    clients_map = {str(c["user_id"]): c for c in clients}

    lines = [f"<b>Ближайшие 7 дней ({len(bookings)}):</b>\n"]
    for b in bookings:
        date_parts = b["date"].split("-")
        fmt_date = f"{date_parts[2]}.{date_parts[1]}"
        status_mark = "✔️" if b["status"] == "confirmed" else "🕐"
        client = clients_map.get(str(b.get("user_id", "")), {})
        client_name = client.get("full_name") or client.get("username") or "Клиент"
        lines.append(
            f"{status_mark} <b>{fmt_date} {b['time']}</b> — {b['service_name']}\n"
            f"   👤 {client_name}"
        )

    await safe_edit(callback, "\n".join(lines), reply_markup=master_menu_keyboard())


# ============ WHO'S COMING SOON (next 2 hours) ============

@router.callback_query(F.data == "master_soon")
async def master_soon(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    data = await state.get_data()
    master_id = data.get("master_id")
    if not master_id:
        await _require_auth(callback, state)
        return

    tz = pytz.timezone(config.TIMEZONE)
    now = datetime.now(tz)
    today = now.strftime("%Y-%m-%d")

    bookings = await asyncio.to_thread(sheets_service.get_bookings_for_master, master_id, today)

    upcoming = []
    for b in bookings:
        try:
            bdt = tz.localize(datetime.strptime(f"{b['date']} {b['time']}", "%Y-%m-%d %H:%M"))
            mins_until = (bdt - now).total_seconds() / 60
            if 0 <= mins_until <= 120:
                upcoming.append((mins_until, b))
        except ValueError:
            continue

    upcoming.sort(key=lambda x: x[0])

    if not upcoming:
        await safe_edit(
            callback,
            "В ближайшие 2 часа клиентов нет.",
            reply_markup=master_menu_keyboard(),
        )
        return

    clients = await asyncio.to_thread(sheets_service.get_all_clients)
    clients_map = {str(c["user_id"]): c for c in clients}

    lines = [f"<b>Скоро придут ({len(upcoming)}):</b>\n"]
    for mins, b in upcoming:
        if mins < 1:
            time_label = "прямо сейчас"
        else:
            time_label = f"через {int(mins)} мин"
        client = clients_map.get(str(b.get("user_id", "")), {})
        client_name = client.get("full_name") or client.get("username") or "Клиент"
        phone = client.get("phone", "")
        lines.append(
            f"🕐 {b['time']} ({time_label})\n"
            f"   {b['service_name']}\n"
            f"   👤 {client_name}" + (f" · {phone}" if phone else "")
        )

    await safe_edit(callback, "\n".join(lines), reply_markup=master_menu_keyboard())


# ============ BLOCK SLOT ============

@router.callback_query(F.data == "master_block_slot")
async def master_block_slot(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    data = await state.get_data()
    master_id = data.get("master_id")
    if not master_id:
        await _require_auth(callback, state)
        return

    await state.set_state(MasterStates.blocking_date)
    kb = await asyncio.to_thread(master_block_dates_keyboard)
    await safe_edit(callback, "Выберите дату для блокировки слота:", reply_markup=kb)


@router.callback_query(F.data.startswith("master_block_date_"))
async def master_block_date(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    data = await state.get_data()
    master_id = data.get("master_id")
    if not master_id:
        await _require_auth(callback, state)
        return

    date_str = callback.data.replace("master_block_date_", "")
    await state.update_data(block_date=date_str)
    await state.set_state(MasterStates.blocking_time)

    date_parts = date_str.split("-")
    fmt = f"{date_parts[2]}.{date_parts[1]}"

    kb = await asyncio.to_thread(master_block_times_keyboard, date_str, master_id)
    await safe_edit(
        callback,
        f"Дата: <b>{fmt}</b>\n\nВыберите слот для блокировки:",
        reply_markup=kb,
    )


@router.callback_query(F.data.startswith("master_block_time_"))
async def master_block_time(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    data = await state.get_data()
    master_id = data.get("master_id")
    block_date = data.get("block_date")
    if not master_id or not block_date:
        await _require_auth(callback, state)
        return

    time_str = callback.data.replace("master_block_time_", "")

    await asyncio.to_thread(sheets_service.add_master_block, master_id, block_date, time_str)

    date_parts = block_date.split("-")
    fmt = f"{date_parts[2]}.{date_parts[1]}"
    await state.set_state(MasterStates.master_menu)

    await safe_edit(
        callback,
        f"✔️ Слот {fmt} {time_str} заблокирован.",
        reply_markup=master_menu_keyboard(),
    )


@router.callback_query(F.data == "noop")
async def noop(callback: CallbackQuery):
    await callback.answer()


# ============ MY BLOCKS ============

@router.callback_query(F.data == "master_my_blocks")
async def master_my_blocks(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    data = await state.get_data()
    master_id = data.get("master_id")
    if not master_id:
        await _require_auth(callback, state)
        return

    blocks = await asyncio.to_thread(sheets_service.get_all_master_blocks, master_id)

    if not blocks:
        await safe_edit(
            callback,
            "У вас нет активных блокировок.",
            reply_markup=master_menu_keyboard(),
        )
        return

    await safe_edit(
        callback,
        f"<b>Ваши блокировки ({len(blocks)}):</b>\nНажмите на слот чтобы разблокировать:",
        reply_markup=master_blocks_list_keyboard(blocks),
    )


@router.callback_query(F.data.startswith("master_unblock_"))
async def master_unblock(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    block_id = callback.data.replace("master_unblock_", "")

    await asyncio.to_thread(sheets_service.remove_master_block, block_id)

    data = await state.get_data()
    master_id = data.get("master_id")

    if master_id:
        blocks = await asyncio.to_thread(sheets_service.get_all_master_blocks, master_id)
        if blocks:
            await safe_edit(
                callback,
                f"✔️ Слот разблокирован.\n\n<b>Ваши блокировки ({len(blocks)}):</b>",
                reply_markup=master_blocks_list_keyboard(blocks),
            )
            return

    await safe_edit(
        callback,
        "✔️ Слот разблокирован. Блокировок больше нет.",
        reply_markup=master_menu_keyboard(),
    )


# ============ HELPER ============

async def _require_auth(callback: CallbackQuery, state: FSMContext):
    """Used when master_id is missing from state (e.g. after bot restart)."""
    await state.clear()
    await callback.message.edit_text(
        "Сессия истекла. Используйте /master для входа в мастер-панель."
    )
