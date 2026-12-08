# Trung Tâm Tài Liệu — AceChess Wiki App

Chào mừng bạn đến với trung tâm tài liệu kỹ thuật của **AceChess Wiki App**.

---

## 1. Danh Mục Tài Liệu
- [ARCHITECTURE.md](ARCHITECTURE.md): Kiến trúc ứng dụng đa nền tảng (Android Jetpack Compose & Windows Desktop).
- [MANUAL_TEST_ANDROID14.md](MANUAL_TEST_ANDROID14.md): Quy trình kiểm thử thủ công quyền thông báo và Foreground Service trên Android 13/14.
- [SESSION_HANDOFF_20261115.md](reports/SESSION_HANDOFF_20261115.md): Biên bản bàn giao quá trình tách sạch app chính khỏi Add-on Patcher.
- [dist/README.md](../dist/README.md): Danh mục các bản phát hành thành phẩm (Android APK & Windows EXE).

---

## 2. Các Nền Tảng Hỗ Trợ
1. **Android Application (`app/`)**:
   - Ngôn ngữ: Kotlin, Jetpack Compose.
   - Trợ lý nổi: `FloatingBubbleService` (kéo thả tự do, mở nhanh cửa sổ tra cứu in-game).
   - WebView an toàn: `WebAppInterface` tích hợp bảo vệ Origin, chống crash.
2. **Windows Desktop Application (`scripts/desktop_app/`)**:
   - Nền tảng: Microsoft Edge WebView2 + `pywebview` / WinForms.
   - Hỗ trợ cửa sổ tiêu chuẩn (`app.py`) và chế độ bong bóng nổi in-game (`floating_bubble.py`).
