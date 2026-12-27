"""Agent 2: collect problem, landmark and time slot from free speech, in Hindi or English."""
from langchain_core.runnables import RunnableConfig

from app import config as settings
from app.agents.calling import NOT_KNOWN, SAFETY_ADVICE, STOP_CALLING
from app.db import mongo, postgres
from app.llm import understand
from app.rag import ask_faq

QUESTIONS = {
    "appliance problem": "What problem is the appliance having? / Appliance mein kya dikkat hai?",
    "address landmark": "Please tell a landmark near your address. / Ghar ke paas koi landmark?",
    "preferred time slot": "Which time suits you: {options}? / Kaunsa time theek rahega?",
}


class Stop(Exception):
    """Raised to end the questions early (opt-out, safety risk, cancel, or a case for a human)."""


class Conversation:
    def __init__(self, state: dict, run_config: RunnableConfig):
        self.phone = run_config["configurable"]["phone"]
        self.fail = run_config["configurable"].get("fail_model", False)
        self.strict = run_config["configurable"].get("strict", False)
        self.run_id = state["run_id"]
        self.case = dict(state["case"])
        self.current = self.case.get("offer_slot") or postgres.current_slot(self.case["visit_id"])

    # --- one turn -------------------------------------------------------------------------
    def ask(self, asked: str, prompt: str):
        """Ask once and return the structured meaning, or None on silence."""
        self.phone.say(prompt)
        reply = self.phone.listen()
        if reply is None:
            return None
        try:
            heard = understand(asked, reply, fail=self.fail)
        except Exception as error:
            if self.strict:
                raise
            self.case["unclear"].append(f"Model call failed ({type(error).__name__}) on '{asked}'")
            raise Stop from error
        mongo.save("extractions", {"run_id": self.run_id, "visit_id": self.case["visit_id"],
                                   "asked": asked, "reply": reply, "extracted": heard.model_dump()})
        self.handle_interruptions(heard)
        return heard

    def handle_interruptions(self, heard) -> None:
        """Things a customer can say at any point, in priority order."""
        if heard.do_not_call:
            postgres.mark_do_not_call(self.case["customer_id"])
            self.case["do_not_call"] = True
            self.phone.say(STOP_CALLING)
            raise Stop
        if heard.urgent_safety_risk:
            self.case["urgent"] = True
            self.case["problem"] = self.case["problem"] or heard.appliance_problem or "Safety risk reported"
            self.phone.say(SAFETY_ADVICE)
            raise Stop
        if heard.question:
            self.answer_question(heard.question, heard.language)
        if heard.availability == "wants_cancel":
            self.case["cancel"] = True
            self.phone.say("Alright, I am cancelling tomorrow's visit.")
            raise Stop
        if heard.availability == "another_day":
            self.case["another_day"] = True
            self.phone.say("Noted. A person will call you to fix another day.")
            raise Stop

    def answer_question(self, question: str, language: str) -> None:
        result, _ = ask_faq(question, language)
        if result.answerable and result.answer:
            self.phone.say(result.answer)
        else:
            self.case["followups"].append(f"Answer the customer's question: {question}")
            self.phone.say(NOT_KNOWN)

    # --- the three details ----------------------------------------------------------------
    def collect(self, asked: str, key: str, field: str) -> None:
        for _ in range(2):   # one repeat if the reply was only a question
            heard = self.ask(asked, QUESTIONS[asked])
            if heard is None:
                return
            if heard.availability == "not_home":
                self.resolve_not_home()
                continue
            value = getattr(heard, field)
            self.case[key] = self.case[key] or value
            if value or not heard.question:
                return

    def resolve_not_home(self) -> None:
        """They will be away (possibly after pressing 1). Never send a technician on a guess."""
        heard = self.ask("move or cancel", "If you will not be home, should we move the visit "
                                           "to another time tomorrow, or cancel it?")
        if heard and heard.preferred_slot and heard.slot_certainty == "clear" \
                and heard.availability != "not_home":
            self.choose_slot(heard.preferred_slot)
            return
        self.case["unclear"].append("Said they will not be home but did not choose move or cancel")
        self.phone.say("A person from our team will call you. No technician will come until then.")
        raise Stop

    def time_slot(self) -> None:
        if self.case["slot"]:          # already settled while resolving 'not home'
            return
        options = ", ".join(settings.SLOT_LABELS[s] for s in settings.SLOTS)
        prompt = QUESTIONS["preferred time slot"].format(options=options)
        heard = self.ask("preferred time slot", prompt)
        if heard and heard.availability == "not_home":
            self.resolve_not_home()
            return
        if heard and heard.slot_certainty == "vague":
            heard = self.ask("preferred time slot", "Please say one exact slot: " + options + ".")
            if not heard or heard.slot_certainty != "clear":
                self.case["unclear"].append("Time preference stayed vague after asking twice")
                return
        wanted = heard.preferred_slot if heard else None
        if wanted:
            self.choose_slot(wanted)
        elif self.case["outcome"] == "reschedule":
            self.case["unclear"].append("Asked to reschedule but gave no new time")
        else:
            self.case["slot"] = self.current

    def choose_slot(self, wanted: str) -> None:
        available = postgres.open_slots()
        if wanted == self.current or wanted in available:
            self.case["slot"] = wanted
            return
        if not available:
            self.case["unclear"].append(f"Wanted {wanted}, but every slot tomorrow is full")
            return
        options = ", ".join(settings.SLOT_LABELS[s] for s in available)
        heard = self.ask("alternative time slot",
                         f"Sorry, {settings.SLOT_LABELS[wanted]} is full. Free times: {options}. Which one?")
        if heard and heard.preferred_slot in available and heard.slot_certainty == "clear":
            self.case["slot"] = heard.preferred_slot
        else:
            self.case["unclear"].append(f"Wanted full slot {wanted} and accepted no free alternative")


def detail_agent(state: dict, config: RunnableConfig) -> dict:
    talk = Conversation(state, config)
    try:
        talk.collect("appliance problem", "problem", "appliance_problem")
        talk.collect("address landmark", "landmark", "landmark")
        talk.time_slot()
    except Stop:
        pass
    talk.case["turns"] = list(talk.phone.turns)
    return {"case": talk.case}
