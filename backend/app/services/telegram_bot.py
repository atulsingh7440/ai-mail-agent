import asyncio
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    ContextTypes,
    filters,
)
from app.services.whisper_service import transcribe_audio
import httpx as httpx_client
from sqlalchemy import select
from app.core.config import settings
from app.db.database import async_session
from app.models.user import User
from app.models.email import Email
from app.models.label import Label
from app.models.subscription import Subscription
from app.agents.reply_generator import generate_reply
from app.services.gmail_service import send_gmail_reply
from email.utils import parseaddr

# WHY store user states?
# When user taps "Modify", bot asks for instructions.
# We need to remember WHICH email they're modifying.
# This dict tracks: telegram_chat_id → email_id being modified.
user_modify_state = {}


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    WHY /start?
    First command user sends to the bot.
    We use it to LINK their Telegram to their app account.
    
    Flow: User sends /start email@gmail.com
    Bot finds user by email → saves telegram chat_id → linked!
    """
    chat_id = str(update.effective_chat.id)
    args = context.args  # text after /start

    if not args:
        await update.message.reply_text(
            "👋 Welcome to AI Mail Agent!\n\n"
            "To link your account, send:\n"
            "<code>/start your-email@gmail.com</code>",
            parse_mode="HTML",
        )
        return

    email = args[0]

    # Find user by email and link telegram
    async with async_session() as db:
        result = await db.execute(select(User).where(User.email == email))
        user = result.scalar_one_or_none()

        if not user:
            await update.message.reply_text(
                "❌ Email not found. Please login via the Chrome Extension first."
            )
            return

        user.telegram_chat_id = chat_id
        await db.commit()

    await update.message.reply_text(
        f"✅ Linked successfully!\n\n"
        f"Account: {email}\n"
        f"You'll receive notifications for subscribed labels.\n\n"
        f"Commands:\n"
        f"/labels — View and manage your labels\n"
        f"/status — Check connection status",
        parse_mode="HTML",
    )


async def labels_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    WHY /labels?
    Shows all labels with subscription status.
    User can see which labels trigger notifications.
    """
    chat_id = str(update.effective_chat.id)

    async with async_session() as db:
        # Find user by telegram chat_id
        result = await db.execute(
            select(User).where(User.telegram_chat_id == chat_id)
        )
        user = result.scalar_one_or_none()

        if not user:
            await update.message.reply_text("❌ Account not linked. Send /start your-email@gmail.com")
            return

        # Get labels
        result = await db.execute(select(Label).where(Label.user_id == user.id))
        labels = result.scalars().all()

        # Get subscribed IDs
        result = await db.execute(
            select(Subscription).where(Subscription.user_id == user.id)
        )
        subs = result.scalars().all()
        sub_ids = {s.label_id for s in subs}

    if not labels:
        await update.message.reply_text("No labels yet. Emails will be classified soon!")
        return

    text = "🏷️ <b>Your Labels:</b>\n\n"
    for l in labels:
        star = "⭐" if l.id in sub_ids else "  "
        text += f"{star} {l.name} — {l.email_count} emails\n"

    text += "\n⭐ = subscribed (you get notifications)\n"
    text += "\nUse the Chrome Extension to manage subscriptions."

    await update.message.reply_text(text, parse_mode="HTML")


async def status_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """WHY /status? Quick check that everything is connected."""
    chat_id = str(update.effective_chat.id)

    async with async_session() as db:
        result = await db.execute(
            select(User).where(User.telegram_chat_id == chat_id)
        )
        user = result.scalar_one_or_none()

    if user:
        await update.message.reply_text(
            f"✅ Connected\n"
            f"Account: {user.email}\n"
            f"Status: Active",
            parse_mode="HTML",
        )
    else:
        await update.message.reply_text("❌ Not connected. Send /start your-email@gmail.com")


async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    WHY: Handles ALL inline button taps.
    callback_data format: "action_emailId"
    Examples: "send_2", "modify_2", "ignore_2", "voice_2"
    """
    query = update.callback_query
    await query.answer()  # WHY? Removes loading spinner on button.

    data = query.data  # e.g., "send_2"
    action, email_id_str = data.split("_", 1)
    email_id = int(email_id_str)
    chat_id = str(query.message.chat_id)

    async with async_session() as db:
        # Get user
        result = await db.execute(
            select(User).where(User.telegram_chat_id == chat_id)
        )
        user = result.scalar_one_or_none()
        if not user:
            await query.edit_message_text("❌ Account not linked.")
            return

        # Get email
        result = await db.execute(select(Email).where(Email.id == email_id))
        email = result.scalar_one_or_none()
        if not email:
            await query.edit_message_text("❌ Email not found.")
            return

        # Check if already replied
        if email.status == "replied":
            await query.edit_message_text(
                f"✅ <b>Already Replied</b>\n\n"
                f"This email was already replied via {email.replied_via or 'unknown'}.\n\n"
                f"<i>{email.reply_draft[:150]}{'...' if len(email.reply_draft) > 150 else ''}</i>",
                parse_mode="HTML"
            )
            return

        if action == "send":
            # WHY check reply_draft?
            # Can't send if no reply was generated.
            if not email.reply_draft:
                await query.edit_message_text("❌ No reply draft. Generate one first.")
                return

            try:
                _, sender_email = parseaddr(email.sender)
                send_gmail_reply(
                    access_token=user.google_access_token,
                    refresh_token=user.google_refresh_token,
                    to_email=sender_email,
                    subject=email.subject,
                    body=email.reply_draft,
                    thread_id=email.gmail_thread_id,
                    message_id=email.gmail_message_id,
                    original_body=email.snippet,
                )
                email.status = "replied"
                email.replied_via = "telegram"
                await db.commit()

                await query.edit_message_text(
                    f"✅ Reply sent to {sender_email}\n\n"
                    f"<i>{email.reply_draft[:200]}</i>",
                    parse_mode="HTML",
                )
            except Exception as e:
                await query.edit_message_text(f"❌ Send failed: {str(e)}")

        elif action == "modify":
            # WHY store state?
            # Next text message from this user = modification instruction.
            user_modify_state[chat_id] = email_id
            await query.edit_message_text(
                "✍️ <b>Modify Reply</b>\n\n"
                "Type your instruction. Examples:\n"
                "• <i>Make it more formal</i>\n"
                "• <i>Ask about interview format</i>\n"
                "• <i>Add that I'm available after 3pm</i>\n\n"
                "Send your instruction now:",
                parse_mode="HTML",
            )

        elif action == "voice":
            user_modify_state[chat_id] = email_id
            await query.edit_message_text(
                "🎙️ <b>Voice Reply</b>\n\n"
                "Send a voice message with your instruction.\n"
                "Speak in any language — AI will understand.\n\n"
                "Example: <i>\"Isko formal karo aur interview ka format pooch lo\"</i>",
                parse_mode="HTML",
            )

        elif action == "ignore":
            email.status = "ignored"
            await db.commit()
            await query.edit_message_text(
                "❌ Email ignored. You can still reply later from dashboard."
            )


async def handle_text_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    WHY: When user types after tapping "Modify",
    this captures their instruction and regenerates the reply.
    """
    chat_id = str(update.effective_chat.id)

    # Check if user is in modify mode
    if chat_id not in user_modify_state:
        await update.message.reply_text(
            "Send /start to begin or /labels to view your labels."
        )
        return

    email_id = user_modify_state.pop(chat_id)
    instruction = update.message.text

    async with async_session() as db:
        result = await db.execute(select(Email).where(Email.id == email_id))
        email = result.scalar_one_or_none()

        result = await db.execute(select(User).where(User.telegram_chat_id == chat_id))
        user = result.scalar_one_or_none()

        result = await db.execute(select(Label).where(Label.id == email.ai_label_id))
        label = result.scalar_one_or_none()

        if not email or not user:
            await update.message.reply_text("❌ Error. Try again.")
            return

        # WHY show "typing"?
        # AI takes 1-2 seconds. Show user something is happening.
        await update.message.reply_text("⏳ Regenerating reply...")

        # Regenerate with instruction
        reply_result = generate_reply(
            sender=email.sender,
            subject=email.subject,
            body=email.snippet,
            user_name=user.name,
            label=label.name if label else "",
            instruction=instruction,
        )

        if reply_result.get("reply"):
            email.reply_draft = reply_result["reply"]
            email.status = "modified"
            await db.commit()

            # WHY show buttons again?
            # User might want to send, modify again, or ignore.
            buttons = InlineKeyboardMarkup([
                [
                    InlineKeyboardButton("✅ Send", callback_data=f"send_{email_id}"),
                    InlineKeyboardButton("✍️ Modify Again", callback_data=f"modify_{email_id}"),
                ],
                [
                    InlineKeyboardButton("❌ Ignore", callback_data=f"ignore_{email_id}"),
                ],
            ])

            await update.message.reply_text(
                f"✉️ <b>Modified Reply:</b>\n\n"
                f"<i>{reply_result['reply']}</i>",
                parse_mode="HTML",
                reply_markup=buttons,
            )
        else:
            await update.message.reply_text("❌ Could not generate reply. Try again.")

async def handle_voice_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    WHY: Handles voice notes sent in Telegram.
    User sends voice → download → Whisper transcribes →
    use transcript as instruction → regenerate reply.
    
    Telegram voice messages are in .ogg format.
    Whisper handles .ogg natively — no conversion needed.
    """
    chat_id = str(update.effective_chat.id)

    # Check if user is in modify/voice mode
    if chat_id not in user_modify_state:
        await update.message.reply_text(
            "Send a voice message after tapping 🎙️ Voice on an email notification."
        )
        return

    email_id = user_modify_state.pop(chat_id)

    await update.message.reply_text("🎙️ Processing your voice message...")

    try:
        # Step 1: Download voice file from Telegram
        # WHY get_file()?
        # Telegram stores voice files on their servers.
        # We need to download it to send to Whisper.
        voice = update.message.voice
        file = await voice.get_file()

        # WHY download_as_bytearray?
        # Gets raw audio bytes without saving to disk.
        # We send bytes directly to Whisper API.
        audio_bytes = await file.download_as_bytearray()

        # Step 2: Transcribe with Whisper
        whisper_result = transcribe_audio(bytes(audio_bytes), filename="voice.ogg")

        if not whisper_result["success"]:
            await update.message.reply_text("❌ Could not transcribe voice. Try again.")
            return

        transcript = whisper_result["transcript"]

        if not transcript:
            await update.message.reply_text("❌ Could not understand audio. Try again.")
            return

        # Show transcript to user
        await update.message.reply_text(
            f"📝 <b>Heard:</b> <i>{transcript}</i>\n\n⏳ Generating reply...",
            parse_mode="HTML",
        )

        # Step 3: Regenerate reply using transcript
        async with async_session() as db:
            result = await db.execute(select(Email).where(Email.id == email_id))
            email = result.scalar_one_or_none()

            result = await db.execute(select(User).where(User.telegram_chat_id == chat_id))
            user = result.scalar_one_or_none()

            result = await db.execute(select(Label).where(Label.id == email.ai_label_id))
            label = result.scalar_one_or_none()

            if not email or not user:
                await update.message.reply_text("❌ Error. Try again.")
                return

            reply_result = generate_reply(
                sender=email.sender,
                subject=email.subject,
                body=email.snippet,
                user_name=user.name,
                label=label.name if label else "",
                instruction=transcript,
            )

            if reply_result.get("reply"):
                email.reply_draft = reply_result["reply"]
                email.status = "modified"
                await db.commit()

                buttons = InlineKeyboardMarkup([
                    [
                        InlineKeyboardButton("✅ Send", callback_data=f"send_{email_id}"),
                        InlineKeyboardButton("✍️ Modify", callback_data=f"modify_{email_id}"),
                    ],
                    [
                        InlineKeyboardButton("🎙️ Voice Again", callback_data=f"voice_{email_id}"),
                        InlineKeyboardButton("❌ Ignore", callback_data=f"ignore_{email_id}"),
                    ],
                ])

                await update.message.reply_text(
                    f"✉️ <b>Reply (from voice):</b>\n\n"
                    f"<i>{reply_result['reply']}</i>",
                    parse_mode="HTML",
                    reply_markup=buttons,
                )
            else:
                await update.message.reply_text("❌ Could not generate reply. Try again.")

    except Exception as e:
        print(f"Voice processing error: {e}")
        await update.message.reply_text(f"❌ Voice processing failed. Try text instead.")

def create_bot_application():
    import httpx

    # WHY custom request?
    # Bypass office SSL for Telegram API calls.
    from telegram.request import HTTPXRequest
    custom_request = HTTPXRequest(
        http_version="1.1",
        connection_pool_size=8,
        httpx_kwargs={"verify": False},
    )

    app = (
        Application.builder()
        .token(settings.TELEGRAM_BOT_TOKEN)
        .request(custom_request)
        .get_updates_request(custom_request)
        .build()
    )

    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("labels", labels_command))
    app.add_handler(CommandHandler("status", status_command))
    app.add_handler(CallbackQueryHandler(button_callback))
    app.add_handler(MessageHandler(filters.VOICE, handle_voice_message))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text_message))

    return app