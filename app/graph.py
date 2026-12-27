"""LangGraph wiring of the three agents, the call loop and the human handoff."""
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from app.agents.calling import calling_agent
from app.agents.decision import decision_agent
from app.agents.detail import detail_agent
from app.db import mongo, postgres
from app.state import DayState, new_case


def next_customer(state: DayState) -> dict:
    """Take the next booked visit; once those are done, call the waiting list for freed slots."""
    if state["queue"]:
        job, *rest = state["queue"]
        return {"case": new_case(job), "queue": rest}
    slots = postgres.open_slots() if state["use_waiting_list"] else []
    person = postgres.next_waiting(state["tried_waiting"]) if slots else None
    if not person:
        return {"case": None}
    job = {"visit_id": f"V-{person['id']}", "customer_id": person["customer_id"], "name": person["name"],
           "appliance": person["appliance"], "wait_id": person["id"],
           "offer_slot": person["preferred_slot"] if person["preferred_slot"] in slots else slots[0]}
    return {"case": new_case(job), "tried_waiting": state["tried_waiting"] + [person["id"]]}


def human_handoff(state: DayState, config: RunnableConfig) -> dict:
    """Pause the graph until a person answers. Nothing above interrupt() has side effects,
    because LangGraph re-runs this node from the top on resume."""
    ticket = state["case"]["decision"]
    answer = interrupt(ticket)          # "leave_open" | "confirm" | "cancel"
    visit_id = ticket["visit_id"]
    if answer == "confirm" and postgres.current_slot(visit_id):
        postgres.place(visit_id, postgres.current_slot(visit_id), "confirmed", "Confirmed by staff")
        postgres.set_visit_status(visit_id, "confirmed")
    elif answer == "cancel":
        postgres.release(visit_id, "Cancelled by staff")
        postgres.set_visit_status(visit_id, "cancelled")
    mongo.save("decision_logs", {"run_id": state["run_id"], "visit_id": visit_id,
                                 "agent": "human", "action": answer, "sent_to_human": False})
    return {}


def after_next(state: DayState) -> str:
    return "calling_agent" if state["case"] else END


def after_call(state: DayState) -> str:
    return "detail_agent" if state["case"]["outcome"] in ("confirm", "reschedule") else "decision_agent"


def after_decision(state: DayState) -> str:
    return "human_handoff" if state["case"]["decision"]["sent_to_human"] else "next_customer"


def build_graph():
    g = StateGraph(DayState)
    for node in (next_customer, calling_agent, detail_agent, decision_agent, human_handoff):
        g.add_node(node.__name__, node)
    g.add_edge(START, "next_customer")
    g.add_conditional_edges("next_customer", after_next, ["calling_agent", END])
    g.add_conditional_edges("calling_agent", after_call, ["detail_agent", "decision_agent"])
    g.add_edge("detail_agent", "decision_agent")
    g.add_conditional_edges("decision_agent", after_decision, ["human_handoff", "next_customer"])
    g.add_edge("human_handoff", "next_customer")
    return g.compile(checkpointer=InMemorySaver())


def booked_jobs(only: list | None = None) -> list:
    rows = postgres.query(
        "SELECT v.id AS visit_id, v.customer_id, c.name, v.appliance FROM visits v "
        "JOIN customers c ON c.id=v.customer_id WHERE v.id LIKE 'V__' ORDER BY v.id")
    return [r for r in rows if not only or r["visit_id"] in only]


def run_day(phone, run_id: str, *, only=None, waiting_list=True, review=None,
            fail_model=False, strict=False, run_name="repair_day_run") -> list:
    """Run the calls. `review(ticket)` returns the human's answer for each handoff."""
    graph = build_graph()
    run_config = {"configurable": {"thread_id": run_id, "phone": phone,
                                   "fail_model": fail_model, "strict": strict},
                  "recursion_limit": 200, "run_name": run_name, "tags": ["voice-agent"]}
    state = graph.invoke({"run_id": run_id, "queue": booked_jobs(only), "use_waiting_list": waiting_list,
                          "tried_waiting": [], "case": None, "results": []}, run_config)
    while state.get("__interrupt__"):
        ticket = state["__interrupt__"][0].value
        answer = review(ticket) if review else "leave_open"
        state = graph.invoke(Command(resume=answer), run_config)
    return state["results"]
