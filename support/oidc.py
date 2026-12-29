"""Đăng nhập và đổi token qua HTTP, giống một ứng dụng thật."""
import base64
import hashlib
import html
import re
import secrets
from urllib.parse import parse_qs, urlparse

import httpx
import jwt

BASE_URL = "http://localhost:8180"
CALLBACK = "http://localhost:5000/callback"
API_AUDIENCE = "shop-api"  # API mà access token được cấp cho

# Nạp chứng chỉ một lần; mặc định httpx nạp lại mỗi khi tạo Client nên chậm
SSL_CONTEXT = httpx.create_ssl_context()


class LoginFailed(Exception):
    """Keycloak không cấp mã: sai mật khẩu, tài khoản bị khóa, còn việc phải làm..."""


def new_http_client(**options):
    return httpx.Client(verify=SSL_CONTEXT, timeout=30, **options)


def allow_cookies_over_http(browser):
    """Trình duyệt gửi cookie Secure tới http://localhost, httpx thì không."""
    for cookie in browser.cookies.jar:
        cookie.secure = False


def new_pkce():
    """Trả về (code_verifier, code_challenge)."""
    verifier = secrets.token_urlsafe(48)
    digest = hashlib.sha256(verifier.encode()).digest()
    return verifier, base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


class OidcClient:
    """Một ứng dụng (client) trong một realm."""

    def __init__(self, http, realm, client_id="shop-web", redirect_uri=CALLBACK,
                 secret=None, base_url=BASE_URL, public_url=None):
        """public_url: địa chỉ người dùng thấy, khi khác địa chỉ đang gọi (sau nginx)."""
        self.http = http
        self.realm = realm
        self.client_id = client_id
        self.redirect_uri = redirect_uri
        self.secret = secret
        self.base_url = base_url
        self.public_url = public_url or base_url
        self.issuer = f"{self.public_url}/realms/{realm}"
        self.endpoint = f"{base_url}/realms/{realm}/protocol/openid-connect"

    def auth_params(self, challenge, **changes):
        """Tham số bắt đầu đăng nhập. Truyền None để bỏ một tham số."""
        params = {"client_id": self.client_id, "response_type": "code", "scope": "openid",
                  "redirect_uri": self.redirect_uri, "state": secrets.token_urlsafe(16),
                  "code_challenge": challenge, "code_challenge_method": "S256", **changes}
        return {key: value for key, value in params.items() if value is not None}

    def start_login(self, challenge="a" * 43, **changes):
        """Chỉ gửi yêu cầu bắt đầu đăng nhập, không nhập mật khẩu."""
        with new_http_client() as browser:
            return browser.get(f"{self.endpoint}/auth",
                               params=self.auth_params(challenge, **changes))

    def authorize(self, username, password, otp=None, browser=None, submit_to=None, **changes):
        """Đăng nhập như trình duyệt, trả về (tham số gửi về ứng dụng, code_verifier).

        otp: mã 6 số, nếu Keycloak hỏi.
        browser: dùng lại một trình duyệt để giữ cookie; đã có phiên thì không hỏi mật khẩu.
        submit_to: ứng dụng ở máy chủ khác sẽ nhận form, khi chạy nhiều máy chủ.
        """
        if browser is None:
            with new_http_client() as browser:
                return self.authorize(username, password, otp, browser, submit_to, **changes)
        verifier, challenge = new_pkce()
        reply = browser.get(f"{self.endpoint}/auth", params=self.auth_params(challenge, **changes))
        answers = [{"username": username, "password": password}]
        if otp:
            answers.append({"otp": otp})
        for answer in answers:
            if "location" in reply.headers:
                break  # Còn phiên cũ, Keycloak trả mã luôn
            form = re.search(r'<form[^>]*action="([^"]+)"', reply.text)
            if not form:
                raise LoginFailed(f"Không có form đăng nhập, HTTP {reply.status_code}")
            action = html.unescape(form[1]).replace(
                self.public_url, (submit_to or self).base_url, 1)
            allow_cookies_over_http(browser)
            reply = browser.post(action, data=answer)
        allow_cookies_over_http(browser)
        location = reply.headers.get("location", "")
        answer = {key: value[0] for key, value in parse_qs(urlparse(location).query).items()}
        if not location.startswith(self.redirect_uri) or "code" not in answer:
            # Không in cả địa chỉ, vì query có thể chứa mã phiên
            raise LoginFailed(f"HTTP {reply.status_code}, "
                              f"chuyển tới {location.split('?')[0] or '(không chuyển)'}")
        return answer, verifier

    def get_code(self, username, password, **changes):
        """Đăng nhập, trả về (code, code_verifier)."""
        answer, verifier = self.authorize(username, password, **changes)
        return answer["code"], verifier

    def _post(self, path, data):
        data = {"client_id": self.client_id, "client_secret": self.secret, **data}
        return self.http.post(f"{self.endpoint}/{path}",
                              data={key: value for key, value in data.items()
                                    if value is not None})

    def token(self, **data):
        """Gọi địa chỉ cấp token. Truyền None để bỏ một tham số."""
        return self._post("token", data)

    def exchange(self, code, verifier, **changes):
        return self.token(**{"grant_type": "authorization_code", "code": code,
                             "redirect_uri": self.redirect_uri, "code_verifier": verifier,
                             **changes})

    def refresh(self, refresh_token):
        return self.token(grant_type="refresh_token", refresh_token=refresh_token)

    def revoke(self, token):
        return self._post("revoke", {"token": token})

    def introspect(self, token):
        """Hỏi Keycloak token còn hiệu lực không. Cần client có mật khẩu."""
        reply = self._post("token/introspect", {"token": token})
        assert reply.status_code == 200, reply.text
        return reply.json()

    def start_logout(self, id_token, return_to):
        """Mở địa chỉ đăng xuất, không đi theo chuyển hướng."""
        return self.http.get(f"{self.endpoint}/logout", params={
            "id_token_hint": id_token, "post_logout_redirect_uri": return_to})

    def userinfo(self, access_token):
        return self.http.get(f"{self.endpoint}/userinfo",
                             headers={"Authorization": f"Bearer {access_token}"})

    def login(self, username, password, **options):
        """Đăng nhập trọn vẹn, trả về các token."""
        reply = self.exchange(*self.get_code(username, password, **options))
        assert reply.status_code == 200, reply.text
        return reply.json()

    def verify_id_token(self, token, leeway=5):
        """Kiểm tra ID token như một ứng dụng; trả về nội dung."""
        return self._verify(token, self.client_id, "ID", leeway)

    def verify_access_token(self, token, leeway=5):
        """Kiểm tra access token như API shop-api; trả về nội dung."""
        return self._verify(token, API_AUDIENCE, "Bearer", leeway)

    def _verify(self, token, audience, token_type, leeway):
        """Kiểm tra chữ ký, nơi cấp, người nhận, hạn dùng và loại token.

        leeway: số giây cho phép đồng hồ của Docker và của máy lệch nhau.
        """
        reply = self.http.get(f"{self.endpoint}/certs")
        reply.raise_for_status()
        kid = jwt.get_unverified_header(token).get("kid")
        key = next((key for key in reply.json()["keys"] if key["kid"] == kid), None)
        if key is None:
            raise jwt.InvalidTokenError(f"Realm {self.realm} không có khóa {kid}")
        # Thuật toán do mình quy định, không lấy từ header của token (RFC 8725 mục 3.1)
        claims = jwt.decode(token, jwt.PyJWK(key), algorithms=["RS256"],
                            audience=audience, issuer=self.issuer, leeway=leeway,
                            options={"require": ["exp", "iat", "iss", "aud", "sub"]})
        # Không để ID token bị dùng thay access token và ngược lại (RFC 8725 mục 3.12)
        if claims.get("typ") != token_type:
            raise jwt.InvalidTokenError(f"Cần token loại {token_type}, nhận {claims.get('typ')}")
        return claims
