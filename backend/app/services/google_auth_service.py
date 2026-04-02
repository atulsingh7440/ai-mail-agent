from google_auth_oauthlib.flow import Flow
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from app.core.config import settings

# WHY these scopes?
# These must MATCH what we configured in Google Cloud Console.
# If they don't match → Google rejects the request.
SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.modify",
    "https://www.googleapis.com/auth/gmail.labels",
    "https://www.googleapis.com/auth/userinfo.email",
    "https://www.googleapis.com/auth/userinfo.profile",
    "openid",  # Required for getting user info
]


def get_google_auth_url():
    """
    WHY: Generates the Google login URL.
    When user clicks "Login with Google" in extension,
    we redirect them to this URL.
    """
    flow = Flow.from_client_config(
        client_config={
            "web": {
                "client_id": settings.GOOGLE_CLIENT_ID,
                "client_secret": settings.GOOGLE_CLIENT_SECRET,
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
                "redirect_uris": [settings.GOOGLE_REDIRECT_URI],
            }
        },
        scopes=SCOPES,
    )
    flow.redirect_uri = settings.GOOGLE_REDIRECT_URI

    # WHY access_type="offline"?
    # This gives us a REFRESH token. Without it, we only get
    # an access token that expires in 60 minutes.
    # With refresh token → we can get new access tokens forever
    # → server works 24/7 without user re-logging in.
    
    # WHY prompt="consent"?
    # Forces Google to show the permission screen every time.
    # Without this, Google might skip it and NOT give us
    # the refresh token on re-login.
    authorization_url, state = flow.authorization_url(
        access_type="offline",
        include_granted_scopes="true",
        prompt="consent",
    )

    return authorization_url, state


def exchange_code_for_tokens(authorization_code: str):
    """
    WHY: After user signs in, Google redirects back with a CODE.
    This function exchanges that code for actual tokens.
    Code is single-use and expires in minutes.
    Tokens are what we actually use to call Gmail API.
    """
    flow = Flow.from_client_config(
        client_config={
            "web": {
                "client_id": settings.GOOGLE_CLIENT_ID,
                "client_secret": settings.GOOGLE_CLIENT_SECRET,
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
                "redirect_uris": [settings.GOOGLE_REDIRECT_URI],
            }
        },
        scopes=SCOPES,
    )
    flow.redirect_uri = settings.GOOGLE_REDIRECT_URI

    # Exchange the authorization code for tokens
    flow.fetch_token(code=authorization_code)
    credentials = flow.credentials

    return {
        "access_token": credentials.token,
        "refresh_token": credentials.refresh_token,
        "token_expiry": credentials.expiry.isoformat() if credentials.expiry else None,
    }


def refresh_access_token(refresh_token: str):
    """
    WHY: Access tokens expire every 60 minutes.
    Our server runs 24/7 → it MUST refresh tokens automatically.
    This function uses the refresh token to get a new access token.
    Refresh tokens don't expire (unless user revokes access).
    """
    credentials = Credentials(
        token=None,
        refresh_token=refresh_token,
        client_id=settings.GOOGLE_CLIENT_ID,
        client_secret=settings.GOOGLE_CLIENT_SECRET,
        token_uri="https://oauth2.googleapis.com/token",
    )

    # WHY Request()?
    # Google's library needs an HTTP client to make the refresh call.
    credentials.refresh(Request())

    return {
        "access_token": credentials.token,
        "token_expiry": credentials.expiry.isoformat() if credentials.expiry else None,
    }


def get_user_info(access_token: str):
    """
    WHY: After login, we need the user's email and name
    to create/find their account in our database.
    Google's userinfo endpoint returns this.
    """
    import httpx

    response = httpx.get(
        "https://www.googleapis.com/oauth2/v2/userinfo",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    response.raise_for_status()
    return response.json()  # {"email": "...", "name": "...", "picture": "..."}