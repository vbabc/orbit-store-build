"""Loopback transfers only. No console, provider credentials or downloads."""
import http.server as http
import sys, subprocess, tempfile, threading, time, os, json
from pathlib import Path

MiB = 1024 * 1024
block = bytes(range(251)) * 8192
def data(start, length):
    pos = start % 251
    return (block * (length // len(block) + 2))[pos:pos+length]

class Server(http.ThreadingHTTPServer):
    request_queue_size = 64
    def handle_error(self, request, address):
        if not isinstance(sys.exc_info()[1], (ConnectionError, BrokenPipeError)):
            super().handle_error(request, address)
class Fixture(http.BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    def log_message(self, *args): pass
    def do_GET(self):
        lo, hi = map(int, self.headers['Range'].split('=')[1].split('-'))
        with lock:
            server.active += 1
            server.peak = max(server.active, server.peak)
        try:
            # Deliberately complete later requests before earlier requests.
            time.sleep(.06 if lo % (4*MiB)==0 else .025)
            size = hi + 1 - lo
            self.send_response(206)
            self.send_header('Content-Type','application/octet-stream')
            self.send_header('Content-Length',str(size))
            self.send_header('ETag','"fixture"')
            self.send_header('Content-Range', f'bytes {lo+int(server.bad)}-{hi}/{server.total}')
            self.end_headers()
            self.wfile.write(data(lo,size))
        finally:
            with lock: server.active -= 1

lock = threading.Lock()
server = Server(('127.0.0.1',0),Fixture)
server.active = 0
threading.Thread(target=server.serve_forever,daemon=True).start()
url = 'http://127.0.0.1:%d/sample' % server.server_port
def run(name, count, size, outcome='ok', resume=0, **env):
    with tempfile.TemporaryDirectory() as d:
        part=Path(d)/'part'
        if resume: part.write_bytes(data(0,resume))
        server.total,server.peak,server.bad=size,0,name=='invalid range'
        cmd=[sys.argv[1],url,str(count),str(size),str(resume),str(outcome)]
        result=subprocess.run(cmd,env=dict(os.environ,ORBIT_TEST_WRITER_REJECT_GAPS='1',
            NO_PROXY='*',**env),cwd=d,text=True,stdout=subprocess.PIPE,timeout=40)
        if result.returncode: raise RuntimeError((name,result.returncode,result.stdout))
        rec=json.loads(result.stdout)[0]
        assert rec['peak']<=16*MiB and rec['slot']==0
        if outcome=='ok':
            assert part.stat().st_size==size
            with part.open('rb') as f:
                for start in range(0,size,MiB):
                    assert f.read(MiB)==data(start,min(MiB,size-start))
            assert rec['durable']==size and rec['phase']=='writer-ended'
        else:
            assert rec['durable']==outcome
        if name in ('parallel 8','parallel 16'):
            assert server.peak==count and rec['connections']==count, (server.peak,rec)
        if name=='slow flush': assert rec['stalls']>=1
        if name=='slow disk': assert rec['connections']<count
        print(name,'passed, peak',server.peak,'last limit',rec['connections'],'stalls',rec['stalls'],flush=True)

run('parallel 8',8,35*MiB+51)
run('parallel 16',16,137*MiB+93)
run('resume',16,38*MiB+47,resume=MiB+71)
run('slow disk',16,70*MiB,ORBIT_TEST_WRITER_WRITE_MS='5')
run('slow flush',8,3*MiB,ORBIT_TEST_WRITER_SYNC_MS='1500')
run('failed flush',8,5*MiB,0,ORBIT_TEST_WRITER_FAIL_SYNC_AFTER='0')
run('failed second flush',16,130*MiB,128*MiB,ORBIT_TEST_WRITER_FAIL_SYNC_AFTER='1')
run('disk full',8,10*MiB,0,ORBIT_TEST_WRITER_FAIL_WRITE_AFTER=str(MiB))
run('disconnected',8,4*MiB,0,FAIL_STORAGE='1')
run('invalid range',8,5*MiB,0)
with tempfile.TemporaryDirectory() as d:
    server.bad=False
    server.total=2*MiB
    cmd=[sys.argv[1],url,'8',str(server.total),'0']
    trace=Path(d)/'usb-auto-0.json'
    with subprocess.Popen(cmd+['ok'],cwd=d,env=dict(os.environ,NO_PROXY='*',
                          ORBIT_TEST_WRITER_SYNC_MS='10000')) as worker:
        try:
            for _ in range(100):
                if trace.exists() and json.loads(trace.read_text())['stalled']: break
                time.sleep(.05)
            else: raise AssertionError('No persistent stall sample')
        finally:
            worker.kill()
    subprocess.run(cmd+['previous'],cwd=d,check=True,timeout=5)
    print('interrupted sync and restart passed',flush=True)
server.shutdown()
