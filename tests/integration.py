"""Exercise the built Inu binary with real Cells and Eusocia, plus scripted model replies."""
import hashlib
import json
import os
import subprocess
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INU = ROOT / "dist/inu"


def call(*args, data="", code=0, env=None):
    done = subprocess.run(args, cwd=project, input=data, text=True, capture_output=True,
                          timeout=30, env=env or config)
    assert done.returncode == code, (args, done.returncode, done.stderr, done.stdout[:400])
    return done.stdout


def check(label, **details):
    print(json.dumps(dict(check=label, **details), ensure_ascii=False), flush=True)


def task(name, prompt, *options):
    return call(INU, "assign", name, *options, data=prompt)


def script(name, body):
    path = scratch / name
    path.write_text("#!/bin/sh\nset -eu\n" + body + "\n")
    path.chmod(0o700)
    return str(path)


def worker(report, name):
    # The two Eusocia releases expose a worker's stdout in different places.
    node = report["outputs"]["root.inu." + name]
    raw = node["string"] if "string" in node else node["map"]["stdout"]["string"]
    return json.loads(raw)


GLIMMER = "muse-glimmer-1.5-30b-nvfp4"


class Chat(BaseHTTPRequestHandler):
    requests = []

    def log_message(self, *_):
        pass

    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        assert self.path == "/v1/chat/completions" and req["model"] in ("fixture", GLIMMER)
        history = json.loads(req["messages"][-1]["content"])
        self.requests.append(history)
        assert req.get("share_system_prompt", False) == (req["model"] == GLIMMER)
        if req["model"] == GLIMMER:
            system, user = req["messages"]
            assert system["role"] == "system" and user["role"] == "user"
            assert history["workspace"] not in system["content"]
            assert req["prompt_cache_key"] == history["workspace"]
            if history["prompt"] == "auto recovery":
                last = history["steps"][-1] if history["steps"] else {}
                assert req.get("reasoning_effort") == ("medium" if last.get("exit_code") else None)
            else:
                assert req["reasoning_effort"] == "medium"

        if history["prompt"] == "coordinate":
            assert history["coordinator"]
            steps = history["steps"]
            if len(steps) == 1:
                assert steps == [{"user": "inspect input"}]
                reply = {"argv": ["/bin/cat", "input"]}
            elif len(steps) == 3:
                assert steps[-1] == {"user": "ask for a label"}
                reply = {"ask": "which label?"}
            elif len(steps) == 5:
                assert steps[-2] == {"ask": "which label?"}
                reply = {"final": steps[-1]["user"]}
            else:
                assert len(steps) == 7 and steps[-2] == {"proposal": "tentative"}
                reply = {"final": steps[-1]["user"]}
        elif history["prompt"] == "auto recovery":
            reply = [{"argv": ["/bin/false"]}, {"argv": ["/bin/true"]}, {"final":"recovered"}][len(history["steps"])]
        elif history["prompt"] == "find the failure":
            reply = {"final": "observed"} if history["steps"] else {"argv": ["/bin/cat", "build.txt"]}
        elif history["steps"]:
            reply = {"final": history["steps"][-1]["output"]}
        else:
            reply = {"argv": ["/bin/cat", "input"]}
        choice = {"message": {"content": json.dumps(reply)}, "finish_reason": "stop"}
        choices = [choice]
        if history["prompt"] == "cut short":
            choice["finish_reason"] = "length"
        if history["prompt"] == "two choices":
            choices.append(choice)
        if history["prompt"] == "broken":
            choice["message"]["content"] = '{"argv":["/bin/cat"'
        payload = {"choices": choices}
        if history["prompt"] == "auto recovery":
            assert req["glimmer_trace"] is True
            payload["glimmer_trace"] = [{"phase": "prefill", "tokens": 5, "elapsed_ms": 17,
                                          "extra": "omit this field"}]
            payload["timings"] = {"prefill_ms": 17, "reasoning_ms": 35, "answer_ms": 9}
        response = json.dumps(payload).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(response)))
        self.end_headers()
        self.wfile.write(response)


with tempfile.TemporaryDirectory(prefix="inu-check-") as temp:
    scratch = Path(temp)
    project = scratch / "project"
    project.mkdir()
    (project / "input").write_text("original\n")
    state = scratch / "state"
    config = dict(os.environ, CELLS_STATE_DIR=str(state), INU_HARNESS="/bin/cat",
                  TMPDIR=temp, HOME=temp)
    check("build", sha256=hashlib.sha256(INU.read_bytes()).hexdigest(),
          cells=call("cells", "version").strip(), eusocia=call("eusocia", "version").strip())
    prompt = '犬 "\\$" ${literal}\n$(touch unexpected)\n'
    first = task("birch", prompt)
    assert json.loads(first) == {"name": "birch", "prompt": prompt}
    assert call(INU, "run", data=first) == prompt
    assert call(INU, data="x" * 8192) == "x" * 8192
    call(INU, data="x" * 8193, code=2)
    check("literal pipe and byte limit", prompt=prompt, max_bytes=8192)

    second = task("cedar", "review", "--after", "birch")
    start = set(state.iterdir())
    for bad in [first + first, second + first, first + "broken", "",
                '{"name":"a","prompt":"x","network":"host"}',
                '{"name":"a","prompt":"x","name":"b"}']:
        call(INU, "swarm", data=bad, code=2)
    call(INU, "run", data=second, code=2)
    call(INU, "assign", "../bad", "-p", "x", code=2)
    assert set(state.iterdir()) == start
    check("invalid batches rejected before dispatch", new_workspaces=0)

    job = task("oak", "make a change")
    actions = [{"argv": ["/bin/sh", "-c", 'echo "$INU_AGENT" > change']},
               {"argv": ["/bin/cat", "change"]}, {"final": "verified"}]
    with subprocess.Popen([INU, "run", "--stdio"], cwd=project, env=config, text=True,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as session:
        session.stdin.write(job)
        session.stdin.flush()
        for i, action in enumerate(actions):
            history = json.loads(session.stdout.readline())
            assert len(history["steps"]) == i
            session.stdin.write(json.dumps(action) + "\n")
            session.stdin.flush()
        result = json.loads(session.stdout.readline())
        assert session.wait(timeout=5) == 0 and result["output"] == "verified"
    assert history["steps"][-1]["output"] == "oak\n"
    diff = call("cells", "ws", "diff", result["workspace"])
    assert "A change" in diff and not (project / "change").exists()
    check("interactive tool loop", steps=history["steps"], diff=diff.strip(), source_changed=False)

    invalid = job + '{"argv":["/bin/true"],"final":"ambiguous"}\n'
    call(INU, "run", "--stdio", data=invalid, code=2)
    done = '{"final":"done"}\n'
    snippet = 'let data = fs.mmap_ro("input")?\ndefer fs.munmap(data)\nprintln("{}$(touch unexpected)", data.as_str())'
    action = json.dumps({"kuda": snippet}) + "\n"
    lines = call(INU, "run", "--stdio", data=job + action + done).splitlines()
    step = json.loads(lines[1])["steps"][0]
    assert step == {"kuda": snippet, "exit_code": 0, "output": "original\n$(touch unexpected)\n"}, step
    diff = call("cells", "ws", "diff", json.loads(lines[-1])["workspace"])
    assert "unexpected" not in diff and ".inu-script" not in diff and "script.kd" not in diff, diff
    for mode in ("plan", "review"):
        call(INU, mode, "-p", "inspect input", "--stdio", data=action, code=2)
    for bad in ({"kuda": ""}, {"kuda": "x\0y"}, {"kuda": snippet, "final": "done"}):
        call(INU, "run", "--stdio", data=job + json.dumps(bad) + "\n", code=2)
    bodies = ['println("context.txt")', 'let (a, b) = text.Cut(b"a:b", 58) ?? (b"", b"")\nprintln("{}", b.as_str())',
              'pkg demo\nfunc main() -> i32 uses /io/stdout:wo {\n    println("complete")\n    return 0\n}']
    scripts = "".join(json.dumps({"kuda": body}) + "\n" for body in bodies)
    lines = call(INU, "run", "--stdio", data=job + scripts + done).splitlines()
    steps = json.loads(lines[-2])["steps"]
    assert [(s["exit_code"], s["output"]) for s in steps] == [(0, "context.txt\n"), (0, "b\n"), (0, "complete\n")], steps
    lines = call(INU, "run", "--stdio", data=job + action + done,
                 env=dict(config, INU_KUDA="./kuda")).splitlines()
    failed = json.loads(lines[1])["steps"][0]
    assert failed["exit_code"] == 127 and "INU_KUDA" in failed["output"]
    check("Kuda script runs in the workspace without shell interpolation or staged files in its diff")
    step = '{"argv":["/bin/true"]}\n'
    write = json.dumps({"argv":["/bin/sh","-c","echo one >> once"]}) + "\n"
    paused = call(INU, "run", "--stdio", "--max-tool-calls", "1",
                  data=job+write+step, code=125)
    sid = json.loads(paused.splitlines()[-1])["workspace"]
    assert sid in call(INU,"session","list").splitlines()
    resumed = call(INU, "resume", sid, "--stdio", data='{"argv":["/bin/cat","once"]}\n'+done)
    assert json.loads(resumed.splitlines()[1])["steps"][-1]["output"] == "one\n"
    assert not (project/"once").exists()
    check("operator limit paused and resumed", workspace=sid, lines_written=1)

    # A lost controller can reconnect, even after the original process is killed.
    with subprocess.Popen([INU,"run","--stdio"], cwd=project, env=config, text=True,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
        proc.stdin.write(job+write)
        proc.stdin.flush()
        sid = json.loads(proc.stdout.readline())["workspace"]
        assert json.loads(proc.stdout.readline())["steps"][0]["exit_code"] == 0
        call(INU,"resume",sid,"--stdio",data=done,code=2)
        proc.kill()
        proc.wait(timeout=5)
    resumed = call(INU,"resume",sid,"--stdio",data=done)
    assert len(json.loads(resumed.splitlines()[0])["steps"]) == 1
    (state/sid/"inu.pending").write_text(step)
    call(INU,"resume",sid,"--stdio",data=done,code=2)
    call(INU,"resume",sid,"--stdio","--ack-pending",data=done)
    log = call(INU,"session","export",sid)
    assert "interrupted" in log and log.count("echo one") == 1
    check("session lock, process kill recovery and uncertain tool refusal", workspace=sid)

    large = json.dumps({"argv":["/bin/sh","-c","printf '%060000d' 1"]}) + "\n"
    lines = call(INU, "run", "--stdio", data=job + large * 12 + done).splitlines()
    last = json.loads(lines[-2])
    assert last["earlier_steps_omitted"] and last["prompt"] == "make a change"
    saved = call(INU,"session","export",last["workspace"])
    outputs = [json.loads(row)["output"] for row in saved.splitlines() if '"argv"' in row]
    assert len(outputs) == 12 and all(len(o) == 60000 for o in outputs)
    check("large history retained across context rollover", calls=len(outputs), journal_bytes=len(saved),
          recent_calls=len(last["steps"]), result=json.loads(lines[-1])["output"])

    refused = call(INU,"review","-p","CLI","--stdio",data=write,code=2)
    assert "allow only" in json.loads(refused.splitlines()[-1])["output"]
    plan = call(INU,"plan","-p","add a marker","--stdio",data=done)
    sid = json.loads(plan.splitlines()[-1])["workspace"]
    assert json.loads(plan.splitlines()[0])["mode"] == "plan"
    # Rejected completion must not be saved as an accepted answer.
    result = call(INU,"execute",sid,"--stdio","--verify","test -f once",data=done,code=2)
    assert json.loads(result.splitlines()[1])["steps"][-2]["exit_code"] == 1
    result = call(INU,"resume",sid,"--stdio",data=write+done)
    assert json.loads(result.splitlines()[-1])["exit_code"] == 0
    log = [json.loads(row) for row in call(INU,"session","export",sid).splitlines()]
    assert [e["exit_code"] for e in log if e.get("verification")] == [1,0]
    check("review tool restriction and saved plan with persistent verification", verification=[1,0])

    model = script("model", """if grep -q '"steps":\\[\\]' ; then
    echo '{"argv":["/bin/cat","input"]}'
else
    echo '{"final":"checked"}'
fi""")
    assert call(INU, "run", "--model", model, data=job) == "checked"
    check("scripted in-cell adapter", answer="checked")
    chat = script("chat", """echo '{"final":"ok"}'""")
    answers = [json.loads(line) for line in call(INU,"chat","--model",chat,"--json",
               data="first question\nfollow up\n/quit\n").splitlines() if line]
    assert len(answers) == 2 and answers[0]["workspace"] == answers[1]["workspace"]
    assert "follow up" in call(INU,"session","export",answers[0]["workspace"])
    check("plain chat retains session", replies=len(answers))
    with ThreadingHTTPServer(("127.0.0.1", 0), Chat) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            local = dict(config, INU_PORT=str(server.server_port))
            answer = call(INU, "--local", "fixture", "-p", "read input", env=local)
            assert answer == "original\n" and len(Chat.requests) == 2
            check("scripted loopback chat", turns=len(Chat.requests), answer=answer)
            # These replies fail at different boundaries. A provider length
            # stop can leave valid JSON, multiple choices leave an ambiguous
            # decision, and a broken message fails the action parser.
            for scenario, status in (("cut short", 125), ("two choices", 125), ("broken", 2)):
                before = len(Chat.requests)
                result = json.loads(call(INU, "--local", "fixture", "--json", "-p", scenario,
                                         env=local, code=status))
                assert len(Chat.requests) == before + 1
                log = call(INU, "session", "export", result["workspace"])
                assert "/bin/cat" not in log and "original" not in log
            check("truncated or ambiguous model action", tools_executed=0)
            recovered = subprocess.run([INU, "--local", GLIMMER, "--reasoning", "auto", "--progress", "--trace",
                                        "-p", "auto recovery"], cwd=project, env=local, text=True,
                                       capture_output=True, timeout=30, check=True)
            assert recovered.stdout == "recovered"
            assert recovered.stderr.count("Glimmer prefill 17 ms, reasoning 35 ms, answer 9 ms") == 3
            workspace = recovered.stderr.split("inu: session ")[1].splitlines()[0]
            trace = call(INU, "session", "trace", workspace)
            turns = list(map(json.loads, trace.splitlines()))
            assert [t["action"] for t in turns] == ["tool", "tool", "final"]
            assert [t["effort"] for t in turns] == ["default", "medium", "default"]
            assert "omit this field" not in trace and "auto recovery" not in trace
            assert "elapsed_ms" not in call(INU, "session", "export", workspace)
            call(INU, "--local", "fixture", "--trace", "-p", "wrong model", code=2)
            check("separate per-turn phase trace", turns=len(turns))
            check("auto reasoning", sequence=["direct", "medium", "direct"])
            coordinator = scratch / "coordinator"
            coordinator.write_text("""#!/usr/bin/env python3
import json, sys
from pathlib import Path
event = json.load(sys.stdin)
agent, kind = event["name"], event["event"]
with Path(__file__).with_name(agent + ".events").open("a") as log:
    print(json.dumps(event), file=log)
if kind == "start":
    print(json.dumps({"reply": "inspect input"}))
elif kind == "tool":
    assert event["exit_code"] == 0 and event["message"] == "/bin/cat"
    print(json.dumps({"reply": "ask for a label"}))
elif kind == "ask":
    assert event["message"] == "which label?"
    print(json.dumps({"reply": "tentative"}))
elif event["message"] == "tentative":
    print(json.dumps({"reply": agent + " approved"}))
else:
    assert event["message"] == agent + " approved"
    print(json.dumps({"continue": True}))
""")
            coordinator.chmod(0o700)
            pair = task("birch", "coordinate") + task("cedar", "coordinate")
            run = json.loads(call(INU, "swarm", "--local", "fixture", "--coordinator", coordinator,
                                  data=pair, env=local))
            assert run["succeeded"]
            for name in ("birch", "cedar"):
                result = worker(run, name)
                assert result["output"] == name + " approved"
                events = list(map(json.loads, (scratch / (name + ".events")).read_text().splitlines()))
                assert [e["event"] for e in events] == ["start", "tool", "ask", "final", "final"]
                assert all(e["workspace"] == result["workspace"] for e in events)
                log = call(INU, "session", "export", result["workspace"])
                assert '"ask":"which label?"' in log and '"proposal":"tentative"' in log
            check("two-way worker questions and coordinator revisions", workers=2)
            bad = script("bad-coordinator", """echo '{"reply":"x","continue":true}'""")
            call(INU, "run", "--local", "fixture", "--coordinator", bad, data=first, env=local, code=125)
            call(INU, "swarm", "--harness", "/bin/cat", "--coordinator", coordinator, data=first, code=2)
            call(INU, "swarm", "--local", "fixture", "--coordinator", "./untrusted", data=first, code=2)
            check("invalid coordinator settings and ambiguous replies fail closed")
            log = "start:" + "犬" * 18000 + ":failed at line 372"
            (project / "build.txt").write_text(log)
            cfg = ("--local", GLIMMER, "--reasoning", "medium", "--json")
            reply = json.loads(call(INU, *cfg, "-p", "find the failure", env=local))
            step = Chat.requests[-1]["steps"][-1]
            assert step["output"].startswith("start:") and step["output"].endswith("failed at line 372")
            assert 50000 < step["output_omitted_bytes"] < 54000
            assert step["argv"] == ["/bin/cat", "build.txt"] and step["exit_code"] == 0
            records = call(INU, "session", "export", reply["workspace"]).splitlines()
            assert json.loads(records[1])["output"] == log
            check("short model evidence and complete journal", omitted=step["output_omitted_bytes"])
            session = reply["workspace"]
            updates = json.dumps({"argv": ["/bin/cat", "build.txt"]}) + "\n"
            call(INU, "resume", session, "--stdio", "-p", "keep this follow-up", data=updates*6+done)
            call(INU, "resume", session, *cfg, env=local)
            assert Chat.requests[-1]["earlier_steps_omitted"]
            assert Chat.requests[-1]["steps"][0] == {"user":"keep this follow-up"}
            check("latest follow-up survives tool rollover")
        finally:
            server.shutdown()
            thread.join()

    for peer in ("example.test:8421", "100.63.1.1:1", "100.128.1.1:1", "100.64.1.256:2",
                 "100.064.0.1:80", "100.64.0.1:0", "100.64.1.1:65536", "100.64.1.1:8/path",
                 "100.64.1:80", "100.64.1.1:1\\n", "100.64.1.1:1:2"):
        call(INU, "swarm", "--emit", "--local", "fixture", "--peer", peer, data=first, code=2)
    peer = "100.64.0.1:8421"
    call(INU, "run", "--stdio", "--peer", peer, data=first, code=2)
    call(INU, "run", "--stdio", "--reasoning", "high", data=first, code=2)
    call(INU, "run", "--local", GLIMMER, "--reasoning", "invalid", data=first, code=2)
    private = call(INU, "swarm", "--emit", "--local", GLIMMER, "--peer", peer,
                   "--reasoning", "low", data=first + second)
    assert private.count('"--reasoning", "low"') == 2
    assert private.count('"--peer", "100.64.0.1:8421"') == 2
    (scratch / "private.eus").write_text(private)
    call("eusocia","check",scratch / "private.eus")
    check("explicit tailnet peer propagated to workers", workers=2)
    recipe = call(INU, "swarm", "--emit", data=first + second)
    assert "timeout = 0ms" in recipe
    custom = call(INU, "swarm", "--emit", "--worker-timeout-ms", "93000", data=first)
    assert "timeout = 93000ms" in custom
    assert "after birch" in recipe and "touch unexpected" not in recipe
    (scratch / "jobs.eus").write_text(recipe)
    call("eusocia", "check", scratch / "jobs.eus")
    report = json.loads(call(INU, "swarm", data=first + second))
    a, b = worker(report, "birch"), worker(report, "cedar")
    assert report["succeeded"] and a["workspace"] != b["workspace"]
    assert a["output"] == prompt and b["output"] == "review"
    assert not (project / "unexpected").exists()
    check("Eusocia ordered swarm", workers=[a, b], run=report["run_id"])
    failed = json.loads(call(INU, "swarm", "--harness", "/bin/false", data=first + second, code=1))
    assert not failed["succeeded"] and "root.inu.cedar" not in failed["outputs"]
    check("failed prerequisite", status=failed["status"], dependent_ran=False)

    # Simulate an unavailable backend without replacing the host installation.
    blocked = scratch / "blocked"
    blocked.mkdir()
    (blocked / "cells").symlink_to("/bin/false")
    sentinel = script("sentinel", 'touch unexpected')
    call(INU, "--harness", sentinel, "-p", "test", env=dict(config, PATH=str(blocked)), code=1)
    assert not (project / "unexpected").exists()
    check("Cells unavailable", host_fallback=False)
