"""Opt-in model exercise using Inu's line protocol and a synthetic project."""
import argparse
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler


class Direct(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


parser = argparse.ArgumentParser()
parser.add_argument("--host", default="127.0.0.1")
parser.add_argument("--port", type=int, default=11434)
parser.add_argument("--model", required=True)
args = parser.parse_args()
ip = ipaddress.IPv4Address(args.host)
if not (ip.is_loopback or ip in ipaddress.ip_network("100.64.0.0/10")):
    parser.error("Choose a loopback or tailnet address")
endpoint = f"http://{ip}:{args.port}/v1/chat/completions"
client = build_opener(ProxyHandler({}), Direct())
inu = Path(__file__).resolve().parents[1] / "dist/inu"
system = """You are a coding agent driving Inu. The JSON input contains the original prompt and
completed steps in a persistent offline Cells workspace. Only use files in this toy directory.
Return exactly ONE compact JSON object per turn, no markdown. For one tool use
{"argv":["/bin/cat","counter.py"]} or {"argv":["/bin/sh","-c","..."]}.
Use absolute program paths. Python is /usr/bin/python3. Inspect the code, reproduce the
failure, edit only counter.py, run the checks again. After success return {"final":"brief report"}."""
prompt = "Fix the count_runs function in counter.py so /usr/bin/python3 check.py passes. Verify it."

def emit(**event):
    print(json.dumps(event, ensure_ascii=False), flush=True)


with tempfile.TemporaryDirectory(prefix="inu-live-") as tmp:
    root = Path(tmp)
    project = root / "toy"
    project.mkdir()
    source = "def count_runs(items):\n    return len(set(items))\n"
    (project / "counter.py").write_text(source)
    checks = """from counter import count_runs
for seq, expected in [([], 0), ([4], 1), ([1, 1, 2, 1], 3), ('abbba', 3)]:
    actual = count_runs(seq)
    assert actual == expected, (seq, expected, actual)
print('four checks passed')
"""
    (project / "check.py").write_text(checks)
    env = dict(PATH=os.environ["PATH"], HOME=tmp, TMPDIR=tmp, CELLS_STATE_DIR=str(root/"state"))
    assignment = subprocess.check_output([inu, "assign", "birch", "-p", prompt], cwd=project, env=env, text=True)
    emit(sha256=hashlib.sha256(inu.read_bytes()).hexdigest(), model=args.model, assignment=json.loads(assignment))
    agent = subprocess.Popen([inu, "run", "--stdio", "--max-tool-calls", "10", "--timeout-ms", "15000"],
                             env=env, cwd=project, text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    try:
        agent.stdin.write(assignment)
        agent.stdin.flush()
        for turn in range(12):
            state = json.loads(agent.stdout.readline())
            if "exit_code" in state:
                emit(result=state)
                assert agent.wait(timeout=5) == 0
                break
            if state["steps"]:
                emit(observation=state["steps"][-1])
            # Share only the synthetic assignment and its tool results.
            history = {k: state[k] for k in ("name","prompt","steps")}
            body = {"model":args.model, "stream":False, "temperature":0, "max_tokens":1024,
                    "messages":[{"role":"system","content":system},
                                {"role":"user","content":json.dumps(history)}]}
            request = Request(endpoint, data=json.dumps(body).encode(), headers={"Content-Type":"application/json"})
            start = time.monotonic()
            with client.open(request, timeout=None) as response:
                reply = json.load(response)
            action = reply["choices"][0]["message"]["content"].strip()
            emit(turn=turn+1, model=reply.get("model"), seconds=round(time.monotonic()-start, 2),
                 tokens=reply.get("usage",{}).get("total_tokens"), reply=action)
            agent.stdin.write(json.dumps(json.loads(action))+"\n")
            agent.stdin.flush()
        else:
            raise RuntimeError("fixture exceeded its request allowance")
    finally:
        agent.stdin.close()
        if agent.poll() is None:
            agent.terminate()
            agent.wait(timeout=5)

    workspace = state["workspace"]
    def cell(*cmd):
        return subprocess.check_output(["cells","ws","run","--tier=1","--min-tier=1","--network=none",
            "--timeout","15000",workspace,"--",*cmd],env=env,cwd=project,text=True)
    assert cell("/bin/cat","check.py") == checks
    assert (project / "counter.py").read_text() == source
    assert cell("/bin/cat","counter.py") != source
    verify = cell("/usr/bin/python3","-B","-c",
                  "from counter import count_runs; assert count_runs([1,2,2,1,1,3,1])==5; print('held-out check passed')")
    emit(verified=cell("/usr/bin/python3","-B","check.py").strip(), independent=verify.strip(),
         changed=cell("/bin/cat","counter.py"), original_unchanged=True)
