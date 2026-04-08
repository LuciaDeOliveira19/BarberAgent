
from datetime import datetime, time, timedelta

def is_within_working_hours(dt: datetime, duration_minutes: int = 60) -> bool:
	"""
	Checks whether the time is within working hours (10:00 to 19:00, without overlapping outside).
	"""
	work_start = time(10, 0)
	work_end = time(19, 0)
	start = dt.time()
	end = (dt + timedelta(minutes=duration_minutes)).time()
	return (work_start <= start < work_end) and (work_start < end <= work_end)

def has_conflict(start: datetime, end: datetime, busy_slots: list) -> bool:
	"""
	Checks whether the slot [start, end) overlaps with any of the busy slots.
	busy_slots: list of tuples (start_datetime, end_datetime)
	"""
	for b_start, b_end in busy_slots:
		if not (end <= b_start or start >= b_end):
			return True
	return False

def suggest_alternative_slots(start: datetime, duration_minutes: int, busy_slots: list, count: int = 2):
	"""
	Suggests up to 'count' free alternative slots after the requested time.
	"""
	alternatives = []
	candidate = start
	for _ in range(count * 2):  # Look forward up to 2x the count to increase chances of finding alternatives
		candidate += timedelta(hours=1)
		candidate_end = candidate + timedelta(minutes=duration_minutes)
		if not has_conflict(candidate, candidate_end, busy_slots) and is_within_working_hours(candidate, duration_minutes):
			alternatives.append(candidate)
		if len(alternatives) >= count:
			break
	return alternatives