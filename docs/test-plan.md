# Test plan: hệ thống đăng nhập Keycloak

Phiên bản được test: Keycloak 26.8.4. Lập ngày 29/12/2026.
Danh sách test đối chiếu với rủi ro và tài liệu chuẩn nằm ở [traceability.md](traceability.md). Luồng đăng nhập được giải thích ở [oauth-flow.md](oauth-flow.md).

## 1. Mục tiêu và phạm vi

Trả lời câu hỏi: *người không có quyền có vào được không, và người có quyền có vào được ổn định không, kể cả sau khi nâng cấp?*

| Trong phạm vi | Ngoài phạm vi |
| --- | --- |
| Giao thức đăng nhập, token, đăng nhập một lần | Đăng nhập thật bằng Google, Facebook |
| Xác thực hai lớp, chống dò mật khẩu, quên mật khẩu | Kerberos, SAML |
| LDAP, liên kết tài khoản, phân quyền quản trị | Giao diện quản trị |
| Nâng cấp 26.7.5 lên 26.8.4, chạy hai máy chủ | Tải, quét lỗ hổng tự động, triển khai thật |

## 2. Phân tích rủi ro theo từng bước đăng nhập

| Bước | Kẻ tấn công lấy hoặc làm được gì | Dùng để làm gì | Hệ thống chặn thế nào | Rủi ro |
| --- | --- | --- | --- | --- |
| 1. Chuyển sang Keycloak | Sửa địa chỉ quay về; bỏ hoặc hạ cấp PKCE | Nhận mã thay cho người dùng | So khớp địa chỉ đã đăng ký; bắt buộc PKCE S256 | R02, R03 |
| 2. Nhập mật khẩu | Dò mật khẩu; lợi dụng quên mật khẩu; né bước hai lớp | Vào bằng tài khoản người khác | Khóa tạm, thông báo giống nhau, hai lớp bắt buộc | R09, R10, R11 |
| 3. Quay về ứng dụng | Đọc mã trong lịch sử, log; ghép phản hồi của mình vào trình duyệt nạn nhân | Đổi mã lấy token; khiến nạn nhân dùng nhầm tài khoản | Mã dùng một lần, sống 60 giây; `state`, `nonce` | R01, R04 |
| 4. Đổi mã lấy token | Có mã nhưng thiếu verifier; giả làm ứng dụng khác | Lấy token | Kiểm tra PKCE, client và địa chỉ quay về | R01, R05 |
| 5. Dùng token | Sửa token; dùng token trộm được hoặc của realm khác | Gọi API dưới tên người khác | Chữ ký, `iss`, `aud`, `exp`; thu hồi; refresh token dùng một lần | R06, R07 |
| Sau đăng nhập | Dùng lại phiên chưa đóng | Tiếp tục truy cập sau khi người dùng đã đăng xuất | Đăng xuất một lần, hết hạn phiên | R08 |

Ngoài luồng này còn có rủi ro vận hành: nhân viên đã nghỉ, trùng email, vượt quyền quản trị, nâng cấp, mất một máy chủ (R12–R16).

**Mức rủi ro.** Cao: có thể chiếm tài khoản, vượt quyền, hoặc làm nhiều người không đăng nhập được. Trung bình: gây phiền nhưng không lộ quyền. Đây là đánh giá định tính, không dựa trên số liệu sự cố.

## 3. Cách test

| Tầng | Dùng cho | Công cụ |
| --- | --- | --- |
| HTTP | Giao thức, token, phân quyền quản trị | pytest, httpx, PyJWT |
| Trình duyệt | Đăng nhập một lần, hai lớp, passkey | Playwright |
| Hạ tầng | LDAP, email, nâng cấp, hai máy chủ | Docker Compose, OpenLDAP, Mailpit |

Nguyên tắc:

- **Ưu tiên HTTP.** Chỉ mở trình duyệt khi hành vi cần kiểm tra nằm ở trình duyệt.
- **Test từ chối phải kiểm tra cả hậu quả.** Đúng mã lỗi là chưa đủ, phải chứng minh không có token nào được cấp.
- **Mỗi test một người dùng riêng**, tự tạo và tự xóa.
- **Đổi cấu hình thì dùng realm riêng.** Không sửa realm `shop`.
- **Không chờ thời gian thật.** Đặt thời hạn vài giây trong realm riêng.
- **Mỗi test ghi mã test và điều khoản chuẩn**, để khi fail biết ngay quy định nào bị vi phạm.

## 4. Môi trường và dữ liệu

Môi trường dựng bằng `setup.ps1`. Các cấu hình dưới đây của realm `shop` đọc từ máy chủ ngày 29/12/2026 và ảnh hưởng tới test:

| Cấu hình | Giá trị hiện tại | Cần cho test |
| --- | --- | --- |
| Chống dò mật khẩu | Tắt, ngưỡng 30 lần | PRO-01, PRO-02, CLU-04: bật và hạ ngưỡng ở realm riêng |
| Quên mật khẩu, máy chủ email | Tắt, chưa có | PRO-03, PRO-04: bật và nối Mailpit |
| Thời hạn mã / access token | 60 giây / 300 giây | OIDC-06, TOK-03: hạ ở realm riêng |
| Mã 6 số | Chu kỳ 30 giây, lệch cho phép 1, không dùng lại | MFA-01 đến MFA-03 |
| Client có sẵn để test | Chỉ `shop-web` (public) | OIDC-05, OIDC-09, TOK-05: test tự tạo client bằng fixture `make_client` |

Chỉ dùng dữ liệu giả. Không ghi token hay mật khẩu vào log, ảnh chụp hoặc repo.

## 5. Kết quả rà lại danh sách test case

Danh sách ban đầu có 55 test case (41 Cao, 14 Trung bình). Cách viết của các test sau cần làm rõ:

| Test | Cần làm rõ |
| --- | --- |
| OIDC-04 | Kết quả là chuyển hướng 302 về ứng dụng kèm `error=invalid_request`, không phải mã 400 |
| TOK-01 | Access token ban đầu không có `aud`. Đã thêm audience mapper `shop-api` để kiểm tra đủ bốn điều kiện |
| TOK-06 | "Không xin được token mới" chưa đủ. Cần ghi nhận access token cũ còn dùng được bao lâu, vì API tự kiểm tra chữ ký sẽ không biết tài khoản đã khóa |
| SSO-02 | Mất phiên ở Keycloak chưa có nghĩa là ứng dụng B đã đăng xuất. B phải nhận được back-channel logout. Ứng dụng mẫu nhận qua `host.docker.internal` |
| SSO-04 | Tài liệu nêu thời gian chờ có thể kéo dài thêm 2 phút khi không dùng persistent user sessions. Đã xác nhận: ở đây không có 2 phút này |
| MFA-02 | Mã vừa hết chu kỳ **vẫn được chấp nhận**, vì Keycloak cho lệch 1 chu kỳ. "Quá hạn" phải là mã cũ từ 2 chu kỳ trở lên |
| ADM-03 | Đã xác nhận: trả về 403 |
| CLU-04 | Theo ghi chú nâng cấp, số lần sai nay mặc định lưu trong database. Test này bảo vệ thay đổi đó |

**Đã thêm 5 test case**, vì danh sách ban đầu chưa kiểm tra các tình huống này:

| Mã | Tình huống | Kết quả đã thấy | Lý do thêm |
| --- | --- | --- | --- |
| OIDC-11 | Đổi `redirect_uri` khi đổi mã | 400 `invalid_grant` | OIDC-03 chỉ kiểm tra bước 1 |
| OIDC-12 | Đổi mã mà không gửi `code_verifier` | 400 `invalid_grant` | Khác với gửi sai (OIDC-02) |
| OIDC-13 | Hạ PKCE xuống `plain` | 302, `error=invalid_request` | Tấn công hạ cấp |
| TOK-09 | Token đổi sang `alg: none`, bỏ chữ ký | `/userinfo` trả 401 | Lỗi kinh điển của thư viện JWT |
| SSO-07 | Đăng xuất với địa chỉ quay về lạ | 400, không chuyển hướng | Tránh bị lợi dụng để dẫn tới trang giả |

Tổng là 60 test case, 46 mức Cao.

## 6. Thứ tự thực hiện

| Giai đoạn | Nhóm test | Số test | Trạng thái |
| --- | --- | --- | --- |
| 5 | OIDC, TOK | 22 | Xong |
| 6 | SSO, MFA | 14 | Xong |
| 7 | PRO, FED, ADM | 15 | Xong |
| 8 | UPG, CLU | 9 | Xong |

Trong mỗi nhóm, viết test mức Cao trước. Trạng thái từng test nằm ở bảng truy vết.

## 7. Điều kiện bắt đầu và kết thúc

**Bắt đầu một lượt chạy:** `/health/ready` trả về `UP`, đúng phiên bản Keycloak cần test.

**Hoàn thành một nhóm:**

- Mọi test mức Cao trong nhóm đạt, hoặc có lỗi đã ghi nhận kèm cách tái hiện.
- Chạy 5 lần liên tiếp cho cùng kết quả; hai lab ở giai đoạn 8 chạy 2 lần, vì mỗi lần mất vài phút. Test chập chờn được coi là test hỏng, không chạy lại cho đến khi xanh.
- Bảng truy vết đã cập nhật.

**Khi test fail:** ưu tiên nghi ngờ test và cấu hình, sau đó đối chiếu tài liệu chuẩn, cuối cùng mới kết luận là lỗi Keycloak. Lỗi bảo mật thật phải báo riêng cho dự án Keycloak, không mở issue công khai.

## 8. Rủi ro của chính việc test

| Rủi ro | Cách xử lý |
| --- | --- |
| Test chỉ kiểm tra mã lỗi nên bỏ sót token bị cấp | Kiểm tra hậu quả; thử cố ý làm hỏng cấu hình để chắc test có fail |
| Mã 6 số chập chờn ở ranh giới 30 giây | Chờ sang chu kỳ mới nếu mã sắp hết hạn |
| Test ảnh hưởng nhau khi chạy song song | Người dùng riêng, realm riêng |
| Máy yếu nên Keycloak khởi động chậm (đã đo 2–4 phút) | Chờ theo trạng thái sẵn sàng, không chờ số giây cố định |
