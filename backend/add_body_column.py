"""
Database migration script to add body column to emails table.
Run this once to update the database schema.
"""
import asyncio
from sqlalchemy import text
from app.db.database import engine


async def add_body_column():
    """Add body column to emails table"""
    print("🔄 Adding body column to emails table...")
    
    try:
        async with engine.begin() as conn:
            # Add the new column
            await conn.execute(
                text("""
                ALTER TABLE emails 
                ADD COLUMN body TEXT
            """)
            )
            await conn.commit()
            
        print("✅ body column added successfully")
        
        # Verify the column was added
        async with engine.begin() as conn:
            result = await conn.execute(
                text("SELECT column_name FROM information_schema.columns WHERE table_name = 'emails' AND column_name = 'body'")
            )
            columns = result.fetchall()
            
        if columns:
            print("✅ body column verified in database")
        else:
            print("❌ body column not found after migration")
            
    except Exception as e:
        if "already exists" in str(e).lower() or "duplicate column" in str(e).lower():
            print("✅ body column already exists")
        else:
            print(f"❌ Error adding body column: {e}")


if __name__ == "__main__":
    asyncio.run(add_body_column())
