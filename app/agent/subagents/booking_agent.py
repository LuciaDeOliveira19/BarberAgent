"""
BookingAgent — Sub-agent specialized in appointment bookings.

Implemented as a LangGraph StateGraph with nodes focused on the
booking pipeline:
    resolve_client → check_slot_availability → create_booking → sync_calendar

Invoked from the main orchestrator (run_booking_flow in nodes.py) as
an independent agent with its own state.
"""
import logging
from typing import TypedDict, Optional, Dict, Any, List

from langgraph.graph import StateGraph, START, END

_log = logging.getLogger(__name__)


class BookingState(TypedDict, total=False):
	session_id: str
	resolved_entities: Dict[str, Any]
	session_context: Dict[str, Any]
	tool_result: Optional[Dict[str, Any]]
	pending_clarification: Optional[List[str]]


# ---------------------------------------------------------------------------
# Nodes
# ---------------------------------------------------------------------------

def resolve_client(state: BookingState) -> BookingState:
	"""Resolves or registers the client from the email in resolved_entities."""
	resolved = dict(state.get("resolved_entities", {}))
	client_email = resolved.get("client_email")
	client_name = resolved.get("client_id")

	if not client_email:
		state["pending_clarification"] = ["client_email"]
		state["resolved_entities"] = resolved
		return state

	from app.data.repositories import ClientRepository
	existing = ClientRepository.find_by_email(client_email)
	if existing:
		resolved["client_id"] = existing.client_id
	else:
		if not client_name:
			state["pending_clarification"] = ["client_id"]
			state["resolved_entities"] = resolved
			return state
		import uuid
		client_id = str(uuid.uuid4())[:8]
		from app.domain.models import Client as ClientModel
		ClientRepository.create(ClientModel(
			client_id=client_id,
			name=client_name,
			email=client_email,
		))
		resolved["client_id"] = client_id

	# Save client info in structured memory for potential future use
	from app.sessions.memory_store import update_structured_memory
	session_id = state.get("session_id")
	if session_id:
		update_structured_memory(session_id, {
			"last_client_id": resolved["client_id"],
			"last_client_email": client_email,
		})

	state["resolved_entities"] = resolved
	return state


def check_slot_availability(state: BookingState) -> BookingState:
	"""Checks whether the requested slot is available for the barber."""
	resolved = state.get("resolved_entities", {})
	from datetime import datetime as _datetime
	from app.tools.availability import check_availability
	from app.tools.contracts import CheckAvailabilityInput

	barber_id = (resolved.get("barber_id") or "").lower()
	date_val = resolved.get("date")
	if isinstance(date_val, str):
		date_val = _datetime.fromisoformat(date_val)

	try:
		avail_input = CheckAvailabilityInput(
			barber_id=barber_id,
			start_datetime=date_val,
			duration_minutes=resolved.get("duration_minutes", 60),
		)
		avail_result = check_availability(avail_input)
		if not avail_result.available:
			state["tool_result"] = avail_result.dict()
	except Exception as exc:
		_log.warning("BookingAgent.check_slot_availability: %s", exc)
		state["tool_result"] = {"success": False, "reason": "tool_error", "detail": str(exc)}

	return state


def create_booking(state: BookingState) -> BookingState:
	"""Creates the appointment in the database."""
	resolved = state.get("resolved_entities", {})
	from datetime import datetime as _datetime
	from app.tools.appointments import create_appointment
	from app.tools.contracts import CreateAppointmentInput

	barber_id = (resolved.get("barber_id") or "").lower()
	client_id = resolved.get("client_id")
	date_val = resolved.get("date")
	if isinstance(date_val, str):
		date_val = _datetime.fromisoformat(date_val)

	try:
		create_input = CreateAppointmentInput(
			client_id=client_id,
			barber_id=barber_id,
			start_datetime=date_val,
			duration_minutes=resolved.get("duration_minutes", 60),
		)
		create_result = create_appointment(create_input)
		state["tool_result"] = create_result.dict()
	except Exception as exc:
		_log.warning("BookingAgent.create_booking: %s", exc)
		state["tool_result"] = {"success": False, "reason": "tool_error", "detail": str(exc)}

	return state


def sync_calendar(state: BookingState) -> BookingState:
	"""Syncs the created appointment with Google Calendar (non-blocking)."""
	tool_result = dict(state.get("tool_result") or {})
	if not tool_result.get("success") or not tool_result.get("appointment_id"):
		return state

	resolved = state.get("resolved_entities", {})
	from datetime import datetime as _datetime, timedelta
	from app.tools.calendar_sync import create_calendar_event
	from app.data.repositories import ClientRepository, BarberRepository

	barber_id = (resolved.get("barber_id") or "").lower()
	client_id = resolved.get("client_id")
	client_email = resolved.get("client_email", "")
	date_val = resolved.get("date")
	if isinstance(date_val, str):
		date_val = _datetime.fromisoformat(date_val)

	_client_obj = ClientRepository.get(client_id) if client_id else None
	_barber_obj = BarberRepository.get(barber_id) if barber_id else None
	_client_display = _client_obj.name if _client_obj and _client_obj.name else client_email
	_barber_display = _barber_obj.name if _barber_obj and _barber_obj.name else barber_id

	try:
		gcal_id = create_calendar_event(
			appointment_id=tool_result["appointment_id"],
			barber_id=barber_id,
			client_name=_client_display,
			start_dt=date_val,
			end_dt=date_val + timedelta(minutes=resolved.get("duration_minutes", 60)),
			description=f"Barbero: {_barber_display}\nID de turno: {tool_result['appointment_id']}",
		)
		if gcal_id:
			tool_result["gcal_event_id"] = gcal_id
			state["tool_result"] = tool_result
	except Exception as exc:
		_log.warning("BookingAgent.sync_calendar: %s", exc)

	return state


# ---------------------------------------------------------------------------
# Routing
# ---------------------------------------------------------------------------

def _route_after_resolve_client(state: BookingState) -> str:
	if state.get("pending_clarification"):
		return "end"
	return "check_slot"


def _route_after_check_slot(state: BookingState) -> str:
	tool_result = state.get("tool_result")
	# If there's already a tool_result here, it means the slot is not available
	if tool_result:
		return "end"
	return "create"


# ---------------------------------------------------------------------------
# Builder
# ---------------------------------------------------------------------------

def build_booking_agent():
	"""Builds and compiles the BookingAgent sub-graph."""
	graph = StateGraph(BookingState)

	graph.add_node("resolve_client", resolve_client)
	graph.add_node("check_slot_availability", check_slot_availability)
	graph.add_node("create_booking", create_booking)
	graph.add_node("sync_calendar", sync_calendar)

	graph.add_edge(START, "resolve_client")
	graph.add_conditional_edges(
		"resolve_client",
		_route_after_resolve_client,
		{"end": END, "check_slot": "check_slot_availability"},
	)
	graph.add_conditional_edges(
		"check_slot_availability",
		_route_after_check_slot,
		{"end": END, "create": "create_booking"},
	)
	graph.add_edge("create_booking", "sync_calendar")
	graph.add_edge("sync_calendar", END)

	return graph.compile()
