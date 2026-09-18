import uuid
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

import pytest_asyncio

pytestmark = pytest.mark.asyncio

DATABASE_URL = "postgresql+asyncpg://smartfarm:smartfarm_secret_password@localhost:5432/smartfarm"

@pytest_asyncio.fixture
async def engine():
    eng = create_async_engine(DATABASE_URL)
    yield eng
    await eng.dispose()

@pytest_asyncio.fixture
async def test_data(engine):
    farm_id = uuid.uuid4()
    user_id = uuid.uuid4()
    
    async with engine.begin() as conn:
        await conn.execute(text("INSERT INTO farms (id, name, location, crop_type) VALUES (:id, 'Test Farm', 'Location', 'Crop')"), {"id": farm_id})
        await conn.execute(text("INSERT INTO users (id, username, email, hashed_password, full_name, role, is_active, farm_id) VALUES (:id, 'testuser', 'test@test.com', 'hash', 'Test User', 'OPERATOR', true, :farm_id)"), {"id": user_id, "farm_id": farm_id})
        
    yield {"farm_id": farm_id, "user_id": user_id}
    
    async with engine.begin() as conn:
        await conn.execute(text("DELETE FROM users WHERE id = :id"), {"id": user_id})
        await conn.execute(text("DELETE FROM farms WHERE id = :id"), {"id": farm_id})

async def test_search_vector_insert_trigger(engine, test_data):
    memory_id = uuid.uuid4()
    async with engine.begin() as conn:
        # Insert without providing search_vector
        await conn.execute(
            text("""
            INSERT INTO agent_memories (id, user_id, farm_id, memory_type, subject, content, status, confidence, is_multi_value, created_at, updated_at)
            VALUES (:id, :u, :f, 'FACT', 'Tomatoes', 'Tomatoes need water', 'CANDIDATE', 1.0, false, now(), now())
            """),
            {"id": memory_id, "u": test_data["user_id"], "f": test_data["farm_id"]}
        )
        
        # Verify search_vector was populated
        result = await conn.execute(text("SELECT search_vector FROM agent_memories WHERE id = :id"), {"id": memory_id})
        vector = result.scalar()
        assert vector is not None
        assert "tomato" in vector or "tomatoes" in vector
        
        # Cleanup
        await conn.execute(text("DELETE FROM agent_memories WHERE id = :id"), {"id": memory_id})

async def test_search_vector_update_trigger(engine, test_data):
    memory_id = uuid.uuid4()
    async with engine.begin() as conn:
        await conn.execute(
            text("""
            INSERT INTO agent_memories (id, user_id, farm_id, memory_type, subject, content, status, confidence, is_multi_value, created_at, updated_at)
            VALUES (:id, :u, :f, 'FACT', 'Tomatoes', 'Tomatoes need water', 'CANDIDATE', 1.0, false, now(), now())
            """),
            {"id": memory_id, "u": test_data["user_id"], "f": test_data["farm_id"]}
        )
        
        # Update content
        await conn.execute(text("UPDATE agent_memories SET content = 'Cucumbers grow fast' WHERE id = :id"), {"id": memory_id})
        
        # Verify search_vector was updated
        result = await conn.execute(text("SELECT search_vector FROM agent_memories WHERE id = :id"), {"id": memory_id})
        vector = result.scalar()
        assert "cucumber" in vector or "cucumbers" in vector
        assert "tomato" not in vector
        
        await conn.execute(text("DELETE FROM agent_memories WHERE id = :id"), {"id": memory_id})

async def test_fts_retrieval_and_isolation(engine, test_data):
    user_id_2 = uuid.uuid4()
    farm_id_2 = uuid.uuid4()
    
    async with engine.begin() as conn:
        await conn.execute(text("INSERT INTO farms (id, name, location, crop_type) VALUES (:id, 'Farm 2', 'L', 'C')"), {"id": farm_id_2})
        await conn.execute(text("INSERT INTO users (id, username, email, hashed_password, full_name, role, is_active, farm_id) VALUES (:id, 'u2', 'u2@t.c', 'h', 'U 2', 'O', true, :farm_id)"), {"id": user_id_2, "farm_id": farm_id_2})
        
        memories = [
            (uuid.uuid4(), test_data["user_id"], test_data["farm_id"], 'Pesticide X applied to tomatoes'),
            (uuid.uuid4(), test_data["user_id"], None, 'User loves tomatoes'),
            (uuid.uuid4(), user_id_2, farm_id_2, 'Tomatoes in farm 2 are sick'),
            (uuid.uuid4(), user_id_2, None, 'User 2 hates tomatoes')
        ]
        
        for m_id, uid, fid, content in memories:
            await conn.execute(
                text("""
                INSERT INTO agent_memories (id, user_id, farm_id, memory_type, subject, content, status, confidence, is_multi_value, created_at, updated_at)
                VALUES (:id, :u, :f, 'FACT', 'Subject', :content, 'CANDIDATE', 1.0, false, now(), now())
                """),
                {"id": m_id, "u": uid, "f": fid, "content": content}
            )
            
        # Test 1: User 1 searches tomatoes. Should see Farm 1 + User 1 global.
        # FTS query with isolation
        query = text("""
            SELECT id FROM agent_memories
            WHERE search_vector @@ plainto_tsquery('simple', 'tomatoes')
            AND (farm_id = :f OR user_id = :u)
        """)
        res = await conn.execute(query, {"f": test_data["farm_id"], "u": test_data["user_id"]})
        ids = [row[0] for row in res]
        assert len(ids) == 2
        assert memories[0][0] in ids
        assert memories[1][0] in ids
        assert memories[2][0] not in ids
        assert memories[3][0] not in ids
        
        # Test 2: User 2 searches tomatoes.
        res = await conn.execute(query, {"f": farm_id_2, "u": user_id_2})
        ids = [row[0] for row in res]
        assert len(ids) == 2
        assert memories[2][0] in ids
        assert memories[3][0] in ids
        
        # Cleanup
        for m_id, uid, fid, content in memories:
            await conn.execute(text("DELETE FROM agent_memories WHERE id = :id"), {"id": m_id})
            
        await conn.execute(text("DELETE FROM users WHERE id = :id"), {"id": user_id_2})
        await conn.execute(text("DELETE FROM farms WHERE id = :id"), {"id": farm_id_2})
