DROP TABLE IF EXISTS schedule, call_responses, waiting_list, visits, technicians, customers CASCADE;

CREATE TABLE customers (
    id          TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    phone       TEXT NOT NULL,
    do_not_call BOOLEAN NOT NULL DEFAULT FALSE
);
CREATE TABLE technicians (
    id   TEXT PRIMARY KEY,
    name TEXT NOT NULL
);
CREATE TABLE visits (
    id          TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL REFERENCES customers(id),
    visit_date  DATE NOT NULL,
    appliance   TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'booked'
                CHECK (status IN ('booked','confirmed','cancelled','needs_human'))
);
CREATE TABLE waiting_list (
    id             TEXT PRIMARY KEY,
    customer_id    TEXT NOT NULL REFERENCES customers(id),
    appliance      TEXT NOT NULL,
    preferred_slot TEXT NOT NULL,
    position       INT  NOT NULL UNIQUE,
    status         TEXT NOT NULL DEFAULT 'waiting'
                   CHECK (status IN ('waiting','booked','declined','needs_human'))
);
CREATE TABLE call_responses (
    id         BIGSERIAL PRIMARY KEY,
    run_id     TEXT NOT NULL,
    visit_id   TEXT NOT NULL,
    attempt    INT  NOT NULL,
    kind       TEXT NOT NULL CHECK (kind IN ('no_answer','key','wrong_key','no_input','blocked')),
    key_pressed TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE schedule (
    id            BIGSERIAL PRIMARY KEY,
    visit_id      TEXT NOT NULL REFERENCES visits(id),
    technician_id TEXT NOT NULL REFERENCES technicians(id),
    visit_date    DATE NOT NULL,
    slot          TEXT NOT NULL CHECK (slot IN ('09-11','11-13','14-16','16-18')),
    status        TEXT NOT NULL CHECK (status IN ('held','confirmed','needs_human','released')),
    priority      TEXT NOT NULL DEFAULT 'normal' CHECK (priority IN ('normal','urgent')),
    reason        TEXT NOT NULL
);
-- No double booking: one active visit per technician slot, and one active slot per visit.
-- The database enforces this, so it holds even if two processes book at the same moment.
CREATE UNIQUE INDEX one_visit_per_technician_slot
    ON schedule (technician_id, visit_date, slot) WHERE status <> 'released';
CREATE UNIQUE INDEX one_active_slot_per_visit
    ON schedule (visit_id) WHERE status <> 'released';
