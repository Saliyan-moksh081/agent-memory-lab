import asyncio
import os

import asyncpg

from memory_agent.vector_store import index_memory


OLD_USER_ID = "local-user"
ADK_USER_ID = os.getenv("ADK_USER_ID", "user")


async def main() -> None:
    database_url = os.environ["DATABASE_URL"].replace(
        "postgresql+asyncpg://",
        "postgresql://",
        1,
    )
    pool = await asyncpg.create_pool(database_url)

    try:
        async with pool.acquire() as connection:
            await connection.execute(
                """
                UPDATE memories
                SET user_id = $1
                WHERE user_id = $2
                """,
                ADK_USER_ID,
                OLD_USER_ID,
            )

            memories = await connection.fetch(
                """
                SELECT id, user_id, memory_type, content
                FROM memories
                WHERE user_id = $1
                  AND superseded_at IS NULL
                ORDER BY id
                """,
                ADK_USER_ID,
            )

        for memory in memories:
            index_memory(
                memory["id"],
                memory["user_id"],
                memory["memory_type"],
                memory["content"],
            )
    finally:
        await pool.close()

    print(
        f"Migrated memories to ADK user '{ADK_USER_ID}' "
        f"and indexed {len(memories)} active memories."
    )


if __name__ == "__main__":
    asyncio.run(main())