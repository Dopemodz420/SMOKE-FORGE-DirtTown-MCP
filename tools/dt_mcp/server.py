"""Dirt Town Modding MCP server (stdio, JSON-RPC 2.0, newline-delimited messages).

Run:   tools\\python\\python.exe tools\\dt_mcp\\server.py
Env:   DT_GAME_DIR  folder with dirttown.exe and data.pack (default E:\\Games Folder\\DirtTown Game Files\\Dirt Town)
       DT_BLENDER   Blender 5.2 exe (default C:\\Program Files\\Blender Foundation\\Blender 5.2\\blender.exe)
Python 3.11, stdlib only. Logs go to stderr; stdout carries protocol messages only.
"""
import base64
import json
import sys
import time
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import jbeam  # noqa: E402
import lint  # noqa: E402
import stock  # noqa: E402
import turnaround  # noqa: E402
from dtlib import ROOT, ToolError, need_inside_root, resolve, run_dt_tool, show  # noqa: E402

SERVER_NAME = "dirt-town-mods"
SERVER_VERSION = "0.2.0"
PROTOCOL_VERSIONS = ["2025-06-18", "2025-03-26", "2024-11-05"]

INSTRUCTIONS = (
    "Dirt Town .mesh rules: metres, ground y = 0, x = machine's left (+x), y = up, z = forward. "
    "One OBJ object/group per part (body, wheel_fl, wheel_fr, wheel_rl, wheel_rr ...). Colour comes from "
    "vertex colours or material names with 6 hex digits; material 10 = vertex colour, 11 = mirror, 5 = hidden "
    "cab volume (not windows). Paths are relative to the project root (the folder that holds tools\\dt_mcp). "
    "Typical order: stock_list -> stock_parts -> jbeam_wheels -> mesh_obj --like stock -> walk_make -> "
    "mesh_lint --stock-class -> render_turnaround -> mod_check. The game is never changed and game tests are "
    "not possible here."
)

# ------------------------------------------------------------------------------------------ tool handlers
def t_stock_list(a):
    return stock.stock_list(a.get("pattern", "")), [], False


def t_stock_get(a):
    return stock.stock_get(a.get("pattern", "")), [], False


def t_stock_parts(a):
    return stock.stock_parts(a.get("mesh", "")), [], False


def _mesh(mesh):
    mesh = resolve(mesh, must_exist=True)
    if not mesh.is_file():
        raise ToolError("not a file: %s" % mesh)
    return mesh


def t_mesh_info(a):
    mesh = _mesh(a.get("mesh"))
    code, out = run_dt_tool("dt_mesh.py", ["info", str(mesh)], timeout=300)
    return out, [], code != 0


def t_mesh_toobj(a):
    mesh = _mesh(a.get("mesh"))
    obj = resolve(a["obj"]) if a.get("obj") else ROOT / "work" / "dt_mcp_out" / (mesh.stem + ".obj")
    obj = need_inside_root(obj)
    obj.parent.mkdir(parents=True, exist_ok=True)
    code, out = run_dt_tool("dt_mesh.py", ["toobj", str(mesh), str(obj)], timeout=600)
    text = out + "\nout: %s" % show(obj)
    return text, [], code != 0


def t_mesh_obj(a):
    obj = _mesh(a.get("obj"))
    mesh = need_inside_root(resolve(a.get("mesh")), "mesh output")
    if not str(mesh).lower().endswith(".mesh"):
        raise ToolError("mesh output must end with .mesh")
    mesh.parent.mkdir(parents=True, exist_ok=True)
    args = ["obj", str(obj), str(mesh)]
    like = a.get("like")
    if like:
        cand = resolve(like)
        like_path = cand if cand.is_file() else stock.stock_class_mesh(like)
        args += ["--like", str(like_path)]
    for k, v in (a.get("pivot") or {}).items():
        if len(v) != 3:
            raise ToolError("pivot %s needs 3 numbers x,y,z" % k)
        args += ["--pivot", "%s=%s,%s,%s" % (k, v[0], v[1], v[2])]
    if a.get("scale") not in (None, 1, 1.0):
        args += ["--scale", str(a["scale"])]
    if a.get("turn"):
        args.append("--turn")
    if a.get("linear_colours"):
        args.append("--linear-colours")
    code, out = run_dt_tool("dt_mesh.py", args, timeout=900)
    return out, [], code != 0


def _csv(v):
    if v is None:
        return ""
    if isinstance(v, str):
        return v
    return ",".join(str(x) for x in v)


def t_walk_make(a):
    mesh = _mesh(a.get("mesh"))
    if not str(mesh).lower().endswith(".mesh"):
        raise ToolError("mesh must be a .mesh file")
    out = need_inside_root(resolve(a["out"]) if a.get("out") else Path(str(mesh)[:-5] + ".walk.toml"), "walk output")
    out.parent.mkdir(parents=True, exist_ok=True)
    args = ["make", str(mesh), "--out", str(out)]
    if a.get("main"):
        args += ["--main", str(a["main"])]
    if a.get("into"):
        args += ["--into", _csv(a["into"])]
    if a.get("box"):
        args += ["--box", _csv(a["box"])]
    if a.get("boxb"):
        args += ["--boxb", _csv(a["boxb"])]
    off = a.get("offset")
    if off is not None:
        if isinstance(off, (list, tuple)):
            if len(off) != 3:
                raise ToolError("offset needs 3 numbers x,y,z")
            off = "%s,%s,%s" % tuple(off)
        args += ["--offset", str(off)]
    if a.get("cell") is not None:
        args += ["--cell", str(a["cell"])]
    code, outtext = run_dt_tool("dt_walk.py", args, timeout=600)
    return outtext + "\nwalk file: %s" % show(out), [], code != 0


def t_walk_rehash(a):
    mesh = _mesh(a.get("mesh"))
    walk = _mesh(a.get("walk"))
    need_inside_root(walk, "walk file")
    code, out = run_dt_tool("dt_walk.py", ["rehash", str(mesh), str(walk)], timeout=120)
    return out, [], code != 0


def t_walk_check(a):
    folder = resolve(a.get("folder") or ".", must_exist=True)
    if not folder.is_dir():
        raise ToolError("not a folder: %s" % folder)
    code, out = run_dt_tool("dt_walk.py", ["check", str(folder)], timeout=300)
    return out, [], code != 0


def t_mod_check(a):
    all_dir = a.get("all")
    folder = a.get("folder")
    if all_dir:
        d = resolve(all_dir, must_exist=True)
        if not d.is_dir():
            raise ToolError("not a folder: %s" % d)
        args = ["--all", str(d)]
    elif folder:
        folders = folder if isinstance(folder, list) else [folder]
        args = [str(resolve(f, must_exist=True)) for f in folders]
    else:
        raise ToolError("give folder (the mod folder with mod.toml) or all (a folder of mod folders)")
    code, out = run_dt_tool("dt_check.py", args, timeout=300)
    head = "mod check: %s" % ("OK" if code == 0 else "REFUSED (exit %d)" % code)
    return head + "\n" + out, [], code != 0


def t_jbeam_wheels(a):
    folder = resolve(a.get("folder"), must_exist=True)
    try:
        return jbeam.report(folder, a.get("config")), [], False
    except FileNotFoundError as e:
        raise ToolError(str(e))


def t_mesh_lint(a):
    mesh = _mesh(a.get("mesh"))
    stock_mesh = a.get("stock_mesh")
    if stock_mesh:
        stock_mesh = stock.stock_file(stock_mesh)
    text = lint.lint_mesh(mesh, stock_class=a.get("stock_class"), stock_mesh=stock_mesh)
    return text, [], False


def t_render_turnaround(a):
    mesh = _mesh(a.get("mesh"))
    text, images = turnaround.render_turnaround(mesh, views=a.get("views"), width=a.get("width", 640),
                                                height=a.get("height", 420), out_dir=a.get("out_dir"))
    return text, images, False


PATH = {"type": "string", "description": "Path from the project root (or absolute inside it)."}

TOOLS = [
    {
        "name": "stock_list",
        "description": "List Dirt Town stock files inside data.pack (read only), with sizes. Use a short text pattern, "
                       "for example 'machines/', 'machines/*.toml', 'hooklift'. The game folder comes from DT_GAME_DIR.",
        "inputSchema": {"type": "object", "properties": {
            "pattern": {"type": "string", "description": "Text that must be in the path; empty lists every file."}},
            "required": []},
        "fn": t_stock_list,
    },
    {
        "name": "stock_get",
        "description": "Copy stock file(s) out of data.pack into the cache work\\game_ref (kept for next time; the game "
                       "folder is never changed). Give a file, a folder or a pattern: 'machines/truck.mesh', "
                       "'machines/*.toml', 'machines/hooklift'. Returns the cached paths.",
        "inputSchema": {"type": "object", "properties": {
            "pattern": {"type": "string", "description": "File path, folder or pattern in data.pack."}},
            "required": ["pattern"]},
        "fn": t_stock_get,
    },
    {
        "name": "stock_parts",
        "description": "List the parts of a stock machine class mesh from data.pack (cached in work\\game_ref): "
                       "index, name, parent, pivot (x, y, z) and triangles. These are the names the game moves "
                       "for that class. Give a class name ('truck', 'hooklift', 'tipper', 'dirtbike', ...) or the "
                       "stock file ('machines/truck.mesh').",
        "inputSchema": {"type": "object", "properties": {
            "mesh": {"type": "string", "description": "Stock class name (truck, hooklift, tipper, dirtbike, ...) or stock .mesh name."}},
            "required": ["mesh"]},
        "fn": t_stock_parts,
    },
    {
        "name": "mesh_info",
        "description": "Show parts, pivots, parents, triangle counts, sampled sizes, materials and colours of a Dirt "
                       "Town .mesh (runs tools/dt_mesh.py info).",
        "inputSchema": {"type": "object", "properties": {"mesh": PATH}, "required": ["mesh"]},
        "fn": t_mesh_info,
    },
    {
        "name": "mesh_toobj",
        "description": "Convert a Dirt Town .mesh to OBJ + MTL (for Blender), one object per part, one material per "
                       "colour. Default output: work/dt_mcp_out/<name>.obj.",
        "inputSchema": {"type": "object", "properties": {
            "mesh": PATH,
            "obj": {"type": "string", "description": "Output OBJ (default work/dt_mcp_out/<mesh name>.obj)."}},
            "required": ["mesh"]},
        "fn": t_mesh_toobj,
    },
    {
        "name": "mesh_obj",
        "description": "Make a Dirt Town .mesh from a Blender OBJ (runs tools/dt_mesh.py obj). Every OBJ object/group "
                       "is a part by name. like = a stock class name ('truck', 'hooklift', 'tipper', 'bale_trailer') "
                       "or a .mesh path: copies its part list, pivots and parents (missing parts are written empty). "
                       "pivot sets part pivots in game coordinates, e.g. {\"wheel_fl\": [0.91, 0.381, 1.38]}. "
                       "OBJ from Blender: Forward -Z, Up Y; vertex colours or material names with 6 hex digits.",
        "inputSchema": {"type": "object", "properties": {
            "obj": {"type": "string", "description": "Input OBJ path."},
            "mesh": {"type": "string", "description": "Output .mesh path inside the workspace."},
            "like": {"type": "string", "description": "Stock class name or stock .mesh path to copy parts/pivots from."},
            "pivot": {"type": "object", "description": "Map of part name to [x, y, z] pivot (game coordinates, metres).",
                      "additionalProperties": {"type": "array", "items": {"type": "number"}, "minItems": 3, "maxItems": 3}},
            "scale": {"type": "number", "description": "Multiply every position (e.g. 0.01 for centimetres)."},
            "turn": {"type": "boolean", "description": "Turn the model 180 degrees (if it came out facing backwards)."},
            "linear_colours": {"type": "boolean", "description": "MTL colours are linear: convert to sRGB."}},
            "required": ["obj", "mesh"]},
        "fn": t_mesh_obj,
    },
    {
        "name": "walk_make",
        "description": "Make a walk file (<mesh>.walk.toml): height-map boxes from the ground to the top of the main "
                       "part, plus one box per --box part. Give box: [wheel parts...]; offset = the machine's "
                       "[body] mesh_offset from its toml as [x, y, z]. Parts that are missing fail.",
        "inputSchema": {"type": "object", "properties": {
            "mesh": PATH,
            "out": {"type": "string", "description": "Output walk file (default <mesh>.walk.toml)."},
            "main": {"type": "string", "description": "Part to walk on (default body; trailer frame, dump tipper)."},
            "into": {"type": "array", "items": {"type": "string"}, "description": "More parts drawn into the main height map."},
            "box": {"type": "array", "items": {"type": "string"}, "description": "One box each, on body 0 (e.g. wheels)."},
            "boxb": {"type": "array", "items": {"type": "string"}, "description": "Boxes on another body: 'PART:N' each."},
            "offset": {"oneOf": [{"type": "array", "items": {"type": "number"}, "minItems": 3, "maxItems": 3},
                                 {"type": "string"}], "description": "Model x,y,z offset from the machine file."},
            "cell": {"type": "number", "description": "Height-map cell size in m (default 0.25)."}},
            "required": ["mesh"]},
        "fn": t_walk_make,
    },
    {
        "name": "walk_rehash",
        "description": "Put the mesh's hash into its walk file after the mesh changed (only the mesh_hash line "
                       "changes). Run after every mesh rebuild.",
        "inputSchema": {"type": "object", "properties": {"mesh": PATH, "walk": {"type": "string", "description": "Walk file path."}},
                        "required": ["mesh", "walk"]},
        "fn": t_walk_rehash,
    },
    {
        "name": "walk_check",
        "description": "Check every .mesh in a folder for a walk file and a matching mesh_hash (tools/dt_walk.py check).",
        "inputSchema": {"type": "object", "properties": {"folder": {"type": "string", "description": "Folder to check."}},
                        "required": ["folder"]},
        "fn": t_walk_check,
    },
    {
        "name": "mod_check",
        "description": "Check a Dirt Town format 2 mod folder (the one with mod.toml) before the game loads it, with "
                       "tools/dt_check.py. Gives folder (one or more) or all (a folder of mod folders).",
        "inputSchema": {"type": "object", "properties": {
            "folder": {"oneOf": [{"type": "string"}, {"type": "array", "items": {"type": "string"}}]},
            "all": {"type": "string", "description": "Check every folder under this one that has a mod.toml."}},
            "required": []},
        "fn": t_mod_check,
    },
    {
        "name": "jbeam_wheels",
        "description": "Read a BeamNG vehicle folder (.jbeam + .pc) for a Dirt Town wheel build: each wheel slot's hub "
                       "position, rim and tire part, tire radius/width, tire and rim mesh names with their left/right "
                       "x offsets and 180-degree rim turns, wheel centre in Dirt Town axes, and the ground shift. "
                       "config picks the .pc (needed when the folder has several).",
        "inputSchema": {"type": "object", "properties": {
            "folder": {"type": "string", "description": "BeamNG vehicle folder or a folder above it."},
            "config": {"type": "string", "description": "Config .pc file name, e.g. 'BoggerHoe.pc'."}},
            "required": ["folder"]},
        "fn": t_jbeam_wheels,
    },
    {
        "name": "mesh_lint",
        "description": "Static check of a .mesh against Dirt Town rules and a stock class mesh: format and size limits, "
                       "parts, names, parents, materials, mirror triangles, normals, ground and centre, wheel pivot side "
                       "and order, walk file and its hash, triangle count vs stock. stock_class = 'truck', 'hooklift', "
                       "etc. (loaded from data.pack into work\\game_ref).",
        "inputSchema": {"type": "object", "properties": {
            "mesh": PATH,
            "stock_class": {"type": "string", "description": "Stock machine class mesh to compare with, e.g. 'truck'."},
            "stock_mesh": {"type": "string", "description": "Or a specific stock .mesh (cached name or path)."}},
            "required": ["mesh"]},
        "fn": t_mesh_lint,
    },
    {
        "name": "render_turnaround",
        "description": "Render views of a .mesh with Blender (workbench, vertex/material colours, orthographic) and "
                       "return the PNG images. Views: front_left, front_right, front, rear, rear_left, rear_right, "
                       "left, right, high. Default views: front_left, front_right, left, rear_left. Default output: "
                       "work/dt_mcp_out/<name>_turnaround/. Takes 10-40 s.",
        "inputSchema": {"type": "object", "properties": {
            "mesh": PATH,
            "views": {"type": "array", "items": {"type": "string"}},
            "width": {"type": "integer", "description": "Pixels, default 640 (200-1600)."},
            "height": {"type": "integer", "description": "Pixels, default 420 (150-1600)."},
            "out_dir": {"type": "string", "description": "Output folder inside the workspace."}},
            "required": ["mesh"]},
        "fn": t_render_turnaround,
    },
]
BY_NAME = {t["name"]: t for t in TOOLS}


def call_tool(name, arguments):
    tool = BY_NAME.get(name)
    if tool is None:
        return {"content": [{"type": "text", "text": "unknown tool: %s" % name}], "isError": True}
    try:
        args = arguments if isinstance(arguments, dict) else {}
        text, images, is_error = tool["fn"](args)
        content = [{"type": "text", "text": str(text)}]
        for mime, data in images or []:
            content.append({"type": "image", "data": base64.b64encode(data).decode("ascii"), "mimeType": mime})
        return {"content": content, "isError": bool(is_error)}
    except ToolError as e:
        return {"content": [{"type": "text", "text": "error: %s" % e}], "isError": True}
    except KeyError as e:
        return {"content": [{"type": "text", "text": "error: missing argument %s" % e}], "isError": True}
    except Exception as e:  # never kill the server on a tool bug
        sys.stderr.write(traceback.format_exc())
        return {"content": [{"type": "text", "text": "error: %s: %s" % (type(e).__name__, e)}], "isError": True}


def handle(msg):
    method = msg.get("method")
    mid = msg.get("id")
    params = msg.get("params") or {}
    if method == "initialize":
        want = params.get("protocolVersion")
        ver = want if want in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0]
        return {"jsonrpc": "2.0", "id": mid, "result": {
            "protocolVersion": ver,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
            "instructions": INSTRUCTIONS}}
    if method == "ping":
        return {"jsonrpc": "2.0", "id": mid, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": mid, "result": {"tools": [
            {"name": t["name"], "description": t["description"], "inputSchema": t["inputSchema"]} for t in TOOLS]}}
    if method == "tools/call":
        name = params.get("name")
        t0 = time.time()
        result = call_tool(name, params.get("arguments"))
        sys.stderr.write("[dt_mcp] %s %.1fs%s\n" % (name, time.time() - t0, " ERROR" if result.get("isError") else ""))
        return {"jsonrpc": "2.0", "id": mid, "result": result}
    if method in ("notifications/initialized", "notifications/cancelled") or mid is None:
        return None
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": "method not found: %s" % method}}


def main():
    try:
        sys.stdin.reconfigure(encoding="utf-8", errors="replace")
        sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    except Exception:
        pass
    sys.stderr.write("[dt_mcp] %s %s ready, workspace %s\n" % (SERVER_NAME, SERVER_VERSION, ROOT))
    sys.stderr.flush()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except Exception as e:
            sys.stderr.write("[dt_mcp] bad JSON: %s\n" % e)
            continue
        if not isinstance(msg, dict):
            continue
        resp = handle(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
