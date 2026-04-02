from datetime import datetime
from sqlalchemy import String, Integer, DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column
from app.db.database import Base


class Label(Base):
    __tablename__ = "labels"

    id: Mapped[int] = mapped_column(primary_key=True)
    
    # WHY ForeignKey?
    # Each label belongs to a specific user.
    # ForeignKey creates the relationship: labels → users table.
    # If user is deleted, their labels are too (cascade).
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    
    # WHY name? e.g., "Interview", "Meeting", "OTP"
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    
    # WHY color? For UI display in dashboard.
    # Stores hex like "#FF0000" for red.
    color: Mapped[str] = mapped_column(String(7), default="#6366F1")
    
    # WHY gmail_label_id?
    # When we create a label in Gmail via API, Gmail returns an ID
    # like "Label_25". We store it so we can apply it to emails later.
    gmail_label_id: Mapped[str] = mapped_column(String(255), nullable=True)
    
    # WHY email_count?
    # Dashboard shows "Interview → 12 emails"
    # Instead of counting every time, we maintain a counter.
    email_count: Mapped[int] = mapped_column(Integer, default=0)
    
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow
    )