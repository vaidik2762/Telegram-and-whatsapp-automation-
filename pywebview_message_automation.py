import webview
import os
import sys
import sqlite3
import db_setup as database
import shutil
import json
import time
import base64
import mimetypes
import re
import uuid
import subprocess



APP_NAME = "AutoMessage_vaidik"  # change this once, used everywhere

def get_resource_path(relative_path: str) -> str:
    """
    Returns path to a READ-ONLY resource bundled inside the .exe.
    
    Why: PyInstaller extracts bundled files to a temp folder (sys._MEIPASS)
    at runtime. In development (running .py directly), files are in the
    same folder as your script. This function handles BOTH cases.
    
    Use for: template.db, seed photos, helper .exe files, default config.
    NEVER write to a path returned by this function.
    """
    if hasattr(sys, '_MEIPASS'):
        # Running as a frozen .exe — files are in the temp extraction folder
        base = sys._MEIPASS
    else:
        # Running as a normal .py script in development
        base = os.path.dirname(os.path.abspath(__file__))
    
    return os.path.join(base, relative_path)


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

def resource_path(relative_path):
    """ Get absolute path to resource, works for dev and for PyInstaller .exe """
    try:
        base_path = sys._MEIPASS  # PyInstaller's temp extraction folder
    except AttributeError:
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)



def get_default_config() -> dict:
    return {
        "TELEGRAM_BOT_TOKEN": "8602467692:AAE1W0YFC3uzIq4LiKNkLA3y8B__X7sbnZA",
        "TELEGRAM_CHANNEL_ID": "@XYZ_RUTVIK",
        "TARGET_CHANNELS": "Vaidik_testing",
        "TARGET_CHATS": "Testing",
        "cell": "26lS1ATn0LMfsgAh",
    }


def first_run_setup():
    """
    Copies all required files from the PyInstaller bundle to AppData on
    first run. Safe to call on every startup — skips files that already exist.
    
    Why we copy instead of using bundle files directly:
    - Bundle files (sys._MEIPASS) are read-only and deleted when app closes
    - Database and photos MUST be writable and persistent
    - We want all user data in one predictable location (AppData)
    """
    
    # --- 1. Database (Case B: pre-seeded template) ---
    db_dest = os.path.join(get_app_dir("data"), "data.db")
    if not os.path.exists(db_dest):
        db_src = get_resource_path("data.db")
        shutil.copy2(db_src, db_dest)
        print(f"[setup] Copied database to {db_dest}")
    
    # --- 2. Photos folder (with subfolders) ---
    # Copies entire photos/ tree from bundle → AppData\photos\
    # Only copies if destination doesn't exist yet (first run)
    photos_dest = get_app_dir("photos")
    photos_src  = get_resource_path("photos")
    
    if os.path.exists(photos_src):
        for root, dirs, files in os.walk(photos_src):
            # Figure out the relative path inside photos/
            rel = os.path.relpath(root, photos_src)
            dest_folder = os.path.join(photos_dest, rel)
            os.makedirs(dest_folder, exist_ok=True)
            
            for file in files:
                dest_file = os.path.join(dest_folder, file)
                if not os.path.exists(dest_file):  # don't overwrite if user changed it
                    shutil.copy2(os.path.join(root, file), dest_file)
        print(f"[setup] Photos folder ready at {photos_dest}")
    
    # --- 3. Helper .exe files ---
    tools_dest = get_app_dir("tools")
    for exe_name in ["telegram_main_runner.exe", "whatsapp_main_runner.exe"]:
        dest_file = os.path.join(tools_dest, exe_name)
        if not os.path.exists(dest_file):
            src_file = get_resource_path(exe_name)
            if os.path.exists(src_file):
                shutil.copy2(src_file, dest_file)
                print(f"[setup] Copied {exe_name} to {tools_dest}")

    testing_vbs_src = get_resource_path("testing.vbs")
    testing_vbs_dest = os.path.join(tools_dest, "testing.vbs")
    if os.path.exists(testing_vbs_src):
        shutil.copy2(testing_vbs_src, testing_vbs_dest)
        print(f"[setup] Copied testing.vbs to {testing_vbs_dest}")
    
    # --- 4. Config file ---
    config_dest = os.path.join(get_app_dir(), "config.json")
    if not os.path.exists(config_dest):
        default_config = get_default_config()
        with open(config_dest, "w") as f:
            json.dump(default_config, f, indent=2)
        print(f"[setup] Created default config at {config_dest}")

    sync_testing_vbs_script()


def get_startup_folder() -> str:
    appdata = os.environ.get("APPDATA") or os.path.join(os.environ.get("USERPROFILE", ""), "AppData", "Roaming")
    startup_dir = os.path.join(appdata, "Microsoft", "Windows", "Start Menu", "Programs", "Startup")
    os.makedirs(startup_dir, exist_ok=True)
    return startup_dir


def build_testing_vbs_content(schedule_times, tools_dir: str = None) -> str:
    tools_dir = tools_dir or get_app_dir("tools")
    telegram_path = os.path.join(tools_dir, "telegram_main_runner.exe").replace("\\", "\\\\")
    whatsapp_path = os.path.join(tools_dir, "whatsapp_main_runner.exe").replace("\\", "\\\\")

    normalized_times = []
    for item in schedule_times or []:
        if isinstance(item, dict):
            time_value = item.get("time")
        else:
            time_value = item
        if isinstance(time_value, str):
            value = time_value.strip()
            if value:
                parts = value.split(":")
                if len(parts) >= 2:
                    normalized_times.append(f"{parts[0].zfill(2)}:{parts[1].zfill(2)}")

    unique_times = []
    for value in normalized_times:
        if value not in unique_times:
            unique_times.append(value)

    target_array = ", ".join(f'"{value}"' for value in unique_times) if unique_times else '"09:00"'

    return f'''Dim shell
Set shell = CreateObject("WScript.Shell")

Dim toolFolder
toolFolder = "{tools_dir}"

Dim targetTimes
targetTimes = Array({target_array})

Dim lastRun
lastRun = ""

Do
    Dim h, m
    h = Hour(Now)
    m = Minute(Now)

    Dim currentHour, currentMinute, currentTotal
    currentHour = h
    currentMinute = m
    currentTotal = (currentHour * 60) + currentMinute

    Dim i
    For i = 0 To UBound(targetTimes)
        Dim targetTime
        targetTime = targetTimes(i)

        Dim parts
        parts = Split(targetTime, ":")
        Dim targetHour, targetMinute, targetTotal
        targetHour = CInt(parts(0))
        targetMinute = CInt(parts(1))
        targetTotal = (targetHour * 60) + targetMinute

        If Abs(currentTotal - targetTotal) <= 2 And lastRun <> Date() & "|" & targetTime Then
            shell.CurrentDirectory = toolFolder
            shell.Run """{telegram_path}""", 0, False
            WScript.Sleep 1000
            shell.Run """{whatsapp_path}""", 0, False
            lastRun = Date() & "|" & targetTime
        End If
    Next

    WScript.Sleep 30000
Loop
'''


def sync_testing_vbs_script(schedule_times=None):
    if schedule_times is None:
        schedule_times = database.get_all_task_schedule_times(get_db_path())

    tools_dir = get_app_dir("tools")
    tools_path = os.path.join(tools_dir, "testing.vbs")
    startup_path = os.path.join(get_startup_folder(), "testing.vbs")

    content = build_testing_vbs_content(schedule_times, tools_dir)
    with open(tools_path, "w", encoding="utf-8") as f:
        f.write(content)

    with open(startup_path, "w", encoding="utf-8") as f:
        f.write(content)

    print(f"[setup] Updated launcher script at {tools_path} and {startup_path}")
    return tools_path


# --- Database ---

def get_db_path() -> str:
    return os.path.join(get_app_dir("data"), "data.db")

def get_db_connection() -> sqlite3.Connection:
    """Returns a SQLite connection to the live (writable) database."""
    conn = sqlite3.connect(get_db_path())
    conn.row_factory = sqlite3.Row   # lets you access columns by name: row["name"]
    conn.execute("PRAGMA journal_mode=WAL")  # prevents "database is locked" errors
    return conn


# --- Photos ---

def get_photos_dir(subfolder: str = "") -> str:
    """
    Returns the writable photos folder (or a specific subfolder).
    Example: get_photos_dir("captured") → AppData\YourApp\photos\captured\
    """
    return get_app_dir(os.path.join("photos", subfolder) if subfolder else "photos")

def save_photo(image_data, filename: str, subfolder: str = "") -> str:
    """
    Saves a photo to the correct AppData folder.
    image_data: bytes, numpy array (cv2), or PIL Image
    Returns: full path where the photo was saved
    """
    dest_dir = get_photos_dir(subfolder)
    os.makedirs(dest_dir, exist_ok=True)
    dest_path = os.path.join(dest_dir, filename)
    
    # Handle different image types
    if isinstance(image_data, str) and image_data.startswith("data:"):
        header, encoded = image_data.split(",", 1)
        image_bytes = base64.b64decode(encoded)

        with open(dest_path, "wb") as f:
            f.write(image_bytes)
    else:
        # cv2 / numpy array
        import cv2
        cv2.imwrite(dest_path, image_data)
    
    return dest_path


def get_message_folder_path(folder_name: str):
    """Resolve a stored folder name to a real filesystem path."""
    if not folder_name:
        return None
    if os.path.isabs(folder_name):
        return folder_name
    return get_photos_dir(folder_name)


def delete_message_folder(folder_name: str):
    """Delete all files in a message folder and remove the folder itself."""
    folder_path = get_message_folder_path(folder_name)
    if not folder_path or not os.path.isdir(folder_path):
        return

    for item in os.listdir(folder_path):
        item_path = os.path.join(folder_path, item)
        if os.path.isdir(item_path):
            shutil.rmtree(item_path)
        else:
            os.remove(item_path)
    os.rmdir(folder_path)


# --- Config ---

def load_config() -> dict:
    config_path = os.path.join(get_app_dir(), "config.json")
    with open(config_path, "r") as f:
        return json.load(f)

def save_config(config: dict):
    config_path = os.path.join(get_app_dir(), "config.json")
    with open(config_path, "w") as f:
        json.dump(config, f, indent=2)


# --- Helper .exe path ---

def get_tool_path(exe_name: str) -> str:
    """Returns full path to a helper .exe in the tools folder."""
    return os.path.join(get_app_dir("tools"), exe_name)


def _collect_image_files(folder_path: str) -> list:
    """Return image files from a folder as a list of base64 data URLs."""
    if not folder_path or not os.path.isdir(folder_path):
        return []

    image_extensions = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".tif", ".tiff"}
    images = []

    for root, _, files in os.walk(folder_path):
        for filename in sorted(files):
            ext = os.path.splitext(filename)[1].lower()
            if ext in image_extensions:
                image_path = os.path.join(root, filename)
                mime_type, _ = mimetypes.guess_type(image_path)
                if not mime_type:
                    mime_type = "application/octet-stream"

                with open(image_path, "rb") as image_file:
                    encoded = base64.b64encode(image_file.read()).decode("utf-8")

                images.append(f"data:{mime_type};base64,{encoded}")

    return images


def format_message_row(message_row: dict) -> dict:
    """Convert a database row into the structure expected by the UI."""
    if not isinstance(message_row, dict):
        return message_row

    formatted_row = dict(message_row)

    folder_name = formatted_row.get("folder_name")
    if isinstance(folder_name, str) and folder_name:
        if os.path.isabs(folder_name):
            folder_path = folder_name
            display_name = os.path.basename(folder_name.rstrip("\\/"))
        else:
            folder_path = get_photos_dir(folder_name)
            display_name = folder_name
        formatted_row["folder_name"] = display_name
        formatted_row["images"] = _collect_image_files(folder_path)
    else:
        formatted_row["folder_name"] = ""
        formatted_row["images"] = []

    formatted_row["whatsapp"] = bool(int(formatted_row.get("use_whatsapp", 0) or 0))
    formatted_row["telegram"] = bool(int(formatted_row.get("use_telegram", 0) or 0))

    times = database.get_schedule_times_for_message(formatted_row.get("id"), get_db_path())
    formatted_row["times"] = [":".join(t["time"].split(':')[:2]) for t in times] if times else []
    
    formatted_row.pop("use_whatsapp", None)
    formatted_row.pop("use_telegram", None)
    return formatted_row


def format_messages_for_ui(messages: list) -> list:
    return [format_message_row(message) for message in messages]




def build_message_folder_name(title=None, description=None):
    """Create a folder name from the title/description using the requested pattern."""
    base_text = (title or description or "message").strip()
    if not base_text:
        base_text = "message"

    cleaned = re.sub(r"\s+", "_", base_text[:10])
    cleaned = re.sub(r"[^A-Za-z0-9]+", "_", cleaned).strip("_")
    if not cleaned:
        cleaned = "message"

    timestamp = time.strftime("%Y%m%d_%H%M%S")
    return f"{cleaned.lower()}_{timestamp}"


class Api:
    def callpython(self):
        print("callpython called")
        return "Python function called successfully."
    
    def add_time(self, time_value):
        print(f"Creating new task schedule time: {time_value}")
        if isinstance(time_value, str):
            parts = time_value.split(':')
            if len(parts) == 2:
                time_value = f"{parts[0]}:{parts[1]}:00"
        database.add_task_schedule_time(time_value, get_db_path())
        sync_testing_vbs_script()
        print(f"Task schedule time created: {time_value}")
        return f"Task schedule time created: {time_value}"
    
    def get_task_schedule_times(self):
        result = database.get_all_task_schedule_times(get_db_path())
        formatted_result = []
        for item in result:
            if isinstance(item, dict):
                new_item = dict(item)
                time_value = new_item.get("time")
                if isinstance(time_value, str) and len(time_value) >= 5:
                    new_item["time"] = time_value[:5]
                formatted_result.append(new_item)
            else:
                formatted_result.append(item)

        print(f"Retrieved task schedule times: {formatted_result}")
        return formatted_result

    def update_task_schedule_time(self, time_id, new_time):
        print(f"Updating task schedule time for ID {time_id} to {new_time}")

        if isinstance(new_time, str):
            parts = new_time.split(':')
            if len(parts) == 2:
                new_time = f"{parts[0]}:{parts[1]}:00"

        database.update_task_schedule_time(time_id, new_time, get_db_path())
        sync_testing_vbs_script()
        print(f"Task schedule time updated for ID {time_id} to {new_time}.")
        return f"Task schedule time updated for ID {time_id} to {new_time}."

    def delete_task_schedule_time(self, time_id):
        print(f"Deleting task schedule time with ID {time_id}")
        try:
            database.delete_task_schedule_time(time_id, get_db_path())
            sync_testing_vbs_script()
            print(f"Task schedule time with ID {time_id} deleted.")
            return {"success": True, "message": f"Task schedule time with ID {time_id} deleted."}
        except ValueError as exc:
            print(f"Unable to delete task schedule time with ID {time_id}: {exc}")
            return {"success": False, "error": str(exc)}

    def get_settings_config(self):
        try:
            config = load_config()
        except (FileNotFoundError, json.JSONDecodeError, OSError) as exc:
            print(f"Unable to load settings config: {exc}")
            config = {}

        defaults = get_default_config()
        return {
            key: config.get(key, defaults[key])
            for key in defaults
        }

    def update_settings_config(self, payload=None):
        if not isinstance(payload, dict):
            payload = {}

        if "cell" in payload:
            cell_value = str(payload["cell"]).strip()
            if len(cell_value) != 16:
                return {"success": False, "error": "Cell must be exactly 16 characters."}
            payload["cell"] = cell_value

        try:
            current_config = load_config()
        except (FileNotFoundError, json.JSONDecodeError, OSError) as exc:
            print(f"Unable to load settings config before update: {exc}")
            current_config = {}

        defaults = get_default_config()
        merged_config = {}
        for key in defaults:
            if key in payload:
                merged_config[key] = payload[key]
            elif key in current_config:
                merged_config[key] = current_config[key]
            else:
                merged_config[key] = defaults[key]

        save_config(merged_config)
        return {"success": True, "config": merged_config}

    def add_message(self, payload=None, folder_name=None, description=None, use_whatsapp=None, use_telegram=None, title=None, price=None, out_of_stock=None, images=None, times=None):
        if isinstance(payload, dict):
            data = payload
        else:
            data = {
                "folder_name": folder_name,
                "description": description,
                "use_whatsapp": use_whatsapp,
                "use_telegram": use_telegram,
                "title": title,
                "price": price,
                "out_of_stock": out_of_stock,
                "images": images,
                "times": times,
            }

        description_value = data.get("description")
        use_whatsapp_value = bool(data.get("whatsapp", data.get("use_whatsapp", False)))
        use_telegram_value = bool(data.get("telegram", data.get("use_telegram", False)))
        title_value = data.get("title")
        price_value = data.get("price")
        out_of_stock_value = bool(data.get("out_of_stock", False))
        images_value = data.get("images") or []
        times_value = data.get("times") or []

        folder_name_value = build_message_folder_name(title_value, description_value)
        os.makedirs(get_photos_dir(folder_name_value), exist_ok=True)

        if isinstance(images_value, str):
            images_value = [images_value]

        for image_data in images_value:
            if not image_data:
                continue
            filename = f"{uuid.uuid4().hex}.jpg"
            save_photo(image_data, filename, folder_name_value)

        message_id = database.add_message(
            folder_name_value,
            use_whatsapp_value,
            use_telegram_value,
            description_value,
            title_value,
            price_value,
            out_of_stock_value,
            get_db_path(),
        )

        database.link_message_to_times(message_id, times_value, get_db_path())

        print(f"Message added successfully with id={message_id}, folder={folder_name_value}")
        return {
            "success": True,
            "message_id": message_id,
            "folder_name": folder_name_value,
        }

    def update_message(self, message_id=None, payload=None, folder_name=None, description=None, use_whatsapp=None, use_telegram=None, title=None, price=None, out_of_stock=None, images=None, times=None):
        if isinstance(payload, dict):
            data = payload
        else:
            data = {
                "id": message_id,
                "folder_name": folder_name,
                "description": description,
                "use_whatsapp": use_whatsapp,
                "use_telegram": use_telegram,
                "title": title,
                "price": price,
                "out_of_stock": out_of_stock,
                "images": images,
                "times": times,
            }

        message_id = int(data.get("id") or message_id or 0)
        if not message_id:
            return {"success": False, "error": "Message id is required"}

        existing_message = database.get_message_by_id(message_id, get_db_path())
        if not existing_message:
            return {"success": False, "error": "Message not found"}

        description_value = data.get("description")
        use_whatsapp_value = bool(data.get("whatsapp", data.get("use_whatsapp", bool(int(existing_message.get("use_whatsapp", 0) or 0)))))
        use_telegram_value = bool(data.get("telegram", data.get("use_telegram", bool(int(existing_message.get("use_telegram", 0) or 0)))))
        title_value = data.get("title")
        price_value = data.get("price")
        out_of_stock_value = bool(data.get("out_of_stock", False))
        images_value = data.get("images") or []
        times_value = data.get("times") or []

        folder_name_value = data.get("folder_name") or existing_message.get("folder_name") or build_message_folder_name(title_value, description_value)
        if isinstance(images_value, str):
            images_value = [images_value]

        if existing_message.get("folder_name"):
            delete_message_folder(existing_message.get("folder_name"))
        os.makedirs(get_photos_dir(folder_name_value), exist_ok=True)

        for image_data in images_value:
            if not image_data:
                continue
            filename = f"{uuid.uuid4().hex}.jpg"
            save_photo(image_data, filename, folder_name_value)

        database.update_message(
            message_id,
            folder_name_value,
            use_whatsapp_value,
            use_telegram_value,
            description_value,
            title_value,
            price_value,
            out_of_stock_value,
            get_db_path(),
        )

        database.delete_message_schedule_times(message_id, get_db_path())
        database.link_message_to_times(message_id, times_value, get_db_path())

        print(f"Message updated successfully with id={message_id}, folder={folder_name_value}")
        return {
            "success": True,
            "message_id": message_id,
            "folder_name": folder_name_value,
        }

    def delete_message(self, message_id):
        message_id = int(message_id or 0)
        if not message_id:
            return {"success": False, "error": "Message id is required"}

        existing_message = database.get_message_by_id(message_id, get_db_path())
        if existing_message:
            folder_name = existing_message.get("folder_name")
            if folder_name:
                delete_message_folder(folder_name)

        database.delete_message(message_id, get_db_path())

        print(f"Message deleted successfully with id={message_id}")
        return {"success": True, "message_id": message_id}

    def get_all_messages(self):
        result = format_messages_for_ui(database.get_all_messages(get_db_path()))
        # print(f"Retrieved messages: {result}")
        return result

    def check_google_sheet(self):
        config = load_config()
        cell = config.get('cell', 'A1')
        try:
            value = get_cell_value("1KF8ygdwJ_aVO7Tz5D6ME6cdZYrDhm952PJNe2ovoVCQ", cell, sheet_name="Sheet1")
            if int(value) == 1:
                print("✅ Google Sheet check passed.")
                return True
            else:
                print("❌ Google Sheet check failed.")
                return False
        except Exception as e:
            print(f"❌ Error fetching cell value from Google Sheet: {e}")
            return False

    def greet(self, name): 
        return f'Hello, {name}'

    def run_whatsapp(self):
        subprocess.run([get_tool_path("whatsapp_main_runner.exe")], cwd=get_app_dir("tools"))
        return "WhatsApp automation completed."

    def run_telegram(self):
        subprocess.run([get_tool_path("telegram_main_runner.exe")], cwd=get_app_dir("tools"))
        return "Telegram automation completed."

from get_data_google import get_cell_value

if __name__ == "__main__":
    print("program started")
    try:
        load_config()  # Ensure config file exists
    except Exception as e:
        print(f"Error loading config: {e}. Running first-run setup.")
        first_run_setup()  # If config is missing, do first-run setup

    print("first run setup completed")
    
    database.ensure_database(get_db_path())  # Ensure database exists and is initialized

    # Set WebView2 data folder to AppData instead of next to the .exe
    appdata_path = os.path.join(os.environ['LOCALAPPDATA'], APP_NAME, 'WebView2')
    os.makedirs(appdata_path, exist_ok=True)

    api = Api()
    win = webview.create_window(APP_NAME, get_resource_path('automessage.html'), js_api=api, maximized=True, resizable=True, frameless=False, confirm_close=False)
    # webview.start(storage_path=appdata_path, debug=True)
    webview.start(storage_path=appdata_path)