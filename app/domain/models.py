from pydantic import BaseModel
from typing import Optional
from datetime import datetime

class Client(BaseModel):
	client_id: str
	name: str
	email: Optional[str] = None

class Barber(BaseModel):
	barber_id: str
	name: str

class Appointment(BaseModel):
	appointment_id: str
	client_id: str
	barber_id: str
	start_datetime: datetime
	end_datetime: datetime
	status: str = "scheduled"