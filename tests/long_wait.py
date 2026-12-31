"""Regression check for quiet model turns. Takes about 126 seconds."""
import hashlib
import json
import os
import subprocess
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

inu = Path(__file__).resolve().parents[1] / "dist/inu"


class Delayed(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        assert request["model"] == "delay"
        time.sleep(126)
        body = json.dumps({"choices":[{"message":{"content":'{"final":"still here"}'}}]}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


with tempfile.TemporaryDirectory(prefix="inu-long-") as tmp, HTTPServer(("127.0.0.1", 0), Delayed) as server:
    project = Path(tmp) / "project"
    project.mkdir()
    env = dict(PATH=os.environ["PATH"], TMPDIR=tmp, HOME=tmp, CELLS_STATE_DIR=str(Path(tmp)/"state"),
               INU_PORT=str(server.server_port))
    thread = threading.Thread(target=server.handle_request, daemon=True)
    thread.start()
    start = time.monotonic()
    response = subprocess.check_output([inu, "--local","delay","--json","-p","quiet turn"],
                                       text=True, cwd=project, env=env, timeout=180)
    elapsed = time.monotonic() - start
    result = json.loads(response)
    assert result["exit_code"] == 0 and result["output"] == "still here" and elapsed >= 126
    print(json.dumps(dict(check="scripted silent loopback model", seconds=round(elapsed,2),
                          sha256=hashlib.sha256(inu.read_bytes()).hexdigest(), result=result)))
