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


# def _normalize_caption_text(text):
#     if not text:
#         return ""
#     return (
#         str(text)
#         .replace("\\r\\n", "\n")
#         .replace("\\n", "\n")
#         .replace("\r\n", "\n")
#         .replace("\r", "\n")
#     )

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
        return []

    channels = config.get('TARGET_CHANNELS') or config.get('target_channels')
    if isinstance(channels, str):
        return [t.strip() for t in channels.split(',') if t.strip()]
    if isinstance(channels, list):
        return [str(t).strip() for t in channels if str(t).strip()]
    return []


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


def open_channel(driver, channel_name):
    """
    Navigate to a WhatsApp Channel: click the 'Channels' tab on the
    left sidebar, search for the channel by name, then open the
    first matching result.
    """
    print(f"\n📡 Opening channel: '{channel_name}'")

    # ── STEP 1: Click the Channels tab on the left sidebar ───────────
    # NOTE: the Channels icon behaves like a TOGGLE. If we're already on
    # the Channels list (true for every folder after the first one in a
    # given run) clicking it again flips us back to the Chats tab.
    # We can't reliably detect this by checking for the presence of the
    # channels search box or chat list — WhatsApp Web keeps both the
    # Channels drawer and the regular Chats sidebar mounted in the DOM
    # at the same time (one is just the active/visible one), so a
    # presence check can return a false positive/negative.
    # The one reliable signal is the Channels nav button itself, which
    # exposes its selected state directly via aria-pressed /
    # data-navbar-item-selected (e.g. aria-pressed="true" when the
    # Channels tab is currently the active one).
    already_on_channels = False
    try:
        channels_btn = WebDriverWait(driver, 5).until(
            EC.presence_of_element_located((By.XPATH, '//button[@aria-label="Channels"]'))
        )
        print("chaking aria-pressed / data-navbar-item-selected on Channels button...")
        already_on_channels = (
            channels_btn.get_attribute("aria-pressed") == "true"
            or channels_btn.get_attribute("data-navbar-item-selected") == "true"
        )
        print("chaking completed. already_on_channels =", already_on_channels)
    except:
        already_on_channels = False

    if already_on_channels:
        print("ℹ️ Already on Channels tab, skipping click.")
    else:
        channel_tab_selectors = [
            '//span[@data-icon="newsletter"]',
            '//button[@aria-label="Channels"]',
            '//div[@aria-label="Channels"]',
            '//span[@data-testid="newsletter"]',
        ]
        for sel in channel_tab_selectors:
            try:
                WebDriverWait(driver, 6).until(
                    EC.element_to_be_clickable((By.XPATH, sel))
                ).click()
                print("✅ Clicked Channels tab on sidebar.")
                break
            except:
                continue
        time.sleep(2)

    # ── STEP 2: Search box — from real HTML it is:
    #   <input type="text" data-tab="3" placeholder="Search">
    #   inside data-testid="chat-list-search-container"
    #   The data-tab="3" is the SAME value as chat search, but scoped
    #   to the channels panel after clicking the Channels tab.
    # We use the input directly since it is type="text" (not contenteditable).
        search_box = WebDriverWait(driver, 15).until(
            EC.element_to_be_clickable((By.XPATH,
                '//input[@data-tab="3"][@type="text"][@placeholder="Search"]'
            ))
        )
        search_box.click()
        search_box.send_keys(Keys.CONTROL + "a")
        search_box.send_keys(Keys.BACKSPACE)
        time.sleep(0.5)
        search_box.send_keys(channel_name)
        time.sleep(3)
        print(f"🔍 Typed channel name: '{channel_name}'")

        # ── STEP 3: Click the first result ───────────────────────────────
        WebDriverWait(driver, 15).until(
            EC.element_to_be_clickable((By.XPATH, '(//div[@data-testid="cell-frame-title"])[1]'))
        ).click()
        print(f"✅ Channel opened: '{channel_name}'")
        time.sleep(2)


def send_media_bundle_to_channel(driver, channel_name, media_files, caption_text, folder_name):
    """
    Send a prepared list of media files (absolute paths) + caption to a
    WhatsApp Channel. This mirrors send_media_bundle() from whatsapp_run.py
    but opens the target via the Channels tab instead of the regular chat
    search, so callers (e.g. send_from_folders) can build a collage first
    and just hand over the final file list.
    """
    open_channel(driver, channel_name)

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


def send_bundle_to_chat(driver, channel_name, subfolder_path, folder_name):
    """
    Original folder-based sender kept for backward compatibility with
    main(). Reads caption.txt + all media in subfolder_path and sends
    them (uncollaged) to the given channel.
    """
    caption_path = os.path.join(subfolder_path, 'caption.txt')
    caption_text = ""
    if os.path.exists(caption_path):
        with open(caption_path, 'r', encoding='utf-8') as f:
            caption_text = f.read().strip()

    valid_exts = ('.jpg', '.jpeg', '.png', '.webp', '.mp4', '.mov')
    media_files = sorted([
        os.path.abspath(os.path.join(subfolder_path, f))
        for f in os.listdir(subfolder_path)
        if f.lower().endswith(valid_exts)
    ])

    if not media_files:
        print(f"⚠️ No media in [{folder_name}]. Skipping.")
        return

    send_media_bundle_to_channel(driver, channel_name, media_files, caption_text, folder_name)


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


def send_from_folders(folder_map, default_description="", driver=None, channel_name=None):
    """
    Public function: send content from a mapping of folder full-paths to captions,
    to a WhatsApp Channel.
    - folder_map: dict where keys are folder full-paths (or relative) and values
        are the caption string for that folder
    - default_description: used if a folder's caption is empty or None
    - driver: optional Selenium webdriver instance. If None, function will
              initialize its own Chrome instance and quit it when done.
    - channel_name: target channel name. If None, falls back to the first
              entry in TARGET_CHANNELS from whatsapp_config.txt.

    This function will create a temporary collage for folders that contain
    multiple images, send the collage, then delete the temporary file —
    exactly like send_from_folders() in whatsapp_run.py, but posting to a
    Channel instead of a chat.
    """
    if channel_name is None:
        configured = load_config()
        if not configured:
            print("❌ No channel_name given and no TARGET_CHANNELS configured.")
            return
        channel_name = configured[0]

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
            send_media_bundle_to_channel(
                driver, channel_name, media_to_send, caption_to_use,
                os.path.basename(subfolder_path)
            )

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
    target_channels = load_config()
    if not target_channels:
        print("❌ No target channels found. Add TARGET_CHANNELS=ChannelName in config.txt")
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

    # Build folder_map from captions.txt inside each subfolder and reuse
    # the new send_from_folders() for every configured channel.
    folder_map = {}
    for folder_name in subfolders:
        subfolder_path = os.path.abspath(os.path.join(content_dir, folder_name))
        caption_path = os.path.join(subfolder_path, 'caption.txt')
        caption_text = ""
        if os.path.exists(caption_path):
            with open(caption_path, 'r', encoding='utf-8') as f:
                caption_text = f.read().strip()
        folder_map[subfolder_path] = caption_text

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

    for channel in target_channels:
        send_from_folders(folder_map, driver=driver, channel_name=channel)

    print("\n🏁 ALL DONE!")
    driver.quit()


if __name__ == "__main__":
    main()
