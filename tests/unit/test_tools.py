import pytest
from datetime import datetime

# Fecha futura fija — lo suficientemente adelante para no caducar con el filtro de pasado
TEST_DATE = datetime(2027, 6, 15)  # lunes, horario laboral normal


# ---------------------------------------------------------------------------
# Fixture: isolated in-memory test database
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
        start_datetime=TEST_DATE.replace(hour=15, minute=0),
        end_datetime=TEST_DATE.replace(hour=16, minute=0),
        status="scheduled",
    ))
    yield


# ---------------------------------------------------------------------------
# check_availability
# ---------------------------------------------------------------------------

def test_check_availability_free_slot():
    from app.tools.contracts import CheckAvailabilityInput
    from app.tools.availability import check_availability
    inp = CheckAvailabilityInput(barber_id="juan", start_datetime=TEST_DATE.replace(hour=17), duration_minutes=60)
    out = check_availability(inp)
    assert out.available is True


def test_check_availability_occupied_slot():
    from app.tools.contracts import CheckAvailabilityInput
    from app.tools.availability import check_availability
    inp = CheckAvailabilityInput(barber_id="juan", start_datetime=TEST_DATE.replace(hour=15), duration_minutes=60)
    out = check_availability(inp)
    assert out.available is False
    assert out.reason == "slot_conflict"
    assert out.conflicting_appointment_id == "apt_juan_test_1500"
    assert out.alternatives


def test_check_availability_outside_working_hours():
    from app.tools.contracts import CheckAvailabilityInput
    from app.tools.availability import check_availability
    inp = CheckAvailabilityInput(barber_id="juan", start_datetime=TEST_DATE.replace(hour=8), duration_minutes=60)
    out = check_availability(inp)
    assert out.available is False
    assert out.reason == "out_of_hours"


def test_check_availability_nonexistent_barber():
    from app.tools.contracts import CheckAvailabilityInput
    from app.tools.availability import check_availability
    inp = CheckAvailabilityInput(barber_id="ghost", start_datetime=TEST_DATE.replace(hour=15), duration_minutes=60)
    out = check_availability(inp)
    assert out.available is False
    assert out.reason == "barber_not_found"


# ---------------------------------------------------------------------------
# create_appointment
# ---------------------------------------------------------------------------

def test_create_appointment_successful():
    from app.tools.contracts import CreateAppointmentInput
    from app.tools.appointments import create_appointment
    inp = CreateAppointmentInput(
        client_id="cli_1", barber_id="juan",
        start_datetime=TEST_DATE.replace(hour=17), duration_minutes=60,
    )
    out = create_appointment(inp)
    assert out.success is True
    assert out.appointment_id is not None


def test_no_duplicate_appointment_at_same_time():
    from app.tools.contracts import CreateAppointmentInput
    from app.tools.appointments import create_appointment
    inp = CreateAppointmentInput(
        client_id="cli_1", barber_id="juan",
        start_datetime=TEST_DATE.replace(hour=15), duration_minutes=60,
    )
    out = create_appointment(inp)
    assert out.success is False
    assert out.reason == "slot_conflict"


def test_create_appointment_cliente_inexistente():
    from app.tools.contracts import CreateAppointmentInput
    from app.tools.appointments import create_appointment
    inp = CreateAppointmentInput(
        client_id="nobody", barber_id="juan",
        start_datetime=TEST_DATE.replace(hour=17), duration_minutes=60,
    )
    out = create_appointment(inp)
    assert out.success is False
    assert out.reason == "client_not_found"


# ---------------------------------------------------------------------------
# find_available_slots
# ---------------------------------------------------------------------------

def test_find_available_slots_excluye_ocupados():
    from app.tools.contracts import FindAvailableSlotsInput
    from app.tools.barber_tools import find_available_slots
    inp = FindAvailableSlotsInput(barber_id="juan", date=TEST_DATE, duration_minutes=60)
    out = find_available_slots(inp)
    assert len(out.slots) > 0
    occupied_hours = [s.start_datetime.hour for s in out.slots]
    assert 15 not in occupied_hours


def test_find_available_slots_hora_especifica_libre():
    from app.tools.contracts import FindAvailableSlotsInput
    from app.tools.barber_tools import find_available_slots
    inp = FindAvailableSlotsInput(barber_id="juan", date=TEST_DATE, duration_minutes=60, start_time="17:00")
    out = find_available_slots(inp)
    assert len(out.slots) == 1
    assert out.slots[0].start_datetime.hour == 17


def test_find_available_slots_hora_especifica_ocupada():
    from app.tools.contracts import FindAvailableSlotsInput
    from app.tools.barber_tools import find_available_slots
    inp = FindAvailableSlotsInput(barber_id="juan", date=TEST_DATE, duration_minutes=60, start_time="15:00")
    out = find_available_slots(inp)
    assert len(out.slots) == 0


def test_find_available_slots_todos_los_barberos():
    from app.tools.contracts import FindAvailableSlotsInput
    from app.tools.barber_tools import find_available_slots
    inp = FindAvailableSlotsInput(date=TEST_DATE, duration_minutes=60)
    out = find_available_slots(inp)
    barber_ids = {s.barber_id for s in out.slots}
    assert "juan" in barber_ids
    assert "ana" in barber_ids


# ---------------------------------------------------------------------------
# suggest_barber
# ---------------------------------------------------------------------------

def test_suggest_barber_devuelve_el_mas_libre():
    from app.tools.contracts import SuggestBarberInput
    from app.tools.barber_tools import suggest_barber
    # juan has 1 occupied slot, ana has none — ana should be suggested or tie
    inp = SuggestBarberInput(date=TEST_DATE, duration_minutes=60)
    out = suggest_barber(inp)
    assert out.barber_id is not None
    # ana has more free slots than juan (juan has 1 conflict)
    assert out.barber_id == "ana"
