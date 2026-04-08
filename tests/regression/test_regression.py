import pytest
from datetime import datetime


# ---------------------------------------------------------------------------
# Fixture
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
# Regression: barber_id = None must not silently return wrong result
# ---------------------------------------------------------------------------

def test_check_availability_barber_none_raises():
    from app.tools.contracts import CheckAvailabilityInput
    from app.tools.availability import check_availability
    # barber_id is required by Pydantic — passing None raises ValidationError,
    # which is the correct behaviour (fail fast at boundary).
    from pydantic import ValidationError
    with pytest.raises((ValidationError, Exception)):
        inp = CheckAvailabilityInput(barber_id=None, start_datetime=datetime(2026, 4, 6, 15, 0), duration_minutes=60)
        check_availability(inp)


# ---------------------------------------------------------------------------
# Regression: out-of-hours returns no alternatives
# ---------------------------------------------------------------------------

def test_out_of_hours_returns_no_alternatives():
    from app.tools.contracts import CheckAvailabilityInput
    from app.tools.availability import check_availability
    inp = CheckAvailabilityInput(barber_id="juan", start_datetime=datetime(2026, 4, 6, 8, 0), duration_minutes=60)
    out = check_availability(inp)
    assert out.available is False
    assert out.reason == "out_of_hours"
    assert out.alternatives == []


# ---------------------------------------------------------------------------
# Regression: list_appointments with unknown client returns empty list
# ---------------------------------------------------------------------------

def test_list_appointments_unknown_client_returns_empty():
    from app.tools.contracts import ListAppointmentsInput
    from app.tools.barber_tools import list_appointments
    result = list_appointments(ListAppointmentsInput(client_id="nobody"))
    assert result.appointments == []


# ---------------------------------------------------------------------------
# Regression: creating appointment after rescheduling doesn't duplicate
# ---------------------------------------------------------------------------

def test_reschedule_does_not_leave_duplicate():
    from app.tools.contracts import UpdateAppointmentInput, CheckAvailabilityInput
    from app.tools.reschedule import update_appointment
    from app.tools.availability import check_availability

    update_appointment(UpdateAppointmentInput(
        appointment_id="apt_juan_test_1500",
        new_start_datetime=datetime(2026, 4, 6, 17, 0),
        duration_minutes=60,
    ))
    # Original slot should now be free
    avail_old = check_availability(CheckAvailabilityInput(
        barber_id="juan", start_datetime=datetime(2026, 4, 6, 15, 0), duration_minutes=60
    ))
    # New slot should be occupied
    avail_new = check_availability(CheckAvailabilityInput(
        barber_id="juan", start_datetime=datetime(2026, 4, 6, 17, 0), duration_minutes=60
    ))
    assert avail_old.available is True
    assert avail_new.available is False


# ---------------------------------------------------------------------------
# Regression: find_available_slots with start_time outside hours returns empty
# ---------------------------------------------------------------------------

def test_find_slots_outside_hours_returns_empty():
    from app.tools.contracts import FindAvailableSlotsInput
    from app.tools.barber_tools import find_available_slots
    # 20:00 is outside working hours
    inp = FindAvailableSlotsInput(barber_id="juan", date=datetime(2026, 4, 6, 0, 0), duration_minutes=60, start_time="20:00")
    out = find_available_slots(inp)
    assert out.slots == []


# ---------------------------------------------------------------------------
# Regression: ClientRepository.find_by_email returns None for unknown email
# ---------------------------------------------------------------------------

def test_find_by_email_unknown_email_returns_none():
    from app.data.repositories import ClientRepository
    result = ClientRepository.find_by_email("noexiste@test.com")
    assert result is None


# ---------------------------------------------------------------------------
# Regression: double booking same appointment_id doesn't crash
# ---------------------------------------------------------------------------

def test_create_appointment_same_id_does_not_crash():
    from app.tools.contracts import CreateAppointmentInput
    from app.tools.appointments import create_appointment
    inp = CreateAppointmentInput(
        client_id="cli_1", barber_id="juan",
        start_datetime=datetime(2026, 4, 6, 17, 0), duration_minutes=60,
    )
    r1 = create_appointment(inp)
    r2 = create_appointment(inp)
    assert r1.success is True
    assert r2.success is False  # slot now occupied
