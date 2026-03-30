import asyncio
from datetime import datetime, timedelta
import pytz
import logging

from services import sheets_service
from keyboards.inline import cancel_booking_client_keyboard
import config

logger = logging.getLogger(__name__)

# Track which reminders we've already sent (booking_id, reminder_type)
_sent_reminders: set[tuple[str, str]] = set()


async def check_and_send_reminders(bot):
    """Check for upcoming bookings and send reminders."""
    tz = pytz.timezone(config.TIMEZONE)
    now = datetime.now(tz)

    try:
        bookings = sheets_service.get_confirmed_upcoming_bookings()
    except Exception as e:
        logger.error(f"Error fetching bookings for reminders: {e}")
        return

    for booking in bookings:
        booking_id = str(booking.get("id", ""))
        date_str = booking.get("date", "")
        time_str = str(booking.get("time", ""))

        if not date_str or not time_str:
            continue

        try:
            # Ensure time_str has proper format
            if ":" not in time_str:
                continue
            booking_dt = datetime.strptime(f"{date_str} {time_str}", "%Y-%m-%d %H:%M")
            booking_dt = tz.localize(booking_dt)
        except ValueError:
            continue

        hours_until = (booking_dt - now).total_seconds() / 3600

        # 24-hour reminder (between 23 and 25 hours before)
        if 23 <= hours_until <= 25:
            key = (booking_id, "24h")
            if key not in _sent_reminders:
                _sent_reminders.add(key)
                date_parts = date_str.split("-")
                formatted_date = f"{date_parts[2]}.{date_parts[1]}.{date_parts[0]}"
                try:
                    await bot.send_message(
                        int(booking["user_id"]),
                        f"Напоминание!\n\n"
                        f"Завтра в *{time_str}* вы записаны:\n"
                        f"{booking['service_name']}\n"
                        f"👤 Мастер: {booking['master_name']}\n"
                        f"🕐 {formatted_date}\n"
                        f"{config.SALON_ADDRESS}\n\n"
                        "Если нужно отменить — нажмите кнопку ниже.",
                        reply_markup=cancel_booking_client_keyboard(booking_id),
                        parse_mode="Markdown",
                    )
                except Exception as e:
                    logger.error(f"Failed to send 24h reminder for booking {booking_id}: {e}")

        # 2-hour reminder (between 1.5 and 2.5 hours before)
        elif 1.5 <= hours_until <= 2.5:
            key = (booking_id, "2h")
            if key not in _sent_reminders:
                _sent_reminders.add(key)
                try:
                    await bot.send_message(
                        int(booking["user_id"]),
                        f"🕐 Через 2 часа вас ждёт *{booking['master_name']}* "
                        f"в {config.SALON_NAME}!\n\n"
                        f"{booking['service_name']}\n"
                        f"{config.SALON_ADDRESS}\n\n"
                        "До встречи!",
                        parse_mode="Markdown",
                    )
                except Exception as e:
                    logger.error(f"Failed to send 2h reminder for booking {booking_id}: {e}")

        # 10-minute reminder to master (between 8 and 12 minutes before)
        minutes_until = hours_until * 60
        if 8 <= minutes_until <= 12:
            key = (booking_id, "10m_master")
            if key not in _sent_reminders:
                _sent_reminders.add(key)
                master_id = booking.get("master_id", "")
                if master_id:
                    try:
                        master_tg_id = sheets_service.get_telegram_id_for_master(master_id)
                        if master_tg_id:
                            date_parts = date_str.split("-")
                            fmt_date = f"{date_parts[2]}.{date_parts[1]}"
                            client_info = sheets_service.get_client(int(booking.get("user_id", 0)))
                            client_name = (client_info or {}).get("full_name") or (client_info or {}).get("username") or "Клиент"
                            phone = (client_info or {}).get("phone", "")
                            await bot.send_message(
                                master_tg_id,
                                f"🕐 Через 10 минут клиент!\n\n"
                                f"<b>{booking['service_name']}</b>\n"
                                f"{fmt_date} в {time_str}\n"
                                f"👤 {client_name} · {phone}",
                            )
                    except Exception as e:
                        logger.error(f"Failed to send 10m master reminder for booking {booking_id}: {e}")


async def reminder_loop(bot):
    """Background task that checks for reminders every 30 minutes."""
    while True:
        try:
            await check_and_send_reminders(bot)
        except Exception as e:
            logger.error(f"Reminder loop error: {e}")
        await asyncio.sleep(300)  # 5 minutes (needed for 10-min master reminders)
