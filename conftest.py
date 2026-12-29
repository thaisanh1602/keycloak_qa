"""Fixture dùng chung. Mỗi test có dữ liệu riêng và tự dọn khi xong."""
import secrets
from dataclasses import dataclass

import httpx
import pytest

from admin_api import AdminApi
from directory import Directory
from mail import Mailbox
from oidc import BASE_URL, OidcClient, new_http_client
from webapp import WebApp, client_settings

# Để pytest in rõ giá trị khi một kiểm tra trong support/checks.py fail
pytest.register_assert_rewrite("checks")

HEALTH_URL = "http://127.0.0.1:9180/health/ready"


@dataclass
class User:
    id: str
    username: str
    email: str
    password: str


def unique(prefix):
    return f"{prefix}-{secrets.token_hex(6)}"


def pytest_sessionstart(session):
    """Báo ngay nếu Keycloak chưa sẵn sàng, thay vì để mọi test cùng lỗi."""
    # Khi chạy song song, chỉ tiến trình chính cần kiểm tra
    if hasattr(session.config, "workerinput") or session.config.option.collectonly:
        return
    # Các lab tự dựng Keycloak riêng, không cần môi trường chính
    if all(arg.replace("\\", "/").startswith("labs") for arg in session.config.args):
        return
    try:
        ready = httpx.get(HEALTH_URL, timeout=10).json()["status"] == "UP"
    except (httpx.HTTPError, ValueError, KeyError):
        ready = False
    if not ready:
        pytest.exit("Keycloak chưa sẵn sàng. Chạy setup.ps1 trước.", returncode=1)


@pytest.fixture(scope="session")
def http():
    with new_http_client() as client:
        yield client


@pytest.fixture(scope="session")
def admin(http):
    return AdminApi(http)


@pytest.fixture(scope="session")
def mailbox(http):
    return Mailbox(http)


@pytest.fixture(scope="session")
def directory():
    """Thư mục nhân viên LDAP."""
    return Directory()


@pytest.fixture
def employee(directory):
    """Một nhân viên riêng trong LDAP, bị xóa khi test xong."""
    uid, password = unique("nv"), secrets.token_urlsafe(12)
    directory.add_employee(uid, password)
    yield User(directory.dn(uid), uid, f"{uid}@shop.test", password)
    directory.delete_employee(uid)


@pytest.fixture(scope="session")
def shop(http):
    """Ứng dụng shop-web trong realm chung. Không đổi cấu hình của realm này."""
    return OidcClient(http, "shop")


@pytest.fixture
def make_user(admin):
    """Hàm tạo người dùng; mọi người dùng đã tạo bị xóa khi test xong."""
    created = []

    def make(realm="shop", password=None, **fields):
        username = unique("user")
        password = password or secrets.token_urlsafe(12)
        user_id = admin.create_user(realm, username, password, **fields)
        created.append((realm, user_id))
        return User(user_id, username, fields.get("email", f"{username}@example.com"), password)

    yield make
    for realm, user_id in created:
        admin.delete_user(realm, user_id)


@pytest.fixture
def user(make_user):
    """Một người dùng riêng trong realm shop."""
    return make_user()


@pytest.fixture
def make_client(admin, http):
    """Hàm tạo thêm ứng dụng trong một realm. Có secret thì là ứng dụng có mật khẩu."""
    created = []

    def make(realm="shop", secret=None, client_id=None, **fields):
        client_id = client_id or unique("app")
        if secret:
            fields = {"publicClient": False, "secret": secret, **fields}
        created.append((realm, admin.create_client(realm, client_id, **fields)))
        return OidcClient(http, realm, client_id, secret=secret)

    yield make
    for realm, client_uuid in created:
        admin.delete_client(realm, client_uuid)


@pytest.fixture
def make_app(admin):
    """Hàm chạy một ứng dụng web mẫu ở cổng trống và đăng ký nó với Keycloak."""
    started = []

    def make(name, realm="shop"):
        app = WebApp(name, unique("web"), f"{BASE_URL}/realms/{realm}")
        app.start()
        started.append((app, realm, None))
        client_uuid = admin.create_client(realm, app.client_id, **client_settings(app.port))
        started[-1] = (app, realm, client_uuid)
        return app

    yield make
    for app, realm, client_uuid in started:
        app.stop()
        if client_uuid:
            admin.delete_client(realm, client_uuid)


@pytest.fixture
def make_realm(admin, http):
    """Hàm tạo realm riêng cho test cần đổi cấu hình; trả về ứng dụng trong realm đó."""
    created = []

    def make(**settings):
        name = unique("test")
        created.append(name)
        admin.create_realm(name, **settings)
        admin.create_client(name, "shop-web")
        return OidcClient(http, name)

    yield make
    for name in created:
        admin.delete_realm(name)
