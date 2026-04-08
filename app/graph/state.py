from typing import TypedDict, List, Dict, Optional, Any

class AgentState(TypedDict, total=False):
    session_id: str
    client_id: str
    user_input: str
    short_history: List[Dict[str, Any]]
    extracted_intent: Optional[Dict[str, Any]]
    resolved_entities: Optional[Dict[str, Any]]
    pending_clarification: Optional[List[str]]
    selected_action: Optional[str]
    tool_result: Optional[Dict[str, Any]]
    response_text: Optional[str]
    session_context: Dict[str, Any]
    trace_id: str

# Example of persisted session_context
# {
#   "last_barber_id": "juan",
#   "last_requested_date": "2026-04-06",
#   "last_requested_time": "15:00",
#   "last_appointment_id": "apt_789",
#   "last_candidate_slots": [...],
#   "last_action": "create_appointment"
# }