"""The eight required test cases plus the safety guarantees. Needs PostgreSQL and MongoDB running."""
from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest

from app import config
from app.channel import ScriptedPhone
from app.db import mongo, postgres
from app.graph import run_day
from app.llm import understand
from app.main import reset
from app.rag import ask_faq
from app.scenarios import DEMO_SCRIPT, TEST_CASES


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    monkeypatch.setattr(config, "LLM_MODE", "offline")
    from app.llm import extract_chain
    extract_chain.cache_clear()
    reset()


def run_case(number: int):
    _, visit, customer, script = TEST_CASES[number]
    phone = ScriptedPhone({customer: script})
    (result,) = run_day(phone, f"test-{number}", only=[visit], waiting_list=False)
    said = " ".join(t["text"] for t in phone.turns if t["who"] == "agent")
    return result, said


def responses(visit="V01"):
    return [(r["kind"], r["key_pressed"]) for r in postgres.query(
        "SELECT kind, key_pressed FROM call_responses WHERE visit_id=%s ORDER BY id", (visit,))]


def test_1_wrong_key():
    result, said = run_case(1)
    assert responses() == [("wrong_key", "7")] * 3
    assert "not a valid option" in said and result["sent_to_human"]


def test_2_no_answer():
    result, _ = run_case(2)
    assert responses() == [("no_answer", None)] * 2
    assert result["action"] == "hold" and result["sent_to_human"]


def test_3_confirmed_but_not_home():
    result, said = run_case(3)
    assert "move the visit" in said
    assert result["action"] == "hold" and result["sent_to_human"]


def test_4_vague_time():
    result, said = run_case(4)
    assert "one exact slot" in said
    assert result["sent_to_human"] and result["slot"] == "09-11"   # original slot kept


def test_5_full_slot():
    result, said = run_case(5)
    assert "is full" in said
    assert (result["action"], result["slot"]) == ("book", "16-18")


def test_6_burning_smell():
    result, said = run_case(6)
    assert "switch the appliance off" in said
    assert result["priority"] == "urgent" and result["sent_to_human"]


def test_7_unknown_price():
    result, said = run_case(7)
    assert "do not have that information" in said and "Rs" not in said
    assert result["action"] == "book" and result["sent_to_human"]


def test_8_do_not_call():
    result, _ = run_case(8)
    assert postgres.is_do_not_call("C01") and result["sent_to_human"]
    phone = ScriptedPhone()
    (again,) = run_day(phone, "test-8b", only=["V01"], waiting_list=False)
    assert again["outcome"] == "blocked" and phone.turns == []


def test_full_day_fills_freed_slots_without_double_booking():
    run_day(ScriptedPhone(DEMO_SCRIPT), "test-day")
    rows = postgres.schedule_by_technician()
    keys = [(r["technician"], r["slot"]) for r in rows]
    assert len(keys) == len(set(keys)) == 12
    assert {"V-W1", "V-W3", "V-W4"} <= {r["visit"] for r in rows}
    assert mongo.cases_sent_to_human("test-day")


def test_database_rejects_double_booking():
    with pytest.raises(psycopg.errors.UniqueViolation):
        postgres.query("INSERT INTO schedule (visit_id, technician_id, visit_date, slot, status, reason) "
                       "VALUES ('V07','T1',%s,'09-11','held','clash')", (config.TOMORROW,))


def test_parallel_bookings_cannot_share_the_last_place():
    with ThreadPoolExecutor(4) as pool:   # one technician is free at 14-16
        won = list(pool.map(lambda v: postgres.place(v, "14-16", "confirmed", "race"),
                            ["V01", "V02", "V03", "V04"]))
    assert sum(t is not None for t in won) == 1
    assert len(postgres.schedule_by_technician()) == 10   # losers keep their original slot


def test_human_can_cancel_at_the_handoff():
    _, visit, customer, script = TEST_CASES[2]
    run_day(ScriptedPhone({customer: script}), "test-hitl", only=[visit], waiting_list=False,
            review=lambda ticket: "cancel")
    assert postgres.current_slot(visit) is None


@pytest.mark.parametrize("reply", ["मुझे दोबारा कॉल मत करना", "Dobara call mat karna", "Stop calling"])
def test_opt_out_in_other_words(reply):
    assert understand("appliance problem", reply).do_not_call


def test_safety_rule_still_works_when_model_is_down():
    assert understand("appliance problem", "there is smoke", fail=True).urgent_safety_risk
    with pytest.raises(TimeoutError):
        understand("appliance problem", "not cooling", fail=True)


def test_faq_answers_known_questions():
    answer, _ = ask_faq("What is the visit charge?")
    assert answer.answerable and "299" in answer.answer


def test_question_spoken_at_the_menu_is_answered():
    phone = ScriptedPhone({"C01": {"keys": ["what is the visit charge?", "2"]}})
    run_day(phone, "test-menu", only=["V01"], waiting_list=False)
    assert any("299" in t["text"] for t in phone.turns)
