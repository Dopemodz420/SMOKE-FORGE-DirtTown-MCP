"""BeamNG jbeam/pc reader: wheel positions, tire radius and wheel mesh offsets.

Reads a BeamNG vehicle folder (the folder with the .jbeam/.pc files) and follows the wheel slots:
  wheel slot nodeOffset -> hub position (m, BeamNG space: x side, y forward is negative, z up)
  slot -> rim part -> tire slot -> tire part -> pressureWheels radius / tireWidth
  pc .parts / .vars overrides are applied so the chosen config's wheels are reported.
"""
import ast
import json
import math
import os
import re
from pathlib import Path

NUM = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
CORNERS = re.compile(r"_(FL|FR|RL|RR|ML|MR)$")


class ParseError(Exception):
    pass


def strip_comments(text):
    out, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if c == '"':
            j = i + 1
            while j < n:
                if text[j] == "\\":
                    j += 2
                    continue
                if text[j] == '"':
                    break
                j += 1
            out.append(text[i:j + 1])
            i = j + 1
        elif c == "/" and i + 1 < n and text[i + 1] == "/":
            j = text.find("\n", i)
            i = n if j < 0 else j
        elif c == "/" and i + 1 < n and text[i + 1] == "*":
            j = text.find("*/", i + 2)
            i = n if j < 0 else j + 2
        else:
            out.append(c)
            i += 1
    return "".join(out)


class _Parser:
    def __init__(self, text):
        self.t, self.i, self.n = text, 0, len(text)

    def ws(self):
        while self.i < self.n and self.t[self.i] in " \t\r\n\ufeff":
            self.i += 1

    def value(self):
        self.ws()
        if self.i >= self.n:
            raise ParseError("end of file")
        c = self.t[self.i]
        if c == "{":
            return self.obj()
        if c == "[":
            return self.arr()
        if c == '"':
            return self.string()
        if c in "-+.0123456789":
            m = NUM.match(self.t, self.i)
            if not m:
                raise ParseError("bad number at %d" % self.i)
            self.i = m.end()
            s = m.group(0)
            if re.fullmatch(r"[-+]?\d+", s):
                return int(s)
            return float(s)
        return self.word()

    def string(self):
        self.i += 1
        out = []
        while self.i < self.n:
            c = self.t[self.i]
            if c == "\\":
                nxt = self.t[self.i + 1:self.i + 2]
                if nxt == "u":
                    out.append(chr(int(self.t[self.i + 2:self.i + 6], 16)))
                    self.i += 6
                    continue
                out.append({"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f"}.get(nxt, nxt))
                self.i += 2
                continue
            if c == '"':
                self.i += 1
                return "".join(out)
            out.append(c)
            self.i += 1
        raise ParseError("unclosed string")

    def word(self):
        start = self.i
        while self.i < self.n and self.t[self.i] not in " \t\r\n,]}:":
            self.i += 1
        w = self.t[start:self.i]
        if not w:
            raise ParseError("unexpected %r at %d" % (self.t[self.i:self.i + 10], self.i))
        if w == "true":
            return True
        if w == "false":
            return False
        if w == "null":
            return None
        return w

    def key(self):
        self.ws()
        if self.t[self.i] == '"':
            return self.string()
        start = self.i
        while self.i < self.n and self.t[self.i] not in " \t\r\n:":
            self.i += 1
        k = self.t[start:self.i]
        if not k:
            raise ParseError("bad key at %d" % self.i)
        return k

    def obj(self):
        self.i += 1
        out = {}
        while True:
            self.ws()
            if self.i >= self.n:
                raise ParseError("unclosed object")
            if self.t[self.i] == "}":
                self.i += 1
                return out
            if self.t[self.i] == ",":
                self.i += 1
                continue
            k = self.key()
            self.ws()
            if self.i < self.n and self.t[self.i] == ":":
                self.i += 1
            out[k] = self.value()

    def arr(self):
        self.i += 1
        out = []
        while True:
            self.ws()
            if self.i >= self.n:
                raise ParseError("unclosed array")
            if self.t[self.i] == "]":
                self.i += 1
                return out
            if self.t[self.i] == ",":
                self.i += 1
                continue
            out.append(self.value())


def relaxed_load(text):
    """JSON with // and /* */ comments, trailing commas, bare words. Falls back to a lenient parser."""
    cleaned = strip_comments(text)
    fixed = re.sub(r",(\s*[}\]])", r"\1", cleaned)
    try:
        return json.loads(fixed)
    except Exception:
        pass
    p = _Parser(cleaned)
    v = p.value()
    return v


def load_file(path):
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    return relaxed_load(text)


def _collect_vars(objs, pc):
    vars_ = {}
    for o in objs.values():
        if not isinstance(o, dict):
            continue
        rows = o.get("variables")
        if isinstance(rows, list):
            for row in rows:
                if isinstance(row, list) and len(row) >= 5 and isinstance(row[0], str) and row[0].startswith("$"):
                    d = row[4]
                    if isinstance(d, (int, float)) and not isinstance(d, bool):
                        vars_[row[0]] = float(d)
    if isinstance(pc, dict):
        pv = pc.get("vars")
        if isinstance(pv, dict):
            for k, v in pv.items():
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    vars_[k] = float(v)
                elif isinstance(v, str):
                    try:
                        vars_[k] = float(v)
                    except ValueError:
                        pass
    return vars_


def eval_expr(v, vars_):
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v)
    if not isinstance(v, str):
        return None
    s = v.strip()
    if s.startswith("$="):
        s = s[2:]
    s = re.sub(r"\$[A-Za-z_][A-Za-z0-9_]*", lambda m: repr(vars_[m.group(0)]) if m.group(0) in vars_ else "___", s)
    if "___" in s or "$" in s or not s:
        return None
    try:
        node = ast.parse(s, mode="eval")
    except SyntaxError:
        return None

    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return float(n.value)
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
            x = ev(n.operand)
            return -x if isinstance(n.op, ast.USub) else x
        if isinstance(n, ast.BinOp) and isinstance(n.op, (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow)):
            a, b = ev(n.left), ev(n.right)
            if isinstance(n.op, ast.Add):
                return a + b
            if isinstance(n.op, ast.Sub):
                return a - b
            if isinstance(n.op, ast.Mult):
                return a * b
            if isinstance(n.op, ast.Div):
                return a / b
            return a ** b
        raise ValueError("not a number expression")

    try:
        return float(ev(node))
    except Exception:
        return None


def _first_number(obj, key):
    """First value of `key` found in a list of setting dicts (pressureWheels etc.)."""
    if isinstance(obj, dict):
        if key in obj and isinstance(obj[key], (int, float)) and not isinstance(obj[key], bool):
            return float(obj[key])
        for v in obj.values():
            r = _first_number(v, key)
            if r is not None:
                return r
    elif isinstance(obj, list):
        for v in obj:
            r = _first_number(v, key)
            if r is not None:
                return r
    return None


def _flexbodies(obj):
    rows = []
    fb = obj.get("flexbodies") if isinstance(obj, dict) else None
    if not isinstance(fb, list):
        return rows
    for row in fb:
        if not (isinstance(row, list) and len(row) >= 2 and isinstance(row[0], str) and isinstance(row[1], list)):
            continue
        groups = [g for g in row[1] if isinstance(g, str)]
        extra = row[3] if len(row) >= 4 and isinstance(row[3], dict) else {}
        pos = extra.get("pos") if isinstance(extra.get("pos"), dict) else {}
        rot = extra.get("rot") if isinstance(extra.get("rot"), dict) else {}
        corners = sorted({m.group(1) for g in groups for m in [CORNERS.search(g)] if m})
        if not corners:
            continue
        rows.append({"mesh": row[0], "groups": groups, "corners": corners,
                     "pos": {k: float(pos.get(k, 0.0) or 0.0) for k in ("x", "y", "z")},
                     "rot": {k: float(rot.get(k, 0.0) or 0.0) for k in ("x", "y", "z")}})
    return rows


def find_vehicle_dir(folder):
    """The folder given, or the vehicle folder under it that holds .jbeam files."""
    folder = Path(folder)
    if not folder.is_dir():
        raise FileNotFoundError("not a folder: %s" % folder)
    if any(folder.glob("*.jbeam")):
        return folder
    subs = sorted({p.parent for p in folder.rglob("*.jbeam")}, key=lambda p: (len(p.parts), p.as_posix()))
    if not subs:
        raise FileNotFoundError("no .jbeam files under %s" % folder)
    # shallowest folder that has both .jbeam and .pc, else shallowest with .jbeam
    for p in subs:
        if any(p.glob("*.pc")):
            return p
    return subs[0]


def read_wheels(folder, config=None):
    folder = find_vehicle_dir(folder)
    objs, warnings = {}, []
    for path in sorted(folder.rglob("*.jbeam")):
        try:
            data = load_file(path)
        except Exception as e:
            warnings.append("could not parse %s: %s" % (path.name, e))
            continue
        if isinstance(data, dict):
            for name, obj in data.items():
                if isinstance(obj, dict) and name not in objs:
                    objs[name] = obj
    pcs = sorted(folder.glob("*.pc"))
    pc, pc_path = {}, None
    if config:
        cand = Path(config)
        if not cand.is_absolute():
            cand = folder / config
        if not cand.is_file():
            cand = Path(config)
        if not cand.is_file():
            raise FileNotFoundError("config %r not found in %s (it has: %s)" % (config, folder, ", ".join(p.name for p in pcs) or "no .pc files"))
        pc_path = cand
    elif pcs:
        pc_path = pcs[0]
    if pc_path:
        try:
            pc = load_file(pc_path) or {}
        except Exception as e:
            warnings.append("could not parse %s: %s" % (pc_path.name, e))
            pc = {}
    parts_map = pc.get("parts") if isinstance(pc, dict) and isinstance(pc.get("parts"), dict) else {}
    vars_ = _collect_vars(objs, pc)

    def find_obj(name):
        if name in objs:
            return objs[name]
        for o in objs.values():
            if isinstance(o, dict) and o.get("slotType") == name:
                return o
        return None

    # wheel slots with a nodeOffset: where the game puts each wheel hub
    slots = []
    seen = set()
    for name, o in objs.items():
        rows = o.get("slots") if isinstance(o, dict) else None
        if not isinstance(rows, list):
            continue
        for row in rows:
            if not (isinstance(row, list) and len(row) >= 4 and isinstance(row[0], str)):
                continue
            if not row[0].startswith("wheel_"):
                continue
            extra = row[3] if isinstance(row[3], dict) else None
            off = extra.get("nodeOffset") if extra else None
            if not isinstance(off, dict) or row[0] in seen:
                continue
            seen.add(row[0])
            x = eval_expr(off.get("x", 0.0), vars_)
            y = eval_expr(off.get("y", 0.0), vars_)
            z = eval_expr(off.get("z", 0.0), vars_)
            if None in (x, y, z):
                warnings.append("slot %s: could not evaluate nodeOffset %r with the known variables" % (row[0], off))
                continue
            desc = row[2] if len(row) > 2 and isinstance(row[2], str) else ""
            slots.append({"slot": row[0], "default": row[1] if isinstance(row[1], str) else "", "desc": desc,
                          "hub": {"x": x, "y": y, "z": z}, "owner": name, "expr": off})

    wheels = []
    for s in slots:
        slot = s["slot"]
        rim_part = parts_map.get(slot) or s["default"]
        if isinstance(rim_part, str) and rim_part == "":
            continue
        rim = find_obj(rim_part) if rim_part else None
        tire_part, tire, tire_slot = None, None, None
        if rim:
            rslots = rim.get("slots") if isinstance(rim.get("slots"), list) else []
            cands = []
            for r in rslots:
                if isinstance(r, list) and len(r) >= 3 and isinstance(r[0], str) and r[0] not in ("type", "name"):
                    chosen = parts_map.get(r[0]) or (r[1] if isinstance(r[1], str) else "")
                    cands.append((r[0], chosen))
            for ts, chosen in cands:
                o = find_obj(chosen)
                if o is not None and _first_number(o.get("pressureWheels"), "radius") is not None:
                    tire_slot, tire_part, tire = ts, chosen, o
                    break
            if tire is None and cands:
                tire_slot, tire_part = cands[0]
                tire = find_obj(tire_part)
        radius = _first_number(tire.get("pressureWheels"), "radius") if tire else None
        width = _first_number(tire.get("pressureWheels"), "tireWidth") if tire else None
        hub_r = _first_number(rim.get("pressureWheels"), "hubRadius") if rim else None
        rim_fb = _flexbodies(rim) if rim else []
        tire_fb = _flexbodies(tire) if tire else []
        y = s["hub"]["y"]
        axle = "front" if y < 0 else "rear"
        corner_names = {"front": ("FL", "FR"), "rear": ("RL", "RR")}[axle]
        corners = {}
        for c in corner_names:
            t = next((f for f in tire_fb if c in f["corners"]), None)
            r = next((f for f in rim_fb if c in f["corners"]), None)
            centre = None
            if t:
                # nodeOffset is the left hub; BeamNG mirrors the right hub to -x, then adds the mesh offset
                hx = s["hub"]["x"] if c.endswith("L") else -s["hub"]["x"]
                centre = {"x": hx + t["pos"]["x"], "y": s["hub"]["y"] + t["pos"]["y"],
                          "z": s["hub"]["z"] + t["pos"]["z"]}
            corners[c] = {"tire": t, "rim": r, "centre": centre}
        wheels.append({"slot": slot, "desc": s["desc"], "owner": s["owner"], "hub": s["hub"], "expr": s["expr"],
                       "axle": axle, "rim_part": rim_part, "rim_found": rim is not None, "hub_radius": hub_r,
                       "tire_slot": tire_slot, "tire_part": tire_part, "tire_found": tire is not None,
                       "radius": radius, "width": width, "corners": corners})
    return {"folder": folder, "config": pc_path, "configs": [p.name for p in pcs], "wheels": wheels,
            "warnings": warnings, "n_objects": len(objs)}


def _fmt(v, n=4):
    return ("%." + str(n) + "f") % v


def report(folder, config=None):
    r = read_wheels(folder, config)
    L = []
    L.append("BeamNG vehicle: %s" % r["folder"])
    if r["config"]:
        L.append("config: %s%s" % (r["config"].name, "" if config else " (no config given; first .pc used)"))
    if len(r["configs"]) > 1:
        L.append("other .pc files: %s" % ", ".join(c for c in r["configs"] if not r["config"] or c != r["config"].name))
    L.append("parsed %d jbeam objects" % r["n_objects"])
    for w in r["warnings"]:
        L.append("warning: " + w)
    if not r["wheels"]:
        L.append("no wheel slots with nodeOffset found. Is this a vehicle folder (the one with .jbeam and .pc files)?")
        return "\n".join(L)
    L.append("")
    L.append("BeamNG space: x = side (+x left), y = forward (front is -y), z = up, metres, ground at z = 0.")
    L.append("Dirt Town mesh space (x left, y up, z forward): (x, y, z) = (x, z, -y).")
    for w in r["wheels"]:
        h = w["hub"]
        L.append("== wheel slot %s (%s, %s)  [%s]" % (w["slot"], w["desc"] or "wheel", w["axle"], w["owner"]))
        L.append("  hub nodeOffset: x %s, y %s, z %s   (raw: %s)" % (_fmt(h["x"]), _fmt(h["y"]), _fmt(h["z"]), w["expr"]))
        L.append("  hub in Dirt Town space: x %s, y %s, z %s" % (_fmt(h["x"]), _fmt(h["z"]), _fmt(-h["y"])))
        if not w["rim_found"]:
            L.append("  rim part %r: not found in the jbeam files" % (w["rim_part"],))
        else:
            hr = "hubRadius %s" % _fmt(w["hub_radius"], 3) if w["hub_radius"] is not None else ""
            L.append("  rim: %s  %s" % (w["rim_part"], hr))
        if w["tire_part"]:
            if w["tire_found"]:
                bits = []
                if w["radius"] is not None:
                    bits.append("radius %s m" % _fmt(w["radius"], 3))
                if w["width"] is not None:
                    bits.append("width %s m" % _fmt(w["width"], 3))
                L.append("  tire: %s (slot %s)  %s" % (w["tire_part"], w["tire_slot"], ", ".join(bits) or "no radius value found"))
            else:
                L.append("  tire: %s (slot %s): not found in the jbeam files" % (w["tire_part"], w["tire_slot"]))
        else:
            L.append("  tire: could not follow the rim's tire slot")
        if w["radius"] is not None:
            shift = w["radius"] - h["z"]
            L.append("  ground shift hint: tire bottom is at z %s; move the model up by %s m to put it on y = 0 "
                     "(from the physics radius; the mesh radius can differ)" % (_fmt(h["z"] - w["radius"]), _fmt(shift)))
        for c, info in w["corners"].items():
            t, rim = info["tire"], info["rim"]
            if t:
                L.append("  %s tire mesh %r: pos x %s y %s z %s, rot z %s" % (
                    c, t["mesh"], _fmt(t["pos"]["x"], 3), _fmt(t["pos"]["y"], 3), _fmt(t["pos"]["z"], 3), _fmt(t["rot"]["z"], 1)))
            if rim:
                L.append("  %s rim  mesh %r: pos x %s y %s z %s, rot z %s" % (
                    c, rim["mesh"], _fmt(rim["pos"]["x"], 3), _fmt(rim["pos"]["y"], 3), _fmt(rim["pos"]["z"], 3), _fmt(rim["rot"]["z"], 1)))
            if info["centre"]:
                cc = info["centre"]
                L.append("  %s wheel centre: BeamNG (x %s, y %s, z %s) -> Dirt Town mesh (x %s, y %s, z %s)  -> part %s" % (
                    c, _fmt(cc["x"]), _fmt(cc["y"]), _fmt(cc["z"]), _fmt(cc["x"]), _fmt(cc["z"]), _fmt(-cc["y"]),
                    "wheel_" + c.lower()))
        L.append("")
    return "\n".join(L).rstrip()
