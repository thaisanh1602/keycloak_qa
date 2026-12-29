"""Quy tắc mật khẩu tự viết, chạy trong Keycloak thật.

Chạy: mvn -f extension verify, rồi .venv\\Scripts\\python.exe -m pytest labs/test_extension.py
Logic chi tiết đã có unit test Java; ở đây chỉ kiểm tra Keycloak nạp và dùng được quy tắc.
"""
from pathlib import Path

import pytest
from playwright.sync_api import expect

from admin_api import AdminApi
from browser import enter_password, set_new_password
from compose import Lab
from conftest import User
from oidc import OidcClient

URL = "http://localhost:8680"
JAR = Path(__file__).parent.parent / "extension/target/shop-password-policy.jar"
REALM = "policy"


@pytest.fixture(scope="module")
def admin(http):
    if not JAR.exists():
        pytest.fail("Chưa có file jar. Chạy: mvn -f extension verify")
    lab = Lab("extension")
    try:
        lab.up()
        admin = AdminApi(http, URL)
        admin.create_realm(REALM, passwordPolicy="forbiddenWords(shop,Keycloak)")
        admin.create_client(REALM, "shop-web")
        yield admin
    finally:
        lab.remove()


def test_api_refuses_forbidden_password(admin):
    user_id = admin.create_user(REALM, "lan", "mat-khau-tot")
    path = f"/{REALM}/users/{user_id}/reset-password"

    reply = admin.request("PUT", path, ok=(400,), json={"type": "password", "value": "My$h0p-27"})

    assert reply.json()["error"] == "invalidPasswordForbiddenWordMessage"
    admin.request("PUT", path, json={"type": "password", "value": "mat-khau-moi"})


def test_user_sees_which_word_is_forbidden(admin, http, page):
    user = User("", "binh", "", "mat-khau-tot")
    admin.create_user(REALM, user.username, user.password, requiredActions=["UPDATE_PASSWORD"])
    app = OidcClient(http, REALM, base_url=URL)
    page.goto(f"{app.endpoint}/auth?client_id=shop-web&response_type=code&scope=openid"
              f"&redirect_uri={app.redirect_uri}&code_challenge={'a' * 43}"
              "&code_challenge_method=S256")
    enter_password(page, user)

    set_new_password(page, "keycloak-2027")

    expect(page.locator("body")).to_contain_text('must not contain "Keycloak"')


def test_admin_cannot_save_broken_rule(admin):
    broken = {**admin.get_realm(REALM), "passwordPolicy": "forbiddenWords(ab)"}
    admin.request("PUT", f"/{REALM}", ok=(400,), json=broken)
    assert admin.get_realm(REALM)["passwordPolicy"] == "forbiddenWords(shop,Keycloak)"
