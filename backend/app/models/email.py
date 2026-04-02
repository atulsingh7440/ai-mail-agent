from datetime import datetime
from sqlalchemy import (
    String, Integer, Float, DateTime, 
    Text, ForeignKey
)
from sqlalchemy.orm import Mapped, mapped_column
from app.db.database import Base


class Email(Base):
    __tablename__ = "emails"

    id: Mapped[int] = mapped_column(primary_key=True)
    
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    
    # WHY gmail_msg_id with unique=True?
    # Gmail gives each email a unique ID like "18f3a4b2c1d0e5f6".
    # We store it to avoid processing the same email twice.
    gmail_msg_id: Mapped[str] = mapped_column(
        String(255), unique=True, nullable=False
    )

    gmail_thread_id: Mapped[str] = mapped_column(String(255), nullable=True)
    gmail_message_id: Mapped[str] = mapped_column(String(500), nullable=True)
    email_date: Mapped[str] = mapped_column(String(100), nullable=True)  # Store original email date
    
    # WHY store sender/subject/snippet separately?
    # 1. We NEVER store the full email body (privacy)
    # 2. These 3 fields are enough for AI to classify
    # 3. Dashboard displays these — fast to query
    sender: Mapped[str] = mapped_column(String(255), nullable=False)
    subject: Mapped[str] = mapped_column(String(500), nullable=True)
    snippet: Mapped[str] = mapped_column(Text, nullable=True)
    body: Mapped[str] = mapped_column(Text, nullable=True)  # Store full body for better replies
    
    # WHY ForeignKey to labels?
    # Links each email to the label AI assigned.
    # "This email → Interview label"
    ai_label_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("labels.id"), nullable=True
    )
    
    # WHY priority as string?
    # "High", "Medium", "Low" — simple and readable.
    # Could use Enum but string is easier for MVP.
    priority: Mapped[str] = mapped_column(String(20), default="Medium")
    
    # WHY confidence?
    # AI returns 0.0-1.0 score. If confidence < 0.7,
    # we might want to flag it for user review.
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    
    # WHY summary?
    # AI generates 2-3 line summary. Shown in dashboard
    # and Telegram notification. User reads this instead
    # of opening the full email.
    summary: Mapped[str] = mapped_column(Text, nullable=True)
    
    # WHY reply_draft?
    # AI generates a reply draft. User can approve, modify,
    # or ignore. We store it so it persists across sessions.
    reply_draft: Mapped[str] = mapped_column(Text, nullable=True)
    
    # WHY status?
    # Tracks where this email is in the workflow:
    # "pending"  → waiting for user action
    # "replied"  → user approved and reply was sent
    # "modified" → user is editing the reply
    # "ignored"  → user chose to skip
    status: Mapped[str] = mapped_column(String(20), default="pending")
    
    # WHY replied_via?
    # "telegram" or "extension" or null
    # When user replies from Telegram, the extension shows
    # "Replied via Telegram". And vice versa.
    replied_via: Mapped[str] = mapped_column(String(20), nullable=True)
    
    classified_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow
    )