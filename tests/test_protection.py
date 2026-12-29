"""Bảo vệ tài khoản. Mã test và điều khoản: docs/traceability.md."""
import time

import pytest
from playwright.sync_api import expect

from browser import (expect_signed_in, open_forgot_password, request_password_reset,
                     set_new_password, sign_in)
from mail import SMTP_SERVER
from oidc import LoginFailed

NEW_PASSWORD = "Mat-khau-moi-2027"


def lock_out(app, user, attempts):
    for number in range(attempts):
        with pytest.raises(LoginFailed):
            app.get_code(user.username, f"doan-sai-{number}")


@pytest.fixture
def guarded_realm(make_realm):
    """Hàm tạo realm khóa tạm sau 3 lần sai."""
    def make(lock_seconds):
        # quickLoginCheckMilliSeconds=0: chỉ xét số lần sai, không xét tốc độ thử
        return make_realm(bruteForceProtected=True, failureFactor=3,
                          waitIncrementSeconds=lock_seconds, quickLoginCheckMilliSeconds=0)
    return make


def test_account_locks_after_too_many_failures(guarded_realm, make_user):
    """PRO-01, RFC 6749 §10.10"""
    app = guarded_realm(lock_seconds=300)
    victim, bystander = make_user(app.realm), make_user(app.realm)
    # Còn dưới ngưỡng thì chưa khóa
    lock_out(app, victim, attempts=2)
    app.get_code(victim.username, victim.password)

    lock_out(app, victim, attempts=3)

    with pytest.raises(LoginFailed):
        app.get_code(victim.username, victim.password)
    app.get_code(bystander.username, bystander.password)


def test_lock_expires(guarded_realm, make_user):
    """PRO-02, Keycloak: Brute force attacks"""
    app = guarded_realm(lock_seconds=6)
    user = make_user(app.realm)
    lock_out(app, user, attempts=3)
    with pytest.raises(LoginFailed):
        app.get_code(user.username, user.password)

    time.sleep(8)

    app.get_code(user.username, user.password)


@pytest.fixture
def reset_app(make_realm, make_app):
    """Ứng dụng trong realm có chức năng quên mật khẩu và quy tắc mật khẩu."""
    realm = make_realm(resetPasswordAllowed=True, smtpServer=SMTP_SERVER,
                       passwordPolicy="length(12) and notUsername(undefined)").realm
    return realm, make_app("Cửa hàng", realm)


def test_forgot_password_does_not_reveal_accounts(new_context, reset_app, make_user, mailbox):
    """PRO-03, OWASP Forgot Password Cheat Sheet"""
    realm, app = reset_app
    user = make_user(realm)
    stranger = f"khong-co-{user.username}@example.com"

    def answer_for(email):
        page = new_context().new_page()
        open_forgot_password(page, app)
        request_password_reset(page, email)
        expect(page.locator("#kc-login")).to_be_visible()
        return page.locator("body").inner_text(), page.url.split("?")[0]

    answers = answer_for(user.email), answer_for(stranger)

    assert answers[0] == answers[1]
    assert "You should receive an email shortly" in answers[0][0]
    mailbox.wait_for_link(user.email)
    assert mailbox.messages(stranger) == []


def test_reset_link_works_only_once(new_context, reset_app, make_user, mailbox):
    """PRO-04, OWASP Forgot Password Cheat Sheet"""
    realm, app = reset_app
    user = make_user(realm)
    page = new_context().new_page()
    open_forgot_password(page, app)
    request_password_reset(page, user.email)
    link = mailbox.wait_for_link(user.email)
    page.goto(link)
    set_new_password(page, NEW_PASSWORD)
    user_with_new = type(user)(user.id, user.username, user.email, NEW_PASSWORD)
    expect_signed_in(page, app, user)

    # Người khác nhặt được liên kết trong hộp thư, mở trên máy của họ
    thief = new_context().new_page()
    assert thief.goto(link).status == 400

    expect(thief.locator("#password-new")).to_have_count(0)
    expect(thief.locator("body")).to_contain_text("Action expired")
    fresh = new_context().new_page()
    sign_in(fresh, app, user)  # Mật khẩu cũ hết tác dụng
    expect(fresh.locator("body")).to_contain_text("Invalid username or password")
    sign_in(fresh, app, user_with_new)
    expect_signed_in(fresh, app, user)


def test_weak_password_is_refused_with_reason(page, make_user, reset_app):
    """PRO-05, Keycloak: Password policies"""
    realm, app = reset_app
    user = make_user(realm, password="mat-khau-ban-dau", requiredActions=["UPDATE_PASSWORD"])
    sign_in(page, app, user)

    for weak, reason in (("ngan", "minimum length 12"),
                         (user.username, "must not be equal to the username")):
        set_new_password(page, weak)
        expect(page.locator("body")).to_contain_text(reason)
        assert app.sessions == {}

    set_new_password(page, NEW_PASSWORD)
    expect_signed_in(page, app, user)
