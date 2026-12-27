"""Agent 3: turn what happened on the call into a schedule change, with a one-line reason.

`decide` is plain code on purpose: scheduling must be predictable and explainable,
so the model only reads the customer's words and never books anything.
"""
from langchain_core.runnables import RunnableConfig

from app.db import mongo, postgres


def decide(case: dict, current_slot: str | None) -> dict:
    """action: book (confirm in a slot) | hold (keep slot, do not dispatch) | release | none."""
    waiting = bool(case.get("wait_id"))

    def result(action, reason, *, human=False, slot=current_slot, status="needs_human", priority="normal"):
        if waiting and action in ("hold", "release"):
            action = "none"          # a waiting customer has no slot to hold or release
        return {"action": action, "slot": slot, "reason": reason, "human": human,
                "status": status, "priority": priority}

    if case["outcome"] == "blocked":
        return result("hold", "On the do-not-call list; confirm by another channel", human=True)
    if case["do_not_call"]:
        return result("hold", "Asked not to be called again; confirm the visit without phoning",
                      human=True)
    if case["urgent"]:
        return result("hold", "Safety risk reported; a person must call now", human=True, priority="urgent")
    if case["cancel"] or case["outcome"] == "cancel":
        return result("release", "Customer cancelled; slot freed", status="cancelled")
    if case["another_day"]:
        return result("release", "Wants another day; slot freed, person to rebook", human=True)
    if case["outcome"] == "no_answer":
        reason = ("No answer; offered to the next person waiting" if waiting
                  else "No answer after two attempts; do not dispatch until a person confirms")
        return result("hold", reason, human=not waiting)
    if case["outcome"] == "wrong_key":
        extra = "; also has an unanswered question" if case["followups"] else ""
        return result("hold", "No valid key after three tries; a person must confirm" + extra, human=True)
    if case["unclear"]:
        return result("hold", case["unclear"][0], human=True)

    slot = case["slot"] or current_slot
    reason = "Confirmed from the waiting list into a free slot" if waiting else (
        "Confirmed, moved to the requested slot" if slot != current_slot else "Confirmed by customer")
    if case["followups"]:
        reason += "; a person still has to answer a question"
    return result("book", reason, human=bool(case["followups"]), slot=slot, status="confirmed")


def decision_agent(state: dict, config: RunnableConfig) -> dict:
    case, run_id = state["case"], state["run_id"]
    visit_id, waiting = case["visit_id"], case.get("wait_id")
    current = case.get("offer_slot") if waiting else postgres.current_slot(visit_id)
    plan = decide(case, current)
    technician = None

    if plan["action"] == "book":
        if waiting:
            postgres.add_visit(visit_id, case["customer_id"], case["appliance"])
        technician = postgres.place(visit_id, plan["slot"], "confirmed", plan["reason"])
        if technician is None:
            plan.update(action="hold", human=True, status="needs_human", slot=current,
                        reason=f"Slot {plan['slot']} filled before booking")
            if not waiting and current:    # keep the original slot, flagged for a person
                technician = postgres.place(visit_id, current, "needs_human", plan["reason"])
    elif plan["action"] == "hold" and plan["slot"]:
        technician = postgres.place(visit_id, plan["slot"], "needs_human", plan["reason"], plan["priority"])
    elif plan["action"] == "release":
        postgres.release(visit_id, plan["reason"])

    if waiting:
        if plan["action"] == "book":
            postgres.set_waiting_status(waiting, "booked")
        elif plan["human"]:
            postgres.set_waiting_status(waiting, "needs_human")
        elif case["outcome"] == "cancel" or case["cancel"]:
            postgres.set_waiting_status(waiting, "declined")
    else:
        postgres.set_visit_status(visit_id, plan["status"])

    record = {"run_id": run_id, "visit_id": visit_id, "customer": case["name"],
              "outcome": case["outcome"], "action": plan["action"], "slot": plan["slot"],
              "technician": technician, "priority": plan["priority"], "reason": plan["reason"],
              "sent_to_human": plan["human"], "open_items": case["unclear"] + case["followups"]}
    mongo.save("decision_logs", dict(record))
    mongo.save("transcripts", {"run_id": run_id, "visit_id": visit_id, "turns": case["turns"],
                               "details": {k: case[k] for k in ("problem", "landmark", "slot")}})
    return {"results": state["results"] + [record], "case": {**case, "decision": record}}
