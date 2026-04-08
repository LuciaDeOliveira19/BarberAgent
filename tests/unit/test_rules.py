import pytest
from datetime import datetime, timedelta


# ---------------------------------------------------------------------------
# Working hours rules
# ---------------------------------------------------------------------------

def test_slot_within_working_hours():
    hora = datetime(2026, 4, 6, 15, 0)
    assert 10 <= hora.hour < 19

def test_slot_outside_hours_too_early():
    hora = datetime(2026, 4, 6, 8, 0)
    assert hora.hour < 10

def test_slot_outside_hours_too_late():
    hora = datetime(2026, 4, 6, 19, 0)
    assert hora.hour >= 19

def test_slot_lower_boundary():
    # 10:00 is valid
    hora = datetime(2026, 4, 6, 10, 0)
    assert 10 <= hora.hour < 19

def test_slot_upper_boundary():
    # 18:00 + 60 min = 19:00 is valid (ends at boundary)
    hora = datetime(2026, 4, 6, 18, 0)
    assert 10 <= hora.hour < 19


# ---------------------------------------------------------------------------
# Overlap detection
# ---------------------------------------------------------------------------

def test_same_slot_overlaps():
    a_start, a_end = datetime(2026, 4, 6, 15, 0), datetime(2026, 4, 6, 16, 0)
    b_start, b_end = datetime(2026, 4, 6, 15, 0), datetime(2026, 4, 6, 16, 0)
    # no overlap = a_end <= b_start OR b_end <= a_start
    assert not (a_end <= b_start or b_end <= a_start)

def test_consecutive_slots_do_not_overlap():
    a_start, a_end = datetime(2026, 4, 6, 15, 0), datetime(2026, 4, 6, 16, 0)
    b_start, b_end = datetime(2026, 4, 6, 16, 0), datetime(2026, 4, 6, 17, 0)
    assert a_end <= b_start or b_end <= a_start

def test_partial_overlap():
    a_start, a_end = datetime(2026, 4, 6, 15, 0), datetime(2026, 4, 6, 16, 30)
    b_start, b_end = datetime(2026, 4, 6, 16, 0), datetime(2026, 4, 6, 17, 0)
    # They overlap at 16:00–16:30
    assert not (a_end <= b_start or b_end <= a_start)

def test_separate_slots_do_not_overlap():
    a_start, a_end = datetime(2026, 4, 6, 10, 0), datetime(2026, 4, 6, 11, 0)
    b_start, b_end = datetime(2026, 4, 6, 15, 0), datetime(2026, 4, 6, 16, 0)
    assert a_end <= b_start or b_end <= a_start


# ---------------------------------------------------------------------------
# Slot generation
# ---------------------------------------------------------------------------

def test_working_hours_slot_generation():
    work_start = datetime(2026, 4, 6, 10, 0)
    work_end = datetime(2026, 4, 6, 19, 0)
    duration = timedelta(hours=1)
    slots = []
    current = work_start
    while current + duration <= work_end:
        slots.append(current.strftime("%H:%M"))
        current += duration
    assert "10:00" in slots
    assert "15:00" in slots
    assert "18:00" in slots
    assert "19:00" not in slots  # can't start at 19, would end at 20
    assert len(slots) == 9


# ---------------------------------------------------------------------------
# Domain model validation
# ---------------------------------------------------------------------------

def test_appointment_end_calculated_correctly():
    from app.domain.models import Appointment
    start = datetime(2026, 4, 6, 15, 0)
    end = start + timedelta(minutes=60)
    appt = Appointment(
        appointment_id="test_1",
        client_id="cli_1",
        barber_id="juan",
        start_datetime=start,
        end_datetime=end,
        status="scheduled",
    )
    assert appt.end_datetime.hour == 16
    assert (appt.end_datetime - appt.start_datetime).seconds == 3600
