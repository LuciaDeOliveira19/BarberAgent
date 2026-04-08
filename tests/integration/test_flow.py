import pytest
from datetime import datetime


# ---------------------------------------------------------------------------
# Shared fixture
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def isolated_db(monkeypatch, tmp_path):
    db_file = str(tmp_path / "test.db")
    import app.data.repositories as repo_module
    monkeypatch.setattr(repo_module, "DB_PATH", db_file)
    from app.data.repositories import init_db, BarberRepository, ClientRepository, AppointmentRepository
    from app.domain.models import Barber, Client, Appointment
    init_db()
    BarberRepository.create(Barber(barber_id="juan", name="Juan"))
    BarberRepository.create(Barber(barber_id="ana", name="Ana"))
    ClientRepository.create(Client(client_id="cli_1", name="Carlos", email="carlos@test.com"))
    AppointmentRepository.create(Appointment(
        appointment_id="apt_juan_test_1500",
        client_id="cli_1",
        barber_id="juan",
        start_datetime=datetime(2026, 4, 6, 15, 0),
        end_datetime=datetime(2026, 4, 6, 16, 0),
        status="scheduled",
    ))
    yield


# ---------------------------------------------------------------------------
# Booking flow
# ---------------------------------------------------------------------------

def test_book_available_slot():
    """check -> available -> create -> success"""
    from app.tools.contracts import CheckAvailabilityInput, CreateAppointmentInput
    from app.tools.availability import check_availability
    from app.tools.appointments import create_appointment

    avail = check_availability(CheckAvailabilityInput(
        barber_id="juan", start_datetime=datetime(2026, 4, 6, 17, 0), duration_minutes=60
    ))
    assert avail.available

    result = create_appointment(CreateAppointmentInput(
        client_id="cli_1", barber_id="juan",
        start_datetime=datetime(2026, 4, 6, 17, 0), duration_minutes=60,
    ))
    assert result.success
    assert result.appointment_id is not None
    assert result.barber_id == "juan"


def test_reject_occupied_time_slot():
    """check -> conflict -> create rejected"""
    from app.tools.contracts import CheckAvailabilityInput, CreateAppointmentInput
    from app.tools.availability import check_availability
    from app.tools.appointments import create_appointment

    avail = check_availability(CheckAvailabilityInput(
        barber_id="juan", start_datetime=datetime(2026, 4, 6, 15, 0), duration_minutes=60
    ))
    assert not avail.available
    assert avail.reason == "slot_conflict"

    result = create_appointment(CreateAppointmentInput(
        client_id="cli_1", barber_id="juan",
        start_datetime=datetime(2026, 4, 6, 15, 0), duration_minutes=60,
    ))
    assert not result.success
    assert result.reason == "slot_conflict"


def test_offers_alternatives_when_occupied():
    from app.tools.contracts import CheckAvailabilityInput
    from app.tools.availability import check_availability

    avail = check_availability(CheckAvailabilityInput(
        barber_id="juan", start_datetime=datetime(2026, 4, 6, 15, 0), duration_minutes=60
    ))
    assert avail.alternatives
    # All alternatives must be within working hours
    for alt in avail.alternatives:
        assert 10 <= alt.hour < 19


def test_two_bookings_do_not_overlap():
    """Two successive bookings for different slots both succeed."""
    from app.tools.contracts import CreateAppointmentInput
    from app.tools.appointments import create_appointment

    r1 = create_appointment(CreateAppointmentInput(
        client_id="cli_1", barber_id="ana",
        start_datetime=datetime(2026, 4, 6, 10, 0), duration_minutes=60,
    ))
    r2 = create_appointment(CreateAppointmentInput(
        client_id="cli_1", barber_id="ana",
        start_datetime=datetime(2026, 4, 6, 11, 0), duration_minutes=60,
    ))
    assert r1.success
    assert r2.success


def test_same_time_rejects_second_booking():
    """Second booking at the same slot for the same barber is rejected."""
    from app.tools.contracts import CreateAppointmentInput
    from app.tools.appointments import create_appointment

    r1 = create_appointment(CreateAppointmentInput(
        client_id="cli_1", barber_id="ana",
        start_datetime=datetime(2026, 4, 6, 12, 0), duration_minutes=60,
    ))
    r2 = create_appointment(CreateAppointmentInput(
        client_id="cli_1", barber_id="ana",
        start_datetime=datetime(2026, 4, 6, 12, 0), duration_minutes=60,
    ))
    assert r1.success
    assert not r2.success


def test_reschedule_libera_slot_anterior():
    """After rescheduling, the original slot becomes available again."""
    from app.tools.contracts import CheckAvailabilityInput, UpdateAppointmentInput
    from app.tools.availability import check_availability
    from app.tools.reschedule import update_appointment

    # Reschedule juan's 15:00 to 17:00
    update_appointment(UpdateAppointmentInput(
        appointment_id="apt_juan_test_1500",
        new_start_datetime=datetime(2026, 4, 6, 17, 0),
        duration_minutes=60,
    ))

    # 15:00 should now be free
    avail = check_availability(CheckAvailabilityInput(
        barber_id="juan", start_datetime=datetime(2026, 4, 6, 15, 0), duration_minutes=60
    ))
    assert avail.available


def test_list_appointments_retorna_citas_del_cliente():
    from app.tools.contracts import ListAppointmentsInput
    from app.tools.barber_tools import list_appointments

    result = list_appointments(ListAppointmentsInput(client_id="cli_1"))
    assert len(result.appointments) == 1
    assert result.appointments[0].barber_id == "juan"
