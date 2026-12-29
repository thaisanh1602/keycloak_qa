# Báo cáo nâng cấp Keycloak 26.7.5 lên 26.8.4

Ngày test: 29/12/2026. Chạy lại: `.venv\Scripts\python.exe -m pytest labs/test_upgrade.py`

## Kết luận

**Có thể nâng cấp, sau khi xử lý hai việc bên dưới. Phải dừng hệ thống khi nâng cấp.**

Tài khoản, vai trò, xác thực hai lớp và phiên đang mở đều được giữ. Hai thay đổi bảo mật có chủ đích có thể làm hỏng công cụ tự động đang dùng API quản trị:

1. Công cụ gọi API quản trị bằng token của ứng dụng thường sẽ nhận 401.
2. Tài khoản chỉ có quyền `view-clients` không còn đọc được mật khẩu của client.

Kết quả lấy từ dữ liệu mẫu nhỏ. Thời gian dừng thật phụ thuộc kích thước database, cần thử trên bản sao dữ liệu thật.

## Trước và sau khi nâng cấp

| Nội dung | 26.7.5 | 26.8.4 | Đánh giá |
| --- | --- | --- | --- |
| Đăng nhập bằng mật khẩu cũ | Được | Được | Không đổi |
| Mã người dùng (`sub`) và vai trò | sales | sales | Không đổi |
| Người đã cài mã 6 số | Phải nhập mã | Phải nhập mã, không cần cài lại | Không đổi |
| Phiên mở trước khi nâng cấp | | Gia hạn được, không bị văng ra | Không đổi |
| Khóa của realm | | Vẫn các khóa cũ | Không đổi |
| Các trường trong token, cấu hình realm | | Giống hệt | Không đổi |
| Mật khẩu client, khi xem bằng quyền `view-clients` | Thấy nguyên văn | `**********` | **Đổi, có chủ đích** |
| API quản trị, khi gọi bằng token của ứng dụng thường | 200 | 401 | **Đổi, có chủ đích** |
| Tài khoản đang bị khóa tạm do nhập sai | Bị khóa | Được mở khóa | **Đổi, một lần** |

## Ai bị ảnh hưởng, cần làm gì

| Thay đổi | Ai bị ảnh hưởng | Việc cần làm |
| --- | --- | --- |
| API quản trị kiểm tra token được cấp cho ai (từ 26.8.2) | Script, service account và công cụ tự viết gọi `/admin/realms/...` bằng client riêng. `admin-cli` và trang quản trị không bị ảnh hưởng | Gán client scope `kc-admin-api` cho các client đó. Scope này chỉ có sau khi nâng cấp, nên phải gán ngay trong lúc nâng cấp, trước khi bật lại công cụ |
| Ẩn mật khẩu client (từ 26.8.0) | Công cụ đọc mật khẩu client bằng quyền `view-clients` | Cấp `manage-clients` nếu thật sự cần, hoặc lấy mật khẩu từ kho bí mật. Lưu ý công cụ vẫn nhận mã 200, chỉ có giá trị là dấu sao, nên lỗi dễ bị bỏ sót |
| Số lần nhập sai chuyển từ bộ nhớ sang database (từ 26.8.0) | Tài khoản đang bị khóa tạm lúc nâng cấp | Không cần làm gì. Từ bản mới, khóa tạm được giữ cả khi khởi động lại |

**Đọc từ ghi chú nâng cấp, chưa test.** Cần kiểm tra nếu hệ thống có dùng:

- Quên mật khẩu chỉ gửi một email mỗi 30 giây cho cùng một người (26.8.3).
- SMTP bật StartTLS sẽ bắt buộc mã hóa; máy chủ email không hỗ trợ thì không gửi được (26.8.1).
- Tự động gộp tài khoản từ nơi đăng nhập bên ngoài đòi email đã xác minh (26.8.2).
- Phần nút đăng nhập bên ngoài được thiết kế lại, ảnh hưởng giao diện tùy chỉnh (26.8.0).

## Có phải dừng hệ thống không

Kiểm tra bằng lệnh `update-compatibility` của Keycloak:

| Nâng cấp | Mã trả về | Nghĩa |
| --- | --- | --- |
| 26.7.5 lên 26.8.4 | 3 | Phải dừng mọi máy chủ |
| 26.8.3 lên 26.8.4 | 0 | Nâng cấp từng máy, không cần dừng |

Hãy chạy lại lệnh này với đúng cấu hình của hệ thống thật, vì kết quả phụ thuộc cả cấu hình.

## Các bước nâng cấp

1. Liệt kê các client đang gọi API quản trị và nơi đang đọc mật khẩu client.
2. Tạm dừng các công cụ tự động dùng API quản trị.
3. Dừng mọi máy chủ Keycloak.
4. Sao lưu database: `pg_dump -U keycloak -Fc keycloak > truoc-nang-cap.dump`. Cất bản sao ở nơi khác.
5. Khởi động bản 26.8.4 với database cũ. Keycloak tự chuyển đổi dữ liệu. Chờ `/health/ready` trả về `UP`.
6. Gán scope `kc-admin-api` cho các client ở bước 1.
7. Kiểm tra: đăng nhập thường, đăng nhập hai lớp, một lần gọi API quản trị từ công cụ tự động.
8. Mở lại cho người dùng và các công cụ.

## Quay lại bản cũ

Không thể chạy bản 26.7.5 trên database đã chuyển đổi. Phải khôi phục từ bản sao lưu:

1. Dừng Keycloak.
2. Xóa database và tạo lại: `dropdb --force keycloak`, `createdb keycloak`.
3. Khôi phục: `pg_restore -d keycloak --exit-on-error truoc-nang-cap.dump`.
4. Khởi động bản 26.7.5.

Đã test: sau khi khôi phục, mọi kết quả quan sát giống hệt trước khi nâng cấp. **Mọi thay đổi sau lúc sao lưu sẽ mất**: tài khoản mới tạo và mật khẩu mới đổi trong thời gian chạy bản 26.8.4 không còn. Vì vậy nên quyết định quay lại sớm, trước khi mở cho người dùng.
