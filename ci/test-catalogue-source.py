"""Smoke-test the saved catalogue source against a loopback-only test service."""

from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hashlib
import json
import runpy
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import threading
import time
from collections import Counter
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
    previous = {**newer, "revision": newer["revision"] + 1}
    revision = newer["revision"] + 2
    newer["revision"] = revision
    fixtures = {"/default.enc": bundled, "/working.enc": seal(encode(previous)),
                "/newer.enc": seal(encode(newer)),
                "/invalid.enc": b"invalid", "/item.bin": b"x",
                "/title.html": b'<title>Personal test game</title>'}

    requests = Counter()
    def manifest(path, digest, generation=1):
        return json.dumps({"schemaVersion": 1, "generation": generation, "services": {
            "catalogue": {"path": path, "revision": revision, "feedVersion": 8, "sha256": digest},
            "artwork": {"basePath": "/assets/v1"}
        }}).encode()

    digest = hashlib.sha256(fixtures["/newer.enc"]).hexdigest()
    fixtures["/directory.json"] = manifest("/newer.enc", digest)
    fixtures["/bad.json"] = manifest("/newer.enc", "0" * 64)
    fixtures["/unsafe.json"] = manifest("//unapproved.example/feed", digest)
    fixtures["/reverse.json"] = manifest("/newer.enc", digest, 0)

    class CatalogueHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            requests[self.path] += 1
            if self.path == "/retry.enc":
                self.send_response(429)
                self.send_header("Retry-After", "120")
                self.end_headers()
                return
            if self.path == "/partial.enc":
                self.send_response(200)
                self.send_header("Content-Length", "100")
                self.end_headers()
                self.wfile.write(b"partial")
                return
            if self.path not in fixtures:
                self.send_error(404)
                return
            data = fixtures[self.path]
            self.send_response(200)
            if self.path.endswith(".html"):
                self.send_header("Content-Type", "text/html")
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

                def update(url, authorized=True, ip=None):
                    body = {"action": "set-source", "url": url}
                    if ip is not None:
                        body["sourceIp"] = ip
                    return api(path, token=token if authorized else None, body=body)[0]

                def refresh():
                    return api(path, token=token, body={"action": "refresh"})[0]

                initial = wait_for(status, lambda value: value["checkedAt"] and not value["busy"])
                # ORBIT_TEST substitutes a fixture link in the startup catalogue.
                assert initial["activeCatalogue"] == "bundled", initial
                assert not any(initial["services"].values())
                assert "services" not in api(path)[1]
                choices = dict(initial["services"], support=True)
                body = {"action": "services", "services": choices}
                assert api(path, body=body)[0] == 401
                assert api(path, token=token, body={"action": "services", "services": {"artwork": 2}})[0] == 400
                assert api(path, token=token, body=body)[0] == 202
                assert status()["services"] == choices
                assert "sourceUrl" not in api(path)[1]
                assert "sourceIp" not in api(path)[1]
                assert update(custom, authorized=False) == 401
                assert update("file:///tmp/catalogue-v8.enc") == 400
                assert update(custom, ip="203.0.113.2") == 400
                assert update("", ip="127.0.0.1") == 400
                # Replace the test binary's synthetic download row with an intact feed.
                assert update(origin + "/working.enc") == 202
                wait_for(status, lambda value: value["revision"] == revision - 1 and not value["busy"])
                assert api("catalog/personal")[0] == 401
                assert api("catalog/preview", token=token, body={"url": "file:///etc/passwd"})[0] == 422
                code, preview = api("catalog/preview", token=token, body={"url": origin + "/title.html"})
                assert code == 200 and "Personal test game" in preview["html"]
                code, personal = api("catalog/personal", token=token)
                assert code == 200 and personal["entries"] == []
                row = {"id": "personal-test-fixture", "titleId": "PPSA00001", "title": "Personal test game",
                       "url": origin + "/item.bin", "filename": "PPSA00001.pkg", "sizeBytes": 1,
                       "format": "FPKG", "sourceId": "personal"}
                code, created = api("catalog/personal", token=token, body={**personal, "entries": [row]})
                assert code == 200 and created["entries"][0]["catalogueOrigin"] == "Custom", (code, created)
                assert api("catalog/personal", token=token, body=personal)[0] == 409
                assert api("catalog/personal", token=token, body={**created, "entries": [dict(row, sizeBytes=0)]})[0] == 400
                assert status()["customEntries"] == 1
                visible = next(option for option in api("catalog")[1] if option["id"] == row["id"])
                assert visible["catalogueOrigin"] == "Custom" and "url" not in visible
                assert update(custom) == 202
                fetched = wait_for(status, lambda value: value["revision"] == revision and not value["busy"])
                assert fetched["activeCatalogue"] == "downloaded" and fetched["lastResult"] == "updated"
                assert fetched["activeUrl"] == custom and fetched["customEntries"] == 1
                assert refresh() == 202
                unchanged = wait_for(status, lambda value: not value["busy"])
                assert unchanged["lastResult"] == "current" and unchanged["customEntries"] == 1
                assert update(invalid) == 202
                rejected = wait_for(status, lambda value: value["error"] and not value["busy"])
                assert rejected["revision"] == revision
                assert rejected["checkAfter"] == 0
                assert rejected["lastResult"] == "failed" and rejected["activeUrl"] == custom
                assert refresh() == 202
                wait_for(status, lambda value: not value["busy"])
                assert update(origin + "/partial.enc") == 202
                partial = wait_for(status, lambda value: "curl 18" in value["error"] and not value["busy"])
                assert partial["revision"] == revision and partial["checkAfter"] == 0
                assert update(origin + "/retry.enc") == 202
                wait_for(status, lambda value: value["checkAfter"] > time.time() and not value["busy"])
                assert refresh() == 429
                assert update(custom, ip="127.0.0.2") == 202
                wrong_ip = wait_for(status, lambda value: "curl 7" in value["error"] and not value["busy"])
                assert wrong_ip["sourceIp"] == "127.0.0.2" and wrong_ip["revision"] == revision
                assert update(custom, ip="127.0.0.1") == 202
                current = wait_for(status, lambda value: value["sourceUrl"] == custom and not value["busy"])
                assert current["checkAfter"] == 0 and current["sourceIp"] == "127.0.0.1" and not current["error"]
                assert update(origin + "/directory.json", ip="127.0.0.1") == 202
                selected = wait_for(status, lambda value: not value["busy"])
                assert selected["generation"] == 1 and selected["sha256"] == digest, selected
                assert selected["artworkRoot"] == origin + "/assets/v1"
                before = requests["/default.enc"]
                for endpoint in ("/bad.json", "/unsafe.json", "/reverse.json"):
                    assert update(origin + endpoint) == 202
                    failed = wait_for(status, lambda value: not value["busy"])
                    assert failed["lastResult"] == "failed" and failed["revision"] == revision
                    assert failed["sha256"] == digest and failed["generation"] == 1
                assert requests["/default.enc"] == before
                assert update(custom, ip="127.0.0.1") == 202
                wait_for(status, lambda value: not value["busy"])
                samples = []
                for _ in range(30):
                    started = time.perf_counter()
                    assert status()["gameCount"] == current["gameCount"]
                    samples.append((time.perf_counter() - started) * 1000)
                print("Local catalogue status latency in ms, p50 %.2f, p95 %.2f" %
                      (sorted(samples)[14], sorted(samples)[28]))
                assert refresh() == 202
                wait_for(status, lambda value: not value["busy"])

            with run_service(state, storage, default) as api:
                saved = wait_for(lambda: api(path, token=token)[1], lambda value: value.get("checkedAt") and not value["busy"])
                assert saved["sourceUrl"] == custom and saved["sourceIp"] == "127.0.0.1" and saved["revision"] == revision
                assert saved["activeCatalogue"] == "saved"
                assert saved["services"] == choices and saved["sha256"] == digest
                code, personal = api("catalog/personal", token=token)
                assert code == 200 and personal["entries"][0]["id"] == row["id"]
                assert api("catalog/personal", token=token, body={**personal, "entries": []})[0] == 200
                assert api(path)[1]["customEntries"] == 0
                assert api(path, token=token, body={"action": "set-source", "url": ""})[0] == 202
                reset = wait_for(lambda: api(path, token=token)[1], lambda value: value.get("sourceUrl") == "" and not value["busy"])
                assert reset["revision"] == revision and reset["sourceIp"] == ""
                # The test process is still running. Exercise the production refresh,
                # custom merge, invalid replacement and persisted-cache paths at scale.
                make_scale = runpy.run_path(str(Path(__file__).with_name("scale-fixture.py")))["build"]
                target = Path(workspace) / "stress.enc"
                stress = make_scale(Path("catalog/catalog.enc"), target)
                fixtures["/stress.enc"] = target.read_bytes()
                assert api(path, token=token, body={"action": "set-source", "url": origin + "/stress.enc"})[0] == 202
                large = wait_for(status, lambda value: not value["busy"])
                assert large["revision"] == stress["revision"], large["error"]
                assert large["gameCount"] == len({r["gameId"] for r in stress["releases"]})
                custom_rows = [dict(row, id=f"personal-scale-{i}") for i in range(40)]
                current = api("catalog/personal", token=token)[1]
                assert api("catalog/personal", token=token, body={**current, "entries": custom_rows})[0] == 200
                assert status()["customEntries"] == 40
                stress["revision"] += 1
                stress["releases"][-1]["id"] = stress["releases"][0]["id"]
                fixtures["/duplicate.enc"] = seal(encode(stress))
                assert api(path, token=token, body={"action": "set-source", "url": origin + "/duplicate.enc"})[0] == 202
                failed = wait_for(status, lambda value: not value["busy"])
                assert failed["error"] and failed["sha256"] == large["sha256"]
            with run_service(state, storage, default) as api:
                saved = wait_for(lambda: api(path)[1], lambda value: value["checkedAt"] and not value["busy"])
                assert saved["sha256"] == large["sha256"] and saved["customEntries"] == 40
                print("Large catalogue survived duplicate rejection and a service restart.")
        finally:
            server.shutdown()
            thread.join()
    print("Catalogue origin, refresh, IP override, personal entries, metadata preview, authentication, recovery and reset passed.")


if __name__ == "__main__":
    smoke()
