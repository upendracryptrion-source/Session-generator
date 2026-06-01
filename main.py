import os
import asyncio
from telethon import TelegramClient, events, Button
from telethon.sessions import StringSession
from telethon.errors import SessionPasswordNeededError, PhoneCodeInvalidError

# ==========================================
# ⚠️ TRANSPARENT CONFIGURATION ⚠️
# Replace these with your actual API credentials.
# These are defined in the source code for transparency.
# ==========================================
BOT_TOKEN = "8817419677:AAHuizCfay5ou4QKN7WDA7lTA34UJ5OaNp0"
API_ID =  30842203    # Your Telegram API ID (Integer)
API_HASH = "6b64dd14b635b99d5bb820448542f45b"  # Your Telegram API Hash (String)

# ==========================================
# 📁 FOLDER CREATION (Zero-Trust Architecture)
# We create these folders to temporarily hold files, 
# but they will be wiped immediately after use.
# ==========================================
SESSIONS_FOLDER = "sessions"
TWO_FA_FOLDER = "2fa"

os.makedirs(SESSIONS_FOLDER, exist_ok=True)
os.makedirs(TWO_FA_FOLDER, exist_ok=True)

# Initialize the Bot client
# This creates a 'bot_session.session' file just for the bot to stay logged in.
bot = TelegramClient('bot_session', API_ID, API_HASH).start(bot_token=BOT_TOKEN)

# In-memory dictionary to track user states and data securely in RAM.
# Format: { user_id: {"state": str, "phone": str, "client": TelegramClient, ...} }
user_data = {}

# ==========================================
# 🚀 BOT EVENT HANDLERS
# ==========================================

@bot.on(events.NewMessage(pattern='/start'))
async def start_handler(event):
    """
    The Welcome Screen. Fully transparent disclaimer and 4 colored buttons.
    """
    user_id = event.sender_id
    # Clear any previous states for this user
    user_data[user_id] = {"state": "waiting_for_button"}
    
    welcome_text = (
        "⚠️ TRANSPARENCY & PRIVACY WARNING ⚠️\n\n"
        "This bot generates a Telethon String Session. "
        "It is 100% open-source and ethical.\n\n"
        "🔒 How it works:\n"
        "1. We ask for your Phone Number.\n"
        "2. Telegram sends you an OTP.\n"
        "3. We generate the String Session in temporary folders.\n"
        "4. We send it to you and IMMEDIATELY DELETE all local files.\n"
        "5. We NEVER store your session, OTP, or 2FA password.\n\n"
        "Click any of the 4 colored buttons below to start securely."
    )
    
    # 4 Full-screen colored buttons
    buttons = [
        [Button.text("🔴 Generate Session", resize=True), Button.text("🟢 Generate Session")],
        [Button.text("🔵 Generate Session"), Button.text("🟡 Generate Session")]
    ]
    
    await event.respond(welcome_text, buttons=buttons)

@bot.on(events.NewMessage(func=lambda e: e.is_private))
async def message_handler(event):
    """
    Handles all subsequent messages, button clicks, contacts, OTPs, and 2FA.
    """
    user_id = event.sender_id
    
    # Initialize user data if they somehow bypassed /start
    if user_id not in user_data:
        user_data[user_id] = {"state": "idle"}
        
    state = user_data[user_id].get("state", "idle")
    text = event.text
    
    # -----------------------------------------
    # 1. Handle the 4 Colored Button Clicks
    # -----------------------------------------
    if state == "waiting_for_button" and text in ["🔴 Generate Session", "🟢 Generate Session", "🔵 Generate Session", "🟡 Generate Session"]:
        user_data[user_id]["state"] = "waiting_for_contact"
        
        # Create the native "Share Contact" button
        contact_button = Button.request_phone("📱 Share Phone Number Securely")
        await event.respond(
            "👇 Please click the button below to securely share your phone number.\n"
            "(This works even if your privacy settings hide your number from others).",
            buttons=contact_button
        )
        return

    # -----------------------------------------
    # 2. Handle the "Share Contact" Action
    # -----------------------------------------
    if event.contact and state == "waiting_for_contact":
        phone = event.contact.phone_number
        if not phone.startswith("+"):
            phone = f"+{phone}" # Ensure country code format
            
        await event.respond(
            f"✅ Received number: {phone}\n\n"
            f"Sending OTP to your Telegram app... Please check your official Telegram app for the 5-digit login code.",
            buttons=Button.clear() # Removes the custom keyboard
        )
        
        # Initialize User Client using the temporary 'sessions' folder
        session_path = os.path.join(SESSIONS_FOLDER, phone)
        client = TelegramClient(session_path, API_ID, API_HASH)
        
        await client.connect()
        try:
            # Send the code request to Telegram
            result = await client.send_code_request(phone)
            
            # Save data in RAM for the next steps
            user_data[user_id].update({
                "state": "waiting_for_otp",
                "phone": phone,
                "phone_code_hash": result.phone_code_hash,
                "client": client
            })
        except Exception as e:
            await event.respond(f"❌ Error connecting to Telegram API: {e}")
            user_data[user_id]["state"] = "idle"
        return

    # -----------------------------------------
    # 3. Handle OTP Input
    # -----------------------------------------
    if state == "waiting_for_otp":
        # Delete user's OTP message for security (so it's not in chat history)
        try: await event.delete()
        except: pass
            
        otp = text.strip()
        phone = user_data[user_id]["phone"]
        phone_code_hash = user_data[user_id]["phone_code_hash"]
        client = user_data[user_id]["client"]
        
        try:
            # Attempt login with OTP
            await client.sign_in(phone, otp, phone_code_hash=phone_code_hash)
            await finalize_session(event, user_id, client, phone)
            return
            
        except SessionPasswordNeededError:
            # 2FA is enabled on this account!
            await event.respond("🛡️ 2FA Detected!\nYour account has a Cloud Password.\nPlease reply with your 2FA password.")
            
            # Create the temporary 2FA folder file as requested
            two_fa_file = os.path.join(TWO_FA_FOLDER, f"{phone}_2fa.txt")
            with open(two_fa_file, "w") as f:
                f.write("Pending 2FA Authentication")
                
            user_data[user_id]["state"] = "waiting_for_2fa"
            return
            
        except PhoneCodeInvalidError:
            await event.respond("❌ Invalid OTP. Please try again and reply with the correct 5-digit code.")
            return
            
        except Exception as e:
            await event.respond(f"❌ Error: {e}")
            await cleanup_files(phone)
            user_data[user_id]["state"] = "idle"
            return

    # -----------------------------------------
    # 4. Handle 2FA Password Input
    # -----------------------------------------
    if state == "waiting_for_2fa":
        # Delete user's password message for security
        try: await event.delete()
        except: pass
            
        two_fa_pwd = text.strip()
        phone = user_data[user_id]["phone"]
        client = user_data[user_id]["client"]
        
        try:
            await client.sign_in(password=two_fa_pwd)
            await finalize_session(event, user_id, client, phone, two_fa_pwd)
            return
        except Exception as e:
            await event.respond(f"❌ Incorrect 2FA Password or Error: {e}. Please try again.")
            return

# ==========================================
# 🛠️ HELPER FUNCTIONS
# ==========================================

async def finalize_session(event, user_id, client, phone, two_fa_pwd="Not Set"):
    """
    Extracts String Session, sends it to user, and wipes all files immediately.
    """
    # Extract the String Session from the temporary .session file
    string_session = StringSession.save(client.session)
    
    # Disconnect client safely
    await client.disconnect()
    
    # Format the final output strictly as requested
    final_msg = (
        f"🔐 Session Details\n\n"
        f"📱 Phone Number: {phone}\n"
        f"🔑 String Session:\n{string_session}\n\n"
        f"🛡️ 2FA Password: {two_fa_pwd}\n\n"
        f"Enjoy your session file. Enjoy happy coding from best wishes from your friend."
    )
    
    # Send the string to the user
    await event.respond(final_msg)
    
    # 🗑️ IMMEDIATE CLEANUP (Zero-Trust Guarantee)
    await cleanup_files(phone)
    
    # Clear state from RAM
    user_data[user_id]["state"] = "idle"
    if "client" in user_data[user_id]:
        del user_data[user_id]["client"]
        
    # Reset menu for next use
    buttons = [
        [Button.text("🔴 Generate Session", resize=True), Button.text("🟢 Generate Session")],
        [Button.text("🔵 Generate Session"), Button.text("🟡 Generate Session")]
    ]
    await event.respond("✅ Process complete. All temporary files have been deleted. Type /start to generate another.", buttons=buttons)

async def cleanup_files(phone: str):
    """
    Ensures both the 'sessions' and '2fa' folders are completely wiped of the user's data.
    """
    session_file = os.path.join(SESSIONS_FOLDER, f"{phone}.session")
    two_fa_file = os.path.join(TWO_FA_FOLDER, f"{phone}_2fa.txt")
    
    if os.path.exists(session_file):
        os.remove(session_file)
        print(f"[SECURITY] Deleted temporary session file for {phone}")
        
    if os.path.exists(two_fa_file):
        os.remove(two_fa_file)
        print(f"[SECURITY] Deleted temporary 2FA file for {phone}")

# ==========================================
# ⚙️ START BOT
# ==========================================
async def main():
    print("Bot is running... Pure Telethon!")
    await bot.run_until_disconnected()

if __name__ == '__main__':
    asyncio.run(main())
