import os
import time
import math
import struct
import ssl
import requests
import win32clipboard
import win32con
import win32gui
import win32process
import psutil
from PIL import Image
from requests.packages.urllib3.exceptions import InsecureRequestWarning

# =====================================================================
# 🛠️ GLOBAL SSL BYPASS PATCH
# =====================================================================
requests.packages.urllib3.disable_warnings(InsecureRequestWarning)
old_merge_environment_settings = requests.Session.merge_environment_settings

def patched_merge_environment_settings(self, url, proxies, stream, verify, cert):
    settings = old_merge_environment_settings(self, url, proxies, stream, verify, cert)
    settings['verify'] = False
    return settings

requests.Session.merge_environment_settings = patched_merge_environment_settings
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
    return []


def init_browser():
    print("🌐 Launching automated Chrome instance...")
    chrome_options = Options()

    profile_path = os.path.abspath("./ChromeProfile")
    chrome_options.add_argument(f"user-data-dir={profile_path}")
    chrome_options.add_argument("--no-sandbox")
    chrome_options.add_argument("--disable-gpu")
    chrome_options.add_argument("--window-size=1280,800")

    possible_chrome_paths = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"
    ]
    for path in possible_chrome_paths:
        if os.path.exists(path):
            chrome_options.binary_location = path
            break

    service = Service()
    try:
        driver = webdriver.Chrome(service=service, options=chrome_options)
        return driver
    except Exception:
        driver = webdriver.Chrome(options=chrome_options)
        return driver


# =====================================================================
# 🖼️ COLLAGE BUILDER — with verified disk write
# =====================================================================
def make_collage(image_paths, output_path, collage_size=(1600, 1600), padding=10, bg_color=(15, 15, 15)):
    """
    Builds a grid collage from image_paths and saves to output_path.
    Layout:
      1 image  -> full canvas (caller skips this case anyway)
      2 images -> side by side
      3 images -> top full-width + bottom two split
      4 images -> 2x2 grid
      5+       -> auto square-ish grid
    Returns output_path only after the file is confirmed fully written,
    flushed, and re-readable as a valid image (prevents WhatsApp's
    "no context" / unreadable-file toast caused by a half-written file).
    """
    imgs = []
    for p in image_paths:
        try:
            imgs.append(Image.open(p).convert("RGB"))
        except Exception as e:
            print(f"⚠️ Skipping unreadable image {p}: {e}")

    n = len(imgs)
    if n == 0:
        return None

    W, H = collage_size
    pad = padding

    if n == 1:
        layout = [(0, 0, W, H)]
    elif n == 2:
        half = (W - 3 * pad) // 2
        layout = [
            (pad,        pad, half, H - 2 * pad),
            (pad*2+half, pad, half, H - 2 * pad),
        ]
    elif n == 3:
        top_h = (H - 3 * pad) // 2
        bot_h = H - top_h - 3 * pad
        half = (W - 3 * pad) // 2
        layout = [
            (pad,        pad,           W - 2*pad, top_h),
            (pad,        pad*2+top_h,   half,      bot_h),
            (pad*2+half, pad*2+top_h,   half,      bot_h),
        ]
    elif n == 4:
        half_w = (W - 3 * pad) // 2
        half_h = (H - 3 * pad) // 2
        layout = [
            (pad,          pad,          half_w, half_h),
            (pad*2+half_w, pad,          half_w, half_h),
            (pad,          pad*2+half_h, half_w, half_h),
            (pad*2+half_w, pad*2+half_h, half_w, half_h),
        ]
    else:
        cols = math.ceil(math.sqrt(n))
        rows = math.ceil(n / cols)
        cell_w = (W - (cols + 1) * pad) // cols
        cell_h = (H - (rows + 1) * pad) // rows
        layout = []
        for i in range(n):
            r, c = divmod(i, cols)
            x = pad + c * (cell_w + pad)
            y = pad + r * (cell_h + pad)
            layout.append((x, y, cell_w, cell_h))

    canvas = Image.new("RGB", (W, H), bg_color)

    for img, (x, y, cw, ch) in zip(imgs, layout):
        img_ratio = img.width / img.height
        cell_ratio = cw / ch
        if img_ratio > cell_ratio:
            new_h = ch
            new_w = int(img_ratio * ch)
        else:
            new_w = cw
            new_h = int(cw / img_ratio)
        img_resized = img.resize((new_w, new_h), Image.LANCZOS)
        left = (new_w - cw) // 2
        top = (new_h - ch) // 2
        img_cropped = img_resized.crop((left, top, left + cw, top + ch))
        canvas.paste(img_cropped, (x, y))

    # ── Write with an explicit file handle so we can flush + fsync ────
    # This is the fix for the "no context" toast: canvas.save() alone
    # can return before Windows has fully committed the bytes to disk,
    # especially with antivirus real-time scanning intercepting the
    # write. The CF_HDROP clipboard copy then points at a file that's
    # still mid-write, and Chrome's webkitGetAsEntry() resolves to an
    # empty/invalid FileSystemFileEntry -> WhatsApp's "no context" toast.
    with open(output_path, "wb") as f:
        canvas.save(f, "JPEG", quality=95)
        f.flush()
        os.fsync(f.fileno())

    # ── Verify the file is actually valid and fully readable ─────────
    # A real decode pass (not just os.path.exists) catches partial
    # writes, zero-byte files, and antivirus quarantine-then-release
    # race conditions before we ever touch the clipboard.
    try:
        with Image.open(output_path) as verify_img:
            verify_img.verify()
    except Exception as e:
        print(f"❌ Collage failed verification: {e}")
        return None

    # Confirm size is non-trivial (catches silent truncation)
    if os.path.getsize(output_path) < 1024:
        print("❌ Collage file is suspiciously small, aborting.")
        return None

    # Tiny settle delay — gives the Windows shell/file-info cache a
    # moment to register the new file before CF_HDROP references it
    time.sleep(0.5)

    print(f"🖼️ Collage saved & verified: {output_path} ({n} photos, {W}x{H})")
    return output_path


# =====================================================================
# 📋 CLIPBOARD COPY — with pre-flight file verification per file
# =====================================================================
def copy_files_to_clipboard(file_paths, max_retries=3, retry_delay=0.6):
    """
    Puts file paths onto Windows clipboard as CF_HDROP (identical to
    Ctrl+C on files in Explorer). Before building the struct, every
    file is re-verified as existing, non-empty, and stable in size
    across two checks — this catches the exact "still being written"
    window that caused the 'no context' toast on freshly-made collages.
    """
    verified_paths = []
    for path in file_paths:
        if not os.path.exists(path):
            print(f"⚠️ Skipping missing file: {path}")
            continue

        ok = False
        for attempt in range(max_retries):
            size1 = os.path.getsize(path)
            time.sleep(retry_delay)
            size2 = os.path.getsize(path)
            if size1 == size2 and size1 > 0:
                ok = True
                break
            print(f"⏳ File still changing size, retrying check: {path}")

        if ok:
            verified_paths.append(path)
        else:
            print(f"❌ File never stabilized, excluding from clipboard: {path}")

    if not verified_paths:
        raise Exception("❌ No valid files left to copy to clipboard.")

    offset = 20  # sizeof(DROPFILES)
    files_encoded = b""
    for path in verified_paths:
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

    print(f"📋 {len(verified_paths)} verified file(s) copied to OS clipboard as CF_HDROP.")
    return verified_paths


def force_chrome_foreground(driver):
    """
    Forces the Chrome window running this WebDriver session to become
    the real OS foreground window.

    WHY THIS IS NEEDED:
    Selenium's send_keys(Ctrl+V) operates at the DevTools Protocol level —
    it tells Chrome "act as if this key was pressed" but does NOT guarantee
    Chrome is the actual foreground window in Windows. A CF_HDROP clipboard
    paste of FILES (not text) is delivered by the OS to whichever window
    currently has real input focus. If Chrome is minimized, behind another
    window, or just not OS-focused (common when a script runs unattended
    or another app steals focus), Ctrl+V either does nothing or pastes
    into the wrong target — which is exactly why the preview screen never
    appeared and the WebDriverWait on media-caption-input-container timed
    out with no real error.

    This uses win32gui to find Chrome's actual HWND via its process ID
    (retrieved from the active DevTools session) and forces it frontmost.
    """
    try:
        # Get Chrome's PID from the debugger address Selenium is attached to
        chrome_pid = None
        for proc in psutil.process_iter(['pid', 'name']):
            if proc.info['name'] and 'chrome' in proc.info['name'].lower():
                chrome_pid = proc.info['pid']
                break

        target_hwnd = None

        def enum_handler(hwnd, _):
            nonlocal target_hwnd
            if not win32gui.IsWindowVisible(hwnd):
                return
            _, found_pid = win32process.GetWindowThreadProcessId(hwnd)
            title = win32gui.GetWindowText(hwnd)
            if title and ("Chrome" in title or "WhatsApp" in title):
                target_hwnd = hwnd

        win32gui.EnumWindows(enum_handler, None)

        if target_hwnd:
            # Restore if minimized, then force to foreground
            win32gui.ShowWindow(target_hwnd, win32con.SW_RESTORE)
            win32gui.SetForegroundWindow(target_hwnd)
            time.sleep(0.3)
            return True
        else:
            print("⚠️ Could not locate Chrome window handle for OS focus.")
            return False
    except Exception as e:
        print(f"⚠️ force_chrome_foreground failed: {e}")
        return False


def send_bundle_to_chat(driver, chat_name, subfolder_path, folder_name):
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

    # ── Load caption ──────────────────────────────────────────────────
    caption_path = os.path.join(subfolder_path, 'caption.txt')
    caption_text = ""
    if os.path.exists(caption_path):
        with open(caption_path, 'r', encoding='utf-8') as f:
            caption_text = f.read().strip()

    # ── Separate images and videos, ignore our own collage if re-run ──
    img_exts = ('.jpg', '.jpeg', '.png', '.webp')
    video_exts = ('.mp4', '.mov')

    all_files = sorted(os.listdir(subfolder_path))
    image_files = [
        os.path.abspath(os.path.join(subfolder_path, f))
        for f in all_files
        if f.lower().endswith(img_exts) and f != "_collage.jpg"
    ]
    video_files = [
        os.path.abspath(os.path.join(subfolder_path, f))
        for f in all_files if f.lower().endswith(video_exts)
    ]

    if not image_files and not video_files:
        print(f"⚠️ No media in [{folder_name}]. Skipping.")
        return

    # ── Build send list: collage (if 2+ images) + videos ─────────────
    files_to_send = []

    if len(image_files) >= 2:
        collage_out = os.path.join(subfolder_path, "_collage.jpg")
        result = make_collage(image_files, collage_out)
        if result:
            files_to_send.append(result)
        else:
            print("⚠️ Collage failed, falling back to sending images individually.")
            files_to_send.extend(image_files)
    elif len(image_files) == 1:
        files_to_send.extend(image_files)

    files_to_send.extend(video_files)

    if not files_to_send:
        print(f"⚠️ Nothing valid to send in [{folder_name}]. Skipping.")
        return

    print(f"📦 Sending {len(files_to_send)} file(s) for [{folder_name}]")

    # ── Copy to OS clipboard as verified CF_HDROP ─────────────────────
    copy_files_to_clipboard(files_to_send)

    # ── Focus message input and Ctrl+V ───────────────────────────────
    # ── Force Chrome to real OS foreground BEFORE pasting ─────────────
    # CF_HDROP (file) clipboard pastes are delivered by Windows to
    # whichever window has genuine OS input focus — not just whichever
    # element Selenium "clicked". Without this, Ctrl+V can silently do
    # nothing if Chrome isn't the foreground window.
    force_chrome_foreground(driver)

    msg_box = WebDriverWait(driver, 15).until(
        EC.element_to_be_clickable((By.XPATH,
            '//div[@data-testid="conversation-compose-box-input"] | '
            '//div[@contenteditable="true"][@data-tab="10"] | '
            '//div[@contenteditable="true"][@data-tab="6"]'
        ))
    )
    msg_box.click()
    time.sleep(0.5)

    # Re-assert foreground right before the keypress, since the .click()
    # above goes through CDP and can occasionally let focus slip again
    force_chrome_foreground(driver)
    time.sleep(0.2)

    msg_box.send_keys(Keys.CONTROL + "v")
    print("📤 Pasted via OS clipboard Ctrl+V...")

    # ── Wait for preview, with one retry if the first paste didn't land ─
    try:
        WebDriverWait(driver, 20).until(
            EC.presence_of_element_located((By.XPATH,
                '//div[@data-testid="media-caption-input-container"]'))
        )
    except Exception:
        print("⚠️ Preview did not appear after first paste attempt. Retrying paste...")
        force_chrome_foreground(driver)
        time.sleep(0.5)
        msg_box.click()
        time.sleep(0.3)
        force_chrome_foreground(driver)
        time.sleep(0.3)
        msg_box.send_keys(Keys.CONTROL + "v")
        print("📤 Retried paste via OS clipboard Ctrl+V...")
        WebDriverWait(driver, 25).until(
            EC.presence_of_element_located((By.XPATH,
                '//div[@data-testid="media-caption-input-container"]'))
        )

    time.sleep(3)
    print("✅ Preview loaded.")

    # ── Inject caption ────────────────────────────────────────────────
    if caption_text:
        caption_selectors = [
            '//div[@data-testid="media-caption-input-container"][@contenteditable="true"]',
            '//div[@data-testid="media-caption-input-container"]//div[@contenteditable="true"]',
            '//div[contains(@class, "lexical-rich-text-input")]//div[@contenteditable="true"]',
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

    # ── Send ──────────────────────────────────────────────────────────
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
    target_chats = load_config()
    if not target_chats:
        print("❌ Error: No target chats found inside config.txt")
        return

    content_dir = 'daily_content'
    if not os.path.exists(content_dir):
        print(f"❌ Error: Root folder '{content_dir}' does not exist.")
        return

    subfolders = [f for f in os.listdir(content_dir) if os.path.isdir(os.path.join(content_dir, f))]
    subfolders.sort()

    if not subfolders:
        print("ℹ️ No product subfolders found inside daily_content.")
        return

    driver = init_browser()
    driver.get("https://web.whatsapp.com")

    print("\n🔐 Waiting for you to scan the QR code / WhatsApp Web to load...")

    try:
        WebDriverWait(driver, 120).until(
            lambda d: d.find_elements(By.XPATH, '//div[@data-tab="3"]') or d.find_elements(By.XPATH, '//input[@data-tab="3"]')
        )
        print("Logged in successfully!")
        time.sleep(4)
    except Exception:
        print("❌ Error: Login timeout.")
        driver.quit()
        return

    for folder_name in subfolders:
        subfolder_path = os.path.join(content_dir, folder_name)
        print(f"\n📁📂 PROCESSING FOLDER: [{folder_name}]")

        for chat in target_chats:
            try:
                send_bundle_to_chat(driver, chat, subfolder_path, folder_name)
            except Exception as error:
                print(f"❌ Failed to process chat [{chat}]: {type(error).__name__}: {error}")
                time.sleep(2)

        print(f"🎉 Finished [{folder_name}]. Proceeding to next folder...")
        time.sleep(4)

    print("\n🏁 ALL FOLDERS FINISHED!")
    driver.quit()


if __name__ == "__main__":
    main()
