# keycloak-test-automation

Bộ test tự động cho hệ thống đăng nhập một lần Keycloak 26.8.4: OAuth 2.0, OpenID Connect, xác thực hai lớp, LDAP, phân quyền quản trị, nâng cấp phiên bản và chạy hai máy chủ.

**Công cụ:** Python, pytest, Playwright, Docker Compose, GitHub Actions, Java và PIT cho phần mở rộng.

| Nhóm | Số test case | Kiểm tra điều gì |
| --- | --- | --- |
| Giao thức đăng nhập, token | 22 | Mã dùng một lần, PKCE, chữ ký, thu hồi, đổi khóa |
| Đăng nhập một lần, hai lớp | 14 | Hai ứng dụng mẫu, mã 6 số, passkey trên thiết bị ảo |
| Bảo vệ tài khoản, LDAP, quản trị | 15 | Khóa tạm, quên mật khẩu, trùng email, vượt quyền |
| Nâng cấp, hai máy chủ | 9 | 26.7.5 lên 26.8.4, khôi phục, tắt một máy |

Mỗi test case gắn với một rủi ro và một điều khoản trong tài liệu chuẩn: xem [bảng truy vết](docs/traceability.md).

## Một số phát hiện

- **Nhân viên đã bị xóa khỏi LDAP vẫn giữ được phiên đang mở** với cấu hình mặc định, do bộ nhớ đệm. Tắt bộ nhớ đệm của LDAP thì bị chặn ngay.
- **Nâng cấp lên 26.8.4 làm hỏng công cụ gọi API quản trị bằng client riêng**: token cũ dùng được nay nhận 401. Cách xử lý có trong [báo cáo nâng cấp](docs/upgrade-report.md).
- **Khóa tài khoản không chặn ngay ở mọi nơi**: API chỉ tự kiểm tra chữ ký vẫn chấp nhận token tới khi hết hạn.
- **Lệch chuẩn nhỏ**: sai mật khẩu client trả `unauthorized_client`, trong khi RFC 6749 quy định `invalid_client`.

## Test có đáng tin không

Test xanh chưa chắc đã kiểm tra đúng, nên với các nhóm chính, cấu hình được cố ý làm yếu (tắt PKCE, cho dùng lại mã 6 số, tự gộp tài khoản trùng email...) để chắc chắn test liên quan phải fail. Phần Java được đo bằng mutation testing: 20 trên 20 lỗi cài vào bị phát hiện.

## Cần có

Docker đang chạy, Python 3.11, khoảng 4 GB RAM trống cho Docker. Cổng 8180, 9180, 1390 và 8125 còn trống (thêm 5000, 5001 nếu chạy hai ứng dụng mẫu).

## Dựng môi trường

```powershell
powershell -ExecutionPolicy Bypass -File setup.ps1    # Windows
./setup.sh                                             # Linux, macOS
```

Lệnh này khởi động Keycloak, PostgreSQL, OpenLDAP và Mailpit, tạo `.venv`, cài thư viện, tải Chromium và chờ Keycloak sẵn sàng.

Thêm `-Reset` (Windows) hoặc `--reset` (Linux, macOS) để xóa dữ liệu Keycloak và dựng lại từ đầu. Cần dùng khi sửa `realm/shop-realm.json`, vì file này chỉ được nạp khi realm chưa tồn tại. Tương tự với `ldap/employees.ldif`.

## Chạy test

Trên Linux và macOS, thay `.venv\Scripts\python.exe` bằng `.venv/bin/python`.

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

## Các lab riêng

Mỗi lab tự dựng Keycloak riêng rồi tự xóa khi xong, không đụng tới môi trường chính. Lệnh `pytest` thông thường không chạy các lab này.

```powershell
.venv\Scripts\python.exe -m pytest labs/test_upgrade.py    # nâng cấp 26.7.5 lên 26.8.4, khoảng 6 phút
.venv\Scripts\python.exe -m pytest labs/test_cluster.py    # hai máy chủ sau nginx, khoảng 2-3 phút

mvn -f extension verify                                     # cần Java 17 và Maven
.venv\Scripts\python.exe -m pytest labs/test_extension.py  # quy tắc mật khẩu tự viết
```

Nên chạy lần lượt: mỗi Keycloak dùng tới 1,1 GB RAM. Cổng cần trống: 8580 cho lab nâng cấp; 8380, 8381, 8382 cho lab hai máy chủ; 8680 cho lab phần mở rộng. Kết quả nâng cấp được phân tích trong [docs/upgrade-report.md](docs/upgrade-report.md).

## Phần mở rộng

`extension/` là một quy tắc mật khẩu viết bằng Java: cấm mật khẩu chứa tên công ty, kể cả khi viết hoa, bỏ dấu hay thay ký tự (`$h0p`). Dùng trong realm: `forbiddenWords(shop,keycloak)`.

`mvn verify` chạy unit test rồi mutation testing; dưới 90% thì build fail. Báo cáo nằm ở `extension/target/pit-reports/index.html`.

## CI

- `test.yml`: chạy mỗi lần push, gồm bộ test chính, phần mở rộng và hai lab.
- `latest-version.yml`: sáng thứ Hai hàng tuần chạy bộ test chính với Keycloak mới nhất, để biết sớm thay đổi. Fail ở đây là tín hiệu cần đọc ghi chú nâng cấp, không hẳn là lỗi code.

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
