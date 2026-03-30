import config


def format_price(price: int) -> str:
    """Format price with spaces: 1000 -> 1 000"""
    return f"{price:,}".replace(",", " ")


def format_booking_summary(service_id: str, master_name: str,
                           date_str: str, time_str: str) -> str:
    """Format booking details for display."""
    service = config.SERVICES[service_id]
    date_parts = date_str.split("-")
    formatted_date = f"{date_parts[2]}.{date_parts[1]}.{date_parts[0]}"

    return (
        f"*Детали записи:*\n\n"
        f"Услуга: {service['name']}\n"
        f"👤 Мастер: {master_name}\n"
        f"🕐 Дата: {formatted_date}\n"
        f"🕐 Время: {time_str}\n"
        f"Стоимость: {format_price(service['price'])} ₽\n"
        f"Длительность: {service['duration']} мин"
    )


def format_booking_for_admin(booking: dict) -> str:
    """Format booking details for admin notification."""
    date_parts = booking["date"].split("-")
    formatted_date = f"{date_parts[2]}.{date_parts[1]}.{date_parts[0]}"

    client_info = ""
    from services import sheets_service
    client = sheets_service.get_client(int(booking["user_id"]))
    if client:
        client_info = (
            f"👤 Клиент: {client.get('full_name', 'Не указано')}\n"
            f"📞 Телефон: {client.get('phone', 'Не указано')}\n"
            f"Username: @{client.get('username', 'нет')}\n"
        )
        if str(client.get("is_trusted", "")).upper() == "TRUE":
            client_info += "⭐️ Постоянный клиент\n"

    return (
        f"*Новая запись #{booking['id']}*\n\n"
        f"{client_info}\n"
        f"Услуга: {booking['service_name']}\n"
        f"👤 Мастер: {booking['master_name']}\n"
        f"🕐 Дата: {formatted_date}\n"
        f"🕐 Время: {booking['time']}\n"
        f"Стоимость: {booking['price']} ₽"
    )
