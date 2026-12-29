# Bảng truy vết: rủi ro → test case → tài liệu chuẩn

Ưu tiên: C là Cao, T là Trung bình. Trạng thái **Tự động** là đã có test chạy được.
Tổng cộng 60 test case: 55 test ban đầu và 5 test thêm ở giai đoạn 3 (OIDC-11, OIDC-12, OIDC-13, TOK-09, SSO-07).

Test tự động nằm ở `tests/test_oidc.py`, `test_tokens.py`, `test_sso.py`, `test_mfa.py`, `test_protection.py`, `test_federation.py` và `test_admin.py`; nhóm UPG và CLU nằm ở `labs/`; mỗi test ghi mã và điều khoản trong docstring.

## 1. Rủi ro

| Mã | Rủi ro | Mức | Test case |
| --- | --- | --- | --- |
| R01 | Mã đăng nhập bị trộm rồi đổi lấy token | Cao | OIDC-01, OIDC-02, OIDC-05, OIDC-06, OIDC-11, OIDC-12 |
| R02 | Mã được gửi tới địa chỉ của kẻ xấu | Cao | OIDC-03 |
| R03 | Bỏ qua hoặc hạ cấp PKCE | Cao | OIDC-04, OIDC-13 |
| R04 | Ghép phản hồi đăng nhập của người khác vào trình duyệt nạn nhân | Cao | OIDC-07, OIDC-08 |
| R05 | Giả làm ứng dụng, hoặc ứng dụng thu mật khẩu người dùng | Cao | OIDC-09, OIDC-10 |
| R06 | Token giả hoặc của nơi khác được chấp nhận | Cao | TOK-01, TOK-02, TOK-07, TOK-08, TOK-09 |
| R07 | Token bị trộm vẫn dùng được lâu dài | Cao | TOK-03, TOK-04, TOK-05, TOK-06 |
| R08 | Phiên không đóng khi cần, lẫn giữa người dùng, hoặc đăng xuất dẫn tới trang giả | Cao | SSO-02, SSO-03, SSO-04, SSO-05, SSO-06, SSO-07 |
| R09 | Né được bước xác thực hai lớp | Cao | MFA-01, MFA-02, MFA-03, MFA-04, MFA-05, MFA-06, MFA-07 |
| R10 | Dò được mật khẩu | Cao | PRO-01, PRO-02, PRO-05, CLU-04 |
| R11 | Chiếm tài khoản hoặc dò email qua chức năng quên mật khẩu | Cao | PRO-03, PRO-04 |
| R12 | Nhân viên đã nghỉ vẫn vào được, hoặc nhận sai quyền từ LDAP | Cao | FED-01, FED-02, FED-03, FED-04, FED-05 |
| R13 | Chiếm tài khoản nhờ trùng email | Cao | FED-06 |
| R14 | Quản trị viên vượt quyền hoặc đọc được bí mật | Cao | ADM-01, ADM-02, ADM-03, ADM-04, UPG-03 |
| R15 | Nâng cấp làm mất tài khoản, quyền, hoặc không quay lại được | Cao | UPG-01, UPG-02, UPG-04, UPG-05 |
| R16 | Mất một máy chủ làm người dùng mất phiên | Cao | CLU-01, CLU-02, CLU-03 |
| R17 | Người dùng phải nhập mật khẩu nhiều lần | Trung bình | SSO-01 |

Mọi rủi ro mức Cao đều có ít nhất một test case mức Cao.

## 2. Test case và điều khoản

Với hành vi không có tài liệu chuẩn quy định, cột Điều khoản dẫn tài liệu Keycloak. Khi đó test chỉ xác nhận Keycloak làm đúng như mô tả, không phải tuân thủ chuẩn.

### Giao thức đăng nhập

| Test | ƯT | Điều khoản | Nội dung quy định | Trạng thái |
| --- | --- | --- | --- | --- |
| OIDC-01 | C | RFC 6749 §4.1.2 | Mã không được dùng quá một lần; nên thu hồi token đã cấp | **Tự động** |
| OIDC-02 | C | RFC 7636 §4.6 | Verifier không khớp thì phải trả `invalid_grant` | **Tự động** |
| OIDC-03 | C | RFC 6749 §3.1.2.4; RFC 9700 §4.1.3 | Địa chỉ quay về sai thì không được chuyển hướng tới đó | **Tự động** |
| OIDC-04 | C | RFC 7636 §4.4.1 | Thiếu `code_challenge` khi bắt buộc thì trả `invalid_request` | **Tự động** |
| OIDC-05 | C | RFC 6749 §4.1.3 | Mã chỉ dùng được cho client đã được cấp | **Tự động** |
| OIDC-06 | T | RFC 6749 §4.1.2 | Mã phải hết hạn sau thời gian ngắn | **Tự động** |
| OIDC-07 | C | RFC 6749 §4.1.2, §10.12 | Phải trả lại đúng `state` đã nhận | **Tự động** |
| OIDC-08 | C | OIDC Core §3.1.3.7 | `nonce` trong ID token phải trùng giá trị đã gửi | **Tự động** |
| OIDC-09 | C | RFC 6749 §3.2.1, §5.2 | Client có mật khẩu phải xác thực; sai thì `invalid_client`. **Keycloak lệch chuẩn, xem mục 3** | **Tự động** |
| OIDC-10 | T | RFC 9700 §2.4 | Không được dùng cách xin token bằng mật khẩu người dùng | **Tự động** |
| OIDC-11 | C | RFC 6749 §4.1.3 | `redirect_uri` ở hai bước phải giống hệt nhau | **Tự động** |
| OIDC-12 | C | RFC 7636 §4.6; RFC 9700 §2.1.1 | Phải kiểm tra verifier trước khi cấp token | **Tự động** |
| OIDC-13 | C | RFC 9700 §2.1.1; RFC 7636 §7.2 | Nên dùng cách băm không để lộ verifier, tức S256 | **Tự động** |

### Token

| Test | ƯT | Điều khoản | Nội dung quy định | Trạng thái |
| --- | --- | --- | --- | --- |
| TOK-01 | C | OIDC Core §3.1.3.7; RFC 7519 §7.2 | Các bước kiểm tra ID token và JWT | **Tự động** |
| TOK-02 | C | RFC 8725 §3.3; RFC 6750 §3.1 | Chữ ký sai thì từ chối cả token, trả `invalid_token` | **Tự động** |
| TOK-03 | C | RFC 7519 §4.1.4; RFC 6750 §3.1 | Không chấp nhận token sau thời điểm `exp` | **Tự động** |
| TOK-04 | C | RFC 9700 §4.14.2 | Đổi refresh token mỗi lần dùng; dùng lại cái cũ thì hủy cả cái mới | **Tự động** |
| TOK-05 | C | RFC 7009 §2.1; RFC 7662 §2.2 | Token đã thu hồi có `active` là `false` | **Tự động** |
| TOK-06 | C | RFC 6749 §5.2, §6 | Refresh token không còn hợp lệ thì `invalid_grant` | **Tự động** |
| TOK-07 | T | OIDC Core §10.1.1 | Đổi khóa ký, vẫn công bố khóa cũ một thời gian | **Tự động** |
| TOK-08 | C | RFC 7519 §4.1.1; RFC 8725 §3.8 | Phải kiểm tra nơi cấp | **Tự động** |
| TOK-09 | C | RFC 8725 §3.1, §3.2 | Phải kiểm tra thuật toán ký, không tin header. Gồm cả ký HS256 bằng khóa công khai | **Tự động** |

### Đăng nhập và đăng xuất một lần

| Test | ƯT | Điều khoản | Nội dung quy định | Trạng thái |
| --- | --- | --- | --- | --- |
| SSO-01 | C | OIDC Core §3.1.2.3 | Người đã đăng nhập không bắt buộc phải xác thực lại | **Tự động** |
| SSO-02 | C | OIDC RP-Initiated Logout §2; Back-Channel Logout §2.7 | Ứng dụng nhận yêu cầu đăng xuất phải xóa phiên của mình | **Tự động** |
| SSO-03 | T | OIDC Core §3.1.2.1 | `prompt=login`: nên yêu cầu xác thực lại | **Tự động** |
| SSO-04 | T | Keycloak: Session and token timeouts | Phiên hết hạn khi không hoạt động | **Tự động** |
| SSO-05 | C | Keycloak: Revoking active sessions | Xóa phiên làm refresh token mất hiệu lực | **Tự động** |
| SSO-06 | C | OIDC Core §2 | `sub` xác định đúng người dùng của phiên | **Tự động** |
| SSO-07 | C | OIDC RP-Initiated Logout §3 | Địa chỉ không khớp đăng ký thì không được chuyển hướng | **Tự động** |

### Xác thực hai lớp

| Test | ƯT | Điều khoản | Nội dung quy định | Trạng thái |
| --- | --- | --- | --- | --- |
| MFA-01 | C | RFC 6238 §4.2 | Cách tính mã theo thời gian | **Tự động** |
| MFA-02 | C | RFC 6238 §5.2 | Chỉ nên cho lệch tối đa một chu kỳ | **Tự động** |
| MFA-03 | C | RFC 6238 §5.2 | Không được chấp nhận cùng một mã lần thứ hai | **Tự động** |
| MFA-04 | C | Keycloak: Creating an OTP | Bắt buộc cài đặt trước khi vào | **Tự động** |
| MFA-05 | T | WebAuthn §7.2 (số mục chưa đối chiếu) | Các bước kiểm tra phản hồi của passkey | **Tự động** |
| MFA-06 | T | Keycloak: Recovery Codes | Mỗi mã khôi phục dùng một lần | **Tự động** |
| MFA-07 | C | OIDC Core §3.1.2.3 | Phải xác thực xong mới cấp mã | **Tự động** |

### Bảo vệ tài khoản

| Test | ƯT | Điều khoản | Nội dung quy định | Trạng thái |
| --- | --- | --- | --- | --- |
| PRO-01 | C | RFC 6749 §10.10; Keycloak: Brute force attacks | Phải chống dò thông tin đăng nhập | **Tự động** |
| PRO-02 | T | Keycloak: Brute force attacks | Khóa tạm tự hết hạn | **Tự động** |
| PRO-03 | C | OWASP Forgot Password Cheat Sheet | Thông báo giống nhau dù tài khoản có tồn tại hay không | **Tự động** |
| PRO-04 | C | OWASP Forgot Password Cheat Sheet | Liên kết chỉ dùng một lần và có hạn | **Tự động** |
| PRO-05 | T | Keycloak: Password policies | Mật khẩu mới phải đạt quy tắc | **Tự động** |

### LDAP và nơi đăng nhập bên ngoài

| Test | ƯT | Điều khoản | Nội dung quy định | Trạng thái |
| --- | --- | --- | --- | --- |
| FED-01 | C | Keycloak: Configuring federated LDAP storage | Đăng nhập bằng tài khoản LDAP | **Tự động** |
| FED-02 | C | Keycloak: Configuring federated LDAP storage | Mật khẩu được kiểm tra tại LDAP | **Tự động** |
| FED-03 | C | Keycloak: Synchronizing LDAP users to Keycloak | Người dùng bị xóa ở LDAP | **Tự động** |
| FED-04 | T | Keycloak: Configuring federated LDAP storage | Hành vi khi mất kết nối LDAP | **Tự động** |
| FED-05 | T | Keycloak: LDAP mappers | Nhóm LDAP thành vai trò | **Tự động** |
| FED-06 | C | OIDC Core §5.7; Keycloak: Default first login flow authenticators | Chỉ `iss` và `sub` xác định người dùng, email thì không | **Tự động** |

### Phân quyền quản trị

| Test | ƯT | Điều khoản | Nội dung quy định | Trạng thái |
| --- | --- | --- | --- | --- |
| ADM-01 | C | RFC 9110 §15.5.4; RFC 9700 §2.3 | Hiểu yêu cầu nhưng từ chối thì trả 403 | **Tự động** |
| ADM-02 | C | RFC 9110 §15.5.4; Keycloak: Granting admin roles to users | Quyền xem không bao gồm quyền sửa | **Tự động** |
| ADM-03 | C | Keycloak: Dedicated realm admin consoles | Quản trị viên của realm chỉ quản lý realm đó | **Tự động** |
| ADM-04 | C | Keycloak: Granting admin roles to users | Không tự cấp được quyền mình không có | **Tự động** |

### Nâng cấp và hai máy chủ

| Test | ƯT | Điều khoản | Nội dung quy định | Trạng thái |
| --- | --- | --- | --- | --- |
| UPG-01 | C | Keycloak: Upgrading the Keycloak server | Dữ liệu được chuyển sang bản mới | **Tự động** |
| UPG-02 | C | Keycloak: Upgrading the Keycloak server | Thông tin hai lớp được giữ | **Tự động** |
| UPG-03 | C | Keycloak: Migrating to 26.8.0 | `view-clients` không còn thấy mật khẩu của client | **Tự động** |
| UPG-04 | T | Keycloak: update-compatibility | Mã 0: nâng cấp cuốn chiếu được; mã 3: phải dừng hệ thống | **Tự động** |
| UPG-05 | T | Keycloak: Preparing for an upgrade | Sao lưu trước khi nâng cấp | **Tự động** |
| CLU-01 | C | Keycloak: Configuring distributed caches | Phiên dùng được trên mọi máy | **Tự động** |
| CLU-02 | C | Keycloak: Configuring distributed caches | Phiên còn khi mất một máy | **Tự động** |
| CLU-03 | T | Keycloak: Configuring distributed caches | Thay đổi được báo tới các máy khác | **Tự động** |
| CLU-04 | C | Keycloak: Brute force attacks; ghi chú nâng cấp về login failures | Số lần sai được lưu chung | **Tự động** |

## 3. Hành vi đáng chú ý khi chạy thật

Quan sát trên Keycloak 26.8.4 khi viết test.

| Test | Đã thấy | Ý nghĩa |
| --- | --- | --- |
| OIDC-09 | Sai mật khẩu client: 401 `unauthorized_client`, trong khi RFC 6749 §5.2 quy định `invalid_client` | Lệch chuẩn về tên lỗi, không cấp token nên không phải lỗ hổng. Test chấp nhận cả hai tên. Ứng dụng xử lý lỗi theo tên cần biết điều này |
| OIDC-05 | Khi ứng dụng B gửi mã của A, mã đó bị hủy luôn, A cũng không đổi được nữa | Người dùng của A phải đăng nhập lại, nhưng mã đã lộ thì không còn giá trị |
| TOK-04 | Dùng lại refresh token cũ thì cả phiên của ứng dụng bị hủy, kể cả token mới | Người dùng thật phải đăng nhập lại; kẻ trộm mất quyền |
| TOK-05 | Chỉ client có tên trong `aud` hỏi được trạng thái access token; client khác luôn nhận `active: false` | Test phải kiểm tra `active: true` trước khi thu hồi, nếu không sẽ đạt giả |
| TOK-06 | Khóa tài khoản: Keycloak từ chối access token ngay, nhưng API tự kiểm tra chữ ký vẫn chấp nhận đến khi hết hạn (mặc định 5 phút) | Thao tác nhạy cảm nên hỏi Keycloak thay vì chỉ kiểm tra chữ ký |
| SSO-02 | Keycloak gọi thẳng tới ứng dụng B để báo đăng xuất, B mất phiên ngay dù access token còn hạn | Ứng dụng không khai báo địa chỉ nhận báo sẽ còn phiên cho đến khi phải gia hạn token |
| SSO-04 | Phiên hết hạn trong vòng 15 giây khi đặt 12 giây | Không có thêm 2 phút chờ, vì phiên được lưu trong database (persistent user sessions) |
| MFA-02 | Mã của chu kỳ trước vẫn được nhận, mã cũ hai chu kỳ thì không | Đúng giới hạn lệch một chu kỳ của RFC 6238 §5.2 |
| FED-03 | Với cấu hình mặc định, nhân viên bị xóa khỏi LDAP không đăng nhập lại được, nhưng **phiên đang mở vẫn gia hạn token được**. Đồng bộ toàn bộ (full sync) cũng không chặn. Tắt bộ nhớ đệm của LDAP (`NO_CACHE`) hoặc xóa bộ nhớ đệm thì bị chặn ngay | Khi cho nhân viên nghỉ việc, xóa ở LDAP là chưa đủ: cần xóa phiên trong Keycloak, hoặc dùng `NO_CACHE`. Chưa đo phiên kéo dài tối đa bao lâu |
| FED-04 | LDAP mất kết nối: nhân viên đã từng đăng nhập thấy trang lỗi hệ thống (400), nhưng người chưa từng đăng nhập thấy "Invalid username or password" | Thông báo thứ hai dễ gây hiểu nhầm là gõ sai mật khẩu |
| ADM-01 | API quản trị chỉ nhận token có scope `kc-admin-api`. Token của ứng dụng thường bị 401, kể cả khi người dùng là quản trị viên | Token trộm từ một ứng dụng không dùng được để quản trị. Theo ghi chú nâng cấp, thay đổi này có từ bản 26.8.2, nên cần kiểm tra ở giai đoạn 8 |
| ADM-03 | Quản trị viên của realm A gọi sang realm B nhận 403 | Chốt được mã trả về mà test plan còn để ngỏ |
| PRO-01 | Khi bị khóa tạm, trang vẫn báo "Invalid username or password" | Không cho kẻ dò mật khẩu biết tài khoản đang bị khóa, nhưng người dùng thật cũng không biết |
| UPG-01, UPG-03 | Kết quả đầy đủ ở [báo cáo nâng cấp](upgrade-report.md) | Hai thay đổi có thể làm hỏng công cụ dùng API quản trị |
| CLU-02, CLU-04 | Vẫn đạt khi hai máy không liên lạc với nhau (`KC_CACHE=local`), vì phiên và số lần nhập sai nằm trong database chung | Hai tính năng này không phụ thuộc bộ nhớ đệm |
| CLU-01, CLU-03 | Fail khi hai máy không liên lạc với nhau: lần đăng nhập đang dở bị mất, và máy 2 giữ cấu hình cũ | Phải theo dõi kết nối giữa các máy, không chỉ kiểm tra từng máy còn sống |
| MFA-06 | Keycloak hỏi mã khôi phục theo thứ tự; bước này mặc định tắt trong luồng đăng nhập | Cài mã khôi phục mà chưa bật bước đăng nhập thì mã không có tác dụng |

Khi tạo realm bằng API, Keycloak bỏ qua `otpPolicyLookAheadWindow` và `otpPolicyCodeReusable` nếu không gửi kèm `otpPolicyType`, và không báo lỗi. Hãy đọc lại cấu hình sau khi đặt.

## 4. Nguồn

- RFC: `https://www.rfc-editor.org/rfc/rfcNNNN` (6238, 6749, 6750, 7009, 7519, 7636, 7662, 8725, 9110, 9700)
- [OpenID Connect Core](https://openid.net/specs/openid-connect-core-1_0.html), [RP-Initiated Logout](https://openid.net/specs/openid-connect-rpinitiated-1_0.html), [Back-Channel Logout](https://openid.net/specs/openid-connect-backchannel-1_0.html)
- [WebAuthn Level 2](https://www.w3.org/TR/webauthn-2/)
- [Forgot Password Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Forgot_Password_Cheat_Sheet.html)
- Keycloak: [Server Administration](https://www.keycloak.org/docs/latest/server_admin/), [Upgrading](https://www.keycloak.org/docs/latest/upgrading/), [update-compatibility](https://www.keycloak.org/server/update-compatibility), [Caching](https://www.keycloak.org/server/caching)
