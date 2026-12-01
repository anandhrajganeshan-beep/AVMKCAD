"""Document model + file I/O (points CSV, project JSON, DXF)."""
import csv
import json
import os
import re


class Document:
    def __init__(self):
        self.points = []      # dict(no, x, y, z, code)
        self.entities = []    # dict(kind='poly'|'text', layer, ...)
        self.tin = None
        self.path = None

    # ---- points ----
    def next_no(self):
        nums = [p["no"] for p in self.points if isinstance(p["no"], int)]
        return (max(nums) + 1) if nums else 1

    def add_point(self, x, y, z=0.0, code="", no=None):
        p = {"no": no if no is not None else self.next_no(), "x": x, "y": y, "z": z, "code": code}
        self.points.append(p)
        self.tin = None
        return p

    def find_point(self, no):
        for p in self.points:
            if str(p["no"]) == str(no):
                return p
        return None

    def add_poly(self, pts, layer="BOUNDARY", closed=False):
        e = {"kind": "poly", "pts": [tuple(p) for p in pts], "layer": layer, "closed": closed}
        self.entities.append(e)
        return e

    def add_text(self, p, text, layer="TEXT"):
        e = {"kind": "text", "p": tuple(p), "text": text, "layer": layer, "h": self.text_height()}
        self.entities.append(e)
        return e

    def extents(self):
        xs, ys = [], []
        for p in self.points:
            xs.append(p["x"]); ys.append(p["y"])
        for e in self.entities:
            if e["kind"] == "poly":
                for x, y in e["pts"]:
                    xs.append(x); ys.append(y)
            else:
                xs.append(e["p"][0]); ys.append(e["p"][1])
        if not xs:
            return None
        return min(xs), min(ys), max(xs), max(ys)

    def text_height(self):
        ex = self.extents()
        if not ex:
            return 1.0
        return max(max(ex[2] - ex[0], ex[3] - ex[1]) / 150.0, 0.05)

    def clear(self):
        self.points.clear(); self.entities.clear(); self.tin = None; self.path = None

    def tin_points(self):
        return [(p["x"], p["y"], p["z"]) for p in self.points]

    # ---- project file ----
    def save(self, path):
        data = {"version": 1, "points": self.points,
                "entities": [dict(e, **({"pts": [list(q) for q in e["pts"]]} if e["kind"] == "poly"
                                        else {"p": list(e["p"])})) for e in self.entities]}
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1)
        self.path = path

    def load(self, path):
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        self.clear()
        self.points = data["points"]
        for e in data["entities"]:
            if e["kind"] == "poly":
                e["pts"] = [tuple(q) for q in e["pts"]]
            else:
                e["p"] = tuple(e["p"])
            self.entities.append(e)
        self.path = path


# ---------------- points CSV / TXT ----------------
def _num(s):
    try:
        return float(s)
    except ValueError:
        return None


def read_points(path):
    """Accepts: P,E,N,Z[,Code]  |  E,N,Z  |  E,N   (comma/space/tab/semicolon separated)."""
    out = []
    with open(path, encoding="utf-8-sig", errors="ignore") as f:
        for i, line in enumerate(f, 1):
            line = line.strip()
            if not line or line.startswith(("#", "//")):
                continue
            parts = [t for t in re.split(r"[,;\t ]+", line) if t != ""]
            nums = [_num(t) for t in parts]
            if all(v is None for v in nums[:3]):
                continue  # header
            if len(parts) >= 4 and nums[1] is not None and nums[2] is not None:
                no = int(nums[0]) if nums[0] is not None and nums[0] == int(nums[0]) else parts[0]
                z = nums[3] if nums[3] is not None else 0.0
                code = " ".join(parts[4:])
                out.append({"no": no, "x": nums[1], "y": nums[2], "z": z, "code": code})
            elif len(parts) >= 2 and nums[0] is not None and nums[1] is not None:
                z = nums[2] if len(nums) > 2 and nums[2] is not None else 0.0
                out.append({"no": None, "x": nums[0], "y": nums[1], "z": z, "code": ""})
    return out


def write_points(path, points):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["P", "E", "N", "Z", "Code"])
        for p in points:
            w.writerow([p["no"], f"{p['x']:.3f}", f"{p['y']:.3f}", f"{p['z']:.3f}", p["code"]])


# ---------------- DXF ----------------
LAYER_COLORS = {"POINTS": 2, "PNO": 7, "PZ": 8, "BOUNDARY": 3, "DIM": 4, "TEXT": 7, "CONTOUR": 6,
                "CONTOUR_MAJOR": 1, "ALIGNMENT": 5, "ROAD": 5, "SECTION": 8, "PLOT": 40}


def export_dxf(doc, path):
    import ezdxf
    d = ezdxf.new("R2010")
    msp = d.modelspace()
    for name, col in LAYER_COLORS.items():
        d.layers.add(name, color=col)
    h = doc.text_height()
    for p in doc.points:
        msp.add_point((p["x"], p["y"], p["z"]), dxfattribs={"layer": "POINTS"})
        msp.add_text(str(p["no"]), dxfattribs={"layer": "PNO", "height": h, "insert": (p["x"] + h, p["y"] + h)})
        if p["z"]:
            msp.add_text(f"{p['z']:.2f}", dxfattribs={"layer": "PZ", "height": h * 0.8,
                                                      "insert": (p["x"] + h, p["y"] - h * 1.5)})
    for e in doc.entities:
        layer = e["layer"] if e["layer"] in LAYER_COLORS else "0"
        if layer == "0" and e["layer"] not in d.layers:
            d.layers.add(e["layer"])
            layer = e["layer"]
        if e["kind"] == "poly":
            msp.add_lwpolyline(e["pts"], close=e.get("closed", False), dxfattribs={"layer": layer})
        else:
            msp.add_text(e["text"], dxfattribs={"layer": layer, "height": e.get("h", h), "insert": e["p"]})
    d.saveas(path)


def import_dxf(doc, path):
    import ezdxf
    d = ezdxf.readfile(path)
    n = 0
    for e in d.modelspace():
        t = e.dxftype()
        if t == "LINE":
            doc.add_poly([(e.dxf.start.x, e.dxf.start.y), (e.dxf.end.x, e.dxf.end.y)], e.dxf.layer); n += 1
        elif t == "LWPOLYLINE":
            doc.add_poly([(p[0], p[1]) for p in e.get_points()], e.dxf.layer, bool(e.closed)); n += 1
        elif t == "POINT":
            doc.add_point(e.dxf.location.x, e.dxf.location.y, e.dxf.location.z); n += 1
        elif t == "TEXT":
            doc.add_text((e.dxf.insert.x, e.dxf.insert.y), e.dxf.text, e.dxf.layer); n += 1
    return n
