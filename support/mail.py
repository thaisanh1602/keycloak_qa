"""Đọc email Keycloak gửi, qua API của Mailpit."""
import re
import time

MAILPIT_URL = "http://127.0.0.1:8125"

# Đặt vào cấu hình realm để Keycloak gửi email tới Mailpit
SMTP_SERVER = {"host": "mail", "port": "1025", "from": "no-reply@shop.test"}


class Mailbox:
    def __init__(self, http):
        self.http = http

    def messages(self, address):
        reply = self.http.get(f"{MAILPIT_URL}/api/v1/search",
                              params={"query": f'to:"{address}"'})
        reply.raise_for_status()
        return reply.json()["messages"]

    def wait_for_link(self, address, timeout=20):
        """Chờ email gửi tới địa chỉ này, trả về liên kết đầu tiên trong đó."""
        deadline = time.monotonic() + timeout
        while not (found := self.messages(address)):
            if time.monotonic() > deadline:
                raise AssertionError(f"Không có email gửi tới {address} sau {timeout} giây")
            time.sleep(0.3)
        reply = self.http.get(f"{MAILPIT_URL}/api/v1/message/{found[0]['ID']}")
        reply.raise_for_status()
        return re.search(r"https?://\S+", reply.json()["Text"])[0]
