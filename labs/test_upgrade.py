"""Nâng cấp Keycloak 26.7.5 lên 26.8.4. Mã test và điều khoản: docs/traceability.md.

Chạy: .venv\\Scripts\\python.exe -m pytest labs/test_upgrade.py

Các test cùng đọc một câu chuyện, dựng một lần ở fixture `story`:
bản cũ có dữ liệu -> sao lưu -> nâng cấp -> khôi phục bản cũ từ bản sao lưu.
Kết quả ghi vào labs/results/upgrade.json để viết báo cáo.
"""
import base64
import json
import secrets
import subprocess
from pathlib import Path

import pytest

from admin_api import AdminApi
from browser import Authenticator
from compose import Lab
from oidc import LoginFailed, OidcClient, new_http_client

URL = "http://localhost:8580"
OLD, NEW = "26.7.5", "26.8.4"
REALM = "shop"
APP_SECRET = "mat-khau-ung-dung"
PASSWORD = "mat-khau-nhan-vien"
OTP_SECRET = secrets.token_hex(10)
PHONE = Authenticator(base64.b32encode(OTP_SECRET.encode()).decode())


def seed(admin):
    """Dữ liệu của bản cũ."""
    admin.create_realm(REALM, bruteForceProtected=True, failureFactor=3,
                       waitIncrementSeconds=900, quickLoginCheckMilliSeconds=0)
    admin.create_client(REALM, "shop-web")
    admin.create_client(REALM, "shop-backend", publicClient=False, secret=APP_SECRET)
    worker = admin.create_user(REALM, "worker", PASSWORD)
    admin.grant_role(REALM, worker, "sales")
    admin.create_user(REALM, "otp-user", PASSWORD, credentials=[
        {"type": "password", "value": PASSWORD, "temporary": False},
        {"type": "otp", "secretData": json.dumps({"value": OTP_SECRET}),
         "credentialData": json.dumps({"subType": "totp", "digits": 6, "counter": 0,
                                       "period": 30, "algorithm": "HmacSHA1"})}])
    auditor = admin.create_user(REALM, "auditor", PASSWORD)
    admin.grant_admin_role(REALM, auditor, "view-clients")
    boss = admin.create_user(REALM, "boss", PASSWORD)
    admin.grant_admin_role(REALM, boss, "realm-admin")


def observe(http, admin):
    """Những gì người dùng và quản trị viên thấy ở phiên bản đang chạy."""
    app = OidcClient(http, REALM, base_url=URL)

    def logs_in(username, **options):
        try:
            return bool(app.get_code(username, PASSWORD, **options))
        except LoginFailed:
            return False

    def admin_get(token, path):
        return http.get(f"{URL}/admin/realms/{REALM}{path}",
                        headers={"Authorization": f"Bearer {token}"})

    def admin_token(username):
        reply = OidcClient(http, REALM, "admin-cli", base_url=URL).token(
            grant_type="password", username=username, password=PASSWORD)
        return reply.json()["access_token"]

    worker = app.login("worker", PASSWORD)
    claims = app.verify_access_token(worker["access_token"])
    backend = admin_get(admin_token("auditor"), "/clients?clientId=shop-backend").json()[0]
    info = http.get(f"{URL}/admin/serverinfo", headers=admin._headers()).json()
    return {
        "version": info["systemInfo"]["version"],
        "worker_id": claims["sub"],
        "worker_roles": sorted(claims["realm_access"]["roles"]),
        "access_token_fields": sorted(claims),
        "id_token_fields": sorted(app.verify_id_token(worker["id_token"])),
        "otp_user_password_only": logs_in("otp-user"),
        "otp_user_with_code": logs_in("otp-user", otp=PHONE.code()),
        "secret_seen_by_viewer": backend.get("secret"),
        "secret_still_works": backend_login(http),
        "admin_api_with_shop_token": admin_get(
            app.login("boss", PASSWORD)["access_token"], "/users").status_code,
        "signing_keys": sorted(key["kid"] for key in http.get(
            f"{app.endpoint}/certs").json()["keys"]),
        "realm_config": admin.get_realm(REALM),
    }


def is_locked(admin, user_id):
    return admin.request(
        "GET", f"/{REALM}/attack-detection/brute-force/users/{user_id}").json()["disabled"]


def backend_login(http):
    app = OidcClient(http, REALM, "shop-backend", secret=APP_SECRET, base_url=URL)
    return app.exchange(*app.get_code("worker", PASSWORD)).status_code == 200


def restore(lab, backup):
    lab.run("exec", "-T", "db", "dropdb", "-U", "keycloak", "--force", "keycloak", KC_VERSION=OLD)
    lab.run("exec", "-T", "db", "createdb", "-U", "keycloak", "keycloak", KC_VERSION=OLD)
    lab.run("exec", "-T", "db", "pg_restore", "-U", "keycloak", "-d", "keycloak",
            "--exit-on-error", stdin=backup, KC_VERSION=OLD)


@pytest.fixture(scope="module")
def story():
    lab = Lab("upgrade")
    lab.remove(KC_VERSION=OLD)  # Phòng khi lần chạy trước bị ngắt giữa chừng
    try:
        with new_http_client() as http:
            app = OidcClient(http, REALM, base_url=URL)
            lab.up(KC_VERSION=OLD)
            admin = AdminApi(http, URL)
            seed(admin)
            result = {"before": observe(http, admin)}
            open_session = app.login("worker", PASSWORD)["refresh_token"]
            victim = admin.create_user(REALM, "victim", PASSWORD)
            for _ in range(3):
                with pytest.raises(LoginFailed):
                    app.get_code("victim", "doan-sai")
            result["locked_user_before_upgrade"] = is_locked(admin, victim)

            lab.run("stop", "keycloak", KC_VERSION=OLD)
            backup = lab.run("exec", "-T", "db", "pg_dump", "-U", "keycloak", "-Fc", "keycloak",
                             KC_VERSION=OLD)

            lab.up(KC_VERSION=NEW)
            admin = AdminApi(http, URL)
            result["after"] = observe(http, admin)
            result["open_session_after_upgrade"] = app.refresh(open_session).status_code
            result["locked_user_after_upgrade"] = is_locked(admin, victim)
            # Việc xảy ra sau khi nâng cấp sẽ mất nếu quay lại bản cũ
            admin.create_user(REALM, "new-after-upgrade", PASSWORD)

            lab.run("stop", "keycloak", KC_VERSION=NEW)
            restore(lab, backup)
            lab.up(KC_VERSION=OLD)
            admin = AdminApi(http, URL)
            result["restored"] = observe(http, admin)
            result["user_created_after_upgrade"] = len(
                admin.find_users(REALM, "new-after-upgrade"))
        # Không dùng test-results/: Playwright xóa thư mục đó mỗi lần pytest chạy
        output = Path(__file__).parent / "results"
        output.mkdir(exist_ok=True)
        (output / "upgrade.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        yield result
    finally:
        lab.remove(KC_VERSION=OLD)


def test_versions_are_the_ones_under_test(story):
    assert [story[step]["version"] for step in ("before", "after", "restored")] == [OLD, NEW, OLD]


def test_users_keep_account_and_roles(story):
    """UPG-01, Keycloak: Upgrading the Keycloak server"""
    before, after = story["before"], story["after"]
    assert "sales" in before["worker_roles"]
    for field in ("worker_id", "worker_roles", "signing_keys", "secret_still_works"):
        assert after[field] == before[field], field
    assert story["open_session_after_upgrade"] == 200, "Người đang đăng nhập không bị văng ra"


def test_second_factor_survives(story):
    """UPG-02, Keycloak: Upgrading the Keycloak server"""
    for step in ("before", "after"):
        assert story[step]["otp_user_with_code"] is True, step
        # Không được âm thầm bỏ bước hai lớp
        assert story[step]["otp_user_password_only"] is False, step


def test_viewer_no_longer_sees_client_secret(story):
    """UPG-03, Keycloak: Migrating to 26.8.0"""
    assert story["before"]["secret_seen_by_viewer"] == APP_SECRET
    masked = story["after"]["secret_seen_by_viewer"]
    assert masked and set(masked) == {"*"}


def test_admin_api_needs_dedicated_token_after_upgrade(story):
    """ADM-01 ở bản cũ và bản mới, Keycloak: Migrating to 26.8.2"""
    assert story["before"]["admin_api_with_shop_token"] == 200
    assert story["after"]["admin_api_with_shop_token"] == 401


def test_backup_restores_old_version(story):
    """UPG-05, Keycloak: Preparing for an upgrade"""
    before, restored = story["before"], story["restored"]
    assert restored == before
    assert story["user_created_after_upgrade"] == 0


@pytest.fixture
def check_compatibility(tmp_path):
    """Hàm hỏi Keycloak: nâng từ bản này lên bản kia có phải dừng hệ thống không."""
    tmp_path.chmod(0o777)  # Keycloak trong container không chạy bằng người dùng của máy

    def keycloak(version, action):
        return subprocess.run([
            "docker", "run", "--rm", "--cpus", "3", "-v", f"{tmp_path}:/data",
            "-e", "KC_DB=postgres", "-e", "KC_HOSTNAME=localhost",
            f"quay.io/keycloak/keycloak:{version}",
            "update-compatibility", action, "--file=/data/metadata.json"], capture_output=True)

    def check(old, new):
        metadata = keycloak(old, "metadata")
        assert metadata.returncode == 0, metadata.stderr.decode(errors="replace")[-1000:]
        return keycloak(new, "check")
    return check


@pytest.mark.parametrize("old, new, code", [
    ("26.7.5", "26.8.4", 3), ("26.8.3", "26.8.4", 0)], ids=["phải dừng", "cuốn chiếu"])
def test_keycloak_tells_if_downtime_is_needed(check_compatibility, old, new, code):
    """UPG-04, Keycloak: update-compatibility"""
    result = check_compatibility(old, new)
    assert result.returncode == code, result.stdout.decode(errors="replace")[-1000:]
