import sys
import os
from datetime import datetime, timedelta
from pywebview_message_automation import get_db_path, get_photos_dir, load_config

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

# APP_NAME = "AutoMessage_vaidik"

# def get_app_dir(sub: str = "") -> str:
#     r"""
#     Returns path to your app's WRITABLE folder in AppData\Local.
#     Creates the folder (and any subfolder) if it does not exist.
    
#     Why: AppData\Local is always writable by the current user,
#     even without admin rights. It's the correct Windows location
#     for per-user app data that persists across sessions.
    
#     Use for: live database, user photos, saved config, logs.
    
#     Examples:
#         get_app_dir()              → C:\Users\Vaidi\AppData\Local\YourAppName\
#         get_app_dir("data")        → C:\Users\Vaidi\AppData\Local\YourAppName\data\
#         get_app_dir("photos")      → C:\Users\Vaidi\AppData\Local\YourAppName\photos\
#         get_app_dir("tools")       → C:\Users\Vaidi\AppData\Local\YourAppName\tools\
#     """
#     base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
#     path = os.path.join(base, APP_NAME)
#     if sub:
#         path = os.path.join(path, sub)
#     os.makedirs(path, exist_ok=True)  # creates all folders in the path, no error if exists
#     return path

# def get_db_path() -> str:
#     return os.path.join(get_app_dir("data"), "data.db")
DB_PATH = get_db_path()          # path to your sqlite database file
TIME_WINDOW_HOURS = 3                # how many hours before/after scheduled time to consider
DEFAULT_CAPTION = ""                 # hardcoded default caption passed to send_folders_album()

# ---------------------------------------------------------------------------
# Imports
# ---------------------------------------------------------------------------

# db_helpers.py must be in the same directory as this file
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from db_setup import get_all_messages, get_schedule_times_for_message

# run_bot.py must be in the same directory as this file
# from run_bot import send_folders_album
import json
import os
import time
# from pywebview_message_automation import load_config as load_shared_config

# --- FORCE DISABLE SSL VERIFICATION GLOBALLY ---
import ssl
import requests
from requests.packages.urllib3.exceptions import InsecureRequestWarning

# 1. Suppress the annoying "InsecureRequestWarning" warnings in your console
requests.packages.urllib3.disable_warnings(InsecureRequestWarning)

# 2. Force the requests library to globally default to verify=False
old_merge_environment_settings = requests.Session.merge_environment_settings

def patched_merge_environment_settings(self, url, proxies, stream, verify, cert):
    settings = old_merge_environment_settings(self, url, proxies, stream, verify, cert)
    settings['verify'] = False
    return settings

requests.Session.merge_environment_settings = patched_merge_environment_settings

# 3. Standard Python SSL bypass
ssl._create_default_https_context = ssl._create_unverified_context
# ----------------------------------------------

import telebot
from telebot import apihelper
from telebot.types import InputMediaPhoto, InputMediaVideo

# Explicitly tell telebot's helper to skip it too
apihelper.proxy_arguments = {'verify': False}

APP_NAME = "AutoMessage_vaidik"

def get_app_dir(sub: str = "") -> str:
    r"""
    Returns path to your app's WRITABLE folder in AppData\Local.
    Creates the folder (and any subfolder) if it does not exist.
    
    Why: AppData\Local is always writable by the current user,
    even without admin rights. It's the correct Windows location
    for per-user app data that persists across sessions.
    
    Use for: live database, user photos, saved config, logs.
    
    Examples:
        get_app_dir()              → C:\Users\Vaidi\AppData\Local\YourAppName\
        get_app_dir("data")        → C:\Users\Vaidi\AppData\Local\YourAppName\data\
        get_app_dir("photos")      → C:\Users\Vaidi\AppData\Local\YourAppName\photos\
        get_app_dir("tools")       → C:\Users\Vaidi\AppData\Local\YourAppName\tools\
    """
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    path = os.path.join(base, APP_NAME)
    if sub:
        path = os.path.join(path, sub)
    os.makedirs(path, exist_ok=True)  # creates all folders in the path, no error if exists
    return path

def load_config() -> dict:
    config_path = os.path.join(get_app_dir(), "config.json")
    with open(config_path, "r") as f:
        return json.load(f)
    
# def load_config():
#     config = load_shared_config()
#     if not isinstance(config, dict):
#         return None
#     return config

def process_and_send_folder(bot, channel_id, folder_path, folder_name, caption_override=None):
    print(f"\n📁 Processing subfolder: [{folder_name}]")
    
    # 1. Read caption specific to this folder (or use override)
    caption_text = ""
    if caption_override is not None:
        caption_text = caption_override
    else:
        caption_path = os.path.join(folder_path, 'caption.txt')
        if os.path.exists(caption_path):
            with open(caption_path, 'r', encoding='utf-8') as f:
                caption_text = f.read()
    
    
    # 2. Collect media extensions within this folder
    valid_extensions = ('.jpg', '.jpeg', '.png', '.webp', '.mp4', '.mov')
    media_files = [f for f in os.listdir(folder_path) if f.lower().endswith(valid_extensions)]
    media_files.sort()
    
    if not media_files:
        print(f"⚠️ Skipping [{folder_name}]: No supported media assets found inside.")
        return

    print(f"📦 Found {len(media_files)} media files inside [{folder_name}]. Preparing album group...")
    
    # 3. Create file streams
    media_group = []
    opened_files = []
    
    try:
        for index, file_name in enumerate(media_files):
            file_path = os.path.join(folder_path, file_name)
            
            # Open binary read stream
            f_stream = open(file_path, 'rb')
            opened_files.append(f_stream)
            
            if file_name.lower().endswith(('.mp4', '.mov')):
                media_item = InputMediaVideo(f_stream)
            else:
                media_item = InputMediaPhoto(f_stream)
                
            # Apply the unified caption exclusively to the first array index element
            if index == 0 and caption_text:
                media_item.caption = caption_text
                media_item.parse_mode = 'Markdown'
                
            media_group.append(media_item)
            
            # Telegram protection cap check
            if len(media_group) == 10:
                print("⚠️ Album reached Telegram's 10-file maximum limit. Excess files skipped.")
                break

        # 4. Fire API push with dedicated timeout parameters active
        print(f"🚀 Launching transmission block for [{folder_name}]...")
        bot.send_media_group(channel_id, media_group)
        print(f"✅ Success! Album from folder [{folder_name}] posted perfectly.")
        
    except Exception as e:
        print(f"❌ Failed to transmit folder [{folder_name}]. API Error details: {e}")
        
    finally:
        # Secure cleanup to close open local directory handlers immediately 
        for stream in opened_files:
            stream.close()

# def main():
#     config = load_config()
#     if not config:
#         return

#     bot_token = config.get('TELEGRAM_BOT_TOKEN')
#     channel_id = config.get('TELEGRAM_CHANNEL_ID')

#     if not bot_token or not channel_id:
#         print("❌ Error: Active configuration keys missing inside config.txt")
#         return

#     # Set custom network timeout ceilings
#     apihelper.CONNECT_TIMEOUT = 60  
#     apihelper.READ_TIMEOUT = 120    

#     content_dir = 'daily_content'
#     if not os.path.exists(content_dir):
#         print(f"❌ Error: Root content folder '{content_dir}' does not exist.")
#         return

#     # Find all subdirectories inside daily_content
#     subfolders = [f for f in os.listdir(content_dir) if os.path.isdir(os.path.join(content_dir, f))]
#     subfolders.sort()  # Sort alphanumerically (01_..., 02_...)

#     if not subfolders:
#         print(f"ℹ️ No subfolders found inside '{content_dir}'. Check your layout setup.")
#         return

#     print(f"🗂️ Discovered {len(subfolders)} item package groups to process.")

#     # Loop through each folder independently
#     for folder_name in subfolders:
#         target_folder_path = os.path.join(content_dir, folder_name)
        
#         # Instantiate a clean connection session environment for every single folder loop run
#         bot = telebot.TeleBot(bot_token)
        
#         process_and_send_folder(bot, channel_id, target_folder_path, folder_name)
        
#         # Rest cooldown period between separate drops to avoid rate-limiting issues
#         print("⏳ Waiting 5 seconds before processing the next folder assignment...")
#         time.sleep(5)

#     print("\n🏁 All operations finished! Check your Telegram channel to verify.")

# if __name__ == "__main__":
#     main()


def send_folder_album(folder_path, caption=None, config_file='config.txt'):
    """
    Send the media inside `folder_path` as an album to the configured
    Telegram channel. Reads `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHANNEL_ID`
    from `config_file` in the working directory by default.

    Returns True on success, False on failure.
    """
    if not os.path.exists(folder_path) or not os.path.isdir(folder_path):
        print(f"❌ Folder not found: {folder_path}")
        return False

    # load config
    # if not os.path.exists(config_file):
    #     print(f"❌ Config file not found: {config_file}")
    #     return False

    config = load_config()
    if not config:
        return False

    bot_token = config.get('TELEGRAM_BOT_TOKEN')
    channel_id = config.get('TELEGRAM_CHANNEL_ID')
    if not bot_token or not channel_id:
        print("❌ Missing TELEGRAM_BOT_TOKEN or TELEGRAM_CHANNEL_ID in config.txt")
        return False

    # Create bot and set timeouts
    apihelper.CONNECT_TIMEOUT = 60
    apihelper.READ_TIMEOUT = 120
    bot = telebot.TeleBot(bot_token)

    folder_name = os.path.basename(folder_path.rstrip("/\\"))
    try:
        process_and_send_folder(bot, channel_id, folder_path, folder_name, caption_override=caption)
        return True
    except Exception as e:
        print(f"❌ send_folder_album failed: {e}")
        return False


def send_folders_album(folder_map, default_caption=None, config_file='config.txt'):
    """
    Send multiple folders as albums. `folder_map` should be a dict where
    keys are folder paths (absolute or relative) and values are captions
    (or None). Returns a dict mapping folder_path -> True/False for success.
    """
    results = {}

    if not isinstance(folder_map, dict):
        print("❌ folder_map must be a dict of {folder_path: caption}")
        return results

    # load config once
    # if not os.path.exists(config_file):
    #     print(f"❌ Config file not found: {config_file}")
    #     return results

    config = load_config()
    if not config:
        return results

    bot_token = config.get('TELEGRAM_BOT_TOKEN')
    channel_id = config.get('TELEGRAM_CHANNEL_ID')
    if not bot_token or not channel_id:
        print("❌ Missing TELEGRAM_BOT_TOKEN or TELEGRAM_CHANNEL_ID in config.txt")
        return results

    apihelper.CONNECT_TIMEOUT = 60
    apihelper.READ_TIMEOUT = 120
    bot = telebot.TeleBot(bot_token)

    for folder_path, caption in folder_map.items():
        if not os.path.isabs(folder_path):
            folder_path = os.path.abspath(folder_path)

        if not os.path.isdir(folder_path):
            print(f"⚠️ Skipping missing folder: {folder_path}")
            results[folder_path] = False
            continue

        folder_name = os.path.basename(folder_path.rstrip("/\\"))
        caption_to_use = caption if caption is not None else default_caption

        try:
            process_and_send_folder(bot, channel_id, folder_path, folder_name, caption_override=caption_to_use)
            results[folder_path] = True
        except Exception as e:
            print(f"❌ Failed to send folder {folder_path}: {e}")
            results[folder_path] = False

    return results

# ---------------------------------------------------------------------------
# Core logic
# ---------------------------------------------------------------------------

def _is_within_window(scheduled_time_str, current_time, window_hours=TIME_WINDOW_HOURS):
    """
    Returns True if current_time falls within [scheduled_time - window_hours,
    scheduled_time + window_hours] on today's date, treating both times as
    HH:MM:SS on the same calendar day.

    Args:
        scheduled_time_str (str): time from DB, e.g. '09:00:00' or '09:00'
        current_time (datetime): the current datetime (from datetime.now())
        window_hours (int | float): how many hours of tolerance on each side

    Returns:
        bool
    """
    # Parse the time string — support both 'HH:MM:SS' and 'HH:MM'
    for fmt in ("%H:%M:%S", "%H:%M"):
        try:
            parsed = datetime.strptime(scheduled_time_str, fmt)
            break
        except ValueError:
            continue
    else:
        # Unrecognised format — skip this entry rather than crash
        print(f"  [warning] Could not parse time value '{scheduled_time_str}', skipping.")
        return False

    # Anchor the scheduled time to today's date so we can compare directly
    today = current_time.date()
    scheduled_dt = datetime(
        year=today.year,
        month=today.month,
        day=today.day,
        hour=parsed.hour,
        minute=parsed.minute,
        second=parsed.second,
    )

    delta = abs(current_time - scheduled_dt)
    return delta <= timedelta(hours=window_hours)


def _load_shared_config():
    """Load runtime configuration from the shared PyWebView app module."""
    try:
        config = load_config()
    except Exception as exc:
        print(f"[config] Unable to load shared config: {exc}")
        return {}

    return config if isinstance(config, dict) else {}


def build_message_caption(message):
    """Build the caption text from database fields based on stock status."""
    title = (message.get("title") or "").strip()
    price = (message.get("price") or "").strip()
    description = (message.get("description") or "").strip()

    if bool(message.get("out_of_stock")):
        return f"{title} out of stock".strip() if title else "out of stock"

    parts = [part for part in [title, price, description] if part]
    if not parts:
        return ""
    return "\n".join(parts)


def build_folder_caption_dict(db_path=DB_PATH):
    """
    Reads all messages from the database where use_telegram is true,
    then checks whether any of their scheduled times fall within the
    TIME_WINDOW_HOURS window of the current time.

    Returns:
        dict: {folder_name (str): description (str | None)}
              Only messages that pass the time-window check are included.
              If a message appears under multiple qualifying times it is
              only added once (folder_name is unique in the dict).
    """
    current_time = datetime.now()
    print(f"Current time: {current_time.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Time window : ±{TIME_WINDOW_HOURS} hours\n")

    shared_config = _load_shared_config()
    if shared_config:
        print(f"[config] Loaded shared config keys: {', '.join(sorted(shared_config.keys()))}")
    else:
        print("[config] Shared config is empty; continuing with defaults.")

    all_messages = get_all_messages(db_path)
    result = {}

    for message in all_messages:
        # Only consider Telegram-enabled messages
        if not message.get("use_telegram"):
            continue

        message_id   = message["id"]
        folder_name  = message["folder_name"]
        caption      = build_message_caption(message)

        # Get all scheduled times linked to this message
        scheduled_times = get_schedule_times_for_message(message_id, db_path)

        if not scheduled_times:
            print(f"  [skip] Message id={message_id} folder='{folder_name}' has no scheduled times.")
            continue

        for time_entry in scheduled_times:
            time_str = time_entry["time"]
            if _is_within_window(time_str, current_time):
                print(
                    f"  [match] Message id={message_id} folder='{folder_name}' "
                    f"scheduled at {time_str} is within window."
                )
                result[get_photos_dir(folder_name)] = caption
                break  # one matching time is enough — no need to check remaining times
            else:
                print(
                    f"  [no match] Message id={message_id} folder='{folder_name}' "
                    f"scheduled at {time_str} is outside window."
                )

    return result

from get_data_google import get_cell_value

def main():
    try:
        config = load_config()
        cell= config.get('cell', 'A1')
        value = get_cell_value("1KF8ygdwJ_aVO7Tz5D6ME6cdZYrDhm952PJNe2ovoVCQ", cell, sheet_name="Sheet1")
        if int(value) == 1:
            print("✅ Google Sheet check passed. Proceeding with message dispatch...")
        else:
            print("❌ Google Sheet check failed. Exiting without sending messages. call vaidik for help.")
            return
    except Exception as e:
        print(f"❌ Error fetching cell value from Google Sheet: Please contact vaidik.")
        return
    print("=" * 60)
    print("Building folder-caption dictionary from database...")
    print("=" * 60)

    folder_caption_dict = build_folder_caption_dict(DB_PATH)

    print()
    print("=" * 60)
    if not folder_caption_dict:
        print("No messages match the current time window. Nothing to send.")
        return

    print(f"Matched {len(folder_caption_dict)} folder(s):")
    for folder, caption in folder_caption_dict.items():
        print(f"  {folder!r:40s} -> caption: {caption!r}")

    print()
    print("Calling send_folders_album()...")
    print("=" * 60)

    send_folders_album(folder_caption_dict, DEFAULT_CAPTION)

    print("Done.")


if __name__ == "__main__":
    main()
