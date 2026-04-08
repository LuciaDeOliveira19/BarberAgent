"""
Tool: update_appointment / reschedule_appointment
Ecosystem: LangChain/LangGraph compatible
"""

from app.tools.contracts import UpdateAppointmentInput, UpdateAppointmentOutput
from app.data.repositories import AppointmentRepository
from datetime import timedelta

def update_appointment(input_data: UpdateAppointmentInput) -> UpdateAppointmentOutput:
    """
    Updates the appointment time if the slot is available.
    """
    appt = AppointmentRepository.get(input_data.appointment_id)
    if not appt:
        return UpdateAppointmentOutput(success=False, reason="appointment_not_found")
    # Check for conflict
    start = input_data.new_start_datetime
    end = start + timedelta(minutes=input_data.duration_minutes)
    conflict = AppointmentRepository.find_by_barber_and_time(appt.barber_id, start, end)
    if conflict and conflict.appointment_id != appt.appointment_id:
        return UpdateAppointmentOutput(success=False, reason="slot_conflict")
    # Update in DB
    AppointmentRepository.update_time(appt.appointment_id, start, end)
    return UpdateAppointmentOutput(success=True, appointment_id=appt.appointment_id, new_start_datetime=start)
