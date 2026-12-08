import copy
import ctypes
import json
import logging
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

if os.name == "nt":
    import winreg
else:
    winreg = None

APP_NAME = "AceChess Wiki"
APP_VERSION = "2.3.0"
WEB_BASE_URL = "https://covuonggia.vercel.app"
GITHUB_RELEASES_API = "https://api.github.com/repos/LuanLuftwaffe/acechess-wiki-app/releases/latest"
GITHUB_RELEASES_PAGE = "https://github.com/LuanLuftwaffe/acechess-wiki-app/releases"

APPDATA_DIR = Path(os.environ.get("APPDATA", str(Path.home()))) / "AceChess_Wiki"
WEBVIEW2_DIR = APPDATA_DIR / "webview2"
SETTINGS_FILE = APPDATA_DIR / "settings.json"
LOG_FILE = APPDATA_DIR / "desktop.log"

STARTUP_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
STARTUP_VALUE_NAME = "AceChessWikiDesktop"

_LEGACY_ROUTE_MAP = {
    "/explore/hero-sulie": "/explore/hero-catalog",
    "/explore/equipment": "/explore/equipment-catalog",
    "/diamond-frenzy": "/modes/diamond-frenzy",
    "/draw": "/analysis/draw",
}

NAV_GROUPS = [
    {
        "id": "guides",
        "icon": "compass",
        "vi": "Nhập Môn",
        "en": "Guides",
        "items": [
            {"path": "/guide?tab=basic", "vi": "Lối Chơi & Quy Tắc", "en": "Gameplay & Rules"},
            {"path": "/guide?tab=onboarding", "vi": "Cẩm Nang Nhập Môn", "en": "Beginner Guide"},
            {"path": "/mechanics", "vi": "Từ Điển Cơ Chế", "en": "Mechanics Glossary"},
            {"path": "/starter-lineups", "vi": "Đội Hình Làm Quen", "en": "Starter Lineups"},
            {"path": "/giftcode", "vi": "Giftcode", "en": "Gift Codes"},
            {"path": "/minigame", "vi": "Minigame Tân Thủ", "en": "Beginner Minigame"},
        ],
    },
    {
        "id": "lineups",
        "icon": "flag",
        "vi": "Đội Hình & Meta",
        "en": "Lineups & Meta",
        "items": [
            {"path": "/lineups", "vi": "Sao Chép Mã Đội Hình", "en": "Copy Lineup Codes"},
            {"path": "/tier-list?tab=explore", "vi": "BXH Chung", "en": "Overall Tier List"},
            {"path": "/tier-list?tab=equipments", "vi": "BXH Trang Bị", "en": "Equipment Tier List"},
            {"path": "/tier-list?tab=commanders", "vi": "Tier List Kỳ Thủ", "en": "Chessplayer Tier List"},
            {"path": "/tier-list?tab=heros", "vi": "BXH Tướng", "en": "Hero Tier List"},
            {"path": "/tier-list?tab=talents", "vi": "BXH Thiên Phú", "en": "Talent Tier List"},
            {"path": "/tier-list?tab=combo", "vi": "Combo Tướng + Trang bị", "en": "Hero + Equip Combos"},
        ],
    },
    {
        "id": "gallery",
        "icon": "book",
        "vi": "Bách Khoa Toàn Thư",
        "en": "Gallery",
        "items": [
            {"path": "/explore/hero-catalog", "vi": "Tướng", "en": "Heroes"},
            {"path": "/explore/equipment-catalog", "vi": "Trang Bị", "en": "Equipment"},
            {"path": "/explore/talent-catalog", "vi": "Thiên Phú", "en": "Talents"},
            {"path": "/explore/effect-catalog", "vi": "Thẻ Hiệu Ứng", "en": "Effect Cards"},
            {"path": "/players", "vi": "Hồ Sơ Kỳ Thủ", "en": "Chessplayers"},
            {"path": "/achievements", "vi": "Bảng Thành Tựu", "en": "Achievements"},
        ],
    },
    {
        "id": "tools",
        "icon": "wrench",
        "vi": "Công Cụ",
        "en": "Tools",
        "items": [
            {"path": "/team-builder", "vi": "Xây đội hình", "en": "Team Builder"},
            {"path": "/guide-builder", "vi": "Tạo Cẩm Nang", "en": "Guide Builder"},
            {"path": "/tier-builder", "vi": "Tạo Bảng Xếp Hạng", "en": "Tier Maker"},
            {"path": "/dream-deck", "vi": "Bộ Bài Trang Chu", "en": "Dream Deck"},
            {"path": "/analysis/equipment-value", "vi": "Định Giá Trang Bị", "en": "Equipment Value"},
            {"path": "/analysis/dps", "vi": "Thử Sát Thương (DPS)", "en": "DPS Calculator"},
            {"path": "/analysis/draw", "vi": "Mô Phỏng Rút Thẻ", "en": "Draw Simulator"},
        ],
    },
    {
        "id": "modes",
        "icon": "flame",
        "vi": "Chế Độ",
        "en": "Modes",
        "items": [
            {"path": "/modes/diamond-frenzy", "vi": "Cuồng Triều Kim Cương", "en": "Diamond Frenzy"},
            {"path": "/modes/diamond-frenzy?tab=ranking-packs", "vi": "BXH Gói Khởi Đầu", "en": "Starter Pack Ranking"},
        ],
    },
]

DEFAULT_SETTINGS = {
    "theme": "system",  # "light" | "dark" | "system"
    "language": "vi",   # "vi" | "en"
    "default_route": "/",
    "expanded_groups": [],
    "close_action": "smart",  # "smart" | "tray" | "exit"
    "auto_start": False,
    "bubble_enabled_on_start": True,
    "bubble_pinned": True,
    "widget_opacity": 92,
    "auto_check_updates": True,
    "ignored_update_version": "",
    "hotkeys": {
        "toggle_overlay": "Alt+Q",
        "toggle_main": "Alt+Shift+W",
        "toggle_bubble": "Alt+Shift+B",
    },
    "window_bounds": {
        "x": None,
        "y": None,
        "width": 1280,
        "height": 820,
        "maximized": False,
    },
    "bubble_pos": {
        "x": None,
        "y": None,
    },
    "widget_bounds": {
        "x": None,
        "y": None,
        "width": 460,
        "height": 760,
    },
}


def setup_logging() -> logging.Logger:
    """Configure local file logging under APPDATA_DIR."""
    APPDATA_DIR.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("acechess_desktop")
    if not logger.handlers:
        logger.setLevel(logging.INFO)
        fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
        try:
            fh = logging.FileHandler(LOG_FILE, encoding="utf-8")
            fh.setFormatter(fmt)
            logger.addHandler(fh)
        except Exception:
            pass
    return logger


LOGGER = setup_logging()


def normalize_route(path: str) -> str:
    if not path or not isinstance(path, str):
        return "/"
    return _LEGACY_ROUTE_MAP.get(path, path)


def build_wiki_url(path: str, lang: str = "vi") -> str:
    """Build full covuonggia.vercel.app URL preserving existing query params and syncing lang."""
    clean_path = normalize_route(path)
    if clean_path.startswith(("http://", "https://")):
        parsed = urllib.parse.urlsplit(clean_path)
    else:
        rel = "/" + clean_path.lstrip("/")
        parsed = urllib.parse.urlsplit(WEB_BASE_URL + ("" if rel == "/" else rel))

    q_items = [(k, v) for (k, v) in urllib.parse.parse_qsl(parsed.query, keep_blank_values=True) if k != "lang"]
    q_items.append(("lang", "en" if lang == "en" else "vi"))
    new_query = urllib.parse.urlencode(q_items)
    return urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, parsed.path or "/", new_query, parsed.fragment))


def _deep_merge(base: dict, override: dict) -> dict:
    result = copy.deepcopy(base)
    if not isinstance(override, dict):
        return result
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(result.get(k), dict):
            result[k] = _deep_merge(result[k], v)
        else:
            result[k] = v
    return result


def load_settings() -> dict:
    """Load persisted desktop settings, falling back safely to defaults."""
    APPDATA_DIR.mkdir(parents=True, exist_ok=True)
    if SETTINGS_FILE.is_file():
        try:
            raw = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
            merged = _deep_merge(DEFAULT_SETTINGS, raw)
            if merged.get("theme") not in ("light", "dark", "system"):
                merged["theme"] = "system"
            if merged.get("language") not in ("vi", "en"):
                merged["language"] = "vi"
            if merged.get("close_action") not in ("smart", "tray", "exit"):
                merged["close_action"] = "smart"
            if not isinstance(merged.get("expanded_groups"), list):
                merged["expanded_groups"] = []
            merged["default_route"] = normalize_route(merged.get("default_route", "/"))
            merged["widget_opacity"] = max(30, min(100, int(merged.get("widget_opacity", 92))))
            return merged
        except Exception as ex:
            LOGGER.warning("Failed to load settings.json, using defaults: %s", ex)
    return copy.deepcopy(DEFAULT_SETTINGS)


def save_settings(settings: dict) -> bool:
    """Persist settings dictionary atomically to disk."""
    try:
        APPDATA_DIR.mkdir(parents=True, exist_ok=True)
        tmp = SETTINGS_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(settings, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(SETTINGS_FILE)
        return True
    except Exception as ex:
        LOGGER.error("Failed to save settings.json: %s", ex)
        return False


def is_windows_dark_theme() -> bool:
    """Detect Windows Apps dark/light preference via registry."""
    if winreg is None:
        return True
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
        ) as key:
            val, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
            return int(val) == 0
    except Exception:
        return True


def resolve_effective_theme(theme_setting: str) -> str:
    if theme_setting == "light":
        return "light"
    if theme_setting == "dark":
        return "dark"
    return "dark" if is_windows_dark_theme() else "light"


def get_executable_path() -> str:
    if getattr(sys, "frozen", False):
        return str(Path(sys.executable).resolve())
    return str(Path(__file__).resolve().parent / "app.py")


def get_startup_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{Path(sys.executable).resolve()}"'
    py_exe = Path(sys.executable).resolve()
    pyw_exe = py_exe.with_name("pythonw.exe")
    launcher = pyw_exe if pyw_exe.is_file() else py_exe
    script = Path(__file__).resolve().parent / "app.py"
    return f'"{launcher}" "{script}"'


def set_auto_start(enabled: bool) -> bool:
    """Enable or disable Windows Run-at-Startup registry entry."""
    if winreg is None:
        return False
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            STARTUP_REG_PATH,
            0,
            winreg.KEY_SET_VALUE | winreg.KEY_QUERY_VALUE,
        ) as key:
            if enabled:
                winreg.SetValueEx(key, STARTUP_VALUE_NAME, 0, winreg.REG_SZ, get_startup_command())
            else:
                try:
                    winreg.DeleteValue(key, STARTUP_VALUE_NAME)
                except FileNotFoundError:
                    pass
        return True
    except Exception as ex:
        LOGGER.error("Failed to update Windows auto-start registry: %s", ex)
        return False


def get_auto_start() -> bool:
    if winreg is None:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, STARTUP_REG_PATH, 0, winreg.KEY_QUERY_VALUE) as key:
            winreg.QueryValueEx(key, STARTUP_VALUE_NAME)
            return True
    except FileNotFoundError:
        return False
    except Exception:
        return False


MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

_SPECIAL_VKS = {
    "SPACE": 0x20,
    "TAB": 0x09,
    "ENTER": 0x0D,
    "ESC": 0x1B,
    "ESCAPE": 0x1B,
    "BACKSPACE": 0x08,
    "INSERT": 0x2D,
    "DELETE": 0x2E,
    "HOME": 0x24,
    "END": 0x23,
    "PAGEUP": 0x21,
    "PAGEDOWN": 0x22,
    "LEFT": 0x25,
    "UP": 0x26,
    "RIGHT": 0x27,
    "DOWN": 0x28,
    "`": 0xC0,
    "-": 0xBD,
    "=": 0xBB,
    "[": 0xDB,
    "]": 0xDD,
    "\\": 0xDC,
    ";": 0xBA,
    "'": 0xDE,
    ",": 0xBC,
    ".": 0xBE,
    "/": 0xBF,
}
for _i in range(1, 13):
    _SPECIAL_VKS[f"F{_i}"] = 0x70 + (_i - 1)


def parse_hotkey(spec: str):
    """Parse a human-readable hotkey like 'Alt+Shift+W' into (modifiers, vk)."""
    if not spec or not isinstance(spec, str):
        return None
    parts = [p.strip() for p in spec.split("+") if p.strip()]
    if not parts:
        return None

    mods = 0
    key_token = None
    for part in parts:
        upper = part.upper()
        if upper in ("ALT", "MENU"):
            mods |= MOD_ALT
        elif upper in ("CTRL", "CONTROL"):
            mods |= MOD_CONTROL
        elif upper == "SHIFT":
            mods |= MOD_SHIFT
        elif upper in ("WIN", "META", "SUPER"):
            mods |= MOD_WIN
        else:
            key_token = upper

    if not key_token:
        return None

    if len(key_token) == 1 and ("A" <= key_token <= "Z" or "0" <= key_token <= "9"):
        vk = ord(key_token)
    elif key_token in _SPECIAL_VKS:
        vk = _SPECIAL_VKS[key_token]
    else:
        return None

    is_fn = key_token.startswith("F") and key_token[1:].isdigit()
    if mods == 0 and not is_fn:
        return None

    return (mods, vk)


class HotkeyManager:
    """Manages Win32 RegisterHotKey bindings attached to a Form window handle."""

    ID_TOGGLE_OVERLAY = 1001
    ID_TOGGLE_MAIN = 1002
    ID_TOGGLE_BUBBLE = 1003

    ACTION_TO_ID = {
        "toggle_overlay": ID_TOGGLE_OVERLAY,
        "toggle_main": ID_TOGGLE_MAIN,
        "toggle_bubble": ID_TOGGLE_BUBBLE,
    }

    def __init__(self):
        self._hwnd = None
        self._registered_ids = set()

    def attach(self, hwnd: int):
        self._hwnd = int(hwnd)

    def unregister_all(self):
        if os.name != "nt" or not self._hwnd:
            self._registered_ids.clear()
            return
        user32 = ctypes.windll.user32
        for hk_id in list(self._registered_ids):
            try:
                user32.UnregisterHotKey(self._hwnd, hk_id)
            except Exception:
                pass
        self._registered_ids.clear()

    def apply(self, hotkeys_cfg: dict, lang: str = "vi") -> dict:
        """Register configured hotkeys and return status map per action."""
        self.unregister_all()
        status = {}
        if os.name != "nt" or not self._hwnd:
            return status

        is_en = lang == "en"
        user32 = ctypes.windll.user32
        seen_combos = set()
        for action, hk_id in self.ACTION_TO_ID.items():
            spec = (hotkeys_cfg or {}).get(action, "").strip()
            if not spec:
                status[action] = {"ok": True, "spec": "", "message": "Unassigned" if is_en else "Chưa gán"}
                continue
            parsed = parse_hotkey(spec)
            if not parsed:
                status[action] = {"ok": False, "spec": spec, "message": "Invalid hotkey" if is_en else "Tổ hợp phím không hợp lệ"}
                continue
            if parsed in seen_combos:
                status[action] = {"ok": False, "spec": spec, "message": "Duplicate hotkey" if is_en else "Trùng với phím tắt khác"}
                continue
            seen_combos.add(parsed)
            mods, vk = parsed
            ok = bool(user32.RegisterHotKey(self._hwnd, hk_id, mods | MOD_NOREPEAT, vk))
            if ok:
                self._registered_ids.add(hk_id)
                status[action] = {"ok": True, "spec": spec, "message": "Active" if is_en else "Đang hoạt động"}
            else:
                status[action] = {"ok": False, "spec": spec, "message": "Used by another app" if is_en else "Đang bị ứng dụng khác chiếm"}
        return status


def _parse_semver(ver: str) -> tuple:
    clean = ver.strip().lstrip("vV").split("-")[0]
    parts = []
    for seg in clean.split("."):
        try:
            parts.append(int(seg))
        except ValueError:
            parts.append(0)
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts[:3])


def check_latest_release() -> dict:
    """Check GitHub latest release without blocking forever."""
    try:
        req = urllib.request.Request(
            GITHUB_RELEASES_API,
            headers={"User-Agent": f"AceChess-Wiki-Desktop/{APP_VERSION}"},
        )
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        tag = data.get("tag_name", "")
        has_update = bool(tag) and _parse_semver(tag) > _parse_semver(APP_VERSION)
        assets = data.get("assets") or []
        exe_asset = None
        for asset in assets:
            name = (asset.get("name") or "").lower()
            if name == "acechess_wiki.exe":
                exe_asset = asset
                break
        if exe_asset is None:
            for asset in assets:
                if (asset.get("name") or "").lower().endswith(".exe"):
                    exe_asset = asset
                    break
        notes = (data.get("body") or "").strip()
        if len(notes) > 1200:
            notes = notes[:1200].rstrip() + "..."
        return {
            "ok": True,
            "current_version": APP_VERSION,
            "latest_version": tag.lstrip("vV") or APP_VERSION,
            "release_name": data.get("name") or tag,
            "published_at": (data.get("published_at") or "")[:10],
            "html_url": data.get("html_url") or GITHUB_RELEASES_PAGE,
            "exe_download_url": (exe_asset or {}).get("browser_download_url", ""),
            "exe_size": int((exe_asset or {}).get("size") or 0),
            "release_notes": notes,
            "can_self_update": bool(getattr(sys, "frozen", False)),
            "has_update": has_update,
        }
    except urllib.error.HTTPError as e:
        msg = "Unable to check updates (GitHub HTTP %d)." % e.code
        return {"ok": False, "current_version": APP_VERSION, "error": msg, "html_url": GITHUB_RELEASES_PAGE}
    except Exception as ex:
        return {
            "ok": False,
            "current_version": APP_VERSION,
            "error": f"Unable to connect update server: {ex}",
            "html_url": GITHUB_RELEASES_PAGE,
        }


def _is_dir_writable(target_dir: Path) -> bool:
    try:
        test_file = target_dir / f".write_test_{os.getpid()}.tmp"
        test_file.write_text("ok", encoding="utf-8")
        test_file.unlink(missing_ok=True)
        return True
    except Exception:
        return False


def download_release_exe(download_url: str, target_version: str, progress_cb=None) -> dict:
    """Download release EXE asset and validate PE header before returning path."""
    parsed = urllib.parse.urlparse(download_url or "")
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or not (host == "github.com" or host.endswith(".githubusercontent.com")):
        return {"ok": False, "error": "Unsupported download URL."}

    clean_ver = "".join(c for c in (target_version or "latest") if c.isalnum() or c in "._-") or "latest"
    is_frozen = bool(getattr(sys, "frozen", False))
    current_exe = Path(sys.executable).resolve() if is_frozen else None
    can_replace = bool(is_frozen and current_exe and _is_dir_writable(current_exe.parent))

    if can_replace:
        dest_dir = Path(tempfile.gettempdir())
        dest_path = dest_dir / f"AceChess_Wiki_update_{clean_ver}.exe"
    else:
        downloads = Path.home() / "Downloads"
        dest_dir = downloads if downloads.is_dir() else Path(tempfile.gettempdir())
        dest_path = dest_dir / f"AceChess_Wiki_v{clean_ver}.exe"

    part_path = dest_path.with_suffix(".exe.part")
    try:
        req = urllib.request.Request(
            download_url,
            headers={"User-Agent": f"AceChess-Wiki-Desktop/{APP_VERSION}"},
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            total = int(resp.headers.get("Content-Length") or 0)
            downloaded = 0
            last_pct = -1
            with open(part_path, "wb") as fh:
                while True:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    fh.write(chunk)
                    downloaded += len(chunk)
                    if progress_cb and total > 0:
                        pct = min(100, int(downloaded * 100 / total))
                        if pct != last_pct:
                            last_pct = pct
                            progress_cb(pct, downloaded, total)

        if part_path.stat().st_size < 512 * 1024:
            part_path.unlink(missing_ok=True)
            return {"ok": False, "error": "Downloaded file is unexpectedly small."}
        with open(part_path, "rb") as fh:
            magic = fh.read(2)
        if magic != b"MZ":
            part_path.unlink(missing_ok=True)
            return {"ok": False, "error": "Downloaded file is not a valid Windows executable."}

        shutil.move(str(part_path), str(dest_path))
        return {
            "ok": True,
            "mode": "self_replace" if can_replace else "download_only",
            "path": str(dest_path),
            "target_exe": str(current_exe) if current_exe else "",
        }
    except Exception as ex:
        try:
            part_path.unlink(missing_ok=True)
        except Exception:
            pass
        return {"ok": False, "error": str(ex)}


def schedule_self_replace_and_relaunch(staged_exe: str, target_exe: str, pid: int) -> bool:
    """Spawn a detached batch updater to replace the frozen EXE after exit and relaunch it."""
    try:
        cmd_path = Path(tempfile.gettempdir()) / f"acechess_apply_update_{pid}.cmd"
        staged_q = str(Path(staged_exe).resolve()).replace('"', "")
        target_q = str(Path(target_exe).resolve()).replace('"', "")
        script = (
            "@echo off\r\n"
            "setlocal\r\n"
            f'powershell -NoProfile -Command "Wait-Process -Id {int(pid)} -Timeout 25 -ErrorAction SilentlyContinue" >nul 2>&1\r\n'
            ":retry\r\n"
            f'move /Y "{staged_q}" "{target_q}" >nul 2>&1\r\n'
            "if errorlevel 1 (\r\n"
            "  ping -n 2 127.0.0.1 >nul\r\n"
            f'  move /Y "{staged_q}" "{target_q}" >nul 2>&1\r\n'
            ")\r\n"
            f'if exist "{target_q}" start "" "{target_q}"\r\n'
            'del "%~f0" >nul 2>&1\r\n'
        )
        cmd_path.write_text(script, encoding="utf-8")
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000) | getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
        subprocess.Popen(["cmd.exe", "/c", str(cmd_path)], creationflags=creationflags)
        return True
    except Exception as ex:
        LOGGER.error("Failed scheduling self-update script: %s", ex)
        return False


def export_diagnostics(settings: dict, hotkey_status: dict) -> Path:
    """Write a safe diagnostic report file and return its path."""
    APPDATA_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    desktop_dir = Path.home() / "Desktop"
    target_dir = desktop_dir if desktop_dir.is_dir() else APPDATA_DIR
    out_file = target_dir / f"AceChess_Wiki_Diag_{ts}.txt"

    recent_logs = ""
    if LOG_FILE.is_file():
        try:
            lines = LOG_FILE.read_text(encoding="utf-8", errors="ignore").splitlines()
            recent_logs = "\n".join(lines[-120:])
        except Exception:
            recent_logs = "(Cannot read desktop.log)"

    safe_settings = copy.deepcopy(settings or {})
    report = [
        "=== ACECHESS WIKI DESKTOP DIAGNOSTICS ===",
        f"Time: {datetime.now().isoformat()}",
        f"App Version: {APP_VERSION}",
        f"Executable: {get_executable_path()}",
        f"OS: {platform.platform()}",
        f"Python: {sys.version.split()[0]}",
        f"AppData Dir: {APPDATA_DIR}",
        f"Hotkey Status: {json.dumps(hotkey_status, ensure_ascii=False)}",
        f"Settings: {json.dumps(safe_settings, ensure_ascii=False, indent=2)}",
        "",
        "=== RECENT LOGS ===",
        recent_logs or "(No logs yet)",
    ]
    out_file.write_text("\n".join(report), encoding="utf-8")
    return out_file
