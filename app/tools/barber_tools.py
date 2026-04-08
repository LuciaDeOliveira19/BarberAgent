"""
Tool: find_available_slots, list_appointments, suggest_barber
Ecosystem: LangChain/LangGraph compatible
"""

from datetime import datetime, timedelta, time
from app.tools.contracts import (
	FindAvailableSlotsInput, FindAvailableSlotsOutput, SlotInfo,
	ListAppointmentsInput, ListAppointmentsOutput, AppointmentInfo,
	SuggestBarberInput, SuggestBarberOutput
)
from app.data.repositories import AppointmentRepository, BarberRepository

def find_available_slots(input_data: FindAvailableSlotsInput) -> FindAvailableSlotsOutput:
	"""
	Returns available slots for a barber or all barbers (real, persistent).
	"""
	slots = []
	barbers = []
	if input_data.barber_id:
		barber = BarberRepository.get(input_data.barber_id)
		if barber:
			barbers = [barber]
	else:
		barbers = BarberRepository.list()
	# Define working hours range and apply time_range if applicable
	work_start = time(10, 0)
	work_end = time(19, 0)
	if input_data.time_range == "morning":
		work_start = time(10, 0)
		work_end = time(13, 0)
	elif input_data.time_range == "afternoon":
		work_start = time(13, 0)
		work_end = time(17, 0)
	elif input_data.time_range == "evening":
		work_start = time(17, 0)
		work_end = time(19, 0)
	duration = timedelta(minutes=input_data.duration_minutes)
	from datetime import datetime as _now_dt
	now = _now_dt.now()
	if input_data.date.date() < now.date():
		return FindAvailableSlotsOutput(slots=[])
	is_today = input_data.date.date() == now.date()
	for barber in barbers:
		busy = AppointmentRepository.list_by_barber_and_date(barber.barber_id, input_data.date)
		busy_slots = [(a.start_datetime, a.end_datetime) for a in busy]
		if input_data.start_time:
			try:
				hora, minuto = map(int, input_data.start_time.split(":"))
				current = input_data.date.replace(hour=hora, minute=minuto, second=0, microsecond=0)
				end_of_day = input_data.date.replace(hour=work_end.hour, minute=0, second=0, microsecond=0)
				if is_today and current <= now:
					pass
				elif current + duration <= end_of_day:
					conflict = False
					for b_start, b_end in busy_slots:
						if not (current + duration <= b_start or current >= b_end):
							conflict = True
							break
					if not conflict:
						slots.append(SlotInfo(barber_id=barber.barber_id, barber_name=barber.name, start_datetime=current))
			except Exception:
				pass
		else:
			current = input_data.date.replace(hour=work_start.hour, minute=0, second=0, microsecond=0)
			end_of_day = input_data.date.replace(hour=work_end.hour, minute=0, second=0, microsecond=0)
			while current + duration <= end_of_day:
				if is_today and current <= now:
					current += duration
					continue
				conflict = False
				for b_start, b_end in busy_slots:
					if not (current + duration <= b_start or current >= b_end):
						conflict = True
						break
				if not conflict:
					slots.append(SlotInfo(barber_id=barber.barber_id, barber_name=barber.name, start_datetime=current))
				current += duration
	return FindAvailableSlotsOutput(slots=slots)

def list_appointments(input_data: ListAppointmentsInput) -> ListAppointmentsOutput:
	"""
	Lists real appointments for a client and/or barber.
	"""
	appointments = []
	if input_data.client_id and input_data.barber_id:
		# Filter by both
		all_appts = AppointmentRepository.list_by_client(input_data.client_id)
		appointments = [a for a in all_appts if a.barber_id == input_data.barber_id]
	elif input_data.client_id:
		appointments = AppointmentRepository.list_by_client(input_data.client_id)
	elif input_data.barber_id:
		# All appointments for that barber
		if input_data.date:
			appointments = AppointmentRepository.list_by_barber_and_date(input_data.barber_id, input_data.date)
		else:
			appointments = AppointmentRepository.list_by_barber(input_data.barber_id)
	# Convert to AppointmentInfo
	appt_infos = [
		AppointmentInfo(
			appointment_id=a.appointment_id,
			client_id=a.client_id,
			barber_id=a.barber_id,
			start_datetime=a.start_datetime,
			end_datetime=a.end_datetime,
			status=a.status
		) for a in appointments
	]
	return ListAppointmentsOutput(appointments=appt_infos)

def suggest_barber(input_data: SuggestBarberInput) -> SuggestBarberOutput:
	"""
	Suggests the barber with the most real availability for the given date.
	"""
	barbers = BarberRepository.list()
	max_slots = -1
	best_barber = None
	best_slots = []
	duration = input_data.duration_minutes
	for barber in barbers:
		slots = find_available_slots(FindAvailableSlotsInput(barber_id=barber.barber_id, date=input_data.date, duration_minutes=duration)).slots
		if len(slots) > max_slots:
			max_slots = len(slots)
			best_barber = barber
			best_slots = slots
	return SuggestBarberOutput(
		barber_id=best_barber.barber_id if best_barber else None,
		barber_name=best_barber.name if best_barber else None,
		available_slots=[s.start_datetime for s in best_slots]
	)