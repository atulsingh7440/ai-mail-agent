"""
Database migration script to add email_date column to emails table.
Run this once to update the database schema.
"""
import asyncio
from sqlalchemy import text
from app.db.database import engine


async def add_email_date_column():
    """Add email_date column to emails table"""
    print("🔄 Adding email_date column to emails table...")
    
    try:
        async with engine.begin() as conn:
            # Add the new column
            await conn.execute(
                text("""
                ALTER TABLE emails 
                ADD COLUMN email_date VARCHAR(100)
            """)
            )
            await conn.commit()
            
        print("✅ email_date column added successfully")
        
        # Verify the column was added
        async with engine.begin() as conn:
            result = await conn.execute(
                text("SELECT column_name FROM information_schema.columns WHERE table_name = 'emails' AND column_name = 'email_date'")
            )
            columns = result.fetchall()
            
        if columns:
            print("✅ email_date column verified in database")
        else:
            print("❌ email_date column not found after migration")
            
    except Exception as e:
        if "already exists" in str(e).lower() or "duplicate column" in str(e).lower():
            print("✅ email_date column already exists")
        else:
            print(f"❌ Error adding email_date column: {e}")


if __name__ == "__main__":
    asyncio.run(add_email_date_column())
