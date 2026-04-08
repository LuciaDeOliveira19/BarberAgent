import sqlite3
from typing import List, Optional
from app.domain.models import Appointment, Barber, Client
from datetime import datetime, timedelta

DB_PATH = "./app/data/barbershop.db"

def get_connection():
	return sqlite3.connect(DB_PATH)

def init_db():
	conn = get_connection()
	c = conn.cursor()
	c.execute('''CREATE TABLE IF NOT EXISTS sessions (
		session_id TEXT PRIMARY KEY,
		short_history TEXT,
		structured_memory TEXT,
		derived_memory TEXT
	)''')

	c.execute('''CREATE TABLE IF NOT EXISTS clients (
		client_id TEXT PRIMARY KEY,
		name TEXT,
		email TEXT
	)''')
	c.execute('''CREATE TABLE IF NOT EXISTS barbers (
		barber_id TEXT PRIMARY KEY,
		name TEXT
	)''')
	c.execute('''CREATE TABLE IF NOT EXISTS appointments (
		appointment_id TEXT PRIMARY KEY,
		client_id TEXT,
		barber_id TEXT,
		start_datetime TEXT,
		end_datetime TEXT,
		status TEXT,
		FOREIGN KEY(client_id) REFERENCES clients(client_id),
		FOREIGN KEY(barber_id) REFERENCES barbers(barber_id)
	)''')
	conn.commit()
	conn.close()

# --- Session Repository ---
import json
class SessionRepository:
	@staticmethod
	def get(session_id: str) -> dict:
		conn = get_connection()
		c = conn.cursor()
		c.execute('''SELECT short_history, structured_memory, derived_memory FROM sessions WHERE session_id=?''', (session_id,))
		row = c.fetchone()
		conn.close()
		if row:
			return {
				"short_history": json.loads(row[0]) if row[0] else [],
				"structured_memory": json.loads(row[1]) if row[1] else {},
				"derived_memory": json.loads(row[2]) if row[2] else {},
			}
		else:
			return {"short_history": [], "structured_memory": {}, "derived_memory": {}}

	@staticmethod
	def save(session_id: str, short_history=None, structured_memory=None, derived_memory=None):
		conn = get_connection()
		c = conn.cursor()
		# Ready existing data to avoid overwriting
		c.execute('''SELECT session_id FROM sessions WHERE session_id=?''', (session_id,))
		exists = c.fetchone()
		if short_history is not None:
			short_history = json.dumps(short_history)
		if structured_memory is not None:
			structured_memory = json.dumps(structured_memory)
		if derived_memory is not None:
			derived_memory = json.dumps(derived_memory)
		if exists:
			# Update
			c.execute('''UPDATE sessions SET short_history=?, structured_memory=?, derived_memory=? WHERE session_id=?''',
					  (short_history, structured_memory, derived_memory, session_id))
		else:
			# Insert
			c.execute('''INSERT INTO sessions (session_id, short_history, structured_memory, derived_memory) VALUES (?, ?, ?, ?)''',
					  (session_id, short_history, structured_memory, derived_memory))
		conn.commit()
		conn.close()

# --- Appointment Repository ---

class AppointmentRepository:

    @staticmethod
    def list_by_barber(barber_id: str) -> List[Appointment]:
        conn = get_connection()
        c = conn.cursor()
        c.execute('''SELECT * FROM appointments WHERE barber_id=?''', (barber_id,))
        rows = c.fetchall()
        conn.close()
        return [Appointment(
            appointment_id=row[0], client_id=row[1], barber_id=row[2],
            start_datetime=datetime.fromisoformat(row[3]), end_datetime=datetime.fromisoformat(row[4]), status=row[5]
        ) for row in rows]
    @staticmethod
    def update_time(appointment_id: str, new_start: datetime, new_end: datetime):
        conn = get_connection()
        c = conn.cursor()
        c.execute('''UPDATE appointments SET start_datetime=?, end_datetime=? WHERE appointment_id=?''',
                    (new_start.isoformat(), new_end.isoformat(), appointment_id))
        conn.commit()
        conn.close()
    @staticmethod
    def get(appointment_id: str) -> Optional[Appointment]:
        conn = get_connection()
        c = conn.cursor()
        c.execute('''SELECT * FROM appointments WHERE appointment_id=?''', (appointment_id,))
        row = c.fetchone()
        conn.close()
        if row:
            return Appointment(
                appointment_id=row[0], client_id=row[1], barber_id=row[2],
                start_datetime=datetime.fromisoformat(row[3]), end_datetime=datetime.fromisoformat(row[4]), status=row[5]
            )
        return None

    @staticmethod
    def update_status(appointment_id: str, status: str):
        conn = get_connection()
        c = conn.cursor()
        c.execute('''UPDATE appointments SET status=? WHERE appointment_id=?''', (status, appointment_id))
        conn.commit()
        conn.close()

    @staticmethod
    def delete(appointment_id: str):
        conn = get_connection()
        c = conn.cursor()
        c.execute('''DELETE FROM appointments WHERE appointment_id=?''', (appointment_id,))
        conn.commit()
        conn.close()

    @staticmethod
    def create(appointment: Appointment):
        conn = get_connection()
        c = conn.cursor()
        c.execute('''INSERT INTO appointments VALUES (?, ?, ?, ?, ?, ?)''',
                  (appointment.appointment_id, appointment.client_id, appointment.barber_id,
                   appointment.start_datetime.isoformat(), appointment.end_datetime.isoformat(), appointment.status))
        conn.commit()
        conn.close()

    @staticmethod
    def find_by_barber_and_time(barber_id: str, start: datetime, end: datetime) -> Optional[Appointment]:
        conn = get_connection()
        c = conn.cursor()
        c.execute('''SELECT * FROM appointments WHERE barber_id=? AND status="scheduled" AND ((start_datetime <= ? AND end_datetime > ?) OR (start_datetime < ? AND end_datetime >= ?))''',
                  (barber_id, start.isoformat(), start.isoformat(), end.isoformat(), end.isoformat()))
        row = c.fetchone()
        conn.close()
        if row:
            return Appointment(
                appointment_id=row[0], client_id=row[1], barber_id=row[2],
                start_datetime=datetime.fromisoformat(row[3]), end_datetime=datetime.fromisoformat(row[4]), status=row[5]
            )
        return None

    @staticmethod
    def list_by_client(client_id: str) -> List[Appointment]:
        conn = get_connection()
        c = conn.cursor()
        c.execute('''SELECT * FROM appointments WHERE client_id=?''', (client_id,))
        rows = c.fetchall()
        conn.close()
        return [Appointment(
            appointment_id=row[0], client_id=row[1], barber_id=row[2],
            start_datetime=datetime.fromisoformat(row[3]), end_datetime=datetime.fromisoformat(row[4]), status=row[5]
        ) for row in rows]

    @staticmethod
    def list_by_barber_and_date(barber_id: str, date: datetime) -> List[Appointment]:
        conn = get_connection()
        c = conn.cursor()
        date_str = date.strftime('%Y-%m-%d')
        c.execute('''SELECT * FROM appointments WHERE barber_id=? AND date(start_datetime)=?''', (barber_id.lower(), date_str))
        rows = c.fetchall()
        conn.close()
        return [Appointment(
            appointment_id=row[0], client_id=row[1], barber_id=row[2],
            start_datetime=datetime.fromisoformat(row[3]), end_datetime=datetime.fromisoformat(row[4]), status=row[5]
        ) for row in rows]

# --- Barber Repository ---

class BarberRepository:
	@staticmethod
	def create(barber: Barber):
		conn = get_connection()
		c = conn.cursor()
		c.execute('''INSERT INTO barbers VALUES (?, ?)''', (barber.barber_id, barber.name))
		conn.commit()
		conn.close()

	@staticmethod
	def delete(barber_id: str):
		conn = get_connection()
		c = conn.cursor()
		c.execute('''DELETE FROM barbers WHERE barber_id=?''', (barber_id,))
		conn.commit()
		conn.close()

	@staticmethod
	def get(barber_id: str) -> Optional[Barber]:
		conn = get_connection()
		c = conn.cursor()
		c.execute('''SELECT * FROM barbers WHERE barber_id=?''', (barber_id.lower(),))
		row = c.fetchone()
		conn.close()
		if row:
			return Barber(barber_id=row[0], name=row[1])
		return None

	@staticmethod
	def list() -> List[Barber]:
		conn = get_connection()
		c = conn.cursor()
		c.execute('''SELECT * FROM barbers''')
		rows = c.fetchall()
		conn.close()
		return [Barber(barber_id=row[0], name=row[1]) for row in rows]

# --- Client Repository ---

class ClientRepository:
	@staticmethod
	def create(client: Client):
		conn = get_connection()
		c = conn.cursor()
		c.execute('''INSERT INTO clients VALUES (?, ?, ?)''', (client.client_id, client.name, client.email))
		conn.commit()
		conn.close()

	@staticmethod
	def delete(client_id: str):
		conn = get_connection()
		c = conn.cursor()
		c.execute('''DELETE FROM clients WHERE client_id=?''', (client_id,))
		conn.commit()
		conn.close()

	@staticmethod
	def get(client_id: str) -> Optional[Client]:
		conn = get_connection()
		c = conn.cursor()
		c.execute('''SELECT * FROM clients WHERE client_id=?''', (client_id,))
		row = c.fetchone()
		conn.close()
		if row:
			return Client(client_id=row[0], name=row[1], email=row[2])
		return None

	@staticmethod
	def list() -> List[Client]:
		conn = get_connection()
		c = conn.cursor()
		c.execute('''SELECT * FROM clients''')
		rows = c.fetchall()
		conn.close()
		return [Client(client_id=row[0], name=row[1], email=row[2]) for row in rows]

	@staticmethod
	def find_by_email(email: str) -> Optional[Client]:
		conn = get_connection()
		c = conn.cursor()
		c.execute('''SELECT * FROM clients WHERE email=?''', (email,))
		row = c.fetchone()
		conn.close()
		if row:
			return Client(client_id=row[0], name=row[1], email=row[2])
		return None