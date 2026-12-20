"""Mesh lint: check a Dirt Town .mesh against the game rules and the stock class mesh.

Uses tools/dt_mesh.py and tools/dt_walk.py for reading, and tools/dt_files.py (through stock.py)
for the stock class mesh. Never changes a file.
"""
import math
import tomllib

from dtlib import ToolError, load_module, show
from stock import stock_class_mesh

dt_mesh = load_module("dt_mesh.py")
dt_walk = load_module("dt_walk.py")

ALLOWED_MATS = {0, 1, 2, 3, 4, 5, 6, 7, 10, 11}
WHEELS = ("wheel_fl", "wheel_fr", "wheel_ml", "wheel_mr", "wheel_rl", "wheel_rr")


def read_stats(path):
    try:
        m = dt_mesh.load(str(path))
    except SystemExit as e:
        raise ToolError("dt_mesh could not read %s: %s" % (path, e))
    d, at = m["data"], m["verts_at"]
    parts, ranges, idx = m["parts"], m["ranges"], m["idx"]
    n = len(parts)
    V = dt_mesh.VERT
    need = at + V.size * m["nverts"] + 4 * len(idx)
    if len(d) < need:
        raise ToolError("%s is truncated: %d bytes, but its header says it needs %d" % (path, len(d), need))
    if idx and (max(idx) >= m["nverts"]):
        raise ToolError("%s is corrupt: a triangle index points past the last vertex" % path)
    tris = [0] * n
    lo = [[1e18] * 3 for _ in range(n)]
    hi = [[-1e18] * 3 for _ in range(n)]
    vol = [0.0] * n
    ndis = [0] * n
    mats = {}
    zero_norm = 0
    for (pi, mat, i0, ic, v0) in ranges:
        if pi >= n or i0 + ic > len(idx):
            raise ToolError("%s is corrupt: a range points past the part list or index buffer" % path)
        piv = parts[pi]["pivot"]
        mats[mat] = mats.get(mat, 0) + ic // 3
        for t in range(i0, i0 + ic, 3):
            pts = []
            ns = [0.0, 0.0, 0.0]
            for k in range(3):
                vi = idx[t + k] + v0
                if vi >= m["nverts"]:
                    raise ToolError("%s is corrupt: a triangle index points past the last vertex" % path)
                x, y, z, nx, ny, nz, _r, _g, _b, _ = V.unpack_from(d, at + V.size * vi)
                q = (x + piv[0], y + piv[1], z + piv[2])
                pts.append(q)
                ns[0] += nx; ns[1] += ny; ns[2] += nz
                if nx * nx + ny * ny + nz * nz < 1e-8:
                    zero_norm += 1
            tris[pi] += 1
            l, h = lo[pi], hi[pi]
            for q in pts:
                for j in range(3):
                    if q[j] < l[j]:
                        l[j] = q[j]
                    if q[j] > h[j]:
                        h[j] = q[j]
            a, b_, c = pts
            u = (b_[1] * c[2] - b_[2] * c[1], b_[2] * c[0] - b_[0] * c[2], b_[0] * c[1] - b_[1] * c[0])
            vol[pi] += (a[0] * u[0] + a[1] * u[1] + a[2] * u[2]) / 6.0
            fx = (b_[1] - a[1]) * (c[2] - a[2]) - (b_[2] - a[2]) * (c[1] - a[1])
            fy = (b_[2] - a[2]) * (c[0] - a[0]) - (b_[0] - a[0]) * (c[2] - a[2])
            fz = (b_[0] - a[0]) * (c[1] - a[1]) - (b_[1] - a[1]) * (c[0] - a[0])
            if fx * ns[0] + fy * ns[1] + fz * ns[2] < 0:
                ndis[pi] += 1
    return {"version": m["version"], "parts": parts, "ranges": ranges, "ntris": len(idx) // 3,
            "tris": tris, "lo": lo, "hi": hi, "vol": vol, "mats": mats, "zero_norm": zero_norm,
            "ndis": ndis, "size": len(d)}


def _fmt_box(lo, hi):
    return "x %.2f..%.2f y %.2f..%.2f z %.2f..%.2f" % (lo[0], hi[0], lo[1], hi[1], lo[2], hi[2])


def lint_mesh(mesh, stock_class=None, stock_mesh=None):
    fails, warns, infos = [], [], []
    S = read_stats(mesh)

    # ---- format limits
    if S["version"] != 2:
        fails.append("DIGM version is %s, the game wants 2" % S["version"])
    if S["size"] > 16 << 20:
        fails.append("file is %.2f MB, over the 16 MB .mesh limit" % (S["size"] / 1048576.0))
    nparts = len(S["parts"])
    if nparts > 1024:
        fails.append("%d parts, over the 1024 limit" % nparts)
    if len(S["ranges"]) > 2048:
        fails.append("%d ranges (primitives), over the 2048 limit" % len(S["ranges"]))
    names = {}
    for i, p in enumerate(S["parts"]):
        nm = p["name"]
        if not nm:
            fails.append("part %d has an empty name" % i)
        if len(nm.encode("utf-8")) > 31:
            fails.append("part %r name is over 31 bytes" % nm)
        if nm in names:
            fails.append("part name %r is used twice (parts %d and %d)" % (nm, names[nm], i))
        names[nm] = i
        pv = p["pivot"]
        if any(not math.isfinite(x) for x in pv):
            fails.append("part %r pivot is not a finite number" % nm)
        par = p["parent"]
        if par != -1:
            if par < 0 or par >= nparts or par == i:
                fails.append("part %r parent %d is not valid" % (nm, par))
            else:
                pp = S["parts"][par]["pivot"]
                dist = math.dist(pv, pp)
                if dist > 20.0:
                    fails.append("part %r pivot is %.1f m from its parent (limit 20 m)" % (nm, dist))
    for mat, ntri in sorted(S["mats"].items()):
        if mat not in ALLOWED_MATS:
            fails.append("material %d is not a Dirt Town material (%d triangles)" % (mat, ntri))
    mirror_tris = S["mats"].get(11, 0)
    if mirror_tris > 4096:
        fails.append("%d mirror triangles (material 11), over the 4096 limit" % mirror_tris)
    if S["mats"].get(10, 0) == 0:
        warns.append("no material 10 (vertex colour) triangles; the model may not show its colours")
    if S["zero_norm"] > 0:
        pct = 100.0 * S["zero_norm"] / max(1, S["ntris"] * 3)
        msg = "%d vertices have a zero normal (%.1f%%)" % (S["zero_norm"], pct)
        (warns if pct >= 1.0 else infos).append(msg)
    for i, p in enumerate(S["parts"]):
        if S["tris"][i] and S["ndis"][i] > 0.25 * S["tris"][i]:
            warns.append("part %r: vertex normals disagree with face winding on %d of %d triangles "
                         "(normals or winding may be flipped)" % (p["name"], S["ndis"][i], S["tris"][i]))
        if S["tris"][i] >= 200 and S["vol"][i] < -0.01:
            warns.append("part %r: signed volume is negative (%.2f m3); the surface may face inward" % (p["name"], S["vol"][i]))

    # ---- world bounds and wheels
    nonempty = [i for i in range(nparts) if S["tris"][i] > 0]
    if not nonempty:
        fails.append("the mesh has no triangles")
        return _report(mesh, fails, warns, infos)
    gl = [min(S["lo"][i][j] for i in nonempty) for j in range(3)]
    gh = [max(S["hi"][i][j] for i in nonempty) for j in range(3)]
    size = [gh[j] - gl[j] for j in range(3)]
    infos.append("bounds: %s (%.2f wide x %.2f tall x %.2f long m)" % (_fmt_box(gl, gh), size[0], size[1], size[2]))
    cx = (gl[0] + gh[0]) / 2
    if abs(cx) > 0.08:
        warns.append("model is not centred on x = 0: centre is at x %.3f" % cx)
    if gl[1] < -0.05:
        warns.append("lowest point is y %.3f, below the ground y = 0" % gl[1])

    wheel_piv = {}
    for nm in WHEELS:
        i = names.get(nm)
        if i is None:
            continue
        pv = S["parts"][i]["pivot"]
        if S["tris"][i] == 0:
            warns.append("wheel part %r is empty" % nm)
            continue
        wheel_piv[nm] = pv
        lo, hi = S["lo"][i], S["hi"][i]
        if nm in ("wheel_fl", "wheel_ml", "wheel_rl") and pv[0] <= 0.05:
            fails.append("%s pivot x is %.3f: left wheels must have +x" % (nm, pv[0]))
        if nm in ("wheel_fr", "wheel_mr", "wheel_rr") and pv[0] >= -0.05:
            fails.append("%s pivot x is %.3f: right wheels must have -x" % (nm, pv[0]))
        ctr = [(lo[j] + hi[j]) / 2 for j in range(3)]
        if abs(pv[0] - ctr[0]) > 0.10 or abs(pv[1] - ctr[1]) > 0.15 or abs(pv[2] - ctr[2]) > 0.10:
            warns.append("%s pivot (%.3f, %.3f, %.3f) is not near the part's centre (%.3f, %.3f, %.3f); "
                         "the wheel will swing around the wrong point" % (nm, *pv, *ctr))
        if abs(lo[1]) > 0.06:
            warns.append("%s bottom is y %.3f, not on the ground y = 0" % (nm, lo[1]))
        infos.append("%s: pivot (%.3f, %.3f, %.3f), %d tris, %s" % (nm, *pv, S["tris"][i], _fmt_box(lo, hi)))
    if wheel_piv:
        for side in ("l", "r"):
            fr, rr = "wheel_f%s" % side, "wheel_r%s" % side
            if fr in wheel_piv and rr in wheel_piv and wheel_piv[fr][2] <= wheel_piv[rr][2]:
                fails.append("%s pivot z %.3f is not in front of %s pivot z %.3f (front is +z)"
                             % (fr, wheel_piv[fr][2], rr, wheel_piv[rr][2]))
    else:
        warns.append("no wheel_fl/fr/rl/rr parts with triangles: the game cannot roll this model on wheels "
                     "unless the class has no wheels")

    # ---- walk file
    walk_path = str(mesh)[:-5] + ".walk.toml" if str(mesh).endswith(".mesh") else str(mesh) + ".walk.toml"
    walk = None
    try:
        with open(walk_path, "rb") as f:
            walk = tomllib.load(f)
    except FileNotFoundError:
        warns.append("no walk file next to the mesh (%s); the game will have no walk surface for it "
                     "(make one with walk_make)" % show(walk_path))
    except Exception as e:
        fails.append("walk file %s does not parse: %s" % (show(walk_path), e))
    if walk is not None:
        want = dt_walk.mesh_hash(str(mesh))
        have = walk.get("mesh_hash")
        if have != want:
            fails.append("walk file mesh_hash is %s but the mesh hash is %s: re-run walk_rehash" % (have or "(missing)", want))
        hulls = walk.get("hull") or []
        if not hulls:
            warns.append("walk file has no [[hull]] boxes")
        else:
            hull_parts = sorted({h.get("part", "") for h in hulls})
            infos.append("walk file: %d boxes, parts: %s" % (len(hulls), ", ".join(hull_parts[:12]) + (" ..." if len(hull_parts) > 12 else "")))
            for nm in wheel_piv:
                if nm not in hull_parts:
                    warns.append("walk file has no box for %s (wheels are usually --box parts)" % nm)

    # ---- stock compare
    stock = None
    if stock_class or stock_mesh:
        try:
            sp = stock_mesh if stock_mesh else stock_class_mesh(stock_class)
            stock = read_stats(sp)
            stock["label"] = show(sp)
        except ToolError as e:
            warns.append("stock mesh not loaded: %s" % e)
            stock = None
    if stock is not None:
        snames = [p["name"] for p in stock["parts"]]
        stock_idx = {p["name"]: i for i, p in enumerate(stock["parts"])}
        missing = [n for n in snames if n not in names]
        extra = [p["name"] for p in S["parts"] if p["name"] not in stock_idx]
        infos.append("stock %s: %d parts, %d triangles; this mesh: %d parts, %d triangles" % (
            stock["label"], len(snames), stock["ntris"], nparts, S["ntris"]))
        if missing:
            infos.append("stock parts not in this mesh (not needed unless the class drives them): " + ", ".join(missing[:20])
                         + (" ..." if len(missing) > 20 else ""))
        if extra:
            infos.append("parts not in the stock model: " + ", ".join(extra[:20]) + (" ..." if len(extra) > 20 else ""))
        if stock["ntris"] and S["ntris"] > 1.5 * stock["ntris"]:
            warns.append("triangle count %d is %.2fx the stock %d (stock is usually the budget)" % (
                S["ntris"], S["ntris"] / stock["ntris"], stock["ntris"]))
        for nm in wheel_piv:
            if nm in stock_idx:
                si = stock_idx[nm]
                infos.append("stock %s pivot (%.3f, %.3f, %.3f) vs this mesh (%.3f, %.3f, %.3f)" % (
                    nm, *stock["parts"][si]["pivot"], *wheel_piv[nm]))
                if (stock["tris"][si] == 0) != (S["tris"][names[nm]] == 0):
                    warns.append("%s is %s in the stock model but %s here" % (
                        nm, "empty" if stock["tris"][si] == 0 else "filled",
                        "empty" if S["tris"][names[nm]] == 0 else "filled"))
    return _report(mesh, fails, warns, infos)


def _report(mesh, fails, warns, infos):
    status = "FAIL" if fails else ("WARN" if warns else "OK")
    L = ["mesh lint: %s" % show(mesh), "status: %s (%d errors, %d warnings)" % (status, len(fails), len(warns)), ""]
    for f in fails:
        L.append("FAIL  " + f)
    for w in warns:
        L.append("WARN  " + w)
    for i in infos:
        L.append("info  " + i)
    if not fails and not warns:
        L.append("")
        L.append("Nothing to fix. This is a static check, not the game: it cannot show how the model looks or drives.")
    return "\n".join(L)
