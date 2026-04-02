import asyncio
import asyncpg


async def test():
    try:
        conn = await asyncpg.connect(
            user="mailbot",
            password="mailbot123",
            database="ai_mail_agent",
            host="localhost",
            port=5432
        )
        version = await conn.fetchval("SELECT version();")
        print(f"✅ Connected successfully!")
        print(f"PostgreSQL version: {version}")
        await conn.close()
    except Exception as e:
        print(f"❌ Connection failed: {e}")


asyncio.run(test())