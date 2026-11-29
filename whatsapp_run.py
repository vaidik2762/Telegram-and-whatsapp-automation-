import os
import time
import ssl
import requests
import win32clipboard
import win32con
from requests.packages.urllib3.exceptions import InsecureRequestWarning
from PIL import Image
from pywebview_message_automation import load_config as load_shared_config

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


from selenium.webdriver.common.action_chains import ActionChains

def _inject_caption_robust(driver, caption_box, caption_text):
    lines = caption_text.split('\n')

    driver.execute_script("arguments[0].focus();", caption_box)
    time.sleep(0.3)
    driver.execute_script(
        "document.execCommand('selectAll', false, null);"
        "document.execCommand('delete', false, null);"
    )

    for i, line in enumerate(lines):
        if line:
            driver.execute_script(
                "arguments[0].focus();"
                "document.execCommand('insertText', false, arguments[1]);",
                caption_box, line
            )
        if i != len(lines) - 1:
            driver.execute_script("arguments[0].focus();", caption_box)
            ActionChains(driver).key_down(Keys.SHIFT).send_keys(Keys.ENTER).key_up(Keys.SHIFT).perform()
        time.sleep(0.15)

def load_config():
    config = load_shared_config()
    if not isinstance(config, dict):
        return ["Testing"]

    chats = config.get('TARGET_CHATS') or config.get('target_chats')
    if isinstance(chats, str):
        return [t.strip() for t in chats.split(',') if t.strip()]
    if isinstance(chats, list):
        return [str(t).strip() for t in chats if str(t).strip()]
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

    # NOTE: This function's original behavior expected a subfolder path.
    # For compatibility we still accept that, but prefer passing an explicit
    # list of media files via the newer helper `send_media_bundle`.
    # If a folder path is provided, load caption and media like before.
    if os.path.isdir(subfolder_path):
        # ── Load caption ──────────────────────────────────────────────
        caption_path = os.path.join(subfolder_path, 'caption.txt')
        caption_text = ""
        if os.path.exists(caption_path):
            with open(caption_path, 'r', encoding='utf-8') as f:
                caption_text = f.read().strip()

        # ── Collect media files ──────────────────────────────────────
        valid_exts = ('.jpg', '.jpeg', '.png', '.webp', '.mp4', '.mov')
        media_files = sorted([
            os.path.abspath(os.path.join(subfolder_path, f))
            for f in os.listdir(subfolder_path)
            if f.lower().endswith(valid_exts)
        ])

        if not media_files:
            print(f"⚠️ No media in [{folder_name}]. Skipping.")
            return

        # ── CORE: Copy files to OS clipboard as genuine CF_HDROP ─────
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
    # caption_text = _normalize_caption_text(caption_text)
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
            print(f"✏️ Injecting caption: {caption_text!r}")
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


def send_media_bundle(driver, chat_name, media_files, caption_text, folder_name):
    """
    Send a prepared list of media files (absolute paths) to a chat.
    This reuses the core sending logic but takes media list and caption
    directly so callers can prepare collages first.
    """
    print(f"\n🔍 Searching for chat: '{chat_name}'")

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

    # copy to clipboard & paste
    copy_files_to_clipboard(media_files)

    msg_box = WebDriverWait(driver, 15).until(
        EC.element_to_be_clickable((By.XPATH,
            '//div[@data-testid="conversation-compose-box-input"] | '
            '//div[@contenteditable="true"][@data-tab="10"] | '
            '//div[@contenteditable="true"][@data-tab="6"]'
        ))
    )
    msg_box.click()
    time.sleep(0.5)
    msg_box.send_keys(Keys.CONTROL + "v")
    print("📤 Pasted files via OS clipboard Ctrl+V...")

    WebDriverWait(driver, 35).until(
        EC.presence_of_element_located((By.XPATH,
            '//div[@data-testid="media-caption-input-container"]'))
    )
    time.sleep(3)
    print("✅ Media preview loaded.")

    # Inject caption
    # caption_text = _normalize_caption_text(caption_text)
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
            print("✏️ Injecting caption:")
            print(caption_text)
            # driver.execute_script(
            #     "arguments[0].focus();"
            #     "document.execCommand('selectAll', false, null);"
            #     "document.execCommand('delete', false, null);"
            #     "document.execCommand('insertText', false, arguments[1]);",
            #     caption_box, caption_text
            # )
            _inject_caption_robust(driver, caption_box, caption_text)
            time.sleep(1.5)
            print("✅ Caption injected.")
        else:
            print("⚠️ Caption box not found. Sending without caption.")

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


def create_collage(image_paths, out_path, max_size=(1280, 1280)):
    """
    Create a simple grid collage from image_paths and save to out_path.
    Requires Pillow (`pip install Pillow`).
    """
    if not image_paths:
        raise ValueError("No images to collage")

    imgs = [Image.open(p).convert('RGB') for p in image_paths]
    n = len(imgs)
    cols = int(n**0.5)
    if cols * cols < n:
        cols += 1
    rows = (n + cols - 1) // cols

    # determine cell size by shrinking images proportionally to fit max_size
    cell_w = max_size[0] // cols
    cell_h = max_size[1] // rows

    resized = []
    for im in imgs:
        im.thumbnail((cell_w, cell_h), Image.LANCZOS)
        resized.append(im)

    collage_w = cols * cell_w
    collage_h = rows * cell_h
    collage = Image.new('RGB', (collage_w, collage_h), (255, 255, 255))

    i = 0
    for r in range(rows):
        for c in range(cols):
            if i >= n:
                break
            im = resized[i]
            x = c * cell_w + (cell_w - im.width) // 2
            y = r * cell_h + (cell_h - im.height) // 2
            collage.paste(im, (x, y))
            i += 1

    collage.save(out_path, format='JPEG', quality=85)
    return out_path


def send_from_folders(folder_map, default_description="", driver=None, chat_name=load_config()[0]):
    """
        Public function: send content from a mapping of folder full-paths to captions
        - chat_name: target chat/group name
        - folder_map: dict where keys are folder full-paths (or relative) and values
            are the caption string for that folder
        - default_description: used if a folder's caption is empty or None
    - driver: optional Selenium webdriver instance. If None, function will
              initialize its own Chrome instance and quit it when done.

    This function will create a temporary collage for folders that contain
    multiple images, send the collage, then delete the temporary file.
    """
    must_quit = False
    if driver is None:
        driver = init_browser()
        must_quit = True

    if not driver.current_url.startswith('http'):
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
            if must_quit:
                driver.quit()
            return

    # folder_map expected: { '/full/path/to/folder': 'caption text', ... }
    for folder, folder_caption in folder_map.items():
        subfolder_path = folder
        if not os.path.isabs(subfolder_path):
            subfolder_path = os.path.abspath(subfolder_path)

        if not os.path.isdir(subfolder_path):
            print(f"⚠️ Skipping missing folder: {subfolder_path}")
            continue

        print(f"\n📁 PROCESSING: [{os.path.basename(subfolder_path)}]")

        valid_exts = ('.jpg', '.jpeg', '.png', '.webp')
        image_files = sorted([
            os.path.abspath(os.path.join(subfolder_path, f))
            for f in os.listdir(subfolder_path)
            if f.lower().endswith(valid_exts)
        ])

        if not image_files:
            print(f"⚠️ No images in [{subfolder_path}]. Skipping.")
            continue

        temp_collage = None
        try:
            if len(image_files) == 1:
                media_to_send = [image_files[0]]
            else:
                temp_collage = os.path.join(subfolder_path, '_collage_temp.jpg')
                create_collage(image_files, temp_collage)
                media_to_send = [temp_collage]

            caption_to_use = folder_caption if folder_caption else default_description
            send_media_bundle(driver, chat_name, media_to_send, caption_to_use, os.path.basename(subfolder_path))

        except ImportError:
            print("❌ Pillow not installed. Run: pip install Pillow")
            if must_quit:
                driver.quit()
            return
        except Exception as e:
            print(f"❌ Failed to send from [{subfolder_path}]: {e}")
        finally:
            if temp_collage and os.path.exists(temp_collage):
                try:
                    os.remove(temp_collage)
                    print(f"🧹 Deleted temporary collage: {temp_collage}")
                except:
                    pass

    if must_quit:
        print("\n🏁 ALL DONE! Closing browser.")
        driver.quit()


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