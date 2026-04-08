"""
Tool: create_appointment
Ecosystem: LangChain/LangGraph compatible
"""

from app.tools.contracts import CreateAppointmentInput, CreateAppointmentOutput
from app.data.repositories import AppointmentRepository, BarberRepository, ClientRepository
from app.domain.models import Appointment
from datetime import datetime, timedelta

def create_appointment(input_data: CreateAppointmentInput) -> CreateAppointmentOutput:
	"""
	Creates an appointment if the slot is available and persists it to the database.
	"""
	# Validate that the barber exists
	barber = BarberRepository.get(input_data.barber_id)
	if not barber:
		return CreateAppointmentOutput(success=False, reason="barber_not_found")
	# Validate that the client exists
	client = ClientRepository.get(input_data.client_id)
	if not client:
		return CreateAppointmentOutput(success=False, reason="client_not_found")
	# Check for conflict
	start = input_data.start_datetime
	end = start + timedelta(minutes=input_data.duration_minutes)
	conflict = AppointmentRepository.find_by_barber_and_time(input_data.barber_id, start, end)
	if conflict:
		return CreateAppointmentOutput(success=False, reason="slot_conflict")
	# Create appointment
	appointment_id = f"apt_{input_data.barber_id}_{start.strftime('%Y%m%d%H%M')}"
	appointment = Appointment(
		appointment_id=appointment_id,
		client_id=input_data.client_id,
		barber_id=input_data.barber_id,
		start_datetime=start,
		end_datetime=end,
		status="scheduled"
	)
	AppointmentRepository.create(appointment)
	return CreateAppointmentOutput(
		success=True,
		appointment_id=appointment_id,
		barber_id=input_data.barber_id,
		start_datetime=start
	)