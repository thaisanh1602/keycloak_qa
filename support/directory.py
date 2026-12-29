"""Thư mục nhân viên (LDAP), và cách nối nó với Keycloak."""
import socket
import socketserver
import sys
import threading

import ldap3

HOST, PORT = "127.0.0.1", 1390
BASE_DN = "dc=shop,dc=test"
PEOPLE_DN = f"ou=people,{BASE_DN}"
GROUPS_DN = f"ou=groups,{BASE_DN}"
# Trùng với docker-compose.yml, chỉ dùng cho máy cá nhân
ADMIN_DN = f"cn=admin,{BASE_DN}"
ADMIN_PASSWORD = "local-only-ldap"

# Trên Linux, container gọi vào máy qua card mạng của Docker nên phải nghe ở mọi địa chỉ.
# Docker Desktop (Windows, macOS) chuyển tiếp tới 127.0.0.1, không cần mở ra mạng ngoài.
LISTEN_ON = "0.0.0.0" if sys.platform.startswith("linux") else "127.0.0.1"


class Directory:
    """Việc phòng nhân sự làm: thêm, đổi mật khẩu, xóa nhân viên."""

    def __init__(self):
        self.ldap = ldap3.Connection(ldap3.Server(HOST, PORT, connect_timeout=10), ADMIN_DN,
                                     ADMIN_PASSWORD, auto_bind=True, raise_exceptions=True)

    @staticmethod
    def dn(uid):
        return f"uid={uid},{PEOPLE_DN}"

    def add_employee(self, uid, password, first="Test", last="Employee"):
        self.ldap.add(self.dn(uid), "inetOrgPerson", {
            "cn": f"{first} {last}", "givenName": first, "sn": last, "mail": f"{uid}@shop.test"})
        self.set_password(uid, password)

    def set_password(self, uid, password):
        self.ldap.extend.standard.modify_password(self.dn(uid), new_password=password)

    def delete_employee(self, uid):
        try:
            self.ldap.delete(self.dn(uid))
        except ldap3.core.exceptions.LDAPNoSuchObjectResult:
            pass  # Test đã tự xóa


def provider_config(url="ldap://ldap:3890", cache="DEFAULT"):
    """Cấu hình nguồn người dùng LDAP trong Keycloak: chỉ đọc, không ghi ngược lại.

    cache="NO_CACHE": Keycloak hỏi lại LDAP mỗi lần cần thông tin nhân viên.
    """
    values = {
        "enabled": "true", "vendor": "other", "editMode": "READ_ONLY", "importEnabled": "true",
        "connectionUrl": url, "authType": "simple", "bindDn": ADMIN_DN,
        "bindCredential": ADMIN_PASSWORD, "usersDn": PEOPLE_DN, "searchScope": "1",
        "usernameLDAPAttribute": "uid", "rdnLDAPAttribute": "uid",
        "uuidLDAPAttribute": "entryUUID", "userObjectClasses": "inetOrgPerson",
        "cachePolicy": cache, "connectionTimeout": "3000", "readTimeout": "3000"}
    return {key: [value] for key, value in values.items()}


def role_mapper_config():
    """Mỗi nhóm trong LDAP trở thành một vai trò của realm."""
    values = {
        "roles.dn": GROUPS_DN, "role.name.ldap.attribute": "cn",
        "role.object.classes": "groupOfNames", "membership.ldap.attribute": "member",
        "membership.attribute.type": "DN", "membership.user.ldap.attribute": "uid",
        "mode": "READ_ONLY", "use.realm.roles.mapping": "true",
        "user.roles.retrieve.strategy": "LOAD_ROLES_BY_MEMBER_ATTRIBUTE"}
    return {key: [value] for key, value in values.items()}


class LdapLink:
    """Đường nối tới LDAP có thể ngắt, để giả lập LDAP ngừng hoạt động.

    Chỉ realm dùng đường nối này bị ảnh hưởng, nên các test khác vẫn chạy song song được.
    """

    def __init__(self):
        link = self
        self._open = set()

        class Relay(socketserver.BaseRequestHandler):
            def handle(self):
                with socket.create_connection((HOST, PORT)) as upstream:
                    link._open |= {self.request, upstream}
                    back = threading.Thread(target=copy, args=(upstream, self.request),
                                            daemon=True)
                    back.start()
                    copy(self.request, upstream)
                    back.join()

        def copy(source, target):
            try:
                while data := source.recv(65536):
                    target.sendall(data)
            except OSError:
                pass
            finally:
                for end in (source, target):
                    try:
                        end.shutdown(socket.SHUT_RDWR)
                    except OSError:
                        pass

        class Server(socketserver.ThreadingTCPServer):
            daemon_threads = True

        self._server = Server((LISTEN_ON, 0), Relay)
        # Keycloak chạy trong Docker nên gọi về máy qua tên này
        self.url = f"ldap://host.docker.internal:{self._server.server_address[1]}"
        threading.Thread(target=self._server.serve_forever, daemon=True).start()
        self.connected = True

    def cut(self):
        if not self.connected:
            return
        self.connected = False
        self._server.shutdown()
        self._server.socket.close()
        for end in list(self._open):
            try:
                end.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
