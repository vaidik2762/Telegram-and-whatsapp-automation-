import os
import time
import ssl
import requests
import win32clipboard
import win32con
from requests.packages.urllib3.exceptions import InsecureRequestWarning

# =====================================================================
# SSL BYPASS
# =====================================================================
requests.packages.urllib3.disable_warnings(InsecureRequestWarning)
old_merge = requests.Session.merge_environment_settings
def patched_merge(self, url, proxies, stream, verify, cert):
    s = old_merge(self, url, proxies, stream, verify, cert)
    s['verify'] = False
    return s
requests.Session.merge_environment_settings = patched_merge
ssl._create_default_https_context = ssl._create_unverified_context
# =====================================================================

from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC


def load_config():
    if not os.path.exists('config.txt'):
        print("❌ Error: config.txt missing.")
        return []
    with open('config.txt', 'r', encoding='utf-8') as f:
        content = f.read()
        if 'TARGET_CHATS=' in content:
            targets_raw = content.split('TARGET_CHATS=')[1].strip()
            return [t.strip() for t in targets_raw.split(',') if t.strip()]
    return ["Testing"]


def init_browser():
    print("🌐 Launching Chrome...")
    chrome_options = Options()
    profile_path = os.path.abspath("./ChromeProfile")
    chrome_options.add_argument(f"user-data-dir={profile_path}")
    chrome_options.add_argument("--no-sandbox")
    chrome_options.add_argument("--disable-gpu")
    chrome_options.add_argument("--window-size=1280,800")

    for path in [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"
    ]:
        if os.path.exists(path):
            chrome_options.binary_location = path
            break

    try:
        return webdriver.Chrome(service=Service(), options=chrome_options)
    except:
        return webdriver.Chrome(options=chrome_options)


def copy_files_to_clipboard(file_paths):
    """
    Put a list of absolute file paths onto the Windows clipboard
    as a native CF_HDROP (Explorer file-copy format).
    This is identical to selecting files in Explorer and pressing Ctrl+C.
    Chrome/WhatsApp Web receives it as a genuine OS-level file paste
    with real FileSystemEntry objects — no sticker pipeline triggered.
    """
    # Build the DROPFILES structure:
    # DROPFILES header = 20 bytes
    #   DWORD pFiles  = 20  (offset to file list)
    #   POINT pt      = 0,0
    #   BOOL  fNC     = 0
    #   BOOL  fWide   = 1   (Unicode paths)
    # Followed by null-separated UTF-16LE file paths, double-null terminated
    import struct
    offset = 20  # sizeof(DROPFILES)
    files_encoded = b""
    for path in file_paths:
        files_encoded += path.encode("utf-16-le") + b"\x00\x00"
    files_encoded += b"\x00\x00"  # final double null terminator

    header = struct.pack("IIIII",
        offset,   # pFiles
        0,        # pt.x
        0,        # pt.y
        0,        # fNC
        1         # fWide (Unicode)
    )
    drop_data = header + files_encoded

    win32clipboard.OpenClipboard()
    try:
        win32clipboard.EmptyClipboard()
        win32clipboard.SetClipboardData(win32con.CF_HDROP, drop_data)
    finally:
        win32clipboard.CloseClipboard()
    print(f"📋 {len(file_paths)} file(s) copied to OS clipboard as CF_HDROP.")


def send_bundle_to_chat(driver, chat_name, subfolder_path, folder_name):
    print(f"\n🔍 Searching for chat: '{chat_name}'")

    # ── Search for chat ───────────────────────────────────────────────
    try:
        search_box = WebDriverWait(driver, 15).until(
            EC.presence_of_element_located((By.XPATH, '//div[@contenteditable="true"][@data-tab="3"]'))
        )
    except:
        search_box = WebDriverWait(driver, 15).until(
            EC.presence_of_element_located((By.XPATH, '//input[@data-tab="3"]'))
        )

    search_box.click()
    search_box.send_keys(Keys.CONTROL + "a")
    search_box.send_keys(Keys.BACKSPACE)
    time.sleep(0.8)
    search_box.send_keys(chat_name)
    time.sleep(3)

    WebDriverWait(driver, 15).until(
        EC.element_to_be_clickable((By.XPATH, '(//div[@data-testid="cell-frame-title"])[1]'))
    ).click()
    print(f"✅ Chat opened: '{chat_name}'")
    time.sleep(2)

    # ── Load caption ──────────────────────────────────────────────────
    caption_path = os.path.join(subfolder_path, 'caption.txt')
    caption_text = ""
    if os.path.exists(caption_path):
        with open(caption_path, 'r', encoding='utf-8') as f:
            caption_text = f.read().strip()

    # ── Collect media files ───────────────────────────────────────────
    valid_exts = ('.jpg', '.jpeg', '.png', '.webp', '.mp4', '.mov')
    media_files = sorted([
        os.path.abspath(os.path.join(subfolder_path, f))
        for f in os.listdir(subfolder_path)
        if f.lower().endswith(valid_exts)
    ])

    if not media_files:
        print(f"⚠️ No media in [{folder_name}]. Skipping.")
        return

    # ── CORE: Copy files to OS clipboard as genuine CF_HDROP ─────────
    copy_files_to_clipboard(media_files)

    # ── Click into the WhatsApp message input to focus it ─────────────
    msg_box = WebDriverWait(driver, 15).until(
        EC.element_to_be_clickable((By.XPATH,
            '//div[@data-testid="conversation-compose-box-input"] | '
            '//div[@contenteditable="true"][@data-tab="10"] | '
            '//div[@contenteditable="true"][@data-tab="6"]'
        ))
    )
    msg_box.click()
    time.sleep(0.5)

    # ── Paste files via Ctrl+V — Chrome dispatches a real ClipboardEvent
    #    with genuine File objects from the OS CF_HDROP data.
    #    WhatsApp's React handler receives files[].type as "image/jpeg" etc.
    #    — exactly what a manual Ctrl+V from Explorer produces. ────────
    msg_box.send_keys(Keys.CONTROL + "v")
    print("📤 Pasted files via OS clipboard Ctrl+V...")

    # ── Wait for media preview screen ─────────────────────────────────
    WebDriverWait(driver, 35).until(
        EC.presence_of_element_located((By.XPATH,
            '//div[@data-testid="media-caption-input-container"]'))
    )
    time.sleep(3)
    print("✅ Media preview loaded.")

    # ── Inject caption ────────────────────────────────────────────────
    if caption_text:
        caption_selectors = [
            '//div[@data-testid="media-caption-input-container"][@contenteditable="true"]',
            '//div[@data-testid="media-caption-input-container"]//div[@contenteditable="true"]',
            '//div[contains(@class,"lexical-rich-text-input")]//div[@contenteditable="true"]',
        ]
        caption_box = None
        for xpath in caption_selectors:
            try:
                caption_box = WebDriverWait(driver, 5).until(
                    EC.element_to_be_clickable((By.XPATH, xpath))
                )
                break
            except:
                continue

        if caption_box:
            driver.execute_script("arguments[0].focus();", caption_box)
            time.sleep(0.5)
            driver.execute_script(
                "arguments[0].focus();"
                "document.execCommand('selectAll', false, null);"
                "document.execCommand('delete', false, null);"
                "document.execCommand('insertText', false, arguments[1]);",
                caption_box, caption_text
            )
            time.sleep(1.5)
            print("✅ Caption injected.")
        else:
            print("⚠️ Caption box not found. Sending without caption.")

    # ── Click Send button ─────────────────────────────────────────────
    try:
        send_btn = WebDriverWait(driver, 10).until(
            EC.element_to_be_clickable((By.XPATH,
                '//div[@data-testid="send"]//button | '
                '//span[@data-icon="send"]/ancestor::button[1]'
            ))
        )
        send_btn.click()
        print("✅ Send button clicked.")
    except:
        driver.switch_to.active_element.send_keys(Keys.ENTER)
        print("✅ Sent via ENTER fallback.")

    print("⏳ Waiting for upload to complete...")
    time.sleep(12)


def main():
    # target_chats = load_config()
    target_chats = ["Testing"]
    print(f"🎯 Target chats: {target_chats}")
    if not target_chats:
        print("❌ No target chats in config.txt")
        return

    content_dir = 'daily_content'
    if not os.path.exists(content_dir):
        print(f"❌ Folder '{content_dir}' not found.")
        return

    subfolders = sorted([
        f for f in os.listdir(content_dir)
        if os.path.isdir(os.path.join(content_dir, f))
    ])

    if not subfolders:
        print("ℹ️ No subfolders in daily_content.")
        return

    driver = init_browser()
    driver.get("https://web.whatsapp.com")
    print("\n🔐 Scan QR code / wait for WhatsApp Web to load...")

    try:
        WebDriverWait(driver, 120).until(
            lambda d: d.find_elements(By.XPATH, '//div[@data-tab="3"]') or
                      d.find_elements(By.XPATH, '//input[@data-tab="3"]')
        )
        print("✅ Logged in!")
        time.sleep(4)
    except:
        print("❌ Login timeout.")
        driver.quit()
        return

    for folder_name in subfolders:
        subfolder_path = os.path.join(content_dir, folder_name)
        print(f"\n📁 PROCESSING: [{folder_name}]")
        for chat in target_chats:
            try:
                send_bundle_to_chat(driver, chat, subfolder_path, folder_name)
            except Exception as e:
                print(f"❌ Failed [{chat}]: {e}")
                time.sleep(2)
        print(f"🎉 Done [{folder_name}].")
        time.sleep(4)

    print("\n🏁 ALL DONE!")
    driver.quit()


if __name__ == "__main__":
    main()