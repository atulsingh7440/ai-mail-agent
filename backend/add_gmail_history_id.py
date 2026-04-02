"""
Database migration script to add gmail_history_id column to users table.
Run this once to update the database schema.
"""
import asyncio
from sqlalchemy import text
from app.db.database import engine, Base
from app.models.user import User  # Import to ensure table is registered


async def add_gmail_history_id_column():
    """Add gmail_history_id column to users table"""
    print("🔄 Adding gmail_history_id column to users table...")
    
    try:
        async with engine.begin() as conn:
            # Add the new column
            await conn.execute(
                text("""
                ALTER TABLE users 
                ADD COLUMN gmail_history_id VARCHAR(50)
            """)
            )
            await conn.commit()
            
        print("✅ gmail_history_id column added successfully")
        
        # Verify the column was added
        async with engine.begin() as conn:
            result = await conn.execute(
                text("SELECT column_name FROM information_schema.columns WHERE table_name = 'users' AND column_name = 'gmail_history_id'")
            )
            columns = result.fetchall()
            
        if columns:
            print("✅ gmail_history_id column verified in database")
        else:
            print("❌ gmail_history_id column not found after migration")
            
    except Exception as e:
        if "already exists" in str(e).lower() or "duplicate column" in str(e).lower():
            print("✅ gmail_history_id column already exists")
        else:
            print(f"❌ Error adding gmail_history_id column: {e}")


if __name__ == "__main__":
    asyncio.run(add_gmail_history_id_column())
