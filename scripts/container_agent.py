"""Loopback-only Docker bridge for pre-approved container names."""

import json
import os
import re
import shutil
import subprocess
from http.server import BaseHTTPRequestHandler, HTTPServer
from secrets import compare_digest

TOKEN = os.environ.get("CONTAINER_AGENT_TOKEN", "")
CONTAINERS = [
    name.strip() for name in os.environ.get("CONTAINER_AGENT_ALLOWLIST", "").split(",") if name.strip()
]
DOCKER = shutil.which("docker")
NAME = r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}"


def docker(*arguments):
    result = subprocess.run([DOCKER, "container", *arguments], capture_output=True, check=True, timeout=7)
    return (result.stdout + result.stderr).decode(errors="replace")


class Agent(BaseHTTPRequestHandler):
    def send_json(self, status, payload):
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def authorized(self):
        actual = self.headers.get("Authorization", "").encode()
        if compare_digest(actual, f"Bearer {TOKEN}".encode()):
            return True
        self.send_json(401, {"detail": "Authorization required"})
        return False

    def do_GET(self):
        if not self.authorized():
            return
        try:
            if self.path == "/containers":
                names = docker("ls", "-a", "--format", "{{json .}}").splitlines()
                inventory = []
                for line in names:
                    row = json.loads(line)
                    if row["Names"] in CONTAINERS:
                        inventory.append(
                            {"name": row["Names"], "image": row["Image"], "status": row["State"].title()}
                        )
                self.send_json(200, inventory)
                return
            match = re.fullmatch(r"/containers/(" + NAME + ")/logs", self.path)
            if match and match[1] in CONTAINERS:
                self.send_json(
                    200, {"log": docker("logs", "--tail", "150", "--timestamps", "--", match[1])[-24000:]}
                )
                return
        except (subprocess.SubprocessError, OSError, ValueError, KeyError):
            self.send_json(502, {"detail": "Docker request failed"})
            return
        self.send_json(404, {"detail": "Allowlisted container not found"})

    def do_POST(self):
        if not self.authorized():
            return
        match = re.fullmatch(r"/containers/(" + NAME + ")/(start|stop)", self.path)
        if not match or match[1] not in CONTAINERS:
            self.send_json(404, {"detail": "Allowlisted container not found"})
            return
        try:
            docker(match[2], "--", match[1])
            self.send_json(200, {"status": "Running" if match[2] == "start" else "Stopped"})
        except (subprocess.SubprocessError, OSError):
            self.send_json(502, {"detail": "Docker request failed"})

    def log_message(self, *_):
        return


if __name__ == "__main__":
    if (
        len(TOKEN) < 32
        or not DOCKER
        or not CONTAINERS
        or len(CONTAINERS) > 20
        or not all(re.fullmatch(NAME, name) for name in CONTAINERS)
    ):
        raise SystemExit("Configure a strong agent token, Docker CLI and up to 20 explicit container names")
    HTTPServer(("127.0.0.1", 8787), Agent).serve_forever()
