# keycloak-test-automation

Bộ test tự động cho hệ thống đăng nhập Keycloak 26.8.4, viết bằng Python và pytest.

## Cần có

Docker Desktop đang chạy, Python 3.11, Windows PowerShell. Cổng 8180 và 9180 còn trống.

## Dựng môi trường

```powershell
powershell -ExecutionPolicy Bypass -File setup.ps1
```

Lệnh này khởi động Keycloak và PostgreSQL, tạo `.venv`, cài thư viện và chờ Keycloak sẵn sàng.

Thêm `-Reset` để xóa dữ liệu Keycloak và dựng lại từ đầu. Cần dùng khi sửa `realm/shop-realm.json`, vì file này chỉ được nạp khi realm chưa tồn tại.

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
| `admin` | Gọi API quản trị |

`support/checks.py` có sẵn các bước kiểm tra từ chối: đúng mã lỗi và không có token nào lọt ra.

```python
def test_vi_du(make_realm, make_user):
    app = make_realm(accessTokenLifespan=7)
    user = make_user(app.realm)
    tokens = app.login(user.username, user.password)
    assert tokens["expires_in"] == 7
```

Nếu dừng test đột ngột (tắt cửa sổ), realm `test-...` và người dùng `user-...` có thể còn sót. Chạy `setup.ps1 -Reset` để xóa.

## Tìm hiểu luồng đăng nhập

[docs/oauth-flow.md](docs/oauth-flow.md) giải thích từng bước bằng số liệu thật. Chạy lại phần đó:

```powershell
.venv\Scripts\python.exe explore/trace_login.py
```

## Tài liệu test

- [Test plan](docs/test-plan.md): phạm vi, phân tích rủi ro, cách test
- [Bảng truy vết](docs/traceability.md): rủi ro, test case, điều khoản chuẩn, trạng thái

## Địa chỉ

| Nội dung | Địa chỉ |
| --- | --- |
| Keycloak | http://localhost:8180 (tài khoản quản trị trong `docker-compose.yml`) |
| Kiểm tra sẵn sàng | http://localhost:9180/health/ready |

Mọi mật khẩu trong repo chỉ dùng cho máy cá nhân.

## Dừng

`docker compose stop` giữ dữ liệu; `docker compose down -v` xóa cả dữ liệu.
