import json
import subprocess
import urllib.error
import urllib.request
from pathlib import Path


def get_token():
    proc = subprocess.run(
        ["git", "credential", "fill"],
        input="protocol=https\nhost=github.com\n",
        capture_output=True,
        text=True,
    )
    for line in proc.stdout.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1]
    return ""


def get_release_by_tag(repo, tag, token):
    url = f"https://api.github.com/repos/{repo}/releases/tags/{tag}"
    req = urllib.request.Request(url)
    req.add_header("Authorization", f"Bearer {token}")
    req.add_header("User-Agent", "AceChess-Deployer")
    try:
        with urllib.request.urlopen(req) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise


def create_release(repo, tag, name, body, token):
    url = f"https://api.github.com/repos/{repo}/releases"
    payload = {
        "tag_name": tag,
        "target_commitish": "main",
        "name": name,
        "body": body,
        "draft": False,
        "prerelease": False,
    }
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST")
    req.add_header("Authorization", f"Bearer {token}")
    req.add_header("User-Agent", "AceChess-Deployer")
    req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req) as resp:
        res = json.loads(resp.read().decode())
        print(f"Created release {tag}! ID: {res.get('id')}")
        return res


def delete_asset(repo, asset_id, token):
    url = f"https://api.github.com/repos/{repo}/releases/assets/{asset_id}"
    req = urllib.request.Request(url, method="DELETE")
    req.add_header("Authorization", f"Bearer {token}")
    req.add_header("User-Agent", "AceChess-Deployer")
    with urllib.request.urlopen(req) as resp:
        print(f"Deleted asset {asset_id}, status: {resp.status}")


def upload_asset(repo, release_id, file_path: Path, token):
    file_name = file_path.name
    url = f"https://uploads.github.com/repos/{repo}/releases/{release_id}/assets?name={file_name}"
    file_data = file_path.read_bytes()
    print(f"Uploading {file_name} ({len(file_data):,} bytes) to release {release_id}...")
    req = urllib.request.Request(url, data=file_data, method="POST")
    req.add_header("Authorization", f"Bearer {token}")
    req.add_header("User-Agent", "AceChess-Deployer")
    req.add_header("Content-Type", "application/octet-stream")
    with urllib.request.urlopen(req) as resp:
        res = json.loads(resp.read().decode())
        print(f"Uploaded successfully! ID: {res.get('id')}, URL: {res.get('browser_download_url')}")
        return res


def update_release(repo, release_id, name, body, token):
    url = f"https://api.github.com/repos/{repo}/releases/{release_id}"
    payload = {
        "name": name,
        "body": body,
        "prerelease": False,
    }
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="PATCH")
    req.add_header("Authorization", f"Bearer {token}")
    req.add_header("User-Agent", "AceChess-Deployer")
    req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req) as resp:
        res = json.loads(resp.read().decode())
        print(f"Updated release metadata! Name: {res.get('name')}")
        return res


def main():
    repo = "LuanLuftwaffe/acechess-wiki-app"
    tag = "v2.2.0"
    token = get_token()
    if not token:
        print("ERROR: Could not retrieve GitHub token!")
        return 1

    release_name = "AceChess Wiki v2.2.0 (Unified Windows Desktop & Android APK)"
    body_md = """# AceChess Wiki v2.2.0 — Bản Phát Hành Chính Thức

Hệ sinh thái chính thức của **AceChess Wiki (Cẩm Nang Cờ Vương Giả / Vương Giả Vạn Tượng Kỳ)**:

---

### 1. 💻 Bản Desktop Windows v2.2.0: `AceChess_Wiki.exe`
- **Ứng Dụng Hợp Nhất Cửa Sổ Chính & Bong Bóng Nổi**: Tích hợp Sidebar 6 chuyên mục (Trang Chủ + 5 dropdown Nhập Môn, Đội Hình & Meta, Bách Khoa Toàn Thư, Công Cụ, Chế Độ), chuyển đổi ngôn ngữ **VI | EN** đồng bộ với trang web, và 4 tab Cài đặt & Cập nhật.
- **Menu Bong Bóng Nâng Cấp**: Vẽ GDI+ sắc nét theo giao diện Sáng / Tối với 5 dropdown tra cứu nhanh, chọn độ mờ (`30%–100%`), chuyển ngôn ngữ VI | EN, ghim trên cùng và thoát sạch tiến trình.
- **Phím Tắt Toàn Cục & Lưu Trạng Thái**: Mặc định `Alt+Q` bật/tắt cửa sổ nổi in-game, tùy biến phím tắt, tự lưu vị trí & kích thước cửa sổ, kiểm tra cập nhật GitHub và xuất nhật ký chẩn đoán.

---

### 2. 📱 Bản Android: `AceChess_Wiki.apk` (v2.1.0)
- **Cẩm Nang Trực Tuyến & Trợ Lý Bong Bóng Nổi**: Tra cứu nhanh trên màn hình game, hỗ trợ kéo thả, thả vào vùng hủy và xoay màn hình 360° (`fullSensor`).
- **Sạch 100%**: Thuần tra cứu và trợ lý nổi, không can thiệp hệ thống."""

    release = get_release_by_tag(repo, tag, token)
    if not release:
        release = create_release(repo, tag, release_name, body_md, token)
    else:
        print(f"Found Release {tag} (ID: {release['id']})")
        update_release(repo, release["id"], release_name, body_md, token)

    release_id = release["id"]

    print("\n--- 1. Dọn dẹp assets cũ cùng tên trên Release ---")
    for asset in release.get("assets", []):
        name = asset["name"]
        asset_id = asset["id"]
        if name in ("AceChess_Wiki.apk", "AceChess_Wiki.exe"):
            print(f"Deleting old asset {name} (ID: {asset_id})...")
            delete_asset(repo, asset_id, token)

    print("\n--- 2. Upload assets mới ---")
    for fname in ("AceChess_Wiki.exe", "AceChess_Wiki.apk"):
        fpath = Path("dist") / fname
        if fpath.exists():
            upload_asset(repo, release_id, fpath, token)
        else:
            print(f"ERROR: {fpath} not found!")

    print("\n--- HOÀN TẤT DEPLOY RELEASE v2.2.0 THÀNH CÔNG ---")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
