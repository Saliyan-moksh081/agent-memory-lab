import os

from google.adk import Agent


MEMORY_MODE = os.getenv("MEMORY_MODE", "hybrid").lower()

if MEMORY_MODE == "session":
    tools = []
    instruction = (
        "You are a helpful assistant. Use only the current conversation. "
        "Do not claim to remember information from other sessions."
    )

elif MEMORY_MODE == "summary":
    from memory_agent.summary_tools import (
        get_user_summary,
        save_user_summary,
    )

    tools = [get_user_summary, save_user_summary]
    instruction = (
        "You are a helpful assistant with a compact summary shared across "
        "this user's sessions. For questions about past sessions, call "
        "get_user_summary and answer only from its summary. When the user "
        "shares a durable preference, goal, or important decision, call "
        "get_user_summary, incorporate the new information, and save the "
        "updated concise summary with save_user_summary. Do not save secrets "
        "or temporary requests. If the summary does not contain the answer, "
        "say you do not know."
    )

elif MEMORY_MODE == "hybrid":
    from memory_agent.memory_tools import (
        remember_event,
        remember_fact,
        search_memory,
        update_fact,
    )

    tools = [
        remember_fact,
        remember_event,
        search_memory,
        update_fact,
    ]
    instruction = (
        "You are a helpful assistant with working memory for the current "
        "conversation and long-term memory tools. For information from past "
        "conversations, call search_memory with short descriptive keywords. "
        "Make one search call first; if it returns relevant results, answer "
        "from them without searching again. If it finds no relevant results, "
        "you may retry once with shorter keywords. Save durable user "
        "preferences, goals, and facts with remember_fact. When the user "
        "clearly changes a saved fact, search semantic memories first and "
        "call update_fact only with an ID returned by that search. Save "
        "important events or decisions with remember_event. Do not save "
        "temporary requests, general knowledge, or secrets. If memory search "
        "finds nothing, say you do not know. Only claim a memory was saved or "
        "updated when the tool confirms success."
    )

else:
    raise ValueError(
        "MEMORY_MODE must be 'session', 'summary', or 'hybrid'"
    )


root_agent = Agent(
    name="memory_lab_agent",
    model="gemini-2.5-flash",
    instruction=instruction,
    tools=tools,
)