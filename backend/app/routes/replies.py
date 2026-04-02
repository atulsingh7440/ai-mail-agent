from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.db.database import get_db
from app.models.user import User
from app.models.email import Email
from app.agents.reply_generator import generate_reply
from app.services.gmail_service import send_gmail_reply
from app.services.telegram_service import send_email_notification
from app.services.storage_service import is_label_subscribed

router = APIRouter(prefix="/replies", tags=["Replies"])


# WHY Pydantic models?
# Validates incoming request data automatically.
# If someone sends wrong data, FastAPI returns a clear error.
class ModifyRequest(BaseModel):
    instruction: str  # e.g., "make it more formal"


class SendRequest(BaseModel):
    reply_text: str  # the final approved reply text


class GmailReplyRequest(BaseModel):
    sender: str
    subject: str
    body: str
    label: str = None  # Optional label for context
    instruction: str = None  # Optional voice instruction for guided generation


class GmailModifyRequest(BaseModel):
    sender: str
    subject: str
    body: str
    instruction: str
    current_reply: str = ""  # Can be empty for voice-generated fresh replies
    label: str = None


@router.post("/generate-gmail")
async def generate_gmail_reply(
    request: GmailReplyRequest,
    db: AsyncSession = Depends(get_db),
):
    with open("backend_logs.txt", "a", encoding="utf-8") as f:
        f.write(f"\n--- GENERATE REQUEST ---\nSender: {request.sender}\nSubject: {request.subject}\nBody: {request.body[:200]}\nInstruction: {request.instruction}\n")
        
    user_id = 1
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    reply_result = generate_reply(
        sender=request.sender,
        subject=request.subject,
        body=request.body,
        user_name=user.name if user else "User",
        label=request.label or "Personal",
        instruction=request.instruction or "",
    )

    with open("backend_logs.txt", "a", encoding="utf-8") as f:
        f.write(f"--- REPLY RESULT ---\nReply: {reply_result.get('reply')[:100] if reply_result.get('reply') else 'None'}\nReason: {reply_result.get('reason')}\n")

    return {
        "email_id": None,
        "subject": request.subject,
        "sender": request.sender,
        **reply_result,
    }


@router.post("/modify-gmail")
async def modify_gmail_reply(
    request: GmailModifyRequest,
    db: AsyncSession = Depends(get_db),
):
    with open("backend_logs.txt", "a", encoding="utf-8") as f:
        f.write(f"\n--- MODIFY REQUEST ---\nInstruction: {request.instruction}\nCurrent Reply: {request.current_reply[:100]}\n")

    user_id = 1
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    # Combine instruction with current reply for context
    combined_instruction = f"EXISTING DRAFT: {request.current_reply}\n\nUSER INSTRUCTION: {request.instruction}"

    reply_result = generate_reply(
        sender=request.sender,
        subject=request.subject,
        body=request.body,
        user_name=user.name if user else "User",
        label=request.label or "Personal",
        instruction=combined_instruction,
    )

    with open("backend_logs.txt", "a", encoding="utf-8") as f:
        f.write(f"--- MODIFY RESULT ---\nReply: {reply_result.get('reply')[:100] if reply_result.get('reply') else 'None'}\nReason: {reply_result.get('reason')}\n")

    return {
        "email_id": None,
        "subject": request.subject,
        "sender": request.sender,
        "instruction": request.instruction,
        **reply_result,
    }


@router.get("/generate/{email_id}")
async def generate_email_reply(
    email_id: int,
    db: AsyncSession = Depends(get_db),
):
    """
    WHY: Generate an AI reply for a specific classified email.
    Called when user clicks "Auto Reply" on dashboard or Telegram.
    """
    result = await db.execute(select(Email).where(Email.id == email_id))
    email = result.scalar_one_or_none()

    if not email:
        raise HTTPException(status_code=404, detail="Email not found")

    # Double-reply guard
    if email.status == "replied":
        return {
            "email_id": email.id,
            "subject": email.subject,
            "sender": email.sender,
            "reply": f"This email was already replied via {email.replied_via or 'another channel'}.",
            "already_replied": True,
        }

    # Get user for name
    result = await db.execute(select(User).where(User.id == email.user_id))
    user = result.scalar_one_or_none()

    # Get label name
    from app.models.label import Label
    result = await db.execute(select(Label).where(Label.id == email.ai_label_id))
    label = result.scalar_one_or_none()
    label_name = label.name if label else ""

    # Generate reply
    reply_result = generate_reply(
        sender=email.sender,
        subject=email.subject,
        body=email.body or email.snippet,  # Use full body if available, fallback to snippet
        user_name=user.name if user else "User",
        label=label_name,
    )

    # WHY save draft to database?
    # User might not act immediately.
    # Draft persists across sessions and channels (Telegram + Extension).
    if reply_result.get("reply"):
        email.reply_draft = reply_result["reply"]
        await db.commit()

    return {
        "email_id": email.id,
        "subject": email.subject,
        "sender": email.sender,
        "already_replied": False,
        **reply_result,
    }


@router.post("/modify/{email_id}")
async def modify_reply(
    email_id: int,
    request: ModifyRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    WHY: User wants to change the AI reply.
    "Make it more formal" or "Ask about interview format"
    AI regenerates using the instruction + original email context.
    """
    result = await db.execute(select(Email).where(Email.id == email_id))
    email = result.scalar_one_or_none()

    if not email:
        raise HTTPException(status_code=404, detail="Email not found")

    result = await db.execute(select(User).where(User.id == email.user_id))
    user = result.scalar_one_or_none()

    from app.models.label import Label
    result = await db.execute(select(Label).where(Label.id == email.ai_label_id))
    label = result.scalar_one_or_none()

    # WHY pass instruction?
    # This is the user's modification request.
    # AI uses it to regenerate the reply accordingly.
    reply_result = generate_reply(
        sender=email.sender,
        subject=email.subject,
        body=email.snippet,
        user_name=user.name if user else "User",
        label=label.name if label else "",
        instruction=request.instruction,
    )

    # Save new draft
    if reply_result.get("reply"):
        email.reply_draft = reply_result["reply"]
        email.status = "modified"
        await db.commit()

    return {
        "email_id": email.id,
        "instruction": request.instruction,
        **reply_result,
    }


@router.post("/send/{email_id}")
async def send_reply(
    email_id: int,
    request: SendRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    WHY: User approved the reply. Send it via Gmail.
    This is the FINAL action — email actually gets sent.
    
    WHY pass reply_text in request body?
    User might have manually edited the text.
    We send exactly what they approved, not the AI draft.
    """
    result = await db.execute(select(Email).where(Email.id == email_id))
    email = result.scalar_one_or_none()

    if not email:
        raise HTTPException(status_code=404, detail="Email not found")

    if email.status == "replied":
        raise HTTPException(status_code=400, detail=f"Already replied via {email.replied_via}")

    result = await db.execute(select(User).where(User.id == email.user_id))
    user = result.scalar_one_or_none()

    if not user or not user.google_access_token:
        raise HTTPException(status_code=401, detail="User not authenticated")

    try:
        # email.sender is "LinkedIn <billing@linkedin.com>"
        # We need just "billing@linkedin.com" for the To field.
        from email.utils import parseaddr
        _, sender_email = parseaddr(email.sender)

        print(f"🔍 Debug - Email data:")
        print(f"  gmail_thread_id: {email.gmail_thread_id}")
        print(f"  gmail_message_id: {email.gmail_message_id}")
        print(f"  sender: {email.sender}")
        print(f"  sender_email: {sender_email}")
        print(f"  email_date: {email.email_date}")

        sent = send_gmail_reply(
            access_token=user.google_access_token,
            refresh_token=user.google_refresh_token,
            to_email=sender_email,
            subject=email.subject,
            body=request.reply_text,
            thread_id=email.gmail_thread_id,
            message_id=email.gmail_message_id,
            original_body=email.body or email.snippet,
            original_sender=email.sender,
            original_date=email.email_date,  # Use stored email date
        )
        
        print(f"🔍 Reply sent with thread_id: {email.gmail_thread_id}, message_id: {email.gmail_message_id}")

        # WHY update status?
        # Mark as "replied" so dashboard and Telegram know.
        # Other channel shows "Already replied via [channel]".
        email.status = "replied"
        email.reply_draft = request.reply_text
        email.replied_via = "dashboard"  # Changed from "api"
        await db.commit()

        # Step 5: Send Telegram notification AFTER reply is sent
        if user.telegram_chat_id:
            # Check if this label is subscribed
            subscribed = await is_label_subscribed(db, user.id, email.ai_label_id)
            if subscribed:
                try:
                    from app.models.label import Label
                    result = await db.execute(select(Label).where(Label.id == email.ai_label_id))
                    label = result.scalar_one_or_none()
                    label_name = label.name if label else "Unknown"
                    
                    # Send notification about the sent reply
                    send_email_notification(
                        chat_id=user.telegram_chat_id,
                        email_id=email.id,
                        sender=email.sender,
                        subject=email.subject,
                        label=label_name,
                        priority=email.priority or "medium",
                        summary=email.summary or "Email replied",
                        reply_draft=request.reply_text,
                        is_replied=True,  # This is a reply notification
                    )
                    print(f"  📱 Telegram notification sent for replied email: {email.subject[:50]}")
                except Exception as e:
                    print(f"  Telegram error (non-fatal): {e}")

        return {
            "message": "Reply sent successfully",
            "email_id": email.id,
            "sent_to": sender_email,
            "gmail_message_id": sent.get("id"),
        }

    except Exception as e:
        print(f"❌ Error sending reply: {str(e)}")
        print(f"❌ Error type: {type(e)}")
        import traceback
        print(f"❌ Full traceback: {traceback.format_exc()}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to send: {str(e)}"
        )