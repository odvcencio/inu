"""Ask Glimmer to search a file without specifying a language or tool."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile

INU = Path(__file__).resolve().parents[1] / "dist/inu"
MODEL = "muse-glimmer-1.5-30b-nvfp4"
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--peer")
args = parser.parse_args()

with tempfile.TemporaryDirectory(prefix="inu-script-") as folder:
    root = Path(folder)
    project = root / "project"
    project.mkdir()
    expected = ["ERROR orange-53", "ERROR kiwi-27"]
    (project / "events.log").write_text(f"OK a\n{expected[0]}\nOK b\n{expected[1]}")
    env = dict(os.environ, HOME=folder, CELLS_STATE_DIR=str(root / "state"))
    cmd = [INU, "run", "--json", "--local", MODEL, "--trace", "--max-tool-calls", "6"]
    if args.peer:
        cmd.extend(["--peer", args.peer])
    prompt = "Search events.log for lines containing ERROR and give only the complete matching lines, in order."
    job = json.dumps(dict(name="larch", prompt=prompt)) + "\n"
    reply = subprocess.check_output(cmd, input=job, cwd=project, env=env, text=True)
    result = json.loads(reply)
    sid = result["workspace"]

    def inspect(*argv):
        return subprocess.check_output(argv, cwd=project, env=env, text=True)

    steps = list(map(json.loads, inspect(INU, "session", "export", sid).splitlines()))
    scripts = [step for step in steps if "kuda" in step]
    assert any(s["exit_code"] == 0 and s["output"].splitlines() == expected for s in scripts), steps
    assert result["output"].splitlines() == expected, result
    trace = list(map(json.loads, inspect(INU, "session", "trace", sid).splitlines()))
    assert any(t["action"] == "kuda" for t in trace), trace
    diff = inspect("cells", "ws", "diff", sid)
    assert "added=0 modified=0 deleted=0" in diff, diff
    print(json.dumps(dict(prompt=prompt, steps=steps, trace=trace, diff=diff), indent=2))
