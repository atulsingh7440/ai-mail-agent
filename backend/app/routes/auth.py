import json
from fastapi import APIRouter, Depends, HTTPException, Form
from fastapi.responses import HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.db.database import get_db
from app.models.user import User
from app.services.google_auth_service import (
    get_google_auth_url,
    exchange_code_for_tokens,
    get_user_info,
    refresh_access_token,
)

# WHY APIRouter?
# Keeps auth routes separate from email routes, label routes, etc.
# Clean code organization. Each file handles one feature.
router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.get("/google/login")
async def google_login():
    """
    WHY this endpoint?
    Extension calls this → gets a Google login URL → 
    opens it in a new tab → user signs in with Google.
    """
    authorization_url, state = get_google_auth_url()
    return {"authorization_url": authorization_url, "state": state}


@router.get("/google/callback")
async def google_callback(code: str, db: AsyncSession = Depends(get_db)):
    """
    WHY this endpoint?
    After user signs in, Google redirects here with a CODE.
    We:
    1. Exchange code for tokens
    2. Get user's email and name
    3. Create or update user in database
    4. Return JSON user data (for extension) and HTML page (for browser)
    """
    try:
        # Step 1: Exchange code for tokens
        tokens = exchange_code_for_tokens(code)

        # Step 2: Get user info (email, name)
        user_info = get_user_info(tokens["access_token"])
        email = user_info.get("email")
        name = user_info.get("name", "")

        if not email:
            raise HTTPException(status_code=400, detail="Could not get email from Google")

        # Step 3: Check if user already exists
        result = await db.execute(select(User).where(User.email == email))
        user = result.scalar_one_or_none()

        if user:
            # WHY update tokens?
            # User might re-login. New tokens replace old ones.
            # Old access token is expired anyway.
            user.google_access_token = tokens["access_token"]
            if tokens.get("refresh_token"):
                # WHY this check?
                # Google only sends refresh_token on FIRST login
                # or when prompt="consent". If it's None, keep the old one.
                user.google_refresh_token = tokens["refresh_token"]
            user.name = name
            user.is_active = True
        else:
            # Create new user
            user = User(
                email=email,
                name=name,
                google_access_token=tokens["access_token"],
                google_refresh_token=tokens.get("refresh_token"),
                is_active=True,
            )
            db.add(user)

        await db.commit()
        await db.refresh(user)

        # Step 4: Return user data as JSON embedded in HTML page
        user_data = {
            "id": user.id,
            "email": user.email,
            "name": user.name,
        }
        
        # Return HTML page with embedded JSON for browser display
        html_content = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <title>Authentication Successful</title>
            <style>
                body {{
                    font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
                    display: flex;
                    justify-content: center;
                    align-items: center;
                    min-height: 100vh;
                    margin: 0;
                    background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
                    color: white;
                }}
                .container {{
                    text-align: center;
                    padding: 40px;
                    background: rgba(255, 255, 255, 0.1);
                    border-radius: 20px;
                    backdrop-filter: blur(10px);
                    box-shadow: 0 8px 32px rgba(0, 0, 0, 0.1);
                    max-width: 400px;
                }}
                .success-icon {{
                    font-size: 64px;
                    margin-bottom: 20px;
                }}
                h1 {{
                    margin: 0 0 10px 0;
                    font-size: 28px;
                    font-weight: 600;
                }}
                p {{
                    margin: 0 0 20px 0;
                    opacity: 0.9;
                    font-size: 16px;
                }}
                .user-info {{
                    background: rgba(255, 255, 255, 0.2);
                    padding: 15px;
                    border-radius: 10px;
                    margin: 20px 0;
                    font-size: 14px;
                }}
                .close-info {{
                    font-size: 12px;
                    opacity: 0.7;
                    margin-top: 20px;
                }}
                .hidden-json {{
                    display: none;
                }}
            </style>
        </head>
        <body>
            <div class="container">
                <div class="success-icon">✅</div>
                <h1>Authentication Successful!</h1>
                <p>Welcome to Gmail.AI</p>
                <div class="user-info">
                    <strong>{user.name or 'User'}</strong><br>
                    {user.email}
                </div>
                <p class="close-info">You can close this tab and return to the extension.</p>
                
                <!-- Hidden JSON for extension to extract -->
                <pre id="user-data" class="hidden-json">{json.dumps(user_data)}</pre>
            </div>
            
            <script>
                // Auto-close after 3 seconds
                setTimeout(() => {{
                    window.close();
                }}, 3000);
            </script>
        </body>
        </html>
        """
        
        return HTMLResponse(content=html_content)

    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Authentication failed: {str(e)}")


@router.post("/google/callback")
async def google_callback_post(code: str = Form(...), db: AsyncSession = Depends(get_db)):
    """
    WHY this endpoint?
    Extension calls this directly with auth code to get user data as JSON.
    Bypasses the HTML page approach.
    """
    try:
        # Step 1: Exchange code for tokens
        tokens = exchange_code_for_tokens(code)

        # Step 2: Get user info (email, name)
        user_info = get_user_info(tokens["access_token"])
        email = user_info.get("email")
        name = user_info.get("name", "")

        if not email:
            raise HTTPException(status_code=400, detail="Could not get email from Google")

        # Step 3: Check if user already exists
        result = await db.execute(select(User).where(User.email == email))
        user = result.scalar_one_or_none()

        if user:
            # WHY update tokens?
            # User might re-login. New tokens replace old ones.
            # Old access token is expired anyway.
            user.google_access_token = tokens["access_token"]
            if tokens.get("refresh_token"):
                # WHY this check?
                # Google only sends refresh_token on FIRST login
                # or when prompt="consent". If it's None, keep the old one.
                user.google_refresh_token = tokens["refresh_token"]
            user.name = name
            user.is_active = True
        else:
            # Create new user
            user = User(
                email=email,
                name=name,
                google_access_token=tokens["access_token"],
                google_refresh_token=tokens.get("refresh_token"),
                is_active=True,
            )
            db.add(user)

        await db.commit()
        await db.refresh(user)

        # Step 4: Return user data as JSON
        user_data = {
            "id": user.id,
            "email": user.email,
            "name": user.name,
        }
        
        return user_data

    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Authentication failed: {str(e)}")


@router.post("/google/refresh")
async def refresh_token(user_id: int, db: AsyncSession = Depends(get_db)):
    """
    WHY this endpoint?
    Access tokens expire every 60 minutes.
    Extension or background task calls this to get a fresh token.
    Uses the stored refresh token → gets new access token → updates DB.
    """
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()

    if not user or not user.google_refresh_token:
        raise HTTPException(status_code=404, detail="User not found or no refresh token")

    try:
        new_tokens = refresh_access_token(user.google_refresh_token)
        user.google_access_token = new_tokens["access_token"]
        await db.commit()

        return {"message": "Token refreshed", "access_token": new_tokens["access_token"]}

    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Token refresh failed: {str(e)}")