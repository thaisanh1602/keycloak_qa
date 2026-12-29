"""LDAP và nơi đăng nhập bên ngoài. Mã test và điều khoản: docs/traceability.md."""
import pytest
from playwright.sync_api import expect

from browser import enter_password, expect_signed_in
from checks import assert_no_token
from directory import LdapLink, provider_config, role_mapper_config
from oidc import LoginFailed


@pytest.fixture
def company(make_realm, admin):
    """Hàm tạo realm lấy nhân viên từ LDAP."""
    def make(**options):
        app = make_realm()
        ldap_id = admin.add_ldap(app.realm, provider_config(**options))
        return app, ldap_id
    return make


def test_employee_signs_in_with_ldap_account(company):
    """FED-01, Keycloak: Configuring federated LDAP storage"""
    app, _ = company()

    tokens = app.login("an.nguyen", "an.nguyen-password")

    claims = app.verify_id_token(tokens["id_token"])
    assert (claims["preferred_username"], claims["given_name"], claims["family_name"],
            claims["email"]) == ("an.nguyen", "An", "Nguyen", "an.nguyen@shop.test")


def test_password_change_in_ldap_takes_effect(company, directory, employee):
    """FED-02, Keycloak: Configuring federated LDAP storage"""
    app, _ = company()
    app.get_code(employee.username, employee.password)

    directory.set_password(employee.username, "mat-khau-moi-1")

    with pytest.raises(LoginFailed):
        app.get_code(employee.username, employee.password)
    app.get_code(employee.username, "mat-khau-moi-1")


def test_removed_employee_cannot_sign_in(company, directory, employee):
    """FED-03, Keycloak: Synchronizing LDAP users to Keycloak"""
    app, _ = company()
    app.get_code(employee.username, employee.password)

    directory.delete_employee(employee.username)

    with pytest.raises(LoginFailed):
        app.get_code(employee.username, employee.password)


def test_removed_employee_loses_open_session_without_cache(company, directory, employee):
    """FED-03: phiên đang mở cũng phải hết

    Chỉ đúng khi tắt bộ nhớ đệm của LDAP. Với cấu hình mặc định, Keycloak 26.8.4 vẫn gia
    hạn token cho nhân viên đã bị xóa; xem mục 3 của docs/traceability.md.
    """
    app, _ = company(cache="NO_CACHE")
    tokens = app.login(employee.username, employee.password)
    assert app.userinfo(tokens["access_token"]).status_code == 200

    directory.delete_employee(employee.username)

    assert_no_token(app.refresh(tokens["refresh_token"]), "invalid_grant")
    assert app.userinfo(tokens["access_token"]).status_code == 401


def test_ldap_outage_does_not_block_local_accounts(company, make_user, employee):
    """FED-04, Keycloak: Configuring federated LDAP storage"""
    link = LdapLink()
    try:
        app, _ = company(url=link.url)
        local = make_user(app.realm)
        app.get_code(employee.username, employee.password)

        link.cut()

        app.get_code(local.username, local.password)
        # HTTP 400 là trang lỗi hệ thống, khác với trang "sai mật khẩu" (HTTP 200):
        # nhân viên biết không phải do mình gõ sai
        with pytest.raises(LoginFailed, match="HTTP 400"):
            app.get_code(employee.username, employee.password)
    finally:
        link.cut()


@pytest.mark.parametrize("uid, groups", [
    ("an.nguyen", {"sales", "managers"}), ("chi.le", {"sales"}), ("dung.pham", set())])
def test_ldap_groups_become_roles(company, admin, uid, groups):
    """FED-05, Keycloak: LDAP mappers"""
    app, ldap_id = company()
    admin.add_ldap_role_mapper(app.realm, ldap_id, role_mapper_config())

    tokens = app.login(uid, f"{uid}-password")

    roles = app.verify_access_token(tokens["access_token"])["realm_access"]["roles"]
    assert {"sales", "managers"} & set(roles) == groups


@pytest.mark.parametrize("trust_email", [False, True], ids=["không tin email", "tin email"])
def test_same_email_does_not_merge_accounts(page, admin, make_realm, make_client, make_app,
                                            make_user, trust_email):
    """FED-06, OIDC Core §5.7"""
    realm = make_realm().realm
    outside = make_realm().realm
    # Phía ngoài coi Keycloak này là một ứng dụng có mật khẩu
    bridge = make_client(outside, secret="mat-khau-cau-noi", attributes={},
                         redirectUris=["http://localhost:8180/*"])
    admin.add_identity_provider(realm, "ben-ngoai", outside, bridge.client_id, bridge.secret,
                                trustEmail=trust_email)
    app = make_app("Cửa hàng", realm)
    owner = make_user(realm)
    # Kẻ xấu tự mở tài khoản bên ngoài với email của nạn nhân
    attacker = make_user(outside, email=owner.email)

    page.goto(f"{app.url}/account")
    page.click("#social-ben-ngoai")
    enter_password(page, attacker)
    expect(page.locator("body")).to_contain_text("already exists")
    page.click("#linkAccount")

    # Phải biết mật khẩu của tài khoản có sẵn; mật khẩu bên ngoài không có giá trị
    page.fill("#password", attacker.password)
    page.click("#kc-login")
    expect(page.locator("body")).to_contain_text("Invalid")
    assert app.sessions == {}
    assert admin.linked_accounts(realm, owner.id) == []

    # Chủ tài khoản thật thì liên kết được, và vào đúng tài khoản cũ
    page.fill("#password", owner.password)
    page.click("#kc-login")
    expect_signed_in(page, app, owner)
    assert [link["userId"] for link in admin.linked_accounts(realm, owner.id)] == [attacker.id]
