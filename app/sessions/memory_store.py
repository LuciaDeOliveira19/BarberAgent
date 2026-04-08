"""
Hybrid memory for agent sessions.
Layer 1: short conversation memory
Layer 2: structured memory
"""
from typing import List, Dict, Any, Optional


from app.data.repositories import SessionRepository
SHORT_HISTORY_SIZE = 8
_SESSION_STORE: Dict[str, Dict[str, Any]] = {}

def get_short_history(session_id: str) -> List[Dict[str, Any]]:
	"""Returns the last N messages of the session, persistent."""
	if session_id not in _SESSION_STORE:
		_SESSION_STORE[session_id] = SessionRepository.get(session_id)
	return _SESSION_STORE[session_id].get("short_history", [])

def append_to_short_history(session_id: str, message: Dict[str, Any]) -> None:
	"""Appends a message to the short history and persists it."""
	if session_id not in _SESSION_STORE:
		_SESSION_STORE[session_id] = SessionRepository.get(session_id)
	session = _SESSION_STORE[session_id]
	history = session.setdefault("short_history", [])
	history.append(message)
	if len(history) > SHORT_HISTORY_SIZE:
		session["short_history"] = history[-SHORT_HISTORY_SIZE:]
	SessionRepository.save(session_id, short_history=session["short_history"], structured_memory=session.get("structured_memory"), derived_memory=session.get("derived_memory"))

def get_structured_memory(session_id: str) -> Dict[str, Any]:
	"""Returns the persistent operational summary of the session."""
	if session_id not in _SESSION_STORE:
		_SESSION_STORE[session_id] = SessionRepository.get(session_id)
	return _SESSION_STORE[session_id].get("structured_memory", {})

def update_structured_memory(session_id: str, updates: Dict[str, Any]) -> None:
	"""Updates the persistent operational summary of the session."""
	if session_id not in _SESSION_STORE:
		_SESSION_STORE[session_id] = SessionRepository.get(session_id)
	session = _SESSION_STORE[session_id]
	memory = session.setdefault("structured_memory", {})
	memory.update(updates)
	SessionRepository.save(session_id, short_history=session.get("short_history"), structured_memory=memory, derived_memory=session.get("derived_memory"))

# Capa 3 opcional: derived memory
def get_derived_memory(session_id: str) -> Dict[str, Any]:
	if session_id not in _SESSION_STORE:
		_SESSION_STORE[session_id] = SessionRepository.get(session_id)
	return _SESSION_STORE[session_id].get("derived_memory", {})

def update_derived_memory(session_id: str, updates: Dict[str, Any]) -> None:
	if session_id not in _SESSION_STORE:
		_SESSION_STORE[session_id] = SessionRepository.get(session_id)
	session = _SESSION_STORE[session_id]
	memory = session.setdefault("derived_memory", {})
	memory.update(updates)
	SessionRepository.save(session_id, short_history=session.get("short_history"), structured_memory=session.get("structured_memory"), derived_memory=memory)