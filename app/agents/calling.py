"""Agent 1: dial, play the menu, record every response."""
from langchain_core.runnables import RunnableConfig

from app import config as settings
from app.db import postgres
from app.llm import understand
from app.rag import ask_faq

MENU = "Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule."
REPLIES = {
    "1": ("confirm", "Thank you, your visit is noted. I have a few quick questions."),
    "2": ("cancel", "Your visit is cancelled and the slot is released. You can book again any time."),
    "3": ("reschedule", "Sure, let us find another time."),
}
SAFETY_ADVICE = ("Please switch the appliance off at the mains, unplug it only if safe, and do not use it. "
                 "If you see fire or smell gas, leave the home and call emergency services (112). "
                 "A person from our team will call you urgently.")
STOP_CALLING = "Understood. We will not call you again."
NOT_KNOWN = "I do not have that information. A person from our team will call you about it."


def calling_agent(state: dict, config: RunnableConfig) -> dict:
    run_config = config
    phone = run_config["configurable"]["phone"]
    case = dict(state["case"])
    run_id, visit_id = state["run_id"], case["visit_id"]
    phone.start(case["customer_id"], case["name"])

    if postgres.is_do_not_call(case["customer_id"]):
        postgres.log_response(run_id, visit_id, 0, "blocked")
        case["outcome"] = "blocked"
        return {"case": case}

    case["outcome"] = "no_answer"
    for attempt in range(1, settings.MAX_DIAL_ATTEMPTS + 1):
        if not phone.dial():
            postgres.log_response(run_id, visit_id, attempt, "no_answer")
            continue
        if case.get("wait_id"):
            phone.say(f"Hello {case['name']}, a slot tomorrow, "
                      f"{settings.SLOT_LABELS[case['offer_slot']]}, has opened up.")
        _menu(phone, case, run_id, attempt)
        break
    case["turns"] = list(phone.turns)
    return {"case": case}


def _menu(phone, case: dict, run_id: str, attempt: int) -> None:
    visit_id = case["visit_id"]
    for _ in range(settings.MAX_KEY_ATTEMPTS):
        phone.say(MENU)
        pressed = phone.press()
        if pressed in REPLIES:
            postgres.log_response(run_id, visit_id, attempt, "key", pressed)
            case["outcome"], message = REPLIES[pressed]
            phone.say(message)
            return
        if pressed is None:
            postgres.log_response(run_id, visit_id, attempt, "no_input")
            continue
        postgres.log_response(run_id, visit_id, attempt, "wrong_key", pressed)
        if len(pressed) > 2 and _spoken_instead_of_key(phone, case, pressed):
            return
        phone.say("Sorry, that is not a valid option.")
    case["outcome"] = "wrong_key"
    phone.say("We could not record your choice. A person from our team will contact you.")


def _spoken_instead_of_key(phone, case: dict, speech: str) -> bool:
    """A caller may talk instead of pressing a key. Act at once on opt-outs and safety risks."""
    try:
        heard = understand("menu choice", speech)
    except Exception:
        return False   # treated as a wrong key; three of those go to a person
    if heard.question and not (heard.do_not_call or heard.urgent_safety_risk):
        answer, _ = ask_faq(heard.question, heard.language)
        if answer.answerable and answer.answer:
            phone.say(answer.answer)
        else:
            case["followups"] = case["followups"] + [f"Answer the customer's question: {heard.question}"]
            phone.say(NOT_KNOWN)
    if heard.do_not_call:
        postgres.mark_do_not_call(case["customer_id"])
        case.update(do_not_call=True, outcome="opted_out")
        phone.say(STOP_CALLING)
    elif heard.urgent_safety_risk:
        case.update(urgent=True, outcome="urgent")
        phone.say(SAFETY_ADVICE)
    return heard.do_not_call or heard.urgent_safety_risk
