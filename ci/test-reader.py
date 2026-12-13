"""Run the actual transport above 4 GiB without allocating a large package."""
from concurrent.futures import ThreadPoolExecutor
import ctypes as c
from http.client import HTTPConnection
import os
from pathlib import Path
import socket
import subprocess
import tempfile

with tempfile.TemporaryDirectory() as folder:
    target = Path(folder) / "reader.so"
    subprocess.run(["gcc", "-O2", "-D_FILE_OFFSET_BITS=64", "-shared", "-fPIC", "-pthread",
                    "backend/loopback.c", "backend/listen_guard.c", "backend/http_range.c",
                    "-o", str(target)], check=True)
    lib = c.CDLL(str(target))
    handle, port = c.c_void_p(), c.c_uint16()
    path = "/sample/package.pkg"
    base = 2**32 + 4096
    block = bytes(range(256)) * 256
    pkg = Path(folder) / "sample"
    with pkg.open("wb") as stream:
        stream.write(block)
        stream.seek(base)
        stream.write(block)
    with pkg.open("rb") as stream:
        assert lib.inst_loopback_start(c.byref(handle), stream.fileno(), b"sample",
                                        b"package.pkg", c.byref(port)) == 0
    def get(first, last, expected, status=206):
        conn = HTTPConnection("127.0.0.1", port.value, timeout=5)
        try:
            conn.request("GET", path, headers={"Range": f"bytes={first}-{last}"})
            response = conn.getresponse()
            assert response.status == status, response.status
            assert response.read(len(expected)+1) == expected
        finally:
            conn.close()
    try:
        def read(offset):
            get(base+offset,base+offset+511,block[offset:offset+512])
        with ThreadPoolExecutor(3) as pool:
            list(pool.map(read,[65024,0,777,777,1302,256,1,8302,12345]))
        get("","64",block[-64:])
        get(base+65535,"",block[-1:])
        for first,last in ((base+65536,""),(20,4),("a","b"),(0,"4,20-30")):
            get(first,last,b"",416)
        with socket.create_connection(("127.0.0.1",port.value),timeout=3) as sock:
            sock.sendall(b"GET /sample/package.pkg HTTP/1.1\r\nHost: localhost\r\n\r\n")
            assert sock.recv(16).startswith(b"HTTP/1.1 200")
        read(3)
        pkg.write_bytes(b"changed")
        get(0,2,b"",404)
    finally:
        lib.inst_loopback_stop(handle)
    with socket.socket() as probe:
        assert probe.connect_ex(("127.0.0.1",port.value)) != 0
print("Reader passed sparse 4 GiB, concurrent ranges, EOF, retry, disconnect, changed file and shutdown.")
