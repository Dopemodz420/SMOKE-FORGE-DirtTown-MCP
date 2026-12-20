"""Turnaround render: a .mesh to OBJ (dt_mesh toobj), then Blender headless renders several views."""
import shutil
import tempfile
from pathlib import Path

from dtlib import ROOT, TOOLS, ToolError, blender_exe, need_inside_root, resolve, run, run_dt_tool, show

DEFAULT_VIEWS = ["front_left", "front_right", "left", "rear_left"]
KNOWN_VIEWS = ["front_left", "front_right", "front", "rear", "rear_left", "rear_right", "left", "right", "high"]


def render_turnaround(mesh, views=None, width=640, height=420, out_dir=None):
    mesh = resolve(mesh, must_exist=True)
    views = [str(v).strip().lower() for v in (views or DEFAULT_VIEWS) if str(v).strip()]
    bad = [v for v in views if v not in KNOWN_VIEWS]
    if bad:
        raise ToolError("unknown view(s): %s. Choose from: %s" % (", ".join(bad), ", ".join(KNOWN_VIEWS)))
    if not views:
        raise ToolError("give at least one view")
    width = max(200, min(1600, int(width)))
    height = max(150, min(1600, int(height)))
    out = need_inside_root(resolve(out_dir) if out_dir else ROOT / "work" / "dt_mcp_out" / (mesh.stem + "_turnaround"),
                           "render output folder")
    out.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="dt_turn_"))
    try:
        obj = tmp / (mesh.stem + ".obj")
        code, text = run_dt_tool("dt_mesh.py", ["toobj", str(mesh), str(obj)], timeout=300)
        if code != 0 or not obj.is_file():
            raise ToolError("dt_mesh.py toobj failed:\n" + text)
        code, log = run([blender_exe(), "-b", "--python", TOOLS / "dt_mcp" / "render_turnaround.py", "--",
                         obj.as_posix(), out.as_posix(), ",".join(views), str(width), str(height)], timeout=900)
        made = [ln.split(" ", 1)[1].strip() for ln in log.splitlines() if ln.startswith("RENDERED ")]
        if not made:
            raise ToolError("Blender made no renders (exit %d):\n%s" % (code, log[-3000:]))
        images = []
        names = []
        for p in made:
            fp = Path(p)
            if fp.is_file():
                images.append(("image/png", fp.read_bytes()))
                names.append(show(fp))
        if not images:
            raise ToolError("Blender reported renders but the PNG files are missing:\n" + log[-2000:])
        txt = ["rendered %d view(s) of %s (%dx%d, orthographic, workbench colours)" % (len(images), show(mesh), width, height),
               "look: front_left, front_right, left = Dirt Town +x side, rear_left",
               "files:"] + ["  " + n for n in names]
        return "\n".join(txt), images
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
