"""Các bước kiểm tra dùng lại ở nhiều test."""
from urllib.parse import parse_qs, urlparse


def assert_no_token(reply, *errors, status=400):
    """Yêu cầu token bị từ chối đúng lỗi, và không có token nào lọt ra."""
    body = reply.json()
    # Chỉ xét tên trường, để token không bị in ra log khi test fail
    leaked = [key for key in body if key.endswith("_token")]
    assert not leaked
    assert (reply.status_code, body["error"]) in [(status, error) for error in errors]


def assert_login_refused(reply, app, error, state):
    """Lỗi được báo về ứng dụng qua địa chỉ quay về, không kèm mã."""
    assert reply.status_code == 302, reply.text[:500]
    location = reply.headers["location"]
    assert location.split("?")[0] == app.redirect_uri
    answer = parse_qs(urlparse(location).query)
    assert answer["error"] == [error]
    assert answer["state"] == [state]
    assert "code" not in answer
