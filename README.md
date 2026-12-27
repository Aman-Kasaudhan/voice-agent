# Voice AI agent: confirming tomorrow's repair visits

Three agents on one LangGraph call each customer, collect details and build the technician schedule.
The phone line is simulated in text or by voice (laptop speaker and microphone). All data is mock data.

**Shared traces**

* [Successful trace](https://aws.smith.langchain.com/o/83558d5f-730e-4cd5-adf6-640cc00b16fd/a/repair-voice-agent/projects/p/bca41370-2f74-4cc9-af95-c47311acd23a?start_time=2026-12-27T17%3A48%3A34.015916Z&peek_project=bca41370-2f74-4cc9-af95-c47311acd23a&peek=01a2b89e-5560-7475-9932-f0fa61adc65a&peeked_trace=01a2b89e-5560-7475-9932-f0fa61adc65a&peekedConversationId=run-c8d055d9&trace_id=01a2b89e-5560-7475-9932-f0fa61adc65a&run_id=01a2b89e-5560-7475-9932-f0fa61adc65a)
* [Failed trace](https://aws.smith.langchain.com/o/83558d5f-730e-4cd5-adf6-640cc00b16fd/a/repair-voice-agent/projects/p/bca41370-2f74-4cc9-af95-c47311acd23a?start_time=2026-12-27T17%3A48%3A38.96945Z&peek_project=bca41370-2f74-4cc9-af95-c47311acd23a&peek=01a2b89e-68ba-72f2-a3b2-5e1736e311e4&peeked_trace=01a2b89e-68ba-72f2-a3b2-5e1736e311e4&peekedConversationId=run-988b8e11&trace_id=01a2b89e-68ba-72f2-a3b2-5e1736e311e4&run_id=01a2b89e-68ba-72f2-a3b2-5e1736e311e4&scroll_to=error)

## Setup

Needs Python 3.11+ and Docker (or your own PostgreSQL and MongoDB).

```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
docker compose up -d
cp .env.example .env
python -m app.main day
```

`LLM_MODE=offline` (default) needs no API key: rule-based stand-ins replace the model and only understand
the phrasings used in the demo and tests. For real free text set `LLM_MODE=groq` and `GROQ_API_KEY`.

## Commands

| Command | What it does |
|---|---|
| `python -m app.main day` | All 10 visits, then the waiting list, then the schedule. Add `--review` to answer handoffs |
| `python -m app.main case 6` | One of the 8 test cases |
| `python -m app.main talk V01` | You type as the customer (`audio:clip.wav` for speech, needs a Groq key) |
| `python -m app.main talk V01 --voice` | Voice call: hear the agent, answer by microphone (needs a Groq key) |
| `python -m app.main schedule` | SQL query: tomorrow's schedule by technician |
| `python -m app.main human` | MongoDB query: cases sent to a human |
| `python -m app.main sample-doc` | One saved MongoDB document |
| `python -m app.main trace-success` / `trace-fail` | The two LangSmith traces |
| `python -m app.main graph` | Mermaid source of the compiled graph |
| `pytest` | Test cases and safety checks |

`day`, `case`, `talk` and the trace commands reset both databases first. `pytest` does too.

## LangSmith traces

1. In `.env` set `LANGSMITH_TRACING=true`, `LANGSMITH_API_KEY`, and `LLM_MODE=groq` so real model calls appear.
2. Run `python -m app.main trace-success`, then `python -m app.main trace-fail`.
3. In smith.langchain.com open each run (`trace_success`, `trace_fail`) and use **Share**.

The failed run is a simulated model timeout that is deliberately left uncaught. In normal runs the same
error is caught and the case goes to a human.

## How it works

See [docs/flow.md](docs/flow.md) and [docs/integration_design.pdf](docs/integration_design.pdf).

* **LangGraph**: state, conditional routing, a loop over customers, and `interrupt()` for the human handoff.
* **LangChain**: prompt, model and Pydantic structured output (`app/llm.py`).
* **RAG**: BM25 keyword retrieval over `data/faq.md` and `data/price_list.md`, then an answer only from
  that text. Otherwise the agent says it does not know and creates a human follow-up.
* **The model reads, code decides.** Booking rules are plain Python (`decide`), so each choice is
  repeatable and has a one-line reason.

## Why two databases

| Data | Database | Why |
|---|---|---|
| Customers, visits, technicians, waiting list | PostgreSQL | Related records that must stay consistent (foreign keys) |
| Final schedule | PostgreSQL | Needs transactions and a unique constraint to prevent double booking |
| Call responses | PostgreSQL | Fixed columns, easy to count and join with visits |
| Transcripts | MongoDB | Variable-length nested turns, read as one document |
| Extracted JSON | MongoDB | Stored as produced; the schema can gain fields without a migration |
| Agent decision logs | MongoDB | Append-only audit records, filtered by flags such as `sent_to_human` |

## No double booking

Two partial unique indexes in `app/db/schema.sql`: one active visit per technician, date and slot, and one
active slot per visit. A move releases the old slot and takes the new one in one transaction, so a failed
move keeps the original booking. Tests cover a direct duplicate insert and parallel bookings.

## Queries

SQL: `app/db/queries.sql`. MongoDB, cases sent to a human:

```js
db.decision_logs.find({ sent_to_human: true }, { _id: 0 }).sort({ created_at: 1 })
```

One saved document (`extractions`):

```json
{
  "run_id": "run-demo",
  "visit_id": "V08",
  "asked": "appliance problem",
  "reply": "मशीन से जलने की बदबू आ रही है",
  "extracted": {
    "language": "hi",
    "appliance_problem": "मशीन से जलने की बदबू आ रही है",
    "landmark": null,
    "preferred_slot": null,
    "slot_certainty": "not_mentioned",
    "availability": "not_mentioned",
    "urgent_safety_risk": true,
    "do_not_call": false,
    "question": null
  }
}
```

## Assumptions

* Four 2-hour slots and 3 technicians give 12 places; 10 are booked, so 09-11 and 11-13 start full.
* A held slot (no answer, unclear, urgent, opted out) is not given away until a person decides.
* Waiting-list customers are called, and booked only if they confirm.
* "Reschedule" offers another time tomorrow; another day goes to a person.

## Limitations

* No real telephony. `app/channel.py` is the place for a Twilio or Exotel adapter.
* The retry is immediate; a real system would wait and respect calling hours.
* The graph checkpoint is in memory, so pending handoffs do not survive a restart.
* The agent asks detail questions in English and romanised Hindi; other messages are English only.
* Keyword safety rules may over-escalate ("there is no smoke"). That is the intended direction of error.
