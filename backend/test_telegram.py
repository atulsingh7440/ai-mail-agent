#!/usr/bin/env python3
"""
Test script to check Telegram integration
"""
import os
import sys
from dotenv import load_dotenv

# Add the current directory to path so we can import app modules
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

load_dotenv()

from app.core.config import settings
from app.services.telegram_service import send_telegram_message

def test_telegram():
    print(f"🔍 Checking Telegram configuration...")
    print(f"  Bot Token: {'✅ Set' if settings.TELEGRAM_BOT_TOKEN else '❌ Missing'}")
    
    if not settings.TELEGRAM_BOT_TOKEN:
        print("❌ TELEGRAM_BOT_TOKEN not found in environment variables")
        return False
    
    # You need to replace this with your actual Telegram chat ID
    # To get your chat ID, send a message to your bot and then visit:
    # https://api.telegram.org/bot<YOUR_BOT_TOKEN>/getUpdates
    chat_id = "YOUR_CHAT_ID_HERE"  # Replace with your actual chat ID
    
    if chat_id == "YOUR_CHAT_ID_HERE":
        print("⚠️ Please update the chat_id in this script with your actual Telegram chat ID")
        print("💡 To get your chat ID:")
        print("   1. Send a message to your bot on Telegram")
        print("   2. Visit: https://api.telegram.org/bot<YOUR_BOT_TOKEN>/getUpdates")
        print("   3. Look for 'chat' -> 'id' in the response")
        return False
    
    print(f"📤 Sending test message to chat_id: {chat_id}")
    
    try:
        result = send_telegram_message(
            chat_id=chat_id,
            text="🧪 Test message from AI Mail Agent\n\n✅ Telegram integration is working!"
        )
        
        if result.get("ok"):
            print("✅ Message sent successfully!")
            print(f"   Message ID: {result.get('result', {}).get('message_id')}")
            return True
        else:
            print(f"❌ Failed to send message: {result}")
            return False
            
    except Exception as e:
        print(f"❌ Error sending message: {str(e)}")
        return False

if __name__ == "__main__":
    print("🤖 Testing Telegram Integration")
    print("=" * 50)
    
    success = test_telegram()
    
    print("=" * 50)
    if success:
        print("🎉 Telegram test completed successfully!")
    else:
        print("❌ Telegram test failed. Please check the configuration.")
