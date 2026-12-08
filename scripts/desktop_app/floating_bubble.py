import ctypes
import os
import sys
from pathlib import Path

import clr
import webview

BASE_DIR = Path(sys._MEIPASS) if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
ICON_PATH = str(BASE_DIR / "bubble_avatar.ico") if (BASE_DIR / "bubble_avatar.ico").is_file() else str(BASE_DIR / "app_icon.ico")
FAVICON_PATH = str(BASE_DIR / "favicon.png")
BUBBLE_AVATAR_PATH = str(BASE_DIR / "bubble_avatar.png")

from desktop_core import WEB_BASE_URL, WEBVIEW2_DIR, LOGGER, NAV_GROUPS, build_wiki_url


def resolve_webview_dll(dll_name: str) -> str:
    candidates = [
        BASE_DIR / dll_name,
        BASE_DIR / "webview" / "lib" / dll_name,
        Path(webview.__file__).parent / "lib" / dll_name,
    ]
    for c in candidates:
        if c.exists():
            return str(c)
    return dll_name


clr.AddReference(resolve_webview_dll("Microsoft.Web.WebView2.Core.dll"))
clr.AddReference(resolve_webview_dll("Microsoft.Web.WebView2.WinForms.dll"))
clr.AddReference("System.Windows.Forms")
clr.AddReference("System.Drawing")
clr.AddReference("System.Threading")

from System import Array, IntPtr
from System.Drawing import (
    Bitmap,
    Color,
    ContentAlignment,
    Font,
    FontStyle,
    Pen,
    Point,
    Rectangle,
    RectangleF,
    Region,
    Size,
    SolidBrush,
    StringAlignment,
    StringFormat,
    StringFormatFlags,
    StringTrimming,
)
from System.Drawing.Drawing2D import GraphicsPath, InterpolationMode, LineCap, SmoothingMode
from System.Windows.Forms import (
    Application,
    CloseReason,
    Control,
    ControlStyles,
    Cursors,
    DockStyle,
    Form,
    FormBorderStyle,
    FormStartPosition,
    Label,
    MouseButtons,
    Padding,
    Panel,
    Screen,
    ToolTip,
)
from Microsoft.Web.WebView2.WinForms import CoreWebView2CreationProperties, WebView2


def _add_round_rect(path: GraphicsPath, x: int, y: int, w: int, h: int, r: int):
    d = r * 2
    path.AddArc(x, y, d, d, 180, 90)
    path.AddArc(x + w - d, y, d, d, 270, 90)
    path.AddArc(x + w - d, y + h - d, d, d, 0, 90)
    path.AddArc(x, y + h - d, d, d, 90, 90)
    path.CloseFigure()


class SimpleSlider(Panel):
    """Minimalist opacity slider with clean circular thumb."""

    def __init__(self, on_change=None, min_val=30, max_val=100, val=92):
        super().__init__()
        self.on_change = on_change
        self.min_val = min_val
        self.max_val = max_val
        self.val = max(min_val, min(max_val, val))
        self.is_dragging = False
        self.track_bg = Color.FromArgb(75, 85, 99)
        self.track_fill = Color.FromArgb(201, 151, 44)
        self.thumb_color = Color.White
        self.Size = Size(64, 22)
        self.BackColor = Color.Transparent
        self.Cursor = Cursors.Hand
        self.SetStyle(
            ControlStyles.OptimizedDoubleBuffer
            | ControlStyles.AllPaintingInWmPaint
            | ControlStyles.UserPaint,
            True,
        )
        self.MouseDown += self.on_down
        self.MouseMove += self.on_move
        self.MouseUp += self.on_up
        self.Paint += self.on_paint

    @property
    def Value(self):
        return self.val

    @Value.setter
    def Value(self, v):
        self.val = max(self.min_val, min(self.max_val, int(v)))
        self.Invalidate()

    def apply_theme(self, is_dark: bool):
        if is_dark:
            self.track_bg = Color.FromArgb(71, 85, 105)
            self.track_fill = Color.FromArgb(229, 179, 68)
            self.thumb_color = Color.White
        else:
            self.track_bg = Color.FromArgb(203, 213, 225)
            self.track_fill = Color.FromArgb(166, 124, 30)
            self.thumb_color = Color.FromArgb(30, 41, 59)
        self.Invalidate()

    def on_down(self, s, e):
        if e.Button == MouseButtons.Left:
            self.is_dragging = True
            self.update_from_x(e.X)

    def on_move(self, s, e):
        if self.is_dragging and e.Button == MouseButtons.Left:
            self.update_from_x(e.X)

    def on_up(self, s, e):
        self.is_dragging = False

    def update_from_x(self, x):
        padding = 5
        track_w = self.Width - (padding * 2)
        if track_w <= 0:
            return
        rel_x = max(0, min(track_w, x - padding))
        pct = rel_x / float(track_w)
        new_val = int(self.min_val + pct * (self.max_val - self.min_val))
        if new_val != self.val:
            self.val = new_val
            self.Invalidate()
            if self.on_change:
                self.on_change(self.val)

    def on_paint(self, s, e):
        g = e.Graphics
        g.SmoothingMode = SmoothingMode.AntiAlias
        padding = 5
        track_w = self.Width - (padding * 2)
        track_h = 3
        track_y = (self.Height - track_h) // 2

        b_bg = SolidBrush(self.track_bg)
        g.FillRectangle(b_bg, padding, track_y, track_w, track_h)
        b_bg.Dispose()

        pct = (self.val - self.min_val) / float(self.max_val - self.min_val)
        fill_w = max(0, min(track_w, int(track_w * pct)))
        if fill_w > 0:
            b_fill = SolidBrush(self.track_fill)
            g.FillRectangle(b_fill, padding, track_y, fill_w, track_h)
            b_fill.Dispose()

        thumb_d = 9
        thumb_x = padding + fill_w - (thumb_d // 2)
        thumb_y = (self.Height - thumb_d) // 2
        b_thumb = SolidBrush(self.thumb_color)
        g.FillEllipse(b_thumb, thumb_x, thumb_y, thumb_d, thumb_d)
        b_thumb.Dispose()


class VectorIconButton(Panel):
    """Crisp GDI+ vector button for frameless header controls."""

    def __init__(self, kind: str, on_click=None):
        super().__init__()
        self.kind = kind
        self.on_click_cb = on_click
        self.is_hovered = False
        self.is_active = False
        self.is_dark = True
        self.Size = Size(28, 28)
        self.Cursor = Cursors.Hand
        self.BackColor = Color.Transparent
        self.SetStyle(
            ControlStyles.OptimizedDoubleBuffer
            | ControlStyles.AllPaintingInWmPaint
            | ControlStyles.UserPaint,
            True,
        )
        self.MouseEnter += lambda s, e: self._set_hover(True)
        self.MouseLeave += lambda s, e: self._set_hover(False)
        self.Click += lambda s, e: self.on_click_cb() if self.on_click_cb else None
        self.Paint += self.on_paint

    def _set_hover(self, val: bool):
        self.is_hovered = val
        self.Invalidate()

    def set_theme(self, is_dark: bool):
        self.is_dark = is_dark
        self.Invalidate()

    def set_active(self, val: bool):
        self.is_active = val
        self.Invalidate()

    def on_paint(self, s, e):
        g = e.Graphics
        g.SmoothingMode = SmoothingMode.AntiAlias

        if self.is_hovered:
            if self.kind == "close":
                hover_bg = Color.FromArgb(220, 38, 38)
            else:
                hover_bg = Color.FromArgb(36, 46, 66) if self.is_dark else Color.FromArgb(229, 231, 235)
            path = GraphicsPath()
            _add_round_rect(path, 2, 2, self.Width - 4, self.Height - 4, 5)
            b = SolidBrush(hover_bg)
            g.FillPath(b, path)
            b.Dispose()
            path.Dispose()

        if self.kind == "close" and self.is_hovered:
            fg = Color.White
        elif self.kind == "close":
            fg = Color.FromArgb(248, 113, 113) if self.is_dark else Color.FromArgb(220, 38, 38)
        elif self.is_active:
            fg = Color.FromArgb(229, 179, 68) if self.is_dark else Color.FromArgb(166, 124, 30)
        else:
            fg = Color.FromArgb(176, 186, 202) if self.is_dark else Color.FromArgb(75, 85, 99)

        pen = Pen(fg, 1.6)
        pen.StartCap = LineCap.Round
        pen.EndCap = LineCap.Round
        cx, cy = self.Width // 2, self.Height // 2

        if self.kind == "reload":
            g.DrawArc(pen, cx - 5, cy - 5, 10, 10, 40, 290)
            g.DrawLine(pen, cx + 3, cy - 5, cx + 6, cy - 5)
            g.DrawLine(pen, cx + 6, cy - 5, cx + 6, cy - 2)
        elif self.kind == "pin":
            g.DrawLine(pen, cx - 3, cy - 4, cx + 3, cy - 4)
            g.DrawLine(pen, cx - 2, cy - 4, cx - 3, cy + 1)
            g.DrawLine(pen, cx + 2, cy - 4, cx + 3, cy + 1)
            g.DrawLine(pen, cx - 5, cy + 1, cx + 5, cy + 1)
            g.DrawLine(pen, cx, cy + 1, cx, cy + 6)
        elif self.kind == "min":
            g.DrawLine(pen, cx - 5, cy + 1, cx + 5, cy + 1)
        elif self.kind == "close":
            g.DrawLine(pen, cx - 4, cy - 4, cx + 4, cy + 4)
            g.DrawLine(pen, cx + 4, cy - 4, cx - 4, cy + 4)
        pen.Dispose()


class BubblePopupForm(Form):
    """Custom GDI+ rounded popup menu with 5 collapsible dropdowns & VI/EN toggle."""

    def __init__(self, app_controller):
        super().__init__()
        self.app_controller = app_controller
        self.is_dark = True
        self.hover_id = None
        self.hover_pill = None
        self.expanded_group = None
        self.menu_width = 276
        self.items = []
        self.opacity_pills = [100, 85, 70, 50]
        self.lang_pills = [("vi", "VI"), ("en", "EN")]
        self._init_ui()

    def _init_ui(self):
        self.FormBorderStyle = getattr(FormBorderStyle, "None")
        self.ShowInTaskbar = False
        self.TopMost = True
        self.StartPosition = FormStartPosition.Manual
        self.SetStyle(
            ControlStyles.OptimizedDoubleBuffer
            | ControlStyles.AllPaintingInWmPaint
            | ControlStyles.UserPaint,
            True,
        )
        self.MouseMove += self.on_mouse_move
        self.MouseLeave += self.on_mouse_leave
        self.MouseDown += self.on_mouse_down
        self.Deactivate += lambda s, e: self.Hide()
        self.Paint += self.on_paint

    def _rebuild_layout(self):
        hotkey_lbl = self.app_controller.get_overlay_hotkey_label()
        pinned = self.app_controller.is_pinned()
        lang = self.app_controller.get_language()
        is_en = lang == "en"

        items = [
            {"type": "item", "id": "toggle_overlay", "icon": "book", "label": "Toggle Handbook" if is_en else "Mở / Ẩn Cẩm Nang", "badge": hotkey_lbl, "h": 34},
            {"type": "item", "id": "nav:/", "icon": "home", "label": "Home" if is_en else "Trang Chủ", "h": 30},
            {"type": "sep", "h": 8},
            {"type": "header", "label": "HANDBOOK SECTIONS" if is_en else "DANH MỤC CẨM NANG", "h": 20},
        ]

        for grp in NAV_GROUPS:
            gid = grp["id"]
            is_open = self.expanded_group == gid
            items.append({
                "type": "group",
                "id": f"grp:{gid}",
                "group_id": gid,
                "icon": grp["icon"],
                "label": grp["en"] if is_en else grp["vi"],
                "open": is_open,
                "h": 30,
            })
            if is_open:
                for sub in grp["items"]:
                    items.append({
                        "type": "subitem",
                        "id": f"nav:{sub['path']}",
                        "label": sub["en"] if is_en else sub["vi"],
                        "h": 25,
                    })

        items.extend([
            {"type": "sep", "h": 8},
            {"type": "item", "id": "show_main", "icon": "window", "label": "Open Main Window" if is_en else "Mở Cửa sổ chính", "h": 30},
            {"type": "opacity_row", "h": 34},
            {"type": "lang_row", "h": 34},
            {"type": "item", "id": "toggle_pin", "icon": "pin", "label": "Always on Top" if is_en else "Luôn ghim trên cùng", "checked": pinned, "h": 30},
            {"type": "item", "id": "hide_bubble", "icon": "eye_off", "label": "Hide to System Tray" if is_en else "Ẩn vào khay hệ thống", "h": 30},
            {"type": "sep", "h": 8},
            {"type": "item", "id": "exit", "icon": "power", "label": "Exit Application" if is_en else "Thoát Ứng Dụng", "danger": True, "h": 32},
        ])

        y = 8
        for it in items:
            it["y"] = y
            y += it["h"]
        total_h = y + 8
        self.items = items
        self.BackColor = Color.FromArgb(22, 28, 40) if self.is_dark else Color.FromArgb(255, 255, 255)
        self.Size = Size(self.menu_width, total_h)
        path = GraphicsPath()
        _add_round_rect(path, 0, 0, self.menu_width, total_h, 10)
        self.Region = Region(path)
        path.Dispose()

    def _fit_on_screen(self, anchor_rect=None):
        ref_pt = Point(anchor_rect.X, anchor_rect.Y) if anchor_rect is not None else self.Location
        screen = Screen.FromPoint(ref_pt).WorkingArea
        if anchor_rect is not None:
            tx = anchor_rect.X - self.Width - 10
            if tx < screen.Left + 8:
                tx = anchor_rect.Right + 10
            ty = anchor_rect.Y
        else:
            tx, ty = self.Location.X, self.Location.Y
        if tx + self.Width > screen.Right - 8:
            tx = screen.Right - self.Width - 8
        if tx < screen.Left + 8:
            tx = screen.Left + 8
        if ty + self.Height > screen.Bottom - 8:
            ty = screen.Bottom - self.Height - 8
        if ty < screen.Top + 8:
            ty = screen.Top + 8
        self.Location = Point(tx, ty)

    def show_near(self, anchor_rect):
        self.is_dark = self.app_controller.is_effective_dark()
        self.hover_id = None
        self.hover_pill = None
        self._rebuild_layout()
        self._fit_on_screen(anchor_rect)
        self.Show()
        self.Activate()
        self.Invalidate()

    def _hit_test(self, x: int, y: int):
        for it in self.items:
            if it["y"] <= y < it["y"] + it["h"]:
                if it["type"] in ("item", "group", "subitem"):
                    return it["id"], None
                if it["type"] == "opacity_row":
                    start_x = 84
                    pill_w = 41
                    gap = 5
                    for idx, val in enumerate(self.opacity_pills):
                        px = start_x + idx * (pill_w + gap)
                        if px <= x <= px + pill_w:
                            return "opacity", val
                if it["type"] == "lang_row":
                    start_x = 84
                    pill_w = 46
                    gap = 6
                    for idx, (code, _) in enumerate(self.lang_pills):
                        px = start_x + idx * (pill_w + gap)
                        if px <= x <= px + pill_w:
                            return "lang", code
        return None, None

    def on_mouse_move(self, s, e):
        hid, hp = self._hit_test(e.X, e.Y)
        if hid != self.hover_id or hp != self.hover_pill:
            self.hover_id = hid
            self.hover_pill = hp
            self.Cursor = Cursors.Hand if hid else Cursors.Default
            self.Invalidate()

    def on_mouse_leave(self, s, e):
        self.hover_id = None
        self.hover_pill = None
        self.Invalidate()

    def on_mouse_down(self, s, e):
        if e.Button != MouseButtons.Left:
            return
        hid, hp = self._hit_test(e.X, e.Y)
        if not hid:
            return
        if hid == "opacity" and hp is not None:
            self.app_controller.set_widget_opacity(hp)
            self.Invalidate()
            return
        if hid == "lang" and hp is not None:
            self.app_controller.set_language(hp)
            self._rebuild_layout()
            self._fit_on_screen(None)
            self.Invalidate()
            return
        if hid.startswith("grp:"):
            gid = hid[4:]
            self.expanded_group = None if self.expanded_group == gid else gid
            self._rebuild_layout()
            self._fit_on_screen(None)
            self.Invalidate()
            return

        self.Hide()
        if hid == "toggle_overlay":
            self.app_controller.toggle_widget()
        elif hid.startswith("nav:"):
            self.app_controller.open_widget_route(hid[4:])
        elif hid == "show_main":
            self.app_controller.show_main_window()
        elif hid == "toggle_pin":
            self.app_controller.toggle_pin()
        elif hid == "hide_bubble":
            self.app_controller.set_bubble_visible(False)
        elif hid == "exit":
            self.app_controller.exit_app()

    def _draw_icon(self, g, kind: str, x: int, y: int, color: Color):
        pen = Pen(color, 1.5)
        pen.StartCap = LineCap.Round
        pen.EndCap = LineCap.Round
        if kind == "book":
            g.DrawRectangle(pen, x + 2, y + 2, 11, 12)
            g.DrawLine(pen, x + 5, y + 5, x + 10, y + 5)
            g.DrawLine(pen, x + 5, y + 8, x + 10, y + 8)
        elif kind == "compass":
            g.DrawEllipse(pen, x + 2, y + 2, 12, 12)
            g.DrawPolygon(pen, Array[Point]([Point(x + 10, y + 5), Point(x + 9, y + 9), Point(x + 5, y + 11), Point(x + 7, y + 7)]))
        elif kind == "flag":
            g.DrawLine(pen, x + 3, y + 2, x + 3, y + 14)
            g.DrawRectangle(pen, x + 3, y + 3, 10, 6)
        elif kind == "wrench":
            g.DrawLine(pen, x + 3, y + 13, x + 11, y + 5)
            g.DrawEllipse(pen, x + 9, y + 2, 5, 5)
        elif kind == "flame":
            g.DrawArc(pen, x + 3, y + 4, 10, 10, 0, 220)
            g.DrawLine(pen, x + 8, y + 2, x + 12, y + 8)
            g.DrawLine(pen, x + 8, y + 2, x + 5, y + 7)
        elif kind == "window":
            g.DrawRectangle(pen, x + 2, y + 3, 12, 10)
            g.DrawLine(pen, x + 2, y + 6, x + 14, y + 6)
        elif kind == "globe":
            g.DrawEllipse(pen, x + 2, y + 2, 12, 12)
            g.DrawLine(pen, x + 2, y + 8, x + 14, y + 8)
            g.DrawEllipse(pen, x + 5, y + 2, 6, 12)
        elif kind == "home":
            g.DrawPolygon(pen, Array[Point]([Point(x + 8, y + 2), Point(x + 14, y + 7), Point(x + 12, y + 7), Point(x + 12, y + 14), Point(x + 4, y + 14), Point(x + 4, y + 7), Point(x + 2, y + 7)]))
        elif kind == "pin":
            g.DrawLine(pen, x + 5, y + 3, x + 11, y + 3)
            g.DrawLine(pen, x + 3, y + 9, x + 13, y + 9)
            g.DrawLine(pen, x + 8, y + 9, x + 8, y + 14)
            g.DrawLine(pen, x + 5, y + 3, x + 4, y + 9)
            g.DrawLine(pen, x + 11, y + 3, x + 12, y + 9)
        elif kind == "eye_off":
            g.DrawEllipse(pen, x + 2, y + 4, 12, 8)
            g.DrawLine(pen, x + 3, y + 13, x + 13, y + 3)
        elif kind == "power":
            g.DrawArc(pen, x + 3, y + 3, 10, 10, -50, 280)
            g.DrawLine(pen, x + 8, y + 2, x + 8, y + 8)
        pen.Dispose()

    def on_paint(self, s, e):
        g = e.Graphics
        g.SmoothingMode = SmoothingMode.AntiAlias

        if self.is_dark:
            bg_c = Color.FromArgb(22, 28, 40)
            border_c = Color.FromArgb(46, 58, 82)
            hover_c = Color.FromArgb(35, 45, 65)
            sub_bg_c = Color.FromArgb(28, 36, 52)
            text_c = Color.FromArgb(241, 245, 249)
            muted_c = Color.FromArgb(148, 163, 184)
            accent_c = Color.FromArgb(229, 179, 68)
            danger_c = Color.FromArgb(248, 113, 113)
            pill_bg = Color.FromArgb(32, 41, 58)
        else:
            bg_c = Color.FromArgb(255, 255, 255)
            border_c = Color.FromArgb(226, 232, 240)
            hover_c = Color.FromArgb(241, 245, 249)
            sub_bg_c = Color.FromArgb(248, 250, 252)
            text_c = Color.FromArgb(17, 24, 39)
            muted_c = Color.FromArgb(107, 114, 128)
            accent_c = Color.FromArgb(166, 124, 30)
            danger_c = Color.FromArgb(220, 38, 38)
            pill_bg = Color.FromArgb(241, 245, 249)

        b_bg = SolidBrush(bg_c)
        g.FillRectangle(b_bg, 0, 0, self.Width, self.Height)
        b_bg.Dispose()

        path = GraphicsPath()
        _add_round_rect(path, 0, 0, self.Width - 1, self.Height - 1, 10)
        p_border = Pen(border_c, 1.2)
        g.DrawPath(p_border, path)
        p_border.Dispose()
        path.Dispose()

        f_item = Font("Segoe UI", 9.2)
        f_sub = Font("Segoe UI", 8.7)
        f_bold = Font("Segoe UI", 9.2, FontStyle.Bold)
        f_hdr = Font("Segoe UI", 7.6, FontStyle.Bold)
        f_badge = Font("Segoe UI", 8.0)

        sf_left = StringFormat(StringFormatFlags.NoWrap)
        sf_left.LineAlignment = StringAlignment.Center
        sf_left.Trimming = StringTrimming.EllipsisCharacter
        sf_center = StringFormat(StringFormatFlags.NoWrap)
        sf_center.Alignment = StringAlignment.Center
        sf_center.LineAlignment = StringAlignment.Center

        cur_op = self.app_controller.get_widget_opacity()
        cur_lang = self.app_controller.get_language()
        is_en = cur_lang == "en"

        for it in self.items:
            y, h = it["y"], it["h"]
            if it["type"] == "sep":
                p_sep = Pen(border_c, 1.0)
                g.DrawLine(p_sep, 12, y + h // 2, self.Width - 12, y + h // 2)
                p_sep.Dispose()
            elif it["type"] == "header":
                b_hdr = SolidBrush(muted_c)
                g.DrawString(it["label"], f_hdr, b_hdr, RectangleF(14, y, self.Width - 28, h), sf_left)
                b_hdr.Dispose()
            elif it["type"] == "opacity_row":
                b_lbl = SolidBrush(muted_c)
                g.DrawString("Opacity:" if is_en else "Độ mờ:", f_badge, b_lbl, RectangleF(14, y, 68, h), sf_left)
                b_lbl.Dispose()
                start_x = 84
                pill_w = 41
                gap = 5
                for idx, val in enumerate(self.opacity_pills):
                    px = start_x + idx * (pill_w + gap)
                    py = y + 5
                    ph = h - 10
                    active = abs(cur_op - val) <= 4
                    hovered = self.hover_id == "opacity" and self.hover_pill == val
                    rp = GraphicsPath()
                    _add_round_rect(rp, px, py, pill_w, ph, 5)
                    fill_c = accent_c if active else (hover_c if hovered else pill_bg)
                    b_p = SolidBrush(fill_c)
                    g.FillPath(b_p, rp)
                    b_p.Dispose()
                    rp.Dispose()
                    t_col = Color.White if active else text_c
                    b_t = SolidBrush(t_col)
                    g.DrawString(f"{val}%", f_badge, b_t, RectangleF(px, py, pill_w, ph), sf_center)
                    b_t.Dispose()
            elif it["type"] == "lang_row":
                b_lbl = SolidBrush(muted_c)
                g.DrawString("Lang:" if is_en else "Ngôn ngữ:", f_badge, b_lbl, RectangleF(14, y, 68, h), sf_left)
                b_lbl.Dispose()
                start_x = 84
                pill_w = 46
                gap = 6
                for idx, (code, label) in enumerate(self.lang_pills):
                    px = start_x + idx * (pill_w + gap)
                    py = y + 5
                    ph = h - 10
                    active = cur_lang == code
                    hovered = self.hover_id == "lang" and self.hover_pill == code
                    rp = GraphicsPath()
                    _add_round_rect(rp, px, py, pill_w, ph, 5)
                    fill_c = accent_c if active else (hover_c if hovered else pill_bg)
                    b_p = SolidBrush(fill_c)
                    g.FillPath(b_p, rp)
                    b_p.Dispose()
                    rp.Dispose()
                    t_col = Color.White if active else text_c
                    b_t = SolidBrush(t_col)
                    g.DrawString(label, f_badge, b_t, RectangleF(px, py, pill_w, ph), sf_center)
                    b_t.Dispose()
            elif it["type"] == "group":
                is_hov = self.hover_id == it["id"]
                is_open = it.get("open", False)
                if is_hov or is_open:
                    hp = GraphicsPath()
                    _add_round_rect(hp, 6, y + 1, self.Width - 12, h - 2, 7)
                    b_hov = SolidBrush(hover_c if is_hov else sub_bg_c)
                    g.FillPath(b_hov, hp)
                    b_hov.Dispose()
                    hp.Dispose()
                fg = accent_c if is_open else text_c
                self._draw_icon(g, it["icon"], 14, y + (h - 16) // 2, fg)
                b_txt = SolidBrush(fg)
                g.DrawString(it["label"], f_bold if is_open else f_item, b_txt, RectangleF(38, y, self.Width - 68, h), sf_left)
                b_txt.Dispose()
                # Chevron
                p_ch = Pen(muted_c if not is_open else accent_c, 1.5)
                p_ch.StartCap = LineCap.Round
                p_ch.EndCap = LineCap.Round
                cx, cy = self.Width - 20, y + h // 2
                if is_open:
                    g.DrawLine(p_ch, cx - 4, cy + 2, cx, cy - 2)
                    g.DrawLine(p_ch, cx, cy - 2, cx + 4, cy + 2)
                else:
                    g.DrawLine(p_ch, cx - 4, cy - 2, cx, cy + 2)
                    g.DrawLine(p_ch, cx, cy + 2, cx + 4, cy - 2)
                p_ch.Dispose()
            elif it["type"] == "subitem":
                is_hov = self.hover_id == it["id"]
                p_line = Pen(border_c, 1.2)
                g.DrawLine(p_line, 22, y, 22, y + h)
                p_line.Dispose()
                if is_hov:
                    hp = GraphicsPath()
                    _add_round_rect(hp, 28, y + 1, self.Width - 36, h - 2, 6)
                    b_hov = SolidBrush(hover_c)
                    g.FillPath(b_hov, hp)
                    b_hov.Dispose()
                    hp.Dispose()
                b_txt = SolidBrush(accent_c if is_hov else text_c)
                g.DrawString(it["label"], f_sub, b_txt, RectangleF(36, y, self.Width - 46, h), sf_left)
                b_txt.Dispose()
            elif it["type"] == "item":
                is_hov = self.hover_id == it["id"]
                if is_hov:
                    hp = GraphicsPath()
                    _add_round_rect(hp, 6, y + 1, self.Width - 12, h - 2, 7)
                    b_hov = SolidBrush(hover_c)
                    g.FillPath(b_hov, hp)
                    b_hov.Dispose()
                    hp.Dispose()

                fg = danger_c if it.get("danger") else (accent_c if it.get("checked") else text_c)
                self._draw_icon(g, it["icon"], 14, y + (h - 16) // 2, fg)

                right_reserve = 88 if it.get("badge") else (36 if it.get("checked") else 14)
                b_txt = SolidBrush(fg)
                font_use = f_bold if it["id"] == "toggle_overlay" else f_item
                g.DrawString(it["label"], font_use, b_txt, RectangleF(38, y, self.Width - 38 - right_reserve, h), sf_left)
                b_txt.Dispose()

                if it.get("badge"):
                    b_bdg = SolidBrush(muted_c)
                    sf_r = StringFormat(StringFormatFlags.NoWrap)
                    sf_r.Alignment = StringAlignment.Far
                    sf_r.LineAlignment = StringAlignment.Center
                    g.DrawString(it["badge"], f_badge, b_bdg, RectangleF(self.Width - 88, y, 74, h), sf_r)
                    b_bdg.Dispose()
                    sf_r.Dispose()
                elif it.get("checked"):
                    b_chk = SolidBrush(accent_c)
                    g.DrawString("✓", f_bold, b_chk, RectangleF(self.Width - 28, y, 16, h), sf_center)
                    b_chk.Dispose()

        f_item.Dispose()
        f_sub.Dispose()
        f_bold.Dispose()
        f_hdr.Dispose()
        f_badge.Dispose()
        sf_left.Dispose()
        sf_center.Dispose()


class FloatingBubbleForm(Form):
    def __init__(self, app_controller):
        super().__init__()
        self.app_controller = app_controller
        self.bubble_size = 58
        self.is_dragging = False
        self.drag_start_mouse = Point(0, 0)
        self.drag_start_window = Point(0, 0)
        self.is_hovered = False

        self.icon_bmp = None
        avatar_path = BUBBLE_AVATAR_PATH if os.path.isfile(BUBBLE_AVATAR_PATH) else FAVICON_PATH
        if os.path.isfile(avatar_path):
            try:
                self.icon_bmp = Bitmap(avatar_path)
            except Exception as ex:
                LOGGER.warning("Error loading bubble avatar: %s", ex)

        self._init_ui()

    def _init_ui(self):
        self.FormBorderStyle = getattr(FormBorderStyle, "None")
        self.ShowInTaskbar = False
        self.TopMost = self.app_controller.is_pinned()
        self.StartPosition = FormStartPosition.Manual
        self.Size = Size(self.bubble_size, self.bubble_size)
        self.Opacity = 0.95
        self.BackColor = Color.FromArgb(15, 23, 42)
        self.SetStyle(
            ControlStyles.OptimizedDoubleBuffer
            | ControlStyles.AllPaintingInWmPaint
            | ControlStyles.UserPaint,
            True,
        )

        path = GraphicsPath()
        path.AddEllipse(0, 0, self.bubble_size, self.bubble_size)
        self.Region = Region(path)
        path.Dispose()
        self.Cursor = Cursors.Hand

        self.restore_position()

        self.MouseDown += self.on_mouse_down
        self.MouseMove += self.on_mouse_move
        self.MouseUp += self.on_mouse_up
        self.MouseEnter += self.on_mouse_enter
        self.MouseLeave += self.on_mouse_leave
        self.Paint += self.on_paint
        self.FormClosing += self.on_form_closing

    def restore_position(self):
        pos = self.app_controller.settings.get("bubble_pos", {})
        px, py = pos.get("x"), pos.get("y")
        primary = Screen.PrimaryScreen.WorkingArea
        if isinstance(px, int) and isinstance(py, int):
            for scr in Screen.AllScreens:
                if scr.WorkingArea.Contains(px + 20, py + 20):
                    self.Location = Point(px, py)
                    return
        self.Location = Point(
            primary.Right - self.bubble_size - 24,
            primary.Top + int(primary.Height * 0.35),
        )

    def on_form_closing(self, sender, e):
        if not self.app_controller.is_exiting and e.CloseReason == CloseReason.UserClosing:
            e.Cancel = True
            self.Hide()
            return
        if self.icon_bmp is not None:
            try:
                self.icon_bmp.Dispose()
            except Exception:
                pass
            self.icon_bmp = None

    def on_mouse_down(self, sender, e):
        if e.Button == MouseButtons.Left:
            self.is_dragging = False
            self.drag_start_mouse = Control.MousePosition
            self.drag_start_window = self.Location

    def on_mouse_move(self, sender, e):
        if e.Button == MouseButtons.Left:
            cur_pos = Control.MousePosition
            dx = cur_pos.X - self.drag_start_mouse.X
            dy = cur_pos.Y - self.drag_start_mouse.Y
            if abs(dx) > 4 or abs(dy) > 4:
                self.is_dragging = True
                self.Location = Point(self.drag_start_window.X + dx, self.drag_start_window.Y + dy)

    def on_mouse_up(self, sender, e):
        if e.Button == MouseButtons.Left:
            if self.is_dragging:
                self.app_controller.save_bubble_pos(self.Location.X, self.Location.Y)
            else:
                self.app_controller.toggle_widget()
            self.is_dragging = False
        elif e.Button == MouseButtons.Right:
            self.app_controller.show_bubble_menu(self.Bounds)

    def on_mouse_enter(self, sender, e):
        self.is_hovered = True
        self.Invalidate()

    def on_mouse_leave(self, sender, e):
        self.is_hovered = False
        self.Invalidate()

    def on_paint(self, sender, e):
        g = e.Graphics
        g.SmoothingMode = SmoothingMode.AntiAlias
        g.InterpolationMode = InterpolationMode.HighQualityBicubic

        bg_brush = SolidBrush(Color.FromArgb(15, 23, 42))
        g.FillEllipse(bg_brush, 0, 0, self.bubble_size, self.bubble_size)
        bg_brush.Dispose()

        if self.icon_bmp:
            clip_path = GraphicsPath()
            clip_path.AddEllipse(2, 2, self.bubble_size - 4, self.bubble_size - 4)
            old_clip = g.Clip
            g.SetClip(clip_path)
            g.DrawImage(self.icon_bmp, Rectangle(2, 2, self.bubble_size - 4, self.bubble_size - 4))
            g.Clip = old_clip
            clip_path.Dispose()

        ring_color = Color.FromArgb(245, 179, 68) if self.is_hovered else Color.FromArgb(56, 189, 248)
        ring_pen = Pen(ring_color, 2.2)
        g.DrawEllipse(ring_pen, 1, 1, self.bubble_size - 3, self.bubble_size - 3)
        ring_pen.Dispose()


class QuickNavPill(Label):
    def __init__(self, text: str, path: str, on_select):
        super().__init__()
        self.route_path = path
        self.on_select = on_select
        self.Text = text
        self.Font = Font("Segoe UI", 8.2, FontStyle.Bold)
        self.TextAlign = ContentAlignment.MiddleCenter
        self.AutoSize = False
        self.Size = Size(60, 22)
        self.Cursor = Cursors.Hand
        self.is_active = False
        self.is_dark = True
        self.Click += lambda s, e: self.on_select(self.route_path)
        self.MouseEnter += lambda s, e: self._update_style(True)
        self.MouseLeave += lambda s, e: self._update_style(False)
        self._update_style(False)

    def set_theme_and_active(self, is_dark: bool, active: bool):
        self.is_dark = is_dark
        self.is_active = active
        self._update_style(False)

    def _update_style(self, hovered: bool):
        if self.is_active:
            self.BackColor = Color.FromArgb(229, 179, 68) if self.is_dark else Color.FromArgb(166, 124, 30)
            self.ForeColor = Color.White if not self.is_dark else Color.FromArgb(15, 23, 42)
        elif hovered:
            self.BackColor = Color.FromArgb(38, 49, 70) if self.is_dark else Color.FromArgb(229, 231, 235)
            self.ForeColor = Color.White if self.is_dark else Color.FromArgb(17, 24, 39)
        else:
            self.BackColor = Color.FromArgb(26, 34, 50) if self.is_dark else Color.FromArgb(241, 245, 249)
            self.ForeColor = Color.FromArgb(186, 195, 210) if self.is_dark else Color.FromArgb(75, 85, 99)


class WikiWidgetForm(Form):
    """Resizable in-game floating wiki overlay with quick navigation & saved bounds."""

    def __init__(self, app_controller):
        super().__init__()
        self.app_controller = app_controller
        self.webview_control = None
        self.webview_ready = False
        self.current_route = "/"
        self.pending_url = build_wiki_url("/", app_controller.get_language())
        self.is_dark = True
        self.nav_pills = []
        self._init_ui()

    def _init_ui(self):
        self.Text = "AceChess Wiki - Cẩm Nang Nổi"
        self.FormBorderStyle = getattr(FormBorderStyle, "None")
        self.ShowInTaskbar = False
        self.TopMost = self.app_controller.is_pinned()
        self.StartPosition = FormStartPosition.Manual

        wb = self.app_controller.settings.get("widget_bounds", {})
        w = max(380, int(wb.get("width") or 460))
        h = max(500, int(wb.get("height") or 760))
        self.Size = Size(w, h)
        self.MinimumSize = Size(380, 500)
        self.Opacity = self.app_controller.get_widget_opacity() / 100.0

        if os.path.isfile(ICON_PATH):
            self.Icon = Icon_from_file(ICON_PATH)

        self.header = Panel()
        self.header.Dock = DockStyle.Top
        self.header.Height = 38
        self.header.MouseDown += self.on_header_mouse_down

        # Left quick-jump pills
        self.pills_panel = Panel()
        self.pills_panel.Dock = DockStyle.Left
        self.pills_panel.Width = 252
        self.pills_panel.BackColor = Color.Transparent
        self.pills_panel.MouseDown += self.on_header_mouse_down

        quick_tabs = [
            ("Chính", "Home", "/", 48),
            ("Đội hình", "Lineups", "/lineups", 62),
            ("Tướng", "Heroes", "/explore/hero-catalog", 54),
            ("Trang bị", "Items", "/explore/equipment-catalog", 64),
        ]
        is_en = self.app_controller.get_language() == "en"
        px = 8
        for vi_lbl, en_lbl, route, pw in quick_tabs:
            pill = QuickNavPill(en_lbl if is_en else vi_lbl, route, self.on_quick_tab_click)
            pill.vi_label = vi_lbl
            pill.en_label = en_lbl
            pill.Size = Size(pw, 22)
            pill.Location = Point(px, 8)
            self.pills_panel.Controls.Add(pill)
            self.nav_pills.append(pill)
            px += pw + 4

        # Right controls
        self.btn_panel = Panel()
        self.btn_panel.Dock = DockStyle.Right
        self.btn_panel.Width = 192
        self.btn_panel.BackColor = Color.Transparent
        self.btn_panel.MouseDown += self.on_header_mouse_down

        tip = ToolTip()
        self.slider_opacity = SimpleSlider(
            on_change=self.on_slider_opacity_changed,
            min_val=30,
            max_val=100,
            val=self.app_controller.get_widget_opacity(),
        )
        self.slider_opacity.Location = Point(4, 8)
        tip.SetToolTip(self.slider_opacity, "Độ mờ cửa sổ nổi (30% - 100%)")

        self.btn_reload = VectorIconButton("reload", self.reload_webview)
        self.btn_reload.Location = Point(72, 5)
        tip.SetToolTip(self.btn_reload, "Tải lại trang")

        self.btn_pin = VectorIconButton("pin", lambda: self.app_controller.toggle_pin())
        self.btn_pin.Location = Point(102, 5)
        self.btn_pin.set_active(self.app_controller.is_pinned())
        tip.SetToolTip(self.btn_pin, "Ghim trên cùng (TopMost)")

        self.btn_min = VectorIconButton("min", lambda: self.Hide())
        self.btn_min.Location = Point(132, 5)
        tip.SetToolTip(self.btn_min, "Thu gọn về bong bóng")

        self.btn_close = VectorIconButton("close", lambda: self.Hide())
        self.btn_close.Location = Point(160, 5)
        tip.SetToolTip(self.btn_close, "Ẩn cửa sổ nổi")

        for c in (self.slider_opacity, self.btn_reload, self.btn_pin, self.btn_min, self.btn_close):
            self.btn_panel.Controls.Add(c)

        self.header.Controls.Add(self.pills_panel)
        self.header.Controls.Add(self.btn_panel)

        self.panel_bottom = Panel()
        self.panel_bottom.Dock = DockStyle.Bottom
        self.panel_bottom.Height = 16
        self.panel_bottom.Cursor = Cursors.SizeNS
        self.panel_bottom.MouseDown += lambda s, e: self.start_native_resize(0xF006)

        self.lbl_status = Label()
        self.lbl_status.Text = f"Kéo cạnh/góc để chỉnh kích thước • {self.app_controller.get_overlay_hotkey_label()}"
        self.lbl_status.Font = Font("Segoe UI", 7.5)
        self.lbl_status.TextAlign = ContentAlignment.MiddleLeft
        self.lbl_status.Dock = DockStyle.Fill
        self.lbl_status.Padding = Padding(8, 0, 0, 0)
        self.lbl_status.Cursor = Cursors.SizeNS
        self.lbl_status.MouseDown += lambda s, e: self.start_native_resize(0xF006)

        self.grip_br = Label()
        self.grip_br.Text = "◢"
        self.grip_br.Font = Font("Segoe UI", 8.5)
        self.grip_br.TextAlign = ContentAlignment.MiddleCenter
        self.grip_br.Dock = DockStyle.Right
        self.grip_br.Width = 20
        self.grip_br.Cursor = Cursors.SizeNWSE
        self.grip_br.MouseDown += lambda s, e: self.start_native_resize(0xF008)

        self.panel_bottom.Controls.Add(self.lbl_status)
        self.panel_bottom.Controls.Add(self.grip_br)

        self.panel_left = Panel()
        self.panel_left.Dock = DockStyle.Left
        self.panel_left.Width = 4
        self.panel_left.Cursor = Cursors.SizeWE
        self.panel_left.MouseDown += lambda s, e: self.start_native_resize(0xF001)

        self.panel_right = Panel()
        self.panel_right.Dock = DockStyle.Right
        self.panel_right.Width = 4
        self.panel_right.Cursor = Cursors.SizeWE
        self.panel_right.MouseDown += lambda s, e: self.start_native_resize(0xF002)

        try:
            self.webview_control = WebView2()
            props = CoreWebView2CreationProperties()
            WEBVIEW2_DIR.mkdir(parents=True, exist_ok=True)
            props.UserDataFolder = str(WEBVIEW2_DIR)
            props.AdditionalBrowserArguments = "--disable-features=ElasticOverscroll"
            self.webview_control.CreationProperties = props
            self.webview_control.Dock = DockStyle.Fill

            self.Controls.Add(self.webview_control)
            self.Controls.Add(self.panel_left)
            self.Controls.Add(self.panel_right)
            self.Controls.Add(self.panel_bottom)
            self.Controls.Add(self.header)
            self.webview_control.BringToFront()

            self.webview_control.CoreWebView2InitializationCompleted += self.on_webview_ready
            self.webview_control.EnsureCoreWebView2Async(None)
        except Exception as ex:
            LOGGER.error("Failed to initialize Widget WebView2: %s", ex)

        self.apply_theme(self.app_controller.is_effective_dark())
        self.Move += lambda s, e: self._persist_bounds()
        self.Resize += lambda s, e: self._persist_bounds()
        self.FormClosing += self.on_form_closing

    @property
    def CreateParams(self):
        cp = super().CreateParams
        cp.ClassStyle |= 0x00020000  # CS_DROPSHADOW
        cp.Style |= 0x00040000       # WS_THICKFRAME
        return cp

    def apply_theme(self, is_dark: bool):
        self.is_dark = is_dark
        bg = Color.FromArgb(17, 24, 39) if is_dark else Color.FromArgb(255, 255, 255)
        bar = Color.FromArgb(20, 27, 42) if is_dark else Color.FromArgb(248, 250, 252)
        muted = Color.FromArgb(120, 132, 152) if is_dark else Color.FromArgb(100, 116, 139)

        self.BackColor = bg
        self.header.BackColor = bar
        self.panel_bottom.BackColor = bar
        self.panel_left.BackColor = bar
        self.panel_right.BackColor = bar
        self.lbl_status.ForeColor = muted
        self.grip_br.ForeColor = muted
        self.slider_opacity.apply_theme(is_dark)
        for btn in (self.btn_reload, self.btn_pin, self.btn_min, self.btn_close):
            btn.set_theme(is_dark)
        for pill in self.nav_pills:
            pill.set_theme_and_active(is_dark, self.pending_url.endswith(pill.route_path))

    def refresh_footer_hint(self):
        is_en = self.app_controller.get_language() == "en"
        prefix = "Drag edges/corner to resize" if is_en else "Kéo cạnh/góc để chỉnh kích thước"
        self.lbl_status.Text = f"{prefix} • {self.app_controller.get_overlay_hotkey_label()}"

    def refresh_language(self):
        lang = self.app_controller.get_language()
        is_en = lang == "en"
        for pill in self.nav_pills:
            pill.Text = pill.en_label if is_en else pill.vi_label
        self.refresh_footer_hint()
        self.navigate_to(build_wiki_url(self.current_route, lang), route_hint=self.current_route)

    def on_quick_tab_click(self, path: str):
        self.navigate_to(build_wiki_url(path, self.app_controller.get_language()), route_hint=path)

    def navigate_to(self, url: str, route_hint: str = None):
        if route_hint is not None:
            self.current_route = route_hint
        self.pending_url = url
        for pill in self.nav_pills:
            active = pill.route_path == self.current_route
            pill.set_theme_and_active(self.is_dark, active)
        if self.webview_ready and self.webview_control and self.webview_control.CoreWebView2 is not None:
            try:
                lang = self.app_controller.get_language()
                self.webview_control.CoreWebView2.ExecuteScriptAsync(
                    f"try{{localStorage.setItem('acechess-lang','{lang}')}}catch(e){{}}"
                )
                self.webview_control.CoreWebView2.Navigate(url)
            except Exception as ex:
                LOGGER.warning("Widget navigate failed: %s", ex)

    def _persist_bounds(self):
        if self.Visible:
            self.app_controller.save_widget_bounds(self.Location.X, self.Location.Y, self.Width, self.Height)

    def start_native_resize(self, sc_dir: int):
        try:
            ctypes.windll.user32.ReleaseCapture()
            ctypes.windll.user32.SendMessageW(self.Handle.ToInt64(), 0x0112, sc_dir, 0)
        except Exception:
            pass

    def on_header_mouse_down(self, sender, e):
        if e.Button == MouseButtons.Left:
            ctypes.windll.user32.ReleaseCapture()
            ctypes.windll.user32.SendMessageW(self.Handle.ToInt64(), 0x00A1, 2, 0)

    def WndProc(self, m):
        if m.Msg == 0x84:  # WM_NCHITTEST
            super().WndProc(m)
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

    def on_form_closing(self, sender, e):
        if not self.app_controller.is_exiting and e.CloseReason == CloseReason.UserClosing:
            e.Cancel = True
            self.Hide()
            return
        self.cleanup_webview()

    def cleanup_webview(self):
        if self.webview_control is not None:
            try:
                self.webview_control.Dispose()
            except Exception:
                pass
            self.webview_control = None

    def on_slider_opacity_changed(self, val: int):
        self.app_controller.set_widget_opacity(val)

    def on_webview_ready(self, sender, args):
        if args.IsSuccess:
            try:
                self.webview_ready = True
                settings = sender.CoreWebView2.Settings
                settings.AreDefaultContextMenusEnabled = True
                settings.IsBuiltInErrorPageEnabled = True
                settings.IsScriptEnabled = True
                sender.CoreWebView2.Navigate(self.pending_url)
            except Exception as ex:
                LOGGER.warning("Widget CoreWebView2 setup error: %s", ex)
        else:
            LOGGER.error("Widget CoreWebView2 init failed: %s", args.InitializationException)

    def reload_webview(self):
        if self.webview_control and self.webview_control.CoreWebView2 is not None:
            try:
                self.webview_control.CoreWebView2.Reload()
            except Exception:
                pass

    def show_adjacent_to_bubble(self, bubble_bounds):
        wb = self.app_controller.settings.get("widget_bounds", {})
        sx, sy = wb.get("x"), wb.get("y")
        if isinstance(sx, int) and isinstance(sy, int):
            for scr in Screen.AllScreens:
                if scr.WorkingArea.Contains(sx + 40, sy + 40):
                    self.Location = Point(sx, sy)
                    self.Show()
                    self.BringToFront()
                    return

        screen = Screen.FromPoint(Point(bubble_bounds.X, bubble_bounds.Y)).WorkingArea
        target_x = bubble_bounds.X - self.Width - 14
        if target_x < screen.Left + 10:
            target_x = bubble_bounds.Right + 14
        target_y = bubble_bounds.Y - 60
        if target_y + self.Height > screen.Bottom - 10:
            target_y = screen.Bottom - self.Height - 10
        if target_y < screen.Top + 10:
            target_y = screen.Top + 10
        self.Location = Point(target_x, target_y)
        self.Show()
        self.BringToFront()


def Icon_from_file(path: str):
    from System.Drawing import Icon
    return Icon(path)
