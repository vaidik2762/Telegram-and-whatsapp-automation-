import sys
import os
from datetime import datetime, timedelta
from pywebview_message_automation import get_db_path, get_photos_dir, load_config

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------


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
from whatsapp_run import send_from_folders
from whatsapp_run_for_chanal import send_from_folders as send_from_folders_channel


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
        if title:
            return f"{title}\nout of stock"
        return "out of stock"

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
        # Only consider WhatsApp-enabled messages
        if not message.get("use_whatsapp"):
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
    print("Calling send_from_folders()...")
    print("=" * 60)

    if config.get("TARGET_CHATS") != "":
        send_from_folders(folder_caption_dict, DEFAULT_CAPTION)
    else:
        print("TARGET_CHATS is empty in config. Skipping send to grpup. Sending to channel.")
    send_from_folders_channel(folder_caption_dict, DEFAULT_CAPTION)

    print("Done.")


if __name__ == "__main__":
    main()
