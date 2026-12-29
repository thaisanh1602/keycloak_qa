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
    def __init__(self, http, base_url=BASE_URL):
        self.http = http
        self.base_url = base_url
        self._token = None
        self._renew_at = 0.0

    def _headers(self):
        # Token quản trị chỉ sống khoảng 1 phút, nên xin lại trước khi hết hạn
        if time.monotonic() >= self._renew_at:
            reply = self.http.post(
                f"{self.base_url}/realms/master/protocol/openid-connect/token",
                data={"grant_type": "password", "client_id": "admin-cli",
                      "username": ADMIN_USER, "password": ADMIN_PASSWORD})
            reply.raise_for_status()
            body = reply.json()
            self._token = body["access_token"]
            self._renew_at = time.monotonic() + body["expires_in"] / 2
        return {"Authorization": f"Bearer {self._token}"}

    def request(self, method, path, ok=(200, 201, 204), **options):
        reply = self.http.request(method, f"{self.base_url}/admin/realms{path}",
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

    def _add_component(self, realm, name, provider, provider_type, config, parent=None):
        return self._create(f"/{realm}/components", {
            "name": name, "providerId": provider, "providerType": provider_type,
            "parentId": parent or self.get_realm(realm)["id"], "config": config})

    def add_signing_key(self, name, priority):
        """Thêm khóa RSA mới; khóa có priority cao nhất được dùng để ký."""
        self._add_component(name, f"rsa-{priority}", "rsa-generated",
                            "org.keycloak.keys.KeyProvider",
                            {"priority": [str(priority)], "enabled": ["true"],
                             "active": ["true"], "algorithm": ["RS256"]})

    def grant_role(self, realm, user_id, name):
        """Tạo vai trò trong realm nếu chưa có, rồi gán cho người dùng."""
        self.request("POST", f"/{realm}/roles", json={"name": name}, ok=(201, 409))
        role = self.request("GET", f"/{realm}/roles/{name}").json()
        self.request("POST", f"/{realm}/users/{user_id}/role-mappings/realm", json=[role])

    # Quyền quản trị
    def grant_admin_role(self, realm, user_id, *roles):
        """Cấp quyền quản trị trong phạm vi một realm, ví dụ view-users, realm-admin."""
        client = self.request("GET", f"/{realm}/clients",
                              params={"clientId": "realm-management"}).json()[0]["id"]
        path = f"/{realm}/users/{user_id}/role-mappings/clients/{client}"
        self.request("POST", path, json=[
            self.request("GET", f"/{realm}/clients/{client}/roles/{role}").json()
            for role in roles])
        return path

    # Nơi đăng nhập bên ngoài
    def add_identity_provider(self, realm, alias, provider_realm, client_id, secret, **fields):
        """Cho phép đăng nhập vào realm bằng tài khoản của provider_realm."""
        public = f"{self.base_url}/realms/{provider_realm}"
        # Keycloak tự gọi chính nó, nên dùng cổng bên trong container
        internal = f"http://localhost:8080/realms/{provider_realm}/protocol/openid-connect"
        self.request("POST", f"/{realm}/identity-provider/instances", json={
            "alias": alias, "providerId": "oidc", "enabled": True, **fields,
            "config": {"clientId": client_id, "clientSecret": secret,
                       "clientAuthMethod": "client_secret_post", "issuer": public,
                       "authorizationUrl": f"{public}/protocol/openid-connect/auth",
                       "tokenUrl": f"{internal}/token", "jwksUrl": f"{internal}/certs",
                       "useJwksUrl": "true", "validateSignature": "true",
                       "defaultScope": "openid profile email"}})

    def linked_accounts(self, realm, user_id):
        return self.request("GET", f"/{realm}/users/{user_id}/federated-identity").json()

    # LDAP
    def add_ldap(self, realm, config):
        ldap_id = self._add_component(realm, "ldap", "ldap",
                                      "org.keycloak.storage.UserStorageProvider", config)
        # Mặc định Keycloak lấy tên từ cn, tức cả họ lẫn tên
        mapper = next(item for item in self.request(
            "GET", f"/{realm}/components", params={"parent": ldap_id}).json()
            if item["name"] == "first name")
        mapper["config"]["ldap.attribute"] = ["givenName"]
        self.request("PUT", f"/{realm}/components/{mapper['id']}", json=mapper)
        return ldap_id

    def add_ldap_role_mapper(self, realm, ldap_id, config):
        self._add_component(realm, "roles", "role-ldap-mapper",
                            "org.keycloak.storage.ldap.mappers.LDAPStorageMapper",
                            config, parent=ldap_id)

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
