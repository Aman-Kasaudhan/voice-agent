"""PostgreSQL: the source of truth for people, visits, call responses and the schedule."""
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from app import config, mock_data

HERE = Path(__file__).parent


def connect():
    return psycopg.connect(config.POSTGRES_URL, row_factory=dict_row, autocommit=True)


def query(sql: str, params: tuple = ()) -> list:
    with connect() as conn:
        cur = conn.execute(sql, params)
        return cur.fetchall() if cur.description else []


def reset() -> None:
    """Drop, recreate and load mock data."""
    with connect() as conn, conn.transaction():
        conn.execute((HERE / "schema.sql").read_text())
        for t in mock_data.TECHNICIANS:
            conn.execute("INSERT INTO technicians VALUES (%s, %s)", t)
        for c in mock_data.CUSTOMERS:
            conn.execute("INSERT INTO customers (id, name, phone) VALUES (%s, %s, %s)", c)
        for vid, cid, appliance, tech, slot in mock_data.VISITS:
            conn.execute("INSERT INTO visits (id, customer_id, visit_date, appliance) VALUES (%s,%s,%s,%s)",
                         (vid, cid, config.TOMORROW, appliance))
            conn.execute("INSERT INTO schedule (visit_id, technician_id, visit_date, slot, status, reason) "
                         "VALUES (%s,%s,%s,%s,'held','Original booking, not yet confirmed')",
                         (vid, tech, config.TOMORROW, slot))
        for pos, (wid, cid, appliance, slot) in enumerate(mock_data.WAITING_LIST, 1):
            conn.execute("INSERT INTO waiting_list (id, customer_id, appliance, preferred_slot, position) "
                         "VALUES (%s,%s,%s,%s,%s)", (wid, cid, appliance, slot, pos))


def current_slot(visit_id: str):
    rows = query("SELECT slot, technician_id FROM schedule WHERE visit_id=%s AND status<>'released'", (visit_id,))
    return rows[0]["slot"] if rows else None


def open_slots() -> list:
    """Slots with at least one free technician tomorrow, in time order."""
    used = {r["slot"]: r["n"] for r in query(
        "SELECT slot, count(*) AS n FROM schedule WHERE visit_date=%s AND status<>'released' GROUP BY slot",
        (config.TOMORROW,))}
    total = len(mock_data.TECHNICIANS)
    return [s for s in config.SLOTS if used.get(s, 0) < total]


def place(visit_id: str, slot: str, status: str, reason: str, priority: str = "normal"):
    """Put a visit in a slot (or update it in place). Returns the technician id, or None if full.

    Moving releases the old row and books the new one in one transaction, so a failed
    booking never loses the customer's original slot.
    """
    with connect() as conn, conn.transaction():
        old = conn.execute("SELECT id, slot, technician_id FROM schedule "
                           "WHERE visit_id=%s AND status<>'released' FOR UPDATE", (visit_id,)).fetchone()
        if old and old["slot"] == slot:
            conn.execute("UPDATE schedule SET status=%s, reason=%s, priority=%s WHERE id=%s",
                         (status, reason, priority, old["id"]))
            return old["technician_id"]
        techs = [r["id"] for r in conn.execute("SELECT id FROM technicians ORDER BY id").fetchall()]
        for tech in techs:
            try:
                with conn.transaction():  # savepoint: a clash only undoes this attempt
                    if old:
                        conn.execute("UPDATE schedule SET status='released' WHERE id=%s", (old["id"],))
                    conn.execute(
                        "INSERT INTO schedule (visit_id, technician_id, visit_date, slot, status, priority, reason) "
                        "VALUES (%s,%s,%s,%s,%s,%s,%s)",
                        (visit_id, tech, config.TOMORROW, slot, status, priority, reason))
                return tech
            except psycopg.errors.UniqueViolation:
                continue
    return None


def release(visit_id: str, reason: str) -> None:
    query("UPDATE schedule SET status='released', reason=%s WHERE visit_id=%s AND status<>'released'",
          (reason, visit_id))


def set_visit_status(visit_id: str, status: str) -> None:
    query("UPDATE visits SET status=%s WHERE id=%s", (status, visit_id))


def add_visit(visit_id: str, customer_id: str, appliance: str) -> None:
    query("INSERT INTO visits (id, customer_id, visit_date, appliance) VALUES (%s,%s,%s,%s) "
          "ON CONFLICT (id) DO NOTHING", (visit_id, customer_id, config.TOMORROW, appliance))


def set_waiting_status(wait_id: str, status: str) -> None:
    query("UPDATE waiting_list SET status=%s WHERE id=%s", (status, wait_id))


def next_waiting(skip: list) -> dict | None:
    rows = query("SELECT w.*, c.name FROM waiting_list w JOIN customers c ON c.id=w.customer_id "
                 "WHERE w.status='waiting' AND c.do_not_call=FALSE AND NOT (w.id = ANY(%s)) "
                 "ORDER BY w.position LIMIT 1", (skip,))
    return rows[0] if rows else None


def is_do_not_call(customer_id: str) -> bool:
    return query("SELECT do_not_call FROM customers WHERE id=%s", (customer_id,))[0]["do_not_call"]


def mark_do_not_call(customer_id: str) -> None:
    query("UPDATE customers SET do_not_call=TRUE WHERE id=%s", (customer_id,))


def log_response(run_id: str, visit_id: str, attempt: int, kind: str, key: str | None = None) -> None:
    query("INSERT INTO call_responses (run_id, visit_id, attempt, kind, key_pressed) VALUES (%s,%s,%s,%s,%s)",
          (run_id, visit_id, attempt, kind, key))


def schedule_by_technician() -> list:
    return query((HERE / "queries.sql").read_text())
