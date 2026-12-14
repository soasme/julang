import json
import os
import sys

USAGE = "usage: tally add <n> | tally runs\n"
state = {"total": 0}
if os.path.exists("tally.json"):
    state = json.load(open("tally.json"))
runs = state.pop("runs", 0) if "--keep-runs" in sys.argv else 0
args = [a for a in sys.argv[1:] if a != "--keep-runs"]


def done(code, out="", err=""):
    if "--keep-runs" in sys.argv:
        state["runs"] = runs
    json.dump(state, open("tally.json", "w"))
    sys.stdout.buffer.write(out.encode())
    sys.stderr.buffer.write(err.encode())
    sys.exit(code)


if len(args) == 2 and args[0] == "add":
    if not args[1] or not all(c in "0123456789" for c in args[1]):
        done(64, err=f"not a number: {args[1]}\n")
    state["total"] += int(args[1])
    runs += 1
    done(0, out=f"total {state['total']}\n")
if args == ["runs"]:
    done(1) if runs == 0 else done(0, out=str(runs))
done(64, err=USAGE)
