"""Smoke-test the saved catalogue source against a loopback-only test service."""

from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from catalog_crypto import encode, seal, unseal


def wait_for(read, predicate):
    deadline = time.monotonic() + 25
    while time.monotonic() < deadline:
        try:
            value = read()
            if predicate(value):
                return value
        except (ConnectionError, URLError):
            pass
        time.sleep(0.25)
    raise AssertionError("The catalogue service did not reach the expected state.")


@contextmanager
def run_service(state, storage, default_url):
    with socket.socket() as socket_for_port:
        socket_for_port.bind(("127.0.0.1", 0))
        port = socket_for_port.getsockname()[1]
    process = subprocess.Popen(
        ["build/orbit-test", "--state", str(state), "--storage", str(storage), "--port", str(port)],
        env={
            **os.environ,
            "ORBIT_TEST_CATALOG_URL": default_url,
            "ORBIT_TEST_URL": default_url.rsplit("/", 1)[0] + "/item.bin",
            "ORBIT_TEST_SIZE": "1",
        },
        stdout=subprocess.DEVNULL,
    )

    def api(path, *, token=None, body=None):
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        data = json.dumps(body).encode() if body is not None else None
        request = Request(f"http://127.0.0.1:{port}/api/v1/{path}", data=data, headers=headers)
        try:
            with urlopen(request, timeout=5) as response:
                return response.status, json.load(response)
        except HTTPError as error:
            return error.code, json.load(error)

    try:
        yield api
    finally:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def smoke():
    bundled = Path("catalog/catalog.enc").read_bytes()
    newer = json.loads(unseal(bundled))
    revision = newer["revision"] + 1
    newer["revision"] = revision
    fixtures = {"/default.enc": bundled, "/newer.enc": seal(encode(newer)),
                "/invalid.enc": b"invalid", "/item.bin": b"x"}

    class CatalogueHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path not in fixtures:
                self.send_error(404)
                return
            data = fixtures[self.path]
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    path = "catalog/updates"
    with tempfile.TemporaryDirectory() as workspace, ThreadingHTTPServer(("127.0.0.1", 0), CatalogueHandler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        state, storage = Path(workspace) / "state", Path(workspace) / "storage"
        state.mkdir()
        storage.mkdir()
        origin = f"http://127.0.0.1:{server.server_port}"
        default, custom, invalid = (origin + name for name in ("/default.enc", "/newer.enc", "/invalid.enc"))

        try:
            with run_service(state, storage, default) as api:
                token = wait_for(lambda: api("session"), lambda result: result[0] == 200)[1]["token"]

                def status():
                    return api(path, token=token)[1]

                def update(url, authorized=True):
                    return api(path, token=token if authorized else None, body={"action": "set-source", "url": url})[0]

                wait_for(status, lambda value: value["checkedAt"] and not value["busy"])
                assert "sourceUrl" not in api(path)[1]
                assert update(custom, authorized=False) == 401
                assert update("file:///tmp/catalogue-v8.enc") == 400
                assert update(custom) == 202
                wait_for(status, lambda value: value["revision"] == revision and not value["busy"])
                assert update(invalid) == 202
                rejected = wait_for(status, lambda value: value["error"] and not value["busy"])
                assert rejected["revision"] == revision
                assert update(custom) == 202
                wait_for(status, lambda value: value["sourceUrl"] == custom and not value["busy"])

            with run_service(state, storage, default) as api:
                saved = wait_for(lambda: api(path, token=token)[1], lambda value: value.get("checkedAt") and not value["busy"])
                assert saved["sourceUrl"] == custom and saved["revision"] == revision
                assert api(path, token=token, body={"action": "set-source", "url": ""})[0] == 202
                reset = wait_for(lambda: api(path, token=token)[1], lambda value: value.get("sourceUrl") == "" and not value["busy"])
                assert reset["revision"] == revision
        finally:
            server.shutdown()
            thread.join()
    print("Catalogue URL authentication, refresh, persistence, invalid feed and reset passed.")


if __name__ == "__main__":
    smoke()
