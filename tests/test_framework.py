"""Kiểm tra chính khung test: tạo dữ liệu, đăng nhập, cách ly cấu hình."""
import pytest

from oidc import LoginFailed


@pytest.mark.parametrize("login_with", ["username", "email"])
def test_new_user_logs_in_and_gets_valid_token(shop, user, login_with):
    tokens = shop.login(getattr(user, login_with), user.password)

    claims = shop.verify_id_token(tokens["id_token"])

    assert claims["sub"] == user.id
    assert claims["preferred_username"] == user.username
    assert claims["email"] == user.email


@pytest.mark.parametrize("password", [
    "có dấu tiếng Việt", "&=+%#?/\\", "\"'<b>", "a" * 100,
], ids=["unicode", "url", "html", "dài"])
def test_password_is_sent_unchanged(shop, make_user, password):
    user = make_user(password=password)
    tokens = shop.login(user.username, password)
    assert shop.verify_id_token(tokens["id_token"])["sub"] == user.id


@pytest.mark.parametrize("change", [str.upper, lambda p: p + "x", lambda p: ""],
                         ids=["chữ hoa", "thừa ký tự", "rỗng"])
def test_wrong_password_gets_no_code(shop, make_user, change):
    user = make_user(password="dung-mat-khau")
    with pytest.raises(LoginFailed):
        shop.get_code(user.username, change(user.password))


def test_realm_settings_are_isolated(admin, shop, user, make_realm, make_user):
    before = admin.get_realm("shop")
    short = make_realm(accessTokenLifespan=7)
    other = make_user(short.realm)

    # Keycloak làm tròn theo giây, nên có thể thiếu 1
    assert short.login(other.username, other.password)["expires_in"] in (6, 7)
    assert shop.login(user.username, user.password)["expires_in"] in (299, 300)
    assert admin.get_realm("shop") == before
    # Người dùng của realm này không đăng nhập được ở realm kia
    with pytest.raises(LoginFailed):
        shop.get_code(other.username, other.password)


def test_disabled_user_cannot_log_in(admin, shop, user):
    shop.get_code(user.username, user.password)
    admin.update_user("shop", user.id, enabled=False)
    with pytest.raises(LoginFailed):
        shop.get_code(user.username, user.password)
