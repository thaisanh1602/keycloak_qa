"""Xác thực hai lớp. Mã test và điều khoản: docs/traceability.md."""
import base64
import json
import re
import secrets

import pytest
from playwright.sync_api import expect

from browser import (Authenticator, enter_otp, expect_password_prompt, expect_signed_in,
                     sign_in)
from oidc import BASE_URL


@pytest.fixture
def app(make_app):
    return make_app("Cửa hàng")


@pytest.fixture
def otp_user(make_user):
    """Người dùng đã cài ứng dụng sinh mã, và ứng dụng sinh mã của họ."""
    secret = secrets.token_hex(10)
    password = secrets.token_urlsafe(12)
    user = make_user(password=password, credentials=[
        {"type": "password", "value": password, "temporary": False},
        {"type": "otp", "secretData": json.dumps({"value": secret}),
         "credentialData": json.dumps({"subType": "totp", "digits": 6, "counter": 0,
                                       "period": 30, "algorithm": "HmacSHA1"})}])
    return user, Authenticator(base64.b32encode(secret.encode()).decode())


def expect_otp_refused(page, app):
    expect(page.locator("#otp")).to_have_attribute("aria-invalid", "true")
    assert app.sessions == {}


def test_correct_code_signs_in(page, app, otp_user):
    """MFA-01, RFC 6238 §4.2"""
    user, phone = otp_user
    sign_in(page, app, user)
    expect(page.locator("#otp")).to_be_visible()
    assert app.sessions == {}, "Chỉ mật khẩu thì chưa được vào"

    enter_otp(page, phone.code())

    expect_signed_in(page, app, user)


@pytest.mark.parametrize("make_code", [
    Authenticator.wrong_code, lambda phone: phone.code(-2)], ids=["sai", "quá hạn"])
def test_wrong_or_old_code_is_refused(page, app, otp_user, make_code):
    """MFA-02, RFC 6238 §5.2"""
    user, phone = otp_user
    sign_in(page, app, user)

    enter_otp(page, make_code(phone))
    expect_otp_refused(page, app)

    enter_otp(page, phone.code())
    expect_signed_in(page, app, user)


def test_code_from_previous_cycle_is_still_accepted(page, app, otp_user):
    """MFA-02, RFC 6238 §5.2: cho lệch đúng một chu kỳ"""
    user, phone = otp_user
    sign_in(page, app, user)
    enter_otp(page, phone.code(-1))
    expect_signed_in(page, app, user)


def test_code_works_only_once(new_context, app, otp_user):
    """MFA-03, RFC 6238 §5.2"""
    user, phone = otp_user
    code = phone.code()
    first = new_context().new_page()
    sign_in(first, app, user)
    enter_otp(first, code)
    expect_signed_in(first, app, user)
    app.sessions.clear()

    # Kẻ nhìn trộm được mã, dùng ngay trên máy khác
    second = new_context().new_page()
    sign_in(second, app, user)
    enter_otp(second, code)
    expect_otp_refused(second, app)

    # Mã của chu kỳ kế tiếp thì được, nên lần trước bị từ chối là vì dùng lại
    enter_otp(second, phone.code(1))
    expect_signed_in(second, app, user)


def test_user_must_set_up_second_factor_first(page, app, make_user):
    """MFA-04, Keycloak: Creating an OTP"""
    user = make_user(requiredActions=["CONFIGURE_TOTP"])
    sign_in(page, app, user)
    page.click("#mode-manual")
    phone = Authenticator(page.locator("#kc-totp-secret-key").inner_text())
    assert app.sessions == {}, "Chưa cài đặt xong thì chưa được vào"

    page.fill("#totp", phone.code())
    page.fill("#userLabel", "Điện thoại")
    page.click("#saveTOTPBtn")
    expect_signed_in(page, app, user)

    # Từ lần sau, chỉ mật khẩu là không đủ
    page.context.clear_cookies()
    sign_in(page, app, user)
    enter_otp(page, phone.code(1))
    expect_signed_in(page, app, user)


def test_passkey_signs_in_without_password(page, make_realm, make_app, make_user):
    """MFA-05, WebAuthn §7.2"""
    realm = make_realm(webAuthnPolicyPasswordlessPasskeysEnabled=True).realm
    app = make_app("Cửa hàng", realm)
    user = make_user(realm, requiredActions=["webauthn-register-passwordless"])
    device = page.context.new_cdp_session(page)
    device.send("WebAuthn.enable")
    device_id = device.send("WebAuthn.addVirtualAuthenticator", {"options": {
        "protocol": "ctap2", "transport": "internal", "hasResidentKey": True,
        "hasUserVerification": True, "isUserVerified": True,
        "automaticPresenceSimulation": True}})["authenticatorId"]
    page.on("dialog", lambda dialog: dialog.accept("Máy tính"))  # Đặt tên cho passkey
    sign_in(page, app, user)
    # Nút chỉ hoạt động sau khi trang nạp xong mã JavaScript; bấm sớm thì không có gì xảy ra
    page.locator("#registerWebAuthn").wait_for()
    page.wait_for_load_state("load")
    page.click("#registerWebAuthn")
    expect_signed_in(page, app, user)

    # Quên hết phiên cũ, rồi mở lại: thiết bị tự trả lời, không gõ gì
    page.context.clear_cookies()
    app.sessions.clear()
    page.goto(f"{app.url}/account")
    expect_signed_in(page, app, user)

    # Không có thiết bị thì vẫn phải nhập mật khẩu
    device.send("WebAuthn.removeVirtualAuthenticator", {"authenticatorId": device_id})
    page.context.clear_cookies()
    page.goto(f"{app.url}/account")
    expect_password_prompt(page)


def test_recovery_code_works_only_once(page, admin, make_realm, make_app, make_user):
    """MFA-06, Keycloak: Recovery Codes"""
    realm = make_realm().realm
    admin.enable_login_step(realm, "auth-recovery-authn-code-form")
    app = make_app("Cửa hàng", realm)
    user = make_user(realm, requiredActions=["CONFIGURE_RECOVERY_AUTHN_CODES"])
    sign_in(page, app, user)
    page.locator("#kcRecoveryCodesConfirmationCheck").check()
    codes = re.findall(r"\b\w{4}-\w{4}-\w{4}\b", page.locator("body").inner_text())
    assert len(codes) == 12
    page.click("#saveRecoveryAuthnCodesBtn")
    expect_signed_in(page, app, user)

    def sign_in_again_with(code):
        page.context.clear_cookies()
        app.sessions.clear()
        sign_in(page, app, user)
        page.fill("#recoveryCodeInput", code)
        page.click("#kc-login")

    sign_in_again_with(codes[0])
    expect_signed_in(page, app, user)
    sign_in_again_with(codes[0])
    expect(page.locator("#recoveryCodeInput")).to_have_attribute("aria-invalid", "true")
    assert app.sessions == {}
    sign_in_again_with(codes[1])
    expect_signed_in(page, app, user)


def test_second_factor_cannot_be_skipped(page, app, make_app, otp_user):
    """MFA-07, OIDC Core §3.1.2.3"""
    user, _ = otp_user
    other_app = make_app("Hỗ trợ")
    sign_in(page, app, user)
    expect(page.locator("#otp")).to_be_visible()

    # Đúng mật khẩu nhưng bỏ dở bước mã 6 số, rồi mở thẳng các địa chỉ của ứng dụng
    for target in (app, other_app):
        page.goto(f"{target.url}/account")
        assert page.url.startswith(BASE_URL), "Phải bị đưa về Keycloak"
        assert page.goto(f"{target.url}/callback?code=gia&state=gia").status == 400
        page.goto(target.url)
        expect(page.get_by_test_id("anonymous")).to_be_visible()
        assert target.sessions == {}
