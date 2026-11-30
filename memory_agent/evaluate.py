import asyncio
import json
import os
import uuid
from pathlib import Path

from google.adk.runners import Runner
from google.adk.sessions import DatabaseSessionService
from google.genai import types

from memory_agent.agent import MEMORY_MODE, root_agent


APP_NAME = "memory_lab_eval"
PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCENARIOS_FILE = PROJECT_ROOT / "evals" / "memory_scenarios.json"

ABSTAIN_MARKERS = (
    "i don't know",
    "i do not know",
    "i don't have any information",
    "i do not have any information",
    "i don't have access",
    "not sure",
    "haven't told me",
    "have not told me",
    "no information",
    "no memory",
    "could you remind me",
    "could you please remind me",
)


async def run_message(
    runner: Runner,
    session_service: DatabaseSessionService,
    user_id: str,
    message: str,
) -> str:
    session = await session_service.create_session(
        app_name=APP_NAME,
        user_id=user_id,
    )
    content = types.Content(
        role="user",
        parts=[types.Part(text=message)],
    )

    answer = ""
    async for event in runner.run_async(
        user_id=user_id,
        session_id=session.id,
        new_message=content,
    ):
        if event.is_final_response() and event.content:
            answer = "".join(
                part.text or "" for part in (event.content.parts or [])
            )

    return answer


def check_answer(answer: str, expectation: dict) -> str:
    normalized = answer.lower()

    for phrase in expectation.get("contains", []):
        if phrase.lower() not in normalized:
            return f"FAIL: missing expected phrase {phrase!r}"

    for phrase in expectation.get("excludes", []):
        if phrase.lower() in normalized:
            return f"FAIL: unexpected phrase {phrase!r}"

    behavior = expectation.get("behavior", "").lower()
    if "not know" in behavior or "not reliably recall" in behavior:
        if not any(marker in normalized for marker in ABSTAIN_MARKERS):
            return "FAIL: expected the agent to abstain"

    return "PASS"


async def main() -> None:
    scenarios = json.loads(SCENARIOS_FILE.read_text())
    session_service = DatabaseSessionService(
        db_url=os.environ["DATABASE_URL"]
    )
    runner = Runner(
        agent=root_agent,
        app_name=APP_NAME,
        session_service=session_service,
    )

    print(f"Memory mode: {MEMORY_MODE}")

    failures = 0

    for case in scenarios["cases"]:
        user_id = (
            f"eval_{MEMORY_MODE}_{case['id']}_{uuid.uuid4().hex[:8]}"
        )

        for setup_message in case["setup_sessions"]:
            await run_message(
                runner,
                session_service,
                user_id,
                setup_message,
            )

        answer = await run_message(
            runner,
            session_service,
            user_id,
            case["query"],
        )

        expectation = case["expected_by_mode"][MEMORY_MODE]
        result = check_answer(answer, expectation)

        if result.startswith("FAIL"):
            failures += 1

        print(f"\n[{result}] {case['id']}")
        print(f"Query:  {case['query']}")
        print(f"Answer: {answer}")

    print(f"\nCompleted {len(scenarios['cases'])} cases; {failures} failed.")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    asyncio.run(main())