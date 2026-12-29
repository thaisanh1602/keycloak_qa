"""Thao tác trên trang đăng nhập của Keycloak và trên ứng dụng mẫu, dùng Playwright."""
import re
import time

import pyotp
from playwright.sync_api import expect

from oidc import BASE_URL

# Keycloak và máy có thể đang tải nặng; expect vẫn đi tiếp ngay khi điều kiện đúng
expect.set_options(timeout=20_000)


def enter_password(page, user):
    """Điền trang đăng nhập đang mở."""
    page.fill("#username", user.username)
    page.fill("#password", user.password)
    page.click("#kc-login")


def sign_in(page, app, user):
    page.goto(f"{app.url}/account")
    enter_password(page, user)


def expect_signed_in(page, app, user):
    expect(page).to_have_url(f"{app.url}/account")
    expect(page.get_by_test_id("user")).to_have_text(user.username)


def expect_password_prompt(page):
    expect(page).to_have_url(re.compile(re.escape(BASE_URL)))
    expect(page.locator("#password")).to_be_visible()


class Authenticator:
    """Ứng dụng sinh mã 6 số trên điện thoại."""

    def __init__(self, secret):
        self.totp = pyotp.TOTP(secret.replace(" ", ""))

    def code(self, cycle=0):
        """Mã của chu kỳ 30 giây hiện tại (0), trước đó (-1), kế tiếp (1)..."""
        # Sắp hết chu kỳ thì chờ, để mã không đổi trong lúc đang nhập
        left = self.totp.interval - time.time() % self.totp.interval
        if left < 8:
            time.sleep(left + 0.1)
        return self.totp.at(time.time(), counter_offset=cycle)

    def wrong_code(self):
        """Mã chắc chắn sai, khác mọi mã gần thời điểm này."""
        nearby = {self.code(cycle) for cycle in range(-3, 4)}
        return next(c for c in ("000000", "111111", "222222", "333333",
                                "444444", "555555", "666666", "777777") if c not in nearby)


def open_forgot_password(page, app):
    page.goto(f"{app.url}/account")
    page.get_by_role("link", name="Forgot Password?").click()


def request_password_reset(page, email):
    page.fill("#username", email)
    page.get_by_role("button", name="Submit").click()


def set_new_password(page, password):
    page.fill("#password-new", password)
    page.fill("#password-confirm", password)
    page.get_by_role("button", name="Submit").click()


def enter_otp(page, code):
    page.fill("#otp", code)
    page.click("#kc-login")
