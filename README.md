# AceChess Wiki App — Cẩm Nang Cờ Vương Giả & Trợ Lý Nổi

Hệ sinh thái ứng dụng tra cứu Cẩm Nang chiến thuật trực tuyến và Trợ lý nổi đa nền tảng (Android & Windows Desktop) dành cho người chơi **Vương Giả Vạn Tượng Kỳ (Cờ Vương Giả / Ace Chess)**.

---

## 🌟 Tính Năng Nổi Bật

### 📱 1. Ứng Dụng Android (`AceChess_Wiki.apk`)
- **Cẩm Nang Trực Tuyến Toàn Diện**: Tra cứu 85 danh tướng, 95 trang bị, 27 đội hình meta chuẩn Client v1.3.0.4.
- **Trợ Lý Bong Bóng Nổi (Floating Bubble)**: Mở và thu nhỏ cửa sổ tra cứu nhanh ngay trên màn hình game mà không cần thoát game, hỗ trợ kéo thả tự do và thả vào vùng hủy.
- **Tự Động Xoay Màn Hình 360° (`fullSensor`)**: Tương thích mượt mà giữa màn hình dọc và màn hình ngang, tối ưu trải nghiệm khi chơi game.
- **Bảo Mật & An Toàn 100%**: Thuần tra cứu thông tin và hiển thị overlay, không can thiệp hệ thống hay can thiệp bộ nhớ game.

### 💻 2. Ứng Dụng Windows Desktop (`AceChess_Wiki.exe`)
- **Giao Diện Hợp Nhất Hiện Đại**: Tích hợp Sidebar 6 chuyên mục (Trang Chủ + 5 dropdown Nhập Môn, Đội Hình & Meta, Bách Khoa Toàn Thư, Công Cụ, Chế Độ), chuyển đổi ngôn ngữ **VI | EN** đồng bộ với trang web, và chế độ Trợ lý Bong bóng nổi trong cùng 1 ứng dụng duy nhất.
- **Tiện Ích Thực Chiến In-Game**: Hỗ trợ phím tắt toàn cục (`Alt+Q` mặc định, tùy biến được), menu bong bóng 5 dropdown + đổi ngôn ngữ nhanh, chỉnh độ mờ (`30%–100%`), ghim trên cùng và tự lưu vị trí/kích thước cửa sổ.
- **Tùy Biến & Tự Động Hóa**: Giao diện Sáng / Tối / Theo hệ thống, khởi động cùng Windows, kiểm tra cập nhật từ GitHub Releases và xuất nhật ký chẩn đoán.
- **Khởi Động Tức Thì & Thoát Sạch**: Không yêu cầu quyền Quản trị viên (UAC Admin), kiểm soát hành vi đóng cửa sổ (`Thông minh` / `Khay hệ thống` / `Thoát hẳn`) và dọn sạch WebView2 khi thoát.

---

## 🚀 Tải Về Cài Đặt (Releases)

Tải trực tiếp bản phát hành mới nhất tại mục [Releases](https://github.com/LuanLuftwaffe/acechess-wiki-app/releases):

| Nền tảng | Tên file | Mô tả | Dung lượng |
|---|---|---|---|
| **Android** | [`AceChess_Wiki.apk`](https://github.com/LuanLuftwaffe/acechess-wiki-app/releases/download/v2.2.0/AceChess_Wiki.apk) | Cài đặt cho điện thoại / máy tính bảng Android (Android 8.0+, bản v2.1.0) | ~13.8 MB |
| **Windows** | [`AceChess_Wiki.exe`](https://github.com/LuanLuftwaffe/acechess-wiki-app/releases/download/v2.2.0/AceChess_Wiki.exe) | Chạy trực tiếp trên Windows 10 / 11 (64-bit, bản hợp nhất v2.2.0) | ~37.6 MB |

---

## 🛠️ Hướng Dẫn Phát Triển & Đóng Gói

### 1. Yêu Cầu Môi Trường
- **Android**: JDK 17+, Android SDK (API 34, compileSdk 34, minSdk 26).
- **Windows Desktop**: Python 3.10+, WebView2 Runtime.

### 2. Biên Dịch Android APK
```powershell
# Chạy toàn bộ bài kiểm thử đơn vị
.\gradlew testDebugUnitTest

# Biên dịch APK Debug
.\gradlew assembleDebug

# Biên dịch APK Release (đã ký số)
.\gradlew assembleRelease
```
*File đầu ra được lưu tại `app/build/outputs/apk/release/`.*

### 3. Đóng Gói Windows Desktop EXE
```powershell
# Biên dịch ứng dụng Windows hợp nhất -> dist/AceChess_Wiki.exe
pyinstaller --noconfirm scripts/desktop_app/AceChess_Wiki.spec
```
*File đầu ra được lưu tại `dist/AceChess_Wiki.exe`.*

---

## 📄 Cấu Trúc Dự Án

```
acechess-wiki-app/
├── app/                  # Mã nguồn ứng dụng Android (Kotlin, Jetpack Compose, FloatingBubbleService)
├── dist/                 # Thư mục chứa các bản phát hành thành phẩm (APK, EXE)
├── docs/                 # Tài liệu kỹ thuật, kiến trúc và hướng dẫn vận hành
├── gradle/               # Wrapper và cấu hình Gradle
├── scripts/
│   └── desktop_app/      # Mã nguồn ứng dụng Windows Desktop (WebView2 & Floating Bubble)
├── build.gradle.kts      # Cấu hình Gradle gốc
├── settings.gradle.kts   # Khai báo module dự án
└── README.md             # Giới thiệu và tài liệu tổng quan
```

---

## 📜 Giấy Phép & Bản Quyền

Dự án phát triển phục vụ cộng đồng người chơi Cờ Vương Giả. Mọi tài nguyên giao diện và dữ liệu tướng tuân thủ bản quyền của nhà phát hành trò chơi.
