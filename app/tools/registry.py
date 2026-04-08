from app.tools.availability import check_availability
from app.tools.appointments import create_appointment
from app.tools.barber_tools import find_available_slots, list_appointments, suggest_barber

def get_tools():
    return [
        check_availability,
        create_appointment,
        find_available_slots,
        list_appointments,
        suggest_barber,
    ]
