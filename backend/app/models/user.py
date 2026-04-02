from datetime import datetime
from sqlalchemy import String, Boolean, DateTime, Text
from sqlalchemy.orm import Mapped, mapped_column
from app.db.database import Base


class User(Base):
    # WHY __tablename__?
    # This tells SQLAlchemy what to name the table in PostgreSQL.
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    
    # WHY unique=True? 
    # One Gmail = one account. No duplicates.
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    
    name: Mapped[str] = mapped_column(String(255), nullable=True)
    
    # WHY Text (not String)?
    # Google tokens are long (1000+ characters).
    # String(255) would truncate them. Text has no limit.
    google_access_token: Mapped[str] = mapped_column(Text, nullable=True)
    google_refresh_token: Mapped[str] = mapped_column(Text, nullable=True)
    
    # WHY nullable=True?
    # User might not connect Telegram. It's optional.
    # We link this when user does /start on bot.
    telegram_chat_id: Mapped[str] = mapped_column(String(100), nullable=True)
    
    # WHY is_active?
    # If user deletes account, we set this to False
    # instead of deleting data. Safer for data recovery.
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    
    # WHY browser_active?
    # If True = Chrome Extension is open.
    # Helps decide: send notification to Telegram only, or both.
    browser_active: Mapped[bool] = mapped_column(Boolean, default=False)
    
    # WHY gmail_history_id?
    # Tracks Gmail's historyId for smart polling.
    # Only fetch new emails if history changes.
    gmail_history_id: Mapped[str] = mapped_column(String(50), nullable=True)
    
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )