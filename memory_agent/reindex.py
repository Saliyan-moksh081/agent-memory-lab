import asyncio
import os

import asyncpg

from memory_agent.vector_store import index_memory


async def main() -> None:
    database_url = os.environ["DATABASE_URL"].replace(
        "postgresql+asyncpg://",
        "postgresql://",
        1,
    )
    pool = await asyncpg.create_pool(database_url)

    try:
        async with pool.acquire() as connection:
            memories = await connection.fetch(
                """
                SELECT id, user_id, memory_type, content
                FROM memories
                WHERE superseded_at IS NULL
                ORDER BY id
                """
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

    print(f"Indexed {len(memories)} active memories into Chroma.")


if __name__ == "__main__":
    asyncio.run(main())