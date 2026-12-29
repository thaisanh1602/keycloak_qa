"""Giao thức đăng nhập. Mã test và điều khoản: docs/traceability.md."""
import time

import pytest

from checks import assert_login_refused, assert_no_token
from oidc import CALLBACK


def test_code_works_only_once(shop, user):
    """OIDC-01, RFC 6749 §4.1.2"""
    code, verifier = shop.get_code(user.username, user.password)
    first = shop.exchange(code, verifier)
    assert first.status_code == 200

    assert_no_token(shop.exchange(code, verifier), "invalid_grant")

    # Mã bị dùng lại là dấu hiệu bị đánh cắp, nên token đã cấp cũng phải bị thu hồi
    assert_no_token(shop.refresh(first.json()["refresh_token"]), "invalid_grant")
    assert shop.userinfo(first.json()["access_token"]).status_code == 401


def test_wrong_pkce_verifier_is_rejected(shop, user):
    """OIDC-02, RFC 7636 §4.6"""
    code, _ = shop.get_code(user.username, user.password)
    assert_no_token(shop.exchange(code, "x" * 64), "invalid_grant")


def test_unknown_redirect_uri_is_not_followed(shop):
    """OIDC-03, RFC 6749 §3.1.2.4"""
    reply = shop.start_login(redirect_uri="http://evil.example/callback")
    assert reply.status_code == 400
    assert "location" not in reply.headers


def test_login_without_pkce_is_refused(shop):
    """OIDC-04, RFC 7636 §4.4.1"""
    reply = shop.start_login(challenge=None, code_challenge_method=None, state="s1")
    assert_login_refused(reply, shop, "invalid_request", state="s1")


def test_code_of_one_app_is_useless_to_another(shop, user, make_client):
    """OIDC-05, RFC 6749 §4.1.3"""
    # Hai ứng dụng chỉ khác client_id, nên client_id là lý do duy nhất để từ chối
    other = make_client()
    code, verifier = shop.get_code(user.username, user.password)
    assert_no_token(other.exchange(code, verifier), "invalid_grant")


def test_expired_code_is_rejected(make_realm, make_user):
    """OIDC-06, RFC 6749 §4.1.2"""
    app = make_realm(accessCodeLifespan=3)
    user = make_user(app.realm)
    # Đổi ngay thì được: chứng tỏ lần sau bị từ chối là do quá hạn
    assert app.exchange(*app.get_code(user.username, user.password)).status_code == 200

    code, verifier = app.get_code(user.username, user.password)
    time.sleep(4)

    assert_no_token(app.exchange(code, verifier), "invalid_grant")


@pytest.mark.parametrize("state", ["abc123", "a b&c=d/é?#%"], ids=["thường", "ký tự đặc biệt"])
def test_state_is_returned_unchanged(shop, user, state):
    """OIDC-07, RFC 6749 §4.1.2"""
    answer, _ = shop.authorize(user.username, user.password, state=state)
    assert answer["state"] == state


def test_nonce_is_bound_to_id_token(shop, user):
    """OIDC-08, OIDC Core §3.1.3.7"""
    def nonce_after_login(**changes):
        reply = shop.exchange(*shop.get_code(user.username, user.password, **changes))
        return shop.verify_id_token(reply.json()["id_token"]).get("nonce")

    assert nonce_after_login(nonce="lan-1") == "lan-1"
    assert nonce_after_login(nonce="lan-2") == "lan-2"
    assert nonce_after_login() is None


@pytest.mark.parametrize("bad_secret", ["sai", None], ids=["sai", "không gửi"])
def test_app_with_wrong_secret_gets_no_token(user, make_client, bad_secret):
    """OIDC-09, RFC 6749 §3.2.1, §5.2"""
    app = make_client(secret="mat-khau-ung-dung")
    code, verifier = app.get_code(user.username, user.password)

    reply = app.exchange(code, verifier, client_secret=bad_secret)

    # Chuẩn quy định invalid_client; Keycloak 26.8.4 trả unauthorized_client
    assert_no_token(reply, "invalid_client", "unauthorized_client", status=401)
    # Cùng mã đó, đúng mật khẩu thì được: lần trước bị từ chối chỉ vì mật khẩu
    assert app.exchange(code, verifier).status_code == 200


def test_password_grant_is_disabled(shop, user):
    """OIDC-10, RFC 9700 §2.4"""
    reply = shop.token(grant_type="password", username=user.username, password=user.password)
    assert_no_token(reply, "unauthorized_client")


def test_redirect_uri_must_match_when_exchanging_code(user, make_client):
    """OIDC-11, RFC 6749 §4.1.3"""
    # Cả hai địa chỉ đều đã đăng ký, nên lỗi là do không khớp với lúc bắt đầu
    other_uri = "http://localhost:5000/other"
    app = make_client(redirectUris=[CALLBACK, other_uri])
    code, verifier = app.get_code(user.username, user.password)
    assert_no_token(app.exchange(code, verifier, redirect_uri=other_uri), "invalid_grant")


def test_missing_pkce_verifier_is_rejected(shop, user):
    """OIDC-12, RFC 7636 §4.6, RFC 9700 §2.1.1"""
    code, _ = shop.get_code(user.username, user.password)
    assert_no_token(shop.exchange(code, verifier=None), "invalid_grant")


def test_pkce_cannot_be_downgraded_to_plain(shop):
    """OIDC-13, RFC 9700 §2.1.1, RFC 7636 §7.2"""
    reply = shop.start_login(code_challenge_method="plain", state="s1")
    assert_login_refused(reply, shop, "invalid_request", state="s1")
