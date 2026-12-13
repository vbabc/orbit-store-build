"""Exercise the real desktop receipt/API/worker with a synthetic package and simulated platform."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import os
import runpy
import tempfile

helpers = runpy.run_path(str(Path(__file__).with_name("test-catalogue-source.py")))
wait = helpers["wait_for"]
run_service = helpers["run_service"]
origin = "a" * 32
settings = "settings/installation"

def case(mode, route, expected, cleanup=False):
    with tempfile.TemporaryDirectory() as workspace:
        os.environ["ORBIT_TEST_PACKAGE_INSTALL"] = mode
        state, storage = Path(workspace)/"state", Path(workspace)/"storage"
        state.mkdir()
        (storage/"homebrew").mkdir(parents=True)
        filename = "test.fpkg"
        pkg = storage/"homebrew"/filename
        pkg.write_bytes(b"\x7fFIH" + bytes(4092))
        def run():
            return run_service(state,storage,"http://127.0.0.1:1/offline.enc")
        with run() as api:
            token = wait(lambda:api("session"), lambda x:x[0]==200)[1]["token"]
            def call(path, data=None):
                return api(path, token=token, body=data)
            assert call(settings)[1]["installRoute"]=="loopback"
            assert call(settings,{"installRoute":"unsupported"})[0]==400
            assert call(settings,{"installRoute":route})[0]==200
            assert call(settings,{"deletePackages":cleanup})[1]["installRoute"]==route
            assert call("installations",{"action":"review","origin":origin,
                    "storageId":"desktop","filename":filename})[0]==202
            def record():
                return next((r for r in call("installations")[1]["downloads"] if r["origin"]==origin),{})
            receipt = wait(record, lambda x:x.get("state") in ("ready","error"))
            assert receipt["state"]=="ready" and len(receipt["packages"])==1,receipt
            item = receipt["packages"][0]
            assert item["state"]=="ready",item
            action = {"action":"install","downloadId":receipt["id"],"packageId":item["id"]}
            if mode=="hold":
                with ThreadPoolExecutor(2) as pool:
                    assert sorted(pool.map(lambda _:call("installations",action)[0],range(2)))==[202,409]
            else:
                assert call("installations",action)[0]==202
            item = wait(lambda:record()["packages"][0], lambda x:x["stage"]==expected or
                        (x["state"] in ("installed","unconfirmed","error") and x["stage"]!="submitting"))
            assert item["stage"]==expected and item["route"]==route and item["attemptId"],item
            if route=="loopback":
                assert item["bytesServed"]==4,item
            else:
                assert item["bytesServed"]==0,item
            if mode=="reject-code":
                assert item["returnCode"]=="0x80B2150F",item
            assert pkg.exists() == (not cleanup or expected!="completed")
            assert "http://127." not in (state/"installations.json").read_text()
            assert "http://127." not in json.dumps(item)
        if mode=="hold":
            with run() as api:
                token = wait(lambda:api("session"), lambda x:x[0]==200)[1]["token"]
                after=record()["packages"][0]
                assert after["state"]=="unconfirmed" and after["attemptId"]==item["attemptId"],after
                assert call("installations",action)[0]==409
                assert call(settings)[1]["installRoute"]==route
                assert pkg.exists()
        print("Receipt passed",mode,route,expected,flush=True)

for route in ("loopback","direct"):
    case("success",route,"completed",True)
    case("reject-code",route,"rejected",True)
    case("hold",route,"installing")
for mode,stage in [("reject","rejected"),("no-id","accepted without ID"),
                   ("lost","status lost"),("error","failed")]:
    case(mode,"loopback",stage,True)
