from typing import Optional, TypedDict


class DayState(TypedDict):
    run_id: str
    queue: list              # calls still to make
    use_waiting_list: bool
    tried_waiting: list      # waiting-list ids already called in this run
    case: Optional[dict]     # the customer currently being handled
    results: list            # one decision per finished call


def new_case(job: dict) -> dict:
    return {**job, "outcome": None, "problem": None, "landmark": None, "slot": None,
            "urgent": False, "do_not_call": False, "cancel": False, "another_day": False,
            "unclear": [],      # reasons the visit itself cannot be decided automatically
            "followups": [],    # things a person must do that do not block the visit
            "turns": []}
