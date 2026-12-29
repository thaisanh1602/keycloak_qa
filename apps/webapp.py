"""Ứng dụng web nhỏ đăng nhập qua Keycloak.

Hai ứng dụng mẫu là hai bản chạy của file này, khác tên, client và cổng:
    .venv\\Scripts\\python.exe apps/webapp.py          (cửa hàng 5000, hỗ trợ 5001)

Token nằm ở máy chủ của ứng dụng. Trình duyệt chỉ giữ một mã phiên ngẫu nhiên.
"""
import base64
import hashlib
import secrets
import sys
import threading
import time
from urllib.parse import urlencode

import httpx
import jwt
from flask import Flask, abort, redirect, render_template_string, request
from werkzeug.serving import WSGIRequestHandler, make_server

PAGE = """<!doctype html><html lang="vi"><meta charset="utf-8"><title>{{ name }}</title>
<h1>{{ name }}</h1>
{% if user %}<p>Xin chào <strong data-testid="user">{{ user }}</strong></p>
<form method="post" action="/logout"><button>Đăng xuất</button></form>
{% else %}<p data-testid="anonymous">Bạn chưa đăng nhập</p><a href="/login">Đăng nhập</a>
{% endif %}</html>"""

# Trên Linux, container gọi vào máy qua card mạng của Docker nên phải nghe ở mọi địa chỉ.
# Docker Desktop (Windows, macOS) chuyển tiếp tới 127.0.0.1, không cần mở ra mạng ngoài.
LISTEN_ON = "0.0.0.0" if sys.platform.startswith("linux") else "127.0.0.1"

LOGOUT_EVENT = "http://schemas.openid.net/event/backchannel-logout"


class QuietHandler(WSGIRequestHandler):
    """Không ghi log địa chỉ: /callback chứa mã đăng nhập."""

    def log_request(self, *args, **kwargs):
        pass


class WebApp:
    def __init__(self, name, client_id, issuer, port=0):
        self.name = name
        self.client_id = client_id
        self.issuer = issuer
        self.endpoint = f"{issuer}/protocol/openid-connect"
        self.sessions = {}  # mã phiên -> token và thông tin người dùng
        self.pending = {}  # state -> nonce, code_verifier của lần đăng nhập đang dở
        self.keys = jwt.PyJWKClient(f"{self.endpoint}/certs")
        self.http = httpx.Client(timeout=30)
        # Cookie của localhost dùng chung cho mọi cổng, nên mỗi ứng dụng cần tên riêng
        self.cookie = f"sid_{client_id}"
        self.server = make_server(LISTEN_ON, port, self._routes(), threaded=True,
                                  request_handler=QuietHandler)
        self.port = self.server.server_port
        self.url = f"http://localhost:{self.port}"

    def start(self):
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def stop(self):
        self.server.shutdown()
        self.server.server_close()
        self.http.close()

    # Trang web
    def _routes(self):
        flask = Flask(self.client_id)
        flask.add_url_rule("/", view_func=self.home)
        flask.add_url_rule("/account", view_func=self.account)
        flask.add_url_rule("/login", view_func=self.login)
        flask.add_url_rule("/callback", view_func=self.callback)
        flask.add_url_rule("/logout", view_func=self.logout, methods=["POST"])
        flask.add_url_rule("/backchannel-logout", view_func=self.backchannel_logout,
                           methods=["POST"])
        return flask

    def home(self):
        """Trang công khai: không ép đăng nhập."""
        return self._page(self._current_session())

    def account(self):
        """Trang cần đăng nhập."""
        session = self._current_session()
        return self._page(session) if session else redirect("/login")

    def _page(self, session):
        return render_template_string(PAGE, name=self.name,
                                      user=session and session["username"])

    def login(self):
        state, nonce, verifier = (secrets.token_urlsafe(32) for _ in range(3))
        self.pending[state] = {"nonce": nonce, "verifier": verifier}
        digest = hashlib.sha256(verifier.encode()).digest()
        params = {"client_id": self.client_id, "response_type": "code", "scope": "openid",
                  "redirect_uri": f"{self.url}/callback", "state": state, "nonce": nonce,
                  "code_challenge": base64.urlsafe_b64encode(digest).rstrip(b"=").decode(),
                  "code_challenge_method": "S256"}
        if request.args.get("prompt") == "login":
            params["prompt"] = "login"
        reply = redirect(f"{self.endpoint}/auth?{urlencode(params)}")
        # Gắn state với trình duyệt này, để phản hồi không dùng được ở trình duyệt khác
        reply.set_cookie(f"{self.cookie}_state", state, httponly=True, samesite="Lax")
        return reply

    def callback(self):
        state = request.args.get("state", "")
        attempt = self.pending.pop(state, None)
        if not attempt or request.cookies.get(f"{self.cookie}_state") != state:
            abort(400, "state không hợp lệ")
        if "code" not in request.args:
            abort(400, "Keycloak không cấp mã")
        tokens = self._token(grant_type="authorization_code", code=request.args["code"],
                             redirect_uri=f"{self.url}/callback",
                             code_verifier=attempt["verifier"])
        if tokens is None:
            abort(400, "Không đổi được mã")
        claims = self._verify(tokens["id_token"])
        if claims.get("nonce") != attempt["nonce"]:
            abort(400, "nonce không khớp")
        # Bỏ phiên cũ của trình duyệt này, nếu có, và luôn cấp mã phiên mới
        self.sessions.pop(request.cookies.get(self.cookie), None)
        session_id = secrets.token_urlsafe(32)
        self.sessions[session_id] = {"username": claims["preferred_username"],
                                     "keycloak_sid": claims["sid"], **self._stored(tokens)}
        reply = redirect("/account")
        reply.set_cookie(self.cookie, session_id, httponly=True, samesite="Lax")
        reply.delete_cookie(f"{self.cookie}_state")
        return reply

    def logout(self):
        """Đăng xuất ở ứng dụng này và ở Keycloak."""
        session = self.sessions.pop(request.cookies.get(self.cookie), None)
        if not session:
            return redirect("/")
        reply = redirect(f"{self.endpoint}/logout?" + urlencode({
            "id_token_hint": session["id_token"], "post_logout_redirect_uri": f"{self.url}/"}))
        reply.delete_cookie(self.cookie)
        return reply

    def backchannel_logout(self):
        """Keycloak gọi thẳng vào đây khi phiên kết thúc ở nơi khác."""
        try:
            claims = self._verify(request.form["logout_token"])
        except jwt.PyJWTError:
            abort(400)
        if LOGOUT_EVENT not in claims.get("events", {}) or "nonce" in claims:
            abort(400)
        for session_id, session in list(self.sessions.items()):
            if session["keycloak_sid"] == claims.get("sid"):
                self.sessions.pop(session_id, None)
        return "", 200, {"Cache-Control": "no-store"}

    # Token
    def _current_session(self):
        """Phiên của trình duyệt đang gọi. Access token hết hạn thì gia hạn."""
        session_id = request.cookies.get(self.cookie)
        session = self.sessions.get(session_id)
        if session and time.time() >= session["expires_at"]:
            tokens = self._token(grant_type="refresh_token",
                                 refresh_token=session["refresh_token"])
            if tokens is None:
                self.sessions.pop(session_id, None)
                return None
            session.update(self._stored(tokens))
        return session

    @staticmethod
    def _stored(tokens):
        return {"id_token": tokens["id_token"], "refresh_token": tokens["refresh_token"],
                "expires_at": time.time() + tokens["expires_in"]}

    def _token(self, **data):
        reply = self.http.post(f"{self.endpoint}/token",
                               data={"client_id": self.client_id, **data})
        return reply.json() if reply.status_code == 200 else None

    def _verify(self, token):
        key = self.keys.get_signing_key_from_jwt(token)
        return jwt.decode(token, key, algorithms=["RS256"], audience=self.client_id,
                          issuer=self.issuer, leeway=5)


def client_settings(port):
    """Cấu hình client trong Keycloak cho ứng dụng chạy ở cổng này."""
    return {
        "redirectUris": [f"http://localhost:{port}/callback"],
        "attributes": {
            "pkce.code.challenge.method": "S256",
            "post.logout.redirect.uris": f"http://localhost:{port}/",
            # Keycloak chạy trong Docker nên gọi về máy qua tên này
            "backchannel.logout.url": f"http://host.docker.internal:{port}/backchannel-logout",
            "backchannel.logout.session.required": "true"}}


if __name__ == "__main__":
    ISSUER = "http://localhost:8180/realms/shop"
    for args in (("Cửa hàng", "shop-web", 5000), ("Hỗ trợ khách hàng", "shop-support", 5001)):
        app = WebApp(args[0], args[1], ISSUER, port=args[2])
        app.start()
        print(f"{app.name}: {app.url}")
    print("Nhấn Ctrl+C để dừng")
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        pass
