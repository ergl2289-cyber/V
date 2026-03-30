import asyncio

from aiogram import Router, F
from aiogram.filters import CommandStart
from aiogram.types import Message, CallbackQuery
from aiogram.fsm.context import FSMContext

from keyboards.inline import consent_keyboard, main_menu_keyboard
from services import sheets_service
from middlewares.consent import mark_consented
import config

router = Router()


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    user_id = message.from_user.id

    has_consent = await asyncio.to_thread(sheets_service.has_consent, user_id)
    if has_consent:
        mark_consented(user_id)  # warm up cache
        await message.answer(
            f"Добро пожаловать в <b>{config.SALON_NAME}</b>!\n\n"
            f"{config.SALON_ADDRESS}\n"
            f"📞 {config.SALON_PHONE} ({config.SALON_CONTACT_NAME})\n\n"
            "Выберите действие:",
            reply_markup=main_menu_keyboard(),
            parse_mode="HTML",
        )
    else:
        await message.answer(
            f"Добро пожаловать в <b>{config.SALON_NAME}</b>!\n\n"
            f"{config.SALON_ADDRESS}\n\n"
            "Мы рады предложить вам онлайн-запись на наши услуги.\n\n"
            "Для записи нам потребуется ваш номер телефона и имя. "
            "Нажимая «Согласен», вы даёте согласие на обработку "
            "персональных данных в соответствии с Политикой "
            "конфиденциальности.\n\n"
            "Без согласия вы можете записаться по телефону:\n"
            f"📞 {config.SALON_PHONE} ({config.SALON_CONTACT_NAME})",
            reply_markup=consent_keyboard(),
            parse_mode="HTML",
        )


@router.callback_query(F.data == "consent_agree")
async def consent_agree(callback: CallbackQuery):
    await callback.answer()
    user_id = callback.from_user.id
    username = callback.from_user.username or ""

    # Save to Sheets in thread, then warm up in-memory cache
    await asyncio.to_thread(sheets_service.save_consent, user_id, username)
    mark_consented(user_id)

    await callback.message.edit_text(
        f"✔️ Спасибо! Согласие принято.\n\n"
        f"Добро пожаловать в <b>{config.SALON_NAME}</b>!\n\n"
        "Выберите действие:",
        reply_markup=main_menu_keyboard(),
        parse_mode="HTML",
    )


@router.callback_query(F.data == "consent_disagree")
async def consent_disagree(callback: CallbackQuery):
    await callback.answer()
    await callback.message.edit_text(
        "Мы уважаем ваш выбор. Без согласия на обработку "
        "персональных данных онлайн-запись недоступна.\n\n"
        "Вы всегда можете записаться по телефону:\n"
        f"📞 {config.SALON_PHONE} ({config.SALON_CONTACT_NAME})\n"
        f"📞 WhatsApp: {config.SALON_WHATSAPP}\n\n"
        "Чтобы дать согласие позже, отправьте /start",
        parse_mode="HTML",
    )


@router.callback_query(F.data == "back_to_menu")
async def back_to_menu(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await state.clear()
    await callback.message.edit_text(
        f"<b>{config.SALON_NAME}</b>\n\nВыберите действие:",
        reply_markup=main_menu_keyboard(),
        parse_mode="HTML",
    )
