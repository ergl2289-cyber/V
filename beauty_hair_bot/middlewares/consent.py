import asyncio
from typing import Any, Awaitable, Callable, Dict, Set

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message

from services import sheets_service
from keyboards.inline import consent_keyboard
import config

# In-memory cache of user IDs who have already given consent.
# Avoids a Google Sheets round-trip on every button press.
_consent_cache: Set[int] = set()


def mark_consented(user_id: int) -> None:
    """Call this after a user gives consent so the cache is updated immediately."""
    _consent_cache.add(user_id)


class ConsentMiddleware(BaseMiddleware):
    """Middleware that checks if user has given consent before booking."""

    async def __call__(
        self,
        handler: Callable[[Message | CallbackQuery, Dict[str, Any]], Awaitable[Any]],
        event: Message | CallbackQuery,
        data: Dict[str, Any],
    ) -> Any:
        # Skip consent check for /start, /admin, consent callbacks
        if isinstance(event, Message):
            if event.text and event.text.startswith(("/start", "/admin", "/master", "/help")):
                return await handler(event, data)

        if isinstance(event, CallbackQuery):
            if event.data and event.data.startswith(("consent_", "admin_")):
                return await handler(event, data)

        user_id = event.from_user.id

        # Fast path: already cached in memory — no Sheets call needed
        if user_id in _consent_cache:
            return await handler(event, data)

        # Slow path: check Google Sheets (only happens once per user per bot restart)
        has_consent = await asyncio.to_thread(sheets_service.has_consent, user_id)
        if has_consent:
            _consent_cache.add(user_id)
            return await handler(event, data)

        # No consent — show prompt
        text = (
            f"Добро пожаловать в <b>{config.SALON_NAME}</b>!\n\n"
            "Для записи нам потребуется ваш номер телефона и имя.\n\n"
            "Нажимая «Согласен», вы даёте согласие на обработку "
            "персональных данных в соответствии с Политикой "
            "конфиденциальности."
        )
        if isinstance(event, CallbackQuery):
            await event.answer()
            await event.message.answer(text, reply_markup=consent_keyboard(), parse_mode="HTML")
        else:
            await event.answer(text, reply_markup=consent_keyboard(), parse_mode="HTML")
        return
