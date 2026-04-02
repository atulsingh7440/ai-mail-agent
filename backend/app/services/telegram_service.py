import httpx
from app.core.config import settings

# WHY raw HTTP instead of python-telegram-bot library?
# For SENDING messages, raw HTTP is simpler and lighter.
# python-telegram-bot library is better for RECEIVING (webhook/polling).
# We'll use the library for receiving in the bot file.
# For sending notifications from our backend, httpx is cleaner.

BOT_TOKEN = settings.TELEGRAM_BOT_TOKEN
BASE_URL = f"https://api.telegram.org/bot{BOT_TOKEN}"


def send_telegram_message(chat_id: str, text: str, reply_markup: dict = None):
    """
    WHY: Send a text message to a user's Telegram.
    Called when a subscribed-label email arrives.
    reply_markup adds inline buttons (Send/Modify/Ignore).
    """
    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",  # WHY HTML? Allows bold, italic formatting.
    }
    if reply_markup:
        payload["reply_markup"] = reply_markup

    # WHY verify=False?
    # Same office SSL issue. Remove when deploying.
    response = httpx.post(
        f"{BASE_URL}/sendMessage",
        json=payload
    )
    return response.json()


def send_email_notification(
    chat_id: str,
    email_id: int,
    sender: str,
    subject: str,
    label: str,
    priority: str,
    summary: str,
    reply_draft: str = None,
    is_replied: bool = False,
):
    """
    WHY: Formats a rich email notification with inline buttons.
    This is what the user sees on their phone when a 
    subscribed-label email arrives OR when a reply is sent.
    
    Added is_replied flag to show different message for sent replies.
    """
    # WHY priority emoji?
    # Visual indicator — user instantly sees importance.
    priority_emoji = {"High": "🔴", "Medium": "🟡", "Low": "🟢"}.get(priority, "⚪")

    if is_replied:
        # Message for when reply has been sent
        text = (
            f"✅ <b>Reply Sent</b>\n\n"
            f"<b>Label:</b> {label}\n"
            f"<b>To:</b> {sender}\n"
            f"<b>Subject:</b> {subject}\n\n"
            f"📝 <b>Reply:</b>\n{reply_draft[:300]}{'...' if len(reply_draft) > 300 else ''}\n"
        )
        
        # No buttons needed for sent replies
        return send_telegram_message(chat_id, text)
    else:
        # Original message for new emails
        # WHY HTML formatting?
        # Telegram supports basic HTML — bold, italic, code.
        # Makes the notification scannable at a glance.
        text = (
            f"{priority_emoji} <b>{label} Email</b>\n\n"
            f"<b>From:</b> {sender}\n"
            f"<b>Subject:</b> {subject}\n"
            f"<b>Priority:</b> {priority}\n\n"
            f"📝 <b>Summary:</b>\n{summary}\n"
        )

        if reply_draft:
            # WHY show reply preview?
            # User can read and approve without typing anything.
            # Trim to 300 chars — full reply shown after "Modify".
            preview = reply_draft[:300]
            if len(reply_draft) > 300:
                preview += "..."
            text += f"\n✉️ <b>Suggested Reply:</b>\n<i>{preview}</i>\n"

        # WHY inline keyboard?
        # Buttons appear below the message.
        # User taps one button → triggers callback → bot acts.
        # Much faster than typing commands.
        buttons = {
            "inline_keyboard": [
                [
                    {"text": "✅ Send Reply", "callback_data": f"send_{email_id}"},
                    {"text": "✍️ Modify", "callback_data": f"modify_{email_id}"},
                ],
                [
                    {"text": "🎙️ Voice", "callback_data": f"voice_{email_id}"},
                    {"text": "❌ Ignore", "callback_data": f"ignore_{email_id}"},
                ],
            ]
        }

        return send_telegram_message(chat_id, text, reply_markup=buttons)