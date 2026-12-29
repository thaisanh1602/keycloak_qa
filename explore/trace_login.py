"""Đi từng bước luồng đăng nhập, in ra từng yêu cầu, rồi thử phá từng bước.

Chạy: .venv\\Scripts\\python.exe explore/trace_login.py
Mã, token và cookie chỉ in vài ký tự đầu để không lộ ra log.
"""
import base64
import hashlib
import html
import json
import re
import secrets
import sys
from urllib.parse import parse_qs, parse_qsl, urlparse

import httpx
import jwt

BASE = "http://localhost:8180/realms/shop"
OIDC = f"{BASE}/protocol/openid-connect"
CALLBACK = "http://localhost:5000/callback"
SECRET = {"code", "code_verifier", "password", "session_code", "execution", "tab_id",
          "client_data", "session_state", "state", "nonce", "code_challenge"}


def short(key, value):
    if key in SECRET and len(value) > 6:
        return f"{value[:6]}... ({len(value)} ký tự)"
    return value


def show_params(pairs):
    for key, value in pairs:
        print(f"      {key} = {short(key, value)}")


def b64url(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def unb64url(text):
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def auth_params(**changes):
    """Tham số bước 1. Truyền giá trị None để bỏ một tham số."""
    verifier = secrets.token_urlsafe(48)
    params = {"client_id": "shop-web", "response_type": "code", "scope": "openid",
              "redirect_uri": CALLBACK, "state": secrets.token_urlsafe(16),
              "nonce": secrets.token_urlsafe(16),
              "code_challenge": b64url(hashlib.sha256(verifier.encode()).digest()),
              "code_challenge_method": "S256", **changes}
    return {k: v for k, v in params.items() if v is not None}, verifier


def login(trace=False):
    params, verifier = auth_params()
    with httpx.Client() as browser:
        page = browser.get(f"{OIDC}/auth", params=params)
        page.raise_for_status()
        cookies = [c.split("=")[0] for c in page.headers.get_list("set-cookie")]
        for cookie in browser.cookies.jar:
            cookie.secure = False  # httpx không gửi cookie Secure tới http://localhost
        action = html.unescape(re.search(r'<form[^>]*action="([^"]+)"', page.text)[1])
        reply = browser.post(action, data={"username": "alice", "password": "alice-password"})
    location = reply.headers["location"]
    back = dict(parse_qsl(urlparse(location).query))
    if trace:
        print(f"\n[1] GET {OIDC}/auth")
        show_params(params.items())
        print(f"    <- {page.status_code}, trang đăng nhập, cookie: {', '.join(cookies)}")
        print(f"\n[2] POST {action.split('?')[0]}")
        show_params(parse_qsl(urlparse(action).query))
        print("      (nội dung form) username, password")
        print(f"\n[3] <- {reply.status_code}, Location: {location.split('?')[0]}")
        show_params(back.items())
        print(f"      state khớp với lúc gửi: {back['state'] == params['state']}")
    return back["code"], verifier, params


def exchange(code, verifier=None, **changes):
    data = {"grant_type": "authorization_code", "client_id": "shop-web", "code": code,
            "redirect_uri": CALLBACK, **changes}
    if verifier:
        data["code_verifier"] = verifier
    return httpx.post(f"{OIDC}/token", data=data)


def outcome(reply):
    if reply.headers.get("content-type", "").startswith("application/json"):
        body = reply.json()
        return f"{reply.status_code} {body.get('error', 'OK')}: {body.get('error_description', '')}"
    if "location" in reply.headers:
        query = parse_qs(urlparse(reply.headers["location"]).query)
        return (f"{reply.status_code} chuyển về {reply.headers['location'].split('?')[0]}, "
                f"error={query.get('error')}, mô tả={query.get('error_description')}")
    text = re.search(r'class="instruction"[^>]*>([^<]+)', reply.text)
    return f"{reply.status_code} trang lỗi, không chuyển hướng: {text[1].strip() if text else '?'}"


def verify(token, **options):
    header = jwt.get_unverified_header(token)
    keys = httpx.get(f"{OIDC}/certs").json()["keys"]
    key = jwt.PyJWK(next(k for k in keys if k["kid"] == header["kid"]))
    return jwt.decode(token, key, algorithms=["RS256"], issuer=BASE, **options)


def userinfo(token):
    return httpx.get(f"{OIDC}/userinfo", headers={"Authorization": f"Bearer {token}"})


def main():
    print("=== A. Luồng đăng nhập ===")
    code, verifier, params = login(trace=True)
    reply = exchange(code, verifier)
    reply.raise_for_status()
    tokens = reply.json()
    print(f"\n[4] POST {OIDC}/token")
    show_params([("grant_type", "authorization_code"), ("client_id", "shop-web"),
                 ("redirect_uri", CALLBACK), ("code", code), ("code_verifier", verifier)])
    print(f"    <- {reply.status_code}")
    for key, value in tokens.items():
        print(f"      {key} = {f'({len(value)} ký tự)' if key.endswith('_token') else short(key, value)}")

    print(f"\n[5] GET {OIDC}/certs, rồi kiểm tra ID token")
    claims = verify(tokens["id_token"], audience="shop-web")
    print("      chữ ký, iss, aud, exp: hợp lệ")
    print(f"      nonce khớp với lúc gửi: {claims['nonce'] == params['nonce']}")

    print("\n=== B. Ba phần của token ===")
    for name in ("access_token", "id_token", "refresh_token"):
        head, payload, signature = tokens[name].split(".")
        body = json.loads(unb64url(payload))
        print(f"{name}: header={unb64url(head).decode()}")
        for key in ("iss", "aud", "sub", "azp", "typ", "preferred_username", "scope"):
            print(f"      {key} = {body.get(key)}")
        print(f"      exp - iat = {body['exp'] - body['iat']} giây; "
              f"chữ ký {len(unb64url(signature))} byte")

    print("\n=== C. Sửa một ký tự ===")
    access = tokens["access_token"]
    head, payload, signature = access.split(".")
    raw = unb64url(payload)
    changed = raw.replace(b'"preferred_username":"alice"', b'"preferred_username":"alicf"')
    assert changed != raw
    forged = f"{head}.{b64url(changed)}.{signature}"
    print(f"Token gốc: userinfo trả về {userinfo(access).status_code}")
    try:
        verify(forged, options={"verify_aud": False})
        print("Token sửa: PyJWT CHẤP NHẬN (sai!)")
    except jwt.InvalidSignatureError as error:
        print(f"Token sửa: PyJWT báo InvalidSignatureError: {error}")
    bad = userinfo(forged)
    print(f"Token sửa: userinfo trả về {bad.status_code}, "
          f"{bad.headers.get('www-authenticate')}")

    print("\n=== D. Thử phá luồng ===")
    code, verifier, _ = login()
    first = exchange(code, verifier)
    print(f"Đổi mã lần 1:                  {outcome(first)}")
    print(f"Đổi mã lần 2:                  {outcome(exchange(code, verifier))}")
    print(f"Access token của lần 1 sau đó: {userinfo(first.json()['access_token']).status_code}")
    code, verifier, _ = login()
    print("Đổi redirect_uri ở bước 4:     "
          + outcome(exchange(code, verifier, redirect_uri="http://localhost:5000/other")))
    code, _, _ = login()
    print(f"Không gửi code_verifier:       {outcome(exchange(code))}")
    code, _, _ = login()
    print(f"code_verifier sai:             {outcome(exchange(code, 'x' * 64))}")
    for label, changes in (
            ("Đổi redirect_uri ở bước 1:     ", {"redirect_uri": "http://evil.example/callback"}),
            ("Bỏ PKCE ở bước 1:              ", {"code_challenge": None,
                                                 "code_challenge_method": None}),
            ("PKCE kiểu plain ở bước 1:      ", {"code_challenge_method": "plain"})):
        print(label + outcome(httpx.get(f"{OIDC}/auth", params=auth_params(**changes)[0])))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
