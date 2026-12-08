# KIẾN TRÚC TỔNG THỂ — ACECHESS WIKI APP

> Tài liệu này mô tả kiến trúc thực tế của hệ sinh thái **AceChess Wiki App** trên 2 nền tảng: **Android (`app/`)** và **Windows Desktop (`scripts/desktop_app/`)**.

---

## 1. TỔNG QUAN HỆ THỐNG

AceChess Wiki App là ứng dụng tra cứu **Cẩm Nang Cờ Vương Giả** trực tuyến (`https://covuonggia.vercel.app`) kết hợp **Trợ Lý Bong Bóng Nổi (Floating Bubble)** đè lên màn hình khi chơi game. Ứng dụng vận hành thuần WebView / Overlay, không tích hợp Shizuku, ADB hay can thiệp tệp/bộ nhớ game.

```text
acechess-wiki-app-main/
├── app/                          # Ứng dụng Android (Kotlin, Jetpack Compose, FloatingBubbleService)
│   └── src/
│       ├── main/java/com/acechess/viethoa/
│       │   ├── MainActivity.kt
│       │   ├── core/
│       │   │   ├── bridge/WebAppInterface.kt
│       │   │   ├── bubble/OverlayPermissionHelper.kt
│       │   │   └── web/WebConstants.kt
│       │   ├── service/bubble/FloatingBubbleService.kt
│       │   └── ui/
│       │       ├── screens/HandbookScreen.kt
│       │       └── theme/{Color,Theme,Type}.kt
│       └── test/java/com/acechess/viethoa/
│           ├── WebAppInterfaceOriginTest.kt
│           └── WebConstantsTest.kt
├── scripts/
│   ├── desktop_app/              # Ứng dụng Windows Desktop hợp nhất (WebView2 & Floating Bubble)
│   │   ├── app.py
│   │   ├── desktop_core.py
│   │   ├── desktop_shell.html
│   │   ├── floating_bubble.py
│   │   └── AceChess_Wiki.spec
│   ├── check_github_releases.py
│   ├── manage_github_release.py
│   └── release_to_app_repo.py
├── docs/                         # Tài liệu kiến trúc, kiểm thử và bàn giao
└── dist/                         # Bản phát hành thành phẩm (AceChess_Wiki.apk, AceChess_Wiki.exe)
```

---

## 2. KIẾN TRÚC ỨNG DỤNG ANDROID (`com.acechess.viethoa`)

### 2.1. Màn hình chính (`MainActivity` + `HandbookScreen`)
- `MainActivity.kt` khởi tạo `AceTheme` và hiển thị `HandbookScreen`.
- `HandbookScreen.kt` gồm:
  - Top bar: tiêu đề thương hiệu, nút **Bật/Tắt bong bóng chat**, và nút **Tải lại**.
  - `WebView` nhúng `WebConstants.DEFAULT_WEB_URL` (`https://covuonggia.vercel.app`), hỗ trợ xoay màn hình `fullSensor` không reload nhờ `configChanges` trong `AndroidManifest.xml` và `rememberSaveable` `Bundle`.
  - Tự động chọn `LAYER_TYPE_SOFTWARE` trên emulator và `LAYER_TYPE_HARDWARE` trên thiết bị thật; tự khôi phục trang chủ khi `onRenderProcessGone` xảy ra.

### 2.2. Bảo mật WebView & Cầu nối JS (`WebConstants` + `WebAppInterface`)
- `WebConstants.isAllowedUrl()` giới hạn điều hướng nội bộ trong danh sách domain hợp lệ (`covuonggia.vercel.app`, `covuonggia-wiki.vercel.app`; bổ sung `localhost` / `127.0.0.1` ở bản `DEBUG`). Liên kết ngoài allowlist được chuyển sang trình duyệt ngoài (`Intent.ACTION_VIEW`).
- `WebAppInterface` được gắn vào WebView chính qua tên `AceChess` và `AndroidBridge`. Mọi phương thức `@JavascriptInterface` đều kiểm tra `isOriginAllowed()` trước khi thực thi:
  - Kiểm tra/mở cài đặt quyền Overlay (`isOverlayPermissionGranted`, `openOverlaySettings`).
  - Bật/tắt và kiểm tra trạng thái bong bóng nổi (`toggleFloatingBubble`, `isFloatingBubbleRunning`).
  - Kiểm tra gói game đã cài (`com.tencent.tmgp.osgame` hoặc `com.tencent.tmgp.playhok`) trong `getShizukuStatus()`.

### 2.3. Dịch vụ Bong Bóng Nổi (`FloatingBubbleService`)
- Chạy dạng Foreground Service (`FOREGROUND_SERVICE_TYPE_SPECIAL_USE`, yêu cầu `SYSTEM_ALERT_WINDOW` và `POST_NOTIFICATIONS`).
- Quản lý 3 lớp cửa sổ qua `WindowManager`:
  1. **Đầu bong bóng** (`floating_bubble_head.xml`): kéo thả tự do, tự hít vào cạnh màn hình khi thả (`animateBubbleToEdge`), chạm để mở/đóng cửa sổ nổi.
  2. **Vùng thùng rác** (`floating_remove_target.xml`): hiện khi kéo bong bóng; thả vào sẽ rung phản hồi và dừng service.
  3. **Cửa sổ nổi** (`floating_window_overlay.xml`): chứa thanh trượt chỉnh độ mờ `25%–100%` và `mini_webview` (không gắn `addJavascriptInterface`).

---

## 3. KIẾN TRÚC ỨNG DỤNG WINDOWS DESKTOP (`scripts/desktop_app/`)

1. **Ứng dụng hợp nhất (`app.py` + `desktop_shell.html` + `desktop_core.py`)**:
   - Đảm bảo 1 tiến trình duy nhất (`Mutex` single-instance) và chạy trên thread `STA` với Microsoft Edge WebView2.
   - `MainShellForm` hiển thị giao diện shell hiện đại (`desktop_shell.html` với thanh bên điều hướng nhanh các chuyên mục trên `covuonggia.vercel.app`, 4 tab `Cài đặt & Cập nhật` gồm Giao diện Sáng/Tối/Hệ thống, Phím tắt toàn cục `RegisterHotKey`, Kiểm tra cập nhật GitHub Releases, Giới thiệu & Xuất chẩn đoán) kết hợp panel `WebView2` nạp trực tiếp trang web mà không bị giới hạn `frame-ancestors`.
   - Cấu hình và vị trí cửa sổ được lưu tại `%APPDATA%\AceChess_Wiki\settings.json`; cache WebView2 lưu tại `%APPDATA%\AceChess_Wiki\webview2`.
2. **Bong bóng nổi & Trình đơn nhanh (`floating_bubble.py`)**:
   - `FloatingBubbleForm`: bong bóng tròn `58x58` Always-on-Top kéo thả tự do, lưu vị trí giữa các phiên.
   - `BubblePopupForm`: menu chuột phải bo góc vẽ GDI+ đồng bộ Sáng/Tối kèm icon vector sắc nét, truy cập nhanh các trang, thanh chọn độ mờ nhanh, ghim trên cùng và thoát sạch.
   - `WikiWidgetForm`: cửa sổ nổi in-game có thanh truy cập nhanh, slider chỉnh độ mờ `30%–100%`, kéo cạnh/góc resize, thu gọn và thoát sạch hoàn toàn khi gọi `exit_app()`.
   - Đóng gói thành 1 file duy nhất `dist/AceChess_Wiki.exe` qua `scripts/desktop_app/AceChess_Wiki.spec`.
