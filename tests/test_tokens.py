"""Token. Mã test và điều khoản: docs/traceability.md."""
import base64
import hashlib
import hmac
import json
import time

import jwt
import pytest
from cryptography.hazmat.primitives import serialization

from checks import assert_no_token


def encode(data):
    raw = data if isinstance(data, bytes) else json.dumps(data).encode()
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def decode_part(part):
    return json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))


def assert_token_refused(app, access_token):
    """Keycloak từ chối access token theo RFC 6750 §3.1."""
    reply = app.userinfo(access_token)
    assert reply.status_code == 401
    assert "sub" not in reply.text


def test_tokens_pass_full_validation(shop, user):
    """TOK-01, OIDC Core §3.1.3.7, RFC 7519 §7.2"""
    tokens = shop.login(user.username, user.password)

    id_claims = shop.verify_id_token(tokens["id_token"])
    access_claims = shop.verify_access_token(tokens["access_token"])

    for claims in (id_claims, access_claims):
        assert claims["sub"] == user.id
        assert claims["azp"] == shop.client_id
        assert claims["exp"] - claims["iat"] == 300
    # Token của ứng dụng không dùng được cho API, và ngược lại
    with pytest.raises(jwt.InvalidAudienceError):
        shop.verify_access_token(tokens["id_token"])
    with pytest.raises(jwt.InvalidAudienceError):
        shop.verify_id_token(tokens["access_token"])


@pytest.mark.parametrize("change", [
    {"preferred_username": "admin"}, {"sub": "00000000-0000-0000-0000-000000000000"},
    {"exp": 4102444800},
], ids=["tên", "sub", "gia hạn"])
def test_modified_token_is_rejected(shop, user, change):
    """TOK-02, RFC 8725 §3.3, RFC 6750 §3.1"""
    token = shop.login(user.username, user.password)["access_token"]
    assert shop.userinfo(token).status_code == 200
    header, payload, signature = token.split(".")
    forged = f"{header}.{encode({**decode_part(payload), **change})}.{signature}"

    with pytest.raises(jwt.InvalidSignatureError):
        shop.verify_access_token(forged)
    assert_token_refused(shop, forged)


def test_expired_access_token_is_rejected(make_realm, make_user):
    """TOK-03, RFC 7519 §4.1.4, RFC 6750 §3.1"""
    app = make_realm(accessTokenLifespan=4)
    user = make_user(app.realm)
    tokens = app.login(user.username, user.password)
    assert app.userinfo(tokens["access_token"]).status_code == 200

    time.sleep(6)

    with pytest.raises(jwt.ExpiredSignatureError):
        app.verify_access_token(tokens["access_token"], leeway=0)
    assert_token_refused(app, tokens["access_token"])
    # Phiên vẫn còn: chỉ access token hết hạn, refresh token vẫn dùng được
    assert app.refresh(tokens["refresh_token"]).status_code == 200


def test_refresh_token_works_only_once(shop, user):
    """TOK-04, RFC 9700 §4.14.2"""
    old = shop.login(user.username, user.password)["refresh_token"]
    renewed = shop.refresh(old)
    assert renewed.status_code == 200

    assert_no_token(shop.refresh(old), "invalid_grant")

    # Không biết ai là kẻ trộm, nên token mới nhất cũng phải bị hủy
    assert_no_token(shop.refresh(renewed.json()["refresh_token"]), "invalid_grant")
    assert_token_refused(shop, renewed.json()["access_token"])


@pytest.fixture
def app_and_api(make_realm, make_client):
    """Ứng dụng, và API shop-api được quyền hỏi trạng thái token.

    Keycloak chỉ trả lời cho client có tên trong aud. Client khác luôn nhận
    active=false, khiến test thu hồi đạt dù chưa thu hồi gì.
    """
    app = make_realm()
    return app, make_client(app.realm, client_id="shop-api", secret="mat-khau-api")


@pytest.mark.parametrize("revoked, refresh_status", [
    ("access_token", 200), ("refresh_token", 400)])
def test_revoked_token_is_inactive(app_and_api, make_user, revoked, refresh_status):
    """TOK-05, RFC 7009 §2.1, RFC 7662 §2.2"""
    app, api = app_and_api
    user = make_user(app.realm)
    tokens = app.login(user.username, user.password)
    assert api.introspect(tokens["access_token"])["active"] is True

    assert app.revoke(tokens[revoked]).status_code == 200

    # Chỉ được trả lời "không", không kèm thông tin nào khác về token
    assert api.introspect(tokens["access_token"]) == {"active": False}
    assert_token_refused(app, tokens["access_token"])
    # Thu hồi refresh token thì hủy tất cả; thu hồi access token thì phiên vẫn còn
    assert app.refresh(tokens["refresh_token"]).status_code == refresh_status


def test_disabled_user_cannot_get_new_token(admin, app_and_api, make_user):
    """TOK-06, RFC 6749 §5.2, §6"""
    app, api = app_and_api
    user = make_user(app.realm)
    tokens = app.login(user.username, user.password)
    assert api.introspect(tokens["access_token"])["active"] is True

    admin.update_user(app.realm, user.id, enabled=False)

    assert_no_token(app.refresh(tokens["refresh_token"]), "invalid_grant")
    assert api.introspect(tokens["access_token"]) == {"active": False}
    assert_token_refused(app, tokens["access_token"])
    # API chỉ tự kiểm tra chữ ký thì không biết tài khoản đã khóa: token còn dùng được
    # ở đó cho đến khi hết hạn. Đây là lý do access token phải sống ngắn.
    assert app.verify_access_token(tokens["access_token"])["sub"] == user.id


def test_key_rotation_keeps_old_tokens_valid(admin, make_realm, make_user):
    """TOK-07, OIDC Core §10.1.1"""
    app = make_realm()
    user = make_user(app.realm)
    old = app.login(user.username, user.password)["access_token"]

    admin.add_signing_key(app.realm, priority=1000)
    new = app.login(user.username, user.password)["access_token"]

    assert jwt.get_unverified_header(old)["kid"] != jwt.get_unverified_header(new)["kid"]
    for token in (old, new):
        assert app.verify_access_token(token)["sub"] == user.id
        assert app.userinfo(token).status_code == 200


def test_token_of_another_realm_is_rejected(shop, user, make_realm):
    """TOK-08, RFC 7519 §4.1.1, RFC 8725 §3.8"""
    other = make_realm()
    tokens = shop.login(user.username, user.password)

    assert_token_refused(other, tokens["access_token"])
    assert_no_token(other.refresh(tokens["refresh_token"]), "invalid_grant")
    with pytest.raises(jwt.InvalidTokenError):
        other.verify_access_token(tokens["access_token"])


def sign_with_public_key(app, header, payload):
    """Ký HS256, dùng khóa công khai làm mật khẩu chung."""
    keys = app.http.get(f"{app.endpoint}/certs").json()["keys"]
    key = jwt.PyJWK(next(key for key in keys if key["kid"] == header["kid"])).key
    pem = key.public_bytes(serialization.Encoding.PEM,
                           serialization.PublicFormat.SubjectPublicKeyInfo)
    signed = f"{encode({**header, 'alg': 'HS256'})}.{payload}"
    return f"{signed}.{encode(hmac.digest(pem, signed.encode(), hashlib.sha256))}"


@pytest.mark.parametrize("algorithm", ["none", "None", "HS256"])
def test_token_cannot_choose_its_own_algorithm(shop, user, algorithm):
    """TOK-09, RFC 8725 §3.1, §3.2"""
    token = shop.login(user.username, user.password)["access_token"]
    assert shop.userinfo(token).status_code == 200
    header, payload, _ = token.split(".")
    header = decode_part(header)
    if algorithm == "HS256":
        forged = sign_with_public_key(shop, header, payload)
    else:
        forged = f"{encode({**header, 'alg': algorithm})}.{payload}."

    with pytest.raises(jwt.InvalidTokenError):
        shop.verify_access_token(forged)
    assert_token_refused(shop, forged)
