from google.adk.tools import ToolContext


SUMMARY_KEY = "user:memory_summary"
MAX_SUMMARY_LENGTH = 2000


async def get_user_summary(tool_context: ToolContext) -> dict:
    """Read the compact memory summary saved across this user's sessions."""
    summary = tool_context.state.get(SUMMARY_KEY, "")

    return {
        "status": "found" if summary else "empty",
        "summary": summary,
    }


async def save_user_summary(
    summary: str,
    tool_context: ToolContext,
) -> dict:
    """Save a concise summary for use in the user's future sessions."""
    summary = summary.strip()

    if not summary:
        return {"status": "error", "message": "Summary cannot be empty"}

    if len(summary) > MAX_SUMMARY_LENGTH:
        return {
            "status": "error",
            "message": f"Keep the summary under {MAX_SUMMARY_LENGTH} characters.",
        }

    tool_context.state[SUMMARY_KEY] = summary

    return {
        "status": "saved",
        "summary_length": len(summary),
    }