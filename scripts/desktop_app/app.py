import ctypes
import json
import os
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path

# Fix Windows stdout/stderr encoding
for _stream in (sys.stdout, sys.stderr):
    if _stream is not None:
        try:
            if getattr(_stream, "encoding", None) and _stream.encoding.lower() != "utf-8":
                _stream.reconfigure(encoding="utf-8")
        except Exception:
            pass

# Per-Monitor High DPI & AppUserModelID
if os.name == "nt":
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("acechess.wiki.desktop")
    except Exception:
        pass

BASE_DIR = Path(sys._MEIPASS) if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from desktop_core import (
    APP_NAME,
    APP_VERSION,
    LOGGER,
    WEB_BASE_URL,
    WEBVIEW2_DIR,
    HotkeyManager,
    build_wiki_url,
    check_latest_release,
    download_release_exe,
    export_diagnostics,
    get_executable_path,
    load_settings,
    normalize_route,
    resolve_effective_theme,
    save_settings,
    schedule_self_replace_and_relaunch,
    set_auto_start,
)
from floating_bubble import (
    BubblePopupForm,
    FloatingBubbleForm,
    WikiWidgetForm,
    resolve_webview_dll,
)

import clr

clr.AddReference(resolve_webview_dll("Microsoft.Web.WebView2.Core.dll"))
clr.AddReference(resolve_webview_dll("Microsoft.Web.WebView2.WinForms.dll"))
clr.AddReference("System.Windows.Forms")
clr.AddReference("System.Drawing")
clr.AddReference("System.Threading")

from System import Action, IntPtr, Uri
from System.Drawing import Color, Icon, Point, Size
from System.Threading import ApartmentState, Thread, ThreadStart
from System.Windows.Forms import (
    Application,
    CloseReason,
    DockStyle,
    Form,
    FormBorderStyle,
    FormStartPosition,
    FormWindowState,
    NotifyIcon,
    Screen,
    Timer,
    ToolTipIcon,
)
from Microsoft.Web.WebView2.Core import CoreWebView2WebErrorStatus
from Microsoft.Web.WebView2.WinForms import CoreWebView2CreationProperties, WebView2

WINDOW_TITLE = "AceChess Wiki - Cẩm Nang Cờ Vương Giả"
APP_ICON = str(BASE_DIR / "app_icon.ico")
SHELL_HTML = str(BASE_DIR / "desktop_shell.html")


def ensure_single_instance():
    """Prevent duplicate desktop instances; restore existing window if already running."""
    if os.name != "nt":
        return None
    mutex = ctypes.windll.kernel32.CreateMutexW(None, False, "Local\\AceChess_Wiki_Desktop_Mutex")
    if ctypes.windll.kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
        hwnd = ctypes.windll.user32.FindWindowW(None, WINDOW_TITLE)
        if hwnd:
            ctypes.windll.user32.ShowWindow(hwnd, 9)  # SW_RESTORE
            ctypes.windll.user32.SetForegroundWindow(hwnd)
        if mutex:
            ctypes.windll.kernel32.CloseHandle(mutex)
        return False
    return mutex


class MainShellForm(Form):
    """Unified Desktop Window hosting desktop_shell.html + live Wiki WebView2."""

    def __init__(self, app_controller):
        super().__init__()
        self.app_controller = app_controller
        self.shell_webview = None
        self.wiki_webview = None
        self.shell_ready = False
        self.wiki_ready = False
        self.showing_settings = False
        self.reported_bounds = None
        self.latest_nav_id = 0
        self.current_wiki_path = normalize_route(app_controller.settings.get("default_route", "/"))
        self.current_wiki_url = build_wiki_url(self.current_wiki_path, app_controller.get_language())
        self._init_ui()

    def _init_ui(self):
        self.Text = WINDOW_TITLE
        self.FormBorderStyle = getattr(FormBorderStyle, "None")
        self.ShowInTaskbar = True
        self.StartPosition = FormStartPosition.Manual
        self.MinimumSize = Size(960, 580)
        self.BackColor = Color.FromArgb(15, 19, 27) if self.app_controller.is_effective_dark() else Color.FromArgb(246, 247, 249)

        if os.path.isfile(APP_ICON):
            self.Icon = Icon(APP_ICON)

        wb = self.app_controller.settings.get("window_bounds", {})
        w = max(960, int(wb.get("width") or 1280))
        h = max(580, int(wb.get("height") or 820))
        self.Size = Size(w, h)
        self._restore_bounds(wb)

        WEBVIEW2_DIR.mkdir(parents=True, exist_ok=True)

        # Shell WebView2 (Sidebar + Topbar + Settings)
        self.shell_webview = WebView2()
        shell_props = CoreWebView2CreationProperties()
        shell_props.UserDataFolder = str(WEBVIEW2_DIR)
        shell_props.AdditionalBrowserArguments = "--disable-features=ElasticOverscroll"
        self.shell_webview.CreationProperties = shell_props
        self.shell_webview.Dock = DockStyle.Fill

        # Wiki WebView2 (Live covuonggia.vercel.app content panel)
        self.wiki_webview = WebView2()
        wiki_props = CoreWebView2CreationProperties()
        wiki_props.UserDataFolder = str(WEBVIEW2_DIR)
        wiki_props.AdditionalBrowserArguments = "--disable-features=ElasticOverscroll"
        self.wiki_webview.CreationProperties = wiki_props

        self.Controls.Add(self.shell_webview)
        self.Controls.Add(self.wiki_webview)
        self.wiki_webview.BringToFront()

        self.shell_webview.CoreWebView2InitializationCompleted += self.on_shell_webview_ready
        self.wiki_webview.CoreWebView2InitializationCompleted += self.on_wiki_webview_ready
        self.shell_webview.EnsureCoreWebView2Async(None)
        self.wiki_webview.EnsureCoreWebView2Async(None)

        self.Load += self.on_form_load
        self.Resize += self.on_form_resize
        self.Move += self.on_form_move
        self.FormClosing += self.on_form_closing
        self._layout_wiki_panel()

    def _restore_bounds(self, wb: dict):
        px, py = wb.get("x"), wb.get("y")
        placed = False
        if isinstance(px, int) and isinstance(py, int):
            for scr in Screen.AllScreens:
                if scr.WorkingArea.Contains(px + 60, py + 40):
                    self.Location = Point(px, py)
                    placed = True
                    break
        if not placed:
            area = Screen.PrimaryScreen.WorkingArea
            self.Location = Point(
                area.Left + max(0, (area.Width - self.Width) // 2),
                area.Top + max(0, (area.Height - self.Height) // 2),
            )
        if wb.get("maximized"):
            self.WindowState = FormWindowState.Maximized

    @property
    def CreateParams(self):
        cp = super().CreateParams
        cp.ClassStyle |= 0x00020000  # CS_DROPSHADOW
        cp.Style |= 0x00040000       # WS_THICKFRAME
        return cp

    def _layout_wiki_panel(self):
        if self.wiki_webview is None:
            return
        cw_client = self.ClientSize.Width
        ch_client = self.ClientSize.Height
        rb = self.reported_bounds
        if rb and rb.get("vw", 0) > 0 and rb.get("vh", 0) > 0:
            sx = cw_client / float(rb["vw"])
            sy = ch_client / float(rb["vh"])
            left = int(round(rb["left"] * sx))
            top = int(round(rb["top"] * sy))
            w = max(100, cw_client - left)
            h = max(100, ch_client - top)
        else:
            scale = (self.DeviceDpi / 96.0) if hasattr(self, "DeviceDpi") and self.DeviceDpi > 0 else 1.0
            left = int(round(238 * scale))
            top = int(round(44 * scale))
            w = max(100, cw_client - left)
            h = max(100, ch_client - top)
        self.wiki_webview.Location = Point(left, top)
        self.wiki_webview.Size = Size(w, h)

    def on_form_load(self, sender, e):
        self._layout_wiki_panel()
        self.app_controller.on_main_handle_ready(self.Handle.ToInt64())

    def on_form_resize(self, sender, e):
        self._layout_wiki_panel()
        if self.WindowState == FormWindowState.Normal:
            self.app_controller.save_window_bounds(
                self.Location.X, self.Location.Y, self.Width, self.Height, False
            )
        elif self.WindowState == FormWindowState.Maximized:
            self.app_controller.save_window_bounds(
                self.RestoreBounds.X, self.RestoreBounds.Y, self.RestoreBounds.Width, self.RestoreBounds.Height, True
            )

    def on_form_move(self, sender, e):
        if self.WindowState == FormWindowState.Normal and self.Visible:
            self.app_controller.save_window_bounds(
                self.Location.X, self.Location.Y, self.Width, self.Height, False
            )

    def WndProc(self, m):
        if m.Msg == 0x0312:  # WM_HOTKEY
            self.app_controller.on_hotkey(m.WParam.ToInt64())
            return
        if m.Msg == 0x84:  # WM_NCHITTEST
            super().WndProc(m)
            if self.WindowState == FormWindowState.Maximized:
                return
            lparam = m.LParam.ToInt64()
            x = lparam & 0xFFFF
            y = (lparam >> 16) & 0xFFFF
            if x > 32767:
                x -= 65536
            if y > 32767:
                y -= 65536
            pt = self.PointToClient(Point(x, y))
            bw = 6
            w, h = self.ClientSize.Width, self.ClientSize.Height
            if pt.X < bw and pt.Y < bw:
                m.Result = IntPtr(13)
            elif pt.X >= w - bw and pt.Y < bw:
                m.Result = IntPtr(14)
            elif pt.X < bw and pt.Y >= h - bw:
                m.Result = IntPtr(16)
            elif pt.X >= w - bw and pt.Y >= h - bw:
                m.Result = IntPtr(17)
            elif pt.X < bw:
                m.Result = IntPtr(10)
            elif pt.X >= w - bw:
                m.Result = IntPtr(11)
            elif pt.Y < bw:
                m.Result = IntPtr(12)
            elif pt.Y >= h - bw:
                m.Result = IntPtr(15)
            return
        super().WndProc(m)

    def on_shell_webview_ready(self, sender, args):
        if not args.IsSuccess:
            LOGGER.error("Shell WebView2 init failed: %s", args.InitializationException)
            return
        try:
            self.shell_ready = True
            core = sender.CoreWebView2
            core.Settings.AreDefaultContextMenusEnabled = False
            core.Settings.IsScriptEnabled = True
            core.Settings.IsWebMessageEnabled = True
            core.WebMessageReceived += self.on_shell_message
            core.Navigate(Uri(SHELL_HTML).AbsoluteUri)
        except Exception as ex:
            LOGGER.error("Shell WebView2 setup error: %s", ex)

    def on_wiki_webview_ready(self, sender, args):
        if not args.IsSuccess:
            LOGGER.error("Main Wiki WebView2 init failed: %s", args.InitializationException)
            return
        try:
            self.wiki_ready = True
            core = sender.CoreWebView2
            core.Settings.AreDefaultContextMenusEnabled = True
            core.Settings.IsBuiltInErrorPageEnabled = True
            core.Settings.IsScriptEnabled = True
            core.NavigationStarting += self.on_wiki_navigation_starting
            core.NavigationCompleted += self.on_wiki_navigation_completed
            core.Navigate(self.current_wiki_url)
        except Exception as ex:
            LOGGER.error("Main Wiki WebView2 setup error: %s", ex)

    def on_wiki_navigation_starting(self, sender, args):
        try:
            self.latest_nav_id = args.NavigationId
        except Exception:
            pass

    def on_wiki_navigation_completed(self, sender, args):
        if args.IsSuccess:
            if not self.showing_settings and self.wiki_webview is not None:
                self.wiki_webview.Visible = True
                self.wiki_webview.BringToFront()
            return
        if not self.showing_settings:
            try:
                if self.latest_nav_id and args.NavigationId != self.latest_nav_id:
                    return
                if args.WebErrorStatus in (
                    CoreWebView2WebErrorStatus.OperationCanceled,
                    CoreWebView2WebErrorStatus.ConnectionAborted,
                ):
                    return
                LOGGER.warning("Wiki navigation failed with WebErrorStatus=%s", args.WebErrorStatus)
                self.wiki_webview.Visible = False
                self.emit_to_shell({"type": "wiki_nav_failed"})
            except Exception as ex:
                LOGGER.warning("Error handling NavigationCompleted: %s", ex)

    def emit_to_shell(self, payload: dict):
        if self.shell_ready and self.shell_webview and self.shell_webview.CoreWebView2 is not None:
            try:
                js = f"window.receiveHostEvent && window.receiveHostEvent({json.dumps(payload, ensure_ascii=False)});"
                self.shell_webview.CoreWebView2.ExecuteScriptAsync(js)
            except Exception as ex:
                LOGGER.warning("Failed emitting to shell: %s", ex)

    def navigate_wiki(self, path: str):
        self.showing_settings = False
        self.current_wiki_path = normalize_route(path)
        lang = self.app_controller.get_language()
        url = build_wiki_url(self.current_wiki_path, lang)
        self.current_wiki_url = url
        if self.wiki_webview is not None:
            self.wiki_webview.Visible = True
            self.wiki_webview.BringToFront()
        if self.wiki_ready and self.wiki_webview and self.wiki_webview.CoreWebView2 is not None:
            try:
                self.wiki_webview.CoreWebView2.ExecuteScriptAsync(
                    f"try{{localStorage.setItem('acechess-lang','{lang}')}}catch(e){{}}"
                )
                self.wiki_webview.CoreWebView2.Navigate(url)
            except Exception as ex:
                LOGGER.warning("Main Wiki navigate failed: %s", ex)

    def show_settings_panel(self):
        self.showing_settings = True
        if self.wiki_webview is not None:
            self.wiki_webview.Visible = False

    def reload_wiki(self):
        self.showing_settings = False
        lang = self.app_controller.get_language()
        self.current_wiki_url = build_wiki_url(self.current_wiki_path, lang)
        if self.wiki_webview is not None:
            self.wiki_webview.Visible = True
            self.wiki_webview.BringToFront()
        if self.wiki_ready and self.wiki_webview and self.wiki_webview.CoreWebView2 is not None:
            try:
                self.wiki_webview.CoreWebView2.ExecuteScriptAsync(
                    f"try{{localStorage.setItem('acechess-lang','{lang}')}}catch(e){{}}"
                )
                self.wiki_webview.CoreWebView2.Navigate(self.current_wiki_url)
            except Exception:
                pass

    def on_shell_message(self, sender, args):
        try:
            msg = json.loads(args.TryGetWebMessageAsString())
        except Exception:
            return
        cmd = msg.get("cmd")
        if cmd == "shell_ready":
            self.app_controller.push_initial_state()
        elif cmd == "layout_wiki_bounds":
            self.reported_bounds = msg
            self._layout_wiki_panel()
        elif cmd == "win_drag":
            try:
                ctypes.windll.user32.ReleaseCapture()
                ctypes.windll.user32.SendMessageW(self.Handle.ToInt64(), 0x00A1, 2, 0)
            except Exception:
                pass
        elif cmd == "win_minimize":
            self.WindowState = FormWindowState.Minimized
        elif cmd == "win_maximize":
            self.WindowState = (
                FormWindowState.Normal if self.WindowState == FormWindowState.Maximized else FormWindowState.Maximized
            )
        elif cmd == "win_close":
            self.Close()
        elif cmd == "navigate_wiki":
            self.navigate_wiki(msg.get("path", "/"))
        elif cmd == "show_settings":
            self.show_settings_panel()
        elif cmd == "reload_wiki":
            self.reload_wiki()
        elif cmd == "toggle_bubble":
            self.app_controller.toggle_bubble()
        elif cmd == "quick_set_theme":
            self.app_controller.set_theme(msg.get("theme", "dark"))
        elif cmd == "set_language":
            self.app_controller.set_language(msg.get("language", "vi"))
        elif cmd == "save_expanded_groups":
            self.app_controller.save_expanded_groups(msg.get("groups") or [])
        elif cmd == "save_settings":
            self.app_controller.update_settings(msg.get("settings") or {})
        elif cmd == "check_updates":
            self.app_controller.trigger_update_check(silent_auto=False)
        elif cmd == "download_update":
            self.app_controller.trigger_update_download()
        elif cmd == "ignore_update_version":
            self.app_controller.ignore_update_version(msg.get("version", ""))
        elif cmd == "open_external":
            url = msg.get("url", "")
            if url.startswith(("http://", "https://")):
                webbrowser.open(url)
        elif cmd == "open_app_folder":
            target = str(Path(get_executable_path()).parent)
            try:
                subprocess.Popen(["explorer", target])
            except Exception:
                pass
        elif cmd == "export_diagnostics":
            self.app_controller.run_export_diagnostics()
        elif cmd == "exit_app":
            self.app_controller.exit_app()

    def on_form_closing(self, sender, e):
        if not self.app_controller.is_exiting and e.CloseReason == CloseReason.UserClosing:
            action = self.app_controller.settings.get("close_action", "smart")
            if action == "tray" or (action == "smart" and self.app_controller.is_bubble_visible()):
                e.Cancel = True
                self.Hide()
                return
            e.Cancel = True
            self.app_controller.exit_app()
            return
        self.cleanup_webviews()

    def cleanup_webviews(self):
        for wv_name in ("wiki_webview", "shell_webview"):
            wv = getattr(self, wv_name, None)
            if wv is not None:
                try:
                    wv.Dispose()
                except Exception:
                    pass
                setattr(self, wv_name, None)


class UnifiedAppController:
    """Coordinates MainShellForm, FloatingBubbleForm, WikiWidgetForm, Tray, and Hotkeys."""

    def __init__(self):
        self.is_exiting = False
        self.settings = load_settings()
        self.hotkey_manager = HotkeyManager()
        self.hotkey_status = {}
        self.latest_update_info = None
        self._notified_update_ver = None
        self._is_downloading_update = False

        self.main_form = MainShellForm(self)
        self.bubble = FloatingBubbleForm(self)
        self.wiki_widget = WikiWidgetForm(self)
        self.popup_menu = BubblePopupForm(self)
        self.tray_icon = self._create_tray_icon()

        self.update_timer = Timer()
        self.update_timer.Interval = 6 * 60 * 60 * 1000  # 6 hours
        self.update_timer.Tick += self._on_periodic_update_tick
        if self.settings.get("auto_check_updates", True):
            self.update_timer.Start()

    def _create_tray_icon(self):
        tray = NotifyIcon()
        if os.path.isfile(APP_ICON):
            tray.Icon = Icon(APP_ICON)
        tray.Text = f"{APP_NAME} v{APP_VERSION}"
        tray.Visible = True
        tray.DoubleClick += lambda s, e: self.show_main_window()
        tray.BalloonTipClicked += lambda s, e: self._open_updates_from_balloon()
        tray.MouseUp += self._on_tray_mouse_up
        return tray

    def _open_updates_from_balloon(self):
        self.show_main_window()
        self.main_form.emit_to_shell({"type": "open_settings_tab", "tab": "updates"})

    def _on_periodic_update_tick(self, sender, e):
        if self.settings.get("auto_check_updates", True) and not self.is_exiting:
            self.trigger_update_check(silent_auto=True)

    def _on_tray_mouse_up(self, sender, e):
        from System.Windows.Forms import Control, MouseButtons
        from System.Drawing import Rectangle

        if e.Button == MouseButtons.Right:
            pos = Control.MousePosition
            self.popup_menu.show_near(Rectangle(pos.X, pos.Y, 1, 1))

    def is_effective_dark(self) -> bool:
        return resolve_effective_theme(self.settings.get("theme", "system")) == "dark"

    def get_language(self) -> str:
        return "en" if self.settings.get("language") == "en" else "vi"

    def is_pinned(self) -> bool:
        return bool(self.settings.get("bubble_pinned", True))

    def get_widget_opacity(self) -> int:
        return max(30, min(100, int(self.settings.get("widget_opacity", 92))))

    def get_overlay_hotkey_label(self) -> str:
        return (self.settings.get("hotkeys") or {}).get("toggle_overlay") or ""

    def is_bubble_visible(self) -> bool:
        return bool(self.bubble and self.bubble.Visible)

    def on_main_handle_ready(self, hwnd: int):
        self.hotkey_manager.attach(hwnd)
        self.hotkey_status = self.hotkey_manager.apply(self.settings.get("hotkeys", {}), self.get_language())
        self.main_form.emit_to_shell(
            {
                "type": "settings_saved",
                "settings": self.settings,
                "hotkeyStatus": self.hotkey_status,
            }
        )

    def push_initial_state(self):
        state = {
            "version": APP_VERSION,
            "exePath": get_executable_path(),
            "effectiveTheme": resolve_effective_theme(self.settings.get("theme", "system")),
            "bubbleVisible": self.is_bubble_visible(),
            "settings": self.settings,
            "hotkeyStatus": self.hotkey_status,
        }
        self.main_form.emit_to_shell(
            {
                "type": "init_state",
                "state": state,
                "initialRoute": self.settings.get("default_route", "/"),
            }
        )
        if self.settings.get("auto_check_updates", True):
            self.trigger_update_check(silent_auto=True)

    def on_hotkey(self, hk_id: int):
        if hk_id == HotkeyManager.ID_TOGGLE_OVERLAY:
            self.toggle_widget()
        elif hk_id == HotkeyManager.ID_TOGGLE_MAIN:
            if self.main_form.Visible:
                self.main_form.Hide()
            else:
                self.show_main_window()
        elif hk_id == HotkeyManager.ID_TOGGLE_BUBBLE:
            self.toggle_bubble()

    def show_main_window(self):
        if not self.main_form.Visible:
            self.main_form.Show()
        if self.main_form.WindowState == FormWindowState.Minimized:
            self.main_form.WindowState = FormWindowState.Normal
        self.main_form.BringToFront()
        self.main_form.Activate()

    def toggle_bubble(self):
        self.set_bubble_visible(not self.is_bubble_visible())

    def set_bubble_visible(self, visible: bool):
        if visible:
            self.bubble.Show()
            self.bubble.BringToFront()
        else:
            self.bubble.Hide()
            if self.wiki_widget.Visible:
                self.wiki_widget.Hide()
        self.main_form.emit_to_shell({"type": "bubble_state", "visible": self.is_bubble_visible()})

    def toggle_widget(self):
        if self.wiki_widget.Visible:
            self.wiki_widget.Hide()
        else:
            self.wiki_widget.show_adjacent_to_bubble(self.bubble.Bounds)

    def open_widget_route(self, path: str):
        clean_path = normalize_route(path)
        self.wiki_widget.navigate_to(build_wiki_url(clean_path, self.get_language()), route_hint=clean_path)
        if not self.wiki_widget.Visible:
            self.wiki_widget.show_adjacent_to_bubble(self.bubble.Bounds)

    def show_bubble_menu(self, bounds):
        self.popup_menu.show_near(bounds)

    def toggle_pin(self):
        new_pin = not self.is_pinned()
        self.settings["bubble_pinned"] = new_pin
        self.bubble.TopMost = new_pin
        self.wiki_widget.TopMost = new_pin
        self.wiki_widget.btn_pin.set_active(new_pin)
        save_settings(self.settings)

    def set_widget_opacity(self, val: int):
        clamped = max(30, min(100, int(val)))
        self.settings["widget_opacity"] = clamped
        self.wiki_widget.Opacity = clamped / 100.0
        self.wiki_widget.slider_opacity.Value = clamped
        save_settings(self.settings)

    def set_theme(self, theme_val: str):
        self.settings["theme"] = theme_val
        save_settings(self.settings)
        eff = resolve_effective_theme(theme_val)
        is_dark = eff == "dark"
        self.wiki_widget.apply_theme(is_dark)
        self.main_form.emit_to_shell({"type": "theme_changed", "effectiveTheme": eff})

    def set_language(self, lang: str):
        norm = "en" if lang == "en" else "vi"
        self.settings["language"] = norm
        save_settings(self.settings)
        self.hotkey_status = self.hotkey_manager.apply(self.settings.get("hotkeys", {}), norm)
        self.wiki_widget.refresh_language()
        if not self.main_form.showing_settings:
            self.main_form.reload_wiki()
        self.main_form.emit_to_shell(
            {
                "type": "language_changed",
                "language": norm,
                "hotkeyStatus": self.hotkey_status,
            }
        )

    def save_expanded_groups(self, groups: list):
        if isinstance(groups, list):
            self.settings["expanded_groups"] = [str(g) for g in groups]
            save_settings(self.settings)

    def update_settings(self, new_cfg: dict):
        old_auto = self.settings.get("auto_start", False)
        for key in (
            "theme",
            "language",
            "default_route",
            "expanded_groups",
            "close_action",
            "auto_start",
            "bubble_enabled_on_start",
            "widget_opacity",
            "auto_check_updates",
            "ignored_update_version",
            "hotkeys",
        ):
            if key in new_cfg:
                self.settings[key] = new_cfg[key]

        if self.settings.get("auto_check_updates", True):
            if not self.update_timer.Enabled:
                self.update_timer.Start()
        else:
            self.update_timer.Stop()

        if self.settings.get("auto_start") != old_auto:
            set_auto_start(bool(self.settings.get("auto_start")))

        self.hotkey_status = self.hotkey_manager.apply(self.settings.get("hotkeys", {}), self.get_language())
        save_settings(self.settings)

        eff = resolve_effective_theme(self.settings.get("theme", "system"))
        self.wiki_widget.apply_theme(eff == "dark")
        self.wiki_widget.Opacity = self.get_widget_opacity() / 100.0
        self.wiki_widget.slider_opacity.Value = self.get_widget_opacity()
        self.wiki_widget.refresh_footer_hint()

        self.main_form.emit_to_shell({"type": "theme_changed", "effectiveTheme": eff})
        self.main_form.emit_to_shell(
            {
                "type": "settings_saved",
                "settings": self.settings,
                "hotkeyStatus": self.hotkey_status,
            }
        )

    def save_window_bounds(self, x: int, y: int, w: int, h: int, maximized: bool):
        self.settings["window_bounds"] = {
            "x": x,
            "y": y,
            "width": w,
            "height": h,
            "maximized": maximized,
        }
        save_settings(self.settings)

    def save_bubble_pos(self, x: int, y: int):
        self.settings["bubble_pos"] = {"x": x, "y": y}
        save_settings(self.settings)

    def save_widget_bounds(self, x: int, y: int, w: int, h: int):
        self.settings["widget_bounds"] = {"x": x, "y": y, "width": w, "height": h}
        save_settings(self.settings)

    def trigger_update_check(self, silent_auto: bool = False):
        def worker():
            res = check_latest_release()
            if self.is_exiting:
                return
            self.latest_update_info = res

            def on_ui():
                self.main_form.emit_to_shell({"type": "update_result", "result": res, "auto": silent_auto})
                if silent_auto and res.get("ok") and res.get("has_update"):
                    ver = res.get("latest_version", "")
                    ignored = self.settings.get("ignored_update_version", "")
                    if ver and ver != ignored and self._notified_update_ver != ver:
                        self._notified_update_ver = ver
                        is_hidden = (not self.main_form.Visible) or (
                            self.main_form.WindowState == FormWindowState.Minimized
                        )
                        if is_hidden and self.tray_icon is not None:
                            try:
                                if self.get_language() == "en":
                                    title = f"AceChess Wiki v{ver} available"
                                    body = "Click to open Settings -> Updates and download."
                                else:
                                    title = f"Đã có AceChess Wiki v{ver}"
                                    body = "Nhấn vào đây để mở Cài đặt và cập nhật."
                                self.tray_icon.ShowBalloonTip(5000, title, body, ToolTipIcon.Info)
                            except Exception:
                                pass

            try:
                if self.main_form.IsHandleCreated:
                    self.main_form.BeginInvoke(Action(on_ui))
            except Exception:
                pass

        threading.Thread(target=worker, daemon=True).start()

    def ignore_update_version(self, version: str):
        self.settings["ignored_update_version"] = str(version or "")
        save_settings(self.settings)
        self.main_form.emit_to_shell(
            {
                "type": "settings_saved",
                "settings": self.settings,
                "hotkeyStatus": self.hotkey_status,
            }
        )

    def trigger_update_download(self):
        if self._is_downloading_update:
            return
        self._is_downloading_update = True

        def emit_ui(payload: dict):
            if self.is_exiting:
                return
            try:
                if self.main_form.IsHandleCreated:
                    self.main_form.BeginInvoke(Action(lambda: self.main_form.emit_to_shell(payload)))
            except Exception:
                pass

        def worker():
            try:
                info = self.latest_update_info
                if not info or not info.get("ok") or not info.get("exe_download_url"):
                    info = check_latest_release()
                    self.latest_update_info = info
                url = (info or {}).get("exe_download_url", "")
                ver = (info or {}).get("latest_version", "latest")
                if not url:
                    emit_ui(
                        {
                            "type": "update_download_done",
                            "mode": "error",
                            "error": "No Windows .exe asset found in the latest GitHub release.",
                        }
                    )
                    return

                res = download_release_exe(
                    url,
                    ver,
                    progress_cb=lambda pct, downloaded, total: emit_ui(
                        {
                            "type": "update_download_progress",
                            "percent": pct,
                            "downloaded": downloaded,
                            "total": total,
                        }
                    ),
                )
                if self.is_exiting:
                    return
                if not res.get("ok"):
                    emit_ui({"type": "update_download_done", "mode": "error", "error": res.get("error", "Download failed")})
                    return

                if res.get("mode") == "self_replace":
                    scheduled = schedule_self_replace_and_relaunch(
                        res["path"], res["target_exe"], os.getpid()
                    )
                    if scheduled:
                        emit_ui({"type": "update_download_done", "mode": "self_replace", "path": res["path"]})
                        def close_soon():
                            t = Timer()
                            t.Interval = 450
                            def _tick(s, e):
                                t.Stop()
                                t.Dispose()
                                self.exit_app()
                            t.Tick += _tick
                            t.Start()
                        if self.main_form.IsHandleCreated:
                            self.main_form.BeginInvoke(Action(close_soon))
                        return
                    # Fallback if scheduling failed
                    emit_ui({"type": "update_download_done", "mode": "download_only", "path": res["path"]})
                    subprocess.Popen(["explorer", "/select,", res["path"]])
                else:
                    emit_ui({"type": "update_download_done", "mode": "download_only", "path": res["path"]})
                    try:
                        subprocess.Popen(["explorer", "/select,", res["path"]])
                    except Exception:
                        pass
            finally:
                self._is_downloading_update = False

        threading.Thread(target=worker, daemon=True).start()

    def run_export_diagnostics(self):
        try:
            out_path = export_diagnostics(self.settings, self.hotkey_status)
            self.main_form.emit_to_shell({"type": "diag_exported", "path": str(out_path)})
        except Exception as ex:
            LOGGER.error("Diagnostic export error: %s", ex)

    def exit_app(self):
        if self.is_exiting:
            return
        self.is_exiting = True
        save_settings(self.settings)
        self.hotkey_manager.unregister_all()

        try:
            self.update_timer.Stop()
            self.update_timer.Dispose()
        except Exception:
            pass

        try:
            self.tray_icon.Visible = False
            self.tray_icon.Dispose()
        except Exception:
            pass

        for frm in (self.popup_menu, self.wiki_widget, self.bubble, self.main_form):
            if frm is not None:
                try:
                    frm.Close()
                    frm.Dispose()
                except Exception:
                    pass

        try:
            Application.ExitThread()
            Application.Exit()
        except Exception:
            pass

    def run(self):
        self.main_form.Show()
        if self.settings.get("bubble_enabled_on_start", True):
            self.bubble.Show()
        Application.Run(self.main_form)


def main():
    mutex = ensure_single_instance()
    if mutex is False:
        return

    def start_gui():
        controller = UnifiedAppController()
        controller.run()

    thread = Thread(ThreadStart(start_gui))
    thread.SetApartmentState(ApartmentState.STA)
    thread.Start()
    while thread.IsAlive:
        thread.Join(250)

    if mutex:
        try:
            ctypes.windll.kernel32.CloseHandle(mutex)
        except Exception:
            pass


if __name__ == "__main__":
    main()
