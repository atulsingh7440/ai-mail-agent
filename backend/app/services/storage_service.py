from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.models.label import Label
from app.models.email import Email


async def get_or_create_label(
    db: AsyncSession,
    user_id: int,
    label_name: str,
    gmail_label_id: str = None,
) -> Label:
    """
    WHY: Check if label exists in our DB for this user.
    If not, create it. Returns the Label object.
    
    WHY per-user labels?
    Each user has their OWN set of labels.
    User A's "Interview" label is separate from User B's.
    """
    result = await db.execute(
        select(Label).where(
            Label.user_id == user_id,
            Label.name == label_name,
        )
    )
    label = result.scalar_one_or_none()

    if label:
        # WHY update gmail_label_id?
        # If label existed in DB but didn't have Gmail ID yet,
        # now we have it — save it.
        if gmail_label_id and not label.gmail_label_id:
            label.gmail_label_id = gmail_label_id
            await db.commit()
        return label

    # Create new label
    label = Label(
        user_id=user_id,
        name=label_name,
        gmail_label_id=gmail_label_id,
        email_count=0,
    )
    db.add(label)
    await db.commit()
    await db.refresh(label)

    # Auto-subscribe the user to this new label
    from app.models.subscription import Subscription
    sub = Subscription(user_id=user_id, label_id=label.id)
    db.add(sub)
    await db.commit()

    return label


async def save_classified_email(
    db: AsyncSession,
    user_id: int,
    gmail_msg_id: str,
    sender: str,
    subject: str,
    snippet: str,
    label_id: int,
    priority: str,
    confidence: float,
    summary: str,
    gmail_thread_id: str = None,
    gmail_message_id: str = None,
    body: str = None,
    email_date: str = None,
) -> Email:
    """
    WHY: Save the classified email to our database.
    Dashboard reads from here. Notification system reads from here.
    Without saving, we'd have to re-classify every time.
    
    WHY check if already exists?
    Polling might fetch the same email again.
    gmail_msg_id is unique — skip duplicates.
    """
    # Check if already classified
    result = await db.execute(
        select(Email).where(Email.gmail_msg_id == gmail_msg_id)
    )
    existing = result.scalar_one_or_none()

    if existing:
        # WHY return existing?
        # Email already classified. Don't waste AI calls.
        return existing

    email = Email(
        user_id=user_id,
        gmail_msg_id=gmail_msg_id,
        gmail_thread_id=gmail_thread_id,
        gmail_message_id=gmail_message_id,
        email_date=email_date,
        sender=sender,
        subject=subject,
        snippet=snippet,
        body=body,
        ai_label_id=label_id,
        priority=priority,
        confidence=confidence,
        summary=summary,
        status="pending",
    )
    db.add(email)

    # WHY update label count?
    # Dashboard shows "Interview → 12 emails".
    # Increment the counter on the label.
    result = await db.execute(select(Label).where(Label.id == label_id))
    label = result.scalar_one_or_none()
    if label:
        label.email_count = (label.email_count or 0) + 1

    await db.commit()
    await db.refresh(email)
    return email


async def is_email_already_classified(db: AsyncSession, gmail_msg_id: str) -> bool:
    """
    WHY: Quick check before calling AI.
    If email is already in DB → skip classification → save API calls.
    """
    result = await db.execute(
        select(Email).where(Email.gmail_msg_id == gmail_msg_id)
    )
    return result.scalar_one_or_none() is not None


async def is_label_subscribed(db: AsyncSession, user_id: int, label_id: int) -> bool:
    """
    WHY: Quick check used by polling loop.
    Email classified as "Interview" → is user subscribed to Interview?
    YES → generate reply + send notification
    NO  → silently stored, done
    """
    from app.models.subscription import Subscription
    result = await db.execute(
        select(Subscription).where(
            Subscription.user_id == user_id,
            Subscription.label_id == label_id,
        )
    )
    return result.scalar_one_or_none() is not None