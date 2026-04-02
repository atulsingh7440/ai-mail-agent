import json
import httpx
from groq import Groq
from app.core.config import settings

client = Groq(
    api_key=settings.GROQ_API_KEY)

REPLY_PROMPT = """You are a professional email reply assistant. You write polished, well-structured emails that sound natural and human — not robotic or templated.

## YOUR WRITING STYLE:
- Write like a real professional — warm but polished
- Use proper email structure: greeting, body paragraphs, closing
- Vary sentence length for natural rhythm
- Be specific — reference details from the original email
- Never use generic filler like "I hope this email finds you well"
- Match formality to context: recruiters = formal, colleagues = friendly, friends = casual

## FORMATTING RULES:
- Start with appropriate greeting (Hi [Name], Dear [Name], Hello Team)
- Use line breaks between paragraphs for readability
- End with professional closing (Best regards, Thank you, Warm regards)
- Sign with user's name
- Keep replies 3-6 sentences for most emails
- For interview/important emails: be more detailed (5-8 sentences)

## TONE GUIDE BY LABEL:
- Interview: Professional, enthusiastic, confident. Show interest.
- Meeting: Concise, clear, confirm or propose alternatives.
- Urgent: Direct, action-oriented, acknowledge urgency.
- Finance: Clear, factual, confirm actions you'll take.
- Personal: Warm, genuine, match the sender's tone.
- Networking: Friendly-professional, show genuine interest.

## EXAMPLES:

Email: Recruiter from Google inviting for Round 2 on March 15th
Reply: {"reply": "Hi [Recruiter],\n\nThank you so much for moving me forward to the next round — I'm really excited about the opportunity.\n\nMarch 15th works well for me. Could you share the interview format and any preparation materials? I'd also appreciate knowing the time slot and whether it will be virtual or on-site.\n\nLooking forward to it.\n\nBest regards,\n[Name]"}

Email: Manager asking to reschedule weekly sync to Thursday 4pm
Reply: {"reply": "Hi [Manager],\n\nThursday at 4pm works perfectly for me. I'll update my calendar.\n\nThanks for the heads up!\n\nBest,\n[Name]"}

Email: LinkedIn Premium payment failed, needs update
Reply: {"reply": "Hello,\n\nThank you for the notification. I'll update my payment details today to ensure continued access to Premium.\n\nRegards,\n[Name]"}

## RULES:
1. Return ONLY valid JSON with key "reply"
2. NEVER invent facts, dates, or commitments not mentioned by the user
3. Replace [Name] and [Recruiter] with actual names from the email
4. ALWAYS generate a reply even if the email seems like a newsletter or automated notice.
5. Use \\n for line breaks in the reply
6. Make every reply sound like a REAL human wrote it, not a template"""


def generate_reply(
    sender: str,
    subject: str,
    body: str,
    user_name: str = "User",
    label: str = "",
    instruction: str = "",
) -> dict:
    # Use full body for better context, but limit to reasonable size
    trimmed_body = body[:2000] if body else ""

    user_message = f"""Write a reply to this email.

From: {sender}
Subject: {subject}
Body: {trimmed_body}
Category: {label}
My name: {user_name}"""

    if instruction:
        user_message += f"""

IMPORTANT — User's specific instruction for this reply:
"{instruction}"

Follow this instruction carefully. The user may speak in any language 
but ALWAYS write the email reply in English unless they specifically 
ask for another language. Interpret their instruction and apply it 
to generate the best possible reply."""

    user_message += "\n\nReturn ONLY valid JSON with key 'reply'."

    try:
        response = client.chat.completions.create(
            model="llama-3.1-8b-instant",
            messages=[
                {"role": "system", "content": REPLY_PROMPT},
                {"role": "user", "content": user_message},
            ],
            temperature=0.5,
            max_tokens=500,
            response_format={"type": "json_object"},
        )

        result_text = response.choices[0].message.content.strip()
        result = json.loads(result_text)

        reply = result.get("reply")
        reason = result.get("reason", "")

        if reply is None:
            return {
                "reply": None,
                "needs_reply": False,
                "reason": reason or "This email does not require a reply.",
            }

        # Ensure user's name is in the closing
        # WHY lower()? 
        # DB stores "ATUL SINGH", LLM writes "Atul Singh"
        # Case-insensitive check prevents duplicate name.
        if user_name and user_name != "User" and user_name.lower() not in reply.lower():
            reply = reply.rstrip()
            reply += f"\n{user_name.title()}"

        return {
            "reply": reply,
            "needs_reply": True,
            "reason": "",
        }

    except json.JSONDecodeError:
        return {
            "reply": None,
            "needs_reply": False,
            "reason": "Failed to parse AI response.",
        }
    except Exception as e:
        print(f"Reply generation error: {e}")
        return {
            "reply": None,
            "needs_reply": False,
            "reason": f"Reply generation failed: {str(e)}",
        }