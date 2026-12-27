"""Command line entry point. Run `python -m app.main -h`."""
import argparse
import json
import uuid

from app import config
from app.channel import InteractivePhone, ScriptedPhone
from app.db import mongo, postgres
from app.graph import build_graph, run_day
from app.scenarios import DEMO_SCRIPT, TEST_CASES


def reset() -> None:
    postgres.reset()
    mongo.reset()


def ask_staff(ticket: dict) -> str:
    print(f"\n[HUMAN HANDOFF] {ticket['visit_id']} {ticket['customer']}: {ticket['reason']}")
    for item in ticket["open_items"]:
        print(f"    - {item}")
    answer = input("    confirm / cancel / Enter to leave open: ").strip().lower()
    return answer if answer in ("confirm", "cancel") else "leave_open"


def print_schedule() -> None:
    print(f"\nSchedule for {config.TOMORROW} (mode: {config.LLM_MODE})")
    for r in postgres.schedule_by_technician():
        flag = " URGENT" if r["priority"] == "urgent" else ""
        print(f"{r['technician']:7} {r['slot']}  {r['visit']:5} {r['customer']:14} "
              f"{r['status']}{flag} - {r['reason']}")


def print_human_cases() -> None:
    print("\nCases sent to a human (MongoDB: decision_logs.find({sent_to_human: true}))")
    for c in mongo.cases_sent_to_human():
        print(f"{c['visit_id']:5} {c['customer']:14} {c['reason']}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["reset", "day", "case", "talk", "schedule", "human",
                                            "sample-doc", "trace-success", "trace-fail", "graph"])
    parser.add_argument("target", nargs="?", help="case number (case) or visit id (talk)")
    parser.add_argument("--review", action="store_true", help="answer human handoffs yourself")
    parser.add_argument("--voice", action="store_true", help="talk: speak and listen aloud")
    args = parser.parse_args()
    run_id = f"run-{uuid.uuid4().hex[:8]}"
    review = ask_staff if args.review else None

    if args.command == "graph":
        print(build_graph().get_graph().draw_mermaid())
        return
    if args.command == "schedule":
        print_schedule()
        return
    if args.command == "human":
        print_human_cases()
        return
    if args.command == "sample-doc":
        print(json.dumps(mongo.db().extractions.find_one({}, {"_id": 0}), indent=2,
                         ensure_ascii=False, default=str))
        return

    reset()
    if args.command == "reset":
        print("Databases reset with mock data.")
        return
    if args.command == "day":
        run_day(ScriptedPhone(DEMO_SCRIPT, echo=True), run_id, review=review)
        print_schedule()
        print_human_cases()
    elif args.command == "case":
        title, visit, customer, script = TEST_CASES[int(args.target or 1)]
        print(f"Case: {title}")
        result = run_day(ScriptedPhone({customer: script}, echo=True), run_id, only=[visit],
                         waiting_list=False, review=review, run_name=f"test_case_{args.target}")
        print(json.dumps(result, indent=2, ensure_ascii=False))
    elif args.command == "talk":
        if args.voice:
            from app.voice import VoicePhone
        phone = VoicePhone() if args.voice else InteractivePhone()
        run_day(phone, run_id, only=[args.target or "V01"], waiting_list=False, review=ask_staff)
        print_schedule()
    elif args.command == "trace-success":
        title, visit, customer, script = TEST_CASES[7]
        run_day(ScriptedPhone({customer: script}, echo=True), run_id, only=[visit],
                waiting_list=False, run_name="trace_success")
    elif args.command == "trace-fail":
        # strict=True lets the simulated model timeout escape, so the whole trace shows as failed.
        title, visit, customer, script = TEST_CASES[7]
        run_day(ScriptedPhone({customer: script}, echo=True), run_id, only=[visit],
                waiting_list=False, fail_model=True, strict=True, run_name="trace_fail")


if __name__ == "__main__":
    main()
