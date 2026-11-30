from google.adk.tools import ToolContext

from memory_agent.memory_store import (
    add_memory,
    replace_semantic_memory,
    search_memories,
)


async def remember_fact(
    fact: str,
    tool_context: ToolContext,
) -> dict:
    """Save a durable user fact, preference, or goal."""
    memory_id = await add_memory(
        fact,
        memory_type="semantic",
        user_id=tool_context.user_id,
        source_session_id=tool_context.session.id,
    )
    return {
        "status": "saved",
        "memory_type": "semantic",
        "memory_id": memory_id,
        "fact": fact,
    }


async def remember_event(
    event: str,
    tool_context: ToolContext,
) -> dict:
    """Save a notable event or decision for recall in future conversations."""
    memory_id = await add_memory(
        event,
        memory_type="episodic",
        user_id=tool_context.user_id,
        source_session_id=tool_context.session.id,
    )
    return {
        "status": "saved",
        "memory_type": "episodic",
        "memory_id": memory_id,
        "event": event,
    }


async def search_memory(
    query: str,
    tool_context: ToolContext,
    memory_type: str = "both",
) -> dict:
    """Search this user's saved facts and events."""
    if memory_type not in {"both", "semantic", "episodic"}:
        return {"status": "error", "message": "Invalid memory_type"}

    selected_type = None if memory_type == "both" else memory_type
    results = await search_memories(
        query,
        user_id=tool_context.user_id,
        memory_type=selected_type,
    )

    return {
        "status": "found" if results else "no_results",
        "results": results,
    }


async def update_fact(
    memory_id: int,
    new_fact: str,
    tool_context: ToolContext,
) -> dict:
    """Replace a semantic fact using its ID from this user's search results."""
    new_memory_id = await replace_semantic_memory(
        memory_id,
        new_fact,
        user_id=tool_context.user_id,
        source_session_id=tool_context.session.id,
    )

    if new_memory_id is None:
        return {
            "status": "not_updated",
            "message": "No active semantic memory with that ID was found.",
        }

    return {
        "status": "updated",
        "old_memory_id": memory_id,
        "new_memory_id": new_memory_id,
        "fact": new_fact,
    }