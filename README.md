# keycloak-test-automation

Bộ test tự động cho hệ thống đăng nhập Keycloak 26.8.4, viết bằng Python và pytest.

## Cần có

Docker Desktop đang chạy, Python 3.11, Windows PowerShell. Cổng 8180, 9180, 1390 và 8125 còn trống (thêm 5000, 5001 nếu chạy hai ứng dụng mẫu).

## Dựng môi trường

```powershell
powershell -ExecutionPolicy Bypass -File setup.ps1
```

Lệnh này khởi động Keycloak, PostgreSQL, OpenLDAP và Mailpit, tạo `.venv`, cài thư viện, tải Chromium và chờ Keycloak sẵn sàng.

Thêm `-Reset` để xóa dữ liệu Keycloak và dựng lại từ đầu. Cần dùng khi sửa `realm/shop-realm.json`, vì file này chỉ được nạp khi realm chưa tồn tại. Tương tự với `ldap/employees.ldif`.

## Chạy test

```powershell
.venv\Scripts\python.exe -m pytest          # tuần tự
.venv\Scripts\python.exe -m pytest -n 4     # song song, 4 tiến trình
```

## Viết test mới

Fixture nằm trong `conftest.py`. Dữ liệu được xóa khi test xong, kể cả khi test fail.

| Fixture | Dùng để |
| --- | --- |
| `shop` | Ứng dụng `shop-web` trong realm chung. Không đổi cấu hình realm này |
| `user` | Một người dùng riêng cho test |
| `make_user(realm, password, ...)` | Tạo thêm người dùng, hoặc người dùng trong realm khác |
| `make_realm(accessTokenLifespan=7, ...)` | Tạo realm riêng khi cần đổi cấu hình |
| `make_client(realm, secret, ...)` | Tạo thêm ứng dụng; có `secret` thì là ứng dụng có mật khẩu |
| `make_app(name, realm)` | Chạy một ứng dụng web mẫu và đăng ký nó với Keycloak |
| `employee`, `directory` | Một nhân viên riêng trong LDAP; công cụ sửa LDAP |
| `mailbox` | Đọc email Keycloak đã gửi |
| `admin` | Gọi API quản trị |

`support/checks.py` có sẵn các bước kiểm tra từ chối: đúng mã lỗi và không có token nào lọt ra. `support/browser.py` có các thao tác trên trang đăng nhập và ứng dụng sinh mã 6 số.

```python
def test_vi_du(make_realm, make_user):
    app = make_realm(accessTokenLifespan=7)
    user = make_user(app.realm)
    tokens = app.login(user.username, user.password)
    assert tokens["expires_in"] in (6, 7)  # Keycloak làm tròn theo giây
```

Nếu dừng test đột ngột (tắt cửa sổ), realm `test-...`, người dùng `user-...` và nhân viên `nv-...` có thể còn sót. Chạy `setup.ps1 -Reset` để xóa.

Test đăng nhập một lần và hai lớp mở trình duyệt Chromium ẩn. Mỗi tiến trình mở một trình duyệt, nên máy ít RAM thì dùng `-n 2`. Muốn nhìn trình duyệt chạy, thêm `--headed --slowmo 500`.

Khi test trình duyệt fail, trace nằm trong `test-results/`. Mở bằng:

```powershell
.venv\Scripts\python.exe -m playwright show-trace test-results\...\trace.zip
```

## Hai lab riêng

Mỗi lab tự dựng Keycloak riêng rồi tự xóa khi xong, không đụng tới môi trường chính. Lệnh `pytest` thông thường không chạy hai lab này.

```powershell
.venv\Scripts\python.exe -m pytest labs/test_upgrade.py    # nâng cấp 26.7.5 lên 26.8.4, khoảng 6 phút
.venv\Scripts\python.exe -m pytest labs/test_cluster.py    # hai máy chủ sau nginx, khoảng 2-3 phút
```

Nên chạy lần lượt: mỗi Keycloak dùng tới 1,1 GB RAM. Cổng cần trống: 8580 cho lab nâng cấp; 8380, 8381, 8382 cho lab hai máy chủ. Kết quả nâng cấp được phân tích trong [docs/upgrade-report.md](docs/upgrade-report.md).

## Hai ứng dụng mẫu

`apps/webapp.py` là ứng dụng Flask nhỏ, chạy thành hai bản khác nhau để thử đăng nhập một lần:

```powershell
.venv\Scripts\python.exe apps/webapp.py
```

Mở http://localhost:5000, đăng nhập `alice` / `alice-password`, rồi mở http://localhost:5001/account: không bị hỏi mật khẩu. Đăng xuất ở một bên thì bên kia cũng mất phiên. Khi chạy test, mỗi test tự tạo ứng dụng riêng ở cổng trống.

## Tìm hiểu luồng đăng nhập

[docs/oauth-flow.md](docs/oauth-flow.md) giải thích từng bước bằng số liệu thật. Chạy lại phần đó:

```powershell
.venv\Scripts\python.exe explore/trace_login.py
```

## Tài liệu test

- [Test plan](docs/test-plan.md): phạm vi, phân tích rủi ro, cách test
- [Bảng truy vết](docs/traceability.md): rủi ro, test case, điều khoản chuẩn, trạng thái
- [Báo cáo nâng cấp](docs/upgrade-report.md): thay đổi gì, ai bị ảnh hưởng, cách quay lại bản cũ

## Địa chỉ

| Nội dung | Địa chỉ |
| --- | --- |
| Keycloak | http://localhost:8180 (tài khoản quản trị trong `docker-compose.yml`) |
| Kiểm tra sẵn sàng | http://localhost:9180/health/ready |
| Hộp thư thử (Mailpit) | http://127.0.0.1:8125 |
| LDAP | `ldap://127.0.0.1:1390`, 5 nhân viên mẫu trong `ldap/employees.ldif` |

Mọi mật khẩu trong repo chỉ dùng cho máy cá nhân.

## Dừng

`docker compose stop` giữ dữ liệu; `docker compose down -v` xóa cả dữ liệu.
