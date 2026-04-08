"""
RescheduleAgent — Sub-agent specialized in appointment rescheduling.

Implemented as a LangGraph StateGraph with nodes focused on the
reschedule pipeline:
    resolve_appointment_id → check_new_slot → update_booking → sync_calendar

Invoked from the main orchestrator (run_reschedule_flow in nodes.py)
as an independent agent with its own state.
"""
import logging
from typing import TypedDict, Optional, Dict, Any, List

from langgraph.graph import StateGraph, START, END

_log = logging.getLogger(__name__)


class RescheduleState(TypedDict, total=False):
	session_id: str
	resolved_entities: Dict[str, Any]
	session_context: Dict[str, Any]
	tool_result: Optional[Dict[str, Any]]
	pending_clarification: Optional[List[str]]
	_appt_id: Optional[str]       # appointment_id
	_appt_barber_id: Optional[str]  # barber_id


# ---------------------------------------------------------------------------
# Nodes
# ---------------------------------------------------------------------------

def resolve_appointment_id(state: RescheduleState) -> RescheduleState:
	"""
	Resolves the appointment_id from resolved_entities or from the DB
	using client_id + barber_id when not explicitly provided.
	"""
	resolved = dict(state.get("resolved_entities", {}))
	appt_id = resolved.get("appointment_id")

	if not appt_id:
		from app.data.repositories import AppointmentRepository, ClientRepository
		client_id = resolved.get("client_id")
		client_email = resolved.get("client_email")
		if client_email and not client_id:
			existing = ClientRepository.find_by_email(client_email)
			if existing:
				client_id = existing.client_id
				resolved["client_id"] = client_id

		barber_id_hint = (resolved.get("barber_id") or "").lower()
		if client_id:
			appts = AppointmentRepository.list_by_client(client_id)
			matches = [a for a in appts if a.status == "scheduled"]
			if barber_id_hint:
				matches = [a for a in matches if a.barber_id == barber_id_hint] or matches
			if len(matches) == 1:
				appt_id = matches[0].appointment_id
				state["_appt_barber_id"] = matches[0].barber_id
			elif len(matches) > 1:
				state["pending_clarification"] = ["appointment_id"]
				state["resolved_entities"] = resolved
				return state

	if not appt_id:
		state["pending_clarification"] = ["appointment_id"]
		state["resolved_entities"] = resolved
		return state

	state["_appt_id"] = appt_id
	resolved["appointment_id"] = appt_id
	state["resolved_entities"] = resolved
	return state


def check_new_slot(state: RescheduleState) -> RescheduleState:
	"""Checks that the new time slot is available for the barber."""
	resolved = state.get("resolved_entities", {})
	appt_id = state.get("_appt_id") or resolved.get("appointment_id")

	from datetime import datetime as _datetime
	from app.tools.availability import check_availability
	from app.tools.contracts import CheckAvailabilityInput
	from app.data.repositories import AppointmentRepository

	appt = AppointmentRepository.get(appt_id)
	if not appt:
		state["tool_result"] = {"success": False, "reason": "appointment_not_found"}
		return state

	state["_appt_barber_id"] = appt.barber_id

	new_start = resolved.get("date")
	if isinstance(new_start, str):
		new_start = _datetime.fromisoformat(new_start)

	try:
		avail_input = CheckAvailabilityInput(
			barber_id=appt.barber_id,
			start_datetime=new_start,
			duration_minutes=resolved.get("duration_minutes", 60),
		)
		avail_result = check_availability(avail_input)
		# Slot available, or the only conflict is the appointment being rescheduled itself
		is_self_conflict = (
			avail_result.reason == "slot_conflict"
			and avail_result.conflicting_appointment_id == appt_id
		)
		if not avail_result.available and not is_self_conflict:
			state["tool_result"] = avail_result.dict()
	except Exception as exc:
		_log.warning("RescheduleAgent.check_new_slot: %s", exc)
		state["tool_result"] = {"success": False, "reason": "tool_error", "detail": str(exc)}

	return state


def update_booking(state: RescheduleState) -> RescheduleState:
	"""Updates the appointment with the new time in the database."""
	resolved = state.get("resolved_entities", {})
	appt_id = state.get("_appt_id") or resolved.get("appointment_id")

	from datetime import datetime as _datetime
	from app.tools.reschedule import update_appointment
	from app.tools.contracts import UpdateAppointmentInput

	new_start = resolved.get("date")
	if isinstance(new_start, str):
		new_start = _datetime.fromisoformat(new_start)
	duration = resolved.get("duration_minutes", 60)

	try:
		upd_input = UpdateAppointmentInput(
			appointment_id=appt_id,
			new_start_datetime=new_start,
			duration_minutes=duration,
		)
		upd_result = update_appointment(upd_input)
		state["tool_result"] = upd_result.dict()
	except Exception as exc:
		_log.warning("RescheduleAgent.update_booking: %s", exc)
		state["tool_result"] = {"success": False, "reason": "tool_error", "detail": str(exc)}

	return state


def sync_calendar_reschedule(state: RescheduleState) -> RescheduleState:
	"""Updates the Google Calendar event after rescheduling (non-blocking)."""
	tool_result = state.get("tool_result", {})
	if not tool_result.get("success"):
		return state

	resolved = state.get("resolved_entities", {})
	appt_id = state.get("_appt_id") or resolved.get("appointment_id")
	barber_id = state.get("_appt_barber_id") or (resolved.get("barber_id") or "").lower()

	from app.data.repositories import AppointmentRepository
	appt = AppointmentRepository.get(appt_id)
	gcal_event_id = getattr(appt, "gcal_event_id", None) if appt else None
	if not gcal_event_id:
		return state

	from datetime import datetime as _datetime, timedelta
	from app.tools.calendar_sync import update_calendar_event

	new_start = resolved.get("date")
	if isinstance(new_start, str):
		new_start = _datetime.fromisoformat(new_start)
	duration = resolved.get("duration_minutes", 60)

	try:
		update_calendar_event(
			event_id=gcal_event_id,
			barber_id=barber_id,
			new_start_dt=new_start,
			new_end_dt=new_start + timedelta(minutes=duration),
		)
	except Exception as exc:
		_log.warning("RescheduleAgent.sync_calendar: %s", exc)

	return state


# ---------------------------------------------------------------------------
# Routing
# ---------------------------------------------------------------------------

def _route_after_resolve(state: RescheduleState) -> str:
	if state.get("pending_clarification") or state.get("tool_result"):
		return "end"
	return "check_slot"


def _route_after_check_slot(state: RescheduleState) -> str:
	# If there's already a tool_result here, it means the slot is not available
	if state.get("tool_result"):
		return "end"
	return "update"


# ---------------------------------------------------------------------------
# Builder
# ---------------------------------------------------------------------------

def build_reschedule_agent():
	"""Builds and compiles the RescheduleAgent sub-graph."""
	graph = StateGraph(RescheduleState)

	graph.add_node("resolve_appointment_id", resolve_appointment_id)
	graph.add_node("check_new_slot", check_new_slot)
	graph.add_node("update_booking", update_booking)
	graph.add_node("sync_calendar", sync_calendar_reschedule)

	graph.add_edge(START, "resolve_appointment_id")
	graph.add_conditional_edges(
		"resolve_appointment_id",
		_route_after_resolve,
		{"end": END, "check_slot": "check_new_slot"},
	)
	graph.add_conditional_edges(
		"check_new_slot",
		_route_after_check_slot,
		{"end": END, "update": "update_booking"},
	)
	graph.add_edge("update_booking", "sync_calendar")
	graph.add_edge("sync_calendar", END)

	return graph.compile()
