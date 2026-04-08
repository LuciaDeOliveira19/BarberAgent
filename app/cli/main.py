import typer
from typing import Optional
import uuid
import json

from app.sessions.memory_store import get_short_history, append_to_short_history, get_structured_memory, update_structured_memory
from app.graph.graph import build_agent_graph
from app.graph.state import AgentState

from app.dependencies import build_dependencies
from app.data.seed import setup_database

app = typer.Typer()

_ACTIVE_SESSIONS = {}

def get_or_create_session(session_id: Optional[str]) -> str:
	if session_id is None:
		session_id = str(uuid.uuid4())
		typer.echo(f"[INFO] New session created: {session_id}")
	_ACTIVE_SESSIONS[session_id] = True
	return session_id


@app.command()
def chat(session_id: Optional[str] = typer.Option(None, help="Session ID (if not provided, a new one is created)"), debug: bool = typer.Option(False, help="Debug mode")):
	"""Start a chat with the agent, supports multiple sessions and debug mode."""
	# Initialize database and dependencies
	setup_database()
	sid = get_or_create_session(session_id)
	typer.echo(f"[INFO] Using session: {sid}")
	dependencies = build_dependencies()
	graph = build_agent_graph(dependencies)
	while True:
		user_input = typer.prompt("You")
		if user_input.lower() in ["exit", "quit", "bye"]:
			break
		# --- Short-term memory ---
		append_to_short_history(sid, {"role": "user", "content": user_input})
		short_history = get_short_history(sid)
		structured = get_structured_memory(sid)
		# --- Initial state for the graph ---
		state: AgentState = {
			"session_id": sid,
			"user_input": user_input,
			"short_history": short_history,
			"session_context": structured,
		}
		# Execute the graph
		result = graph.invoke(state)
		# The final state is in result (can be dict or AgentState)
		response = result.get("response_text", "[No response]")
		append_to_short_history(sid, {"role": "agent", "content": response})
		typer.echo(f"Agent: {response}")
		if debug:
			debug_info = {
				"session_id": sid,
				"short_history": short_history,
				"structured_memory": structured,
				"agent_state": result
			}
			typer.echo("[DEBUG] " + json.dumps(debug_info, indent=2, ensure_ascii=False))

if __name__ == "__main__":
	app()