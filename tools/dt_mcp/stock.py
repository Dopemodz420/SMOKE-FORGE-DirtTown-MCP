"""Stock Dirt Town files: list them in data.pack, copy them out, cached in work\\game_ref.

Reads the game's data.pack only through tools/dt_files.py. Never writes into the game folder.
"""
from dtlib import ToolError, WORK_REF, game_dir, load_module, show

dt_files = load_module("dt_files.py")


def _index():
    pack = game_dir() / "data.pack"
    return dt_files.read_index(str(pack))


def _entry_path(entry):
    return WORK_REF.joinpath(*entry[0].split("/"))


def _fetch(entry):
    """Copy one stock entry to the cache if it is missing or has another size. Returns (path, copied)."""
    dest = _entry_path(entry)
    if dest.is_file() and dest.stat().st_size == entry[3]:
        return dest, False
    data = dt_files.read_file(str(game_dir() / "data.pack"), entry)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    return dest, True


def stock_list(pattern=""):
    files = _index()
    p = (pattern or "").lower().replace("\\", "/")
    lines = ["%10d  %s" % (files[k][3], files[k][0]) for k in sorted(files) if p in k]
    if not lines:
        raise ToolError("no stock file matches %r (try a short pattern like 'machines/' or 'hooklift')" % pattern)
    lines.append("%d of %d files in data.pack" % (len(lines), len(files)))
    return "\n".join(lines)


def stock_get(pattern):
    if not pattern:
        raise ToolError("stock_get needs a path, a folder or a pattern, for example machines/truck.mesh")
    files = _index()
    keys = dt_files.pick(files, pattern)
    if not keys:
        raise ToolError("nothing in data.pack matches %r" % pattern)
    paths = []
    newly = 0
    for k in sorted(keys):
        dest, fresh = _fetch(files[k])
        newly += fresh
        paths.append(show(dest))
    head = "%d file(s): %d newly copied, %d already cached in %s" % (len(paths), newly, len(paths) - newly, show(WORK_REF))
    return head + "\n" + "\n".join(paths)


def stock_file(name):
    """Path of one cached stock file. Accepts 'hooklift.mesh', 'machines/hooklift.mesh' or a real path."""
    raw = str(name).strip().replace("\\", "/")
    cand = WORK_REF / raw
    if cand.is_file():
        return cand
    files = _index()
    for key in (raw.lower(), ("machines/" + raw).lower().lstrip("/")):
        if key in files:
            return _fetch(files[key])[0]
    if any(c in raw for c in "*?["):
        picked = dt_files.pick(files, raw)
        if len(picked) == 1:
            return stock_file(picked[0])
    raise ToolError("stock file %r not found in data.pack (try stock_list)" % name)


def stock_parts(name):
    """Part list of a stock class mesh: index, name, parent, pivot, triangles."""
    dt_mesh = load_module("dt_mesh.py")
    path = stock_class_mesh(name or "")
    m = dt_mesh.load(str(path))
    tris = [0] * len(m["parts"])
    for (pi, mat, i0, ic, v0) in m["ranges"]:
        tris[pi] += ic // 3
    lines = ["%s: version %d, %d parts" % (show(path), m["version"], len(m["parts"])),
             "  #  part                         parent  pivot (x, y, z)            triangles"]
    for i, pt in enumerate(m["parts"]):
        x, y, z = pt["pivot"]
        lines.append("  %-2d %-28s %6d  (%7.3f, %7.3f, %7.3f)  %9d" % (i, pt["name"], pt["parent"], x, y, z, tris[i]))
    return "\n".join(lines)


def stock_class_mesh(name):
    """The stock .mesh of a machine class, e.g. 'truck', 'hooklift', 'tipper', 'bale_trailer'."""
    n = str(name).strip().replace("\\", "/")
    if n.endswith(".mesh"):
        n = n[:-5]
    if "/" not in n:
        n = "machines/" + n
    return stock_file(n + ".mesh")
