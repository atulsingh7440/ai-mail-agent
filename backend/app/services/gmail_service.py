import base64
from email.utils import parseaddr
from bs4 import BeautifulSoup
from googleapiclient.discovery import build
from google.oauth2.credentials import Credentials
from app.core.config import settings


def get_gmail_client(access_token: str, refresh_token: str):
    """
    WHY: Creates a Gmail API client using user's tokens.
    Every Gmail API call needs this client.
    We pass both tokens so it can auto-refresh if expired.
    """
    credentials = Credentials(
        token=access_token,
        refresh_token=refresh_token,
        client_id=settings.GOOGLE_CLIENT_ID,
        client_secret=settings.GOOGLE_CLIENT_SECRET,
        token_uri="https://oauth2.googleapis.com/token",
    )
    # WHY build("gmail", "v1")?
    # Google's client library creates a service object
    # that knows all Gmail API endpoints and methods.
    service = build("gmail", "v1", credentials=credentials)
    return service


def fetch_recent_emails(access_token: str, refresh_token: str, max_results: int = 10):
    """
    WHY: Fetches the latest emails from user's Gmail inbox.
    max_results controls how many — default 10 for testing.
    In production, we'll poll for NEW emails only (using historyId).
    """
    service = get_gmail_client(access_token, refresh_token)

    # WHY messages().list()?
    # This gets a LIST of email IDs (not full emails).
    # Gmail API is designed this way to save bandwidth.
    # We then fetch each email individually.
    results = service.users().messages().list(
        userId="me",
        maxResults=max_results,
        labelIds=["INBOX"],  # WHY? Only inbox, not spam/trash
    ).execute()

    messages = results.get("messages", [])

    if not messages:
        return []

    emails = []
    for msg in messages:
        # WHY format="full"?
        # "full" gives us headers + body.
        # "metadata" gives only headers (faster but no body).
        # "minimal" gives almost nothing.
        # We need body for AI classification.
        email_data = service.users().messages().get(
            userId="me",
            id=msg["id"],
            format="full",
        ).execute()

        parsed = parse_email(email_data)
        if parsed:
            emails.append(parsed)

    return emails


def parse_email(email_data: dict) -> dict:
    """
    WHY: Gmail returns emails in a MESSY format.
    Headers are a list of dicts, body is base64 encoded,
    HTML is mixed with plain text. This function cleans it all.
    
    Input: raw Gmail API response
    Output: clean dict with sender, subject, snippet, body
    """
    headers = email_data.get("payload", {}).get("headers", [])

    # WHY this loop?
    # Gmail stores headers as [{"name": "From", "value": "..."}, ...]
    # We need to search through the list to find each header.
    sender = ""
    subject = ""
    date = ""
    message_id = ""
    for header in headers:
        name = header.get("name", "").lower()
        if name == "from":
            sender = header.get("value", "")
        elif name == "subject":
            subject = header.get("value", "")
        elif name == "date":
            date = header.get("value", "")
        elif name == "message-id":
            message_id = header.get("value", "")

    # WHY parseaddr?
    # "From" header can be: "Atul Singh <atul@gmail.com>"
    # parseaddr extracts just the email: "atul@gmail.com"
    # We store both the display name and email.
    sender_name, sender_email = parseaddr(sender)

    # WHY get snippet from Gmail directly?
    # Gmail pre-generates a short text snippet (first ~200 chars).
    # Good enough for quick display. We also extract full body for AI.
    snippet = email_data.get("snippet", "")

    # Extract body text
    body = extract_body(email_data.get("payload", {}))

    # WHY trim to 1000 chars?
    # AI doesn't need the full 10-page email.
    # First 1000 chars has subject + greeting + main content.
    # Saves tokens = saves money on LLM calls.
    if body and len(body) > 1000:
        body = body[:1000]

    return {
        "gmail_msg_id": email_data.get("id", ""),
        "thread_id": email_data.get("threadId", ""),
        "message_id": message_id,
        "sender": sender,
        "sender_name": sender_name,
        "sender_email": sender_email,
        "subject": subject,
        "snippet": snippet,
        "body": body,
        "date": date,
        "label_ids": email_data.get("labelIds", []),
    }


def extract_body(payload: dict) -> str:
    """
    WHY: Email body extraction is the HARDEST part of Gmail API.
    
    Emails can be:
    1. Simple: payload.body.data has the text
    2. Multipart: payload.parts[] has multiple sections
       - text/plain (what we want)
       - text/html (fallback — need to strip HTML)
       - image/png (attachments — ignore)
    3. Nested multipart: parts inside parts
    
    We prefer text/plain. If not available, strip HTML from text/html.
    """
    # Case 1: Simple email — body is directly in payload
    body_data = payload.get("body", {}).get("data")
    if body_data:
        return decode_base64(body_data)

    # Case 2: Multipart email — search through parts
    parts = payload.get("parts", [])
    plain_text = ""
    html_text = ""

    for part in parts:
        mime_type = part.get("mimeType", "")

        if mime_type == "text/plain":
            data = part.get("body", {}).get("data")
            if data:
                plain_text = decode_base64(data)

        elif mime_type == "text/html":
            data = part.get("body", {}).get("data")
            if data:
                html_text = decode_base64(data)

        # Case 3: Nested multipart (parts inside parts)
        elif mime_type.startswith("multipart/"):
            nested = extract_body(part)
            if nested:
                plain_text = nested

    # WHY prefer plain_text over html_text?
    # plain_text is clean — no HTML tags to strip.
    # html_text needs BeautifulSoup processing.
    if plain_text:
        return plain_text.strip()

    if html_text:
        return strip_html(html_text).strip()

    return ""


def decode_base64(data: str) -> str:
    """
    WHY: Gmail encodes email body in URL-safe base64.
    We must decode it to get readable text.
    URL-safe means: '+' replaced with '-', '/' with '_'
    """
    # WHY the replace?
    # Gmail uses URL-safe base64 which has '-' and '_'
    # Python's base64 expects '+' and '/'
    padded = data + "=" * (4 - len(data) % 4)  # Fix padding
    decoded = base64.urlsafe_b64decode(padded)
    return decoded.decode("utf-8", errors="ignore")


def strip_html(html: str) -> str:
    """
    WHY: If email is HTML-only (no plain text version),
    we need to remove all HTML tags, scripts, styles
    and get just the readable text.
    BeautifulSoup handles this perfectly.
    """
    soup = BeautifulSoup(html, "html.parser")

    # WHY remove script and style?
    # They contain code/CSS, not readable content.
    for tag in soup(["script", "style", "head"]):
        tag.decompose()

    text = soup.get_text(separator=" ")

    # WHY this cleanup?
    # After stripping HTML, text has extra spaces and blank lines.
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return "\n".join(lines)

def get_or_create_gmail_label(access_token: str, refresh_token: str, label_name: str) -> str:
    """
    WHY: Before applying a label, it must exist in Gmail.
    This checks if label exists → if not, creates it.
    Returns the Gmail label ID (like "Label_25").
    
    WHY not just create every time?
    Gmail throws an error if you create a duplicate label.
    Check first → create only if needed.
    """
    service = get_gmail_client(access_token, refresh_token)

    # Step 1: Get all existing labels
    results = service.users().labels().list(userId="me").execute()
    labels = results.get("labels", [])

    # WHY prefix with "AI/"?
    # Creates labels like "AI/Interview", "AI/Finance".
    # Keeps our AI labels separate from user's own labels.
    # Gmail shows them as a group — clean and organized.
    ai_label_name = f"AI/{label_name}"

    # Step 2: Check if label already exists
    for label in labels:
        if label["name"] == ai_label_name:
            return label["id"]  # Already exists, return its ID

    # Step 3: Create new label
    # WHY these colors?
    # Gmail supports specific color codes for labels.
    # Makes AI labels visually distinct in Gmail inbox.
    label_body = {
        "name": ai_label_name,
        "labelListVisibility": "labelShow",      # Show in label list
        "messageListVisibility": "show",          # Show in message list
    }

    created = service.users().labels().create(
        userId="me", body=label_body
    ).execute()

    return created["id"]


def apply_label_to_email(access_token: str, refresh_token: str, gmail_msg_id: str, label_id: str):
    """
    WHY: After classification, we apply the label to the email
    in the user's actual Gmail inbox. User opens Gmail → sees
    emails organized under AI/Interview, AI/Finance, etc.
    """
    service = get_gmail_client(access_token, refresh_token)

    service.users().messages().modify(
        userId="me",
        id=gmail_msg_id,
        body={"addLabelIds": [label_id]},
    ).execute()


import base64
from email.mime.text import MIMEText
from email.utils import parseaddr

def send_gmail_reply(
    access_token: str,
    refresh_token: str,
    to_email: str,
    subject: str,
    body: str,
    thread_id: str = None,
    message_id: str = None,
    original_body: str = None,
    original_sender: str = None,
    original_date: str = None,
):
    service = get_gmail_client(access_token, refresh_token)

    # WHY append original_body?
    # Gmail shows quoted text with a vertical line separator in web interface
    # But in raw email format, it uses ">" prefixes which Gmail renders as vertical line
    # This matches real Gmail behavior exactly
    full_body = body
    if original_body and len(original_body.strip()) > 0:
        # Extract sender name and email for proper format
        from email.utils import parseaddr
        from datetime import datetime
        import re
        
        sender_name, sender_email = parseaddr(original_sender) if original_sender else ("", "")
        
        # Format sender display exactly like Gmail
        if sender_name and sender_email:
            sender_display = f"{sender_name} <{sender_email}>"
        elif sender_email:
            sender_display = sender_email
        elif sender_name:
            sender_display = sender_name
        else:
            sender_display = "Sender"
        
        # Extract full date/time format like Gmail
        if original_date:
            print(f"🔍 Original date string: {original_date}")
            # Gmail format: "Thu, Mar 19, 2026 at 1:01 AM"
            # Try to parse and reformat the date
            import email.utils
            try:
                # Parse the date string
                parsed_date = email.utils.parsedate_tz(original_date)
                print(f"🔍 Parsed date tuple: {parsed_date}")
                if parsed_date:
                    # parsed_date is a tuple: (year, month, day, hour, minute, second, weekday, yearday, isdst, offset)
                    year, month, day, hour, minute, second, weekday, yearday, isdst, offset = parsed_date
                    
                    # Format to Gmail style: "Thu, Mar 19, 2026 at 1:01 AM"
                    import calendar
                    # IMPORTANT: parsed_date returns weekday where Monday=0, but calendar.day_abbr expects Monday=0
                    weekday_name = calendar.day_abbr[weekday]
                    month_name = calendar.month_abbr[month]
                    
                    print(f"🔍 Extracted: weekday={weekday} ({weekday_name}), month={month} ({month_name}), day={day}, hour={hour}")
                    
                    # Convert to 12-hour format without leading zero
                    am_pm = "AM" if hour < 12 else "PM"
                    hour_12 = hour % 12
                    if hour_12 == 0:
                        hour_12 = 12
                    
                    time_display = f"{weekday_name}, {month_name} {day}, {year} at {hour_12}:{minute:02d} {am_pm}"
                    print(f"🔍 Formatted time: {time_display}")
                else:
                    # Fallback to current time in Gmail format
                    now = datetime.now()
                    import calendar
                    weekday_name = calendar.day_abbr[now.weekday()]
                    month_name = calendar.month_abbr[now.month]
                    # Windows compatible format
                    hour_12 = now.hour % 12
                    if hour_12 == 0:
                        hour_12 = 12
                    am_pm = "AM" if now.hour < 12 else "PM"
                    time_display = f"{weekday_name}, {month_name} {now.day}, {now.year} at {hour_12}:{now.minute:02d} {am_pm}"
            except Exception as e:
                print(f"⚠️ Date parsing error: {e}")
                # Fallback to current time in Gmail format
                now = datetime.now()
                import calendar
                weekday_name = calendar.day_abbr[now.weekday()]
                month_name = calendar.month_abbr[now.month]
                # Windows compatible format
                hour_12 = now.hour % 12
                if hour_12 == 0:
                    hour_12 = 12
                am_pm = "AM" if now.hour < 12 else "PM"
                time_display = f"{weekday_name}, {month_name} {now.day}, {now.year} at {hour_12}:{now.minute:02d} {am_pm}"
        else:
            # Current time in Gmail format
            now = datetime.now()
            import calendar
            weekday_name = calendar.day_abbr[now.weekday()]
            month_name = calendar.month_abbr[now.month]
            # Windows compatible format
            hour_12 = now.hour % 12
            if hour_12 == 0:
                hour_12 = 12
            am_pm = "AM" if now.hour < 12 else "PM"
            time_display = f"{weekday_name}, {month_name} {now.day}, {now.year} at {hour_12}:{now.minute:02d} {am_pm}"

        # Create Gmail-style quoted text
        # Gmail uses ">" prefixes in raw email, which renders as vertical line in web interface
        lines = original_body.split('\n')
        quoted_lines = []
        for i, line in enumerate(lines):
            if line.strip():  # Non-empty lines get ">" without space
                quoted_lines.append(f">{line}")
            else:
                # Empty lines get just ">"
                quoted_lines.append(">")
        
        quoted_text = '\n'.join(quoted_lines)
        
        # Gmail format: On [time], [sender] wrote:
        # Add proper Gmail quote block that renders with vertical line
        full_body += f"\n\nOn {time_display}, {sender_display} wrote:\n{quoted_text}\n"
    else:
        # If no original body, add a simple separator
        full_body += "\n\n"

    message = MIMEText(full_body)
    message["to"] = to_email
    message["subject"] = f"Re: {subject}" if not subject.startswith("Re:") else subject

    # WHY In-Reply-To with real Message-ID?
    # Gmail uses this header to chain emails into threads.
    # Must be the RFC 2822 Message-ID (like <CABx+123@mail.gmail.com>)
    # NOT Gmail's internal ID (like 19ce841ffbaa6ff1).
    if message_id:
        message["In-Reply-To"] = message_id
        message["References"] = message_id
        print(f"🔍 Setting threading headers - In-Reply-To: {message_id}, ThreadId: {thread_id}")
    else:
        print(f"⚠️ No message_id available for threading!")

    raw = base64.urlsafe_b64encode(message.as_bytes()).decode("utf-8")

    send_body = {"raw": raw}

    # WHY threadId?
    # This puts the reply IN THE SAME THREAD.
    # Without it, reply appears as separate email in Sent.
    if thread_id:
        send_body["threadId"] = thread_id

    sent = service.users().messages().send(
        userId="me", body=send_body
    ).execute()

    return sent