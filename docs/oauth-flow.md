# Luồng đăng nhập OAuth 2.0 / OpenID Connect

Số liệu lấy từ Keycloak 26.8.4 chạy trên máy cá nhân, realm `shop`, client `shop-web`, ngày 29/12/2026.
Chạy lại: `.venv\Scripts\python.exe explore/trace_login.py`. Mã và token đã được rút gọn.

## 1. Sơ đồ

```mermaid
sequenceDiagram
    actor U as Trình duyệt
    participant A as Ứng dụng (localhost:5000)
    participant K as Keycloak (localhost:8180)
    U->>A: Bấm Đăng nhập
    Note over A: Tạo state, nonce, code_verifier<br/>code_challenge = SHA256(code_verifier)
    A-->>U: 302 tới Keycloak
    U->>K: 1. GET /auth (client_id, redirect_uri, state, nonce, code_challenge)
    K-->>U: 200 trang đăng nhập + cookie
    U->>K: 2. POST /login-actions/authenticate (username, password)
    K-->>U: 3. 302 về redirect_uri (code, state, iss)
    U->>A: GET /callback?code=...&state=...
    Note over A: So state với giá trị đã gửi
    A->>K: 4. POST /token (code, redirect_uri, code_verifier)
    K-->>A: 200 access_token, id_token, refresh_token
    A->>K: 5. GET /certs (khóa công khai)
    Note over A: Kiểm tra chữ ký, iss, aud, exp, nonce
```

Bước 1–3 đi qua trình duyệt nên có thể bị nhìn thấy trong lịch sử hoặc log. Bước 4 gọi thẳng tới Keycloak. Vì vậy trình duyệt chỉ mang `code`, còn token được trả ở bước 4.

`shop-web` là public client, không có mật khẩu riêng. PKCE là thứ duy nhất chứng minh người đổi mã cũng là người bắt đầu đăng nhập.

## 2. Tham số thật ở từng bước

Mọi địa chỉ dưới đây bắt đầu bằng `http://localhost:8180/realms/shop`.

**Bước 1: `GET /protocol/openid-connect/auth`**, trả về 200

| Tham số | Giá trị | Để làm gì |
| --- | --- | --- |
| client_id | shop-web | Ứng dụng nào đang nhờ đăng nhập |
| response_type | code | Xin mã, không xin token trực tiếp |
| scope | openid | Có `openid` thì mới nhận được ID token |
| redirect_uri | http://localhost:5000/callback | Nơi nhận mã, phải khớp địa chỉ đã đăng ký |
| state | yp3baD... | Chống kẻ khác ghép phiên đăng nhập của họ vào trình duyệt của mình (CSRF) |
| nonce | sHAkaX... | Gắn ID token với đúng lần đăng nhập này |
| code_challenge | OwN_AO... | Dấu băm của `code_verifier` |
| code_challenge_method | S256 | Cách băm |

Keycloak đặt ba cookie: `AUTH_SESSION_ID`, `KC_AUTH_SESSION_HASH`, `KC_RESTART`.

**Bước 2: `POST /login-actions/authenticate`**: form gửi `username`, `password` tới Keycloak. Ứng dụng không thấy mật khẩu.

**Bước 3: 302 về `http://localhost:5000/callback`** kèm `code`, `state` (đúng giá trị đã gửi), `session_state`, `iss`.

**Bước 4: `POST /protocol/openid-connect/token`** với `grant_type=authorization_code`, `client_id`, `code`, `redirect_uri`, `code_verifier`. Kết quả 200:

| Trường | Giá trị |
| --- | --- |
| expires_in | 300 (access token sống 5 phút) |
| refresh_expires_in | 1800 (30 phút) |
| token_type | Bearer |
| scope | openid email profile |

**Bước 5: `GET /protocol/openid-connect/certs`**: lấy khóa công khai có `kid` trùng với header của token rồi kiểm tra.

## 3. Bên trong token

JWT gồm `header.payload.signature`. Hai phần đầu chỉ là base64url: ai cầm token cũng đọc được, nên không đặt bí mật vào đó.

| Trường | Nghĩa | Access token | ID token | Refresh token |
| --- | --- | --- | --- | --- |
| alg | Cách ký | RS256 | RS256 | HS512 |
| iss | Nơi cấp | .../realms/shop | .../realms/shop | .../realms/shop |
| aud | Người nhận | shop-api | shop-web | .../realms/shop |
| azp | Client đã xin token | shop-web | shop-web | shop-web |
| sub | Mã người dùng, không đổi khi đổi tên | ece29b8d-... | ece29b8d-... | ece29b8d-... |
| exp − iat | Thời gian sống | 300 giây | 300 giây | 1800 giây |

Ba điều rút ra:

- **Access token và ID token có người nhận khác nhau.** ID token dành cho ứng dụng `shop-web`, access token dành cho API `shop-api`. Keycloak không tự ghi `aud` này: phải thêm audience mapper cho client trong `realm/shop-realm.json`. Trước khi thêm, access token không có `aud` và API không biết token có dành cho mình không.
- **Refresh token ký bằng HS512**, tức khóa đối xứng chỉ Keycloak giữ. Ứng dụng không kiểm tra được và cũng không cần: chỉ gửi lại cho Keycloak.
- **`sub` mới là khóa để nhận ra người dùng**, không phải tên hay email, vì hai thứ đó đổi được. `sub` ở đây sẽ khác sau khi chạy `setup.ps1 -Reset`, do người dùng được tạo lại.

## 4. Sửa một ký tự

Đổi `alice` thành `alicf` trong payload của access token, giữ nguyên chữ ký:

| Nơi kiểm tra | Token gốc | Token đã sửa |
| --- | --- | --- |
| PyJWT với khóa công khai | Hợp lệ (TOK-01) | `InvalidSignatureError: Signature verification failed` |
| Keycloak `/userinfo` | 200 | 401 `invalid_token`: Token verification failed |

**Vì sao chữ ký sai?** Keycloak băm `header.payload` bằng SHA-256 rồi ký dấu băm bằng khóa riêng. Đổi một ký tự làm dấu băm khác hẳn, nên không còn khớp với chữ ký cũ. Muốn tạo chữ ký mới phải có khóa riêng, thứ chỉ Keycloak giữ. Khóa công khai chỉ dùng để kiểm tra.

Chữ ký phát hiện việc sửa đổi, không ngăn việc lấy cắp. Token bị trộm vẫn hợp lệ cho đến khi hết hạn hoặc bị thu hồi.

## 5. Thử phá luồng

| Thử nghiệm | Kết quả thật | Chặn được gì | Test |
| --- | --- | --- | --- |
| Đổi mã lần hai | 400 `invalid_grant`: Code not valid. Access token của lần một cũng bị từ chối (401) | Mã bị đánh cắp và dùng lại | OIDC-01 |
| Đổi `redirect_uri` ở bước 4 | 400 `invalid_grant`: Incorrect redirect_uri | Mã được cấp cho địa chỉ khác | OIDC-11 |
| Không gửi `code_verifier` | 400 `invalid_grant`: PKCE code verifier not specified | Trộm được mã nhưng không có verifier | OIDC-12 |
| `code_verifier` sai | 400 `invalid_grant`: PKCE verification failed: Code mismatch | Như trên | OIDC-02 |
| Đổi `redirect_uri` ở bước 1 | 400, trang lỗi, **không** chuyển hướng | Mã bị gửi tới trang của kẻ xấu | OIDC-03 |
| Bỏ PKCE ở bước 1 | 302 về ứng dụng, `error=invalid_request`: Missing parameter: code_challenge_method | Ứng dụng quên bật PKCE | OIDC-04 |
| PKCE kiểu `plain` | 302 về ứng dụng, `error=invalid_request`: ...not matching the configured one | Hạ xuống kiểu PKCE yếu hơn | OIDC-13 |

**Vì sao lỗi thì có lúc chuyển hướng, có lúc không?** Khi `redirect_uri` sai, Keycloak không tin địa chỉ đó nên phải tự hiện lỗi. Khi `redirect_uri` đúng mà tham số khác sai, báo lỗi về ứng dụng là an toàn. Do đó test OIDC-04 phải tìm lỗi trong `Location`, không phải chờ mã 400.

## 6. Tự làm lại bằng trình duyệt

Kết quả trên lấy bằng httpx. Làm lại một lần bằng F12 để nhớ lâu hơn:

1. Mở cửa sổ ẩn danh, nhấn F12, chọn tab Network, bật **Preserve log**.
2. Mở địa chỉ sau (một dòng). `code_challenge` là ví dụ trong RFC 7636:

   ```
   http://localhost:8180/realms/shop/protocol/openid-connect/auth?client_id=shop-web&response_type=code&scope=openid&redirect_uri=http://localhost:5000/callback&state=abc123&nonce=n1&code_challenge=E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM&code_challenge_method=S256
   ```

3. Đăng nhập `alice` / `alice-password`. Trình duyệt báo không kết nối được `localhost:5000`. Đây là điều bình thường vì chưa có ứng dụng nào ở đó; `code` nằm trên thanh địa chỉ.
4. Trong vòng 1 phút, đổi mã lấy token bằng PowerShell:

   ```powershell
   Invoke-RestMethod -Method Post http://localhost:8180/realms/shop/protocol/openid-connect/token -Body @{
     grant_type='authorization_code'; client_id='shop-web'; code='DÁN_MÃ_VÀO_ĐÂY'
     redirect_uri='http://localhost:5000/callback'
     code_verifier='dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk' }
   ```

5. Chạy lại đúng lệnh đó để thấy `invalid_grant`.

## 7. Tự kiểm tra

Giai đoạn 2 xong khi vẽ được sơ đồ mục 1 ra giấy và trả lời được các câu này mà không nhìn tài liệu:

1. Vì sao Keycloak trả `code` qua trình duyệt mà không trả luôn token?
2. `state`, `nonce` và PKCE khác nhau ở điểm nào?
3. Kẻ xấu trộm được `code` thì còn thiếu gì để lấy token?
4. Vì sao dùng lại mã lại làm token đã cấp mất hiệu lực?
5. Access token và ID token khác nhau thế nào? Cái nào gửi cho API?
6. Vì sao đọc được payload mà không sửa được?
7. Khi nào Keycloak hiện trang lỗi, khi nào chuyển lỗi về ứng dụng?

<details>
<summary>Đáp án ngắn</summary>

1. Địa chỉ trên trình duyệt dễ lộ qua lịch sử và log. Mã chỉ dùng một lần, sống ngắn, và vô dụng nếu thiếu verifier.
2. `state`: ứng dụng kiểm tra phản hồi thuộc về trình duyệt này. `nonce`: ứng dụng kiểm tra ID token thuộc về lần đăng nhập này. PKCE: Keycloak kiểm tra người đổi mã là người đã bắt đầu.
3. `code_verifier`. Dấu băm ở bước 1 không suy ngược ra được nó.
4. Hai người cùng cầm một mã nghĩa là mã đã lộ. Keycloak không biết ai là kẻ trộm nên hủy cả token đã cấp.
5. ID token cho ứng dụng biết ai vừa đăng nhập. Access token dùng để gọi API.
6. Payload chỉ được mã hóa dạng base64url, không phải giữ bí mật. Sửa thì chữ ký không khớp, mà tạo chữ ký mới cần khóa riêng.
7. Hiện trang lỗi khi không tin được `redirect_uri`; các lỗi tham số khác thì chuyển về ứng dụng.

</details>
