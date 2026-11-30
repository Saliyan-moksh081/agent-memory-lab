# Agent Memory Lab

A local AI chat agent for exploring short-term and long-term memory with Google's Agent Development Kit (ADK). It compares three memory modes and lets you inspect saved memories, retrieval, and updates.

## What it demonstrates

- **Session memory:** ADK keeps the current conversation's events and state. PostgreSQL persists ADK sessions across restarts.
- **Summary memory:** a compact, user-scoped summary is stored in ADK's `user:` session state.
- **Hybrid long-term memory:** episodic events and semantic facts are stored in PostgreSQL, with Chroma providing vector retrieval and Gemini reranking candidates.
- **Fact updates:** a changed semantic fact is saved as a new row; its previous row is marked superseded and retained as history.
- **Evaluation:** the same multi-session scenarios can be run in each mode.

## Architecture

```text
ADK Web Dev UI (`adk web`)
          │
          ▼
ADK Agent + mode-specific tools
    ┌─────┼────────────────────────┐
    │     │                        │
    ▼     ▼                        ▼
ADK     Summary mode             Hybrid mode
Session  ADK user state           PostgreSQL memories
Service  (`user:memory_summary`)  + Chroma vector index
    │                              + Gemini reranker
    ▼
PostgreSQL
```

PostgreSQL is the source of truth for sessions and long-term memory records. Chroma is a retrieval index; each vector result is checked against the active PostgreSQL records before it is returned. Hybrid search combines Gemini-reranked vector results with PostgreSQL full-text matches.

## Technology stack

- **Python 3.11+** and **Google ADK for Python** (`google-adk[db]`) for the agent, tools, sessions, evaluation runner, and Dev UI.
- **PostgreSQL** with ADK's database session service for persistent conversation history and state; `asyncpg` connects the memory store.
- **Chroma** (`chromadb`) as a local persistent vector index in `.chroma/`.
- **Google Gen AI / Gemini** for agent responses and candidate reranking.

The model IDs are configured separately: `memory_agent/agent.py` currently uses `gemini-2.5-flash`, while `memory_agent/vector_store.py` currently uses `gemini-3.8-flash` for reranking. If you want both operations to use the same model, keep these settings aligned.

## Memory modes

Set `MEMORY_MODE` when starting the agent. Restart `adk web` to switch modes.

| Mode | What the agent can use | Expected cross-session behavior |
|---|---|---|
| `session` | Current ADK conversation only | Does not recall facts from other sessions |
| `summary` | Current conversation plus a compact user-scoped summary in ADK state | Recalls information captured in the summary |
| `hybrid` | Current conversation plus episodic/semantic memory tools backed by PostgreSQL and Chroma | Searches past events and facts; Gemini reranks Chroma candidates |

The default mode is `hybrid`.

## Requirements

- Python 3.11 or newer
- A reachable PostgreSQL server and a database role allowed to create tables
- A Google AI Studio API key

Chroma runs locally using its persistent client; no separate Chroma server is required. Its index is stored under `.chroma/` and excluded from Git.

## Setup

### 1. Create a PostgreSQL role and database

Connect to PostgreSQL as an administrator and run these as separate statements, changing the password to your own:

```sql
CREATE ROLE mem_agent LOGIN PASSWORD 'choose_a_local_password';
```

```sql
CREATE DATABASE memory_lab OWNER mem_agent;
```

The application and ADK create their own tables; there is no need to create them manually.

### 2. Install Python dependencies

From the repository root:

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
```

### 3. Configure environment variables

Copy `.env.example` to `.env`, then set your Google API key and PostgreSQL connection string:

```dotenv
GOOGLE_GENAI_USE_VERTEXAI=FALSE
GOOGLE_API_KEY=your_google_ai_studio_key
DATABASE_URL=postgresql+asyncpg://mem_agent:YOUR_PASSWORD@127.0.0.1:5432/memory_lab
```

Replace `YOUR_PASSWORD` with the password you set. URL-encode reserved characters in it. Keep `.env` private; it is ignored by Git.

### 4. Start the ADK development UI

Load `.env` and start ADK from the repository root:

```bash
set -a
source .env
set +a
adk web --session_service_uri "$DATABASE_URL" .
```

Open the local URL printed by ADK (normally `http://localhost:8000`) and select `memory_agent`. ADK creates its session tables when the UI creates a session. The long-term `memories` table is created when a memory tool first saves or searches a memory.

## Run each memory mode

Stop the running server with **Ctrl+C** before switching modes. From the repository root, with `.env` loaded:

```bash
MEMORY_MODE=session adk web --session_service_uri "$DATABASE_URL" .
```

```bash
MEMORY_MODE=summary adk web --session_service_uri "$DATABASE_URL" .
```

```bash
MEMORY_MODE=hybrid adk web --session_service_uri "$DATABASE_URL" .
```

Try the same sequence in each mode: share a preference in one session, then ask about it in a new session. In hybrid mode, try changing a preference and ask for the current value in another session.

## Existing-memory maintenance

For an existing local setup that has memories under the earlier `local-user` ID, migrate them to the ADK Web user and refresh Chroma:

```bash
python -m memory_agent.migrate_memory_user
```

The migration defaults to ADK user ID `user`. If your ADK Web uses a different ID, set it before running, for example:

```bash
ADK_USER_ID=my_user python -m memory_agent.migrate_memory_user
```

Rebuild the Chroma index from active PostgreSQL memories with:

```bash
python -m memory_agent.reindex
```

These commands require `.env` to be loaded in the shell. A fresh installation with no existing memories does not need the migration.

## Run the evaluation scenarios

The scenarios in `evals/memory_scenarios.json` cover preference updates, semantic paraphrase retrieval, episodic recall, and abstention. Run them once per mode:

```bash
MEMORY_MODE=session python -m memory_agent.evaluate
MEMORY_MODE=summary python -m memory_agent.evaluate
MEMORY_MODE=hybrid python -m memory_agent.evaluate
```

The runner creates isolated evaluation users in PostgreSQL and reports `PASS` or `FAIL` for each scenario. Checks are intentionally lightweight phrase/abstention checks; inspect the printed answers and ADK traces as well because model responses can vary. Hybrid retrieval uses Chroma and Gemini, with PostgreSQL full-text search as a fallback.

## Project structure

```text
agent-memory-lab/
├── memory_agent/
│   ├── agent.py                 # ADK agent and MEMORY_MODE selection
│   ├── memory_store.py          # PostgreSQL persistence and hybrid search
│   ├── memory_tools.py          # ADK tools for episodic/semantic memory
│   ├── summary_tools.py         # ADK user-state summary tools
│   ├── vector_store.py          # Chroma indexing/search and Gemini reranking
│   ├── evaluate.py              # Multi-session evaluation runner
│   ├── reindex.py               # Rebuild active Chroma entries
│   └── migrate_memory_user.py   # One-time legacy user-ID migration
├── evals/
│   └── memory_scenarios.json
├── requirements.txt
├── .env.example
└── README.md
```

## References

- [Google ADK Python](https://github.com/google/adk-python)
- [ADK Sessions and State](https://google.github.io/adk-docs/sessions/)
- [ADK Function Tools](https://google.github.io/adk-docs/tools-custom/function-tools/)
- [ADK Memory](https://google.github.io/adk-docs/sessions/memory/)
- [LongMemEval](https://arxiv.org/abs/2410.10813)
- [Generative Agents](https://arxiv.org/abs/2304.03442)
