
from enum import Enum
from pydantic import BaseModel
from typing import Optional

class Intent(str, Enum):
	create_appointment = "create_appointment"
	find_available_slots = "find_available_slots"
	list_appointments = "list_appointments"
	suggest_barber = "suggest_barber"
	reschedule_appointment = "reschedule_appointment"
	list_barbers = "list_barbers"

class ExtractedIntent(BaseModel):
	intent: Optional[Intent] = None
	barber_id: Optional[str] = None
	client_id: Optional[str] = None
	client_email: Optional[str] = None
	date: Optional[str] = None  # ISO datetime string, ex: "2026-04-06T15:00:00"
	duration_minutes: Optional[int] = 60
	appointment_id: Optional[str] = None
	status: Optional[str] = None
	ambiguity: Optional[str] = None
	clarification_needed: bool = False

class ToolResult(BaseModel):
	mock: bool = True
	action: Optional[str] = None