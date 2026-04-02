import json
import httpx
from groq import Groq
from app.core.config import settings

client = Groq(api_key=settings.GROQ_API_KEY)

# WHY keep default labels?
# These are SUGGESTIONS, not restrictions.
# LLM can use these OR create its own.
# Defaults help with consistency for common email types.
DEFAULT_LABELS = [
    # Interview & Job specific (granular)
    "Interview Schedule",
    "HR Communication",
    "Recruiter Outreach",
    "Job Application",
    "Job Rejection",
    "Job Offer",
    "Assessment",
    "Job Search",
    # General
    "Meeting",
    "Urgent",
    "Finance",
    "Newsletter",
    "OTP",
    "Networking",
    "GitHub",
    "Personal",
    "Marketing",
    "Support",
    "Delivery",
    "Spam",
]

CLASSIFICATION_PROMPT = """You are an intelligent email classifier. Your job is to analyze an email and assign the most accurate, specific label possible.

## HOW TO CHOOSE A LABEL:

STEP 1: Read the email carefully — understand the intent, sender, and context.

STEP 2: Check if it fits one of these COMMON labels:
  
  INTERVIEW & JOB SPECIFIC (be granular here — users are in interview prep):
  - Interview Schedule: Interview invites, round scheduling, time confirmations
  - HR Communication: HR follow-ups, salary discussions, offer letters, onboarding
  - Recruiter Outreach: Cold recruiter messages, LinkedIn recruiter InMails
  - Job Application: Application confirmations, application status updates
  - Job Rejection: Rejection emails, "we decided to move forward with others"
  - Job Offer: Offer letters, compensation details, joining date
  - Assessment: Online tests, coding challenges, take-home assignments
  - Job Search: Job alerts from Indeed, LinkedIn, Naukri, etc.
  
  GENERAL:
  - Meeting, Urgent, Finance, Newsletter, OTP, Networking, 
    GitHub, Personal, Marketing, Support, Delivery, Spam

STEP 3: If the email fits a common label well → use it.

STEP 4: If the email does NOT fit any common label well → CREATE a new label.
  - Make it short (1-2 words), clear, and specific
  - Use Title Case
  - AVOID generic words like "Search", "Request", "Query"
  - Examples of good custom labels:
    "Roommate", "PG Sharing", "Flatmate", "Accommodation"
    "Client Meeting", "Team Sync", "Project Update"
    "Invoice", "Contract", "Legal Document"
    "Event Booking", "Travel Plan", "Delivery"
  - BAD examples (avoid):
    "Roommate Search" → Use "Roommate" instead
    "Job Request" → Use "Job Application" instead
    "Meeting Query" → Use "Meeting" instead

## PRIORITY RULES:
- High: Needs action within 24 hours
    → Interview schedules, offer letters, assessments with deadlines
    → HR requesting documents, urgent bills, deadlines
- Medium: Important but not time-critical
    → Recruiter outreach, meetings, networking, application updates
- Low: Informational, no action needed
    → Job alerts, newsletters, marketing, OTP, rejections, notifications

## EXAMPLES:

Email: From recruiter@google.com | Subject: Google SDE-2 Interview — Round 2 Schedule
→ {"label": "Interview Schedule", "priority": "High", "confidence": 0.97, "summary": "Google recruiter wants to schedule Round 2 interview for SDE-2 position."}

Email: From hr@amazon.com | Subject: Your compensation details and offer letter
→ {"label": "Job Offer", "priority": "High", "confidence": 0.96, "summary": "Amazon HR sent offer letter with compensation details."}

Email: From no-reply@hackerrank.com | Subject: Complete your coding assessment within 48 hours
→ {"label": "Assessment", "priority": "High", "confidence": 0.95, "summary": "HackerRank coding assessment due within 48 hours for job application."}

Email: From talent@microsoft.com | Subject: Exciting opportunity at Microsoft — SDE role
→ {"label": "Recruiter Outreach", "priority": "Medium", "confidence": 0.93, "summary": "Microsoft recruiter reached out about an SDE role opportunity."}

Email: From hiring@startup.com | Subject: Thank you for your interest — we have decided to move forward with other candidates
→ {"label": "Job Rejection", "priority": "Low", "confidence": 0.94, "summary": "Application rejected — company moving forward with other candidates."}

Email: From hr@tcs.com | Subject: Regarding your onboarding documents
→ {"label": "HR Communication", "priority": "High", "confidence": 0.92, "summary": "TCS HR requesting onboarding documents to be submitted."}

Email: From noreply@naukri.com | Subject: 20 new jobs matching your profile
→ {"label": "Job Search", "priority": "Low", "confidence": 0.96, "summary": "Naukri found 20 new job matches based on your profile."}

Email: From noreply@github.com | Subject: [repo] New pull request #42
→ {"label": "GitHub", "priority": "Medium", "confidence": 0.98, "summary": "New pull request opened on your repository."}

Email: From ceo@startup.com | Subject: Q2 Product Roadmap Review
→ {"label": "Product Roadmap", "priority": "High", "confidence": 0.91, "summary": "CEO shared Q2 product roadmap for team review and feedback."}

Email: From booking@makemytrip.com | Subject: Flight booking confirmed - BOM to DEL
→ {"label": "Travel Booking", "priority": "Medium", "confidence": 0.95, "summary": "MakeMyTrip confirmed flight booking from Mumbai to Delhi."}

## RULES:
1. Return ONLY valid JSON. No extra text.
2. Choose exactly ONE label — either from common labels or create your own.
3. Confidence: 0.0 to 1.0 (how sure you are about the label).
4. Summary: 1-2 sentences, simple English.
5. PREFER specific labels over generic ones:
   "Travel Booking" is better than "Personal"
   "Product Launch" is better than "Marketing"
   "Client Feedback" is better than "Support"
6. If truly unsure, use "Uncategorized" with low confidence."""


def classify_email(sender: str, subject: str, body: str, existing_labels: list = None) -> dict:
    """
    WHY dynamic labels?
    Fixed labels force emails into boxes they don't fit.
    Dynamic labels let AI create contextual categories.
    "Product Launch Q2" is more useful than "Marketing".
    """
    trimmed_body = body[:500] if body else ""
    
    existing_labels_str = ", ".join(existing_labels) if existing_labels else "None"

    user_message = f"""Classify this email:

From: {sender}
Subject: {subject}
Body: {trimmed_body}

## YOUR EXISTING LABELS (Strongly Prefer These):
[{existing_labels_str}]

IMPORTANT RULES: 
1. If this email matches one of the EXISTING LABELS above semantically (even if slightly different wording), you MUST USE THE EXACT EXISTING LABEL. Do not create duplicates like 'Job Inquiry' if 'Job Search' exists.
2. Only invent a brand new label if the email clearly does NOT fit any existing label.

Return ONLY valid JSON with keys: label, priority, confidence, summary"""

    try:
        response = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[
                {"role": "system", "content": CLASSIFICATION_PROMPT},
                {"role": "user", "content": user_message},
            ],
            temperature=0.1,
            max_tokens=200,
            response_format={"type": "json_object"},
        )

        result_text = response.choices[0].message.content.strip()
        result = json.loads(result_text)

        label = result.get("label", "Uncategorized")

        # WHY sanitize label?
        # LLM might return weird characters or very long labels.
        # Clean it up for Gmail label creation.
        label = sanitize_label(label)

        return {
            "label": label,
            "priority": result.get("priority", "Medium"),
            "confidence": float(result.get("confidence", 0.5)),
            "summary": result.get("summary", "No summary available."),
            "is_custom_label": label not in DEFAULT_LABELS,
        }

    except json.JSONDecodeError:
        return {
            "label": "Uncategorized",
            "priority": "Medium",
            "confidence": 0.0,
            "summary": "Classification failed — could not parse AI response.",
            "is_custom_label": False,
        }

    except Exception as e:
        print(f"Classification error: {e}")
        return {
            "label": "Uncategorized",
            "priority": "Medium",
            "confidence": 0.0,
            "summary": f"Classification failed: {str(e)}",
            "is_custom_label": False,
        }


def sanitize_label(label: str) -> str:
    """
    WHY sanitize?
    LLM might return labels like:
      - "marketing/promotions" → slashes break Gmail
      - "This is a very long label name that..." → too long
      - "  Newsletter  " → extra spaces
      - "" → empty
    
    Clean it up to be Gmail-safe.
    """
    if not label or not label.strip():
        return "Uncategorized"

    # Remove characters Gmail doesn't allow in labels
    label = label.strip()
    label = label.replace("/", " - ")
    label = label.replace("\\", " - ")

    # WHY title case?
    # Consistent look: "Product Launch" not "product launch" or "PRODUCT LAUNCH"
    label = label.title()

    # WHY limit to 50 chars?
    # Gmail labels have length limits. Keep it readable.
    if len(label) > 50:
        label = label[:50].rstrip()

    return label