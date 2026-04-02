from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.db.database import get_db
from app.models.user import User
from app.models.email import Email as EmailModel
from app.models.label import Label
from app.services.gmail_service import (
    fetch_recent_emails,
    get_or_create_gmail_label,
    apply_label_to_email,
)
from app.agents.classifier import classify_email
from app.services.storage_service import (
    get_or_create_label,
    save_classified_email,
    is_email_already_classified,
)

router = APIRouter(prefix="/emails", tags=["Emails"])


@router.get("/fetch/{user_id}")
async def fetch_emails(
    user_id: int,
    max_results: int = 5,
    db: AsyncSession = Depends(get_db),
):
    """Fetch latest emails without classification"""
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()

    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if not user.google_access_token:
        raise HTTPException(status_code=401, detail="Not authenticated")

    try:
        emails = fetch_recent_emails(
            access_token=user.google_access_token,
            refresh_token=user.google_refresh_token,
            max_results=max_results,
        )
        return {"user_email": user.email, "count": len(emails), "emails": emails}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed: {str(e)}")


@router.get("/classify/{user_id}")
async def fetch_and_classify(
    user_id: int,
    max_results: int = 3,
    db: AsyncSession = Depends(get_db),
):
    """
    FULL PIPELINE:
    Fetch → Skip duplicates → Classify → Create Gmail label →
    Apply label to email → Save to DB → Return results.
    """
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()

    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if not user.google_access_token:
        raise HTTPException(status_code=401, detail="Not authenticated")

    try:
        # Step 1: Fetch emails from Gmail
        emails = fetch_recent_emails(
            access_token=user.google_access_token,
            refresh_token=user.google_refresh_token,
            max_results=max_results,
        )

        # Get existing labels to guide the AI
        result = await db.execute(select(Label.name).where(Label.user_id == user_id))
        existing_labels = [row[0] for row in result.fetchall()]

        classified = []
        skipped = 0

        for email in emails:
            gmail_msg_id = email.get("gmail_msg_id", "")

            # Step 2: Skip if already classified
            # WHY? Saves Groq API calls. Same email = same result.
            if await is_email_already_classified(db, gmail_msg_id):
                skipped += 1
                continue

            # Step 3: Classify with AI
            classification = classify_email(
                sender=email.get("sender", ""),
                subject=email.get("subject", ""),
                body=email.get("body", ""),
                existing_labels=existing_labels,
            )
            
            # If the AI invents a new label, add it to our list so the 
            # NEXT email in this batch can use it
            if classification["label"] not in existing_labels:
                existing_labels.append(classification["label"])

            # Step 4: Create label in Gmail + our DB
            # WHY try/except here?
            # Gmail label creation might fail (token expired, etc.)
            # But we still want to save the classification.
            gmail_label_id = None
            try:
                gmail_label_id = get_or_create_gmail_label(
                    access_token=user.google_access_token,
                    refresh_token=user.google_refresh_token,
                    label_name=classification["label"],
                )

                # Step 5: Apply label to email in Gmail
                apply_label_to_email(
                    access_token=user.google_access_token,
                    refresh_token=user.google_refresh_token,
                    gmail_msg_id=gmail_msg_id,
                    label_id=gmail_label_id,
                )
            except Exception as label_err:
                print(f"Gmail label error (non-fatal): {label_err}")

            # Step 6: Save label to our DB
            db_label = await get_or_create_label(
                db=db,
                user_id=user.id,
                label_name=classification["label"],
                gmail_label_id=gmail_label_id,
            )

            # Step 7: Save classified email to our DB
            saved_email = await save_classified_email(
                db=db,
                user_id=user.id,
                gmail_msg_id=gmail_msg_id,
                sender=email.get("sender", ""),
                subject=email.get("subject", ""),
                snippet=email.get("snippet", ""),
                label_id=db_label.id,
                priority=classification["priority"],
                confidence=classification["confidence"],
                summary=classification["summary"],
                gmail_thread_id=email.get("thread_id"),
                gmail_message_id=email.get("message_id"),
            )

            classified.append({
                "gmail_msg_id": gmail_msg_id,
                "sender": email.get("sender"),
                "subject": email.get("subject"),
                "ai_label": classification["label"],
                "priority": classification["priority"],
                "confidence": classification["confidence"],
                "summary": classification["summary"],
                "gmail_label_applied": gmail_label_id is not None,
                "saved_to_db": saved_email.id is not None,
            })

        return {
            "user_email": user.email,
            "newly_classified": len(classified),
            "skipped_duplicates": skipped,
            "classified_emails": classified,
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed: {str(e)}")


@router.get("/dashboard/{user_id}")
async def get_dashboard(
    user_id: int,
    db: AsyncSession = Depends(get_db),
):
    """
    WHY this endpoint?
    Dashboard reads from DATABASE, not from Gmail.
    Fast, no Gmail API calls, no AI calls.
    Extension and side panel use this to display data.
    """
    # Get subscribed label IDs
    from app.models.subscription import Subscription
    sub_result = await db.execute(
        select(Subscription.label_id).where(Subscription.user_id == user_id)
    )
    subscribed_label_ids = {row[0] for row in sub_result.fetchall()}

    # Get all classified emails for this user
    result = await db.execute(
        select(EmailModel)
        .where(EmailModel.user_id == user_id)
        .order_by(EmailModel.classified_at.desc())
    )
    emails = result.scalars().all()

    # Only subscribed emails are "pending" or combined, rest are "stored"
    pending = [
        e for e in emails
        if e.status in ["pending", "modified"] and e.ai_label_id in subscribed_label_ids
    ]

    # Get all labels for this user
    result = await db.execute(
        select(Label)
        .where(Label.user_id == user_id)
        .order_by(Label.email_count.desc())
    )
    labels = result.scalars().all()

    # WHY separate pending emails?
    # Dashboard Tab 1 shows "needs your action" emails.
    

    return {
        "total_emails": len(emails),
        "pending_count": len(pending),
        "labels": [
            {
                "id": l.id,
                "name": l.name,
                "email_count": l.email_count,
                "color": l.color,
            }
            for l in labels
        ],
        "pending_emails": [
            {
                "id": e.id,
                "sender": e.sender,
                "subject": e.subject,
                "ai_label": next(
                    (l.name for l in labels if l.id == e.ai_label_id), "Unknown"
                ),
                "priority": e.priority,
                "confidence": e.confidence,
                "summary": e.summary,
                "status": e.status,
            }
            for e in pending[:20]  # WHY limit 20? Dashboard pagination.
        ],
    }

@router.post("/ignore/{email_id}")
async def ignore_email(
    email_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Mark email as ignored — removes from pending list."""
    result = await db.execute(select(EmailModel).where(EmailModel.id == email_id))
    email = result.scalar_one_or_none()

    if not email:
        raise HTTPException(status_code=404, detail="Email not found")

    email.status = "ignored"
    await db.commit()

    return {"message": "Email ignored", "email_id": email_id}

from pydantic import BaseModel

class MarkRepliedRequest(BaseModel):
    sender: str
    subject: str
    reply_text: str = ""

@router.post("/mark-replied")
async def mark_replied(
    request: MarkRepliedRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Called by the Gmail native extension when the user clicks 'Send' in Gmail.
    Updates the email status in the database so the dashboard doesn't show it as pending.
    """
    user_id = 1 # Hardcoded for now, same as current /generate-gmail
    
    # Clean up sender string to match db
    search_sender = request.sender.split("<")[-1].replace(">", "").strip() if "<" in request.sender else request.sender.strip()
    
    with open("backend_logs.txt", "a", encoding="utf-8") as f:
        f.write(f"\n--- MARK REPLIED REQUEST ---\n")
        f.write(f"Raw Sender: {request.sender}\nSearch Sender: {search_sender}\n")
        f.write(f"Raw Subject: {request.subject}\n")
    
    result = await db.execute(
        select(EmailModel)
        .where(
            (EmailModel.user_id == user_id) & 
            (EmailModel.status.in_(["pending", "modified"]))
        )
    )
    emails = result.scalars().all()
    
    # Try to find the matching email
    target_email = None
    for email in emails:
        db_sender = email.sender.split("<")[-1].replace(">", "").strip() if "<" in email.sender else email.sender.strip()
        db_subject_clean = email.subject.replace("Re: ", "").replace("Fwd: ", "").strip()
        req_subject_clean = request.subject.replace("Re: ", "").replace("Fwd: ", "").strip()
        
        # Match if both sender email and subject are extremely similar
        if db_subject_clean.lower() in req_subject_clean.lower() or req_subject_clean.lower() in db_subject_clean.lower():
            if len(req_subject_clean) > 5:
                target_email = email
                with open("backend_logs.txt", "a", encoding="utf-8") as f:
                    f.write(f"    -> Full match found by subject: DB Email ID {email.id}\n")
                break
        
        if db_sender.lower() in search_sender.lower() or search_sender.lower() in db_sender.lower():
            if db_subject_clean.lower() in req_subject_clean.lower() or req_subject_clean.lower() in db_subject_clean.lower():
                target_email = email
                with open("backend_logs.txt", "a", encoding="utf-8") as f:
                    f.write(f"    -> Full match found by sender+subject: DB Email ID {email.id}\n")
                break
                
    if not target_email:
        # We couldn't find a matching pending email, which is fine (maybe it wasn't classified or was already replied)
        return {"message": "No matching pending email found to mark as replied. It may have already been handled.", "marked": False}
        
    target_email.status = "replied"
    target_email.replied_via = "gmail tab"
    if request.reply_text:
        target_email.reply_draft = request.reply_text
        
    await db.commit()
    
    return {"message": "Email marked as replied", "email_id": target_email.id, "marked": True}