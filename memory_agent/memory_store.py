import logging
import os
import re

import asyncpg

from memory_agent.vector_store import (
    deactivate_memory,
    index_memory,
    search_vectors,
)


async def _get_pool() -> asyncpg.Pool:
    global _pool

    if _pool is None:
        database_url = os.environ["DATABASE_URL"].replace(
            "postgresql+asyncpg://",
            "postgresql://",
            1,
        )
        _pool = await asyncpg.create_pool(database_url)

    return _pool


_pool: asyncpg.Pool | None = None


async def _ensure_table() -> None:
    pool = await _get_pool()

    async with pool.acquire() as connection:
        await connection.execute(
            """
            CREATE TABLE IF NOT EXISTS memories (
                id BIGSERIAL PRIMARY KEY,
                user_id TEXT NOT NULL,
                memory_type TEXT NOT NULL
                    CHECK (memory_type IN ('episodic', 'semantic')),
                content TEXT NOT NULL,
                source_session_id TEXT,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                superseded_at TIMESTAMPTZ,
                superseded_by BIGINT
            )
            """
        )

        await connection.execute(
            """
            ALTER TABLE memories
            ADD COLUMN IF NOT EXISTS superseded_by BIGINT
            """
        )

        await connection.execute(
            """
            CREATE INDEX IF NOT EXISTS memories_user_type_created_idx
            ON memories (user_id, memory_type, created_at DESC)
            """
        )

        await connection.execute(
            """
            CREATE INDEX IF NOT EXISTS memories_content_search_idx
            ON memories USING GIN (to_tsvector('english', content))
            """
        )


async def add_memory(
    content: str,
    memory_type: str,
    user_id: str = "local-user",
    source_session_id: str | None = None,
) -> int:
    if memory_type not in {"episodic", "semantic"}:
        raise ValueError("memory_type must be 'episodic' or 'semantic'")

    content = content.strip()
    if not content:
        raise ValueError("Memory content cannot be empty")

    await _ensure_table()
    pool = await _get_pool()

    async with pool.acquire() as connection:
        memory_id = await connection.fetchval(
            """
            INSERT INTO memories (
                user_id,
                memory_type,
                content,
                source_session_id
            )
            VALUES ($1, $2, $3, $4)
            RETURNING id
            """,
            user_id,
            memory_type,
            content,
            source_session_id,
        )

    try:
        index_memory(memory_id, user_id, memory_type, content)
    except Exception:
        logging.exception("Could not index memory in Chroma")

    return memory_id


async def replace_semantic_memory(
    memory_id: int,
    new_fact: str,
    user_id: str = "local-user",
    source_session_id: str | None = None,
) -> int | None:
    new_fact = new_fact.strip()
    if not new_fact:
        raise ValueError("New fact cannot be empty")

    await _ensure_table()
    pool = await _get_pool()

    async with pool.acquire() as connection:
        async with connection.transaction():
            old_memory = await connection.fetchrow(
                """
                SELECT memory_type
                FROM memories
                WHERE id = $1
                  AND user_id = $2
                  AND superseded_at IS NULL
                FOR UPDATE
                """,
                memory_id,
                user_id,
            )

            if old_memory is None or old_memory["memory_type"] != "semantic":
                return None

            new_id = await connection.fetchval(
                """
                INSERT INTO memories (
                    user_id,
                    memory_type,
                    content,
                    source_session_id
                )
                VALUES ($1, 'semantic', $2, $3)
                RETURNING id
                """,
                user_id,
                new_fact,
                source_session_id,
            )

            await connection.execute(
                """
                UPDATE memories
                SET superseded_at = NOW(),
                    superseded_by = $1
                WHERE id = $2
                  AND user_id = $3
                """,
                new_id,
                memory_id,
                user_id,
            )

    try:
        deactivate_memory(memory_id, user_id)
        index_memory(new_id, user_id, "semantic", new_fact)
    except Exception:
        logging.exception("Could not update Chroma after replacing memory")

    return new_id


async def search_memories(
    query: str,
    user_id: str = "local-user",
    memory_type: str | None = None,
    limit: int = 5,
) -> list[dict]:
    query = query.strip()
    terms = re.findall(r"[a-zA-Z0-9]+", query.lower())

    if not terms:
        return []

    await _ensure_table()
    pool = await _get_pool()
    limit = max(1, min(limit, 10))

    try:
        vector_results = await search_vectors(
            query,
            user_id,
            memory_type=memory_type,
            limit=limit,
        )
    except Exception:
        logging.exception("Chroma search failed; using PostgreSQL keyword search")
        vector_results = []

    vector_ids = list(dict.fromkeys(result["id"] for result in vector_results))

    async with pool.acquire() as connection:
        canonical_by_id = {}

        if vector_ids:
            rows = await connection.fetch(
                """
                SELECT id, memory_type, content, source_session_id
                FROM memories
                WHERE id = ANY($1::bigint[])
                  AND user_id = $2
                  AND superseded_at IS NULL
                  AND ($3::text IS NULL OR memory_type = $3)
                """,
                vector_ids,
                user_id,
                memory_type,
            )
            canonical_by_id = {row["id"]: dict(row) for row in rows}

        results = [
            canonical_by_id[memory_id]
            for memory_id in vector_ids
            if memory_id in canonical_by_id
        ]
        seen_ids = {result["id"] for result in results}

        ts_query = " | ".join(dict.fromkeys(terms))
        keyword_rows = await connection.fetch(
            """
            SELECT
                id,
                memory_type,
                content,
                source_session_id,
                ts_rank_cd(
                    to_tsvector('english', content),
                    to_tsquery('english', $3)
                ) AS relevance
            FROM memories
            WHERE user_id = $1
              AND superseded_at IS NULL
              AND ($2::text IS NULL OR memory_type = $2)
              AND to_tsvector('english', content)
                  @@ to_tsquery('english', $3)
            ORDER BY relevance DESC, created_at DESC
            LIMIT $4
            """,
            user_id,
            memory_type,
            ts_query,
            limit,
        )

        for row in keyword_rows:
            if row["id"] not in seen_ids:
                results.append(
                    {
                        "id": row["id"],
                        "memory_type": row["memory_type"],
                        "content": row["content"],
                        "source_session_id": row["source_session_id"],
                    }
                )
                seen_ids.add(row["id"])

    return results[:limit]