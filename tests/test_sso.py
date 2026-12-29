"""Đăng nhập và đăng xuất một lần. Mã test và điều khoản: docs/traceability.md."""
import time

import pytest

from browser import expect_password_prompt, expect_signed_in, sign_in
from checks import assert_no_token
from oidc import OidcClient


@pytest.fixture
def two_apps(make_app):
    return make_app("Cửa hàng"), make_app("Hỗ trợ")


def test_second_app_does_not_ask_for_password(page, two_apps, user):
    """SSO-01, OIDC Core §3.1.2.3"""
    shop_app, support_app = two_apps
    sign_in(page, shop_app, user)
    expect_signed_in(page, shop_app, user)
    submitted = []
    page.on("request", lambda request: request.method == "POST" and submitted.append(request.url))

    page.goto(f"{support_app.url}/account")

    expect_signed_in(page, support_app, user)
    assert submitted == [], "Phải vào thẳng, không gửi thêm form nào"


def test_logout_in_one_app_ends_the_other(page, two_apps, user):
    """SSO-02, RP-Initiated Logout §2, Back-Channel Logout §2.7"""
    shop_app, support_app = two_apps
    sign_in(page, shop_app, user)
    expect_signed_in(page, shop_app, user)
    page.goto(f"{support_app.url}/account")
    expect_signed_in(page, support_app, user)

    page.goto(shop_app.url)
    page.get_by_role("button", name="Đăng xuất").click()
    page.get_by_test_id("anonymous").wait_for()

    # Access token của ứng dụng kia chưa hết hạn, nên phiên chỉ có thể mất
    # vì Keycloak đã báo cho nó
    assert support_app.sessions == {}
    for app in two_apps:
        page.goto(f"{app.url}/account")
        expect_password_prompt(page)


def test_app_can_demand_fresh_login(page, two_apps, user):
    """SSO-03, OIDC Core §3.1.2.1"""
    shop_app, support_app = two_apps
    sign_in(page, shop_app, user)
    expect_signed_in(page, shop_app, user)

    page.goto(f"{support_app.url}/login?prompt=login")

    expect_password_prompt(page)
    assert support_app.sessions == {}
    page.fill("#password", user.password)
    page.click("#kc-login")
    expect_signed_in(page, support_app, user)


def test_idle_session_expires_in_both_apps(page, make_realm, make_app, make_user):
    """SSO-04, Keycloak: Session and token timeouts"""
    # Access token ngắn, để ứng dụng phải hỏi lại Keycloak mỗi lần mở trang
    realm = make_realm(ssoSessionIdleTimeout=12, accessTokenLifespan=2).realm
    apps = make_app("Cửa hàng", realm), make_app("Hỗ trợ", realm)
    user = make_user(realm)
    sign_in(page, apps[0], user)
    for _ in range(2):  # Còn hoạt động thì phiên được kéo dài
        for app in apps:
            page.goto(f"{app.url}/account")
            expect_signed_in(page, app, user)
        time.sleep(3)

    time.sleep(12)

    for app in apps:
        page.goto(f"{app.url}/account")
        expect_password_prompt(page)


def test_admin_can_end_a_session(page, admin, http, two_apps, user):
    """SSO-05, Keycloak: Revoking active sessions"""
    sign_in(page, two_apps[0], user)
    expect_signed_in(page, two_apps[0], user)
    page.goto(f"{two_apps[1].url}/account")
    expect_signed_in(page, two_apps[1], user)
    # Giữ lại refresh token, như thể một ứng dụng không nhận được thông báo đăng xuất
    kept = [(app, *app.sessions.values()) for app in two_apps]
    session_ids = {session["keycloak_sid"] for _, session in kept}
    assert len(session_ids) == 1, "Hai ứng dụng phải dùng chung một phiên"

    admin.delete_session("shop", session_ids.pop())

    for app, session in kept:
        client = OidcClient(http, "shop", app.client_id)
        assert_no_token(client.refresh(session["refresh_token"]), "invalid_grant")
        page.goto(f"{app.url}/account")
        expect_password_prompt(page)


def test_two_browsers_keep_separate_sessions(new_context, two_apps, make_user):
    """SSO-06, OIDC Core §2"""
    shop_app, support_app = two_apps
    people = [(new_context().new_page(), make_user()) for _ in range(2)]
    for page, user in people:
        sign_in(page, shop_app, user)
        expect_signed_in(page, shop_app, user)
    for page, user in people:
        for app in two_apps:
            page.goto(f"{app.url}/account")
            expect_signed_in(page, app, user)

    (first_page, _), (second_page, second_user) = people
    first_page.get_by_role("button", name="Đăng xuất").click()
    first_page.get_by_test_id("anonymous").wait_for()

    for app in two_apps:
        second_page.goto(f"{app.url}/account")
        expect_signed_in(second_page, app, second_user)


@pytest.mark.parametrize("address", [
    "http://evil.example/", "http://localhost:5000.evil.example/",
], ids=["tên miền lạ", "giả tiền tố"])
def test_logout_does_not_redirect_to_unknown_address(shop, user, address):
    """SSO-07, RP-Initiated Logout §3"""
    tokens = shop.login(user.username, user.password)

    reply = shop.start_logout(tokens["id_token"], address)

    assert reply.status_code == 400
    assert "location" not in reply.headers
    # Địa chỉ đã đăng ký thì được chuyển về: lần trước bị từ chối chỉ vì địa chỉ
    reply = shop.start_logout(tokens["id_token"], "http://localhost:5000/")
    assert (reply.status_code, reply.headers["location"]) == (302, "http://localhost:5000/")
