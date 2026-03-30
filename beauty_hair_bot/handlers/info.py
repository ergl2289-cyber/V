from aiogram import Router, F
from aiogram.types import CallbackQuery

from keyboards.inline import main_menu_keyboard
from utils.helpers import format_price
import config

router = Router()


@router.callback_query(F.data == "price_list")
async def price_list(callback: CallbackQuery):
    text = f"*Прайс-лист {config.SALON_NAME}*\n\n"

    for sid, s in config.SERVICES.items():
        text += f"{s['name']} — *{format_price(s['price'])} ₽* ({s['duration']} мин)\n"

    text += (
        f"\n{config.SALON_ADDRESS}\n"
        f"📞 {config.SALON_PHONE} ({config.SALON_CONTACT_NAME})"
    )

    await callback.message.edit_text(
        text, reply_markup=main_menu_keyboard(), parse_mode="Markdown",
    )
    await callback.answer()


@router.callback_query(F.data == "contacts")
async def contacts(callback: CallbackQuery):
    text = (
        f"*{config.SALON_NAME}*\n\n"
        f"Адрес: {config.SALON_ADDRESS}\n"
        f"📞 Телефон: {config.SALON_PHONE}\n"
        f"Контакт: {config.SALON_CONTACT_NAME}\n"
        f"📞 WhatsApp: {config.SALON_PHONE}\n\n"
        f"🕐 Режим работы: {config.WORK_START_HOUR}:00 — {config.WORK_END_HOUR}:00\n"
        "Ежедневно (кроме праздников)\n\n"
        "Мастера:\n"
    )

    for mid, m in config.MASTERS.items():
        spec = "все услуги" if m["services"] is None else "колористика"
        text += f"  👤 {m['name']} — {spec}\n"

    await callback.message.edit_text(
        text, reply_markup=main_menu_keyboard(), parse_mode="Markdown",
    )
    await callback.answer()
