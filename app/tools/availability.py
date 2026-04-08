"""
Tool: check_availability
Ecosystem: LangChain/LangGraph compatible
"""

from datetime import timedelta
from app.tools.contracts import CheckAvailabilityInput, CheckAvailabilityOutput
from app.data.repositories import AppointmentRepository, BarberRepository

def check_availability(input_data: CheckAvailabilityInput) -> CheckAvailabilityOutput:
	"""
	Checks whether the barber is available at the requested time (real, persistent).
	"""
	# Validate working hours (10 to 19)
	if input_data.start_datetime.hour < 10 or input_data.start_datetime.hour >= 19:
		return CheckAvailabilityOutput(
			available=False,
			reason="out_of_hours",
			alternatives=[]
		)
	# Validate that the barber exists
	barber = BarberRepository.get(input_data.barber_id)
	if not barber:
		return CheckAvailabilityOutput(
			available=False,
			reason="barber_not_found",
			alternatives=[]
		)
	# Find real conflict
	start = input_data.start_datetime
	end = start + timedelta(minutes=input_data.duration_minutes)
	conflict = AppointmentRepository.find_by_barber_and_time(input_data.barber_id, start, end)
	if conflict:
		# Find alternatives (next 2 free hours)
		alternatives = []
		for i in range(1, 3):
			alt_start = start + timedelta(hours=i)
			alt_end = alt_start + timedelta(minutes=input_data.duration_minutes)
			if not AppointmentRepository.find_by_barber_and_time(input_data.barber_id, alt_start, alt_end):
				alternatives.append(alt_start)
		return CheckAvailabilityOutput(
			available=False,
			reason="slot_conflict",
			conflicting_appointment_id=conflict.appointment_id,
			alternatives=alternatives
		)
	# Available
	return CheckAvailabilityOutput(available=True)