"""Điều khiển một lab Docker Compose."""
import os
import subprocess
from pathlib import Path

LABS = Path(__file__).parent


class Lab:
    def __init__(self, name):
        self.file = LABS / f"{name}.compose.yml"

    def run(self, *args, stdin=None, **env):
        """Chạy docker compose với file của lab, trả về kết quả dạng bytes."""
        done = subprocess.run(["docker", "compose", "-f", str(self.file), *args], input=stdin,
                              capture_output=True, env={**os.environ, **env})
        if done.returncode:
            raise RuntimeError(f"docker compose {' '.join(args)}:\n"
                               f"{done.stderr.decode(errors='replace')[-2000:]}")
        return done.stdout

    def up(self, *services, **env):
        """Bật và chờ tới khi sẵn sàng."""
        self.run("up", "-d", "--wait", *services, **env)

    def remove(self, **env):
        """Xóa toàn bộ lab, kể cả dữ liệu."""
        self.run("down", "-v", **env)
