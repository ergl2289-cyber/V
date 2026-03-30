import asyncio
from aiogram import Router, F, Bot
from aiogram.types import Message, CallbackQuery, ReplyKeyboardMarkup, KeyboardButton, ReplyKeyboardRemove
from aiogram.fsm.context import FSMContext
from aiogram.exceptions import TelegramBadRequest

from states.booking import BookingStates
from keyboards.inline import (
    services_keyboard, masters_keyboard, dates_keyboard,
    time_slots_keyboard, confirm_booking_keyboard, main_menu_keyboard,
    cancel_booking_client_keyboard, rebook_keyboard,
)
from services import sheets_service, calendar_service
from services.scheduler import get_masters_for_service, is_day_available
from utils.helpers import format_booking_summary, format_booking_for_admin
import config

router = Router()


async def safe_edit(callback: CallbackQuery, text: str, **kwargs):
    """Edit message, ignoring 'message is not modified' errors."""
    try:
        await callback.message.edit_text(text, **kwargs)
    except TelegramBadRequest as e:
        if "message is not modified" not in str(e):
            raise


# ============ START BOOKING ============

@router.callback_query(F.data == "book")
async def start_booking(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await state.set_state(BookingStates.choosing_service)
    await safe_edit(callback, "Выберите услугу:", reply_markup=services_keyboard())


# ============ STEP 1: Choose service ============

@router.callback_query(F.data.startswith("service_"), BookingStates.choosing_service)
async def choose_service(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    service_id = callback.data.replace("service_", "")
    if service_id not in config.SERVICES:
        return

    await state.update_data(service_id=service_id)
    await state.set_state(BookingStates.choosing_master)

    kb = await asyncio.to_thread(masters_keyboard, service_id)
    await safe_edit(
        callback,
        f"Вы выбрали: <b>{config.SERVICES[service_id]['name']}</b>\n\nВыберите мастера:",
        reply_markup=kb,
    )


@router.callback_query(F.data == "back_to_services")
async def back_to_services(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await state.set_state(BookingStates.choosing_service)
    await safe_edit(callback, "Выберите услугу:", reply_markup=services_keyboard())


# ============ STEP 2: Choose master ============

@router.callback_query(F.data.startswith("master_"), BookingStates.choosing_master)
async def choose_master(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    master_id = callback.data.replace("master_", "")
    if master_id not in config.MASTERS:
        return

    master_name = config.MASTERS[master_id]["name"]
    await state.update_data(master_id=master_id, master_name=master_name)
    await state.set_state(BookingStates.choosing_date)

    await safe_edit(callback, "Загружаю даты...")
    kb = await asyncio.to_thread(dates_keyboard)
    await safe_edit(
        callback,
        f"👤 Мастер: <b>{master_name}</b>\n\nВыберите дату:",
        reply_markup=kb,
    )


@router.callback_query(F.data == "back_to_masters")
async def back_to_masters(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    data = await state.get_data()
    service_id = data.get("service_id")
    await state.set_state(BookingStates.choosing_master)
    kb = await asyncio.to_thread(masters_keyboard, service_id)
    await safe_edit(callback, "Выберите мастера:", reply_markup=kb)


# ============ STEP 3: Choose date ============

@router.callback_query(F.data.startswith("date_closed_"))
async def closed_date_clicked(callback: CallbackQuery):
    date_str = callback.data.replace("date_closed_", "")
    available, reason = await asyncio.to_thread(is_day_available, date_str)
    await callback.answer(reason or "Этот день недоступен", show_alert=True)


@router.callback_query(F.data.startswith("date_"), BookingStates.choosing_date)
async def choose_date(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    date_str = callback.data.replace("date_", "")
    data = await state.get_data()
    service_id = data.get("service_id")
    duration = config.SERVICES[service_id]["duration"]

    await state.update_data(date=date_str)
    await state.set_state(BookingStates.choosing_time)

    date_parts = date_str.split("-")
    formatted = f"{date_parts[2]}.{date_parts[1]}.{date_parts[0]}"

    # Build time slots in thread (reads from Sheets)
    kb = await asyncio.to_thread(time_slots_keyboard, date_str, duration)

    await safe_edit(
        callback,
        f"Дата: <b>{formatted}</b>\n\nВыберите время:",
        reply_markup=kb,
    )


@router.callback_query(F.data == "back_to_dates")
async def back_to_dates(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await state.set_state(BookingStates.choosing_date)
    kb = await asyncio.to_thread(dates_keyboard)
    await safe_edit(callback, "Выберите дату:", reply_markup=kb)


@router.callback_query(F.data == "no_slots")
async def no_slots(callback: CallbackQuery):
    await callback.answer("Нет свободных слотов на эту дату. Выберите другой день.", show_alert=True)


# ============ STEP 4: Choose time ============

@router.callback_query(F.data.startswith("time_"), BookingStates.choosing_time)
async def choose_time(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    time_str = callback.data.replace("time_", "")
    await state.update_data(time=time_str)
    await state.set_state(BookingStates.entering_name)

    await safe_edit(
        callback,
        f"🕐 Время: <b>{time_str}</b>\n\nВведите ваше имя:",
    )


# ============ STEP 5: Enter name ============

@router.message(BookingStates.entering_name)
async def enter_name(message: Message, state: FSMContext):
    name = message.text.strip()
    if len(name) < 2:
        await message.answer("Пожалуйста, введите корректное имя (минимум 2 символа):")
        return

    await state.update_data(client_name=name)
    await state.set_state(BookingStates.entering_phone)

    keyboard = ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="📞 Отправить номер", request_contact=True)]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )
    await message.answer(
        f"👤 Имя: <b>{name}</b>\n\n"
        "Отправьте ваш номер телефона (кнопкой ниже или введите вручную):",
        reply_markup=keyboard,
    )


# ============ STEP 6: Enter phone ============

@router.message(BookingStates.entering_phone, F.contact)
async def enter_phone_contact(message: Message, state: FSMContext, bot: Bot):
    await _process_phone(message, state, message.contact.phone_number, bot)


@router.message(BookingStates.entering_phone)
async def enter_phone_text(message: Message, state: FSMContext, bot: Bot):
    phone = message.text.strip()
    clean = phone.replace("+", "").replace(" ", "").replace("-", "").replace("(", "").replace(")", "")
    if not clean.isdigit() or len(clean) < 10:
        await message.answer("Пожалуйста, введите корректный номер телефона:")
        return
    await _process_phone(message, state, phone, bot)


async def _process_phone(message: Message, state: FSMContext, phone: str, bot: Bot):
    await state.update_data(phone=phone)
    user_id = message.from_user.id
    data = await state.get_data()

    # Save in thread
    await asyncio.to_thread(sheets_service.update_client_info, user_id, data["client_name"], phone)

    await state.set_state(BookingStates.confirming)

    summary = format_booking_summary(
        data["service_id"], data["master_name"],
        data["date"], data["time"]
    )

    del_msg = await message.answer(".", reply_markup=ReplyKeyboardRemove())
    await del_msg.delete()
    await message.answer(
        f"{summary}\n\n"
        f"👤 Имя: {data['client_name']}\n"
        f"📞 Телефон: {phone}\n\n"
        "Всё верно?",
        reply_markup=confirm_booking_keyboard(),
    )


# ============ STEP 7: Confirm ============

@router.callback_query(F.data == "confirm_booking", BookingStates.confirming)
async def confirm_booking(callback: CallbackQuery, state: FSMContext, bot: Bot):
    await callback.answer()
    data = await state.get_data()
    user_id = callback.from_user.id
    service = config.SERVICES[data["service_id"]]

    # Show loading message
    await safe_edit(callback, "🕐 Создаём запись...")

    summary_text = f"{service['name']} — {data['master_name']}"
    description = (
        f"Клиент: {data['client_name']}\n"
        f"Телефон: {data['phone']}\n"
        f"Username: @{callback.from_user.username or 'нет'}\n"
        f"Услуга: {service['name']}\n"
        f"Цена: {service['price']} ₽\n"
        f"Статус: Подтверждена"
    )

    # Create calendar event in thread
    import logging
    event_id = None
    try:
        event_id = await asyncio.to_thread(
            calendar_service.create_event,
            summary=summary_text,
            description=description,
            date_str=data["date"],
            time_str=data["time"],
            duration_min=service["duration"],
            color_id=calendar_service.COLOR_GREEN,
        )
    except Exception as e:
        logging.getLogger(__name__).error(f"Calendar create_event error: {e}")

    # Save booking — always confirmed
    booking_id = await asyncio.to_thread(
        sheets_service.create_booking,
        user_id=user_id,
        master_id=data["master_id"],
        master_name=data["master_name"],
        service_id=data["service_id"],
        service_name=service["name"],
        date=data["date"],
        time=data["time"],
        price=service["price"],
        status="confirmed",
        gcal_event_id=event_id,
    )

    date_parts = data["date"].split("-")
    formatted_date = f"{date_parts[2]}.{date_parts[1]}.{date_parts[0]}"

    await safe_edit(
        callback,
        f"✔️ Запись #{booking_id} подтверждена!\n\n"
        f"{service['name']}\n"
        f"👤 Мастер: {data['master_name']}\n"
        f"🕐 {formatted_date} в {data['time']}\n"
        f"{config.SALON_ADDRESS}\n\n"
        "До встречи!",
        reply_markup=main_menu_keyboard(),
    )

    # Notify admin (informational, no confirm/reject buttons)
    from keyboards.inline import admin_cancel_booking_keyboard
    from handlers.admin import get_admin_ids
    admin_text = (
        f"Новая запись #{booking_id}\n\n"
        f"{service['name']}\n"
        f"👤 Мастер: {data['master_name']}\n"
        f"🕐 {formatted_date} в {data['time']}\n"
        f"Клиент: {data['client_name']}\n"
        f"📞 {data['phone']}"
    )
    for admin_id in get_admin_ids():
        try:
            await bot.send_message(
                admin_id, admin_text,
                reply_markup=admin_cancel_booking_keyboard(booking_id),
            )
        except Exception:
            pass

    # Notify master (always, regardless of trusted status)
    master_tg_id = await asyncio.to_thread(
        sheets_service.get_telegram_id_for_master, data["master_id"]
    )
    if master_tg_id:
        date_parts = data["date"].split("-")
        formatted_date = f"{date_parts[2]}.{date_parts[1]}.{date_parts[0]}"
        client_name = data.get("client_name", "")
        phone = data.get("phone", "")
        try:
            await bot.send_message(
                master_tg_id,
                f"🔐 Новая запись\n\n"
                f"<b>{service['name']}</b>\n"
                f"🕐 {formatted_date} в {data['time']}\n"
                f"👤 {client_name} · {phone}",
            )
        except Exception:
            pass

    await state.clear()


@router.callback_query(F.data == "cancel_booking", BookingStates.confirming)
async def cancel_booking(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await state.clear()
    await safe_edit(
        callback,
        "Запись отменена.\n\nВыберите действие:",
        reply_markup=main_menu_keyboard(),
    )


# ============ MY BOOKINGS ============

@router.callback_query(F.data == "my_bookings")
async def my_bookings(callback: CallbackQuery):
    await callback.answer()
    user_id = callback.from_user.id

    bookings = await asyncio.to_thread(sheets_service.get_user_bookings, user_id)

    if not bookings:
        await safe_edit(
            callback,
            "У вас нет предстоящих записей.",
            reply_markup=main_menu_keyboard(),
        )
        return

    # Show header
    await safe_edit(
        callback,
        f"<b>Ваши записи ({len(bookings)}):</b>\n\nВыберите запись, чтобы отменить:",
        reply_markup=main_menu_keyboard(),
    )

    # Send each booking as a separate message with cancel button
    for b in bookings:
        date_parts = b["date"].split("-")
        formatted_date = f"{date_parts[2]}.{date_parts[1]}.{date_parts[0]}"
        status_emoji = "✔️" if b["status"] == "confirmed" else "🕐"
        status_text = "Подтверждена" if b["status"] == "confirmed" else "Ожидает подтверждения"

        text = (
            f"{status_emoji} <b>{b['service_name']}</b>\n"
            f"👤 Мастер: {b['master_name']}\n"
            f"🕐 {formatted_date} в {b['time']}\n"
            f"{b['price']} ₽\n"
            f"Статус: {status_text}"
        )

        from keyboards.inline import cancel_booking_client_keyboard
        await callback.message.answer(
            text,
            reply_markup=cancel_booking_client_keyboard(str(b["id"])),
        )


# ============ CLIENT CANCEL BOOKING ============

@router.callback_query(F.data.startswith("client_cancel_"))
async def client_cancel_booking(callback: CallbackQuery, bot: Bot):
    await callback.answer()
    booking_id = callback.data.replace("client_cancel_", "")

    booking = await asyncio.to_thread(sheets_service.get_booking, booking_id)
    if not booking:
        return

    if booking.get("gcal_event_id"):
        await asyncio.to_thread(calendar_service.delete_event, booking["gcal_event_id"])

    await asyncio.to_thread(sheets_service.update_booking_status, booking_id, "cancelled_by_client")

    await safe_edit(
        callback,
        f"Запись #{booking_id} отменена.\n\nХотите записаться на другое время?",
        reply_markup=rebook_keyboard(),
    )

    # Notify master about cancellation
    master_id = booking.get("master_id", "")
    if master_id:
        master_tg_id = await asyncio.to_thread(
            sheets_service.get_telegram_id_for_master, master_id
        )
        if master_tg_id:
            date_parts = booking.get("date", "").split("-")
            fmt_date = f"{date_parts[2]}.{date_parts[1]}" if len(date_parts) == 3 else booking.get("date", "")
            try:
                await bot.send_message(
                    master_tg_id,
                    f"✖️ Клиент отменил запись\n\n"
                    f"<b>{booking.get('service_name', '')}</b>\n"
                    f"🕐 {fmt_date} в {booking.get('time', '')}",
                )
            except Exception:
                pass
