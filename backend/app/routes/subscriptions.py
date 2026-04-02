from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete
from app.db.database import get_db
from app.models.label import Label
from app.models.subscription import Subscription

router = APIRouter(prefix="/subscriptions", tags=["Subscriptions"])


class SubscribeRequest(BaseModel):
    label_ids: list[int]  # list of label IDs to subscribe to


@router.get("/{user_id}")
async def get_subscriptions(
    user_id: int,
    db: AsyncSession = Depends(get_db),
):
    """
    WHY: Dashboard shows which labels are subscribed (⭐).
    Extension and Telegram both need this to show toggle states.
    """
    # Get all labels for user
    result = await db.execute(
        select(Label).where(Label.user_id == user_id)
    )
    all_labels = result.scalars().all()

    # Get subscribed label IDs
    result = await db.execute(
        select(Subscription).where(Subscription.user_id == user_id)
    )
    subs = result.scalars().all()
    subscribed_ids = {s.label_id for s in subs}

    return {
        "labels": [
            {
                "id": l.id,
                "name": l.name,
                "email_count": l.email_count,
                "subscribed": l.id in subscribed_ids,
            }
            for l in all_labels
        ]
    }


@router.post("/subscribe/{user_id}")
async def subscribe_to_labels(
    user_id: int,
    request: SubscribeRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    WHY: User picks labels they want notifications for.
    "I want to be notified for Interview and Finance only."
    
    WHY replace all?
    Simpler than add/remove individual labels.
    User sends their FULL list of desired subscriptions.
    We clear old ones and set new ones.
    """
    # Step 1: Remove all current subscriptions
    # WHY delete first?
    # User might have unsubscribed from some labels.
    # Easier to reset and re-add than diff the changes.
    await db.execute(
        delete(Subscription).where(Subscription.user_id == user_id)
    )

    # Step 2: Add new subscriptions
    for label_id in request.label_ids:
        # WHY verify label exists?
        # Prevent subscribing to non-existent or other user's labels.
        result = await db.execute(
            select(Label).where(
                Label.id == label_id,
                Label.user_id == user_id,
            )
        )
        label = result.scalar_one_or_none()

        if label:
            sub = Subscription(
                user_id=user_id,
                label_id=label_id,
                notify=True,
            )
            db.add(sub)

    await db.commit()

    return {
        "message": "Subscriptions updated",
        "subscribed_label_ids": request.label_ids,
    }


@router.post("/toggle/{user_id}/{label_id}")
async def toggle_subscription(
    user_id: int,
    label_id: int,
    db: AsyncSession = Depends(get_db),
):
    """
    WHY: Quick toggle for a single label.
    User clicks the ⭐ star next to a label → toggle on/off.
    Easier than sending the full list every time.
    """
    # Check if already subscribed
    result = await db.execute(
        select(Subscription).where(
            Subscription.user_id == user_id,
            Subscription.label_id == label_id,
        )
    )
    existing = result.scalar_one_or_none()

    if existing:
        # WHY delete instead of setting notify=False?
        # Cleaner. No orphan records in DB.
        await db.delete(existing)
        await db.commit()
        return {"label_id": label_id, "subscribed": False}
    else:
        # Verify label belongs to user
        result = await db.execute(
            select(Label).where(
                Label.id == label_id,
                Label.user_id == user_id,
            )
        )
        if not result.scalar_one_or_none():
            raise HTTPException(status_code=404, detail="Label not found")

        sub = Subscription(
            user_id=user_id,
            label_id=label_id,
            notify=True,
        )
        db.add(sub)
        await db.commit()
        return {"label_id": label_id, "subscribed": True}