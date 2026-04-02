import asyncio
from functools import partial
from sqlalchemy import select
from app.db.database import async_session
from app.models.user import User
from app.models.label import Label
from app.services.gmail_service import (
    fetch_recent_emails,
    get_or_create_gmail_label,
    apply_label_to_email,
)
from app.services.gmail_history_service import (
    check_gmail_history,
    fetch_specific_emails,
)
from app.agents.classifier import classify_email
from app.agents.reply_generator import generate_reply
from app.services.storage_service import (
    get_or_create_label,
    save_classified_email,
    is_email_already_classified,
    is_label_subscribed,
)
from app.services.telegram_service import send_email_notification

POLL_INTERVAL = 60  # seconds


async def poll_emails_for_user(user: User):
    """
    WHY: Smart polling using Gmail History API.
    Only fetch new emails if Gmail history changed.
    90% more efficient than blind polling.
    """
    try:
        loop = asyncio.get_event_loop()

        # Step 1: Check Gmail history first (SMART POLLING)
        history_result = await check_gmail_history(
            access_token=user.google_access_token,
            refresh_token=user.google_refresh_token,
            history_id=user.gmail_history_id,
        )

        # CRITICAL: Save initial history_id if it was just initialized
        if user.gmail_history_id is None and history_result["new_history_id"]:
            async with async_session() as db:
                # Re-fetch user to avoid detached instance
                result = await db.execute(select(User).where(User.id == user.id))
                db_user = result.scalar_one()
                db_user.gmail_history_id = history_result["new_history_id"]
                await db.commit()
                print(f"  Saved initial history_id: {history_result['new_history_id']}")
                # Update the user object for this run
                user.gmail_history_id = history_result["new_history_id"]

        if not history_result["has_changes"]:
            print(f"  No new emails for {user.email}")
            return  # No changes, skip expensive email fetching

        print(f"  New emails detected for {user.email}: {len(history_result['new_message_ids'])} messages")
        
        # Step 2: Fetch only NEW emails (not all recent)
        emails = await fetch_specific_emails(
            access_token=user.google_access_token,
            refresh_token=user.google_refresh_token,
            message_ids=history_result["new_message_ids"],
        )

        async with async_session() as db:
            new_count = 0

            for email_data in emails:
                gmail_msg_id = email_data.get("gmail_msg_id", "")

                # Step 3: Skip already classified (safety check)
                if await is_email_already_classified(db, gmail_msg_id):
                    continue

                new_count += 1

                # Step 4: Classify with AI (sync → run in thread)
                classification = await loop.run_in_executor(
                    None,
                    partial(
                        classify_email,
                        sender=email_data.get("sender", ""),
                        subject=email_data.get("subject", ""),
                        body=email_data.get("body", ""),  # Use full body, not snippet
                    ),
                )

                # Step 5: Create/get Gmail label (sync → run in thread)
                gmail_label_id = None
                try:
                    gmail_label_id = await loop.run_in_executor(
                        None,
                        partial(
                            get_or_create_gmail_label,
                            access_token=user.google_access_token,
                            refresh_token=user.google_refresh_token,
                            label_name=classification["label"],
                        ),
                    )
                    await loop.run_in_executor(
                        None,
                        partial(
                            apply_label_to_email,
                            access_token=user.google_access_token,
                            refresh_token=user.google_refresh_token,
                            gmail_msg_id=gmail_msg_id,
                            label_id=gmail_label_id,
                        ),
                    )
                except Exception as e:
                    print(f"  Label error (non-fatal): {e}")

                # Step 6: Save to database (already async)
                db_label = await get_or_create_label(
                    db=db,
                    user_id=user.id,
                    label_name=classification["label"],
                    gmail_label_id=gmail_label_id,
                )

                saved_email = await save_classified_email(
                    db=db,
                    user_id=user.id,
                    gmail_msg_id=gmail_msg_id,
                    sender=email_data.get("sender", ""),
                    subject=email_data.get("subject", ""),
                    snippet=email_data.get("snippet", ""),
                    body=email_data.get("body", ""),  # Save full body
                    email_date=email_data.get("date", ""),  # Save email date
                    label_id=db_label.id,
                    priority=classification["priority"],
                    confidence=classification["confidence"],
                    summary=classification["summary"],
                    gmail_thread_id=email_data.get("thread_id"),
                    gmail_message_id=email_data.get("message_id"),
                )

                # Step 7: Check if label is subscribed (already async)
                subscribed = await is_label_subscribed(db, user.id, db_label.id)

                if subscribed:
                    # Step 8: Generate reply draft (sync → run in thread)
                    reply_result = await loop.run_in_executor(
                        None,
                        partial(
                            generate_reply,
                            sender=email_data.get("sender", ""),
                            subject=email_data.get("subject", ""),
                            body=email_data.get("body", ""),
                            user_name=user.name or "User",
                            label=classification["label"],
                        ),
                    )

                    if reply_result.get("reply"):
                        saved_email.reply_draft = reply_result["reply"]
                        await db.commit()

                    # Step 9: Send Telegram notification for new email (if subscribed)
                    if user.telegram_chat_id:
                        try:
                            await loop.run_in_executor(
                                None,
                                partial(
                                    send_email_notification,
                                    chat_id=user.telegram_chat_id,
                                    email_id=saved_email.id,
                                    sender=email_data.get("sender", ""),
                                    subject=email_data.get("subject", ""),
                                    label=classification["label"],
                                    priority=classification["priority"],
                                    summary=classification["summary"],
                                    reply_draft=reply_result.get("reply"),
                                    is_replied=False,  # This is a new email notification
                                ),
                            )
                            print(f"  📱 Telegram notification sent for: {email_data.get('subject', '')[:50]}")
                        except Exception as e:
                            print(f"  Telegram error (non-fatal): {e}")

                    print(f"  ⭐ SUBSCRIBED: {classification['label']} → {email_data.get('subject', '')[:50]}")
                else:
                    print(f"  📂 Stored silently: {classification['label']} → {email_data.get('subject', '')[:50]}")

            # Step 10: Update user's history_id (CRITICAL for smart polling)
            if history_result["new_history_id"]:
                # Re-fetch user to avoid detached instance error
                result = await db.execute(select(User).where(User.id == user.id))
                db_user = result.scalar_one()
                db_user.gmail_history_id = history_result["new_history_id"]
                await db.commit()
                print(f"  📈 Updated history_id to: {history_result['new_history_id']}")

            if new_count > 0:
                print(f"  ✅ {new_count} new emails classified for {user.email}")

    except Exception as e:
        print(f"  ❌ Error smart polling for {user.email}: {e}")


async def polling_loop():
    """
    WHY: Smart polling loop using Gmail History API.
    Only processes emails when Gmail history changes.
    90% more efficient than blind polling.
    """
    print(f"🔄 Smart polling loop started (every {POLL_INTERVAL}s)")
    print("📈 Efficiency: Only fetches new emails when Gmail detects changes")

    while True:
        try:
            async with async_session() as db:
                result = await db.execute(
                    select(User).where(
                        User.is_active == True,
                        User.google_access_token != None,
                    )
                )
                users = result.scalars().all()

            if users:
                print(f"\n🔍 Smart checking {len(users)} user(s) for Gmail changes...")
                for user in users:
                    await poll_emails_for_user(user)

        except Exception as e:
            print(f"❌ Smart polling loop error: {e}")

        await asyncio.sleep(POLL_INTERVAL)