# DebateCrew AgentOps: system design

## Overview

**Problem.** A single model answer to "should we do X?" hides the counter-case, the sourcing and the model's sensitivity to framing and order.

**What it does.** Runs a structured debate between two agents, fact-checks and scores it with a third, re-scores it with the order flipped, and writes a decision memo. Every turn, source, score and token is stored.

## Tech stack, and why

| Choice | Why | Why not the alternative |
|---|---|---|
| CrewAI **Flow** for orchestration | The order of work is fixed (research, rounds, judge, checks), and a Flow states it in code with typed state | A hierarchical Crew lets a manager model decide the order, which costs tokens and makes runs harder to reproduce |
| Four agents | Each has a distinct job and prompt | A separate fact-checker and memo writer would re-read the whole transcript twice more; the judge already has it |
| Custom `BaseLLM` over official SDKs | One place for structured output, stop-reason checks, budget cap and ledger; exact control of Claude features (web search, effort, refusal fallbacks) | CrewAI's built-in model routing hides usage and stop reasons I need for the ledger and error handling |
| Server-sent events | One-way stream from server to browser, automatic reconnect with `Last-Event-ID` | WebSockets add a two-way protocol the app never uses |
| Append-only event log | Live view, reconnect and replay all read the same rows, and the static showcase is an export of them | Storing only final state would need a second mechanism for replay |
| SQLite | One user, one process, no server to run | Postgres would add setup for no gain at this scale |
| Judge gets A and B, not Proponent and Opponent | Removes the role label as a cue, and makes the swap test meaningful | Telling the judge the sides invites agreement with "for" or "against" |
| Memo rendered by code | The memo cannot disagree with the verdict | A summarizing model call could soften or change the conclusion |
| Fake LLM provider | Tests and CI run free and deterministic, and the harness can be exercised | Recording real responses goes stale whenever a prompt changes |
| Static showcase on Vercel | No key on a public server, no running cost, nothing to abuse | A live public backend would let any visitor spend the API budget, and SQLite plus background threads do not fit serverless functions |

## Architecture

```mermaid
flowchart TB
    subgraph Browser
      UI[Next.js dashboard]
    end
    subgraph Backend
      API[FastAPI]
      SVC[service: one thread per debate]
      FLOW[DebateFlow]
      LLM[CrewLLM]
      PROV[Provider layer]
    end
    DB[(SQLite)]
    EXT[Claude, OpenAI or compatible API]

    UI -->|POST /api/debates| API
    API --> SVC --> FLOW
    FLOW --> LLM --> PROV --> EXT
    LLM -->|tokens and cost| DB
    FLOW -->|events and state| DB
    API -->|SSE /events| UI
    DB --> API
```

## One debate, in order

```mermaid
sequenceDiagram
    participant U as Dashboard
    participant A as API
    participant F as Flow
    participant M as Models
    U->>A: POST /api/debates
    A-->>U: debate id
    U->>A: GET /events (SSE)
    A->>F: start in a background thread
    F->>M: Researcher with web search
    M-->>F: cited sources
    F-->>U: sources
    loop each round
        F->>M: Proponent turn
        F-->>U: turn
        F->>M: Opponent turn
        F-->>U: turn
    end
    F->>M: Judge, pro first
    F-->>U: verdict
    par bias checks
        F->>M: Judge, con first
    and
        F->>M: Panel judge (optional)
    end
    F-->>U: bias, cost, done
```

## Data model

```mermaid
erDiagram
    DEBATE ||--o{ EVENT : logs
    DEBATE ||--o{ LEDGER_ENTRY : costs
    DEBATE }o--o{ UPLOAD : uses
    DEBATE {
      string id
      string motion
      string status
      json state_json
      datetime created_at
    }
    EVENT {
      int seq
      string type
      json payload_json
    }
    LEDGER_ENTRY {
      string role
      string model
      int input_tokens
      int output_tokens
      int web_searches
      float cost_usd
      int latency_ms
      string stop_reason
    }
    UPLOAD {
      string id
      string filename
      text text
    }
```

## Debate states

```mermaid
stateDiagram-v2
    [*] --> queued
    queued --> running: thread starts
    running --> running: research, rounds, judge, checks
    running --> done: memo saved
    running --> error: refusal, truncation, budget, API error
    done --> [*]
    error --> [*]
```

A debate never stays `running` after a failure: the service catches every exception, stores the message and emits a `failed` event. A failed swap or panel call only raises a warning, so the main verdict is kept.

## Judge anonymization and swap

```mermaid
flowchart LR
    T[Transcript] --> A1[Order 1: Proponent is A, speaks first]
    T --> A2[Order 2: Opponent is A, speaks first]
    A1 --> V1[Verdict in A and B]
    A2 --> V2[Verdict in A and B]
    V1 --> R1[Map back to pro and con]
    V2 --> R2[Map back to pro and con]
    R1 --> C{Same winner?}
    R2 --> C
    C -->|yes| OK[Held on swap]
    C -->|no| BAD[Flagged as flipped]
```

## CI and delivery

```mermaid
flowchart LR
    P[Push to main] --> B[backend: ruff and pytest]
    P --> W[frontend: npm ci, lint, build]
    B --> D[docker compose build]
    W --> D
    P --> V[Vercel builds the showcase from frontend/]
```

The Vercel step runs once the repository is connected to a Vercel project.

## Build timeline

```mermaid
gantt
    title DebateCrew AgentOps
    dateFormat YYYY-MM-DD
    axisFormat %b %d
    section Built
    Flow, API, dashboard, eval harness :done, 2026-11-28, 2d
    In-app key management              :done, 2026-11-30, 1d
    Showcase mode and docs             :done, 2026-12-16, 1d
    section Next
    Real runs and full eval            :active, 2026-12-17, 2d
    Publish recorded debates           :2026-12-19, 1d
```

## Failure handling

| Case | Behaviour |
|---|---|
| `stop_reason` is `max_tokens` | One retry with twice the room, then an error |
| `stop_reason` is `refusal` | Error with the refusal category; on supported Claude models the server-side fallback is requested first |
| `stop_reason` is `pause_turn` | The partial turn is sent back so the web search loop can finish |
| Monthly spend at the cap | The next call is blocked before it is sent |
| Model without a known price | Cost shows `—` instead of a guess |
| Browser disconnects | SSE resumes from the last event id |

## Trade-offs

- **Sequential turns.** The Opponent answers the Proponent, which reads like a debate but gives the Opponent an information edge in each round. The swap check changes the order the judge reads, not the order the turns were written.
- **One judge call for everything.** Cheaper and consistent, but a long output and a single point of failure.
- **Budget check is per call.** A call already in flight can push spend slightly past the cap.
- **Citations come from search snippets.** "Supported" means the snippet supports the claim, not that the whole page was verified.
- **In-process threads.** Restarting the API abandons a running debate.

## Glossary

| Term | Meaning |
|---|---|
| Motion | The statement being argued |
| Evidence pack | Numbered sources the debaters may cite |
| Claim flag | The judge's ruling on one factual claim: supported, unsupported or uncited |
| Position swap | Re-judging with anonymized sides and flipped order |
| Swap consistency | Share of debates where both orders give the same winner |
| Cohen's kappa | Agreement between two judges, corrected for chance |
| Ledger | Table of tokens and cost for every model call |
| SSE | Server-sent events, a one-way HTTP stream |
| Showcase | Read-only static build that replays recorded debates |
