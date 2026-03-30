from aiogram.fsm.state import State, StatesGroup


class BookingStates(StatesGroup):
    choosing_service = State()
    choosing_master = State()
    choosing_date = State()
    choosing_time = State()
    entering_name = State()
    entering_phone = State()
    confirming = State()


class AdminStates(StatesGroup):
    admin_menu = State()
    choosing_close_date = State()
    choosing_close_reason = State()
    entering_custom_reason = State()
    choosing_open_date = State()
    changing_hours_date = State()
    changing_hours_start = State()
    changing_hours_end = State()
    choosing_client_for_trust = State()
    entering_new_master_name = State()
    selecting_master_services = State()


class MasterStates(StatesGroup):
    master_menu = State()
    entering_name = State()
    selecting_services = State()
    blocking_date = State()
    blocking_time = State()
