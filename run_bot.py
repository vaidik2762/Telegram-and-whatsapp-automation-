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

def main():
    config = load_config()
    if not config:
        return

    bot_token = config.get('TELEGRAM_BOT_TOKEN')
    channel_id = config.get('TELEGRAM_CHANNEL_ID')

    if not bot_token or not channel_id:
        print("❌ Error: Active configuration keys missing inside config.txt")
        return

    # Set custom network timeout ceilings
    apihelper.CONNECT_TIMEOUT = 60  
    apihelper.READ_TIMEOUT = 120    

    content_dir = 'daily_content'
    if not os.path.exists(content_dir):
        print(f"❌ Error: Root content folder '{content_dir}' does not exist.")
        return

    # Find all subdirectories inside daily_content
    subfolders = [f for f in os.listdir(content_dir) if os.path.isdir(os.path.join(content_dir, f))]
    subfolders.sort()  # Sort alphanumerically (01_..., 02_...)

    if not subfolders:
        print(f"ℹ️ No subfolders found inside '{content_dir}'. Check your layout setup.")
        return

    print(f"🗂️ Discovered {len(subfolders)} item package groups to process.")

    # Loop through each folder independently
    for folder_name in subfolders:
        target_folder_path = os.path.join(content_dir, folder_name)
        
        # Instantiate a clean connection session environment for every single folder loop run
        bot = telebot.TeleBot(bot_token)
        
        process_and_send_folder(bot, channel_id, target_folder_path, folder_name)
        
        # Rest cooldown period between separate drops to avoid rate-limiting issues
        print("⏳ Waiting 5 seconds before processing the next folder assignment...")
        time.sleep(5)

    print("\n🏁 All operations finished! Check your Telegram channel to verify.")

if __name__ == "__main__":
    main()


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
    if not os.path.exists(config_file):
        print(f"❌ Config file not found: {config_file}")
        return False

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
    if not os.path.exists(config_file):
        print(f"❌ Config file not found: {config_file}")
        return results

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