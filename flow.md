# Agent flow (LangGraph)

```mermaid
flowchart TD
    S([START]) --> N{next_customer<br/>booked visit, else waiting list<br/>if a slot is free}
    N -->|nobody left| E([END])
    N -->|case| C[1. calling_agent<br/>dial twice, menu up to 3 times]
    C -->|key 1 or 3| D[2. detail_agent<br/>problem, landmark, slot + FAQ RAG]
    C -->|key 2, no answer, wrong key,<br/>blocked, opt-out, urgent| A[3. decision_agent<br/>book / hold / release + reason]
    D --> A
    A -->|clear| N
    A -->|sent_to_human| H[[human_handoff<br/>interrupt and resume]]
    H --> N
```

## Decision rules, highest priority first

| Situation | Slot | Human |
|---|---|---|
| Do not call (now or earlier) | hold | yes |
| Burning smell, smoke, sparks, shock, gas | hold, urgent | yes |
| Cancel (key 2 or says so) | release | no |
| Wants another day | release | yes |
| No answer | hold (waiting list: try the next person) | yes |
| No valid key in 3 tries | hold | yes |
| Unclear: vague time, not home, full slot with no alternative, model failure | hold | yes |
| Confirmed | book | only if a question is unanswered |

A held slot is never given to the waiting list: cancelling someone who has not said so is worse than an idle slot.
