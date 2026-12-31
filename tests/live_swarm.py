"""Run a two-worker relay against a parallel Kuda Glimmer server."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

INU = Path(__file__).resolve().parents[1] / "dist/inu"
MODEL = "muse-glimmer-1.5-30b-nvfp4"

# A fresh private directory scopes the coordinator to this run. Atomic rename
# lets each worker observe the other worker's complete message.
COORDINATOR = '''#!/usr/bin/env python3
import json, sys, time
from pathlib import Path

root = Path(__file__).parent
event = json.load(sys.stdin)
name = event["name"]
assert name in ("birch", "cedar")
other = "cedar" if name == "birch" else "birch"
response = {"continue": True}
if event["event"] == "ask":
    value = event["message"].strip()
    assert value in ("17", "26")
    temp = root / (name + ".tmp")
    temp.write_text(value)
    temp.rename(root / name)
    deadline = time.monotonic() + 90
    while not (root / other).exists():
        if time.monotonic() > deadline:
            raise RuntimeError("The other worker never reported its number")
        time.sleep(0.05)
    theirs = (root / other).read_text()
    op = "sum of both numbers" if name == "birch" else "positive difference between both numbers"
    response = {"reply": "The other worker sent " + theirs + ". Compute the " + op +
                " and finish now with only that integer as final."}
with (root / (name + ".jsonl")).open("a") as log:
    print(json.dumps(dict(event, response=response, time=time.time())), file=log)
print(json.dumps(response))
'''


def assign(name):
    prompt = (f"First use /bin/cat to read the file named {name}. Next send the file value to "
              'the coordinator using {"ask":"NUMBER"} replacing NUMBER with just the integer. '
              "Wait for its reply before giving a final answer. Follow its instructions.")
    return subprocess.check_output([INU, "assign", name, "-p", prompt], text=True)


def worker(run, name):
    entry = run["outputs"]["root.inu." + name]
    return json.loads(entry["string"] if "string" in entry else entry["map"]["stdout"]["string"])


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--peer")
parser.add_argument("--reasoning", choices=("auto", "low", "medium", "high", "xhigh"))
args = parser.parse_args()
with tempfile.TemporaryDirectory(prefix="inu-relay-") as folder:
    root = Path(folder)
    project = root / "project"
    project.mkdir()
    for name, number in (("birch", "17"), ("cedar", "26")):
        (project / name).write_text(number + "\n")
    coordinator = root / "coordinator"
    coordinator.write_text(COORDINATOR)
    coordinator.chmod(0o700)
    env = dict(os.environ, HOME=folder, CELLS_STATE_DIR=str(root / "state"))
    cmd = [INU, "swarm", "--trace", "--local", MODEL, "--coordinator", coordinator, "--max-tool-calls", "4"]
    if args.peer:
        cmd.extend(["--peer", args.peer])
    if args.reasoning:
        cmd.extend(["--reasoning", args.reasoning])
    start = time.monotonic()
    proc = subprocess.run(cmd, input=assign("birch") + assign("cedar"), env=env, cwd=project,
                          text=True, capture_output=True)
    events = sorted([json.loads(line) for path in root.glob("*.jsonl")
                     for line in path.read_text().splitlines()], key=lambda event: event["time"])
    assert proc.returncode == 0, (proc.stderr, proc.stdout[:500], events)
    run = json.loads(proc.stdout)
    results = [worker(run, name) for name in ("birch", "cedar")]
    assert run["succeeded"] and [r["output"].strip() for r in results] == ["43", "9"], results
    assert len({r["workspace"] for r in results}) == 2
    traces = {}
    for result in results:
        log = [e for e in events if e["workspace"] == result["workspace"]]
        assert [e["event"] for e in log] == ["start", "tool", "ask", "final"], log
        assert any(e.get("batched_steps", 0) > 0 and e.get("peak_batch", 0) >= 2 for e in log), log
        raw = subprocess.check_output([INU, "session", "trace", result["workspace"]], env=env, text=True)
        traces[result["name"]] = list(map(json.loads, raw.splitlines()))
        assert [t["action"] for t in traces[result["name"]]] == ["tool", "ask", "final"]
    print(json.dumps(dict(traces=traces, run=run["run_id"], seconds=round(time.monotonic() - start, 3),
                          events=events, workers=results), indent=2))
