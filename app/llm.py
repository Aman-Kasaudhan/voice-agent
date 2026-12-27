"""LangChain model calls: prompt -> model -> validated Pydantic object."""
from functools import lru_cache

from langchain_core.runnables import Runnable, RunnableLambda

from app import config, offline
from app.prompts import EXTRACT_PROMPT, FAQ_PROMPT
from app.rules import apply_safety_rules
from app.schemas import Extraction, FaqAnswer


def _groq(schema):
    from langchain_core.rate_limiters import InMemoryRateLimiter
    from langchain_groq import ChatGroq

    model = ChatGroq(model=config.GROQ_MODEL, temperature=0, max_retries=4,
                     rate_limiter=InMemoryRateLimiter(requests_per_second=0.4))
    return model.with_structured_output(schema, method="json_schema", strict=True)


@lru_cache
def extract_chain() -> Runnable:
    if config.LLM_MODE == "groq":
        return EXTRACT_PROMPT | _groq(Extraction)
    return RunnableLambda(lambda x: offline.extract(x["asked"], x["reply"]), name="offline_extractor")


def _nothing_understood() -> Extraction:
    return Extraction(language="en", appliance_problem=None, landmark=None, preferred_slot=None,
                      slot_certainty="not_mentioned", availability="not_mentioned",
                      urgent_safety_risk=False, do_not_call=False, question=None)


def understand(asked: str, reply: str, fail: bool = False) -> Extraction:
    """Extract one reply. `fail=True` simulates a model timeout for the failed-trace demo."""
    chain = extract_chain()
    if fail:
        def timeout(_):
            raise TimeoutError("Simulated model timeout")
        chain = RunnableLambda(timeout, name="model_call_that_times_out")
    try:
        result = chain.invoke({"asked": asked, "reply": reply}, config={"run_name": "extract_reply"})
    except Exception:
        # Even with the model down, a safety risk or an opt-out must not be missed.
        fallback = apply_safety_rules(_nothing_understood(), reply)
        if fallback.urgent_safety_risk or fallback.do_not_call:
            return fallback
        raise
    return apply_safety_rules(result, reply)


def answer_from_context(question: str, language: str, context: str, entries: dict) -> FaqAnswer:
    if config.LLM_MODE == "groq":
        chain = FAQ_PROMPT | _groq(FaqAnswer)
    else:
        chain = RunnableLambda(lambda x: offline.answer(x["question"], entries), name="offline_faq")
    return chain.invoke({"question": question, "language": language, "context": context},
                        config={"run_name": "faq_answer"})
