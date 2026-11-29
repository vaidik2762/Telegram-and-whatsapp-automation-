import os
import time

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


def load_config():
    config = {}
    if not os.path.exists('config.txt'):
        print("❌ Error: 'config.txt' file is missing!")
        return None
    
    with open('config.txt', 'r') as f:
        for line in f:
            if '=' in line:
                key, val = line.strip().split('=', 1)
                config[key.strip()] = val.strip()
    return config

def process_and_send_folder(bot, channel_id, folder_path, folder_name):
    print(f"\n📁 Processing subfolder: [{folder_name}]")
    
    # 1. Read caption specific to this folder
    caption_path = os.path.join(folder_path, 'caption.txt')
    caption_text = ""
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