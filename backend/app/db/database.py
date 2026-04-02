from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.orm import DeclarativeBase
from app.core.config import settings


# WHY async engine? 
# FastAPI is async. If we use sync database calls,
# the server BLOCKS while waiting for database response.
# Async = server handles other requests while waiting.
engine = create_async_engine(
    settings.DATABASE_URL,
    echo=settings.DEBUG,  # prints SQL queries in terminal when DEBUG=True
)

# WHY sessionmaker?
# Each API request gets its own database session.
# This prevents data conflicts between simultaneous requests.
async_session = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


# WHY DeclarativeBase?
# This is SQLAlchemy's way of saying "all our table classes
# inherit from this base". It tracks all tables and can 
# auto-create them in PostgreSQL.
class Base(DeclarativeBase):
    pass


# This function gives each API route its own database session.
# "yield" means: give session → route uses it → auto-close after.
# WHY? Prevents connection leaks (forgetting to close connections).
async def get_db():
    async with async_session() as session:
        try:
            yield session
        finally:
            await session.close()