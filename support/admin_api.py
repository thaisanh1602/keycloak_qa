"""Gọi API quản trị Keycloak để chuẩn bị và dọn dữ liệu test."""
import time

from oidc import API_AUDIENCE, BASE_URL, CALLBACK

# Trùng với docker-compose.yml, chỉ dùng cho máy cá nhân
ADMIN_USER = "admin"
ADMIN_PASSWORD = "local-only-admin"

# Ghi shop-api vào aud của access token, giống realm/shop-realm.json
API_AUDIENCE_MAPPER = {
    "name": "shop-api-audience", "protocol": "openid-connect",
    "protocolMapper": "oidc-audience-mapper",
    "config": {"included.custom.audience": API_AUDIENCE, "access.token.claim": "true",
               "introspection.token.claim": "true", "id.token.claim": "false"}}


class AdminApi:
    def __init__(self, http):
        self.http = http
        self._token = None
        self._renew_at = 0.0

    def _headers(self):
        # Token quản trị chỉ sống khoảng 1 phút, nên xin lại trước khi hết hạn
        if time.monotonic() >= self._renew_at:
            reply = self.http.post(
                f"{BASE_URL}/realms/master/protocol/openid-connect/token",
                data={"grant_type": "password", "client_id": "admin-cli",
                      "username": ADMIN_USER, "password": ADMIN_PASSWORD})
            reply.raise_for_status()
            body = reply.json()
            self._token = body["access_token"]
            self._renew_at = time.monotonic() + body["expires_in"] / 2
        return {"Authorization": f"Bearer {self._token}"}

    def request(self, method, path, ok=(200, 201, 204), **options):
        reply = self.http.request(method, f"{BASE_URL}/admin/realms{path}",
                                  headers=self._headers(), **options)
        if reply.status_code not in ok:
            raise RuntimeError(f"{method} {path}: HTTP {reply.status_code} {reply.text}")
        return reply

    def _create(self, path, body):
        """Tạo đối tượng, trả về id lấy từ header Location."""
        return self.request("POST", path, json=body).headers["location"].rsplit("/", 1)[1]

    def _delete(self, path):
        # 404 là bình thường: test có thể đã tự xóa
        self.request("DELETE", path, ok=(204, 404))

    def _update(self, path, changes):
        self.request("PUT", path, json={**self.request("GET", path).json(), **changes})

    # Realm
    def create_realm(self, name, **settings):
        self.request("POST", "", json={"realm": name, "enabled": True, **settings})

    def get_realm(self, name):
        return self.request("GET", f"/{name}").json()

    def update_realm(self, name, **changes):
        self._update(f"/{name}", changes)

    def delete_realm(self, name):
        self._delete(f"/{name}")

    def add_signing_key(self, name, priority):
        """Thêm khóa RSA mới; khóa có priority cao nhất được dùng để ký."""
        realm_id = self.get_realm(name)["id"]
        self._create(f"/{name}/components", {
            "name": f"rsa-{priority}", "providerId": "rsa-generated",
            "providerType": "org.keycloak.keys.KeyProvider", "parentId": realm_id,
            "config": {"priority": [str(priority)], "enabled": ["true"],
                       "active": ["true"], "algorithm": ["RS256"]}})

    # Người dùng
    def create_user(self, realm, username, password, **fields):
        # Thiếu email hoặc họ tên thì Keycloak bắt bổ sung hồ sơ khi đăng nhập
        return self._create(f"/{realm}/users", {
            "username": username, "email": f"{username}@example.com",
            "firstName": "Test", "lastName": "User", "enabled": True, "emailVerified": True,
            "credentials": [{"type": "password", "value": password, "temporary": False}],
            **fields})

    def find_users(self, realm, username):
        return self.request("GET", f"/{realm}/users",
                            params={"username": username, "exact": "true"}).json()

    def update_user(self, realm, user_id, **changes):
        self._update(f"/{realm}/users/{user_id}", changes)

    def delete_user(self, realm, user_id):
        self._delete(f"/{realm}/users/{user_id}")

    def delete_session(self, realm, session_id):
        self.request("DELETE", f"/{realm}/sessions/{session_id}")

    # Luồng đăng nhập
    def enable_login_step(self, realm, provider):
        """Bật một bước đang tắt trong luồng đăng nhập bằng trình duyệt."""
        path = f"/{realm}/authentication/flows/browser/executions"
        step = next(step for step in self.request("GET", path).json()
                    if step.get("providerId") == provider)
        self.request("PUT", path, ok=(202, 204), json={**step, "requirement": "ALTERNATIVE"})

    # Client
    def create_client(self, realm, client_id, **fields):
        """Mặc định là public client bắt buộc PKCE, giống shop-web."""
        return self._create(f"/{realm}/clients", {
            "clientId": client_id, "publicClient": True, "standardFlowEnabled": True,
            "directAccessGrantsEnabled": False, "redirectUris": [CALLBACK],
            "attributes": {"pkce.code.challenge.method": "S256"},
            "protocolMappers": [API_AUDIENCE_MAPPER], **fields})

    def delete_client(self, realm, client_uuid):
        self._delete(f"/{realm}/clients/{client_uuid}")
