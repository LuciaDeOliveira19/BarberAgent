from app.data.repositories import init_db, BarberRepository, ClientRepository, AppointmentRepository
from app.domain.models import Barber, Client, Appointment
from datetime import datetime, timedelta

def seed_if_empty():
	# Barbers
	if not BarberRepository.list():
		barbers = [
			Barber(barber_id="juan", name="Juan"),
			Barber(barber_id="ana", name="Ana"),
			Barber(barber_id="luis", name="Luis")
		]
		for b in barbers:
			BarberRepository.create(b)

	# Clients
	if not ClientRepository.list():
		clients = [
			Client(client_id="cli_1", name="Carlos", email="carlos@mail.com"),
			Client(client_id="cli_2", name="Maria", email="maria@mail.com")
		]
		for c in clients:
			ClientRepository.create(c)

	# Appointments
	if not AppointmentRepository.list_by_client("cli_1"):
		appt = Appointment(
			appointment_id="apt_juan_202604061500",
			client_id="cli_1",
			barber_id="juan",
			start_datetime=datetime(2026, 4, 6, 15, 0),
			end_datetime=datetime(2026, 4, 6, 16, 0),
			status="scheduled"
		)
		AppointmentRepository.create(appt)

		# More appointments to test availability
		appointments = [
			# Today
			Appointment(
				appointment_id="apt_ana_202604061000",
				client_id="cli_2",
				barber_id="ana",
				start_datetime=datetime(2026, 4, 6, 10, 0),
				end_datetime=datetime(2026, 4, 6, 11, 0),
				status="scheduled"
			),
			Appointment(
				appointment_id="apt_luis_202604061200",
				client_id="cli_1",
				barber_id="luis",
				start_datetime=datetime(2026, 4, 6, 12, 0),
				end_datetime=datetime(2026, 4, 6, 13, 0),
				status="scheduled"
			),
			# Tomorrow
			Appointment(
				appointment_id="apt_juan_202604071000",
				client_id="cli_2",
				barber_id="juan",
				start_datetime=datetime(2026, 4, 7, 10, 0),
				end_datetime=datetime(2026, 4, 7, 11, 0),
				status="scheduled"
			),
			Appointment(
				appointment_id="apt_ana_202604071200",
				client_id="cli_1",
				barber_id="ana",
				start_datetime=datetime(2026, 4, 7, 12, 0),
				end_datetime=datetime(2026, 4, 7, 13, 0),
				status="scheduled"
			),
			# Day after tomorrow
			Appointment(
				appointment_id="apt_luis_202604081000",
				client_id="cli_2",
				barber_id="luis",
				start_datetime=datetime(2026, 4, 8, 10, 0),
				end_datetime=datetime(2026, 4, 8, 11, 0),
				status="scheduled"
			),
		]
		for appt in appointments:
			AppointmentRepository.create(appt)

def setup_database():
	init_db()
	seed_if_empty()