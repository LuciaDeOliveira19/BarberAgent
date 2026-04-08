"""
Main agent graph definition using LangGraph.
"""

from langgraph.graph import StateGraph, START, END
from app.graph import nodes
from app.graph.state import AgentState


def build_agent_graph(dependencies):
	graph = StateGraph(AgentState)

	# Register nodes
	graph.add_node("load_session_context", nodes.load_session_context)
	graph.add_node("interpret_request", lambda state: nodes.interpret_request(state, dependencies))
	graph.add_node("resolve_contextual_entities", nodes.resolve_contextual_entities)
	graph.add_node("validate_request_completeness", nodes.validate_request_completeness)
	graph.add_node("decide_action", nodes.decide_action)
	graph.add_node("execute_tools", nodes.execute_tools)
	graph.add_node("compose_response", lambda state: nodes.compose_response(state, dependencies))
	graph.add_node("persist_session_state", nodes.persist_session_state)
	graph.add_node("trace_run", nodes.trace_run)
	# Extra nodes for branching
	graph.add_node("clarify_request", nodes.clarify_request)
	graph.add_node("run_booking_flow", nodes.run_booking_flow)
	graph.add_node("run_availability_flow", nodes.run_availability_flow)
	graph.add_node("run_listing_flow", nodes.run_listing_flow)
	graph.add_node("run_suggestion_flow", nodes.run_suggestion_flow)
	graph.add_node("run_reschedule_flow", nodes.run_reschedule_flow)
	graph.add_node("run_list_barbers_flow", nodes.run_list_barbers_flow)

	# Main edges
	graph.add_edge(START, "load_session_context")
	graph.add_edge("load_session_context", "interpret_request")
	graph.add_edge("interpret_request", "resolve_contextual_entities")
	graph.add_edge("resolve_contextual_entities", "validate_request_completeness")

	# Branching after completeness validation
	graph.add_conditional_edges(
		"validate_request_completeness",
		nodes.route_after_validation,
		{
			"clarify": "clarify_request",
			"continue": "decide_action"
		}
	)

	# Branching after deciding action (unified intents)
	graph.add_conditional_edges(
		"decide_action",
		nodes.route_action,
		{
			"create_appointment": "run_booking_flow",
			"find_available_slots": "run_availability_flow",
			"list_appointments": "run_listing_flow",
			"suggest_barber": "run_suggestion_flow",
			"reschedule_appointment": "run_reschedule_flow",
			"run_list_barbers_flow": "run_list_barbers_flow"
		}
	)
	graph.add_edge("run_list_barbers_flow", "compose_response")

	# Specialized flows converge in compose_response
	graph.add_edge("clarify_request", "compose_response")
	graph.add_edge("run_booking_flow", "compose_response")
	graph.add_edge("run_availability_flow", "compose_response")
	graph.add_edge("run_listing_flow", "compose_response")
	graph.add_edge("run_suggestion_flow", "compose_response")
	graph.add_edge("run_reschedule_flow", "compose_response")

	# End
	graph.add_edge("compose_response", "persist_session_state")
	graph.add_edge("persist_session_state", "trace_run")
	graph.add_edge("trace_run", END)

	return graph.compile()