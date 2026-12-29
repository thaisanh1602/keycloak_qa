"""Hai máy chủ Keycloak sau nginx. Mã test và điều khoản: docs/traceability.md.

Chạy: .venv\\Scripts\\python.exe -m pytest labs/test_cluster.py
"""
import secrets
import time
from types import SimpleNamespace

import pytest

from admin_api import AdminApi
from compose import Lab
from oidc import LoginFailed, OidcClient, new_http_client

PUBLIC = "http://localhost:8380"
NODES = ("http://localhost:8381", "http://localhost:8382")


@pytest.fixture(scope="module")
def lab():
    lab = Lab("cluster")
    lab.up()
    yield lab
    lab.remove()


@pytest.fixture
def cluster(lab, http):
    """Một realm mới và ứng dụng gọi qua nginx, máy 1, máy 2."""
    lab.up()  # Bật lại máy mà test trước đã tắt
    admins = [AdminApi(http, node) for node in NODES]
    realm = f"test-{secrets.token_hex(6)}"
    admins[0].create_realm(realm, bruteForceProtected=True, failureFactor=4,
                           quickLoginCheckMilliSeconds=0)
    admins[0].create_client(realm, "shop-web")
    user = SimpleNamespace(username="lan", password=secrets.token_urlsafe(12))
    admins[0].create_user(realm, user.username, user.password)

    def app_at(url):
        return OidcClient(http, realm, base_url=url, public_url=PUBLIC)

    yield SimpleNamespace(realm=realm, user=user, admins=admins, nginx=app_at(PUBLIC),
                          nodes=[app_at(url) for url in NODES])
    admins[1].delete_realm(realm)


def test_session_is_shared_between_nodes(cluster):
    """CLU-01, Keycloak: Configuring distributed caches"""
    first, second = cluster.nodes
    user = cluster.user
    with new_http_client() as browser:
        # Mở trang đăng nhập ở máy 1, gửi mật khẩu tới máy 2, đổi mã ở máy 1
        answer, verifier = first.authorize(user.username, user.password, browser=browser,
                                           submit_to=second)
        tokens = first.exchange(answer["code"], verifier).json()

        assert second.userinfo(tokens["access_token"]).status_code == 200
        assert second.refresh(tokens["refresh_token"]).status_code == 200
        second.verify_id_token(tokens["id_token"])
        # Cùng trình duyệt sang máy 2: không cần mật khẩu, nên mật khẩu sai cũng vào được
        second.authorize(user.username, "khong-duoc-dung-toi", browser=browser)


def test_config_change_reaches_other_node(cluster):
    """CLU-03, Keycloak: Configuring distributed caches"""
    user, second = cluster.user, cluster.nodes[1]
    # Máy 2 đã dùng cấu hình cũ nên đang giữ nó trong bộ nhớ đệm
    assert second.login(user.username, user.password)["expires_in"] in (299, 300)

    cluster.admins[0].update_realm(cluster.realm, accessTokenLifespan=60)

    deadline = time.monotonic() + 5
    while (lifespan := second.login(user.username, user.password)["expires_in"]) > 60:
        assert time.monotonic() < deadline, f"Máy 2 vẫn dùng cấu hình cũ: {lifespan}"
        time.sleep(0.5)


def test_failed_logins_are_counted_together(cluster):
    """CLU-04, Keycloak: Brute force attacks"""
    user = cluster.user

    def fail_alternately(times):
        for number in range(times):
            with pytest.raises(LoginFailed):
                cluster.nodes[number % 2].get_code(user.username, f"doan-sai-{number}")

    fail_alternately(3)  # Dưới ngưỡng 4: chưa khóa
    cluster.nodes[0].get_code(user.username, user.password)

    fail_alternately(4)  # Mỗi máy chỉ thấy 2 lần sai

    for node in cluster.nodes:
        with pytest.raises(LoginFailed):
            node.get_code(user.username, user.password)


def test_users_stay_signed_in_when_a_node_dies(cluster, lab):
    """CLU-02, Keycloak: Configuring distributed caches"""
    user, first = cluster.user, cluster.nodes[0]
    with new_http_client() as browser:
        answer, verifier = first.authorize(user.username, user.password, browser=browser)
        tokens = first.exchange(answer["code"], verifier).json()

        lab.run("kill", "kc1")  # Tắt đột ngột, không cho máy 1 kịp bàn giao

        assert cluster.nginx.userinfo(tokens["access_token"]).status_code == 200
        renewed = cluster.nginx.refresh(tokens["refresh_token"])
        assert renewed.status_code == 200
        cluster.nginx.verify_id_token(renewed.json()["id_token"])
        cluster.nginx.authorize(user.username, "khong-duoc-dung-toi", browser=browser)
    # Người mới vẫn đăng nhập được
    cluster.nginx.login(user.username, user.password)
