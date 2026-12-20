"""Shared helpers for the Dirt Town MCP server. Python 3.11, stdlib only."""
import importlib.util
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / "tools"
WORK_REF = ROOT / "work" / "game_ref"
DEFAULT_GAME = r"E:\Games Folder\DirtTown Game Files\Dirt Town"
DEFAULT_BLENDER = r"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe"


class ToolError(Exception):
    """A problem the AI should see as a tool error, not a crash."""


def game_dir():
    g = Path(os.environ.get("DT_GAME_DIR") or DEFAULT_GAME)
    if not (g / "data.pack").is_file():
        raise ToolError(
            "Dirt Town data.pack not found at %s. Set the DT_GAME_DIR environment variable to the "
            "folder that holds dirttown.exe and data.pack." % g)
    return g


def blender_exe():
    b = Path(os.environ.get("DT_BLENDER") or DEFAULT_BLENDER)
    if not b.is_file():
        raise ToolError("Blender not found at %s. Set the DT_BLENDER environment variable." % b)
    return b


def python_exe():
    p = TOOLS / "python" / "python.exe"
    return str(p) if p.is_file() else sys.executable


def resolve(p, must_exist=False):
    """A path from a tool call. Relative paths are from the project root."""
    if p is None or str(p).strip() == "":
        raise ToolError("a path is needed")
    path = Path(str(p).strip().strip('"'))
    if not path.is_absolute():
        path = ROOT / path
    path = path.resolve()
    if must_exist and not path.exists():
        raise ToolError("not found: %s" % path)
    return path


def inside_root(path):
    try:
        Path(path).resolve().relative_to(ROOT)
        return True
    except ValueError:
        return False


def need_inside_root(path, what="output"):
    path = Path(path).resolve()
    if not inside_root(path):
        raise ToolError("%s must stay inside the workspace %s, not %s" % (what, ROOT, path))
    return path


def show(path):
    """Short path for the AI: relative to the project root when inside it."""
    path = Path(path).resolve()
    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)


def run(cmd, timeout=300):
    """Run a command from the project root, return (exit code, stdout + stderr)."""
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    try:
        cp = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, encoding="utf-8",
                            errors="replace", timeout=timeout, cwd=str(ROOT), env=env)
    except subprocess.TimeoutExpired:
        raise ToolError("command timed out after %d s: %s" % (timeout, " ".join(str(c) for c in cmd)))
    except OSError as e:
        raise ToolError("could not start %s: %s" % (cmd[0], e))
    out = (cp.stdout or "") + (cp.stderr or "")
    return cp.returncode, out.strip()


_MODULES = {}


def load_module(script_name):
    """Import one of the project's tools/*.py files as a module (read-only use)."""
    if script_name not in _MODULES:
        path = TOOLS / script_name
        spec = importlib.util.spec_from_file_location("dt_tool_" + Path(script_name).stem, path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _MODULES[script_name] = mod
    return _MODULES[script_name]


def run_dt_tool(script_name, args, timeout=300):
    code, out = run([python_exe(), TOOLS / script_name] + [str(a) for a in args], timeout=timeout)
    return code, out
