from typing import List, Optional, Literal
from pydantic import BaseModel, Field
from datetime import datetime

# --- Tool 1: check_availability ---

class CheckAvailabilityInput(BaseModel):
    barber_id: str
    start_datetime: datetime
    duration_minutes: int = 60

class CheckAvailabilityOutput(BaseModel):
    available: bool
    reason: Optional[Literal["slot_conflict", "out_of_hours", "barber_not_found"]] = None
    conflicting_appointment_id: Optional[str] = None
    alternatives: Optional[List[datetime]] = None

# --- Tool 2: create_appointment ---

class CreateAppointmentInput(BaseModel):
    client_id: str
    barber_id: str
    start_datetime: datetime
    duration_minutes: int = 60

class CreateAppointmentOutput(BaseModel):
    success: bool
    appointment_id: Optional[str] = None
    barber_id: Optional[str] = None
    start_datetime: Optional[datetime] = None
    reason: Optional[str] = None

# --- Tool 3: find_available_slots ---

class FindAvailableSlotsInput(BaseModel):
    barber_id: Optional[str] = None
    date: datetime
    time_range: Optional[Literal["morning", "afternoon", "evening"]] = None
    duration_minutes: int = 60
    start_time: Optional[str] = None  # formato "HH:MM"

class SlotInfo(BaseModel):
    barber_id: str
    barber_name: str
    start_datetime: datetime

class FindAvailableSlotsOutput(BaseModel):
    slots: List[SlotInfo]

# --- Tool 4: list_appointments ---

class ListAppointmentsInput(BaseModel):
    client_id: Optional[str] = None
    barber_id: Optional[str] = None
    date: Optional[datetime] = None

class AppointmentInfo(BaseModel):
    appointment_id: str
    client_id: str
    barber_id: str
    start_datetime: datetime
    end_datetime: datetime
    status: str

class ListAppointmentsOutput(BaseModel):
    appointments: List[AppointmentInfo]

# --- Tool 5: suggest_barber ---

class SuggestBarberInput(BaseModel):
    date: datetime
    time_range: Optional[Literal["morning", "afternoon", "evening"]] = None
    duration_minutes: int = 60

class SuggestBarberOutput(BaseModel):
    barber_id: str
    barber_name: str
    available_slots: List[datetime]

# --- Tool 6: update/reschedule_appointment (opcional) ---

class UpdateAppointmentInput(BaseModel):
    appointment_id: str
    new_start_datetime: datetime
    duration_minutes: int = 60

class UpdateAppointmentOutput(BaseModel):
    success: bool
    appointment_id: Optional[str] = None
    new_start_datetime: Optional[datetime] = None
    reason: Optional[str] = None
