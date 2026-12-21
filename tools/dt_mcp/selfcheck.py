"""End-to-end check of the Dirt Town MCP server over stdio.

Run: <python> tools\\dt_mcp\\selfcheck.py
Starts server.py, calls every tool, prints PASS/FAIL/SKIP per step, exit code 1 on any FAIL.
Needs the Dirt Town game files (DT_GAME_DIR). Optional inputs are skipped when missing:
Blender for render_turnaround, BeamNG files for jbeam_wheels, a format 2 mod folder for mod_check.
Writes only into work\\dt_mcp_out\\selfcheck.
"""
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PY = str(ROOT / "tools" / "python" / "python.exe")
if not Path(PY).is_file():
    PY = sys.executable
OUT = "work/dt_mcp_out/selfcheck"
DEFAULT_BLENDER = r"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe"

(ROOT / OUT).mkdir(parents=True, exist_ok=True)


def have_blender():
    return Path(os.environ.get("DT_BLENDER") or DEFAULT_BLENDER).is_file() or bool(shutil.which("blender"))


proc = subprocess.Popen([PY, str(HERE / "server.py")], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", cwd=str(ROOT))
_id = 0
results = []


def send(msg):
    proc.stdin.write(json.dumps(msg) + "\n")
    proc.stdin.flush()


def rpc(method, params=None, notify=False):
    global _id
    if notify:
        send({"jsonrpc": "2.0", "method": method, "params": params or {}})
        return None
    _id += 1
    send({"jsonrpc": "2.0", "id": _id, "method": method, "params": params or {}})
    line = proc.stdout.readline()
    if not line:
        raise RuntimeError("server closed stdout; stderr:\n" + proc.stderr.read())
    return json.loads(line)


def call(name, args):
    r = rpc("tools/call", {"name": name, "arguments": args})
    return r["result"]


def text_of(res):
    return "\n".join(c.get("text", "") for c in res["content"] if c["type"] == "text")


def step(label, ok, note=""):
    results.append(ok)
    print("%s  %s%s" % ("PASS" if ok else "FAIL", label, ("  -- " + note) if note else ""))


def skip(label, why):
    print("SKIP  %s  -- %s" % (label, why))


def check(label, name, args, want, images=0, allow_error=False):
    t0 = time.time()
    res = call(name, args)
    txt = text_of(res)
    imgs = [c for c in res["content"] if c["type"] == "image"]
    ok = (want in txt) and (len(imgs) == images) and (allow_error or not res["isError"])
    note = "%.1fs" % (time.time() - t0)
    if not ok:
        note += " | " + txt.replace("\n", " | ")[:400]
    step("%s: %s" % (label, name), ok, note)
    return txt


try:
    r = rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                           "clientInfo": {"name": "selfcheck", "version": "0"}})
    step("initialize", r.get("result", {}).get("serverInfo", {}).get("name") == "dirt-town-mods")
    rpc("notifications/initialized", notify=True)
    r = rpc("ping")
    step("ping", r.get("result") == {})

    r = rpc("tools/list")
    names = [t["name"] for t in r["result"]["tools"]]
    want = ["stock_list", "stock_get", "stock_parts", "mesh_info", "mesh_toobj", "mesh_obj", "walk_make", "walk_rehash",
            "walk_check", "mod_check", "jbeam_wheels", "mesh_lint", "render_turnaround"]
    step("tools/list has all 13 tools", all(w in names for w in want), ", ".join(names))
    for t in r["result"]["tools"]:
        if t["inputSchema"].get("type") != "object":
            step("schema object: " + t["name"], False)

    check("stock list", "stock_list", {"pattern": "machines/hooklift"}, "hooklift.mesh")
    check("stock get", "stock_get", {"pattern": "machines/truck.mesh"}, "work/game_ref/machines/truck.mesh")
    check("stock get (hooklift)", "stock_get", {"pattern": "machines/hooklift.mesh"}, "work/game_ref/machines/hooklift.mesh")
    sp = check("stock parts (truck)", "stock_parts", {"mesh": "truck"}, "58 parts")
    step("stock parts: truck lists wheel_fl and cab_wheel", "wheel_fl" in sp and "cab_wheel" in sp)
    check("stock parts (hooklift)", "stock_parts", {"mesh": "machines/hooklift.mesh"}, "tip_frame")
    check("mesh info (stock)", "mesh_info", {"mesh": "work/game_ref/machines/hooklift.mesh"}, "96 parts")
    check("mesh toobj", "mesh_toobj", {"mesh": "work/game_ref/machines/truck.mesh", "obj": OUT + "/truck.obj"}, "wrote")
    check("mesh obj with stock class", "mesh_obj",
          {"obj": OUT + "/truck.obj", "mesh": OUT + "/truck_rt.mesh", "like": "truck",
           "pivot": {"wheel_fl": [0.835, 0.49, 1.9235]}}, "wrote")
    check("walk make", "walk_make",
          {"mesh": OUT + "/truck_rt.mesh", "box": ["wheel_fl", "wheel_fr", "wheel_rl", "wheel_rr"],
           "offset": [0.0, -0.91, 0.26], "cell": 0.5}, "boxes")
    check("walk check", "walk_check", {"folder": OUT}, "ok")
    check("walk rehash", "walk_rehash",
          {"mesh": OUT + "/truck_rt.mesh", "walk": OUT + "/truck_rt.walk.toml"}, "->")
    lt2 = check("mesh lint (stock hooklift)", "mesh_lint",
                {"mesh": "work/game_ref/machines/hooklift.mesh", "stock_class": "hooklift"}, "mesh lint:")
    step("mesh lint: stock vs itself has no FAIL", "FAIL  " not in lt2,
         [ln for ln in lt2.splitlines() if ln.startswith("FAIL")][:3])

    dahoe = "Useable Models/Trucks/dahoe_bogger_hoe/dahoe_bogger_hoe.mesh"
    if (ROOT / dahoe).is_file():
        lt = check("mesh lint (dahoe vs truck)", "mesh_lint", {"mesh": dahoe, "stock_class": "truck"}, "mesh lint:")
        step("mesh lint: no FAIL on the finished dahoe mesh", "FAIL  " not in lt,
             [ln for ln in lt.splitlines() if ln.startswith("FAIL")][:3])
    else:
        skip("mesh lint (dahoe vs truck)", "no finished dahoe mesh in this workspace")

    if (ROOT / "Dirt-Town-Mods/hellhopper").is_dir():
        check("mod check", "mod_check", {"folder": "Dirt-Town-Mods/hellhopper"}, "mod check: OK")
    else:
        skip("mod check", "no Dirt-Town-Mods/hellhopper folder in this workspace")

    if (ROOT / "work/dahoe/src/vehicles/dahoebbcustoms").is_dir():
        w = check("jbeam wheels (dahoe)", "jbeam_wheels",
                  {"folder": "work/dahoe/src/vehicles/dahoebbcustoms", "config": "BoggerHoe.pc"}, "wheel_fl")
        step("jbeam wheels: front left centre x 1.0300 z 1.4585",
             "Dirt Town mesh (x 1.0300, y 0.5431, z 1.4585)" in w,
             "expected from build_dahoe.py X_L 1.03, WY_F -1.45847")
        step("jbeam wheels: front right centre x -1.0500 z 1.4585 (mirrored hub + offset)",
             "Dirt Town mesh (x -1.0500, y 0.5431, z 1.4585)" in w,
             "expected from build_dahoe.py X_R -1.05")
    else:
        skip("jbeam wheels (dahoe)", "no work/dahoe BeamNG folder in this workspace")
    if (ROOT / "work/sammy/src/vehicles/BBSammyMegaTruck").is_dir():
        w2 = check("jbeam wheels (sammy)", "jbeam_wheels",
                   {"folder": "work/sammy/src/vehicles/BBSammyMegaTruck", "config": "BBSammyMegaTruck.pc"}, "wheel_fl")
        step("jbeam wheels: sammy front left centre x 1.1300 z 1.5702",
             "Dirt Town mesh (x 1.1300, y 0.7099, z 1.5702)" in w2)
    else:
        skip("jbeam wheels (sammy)", "no work/sammy BeamNG folder in this workspace")

    if have_blender():
        check("render turnaround", "render_turnaround",
              {"mesh": OUT + "/truck_rt.mesh", "views": ["front_left", "left"], "width": 480, "height": 320},
              "rendered 2 view(s)", images=2)
    else:
        skip("render turnaround", "Blender not found (set DT_BLENDER)")

    r = call("mesh_info", {"mesh": "no/such/file.mesh"})
    step("missing file is a clean tool error", r["isError"] and "not found" in text_of(r), text_of(r)[:80])
finally:
    try:
        proc.stdin.close()
    except Exception:
        pass
    try:
        proc.wait(timeout=10)
    except Exception:
        proc.kill()

bad = results.count(False)
print("\n%d checks, %d failed" % (len(results), bad))
sys.exit(1 if bad else 0)
