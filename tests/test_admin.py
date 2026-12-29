"""Phân quyền quản trị. Mã test và điều khoản: docs/traceability.md."""
import pytest

from oidc import BASE_URL, OidcClient


@pytest.fixture
def call_as(http):
    """Hàm gọi API quản trị bằng quyền của một người dùng, không phải của admin.

    Token lấy qua admin-cli, vì API quản trị chỉ nhận token cấp riêng cho nó. Dùng token của
    shop-web thì ai cũng bị 401, và test sẽ không kiểm tra được phân quyền.
    """
    def call(app, user, method, path, token=None, **options):
        if token is None:
            reply = OidcClient(http, app.realm, "admin-cli").token(
                grant_type="password", username=user.username, password=user.password)
            assert reply.status_code == 200, reply.text
            token = reply.json()["access_token"]
        return http.request(method, f"{BASE_URL}/admin/realms/{path}",
                            headers={"Authorization": f"Bearer {token}"}, **options)
    return call


@pytest.mark.parametrize("path", ["", "/users", "/clients", "/keys", "/events"])
def test_normal_user_cannot_use_admin_api(shop, user, call_as, path):
    """ADM-01, RFC 9110 §15.5.4"""
    assert call_as(shop, user, "GET", f"shop{path}").status_code == 403


def test_admin_token_from_ordinary_app_is_refused(admin, make_realm, make_user, call_as):
    """ADM-01, RFC 9700 §2.3: token của ứng dụng thường không mở được API quản trị"""
    app = make_realm()
    boss = make_user(app.realm)
    admin.grant_admin_role(app.realm, boss.id, "realm-admin")
    path = f"{app.realm}/users"
    assert call_as(app, boss, "GET", path).status_code == 200

    shop_token = app.login(boss.username, boss.password)["access_token"]

    assert call_as(app, boss, "GET", path, token=shop_token).status_code == 401


def test_view_only_admin_cannot_change_users(admin, make_realm, make_user, call_as):
    """ADM-02, RFC 9110 §15.5.4"""
    app = make_realm()
    viewer, target = make_user(app.realm), make_user(app.realm)
    admin.grant_admin_role(app.realm, viewer.id, "view-users")
    path = f"{app.realm}/users/{target.id}"
    before = call_as(app, viewer, "GET", path)
    assert before.status_code == 200

    replies = [
        call_as(app, viewer, "PUT", path, json={**before.json(), "email": "x@example.com"}),
        call_as(app, viewer, "PUT", f"{path}/reset-password",
                json={"type": "password", "value": "bi-doi-mat-khau"}),
        call_as(app, viewer, "DELETE", path)]

    assert [reply.status_code for reply in replies] == [403, 403, 403]
    assert call_as(app, viewer, "GET", path).json() == before.json()
    app.get_code(target.username, target.password)  # Mật khẩu cũ vẫn dùng được


def test_realm_admin_is_confined_to_own_realm(admin, make_realm, make_user, call_as):
    """ADM-03, Keycloak: Dedicated realm admin consoles"""
    own, other = make_realm(), make_realm()
    boss = make_user(own.realm)
    admin.grant_admin_role(own.realm, boss.id, "realm-admin")
    assert call_as(own, boss, "GET", f"{own.realm}/users").status_code == 200

    for realm in (other.realm, "shop", "master"):
        reply = call_as(own, boss, "GET", f"{realm}/users")
        assert reply.status_code == 403, realm


def test_admin_cannot_raise_own_privileges(admin, make_realm, make_user, call_as):
    """ADM-04, Keycloak: Granting admin roles to users"""
    app = make_realm()
    helper = make_user(app.realm)
    path = admin.grant_admin_role(app.realm, helper.id, "manage-users")
    # Quyền manage-users là thật: sửa được người dùng khác
    colleague = make_user(app.realm)
    assert call_as(app, helper, "GET", f"{app.realm}/users/{colleague.id}").status_code == 200
    before = admin.request("GET", path).json()
    wanted = [role for role in admin.request("GET", f"{path}/available").json()
              if role["name"] in ("realm-admin", "manage-realm")]
    assert len(wanted) == 2

    for role in wanted:
        reply = call_as(app, helper, "POST", path.lstrip("/"), json=[role])
        assert reply.status_code == 403, role["name"]

    assert admin.request("GET", path).json() == before
