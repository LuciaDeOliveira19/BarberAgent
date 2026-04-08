
import pytest
import uuid
from datetime import datetime


# ---------------------------------------------------------------------------
# Fixture: isolated DB with seeded barbers/client
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def isolated_db(monkeypatch, tmp_path):
    db_file = str(tmp_path / "test.db")
    import app.data.repositories as repo_module
    monkeypatch.setattr(repo_module, "DB_PATH", db_file)
    from app.data.repositories import init_db, BarberRepository, ClientRepository
    from app.domain.models import Barber, Client
    init_db()
    BarberRepository.create(Barber(barber_id="juan", name="Juan"))
    BarberRepository.create(Barber(barber_id="ana", name="Ana"))
    ClientRepository.create(Client(client_id="cli_1", name="Carlos", email="carlos@test.com"))
    yield


# ---------------------------------------------------------------------------
# Deterministic stub LLM — returns structured ExtractedIntent directly
# ---------------------------------------------------------------------------

class DummyStructuredLLM:
    """Returns a fixed ExtractedIntent based on a lookup table."""
    def __init__(self, responses: dict):
        self._responses = responses

    def invoke(self, messages):
        # Find matching key in last human message
        from langchain_core.messages import HumanMessage
        user_text = ""
        for m in reversed(messages):
            if isinstance(m, HumanMessage):
                user_text = m.content.lower()
                break
        for keyword, response in self._responses.items():
            if keyword in user_text:
                return response
        # Default: no intent
        from app.agent.schemas import ExtractedIntent
        return ExtractedIntent(clarification_needed=True)


class DummyLLM:
    """Wraps DummyStructuredLLM; also handles plain .invoke() for compose_response."""
    def __init__(self, responses: dict):
        self._responses = responses

    def with_structured_output(self, schema, method=None):
        return DummyStructuredLLM(self._responses)

    def invoke(self, prompt):
        return type("R", (), {"content": "[respuesta del agente]"})()


def make_create_intent(barber_id, date_iso):
    from app.agent.schemas import ExtractedIntent, Intent
    return ExtractedIntent(
        intent=Intent.create_appointment,
        barber_id=barber_id,
        client_email="carlos@test.com",
        date=date_iso,
        clarification_needed=False,
    )


def make_find_slots_intent(date_iso):
    from app.agent.schemas import ExtractedIntent, Intent
    return ExtractedIntent(
        intent=Intent.find_available_slots,
        date=date_iso,
        clarification_needed=False,
    )


def make_list_barbers_intent():
    from app.agent.schemas import ExtractedIntent, Intent
    return ExtractedIntent(intent=Intent.list_barbers, clarification_needed=False)


def make_list_appointments_intent(email):
    from app.agent.schemas import ExtractedIntent, Intent
    return ExtractedIntent(
        intent=Intent.list_appointments,
        client_email=email,
        clarification_needed=False,
    )


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

def test_book_available_slot():
    """Booking a free slot returns success and an appointment_id."""
    from app.graph.graph import build_agent_graph
    from app.graph.state import AgentState

    llm = DummyLLM({
        "book": make_create_intent("juan", "2026-04-07T15:00:00"),
    })
    graph = build_agent_graph({"llm": llm})
    state: AgentState = {"session_id": str(uuid.uuid4()), "user_input": "book with juan"}
    result = graph.invoke(state)
    assert result.get("tool_result", {}).get("success") is True
    assert result.get("tool_result", {}).get("appointment_id") is not None


def test_reject_booking_on_occupied_slot():
    """Booking an occupied slot returns slot_conflict."""
    from app.graph.graph import build_agent_graph
    from app.graph.state import AgentState
    from app.data.repositories import AppointmentRepository
    from app.domain.models import Appointment

    # Pre-occupy the slot
    AppointmentRepository.create(Appointment(
        appointment_id="apt_juan_pre",
        client_id="cli_1",
        barber_id="juan",
        start_datetime=datetime(2026, 4, 7, 15, 0),
        end_datetime=datetime(2026, 4, 7, 16, 0),
        status="scheduled",
    ))

    llm = DummyLLM({
        "occupied": make_create_intent("juan", "2026-04-07T15:00:00"),
    })
    graph = build_agent_graph({"llm": llm})
    state: AgentState = {"session_id": str(uuid.uuid4()), "user_input": "occupied"}
    result = graph.invoke(state)
    tool_result = result.get("tool_result", {})
    # When slot is occupied, tool_result comes from check_availability (available=False)
    # or from create_appointment (success=False, reason=slot_conflict)
    booking_failed = (
        tool_result.get("success") is False
        or tool_result.get("available") is False
    )
    assert booking_failed, f"Expected booking to fail, got: {tool_result}"


def test_check_availability():
    """find_available_slots returns a list of slots."""
    from app.graph.graph import build_agent_graph
    from app.graph.state import AgentState
    from datetime import date, timedelta

    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    llm = DummyLLM({
        "availability": make_find_slots_intent(f"{tomorrow}T10:00:00"),
    })
    graph = build_agent_graph({"llm": llm})
    state: AgentState = {"session_id": str(uuid.uuid4()), "user_input": "availability for tomorrow"}
    result = graph.invoke(state)
    slots = result.get("tool_result", {}).get("slots", [])
    assert isinstance(slots, list)
    assert len(slots) > 0


def test_list_barbers():
    """list_barbers returns the seeded barbers."""
    from app.graph.graph import build_agent_graph
    from app.graph.state import AgentState

    llm = DummyLLM({
        "barbers": make_list_barbers_intent(),
    })
    graph = build_agent_graph({"llm": llm})
    state: AgentState = {"session_id": str(uuid.uuid4()), "user_input": "what barbers do you have?"}
    result = graph.invoke(state)
    barbers = result.get("tool_result", {}).get("barbers", [])
    assert "Juan" in barbers
    assert "Ana" in barbers


def test_list_client_appointments():
    """list_appointments returns seeded appointments for a client identified by email."""
    from app.graph.graph import build_agent_graph
    from app.graph.state import AgentState
    from app.data.repositories import AppointmentRepository
    from app.domain.models import Appointment

    AppointmentRepository.create(Appointment(
        appointment_id="apt_test",
        client_id="cli_1",
        barber_id="ana",
        start_datetime=datetime(2026, 4, 7, 11, 0),
        end_datetime=datetime(2026, 4, 7, 12, 0),
        status="scheduled",
    ))

    llm = DummyLLM({
        "appointments": make_list_appointments_intent("carlos@test.com"),
    })
    graph = build_agent_graph({"llm": llm})
    state: AgentState = {"session_id": str(uuid.uuid4()), "user_input": "my appointments"}
    result = graph.invoke(state)
    appointments = result.get("tool_result", {}).get("appointments", [])
    assert len(appointments) == 1
    assert appointments[0]["barber_id"] == "ana"


def test_response_always_present():
    """Every graph run produces a non-empty response_text."""
    from app.graph.graph import build_agent_graph
    from app.graph.state import AgentState

    llm = DummyLLM({})  # no matching intent → clarification path
    graph = build_agent_graph({"llm": llm})
    state: AgentState = {"session_id": str(uuid.uuid4()), "user_input": "..."}
    result = graph.invoke(state)
    assert result.get("response_text")
    assert len(result["response_text"]) > 0
