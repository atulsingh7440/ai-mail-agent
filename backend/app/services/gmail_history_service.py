import asyncio
from typing import List, Dict, Optional
from app.services.gmail_service import get_gmail_client


async def check_gmail_history(access_token: str, refresh_token: str, history_id: Optional[str] = None):
    """
    WHY: Check Gmail history to detect new emails efficiently.
    Instead of always fetching emails, we first check if anything changed.
    Returns new message IDs if history changed.
    """
    try:
        loop = asyncio.get_event_loop()
        
        # Run the synchronous Gmail API call in executor
        result = await loop.run_in_executor(
            None,
            lambda: _check_gmail_history_sync(access_token, refresh_token, history_id)
        )
        return result
        
    except Exception as e:
        print(f"❌ Error checking Gmail history: {e}")
        return {
            "has_changes": False,
            "new_message_ids": [],
            "new_history_id": history_id
        }


def _check_gmail_history_sync(access_token: str, refresh_token: str, history_id: Optional[str] = None):
    """
    WHY: Synchronous Gmail API call wrapped for async execution.
    This function does the actual Gmail API work.
    """
    service = get_gmail_client(access_token, refresh_token)
    
    try:
        print(f"🔍 Gmail History Check - history_id: {history_id}")
        
        # If no history_id, get current history ID first
        if not history_id:
            # Get the current history ID from profile
            profile = service.users().getProfile(userId="me").execute()
            current_history_id = profile.get("historyId")
            
            print(f"🆕 Initialized history_id: {current_history_id}")
            
            return {
                "has_changes": False,
                "new_message_ids": [],
                "new_history_id": current_history_id
            }
        
        # Build history request with correct parameter names
        request_params = {
            "userId": "me",
            "maxResults": 10,  # Limit to recent changes
            "startHistoryId": history_id,  # Required when checking for changes
            "historyTypes": "messageAdded",  # Only new messages
        }
        
        # Execute history request
        results = service.users().history().list(**request_params).execute()
        history_records = results.get("history", [])
        
        print(f"📊 History records found: {len(history_records)}")
        
        if not history_records:
            return {
                "has_changes": False,
                "new_message_ids": [],
                "new_history_id": history_id
            }
        
        # Extract new message IDs from history
        new_message_ids = []
        latest_history_id = history_id
        
        for record in history_records:
            # Get the latest history ID
            latest_history_id = record.get("id", history_id)
            
            # Extract message IDs from this history record
            messages_added = record.get("messagesAdded", [])
            for msg in messages_added:
                message_id = msg.get("message", {}).get("id")
                if message_id:
                    new_message_ids.append(message_id)
        
        print(f"🆕 New messages found: {len(new_message_ids)}")
        print(f"📈 Latest history_id: {latest_history_id}")
        
        return {
            "has_changes": len(new_message_ids) > 0,
            "new_message_ids": new_message_ids,
            "new_history_id": latest_history_id
        }
        
    except Exception as e:
        print(f"❌ Gmail History API error: {e}")
        # Fallback: return no changes to avoid breaking polling
        return {
            "has_changes": False,
            "new_message_ids": [],
            "new_history_id": history_id
        }


async def fetch_specific_emails(access_token: str, refresh_token: str, message_ids: List[str]):
    """
    WHY: Fetch only specific emails by ID.
    Much more efficient than fetching recent emails blindly.
    """
    try:
        service = get_gmail_client(access_token, refresh_token)
        
        emails = []
        for message_id in message_ids:
            try:
                # Fetch full message by ID
                message = service.users().messages().get(
                    userId="me",
                    id=message_id,
                    format="full"  # Get full content including body
                ).execute()
                
                # Convert to our email format
                email_data = {
                    "gmail_msg_id": message_id,
                    "thread_id": message.get("threadId"),
                    "message_id": "",  # Will be extracted from headers
                    "subject": "",
                    "sender": "",
                    "body": "",
                    "snippet": message.get("snippet", "")
                }
                
                # Extract headers including Message-ID
                headers = message.get("payload", {}).get("headers", [])
                for header in headers:
                    name = header.get("name", "").lower()
                    value = header.get("value", "")
                    
                    if name == "subject":
                        email_data["subject"] = value
                    elif name == "from":
                        email_data["sender"] = value
                    elif name == "message-id":
                        email_data["message_id"] = value  # Store RFC Message-ID for threading
                    elif name == "date":
                        email_data["date"] = value
                
                # Extract full body from message parts
                def extract_body(payload):
                    """Recursively extract email body from message parts"""
                    if payload.get("body", {}).get("data"):
                        import base64
                        try:
                            return base64.urlsafe_b64decode(payload["body"]["data"]).decode('utf-8')
                        except:
                            pass
                    
                    # Check multipart parts
                    for part in payload.get("parts", []):
                        if part.get("mimeType") == "text/plain":
                            body = extract_body(part)
                            if body:
                                return body
                    return ""
                
                email_data["body"] = extract_body(message.get("payload", {}))
                
                emails.append(email_data)
                
            except Exception as e:
                # Skip messages that can't be fetched (deleted, moved, etc.)
                print(f"  ⚠️ Skipping message {message_id}: {str(e)[:50]}...")
                continue
        
        print(f"  📧 Successfully fetched {len(emails)} of {len(message_ids)} messages")
        return emails
        
    except Exception as e:
        print(f"❌ Error fetching specific emails: {e}")
        return []
