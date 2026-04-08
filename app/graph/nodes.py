import time
import logging as _logging
from typing import Dict, Any
from app.graph import state
from app.sessions.memory_store import get_short_history, get_structured_memory, update_structured_memory, append_to_short_history

_log = _logging.getLogger(__name__)


def _retry(fn, retries: int = 3, base_delay: float = 0.5):
	"""
	Calls fn() retrying up to *retries* times with exponential backoff.
	Raises the last exception if all attempts fail.
	"""
	last_exc: Exception
	for attempt in range(retries):
		try:
			return fn()
		except Exception as exc:
			last_exc = exc
			if attempt < retries - 1:
				delay = base_delay * (2 ** attempt)
				_log.warning("_retry: attempt %d/%d failed (%s). Retrying in %.1fs…", attempt + 1, retries, exc, delay)
				time.sleep(delay)
			else:
				_log.warning("_retry: all attempts exhausted (%s)", exc)
	raise last_exc


# --- ADVANCED FLOW AND BRANCHING NODES ---

def clarify_request(state: Dict[str, Any]) -> Dict[str, Any]:
	"""
	Clarification node: asks the user for missing information.
	"""
	missing = state.get("pending_clarification", [])
	state["response_text"] = f"Missing information: {', '.join(missing)}. Could you clarify?"
	return state

def run_booking_flow(state: Dict[str, Any]) -> Dict[str, Any]:
	"""
	Delegates the booking to the BookingAgent (specialized sub-agent with its own StateGraph).
	"""
	from app.agent.subagents.booking_agent import build_booking_agent
	booking_agent = build_booking_agent()
	sub_result = booking_agent.invoke({
		"session_id": state.get("session_id"),
		"resolved_entities": dict(state.get("resolved_entities") or {}),
		"session_context": dict(state.get("session_context") or {}),
	})
	state["selected_action"] = "create_appointment"
	state["tool_result"] = sub_result.get("tool_result")
	if sub_result.get("pending_clarification"):
		state["pending_clarification"] = sub_result["pending_clarification"]
	# Propagate entities resolved by the sub-agent (e.g.: registered client_id)
	if sub_result.get("resolved_entities"):
		state["resolved_entities"] = sub_result["resolved_entities"]
	return state

def run_availability_flow(state: Dict[str, Any]) -> Dict[str, Any]:
	"""
	Executes the availability check flow using the real tool (find_available_slots).
	"""
	state["selected_action"] = "find_available_slots"
	return execute_tools(state)

def run_listing_flow(state: Dict[str, Any]) -> Dict[str, Any]:
	"""
	Executes the appointment listing flow using the real tool.
	"""
	state["selected_action"] = "list_appointments"
	return execute_tools(state)

def run_suggestion_flow(state: Dict[str, Any]) -> Dict[str, Any]:
	"""
	Executes the barber suggestion flow using the real tool.
	"""
	state["selected_action"] = "suggest_barber"
	return execute_tools(state)

def run_reschedule_flow(state: Dict[str, Any]) -> Dict[str, Any]:
	"""
	Delegates rescheduling to the RescheduleAgent (specialized sub-agent with its own StateGraph).
	"""
	from app.agent.subagents.reschedule_agent import build_reschedule_agent
	reschedule_agent = build_reschedule_agent()
	sub_result = reschedule_agent.invoke({
		"session_id": state.get("session_id"),
		"resolved_entities": dict(state.get("resolved_entities") or {}),
		"session_context": dict(state.get("session_context") or {}),
	})
	state["selected_action"] = "reschedule_appointment"
	state["tool_result"] = sub_result.get("tool_result")
	if sub_result.get("pending_clarification"):
		state["pending_clarification"] = sub_result["pending_clarification"]
	if sub_result.get("resolved_entities"):
		state["resolved_entities"] = sub_result["resolved_entities"]
	return state

def route_after_validation(state: Dict[str, Any]) -> str:
	"""
	Decides whether information is missing (clarify) or can continue.
	"""
	if state.get("pending_clarification"):
		return "clarify"
	return "continue"

def route_action(state: Dict[str, Any]) -> str:
	"""
	Decides the flow based on the selected action (unified intents).
	"""
	intent = state.get("extracted_intent", {}).get("intent")
	if intent == "create_appointment":
		return "create_appointment"
	if intent == "find_available_slots":
		return "find_available_slots"
	if intent == "list_appointments":
		return "list_appointments"
	if intent == "suggest_barber":
		return "suggest_barber"
	if intent == "reschedule_appointment":
		return "reschedule_appointment"
	if intent == "list_barbers":
		return "run_list_barbers_flow"
	# Default
	return "create_appointment"
# Node: run_list_barbers_flow
def run_list_barbers_flow(state: Dict[str, Any]) -> Dict[str, Any]:
	"""
	Returns the list of barbers (optionally for a given date).
	"""
	from app.data.repositories import BarberRepository
	barbers = BarberRepository.list()
	barber_list = [b.name for b in barbers]
	state["tool_result"] = {"barbers": barber_list}
	state["selected_action"] = "list_barbers"
	return state
"""
Node definitions for the LangGraph agent flow.
Each node is a pure function or one with controlled side effects.
"""
from typing import Any, Dict

# Node 1: load_session_context
def load_session_context(state: Dict[str, Any]) -> Dict[str, Any]:
	"""
	Loads history, structured state and relevant session context from persistent memory.
	"""
	session_id = state.get("session_id")
	if session_id:
		state["short_history"] = get_short_history(session_id)
		state["session_context"] = get_structured_memory(session_id)
	return state

# Node 2: interpret_request
def interpret_request(state: Dict[str, Any], dependencies: Dict[str, Any]) -> Dict[str, Any]:
	"""
	Uses the LLM to extract intent and entities from the input.
	"""
	from app.agent.schemas import ExtractedIntent, Intent
	from app.agent.prompts import INTENT_EXTRACTION_PROMPT
	from langchain_core.messages import SystemMessage, HumanMessage
	llm = dependencies["llm"]
	user_input = state.get("user_input", "")

	session_context = state.get("session_context", {})
	short_history = state.get("short_history", [])

	# Inject prior session context into system prompt so LLM can resolve entities across turns
	context_note = ""
	if session_context.get("last_requested_date") or session_context.get("last_requested_time"):
		date_str = session_context.get("last_requested_date", "")
		time_str = session_context.get("last_requested_time", "")
		# Build the exact confirmed ISO datetime so the LLM doesn't re-derive it from history
		confirmed_dt = f"{date_str}T{time_str}:00" if date_str and time_str else ""
		is_real_time = time_str and time_str != "00:00"
		if is_real_time:
			context_note += (
				f"\n\nCurrent session context: the date and time ALREADY CONFIRMED for this booking are "
				f"date={date_str}, time={time_str} (ISO: {confirmed_dt}). "
				f"Use EXACTLY the ISO value {confirmed_dt!r} in the `date` field. "
				f"DO NOT recalculate the date from history — it has already been resolved."
			)
		elif date_str:
			context_note += (
				f"\n\nCurrent session context: the date ALREADY CONFIRMED for this booking is {date_str}. "
				f"The time has NOT yet been specified — extract it from the user's current message. "
				f"For example if they say 'at 1pm' use 13:00, if they say 'at 10' use 10:00. "
				f"DO NOT use 00:00 as the time."
			)
	if session_context.get("last_barber_id"):
		context_note += f" Barber previously mentioned: {session_context['last_barber_id']}."
	# If a reschedule is in progress, look up the original appointment time so LLM can resolve "same time"
	if session_context.get("last_intent") == "reschedule_appointment" or session_context.get("last_intent") == "create_appointment":
		try:
			from app.data.repositories import AppointmentRepository, ClientRepository
			client_id = session_context.get("last_client_id")
			barber_id = session_context.get("last_barber_id")
			if client_id and barber_id:
				appts = AppointmentRepository.list_by_client(client_id)
				matches = [a for a in appts if a.barber_id == barber_id and a.status == "scheduled"]
				if matches:
					orig = matches[0].start_datetime
					context_note += (
						f" The client's current appointment with that barber is on {orig.strftime('%Y-%m-%d')} at {orig.strftime('%H:%M')}."
						f" If the user says 'same time' or does not mention a time, use {orig.strftime('%H:%M')}."
						f" If the user says 'tomorrow' or 'the day after tomorrow' without a time, calculate the date relative to today ({__import__('datetime').date.today().isoformat()}) and combine it with {orig.strftime('%H:%M')}."
					)
		except Exception:
			pass
	if session_context.get("last_intent"):
		context_note += (
			f" The current intent (if the user does not indicate another) is: {session_context['last_intent']}."
			f" If the user's message is just a piece of data (name, email, barber), keep that intent."
		)

	try:
		structured_llm = llm.with_structured_output(ExtractedIntent, method="json_schema")
		from datetime import date as _date
		today = _date.today()
		today_iso = today.isoformat()
		today_weekday = ["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"][today.weekday()]
		date_anchor = (
			f"\n\nToday is {today_weekday} {today_iso}. "
			f"Use this date as reference to resolve relative expressions such as "
			f"'tomorrow', 'on Friday', 'next Monday', etc. "
		)
		messages = [
			SystemMessage(content=INTENT_EXTRACTION_PROMPT + date_anchor + context_note),
		]
		for turn in short_history[-4:]:
			role = turn.get("role", "")
			content = turn.get("content", "")
			if role == "user":
				messages.append(HumanMessage(content=content))
			elif role == "assistant":
				from langchain_core.messages import AIMessage
				messages.append(AIMessage(content=content))
		messages.append(HumanMessage(content=user_input))
		result = _retry(lambda: structured_llm.invoke(messages), retries=3, base_delay=0.5)
		if isinstance(result, ExtractedIntent):
			parsed = result.dict()
		else:
			parsed = ExtractedIntent(**result).dict()
		# If the LLM does not detect any intent, request clarification
		intent = parsed.get("intent")
		if not intent:
			parsed["intent"] = None
			parsed["clarification_needed"] = True
		state["extracted_intent"] = parsed
	except Exception as e:
		state["extracted_intent"] = {
			"intent": None,
			"barber_reference": None,
			"date_reference": None,
			"time_reference": None,
			"reschedule_modifier": None,
			"ambiguity": "error_parse",
			"clarification_needed": True
		}
		state["llm_error"] = str(e)
	return state

# Node 3: resolve_contextual_entities
def resolve_contextual_entities(state: Dict[str, Any]) -> Dict[str, Any]:
	"""
	Copies the LLM output as resolved_entities and fills missing fields from session memory.
	"""
	parsed = state.get("extracted_intent", {})
	if "resolved_entities" in parsed:
		state["resolved_entities"] = dict(parsed["resolved_entities"])
	else:
		state["resolved_entities"] = dict(parsed)
	resolved = state["resolved_entities"]
	session_context = state.get("session_context", {})
	# Fill in missing date from previous session context.
	# Also correct if the LLM re-derived the date from history and got something different:
	# when user_input does not contain date-related words, trust the session.
	if session_context.get("last_requested_date"):
		date_str = session_context["last_requested_date"]
		time_str = session_context.get("last_requested_time", "00:00")
		try:
			from datetime import datetime as _dt
			session_date = _dt.fromisoformat(f"{date_str}T{time_str}:00")
		except Exception:
			session_date = None
		user_input = state.get("user_input", "").lower()
		date_words = ("monday","tuesday","wednesday","thursday","friday","saturday","sunday",
					  "today","tomorrow","yesterday","next","date","day",
					  "january","february","march","april",
					  "may","june","july","august","september","october","november","december")
		user_mentions_date = any(w in user_input for w in date_words)
		if session_date:
			session_time_is_placeholder = (session_date.hour == 0 and session_date.minute == 0)
			if not resolved.get("date"):
				resolved["date"] = session_date.isoformat()
			elif not user_mentions_date:
				# LLM re-derived date from history — override with session date
				# But if session time is 00:00 (placeholder) and LLM extracted a real time, keep it
				if session_time_is_placeholder:
					try:
						from datetime import datetime as _dt_merge
						llm_dt = _dt_merge.fromisoformat(resolved["date"])
						if llm_dt.hour != 0 or llm_dt.minute != 0:
							# Merge session date + LLM's extracted time
							merged = session_date.replace(hour=llm_dt.hour, minute=llm_dt.minute, second=0)
							resolved["date"] = merged.isoformat()
						else:
							resolved["date"] = session_date.isoformat()
					except Exception:
						resolved["date"] = session_date.isoformat()
				else:
					resolved["date"] = session_date.isoformat()
	# Fill in client_id and client_email from previous session context
	if not resolved.get("client_id") and session_context.get("last_client_id"):
		resolved["client_id"] = session_context["last_client_id"]
	if not resolved.get("client_email") and session_context.get("last_client_email"):
		resolved["client_email"] = session_context["last_client_email"]
	# Fill in barber from previous session context
	if not resolved.get("barber_id") and session_context.get("last_barber_id"):
		resolved["barber_id"] = session_context["last_barber_id"]
	# Retrieve appointment_id from previous session context
	if not resolved.get("appointment_id") and session_context.get("last_appointment_id"):
		resolved["appointment_id"] = session_context["last_appointment_id"]
	# For reschedule: if date has no time (T00:00:00), patch in the original appointment's time
	intent = resolved.get("intent") or session_context.get("last_intent")
	if intent == "reschedule_appointment" and resolved.get("date"):
		try:
			from datetime import datetime as _dt2
			dt_check = _dt2.fromisoformat(resolved["date"])
			if dt_check.hour == 0 and dt_check.minute == 0:
				# Try to find original appointment and use its time
				client_id = resolved.get("client_id") or session_context.get("last_client_id")
				barber_id = (resolved.get("barber_id") or session_context.get("last_barber_id") or "").lower()
				if client_id:
					from app.data.repositories import AppointmentRepository
					appts = AppointmentRepository.list_by_client(client_id)
					matches = [a for a in appts if a.status == "scheduled"]
					if barber_id:
						matches = [a for a in matches if a.barber_id == barber_id] or matches
					if matches:
						original_time = matches[0].start_datetime
						resolved["date"] = dt_check.replace(
							hour=original_time.hour,
							minute=original_time.minute,
							second=0
						).isoformat()
		except Exception:
			pass
	# Recover ongoing intent if the LLM did not detect one (e.g.: user only provided a piece of data)
	if not resolved.get("intent") and session_context.get("last_intent"):
		resolved["intent"] = session_context["last_intent"]
		state["extracted_intent"] = dict(state.get("extracted_intent") or {})
		state["extracted_intent"]["intent"] = session_context["last_intent"]
	return state

# Node 4: validate_request_completeness
def validate_request_completeness(state: Dict[str, Any]) -> Dict[str, Any]:
	"""
	Validates whether there is enough information to execute the action.
	"""
	resolved = state.get("resolved_entities", {})
	intent = state.get("extracted_intent", {}).get("intent")
	missing = []

	if intent == "create_appointment":
		if not resolved.get("barber_id"):
			missing.append("barber_id")
		if not resolved.get("date"):
			missing.append("date")
	elif intent == "find_available_slots":
		if not resolved.get("date"):
			missing.append("date")
		# barber_id is optional
	elif intent == "list_appointments":
		# email is enough to identify a client; only ask for client_id if neither is provided
		if not resolved.get("client_id") and not resolved.get("client_email"):
			missing.append("client_email")
	elif intent == "suggest_barber":
		if not resolved.get("date"):
			missing.append("date")
	elif intent == "reschedule_appointment":
		# appointment_id is optional if barber_id or client can identify it unambiguously
		has_identifier = (
			resolved.get("appointment_id")
			or resolved.get("barber_id")
			or resolved.get("client_email")
			or resolved.get("client_id")
		)
		if not has_identifier:
			missing.append("appointment_id")
		if not resolved.get("date"):
			missing.append("date")
	# Other intents may have their own rules

	state["pending_clarification"] = missing if missing else None
	return state

# Node 5: decide_action
def decide_action(state: Dict[str, Any]) -> Dict[str, Any]:
	"""
	Determines the concrete action to execute.
	"""
	if state.get("pending_clarification"):
		state["selected_action"] = "clarification"
	else:
		state["selected_action"] = state.get("extracted_intent", {}).get("intent")
	return state

# Node 6: execute_tools
def execute_tools(state: Dict[str, Any]) -> Dict[str, Any]:
	"""
	Executes tools based on the selected action.

	Note: create_appointment and reschedule_appointment are no longer handled here —
	those flows are delegated to BookingAgent and RescheduleAgent respectively
	from run_booking_flow and run_reschedule_flow.
	"""
	action = state.get("selected_action")
	resolved = state.get("resolved_entities", {})
	tool_result = None

	def missing_fields(required, resolved):
		return [field for field in required if resolved.get(field) is None]

	from app.tools.availability import check_availability
	from app.tools.barber_tools import find_available_slots, list_appointments, suggest_barber
	from app.tools.contracts import (
		CheckAvailabilityInput, FindAvailableSlotsInput, ListAppointmentsInput, SuggestBarberInput
	)

	if action == "create_appointment":
		# Delegated to BookingAgent — this path should not arrive here
		# but left as a safety fallback
		tool_result = {"success": False, "reason": "routing_error", "detail": "use run_booking_flow"}
	elif action == "reschedule_appointment":
		# Delegated to RescheduleAgent — this path should not arrive here
		tool_result = {"success": False, "reason": "routing_error", "detail": "use run_reschedule_flow"}
	elif action == "find_available_slots":
		# Es obligatorio tener al menos uno: date o barber_id
		if not resolved.get("date") and not resolved.get("barber_id"):
			state["pending_clarification"] = ["date", "barber_id"]
			state["tool_result"] = None
			return state
		# Convert date to datetime and extract time if applicable
		from datetime import datetime
		date_val = resolved.get("date")
		dt = None
		start_time = None
		if isinstance(date_val, str):
			try:
				dt = datetime.fromisoformat(date_val)
			except Exception:
				pass
		elif isinstance(date_val, datetime):
			dt = date_val
		if dt:
			# Si tiene hora distinta de 00:00, usar como start_time
			if dt.hour != 0 or dt.minute != 0:
				start_time = f"{dt.hour:02d}:{dt.minute:02d}"
		slots_input = FindAvailableSlotsInput(
			barber_id=resolved.get("barber_id"),
			date=dt,
			duration_minutes=resolved.get("duration_minutes", 60),
			start_time=start_time
		)
		try:
			tool_result = find_available_slots(slots_input).dict()
		except Exception as _exc:
			_log.warning("find_available_slots: unexpected tool error: %s", _exc)
			tool_result = {"success": False, "reason": "tool_error", "detail": str(_exc)}
	elif action == "list_appointments":
		if not resolved.get("client_id") and not resolved.get("client_email"):
			state["pending_clarification"] = ["client_email"]
			state["tool_result"] = None
			return state
		# Resolve real client_id from email if available
		client_id = resolved.get("client_id")
		client_email = resolved.get("client_email")
		if client_email:
			from app.data.repositories import ClientRepository
			existing = ClientRepository.find_by_email(client_email)
			if existing:
				client_id = existing.client_id
				resolved["client_id"] = client_id
		list_input = ListAppointmentsInput(
			client_id=client_id,
			barber_id=resolved.get("barber_id", None)
		)
		try:
			tool_result = list_appointments(list_input).dict()
		except Exception as _exc:
			_log.warning("list_appointments: unexpected tool error: %s", _exc)
			tool_result = {"success": False, "reason": "tool_error", "detail": str(_exc)}
	elif action == "suggest_barber":
		required = ["date", "duration_minutes"]
		missing = missing_fields(required, resolved)
		if missing:
			state["pending_clarification"] = missing
			state["tool_result"] = None
			return state
		suggest_input = SuggestBarberInput(
			date=resolved.get("date"),
			duration_minutes=resolved.get("duration_minutes", 60)
		)
		try:
			tool_result = suggest_barber(suggest_input).dict()
		except Exception as _exc:
			_log.warning("suggest_barber: unexpected tool error: %s", _exc)
			tool_result = {"success": False, "reason": "tool_error", "detail": str(_exc)}
	else:
		tool_result = {"unsupported_action": action}

	state["tool_result"] = tool_result
	return state

# Node 7: compose_response
def compose_response(state: Dict[str, Any], dependencies: Dict[str, Any]) -> Dict[str, Any]:
	"""
	Drafts the final response using only validated data and the LLM.
	"""
	llm = dependencies["llm"]
	action = state.get("selected_action")
	tool_result = state.get("tool_result")

	def deterministic_response(action, tool_result):
		if action == "run_list_barbers_flow" or action == "list_barbers":
			if tool_result and tool_result.get("barbers"):
				return "Available barbers: " + ", ".join(tool_result["barbers"])
			else:
				return "No barbers found."
		pending = state.get("pending_clarification")
		if (not action or action in [None, "", "clarification"]) and not pending:
			return "Hello! I'm your barbershop scheduling assistant. I can help you book, check availability, list your appointments, or suggest a barber. What do you need?"
		if not tool_result:
			return "I couldn't get availability yet. I'll need to review the requested date or barber."
		if isinstance(tool_result, dict):
			if tool_result.get("success") is False:
				reason = tool_result.get("reason", "Unknown error")
				return f"Could not complete action '{action}': {reason}."
			if tool_result.get("unsupported_action"):
				return f"Action '{action}' is not supported."
			if action == "create_appointment" and tool_result.get("appointment_id"):
				return f"Appointment booked successfully. ID: {tool_result['appointment_id']}"
			if action == "find_available_slots" and tool_result.get("slots") is not None:
				slots = tool_result["slots"]
				if slots:
					return f"Available slots: {slots}"
				else:
					return "No slots available for the given criteria."
			if action == "list_appointments" and tool_result.get("appointments") is not None:
				appts = tool_result["appointments"]
				if appts:
					return f"Your appointments: {appts}"
				else:
					return "No appointments found for your account."
			if action == "suggest_barber" and tool_result.get("barber_id"):
				return f"Suggested barber: {tool_result['barber_id']}"
		return f"Result for action '{action}': {tool_result}"

	pending = state.get("pending_clarification")
	user_input = state.get("user_input", "")

	try:
		fields_map = {
			"barber_id": "the barber you want to book with",
			"date": "the date and time of the appointment",
			"client_id": "your full name",
			"client_email": "your email (to identify or register you)",
			"appointment_id": "the ID of the appointment to modify",
			"duration_minutes": "the appointment duration in minutes",
		}
		if pending and not tool_result:
			missing_labels = [fields_map.get(f, f) for f in pending]
			prompt = (
				f"The user said: '{user_input}'.\n"
				f"You need to ask them for missing information: {', '.join(missing_labels)}.\n"
				f"Write a short, friendly clarification request.\n"
				f"IMPORTANT: Respond in the SAME LANGUAGE the user used."
			)
		else:
			prompt = (
				f"The user said: '{user_input}'.\n"
				f"The action performed is: '{action}'.\n"
				f"Action result: {tool_result}.\n"
				f"Write a clear and friendly response. Include relevant details, conflicts, alternatives or confirmations as applicable. Do not invent data.\n"
				f"IMPORTANT: Respond in the SAME LANGUAGE the user used."
			)
		result = _retry(lambda: llm.invoke(prompt), retries=2, base_delay=0.5)
		response = None
		# Robust handling of LLM response
		if result is None:
			response = None
		elif hasattr(result, "content"):
			response = result.content
		elif isinstance(result, dict) and "content" in result:
			response = result["content"]
		else:
			response = str(result)
		if not response or response.strip() == "" or response == "None":
			response = deterministic_response(action, tool_result)
	except Exception as e:
		response = deterministic_response(action, tool_result)
	state["response_text"] = response
	return state

# Node 8: persist_session_state
def persist_session_state(state: Dict[str, Any]) -> Dict[str, Any]:
	"""
	Persists the new session context and relevant state to persistent memory.
	"""
	session_id = state.get("session_id")
	if session_id:
		context_updates = {}
		resolved = state.get("resolved_entities", {})
		from app.data.repositories import BarberRepository
		if "barber_id" in resolved:
			barber_id = resolved["barber_id"]
			if barber_id and isinstance(barber_id, str) and BarberRepository.get(barber_id.lower()):
				context_updates["last_barber_id"] = barber_id.lower()
		if resolved.get("client_id"):
			context_updates["last_client_id"] = resolved["client_id"]
		if resolved.get("client_email"):
			context_updates["last_client_email"] = resolved["client_email"]
		# Persist current intent for retrieval in the next turn
		intent = resolved.get("intent") or state.get("extracted_intent", {}).get("intent")
		if intent:
			context_updates["last_intent"] = intent
		if resolved.get("date"):
			from datetime import datetime
			dt = resolved["date"]
			if isinstance(dt, str):
				try:
					dt = datetime.fromisoformat(dt)
				except Exception:
					pass
			if isinstance(dt, datetime):
				context_updates["last_requested_date"] = dt.date().isoformat()
				context_updates["last_requested_time"] = dt.time().isoformat(timespec="minutes")
		if "appointment_id" in resolved:
			context_updates["last_appointment_id"] = resolved["appointment_id"]
		tool_result = state.get("tool_result", {})
		if isinstance(tool_result, dict):
			# create/reschedule: appointment_id at top level
			if tool_result.get("appointment_id"):
				context_updates["last_appointment_id"] = tool_result["appointment_id"]
			# list_appointments: if only one result, remember it for follow-up actions
			elif tool_result.get("appointments") and len(tool_result["appointments"]) == 1:
				context_updates["last_appointment_id"] = tool_result["appointments"][0]["appointment_id"]
		update_structured_memory(session_id, context_updates)
		# Save the current turn to short history
		append_to_short_history(session_id, {"role": "user", "content": state.get("user_input", "")})
		append_to_short_history(session_id, {"role": "assistant", "content": state.get("response_text", "")})
	return state

# Node 9: trace_run

from app.observability.logging import trace_langsmith
@trace_langsmith
def trace_run(state: Dict[str, Any]) -> Dict[str, Any]:
	"""
	Persists structured logging and trace metadata.
	"""
	from app.observability.logging import log_structured, trace_langsmith
	log_structured({
		"event": "agent_run",
		"session_id": state.get("session_id"),
		"user_input": state.get("user_input"),
		"response_text": state.get("response_text"),
		"selected_action": state.get("selected_action"),
		"tool_result": state.get("tool_result"),
		"resolved_entities": state.get("resolved_entities"),
		"session_context": state.get("session_context"),
	})
	return state