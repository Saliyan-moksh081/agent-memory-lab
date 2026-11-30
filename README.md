# Memory Lab

A hands-on AI agent project for learning how **working, episodic, and semantic memory** fit into an agent system. The goal is to inspect what an agent remembers, how it retrieves that information across sessions, and how different memory strategies affect answer quality and cost.

> **Project status:** Planning. This README describes the proposed weekend MVP. Application code has not started.

## Project goals

- Build a conversational agent using Google's Agent Development Kit (ADK) for Python.
- Use ADK's built-in development UI to chat with and inspect the agent.
- Learn how ADK sessions and session state provide short-term conversational context.
- Add persistent cross-session memory using PostgreSQL and, optionally, Chroma for vector retrieval.
- Compare memory strategies against the same seeded conversations and questions.
- Keep the first version local and small enough to build in a weekend.

## System architecture

```text
┌──────────────────────────────────────┐
│ Google ADK Web Dev UI (`adk web`)    │
│ Chat · sessions · traces · eval UI   │
└──────────────────┬───────────────────┘
                   │ user turn
┌──────────────────▼───────────────────┐
│ ADK Runner + root LlmAgent            │
│                                        │
│ - Current conversation / session state│
│ - Memory search and write tools       │
│ - Optional extraction / summarization │
└──────────┬──────────────────┬─────────┘
           │                  │
           │                  └── Gemini model (initial default)
           │                      via Google Gen AI / ADK
┌──────────▼────────────────────────────┐
│ PostgreSQL                            │
│ ADK session history/state             │
│ Durable memory records + provenance   │
└──────────┬────────────────────────────┘
           │ memory IDs + embeddings (optional)
┌──────────▼────────────────────────────┐
│ Chroma (optional vector index)         │
│ Semantic retrieval over episodes/facts │
└───────────────────────────────────────┘
```

ADK provides the agent runtime, `Runner`, session abstractions, tools, and local development UI. PostgreSQL is the durable relational store. Chroma is an optional retrieval index; PostgreSQL remains the source of truth for memory text and metadata.

### ADK context and memory responsibilities

- **Working / short-term memory:** ADK's current `Session`, its recent `events`, and `session.state`. Use `DatabaseSessionService` so sessions and state persist in PostgreSQL across application restarts.
- **Episodic memory:** Timestamped turns and events from conversations. ADK stores session events; the long-term memory layer can index selected session content and preserve links back to its source session/event.
- **Semantic memory:** Durable facts extracted from conversations, such as preferences, decisions, and ongoing goals. Store the canonical fact, confidence/category, source, and validity/supersession metadata in PostgreSQL.
- **Procedural memory (stretch goal):** Reusable instructions about how the agent should work. Defer until the core memory lifecycle works.

ADK distinguishes a `Session` (one conversation's history), `State` (session-scoped or user-scoped values), and `MemoryService` (searchable knowledge across sessions). ADK provides a `BaseMemoryService` interface and built-in in-memory and Google-managed memory services. The proposed PostgreSQL + Chroma long-term store will be an **ADK-compatible custom memory service and/or custom memory tools**. This keeps the project local while giving us a chance to learn how memory integration works.

### Request and memory lifecycle

1. The ADK Web UI sends a user turn to the ADK runner for the selected user and session.
2. ADK loads the session history/state from PostgreSQL and supplies the active conversation context to the agent.
3. When useful, the agent calls a memory-search tool backed by the custom memory service. Retrieval is scoped to the active user and can combine relational filters with Chroma vector results.
4. The agent answers using its current session context and the retrieved long-term memories.
5. ADK persists the new interaction in the session. A memory-write step indexes the episode and extracts candidate durable facts.
6. The long-term layer saves accepted facts and provenance in PostgreSQL and, if vector retrieval is enabled, upserts their embeddings into Chroma.
7. The development experience should make the session, memory tool calls/results, and stored memory records inspectable.

Memory writes are selective: retain session history as episodes, but promote only reusable information to semantic memory. When a fact changes, preserve the previous version and mark it superseded rather than silently overwriting history.

## Proposed tech stack

- **Python 3.11+** — required by the current Google ADK Python package.
- **Google Agent Development Kit (ADK) for Python (`google-adk`)** — agent definition, runner, sessions/state, tool integration, evaluation, and CLI.
- **ADK Web Dev UI (`adk web`)** — built-in local chat and development interface; no separate frontend framework for the MVP.
- **Gemini via ADK / Google Gen AI** — initial model choice. ADK supports other model integrations, but a provider comparison is outside the first milestone.
- **PostgreSQL** — persistent ADK sessions plus application-owned tables for long-term memories and provenance.
- **ADK `DatabaseSessionService` with an async PostgreSQL driver (`asyncpg`)** — durable ADK session/event/state storage. Install the ADK database extra (`google-adk[db]`) as required by its Python docs.
- **Chroma (`chromadb`, optional for the first milestone)** — vector index for semantic retrieval over stored episodes and facts. Memory text and metadata remain canonical in PostgreSQL.
- **`pytest` and ADK evaluation tools** — unit tests for memory operations plus multi-turn agent evaluation through the ADK CLI/UI.
- **Environment variables / local `.env` configuration** — Google model credentials and PostgreSQL connection settings; never commit API keys or passwords.

> A PostgreSQL client alone is not a database server. The project needs a reachable PostgreSQL instance and a connection URL. Chroma can be used in its local embedded mode or as a separately running service, depending on the chosen setup.

## Initial data model

ADK's `DatabaseSessionService` owns and manages its session schema. Application-owned tables hold the long-term memory model:

- **`memories`** — memory ID, user/profile ID, type (`episodic` or `semantic`), content, category, confidence, creation time, validity/supersession fields, and source session/event identifiers.
- **`memory_sources`** (optional if provenance is kept directly on `memories`) — links derived facts to one or more source sessions/events.
- **Chroma metadata** — memory ID, user/profile ID, memory type, and any filterable metadata needed to map vector results back to PostgreSQL records.

Chroma stores/retrieves vector representations; PostgreSQL remains the source of truth. Retrieval must be scoped by user/profile so one user's memories cannot be returned for another.

## Memory strategies to compare

Use the same seeded multi-session conversation and question set for each strategy:

1. **Session context only** — use ADK's current session history/state, with long-term indexing and retrieval disabled.
2. **Summary memory** — maintain a compact cross-turn/session summary and inject it into later sessions.
3. **Episodic + semantic memory** — index relevant past episodes and retrieve extracted durable facts, initially using PostgreSQL filters and optionally Chroma vector search.

The goal is to compare the strategies, not to assume that a vector database or more memory always improves results.

## Weekend implementation plan

### Part 1 — ADK agent and Dev UI

- Install the stable `google-adk` package and create a minimal Python agent package with a `root_agent`.
- Configure a Gemini model and run the agent with `adk web <agent-directory>`.
- Explore the ADK runner, sessions, events, and session state using the built-in UI and traces.

### Part 2 — PostgreSQL persistence

- Configure a local PostgreSQL connection and use ADK's `DatabaseSessionService` for persistent sessions.
- Add application-owned memory tables for episodic/semantic records and provenance.
- Implement basic memory add, search, supersede, and delete operations, exposed to the ADK agent via tools or a custom `BaseMemoryService` implementation.

### Part 3 — Long-term memory and experiments

- Index selected conversation episodes and extract candidate durable facts.
- Add memory retrieval to the agent and show/inspect memory tool calls in ADK's Dev UI.
- Add Chroma vector retrieval as an optional path and compare it to PostgreSQL-only search.
- Create multi-session cases for preferences, fact updates, time-based questions, and unknown facts; evaluate using ADK's evaluation features and focused `pytest` checks.

## Evaluation questions

- Does the agent recall a preference in a different session after restarting the app?
- Can it distinguish an old plan from the newer fact that superseded it?
- Can it answer “what happened before?” from episodic history as well as “what is true now?” from semantic memory?
- Does it avoid inventing facts that were never stored?
- How do PostgreSQL-only and PostgreSQL + Chroma retrieval compare for recall quality and latency?
- What changes in answer quality, number of memory tool calls, retrieved context, token usage, and response time across the memory strategies?

Use LongMemEval as a reference for multi-session reasoning, temporal reasoning, knowledge updates, and abstention. ADK also provides evaluation support for checking agent responses and tool-use trajectories. The initial test set is a learning exercise, not a benchmark-performance claim.

## Suggested project structure

```text
agent-memory-lab/
├── memory_agent/             # ADK agent package; exposes root_agent
│   ├── __init__.py
│   └── agent.py              # Agent definition and memory tools
├── memory/                   # PostgreSQL/Chroma memory implementation
│   ├── service.py             # ADK-compatible long-term memory service
│   ├── postgres_store.py      # Canonical facts, episodes, provenance
│   └── vector_store.py        # Optional Chroma integration
├── evals/                     # Seed conversations and ADK evaluation data
├── tests/                     # Memory store and retrieval tests
├── .env.example               # Configuration template (no real secrets)
├── pyproject.toml             # Dependencies and Python project config
└── README.md
```

## Out of scope for the first version

- A custom chat frontend; use ADK's Dev UI.
- Production hosting, authentication, or distributed deployment.
- A graph database or multi-agent architecture unless the MVP leaves time for it.
- Replacing PostgreSQL with Chroma as the canonical memory store.
- Treating extracted memories as guaranteed truth; retain provenance and make memories inspectable.

## References

- [Google ADK Python repository](https://github.com/google/adk-python) — package, local commands, agents, runner, and built-in development UI.
- [ADK Memory](https://google.github.io/adk-docs/sessions/memory/) — `MemoryService`, memory tools, and built-in memory backends.
- [ADK Sessions](https://google.github.io/adk-docs/sessions/session/) — `DatabaseSessionService` and PostgreSQL session persistence.
- [ADK State](https://google.github.io/adk-docs/sessions/state/) — session-, user-, app-, and invocation-scoped state.
- [ADK Conversational Context](https://google.github.io/adk-docs/sessions/) — how sessions, state, and long-term memory differ.
- [ADK Evaluation](https://google.github.io/adk-docs/evaluate/) — evaluation datasets, tool-use trajectories, and UI/CLI evaluation.
- [LongMemEval](https://arxiv.org/abs/2410.10813) — long-term conversational memory evaluation dimensions.
- [Generative Agents](https://arxiv.org/abs/2304.03442) — experiences, reflection, and retrieval for agent behavior.
- [Graphiti](https://github.com/getzep/graphiti) — optional later exploration of temporal knowledge graphs and episode provenance.
