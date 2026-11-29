import importlib.util
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "pywebview_message_automation.py"

webview_stub = types.SimpleNamespace(
    create_window=lambda *args, **kwargs: None,
    start=lambda *args, **kwargs: None,
)
sys.modules.setdefault("webview", webview_stub)

spec = importlib.util.spec_from_file_location("pywebview_message_automation", MODULE_PATH)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def test_build_testing_vbs_content_includes_schedule_times():
    content = module.build_testing_vbs_content(
        ["09:30:00", "12:00:00"],
        r"C:\Users\Test\AppData\Local\AutoMessage_vaidik\tools",
    )

    assert 'targetTimes = Array("09:30", "12:00")' in content
    assert "telegram_main_runner.exe" in content
    assert "whatsapp_main_runner.exe" in content


def test_update_settings_config_rejects_non_16_char_cell():
    api = module.Api()
    result = api.update_settings_config({"cell": "abc"})

    assert result["success"] is False
    assert "16 characters" in result["error"]
