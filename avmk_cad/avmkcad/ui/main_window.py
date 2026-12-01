import csv
import math
import os
import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (QApplication, QMainWindow, QDockWidget, QPlainTextEdit, QFileDialog, QMessageBox,
                               QInputDialog, QLabel)

from avmkcad.core import geometry as G
from avmkcad.core import model as M
from avmkcad.core import road as R
from avmkcad.core.tin import TIN
from avmkcad.ui.canvas import Canvas
from avmkcad.ui.dialogs import FormDialog, TableDialog, ProfileDialog

HELP = """AVMK CAD  -  quick guide
Mouse: wheel = zoom, middle-drag = pan, left = pick (snaps to points), right-click / double-click / Esc = finish.

FILE   : import points CSV (P,E,N,Z,Code), import/export DXF, save/open project (.avmk)
FMB    : Ladder (chain survey) plot, Traverse (bearing/distance + Bowditch), Divide plot by area, area in cent/acre/ha
TERRAIN: Contours, TIN, grid volume (cut/fill to a level)
ROAD   : draw alignment, station-wise cut/fill with side slopes, volumes, profile, cross-sections
SETOUT : stake-out table (bearing + distance from a station point)
"""


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("AVMK CAD  -  FMB Land Survey | Road | Construction")
        self.resize(1300, 800)
        self.doc = M.Document()
        self.canvas = Canvas(self.doc)
        self.setCentralWidget(self.canvas)
        self.out = QPlainTextEdit(); self.out.setReadOnly(True)
        self.out.setStyleSheet("font-family: Consolas, monospace;")
        dock = QDockWidget("Output", self); dock.setWidget(self.out)
        self.addDockWidget(Qt.BottomDockWidgetArea, dock)
        self.coord = QLabel("E: -   N: -")
        self.statusBar().addPermanentWidget(self.coord)
        self.tool = None
        self.tool_pts = []
        self.last_road = None
        self.canvas.mouse_moved.connect(self.on_move)
        self.canvas.picked.connect(self.on_pick)
        self.canvas.finished.connect(self.finish_tool)
        self.build_menu()
        self.log(HELP)

    # ------------------------------------------------------------ helpers
    def log(self, text):
        self.out.appendPlainText(text)

    def refresh(self, zoom=False):
        self.canvas.redraw()
        if zoom:
            self.canvas.zoom_extents()

    def err(self, e):
        QMessageBox.warning(self, "Error", str(e))

    def act(self, menu, text, fn, key=None):
        a = QAction(text, self)
        if key:
            a.setShortcut(QKeySequence(key))
        a.triggered.connect(lambda _=False: self._safe(fn))
        menu.addAction(a)
        return a

    def _safe(self, fn):
        try:
            fn()
        except Exception as e:  # keep UI alive
            self.err(e)

    def build_menu(self):
        mb = self.menuBar()
        f = mb.addMenu("&File")
        self.act(f, "New", self.new_doc, "Ctrl+N")
        self.act(f, "Open project...", self.open_proj, "Ctrl+O")
        self.act(f, "Save project...", self.save_proj, "Ctrl+S")
        f.addSeparator()
        self.act(f, "Import points (CSV/TXT)...", self.import_points)
        self.act(f, "Import DXF...", self.import_dxf)
        self.act(f, "Export DXF...", self.export_dxf)
        self.act(f, "Export points CSV...", self.export_points)
        f.addSeparator()
        self.act(f, "Exit", self.close)

        v = mb.addMenu("&View")
        self.act(v, "Zoom extents", self.canvas.zoom_extents, "Ctrl+E")
        self.act(v, "Toggle point numbers", lambda: self._toggle("show_pno"))
        self.act(v, "Toggle point levels", lambda: self._toggle("show_z"))

        d = mb.addMenu("&Draw / Measure")
        self.act(d, "Add point (click)", lambda: self.start_tool("addpt", "Click to add points. Right-click to finish."))
        self.act(d, "Distance & bearing", lambda: self.start_tool("dist", "Pick 2 points."))
        self.act(d, "Area (pick polygon)", lambda: self.start_tool("area", "Pick polygon corners, right-click to finish."))
        self.act(d, "Draw boundary polyline", lambda: self.start_tool("poly", "Pick corners, right-click to finish."))

        m = mb.addMenu("&FMB / Land")
        self.act(m, "Ladder (chain survey) plot...", self.ladder)
        self.act(m, "Traverse (bearing/distance)...", self.traverse)
        self.act(m, "Divide last boundary by area...", self.subdivide)
        self.act(m, "Area report of last boundary", self.area_report)

        t = mb.addMenu("&Terrain")
        self.act(t, "Contours...", self.contours)
        self.act(t, "Grid volume to level...", self.grid_volume)

        r = mb.addMenu("&Road")
        self.act(r, "Draw alignment", lambda: self.start_tool("align", "Pick alignment points, right-click to finish."))
        self.act(r, "Cut/Fill, profile & sections...", self.road)
        self.act(r, "Export last road table CSV...", self.export_road)

        c = mb.addMenu("&Construction")
        self.act(c, "Stake-out table...", self.stakeout)

        h = mb.addMenu("&Help")
        self.act(h, "Quick guide", lambda: self.log(HELP))

    def _toggle(self, attr):
        setattr(self.canvas, attr, not getattr(self.canvas, attr))
        self.refresh()

    # ------------------------------------------------------------ tools
    def start_tool(self, name, msg):
        self.tool, self.tool_pts = name, []
        self.canvas.tool_active = True
        self.canvas.setCursor(Qt.CrossCursor)
        self.statusBar().showMessage(msg)

    def end_tool(self):
        self.tool, self.tool_pts = None, []
        self.canvas.tool_active = False
        self.canvas.setCursor(Qt.ArrowCursor)
        self.canvas.set_temp([])
        self.statusBar().clearMessage()

    def on_move(self, x, y):
        self.coord.setText(f"E: {x:.3f}   N: {y:.3f}")
        if self.tool and self.tool_pts:
            self.canvas.set_temp(self.tool_pts, (x, y))

    def on_pick(self, x, y):
        self._safe(lambda: self._pick(x, y))

    def _pick(self, x, y):
        if self.tool == "addpt":
            z, ok = QInputDialog.getDouble(self, "Level", "RL / Z at this point:", 0.0, -1e6, 1e6, 3)
            if ok:
                p = self.doc.add_point(x, y, z)
                self.log(f"Point {p['no']}: E={x:.3f} N={y:.3f} Z={z:.3f}")
                self.refresh()
            return
        self.tool_pts.append((x, y))
        self.canvas.set_temp(self.tool_pts)
        if self.tool == "dist" and len(self.tool_pts) == 2:
            a, b = self.tool_pts
            self.log(f"Distance = {G.dist(a, b):.3f} m | Bearing = {G.to_dms(G.azimuth(a, b))} ({G.azimuth(a, b):.4f}\u00b0)"
                     f" | dE={b[0]-a[0]:.3f} dN={b[1]-a[1]:.3f}")
            self.tool_pts = []
            self.canvas.set_temp([])

    def finish_tool(self):
        tool, pts = self.tool, list(self.tool_pts)
        self.end_tool()
        if tool == "area" and len(pts) >= 3:
            self.log(f"Area: {G.area_text(G.polygon_area(pts))}\nPerimeter: {G.perimeter(pts):.3f} m")
        elif tool == "poly" and len(pts) >= 2:
            closed = False
            if len(pts) >= 3:
                closed = QMessageBox.question(self, "Close?", "Close the boundary?") == QMessageBox.Yes
            self.doc.add_poly(pts, "BOUNDARY", closed)
            if closed:
                self.label_polygon(pts)
            self.refresh()
        elif tool == "align" and len(pts) >= 2:
            self.doc.add_poly(pts, "ALIGNMENT", False)
            self.log(f"Alignment added, length = {G.perimeter(pts, False):.3f} m")
            self.refresh()

    # ------------------------------------------------------------ file
    def new_doc(self):
        self.doc.clear(); self.out.clear(); self.refresh()

    def open_proj(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open", "", "AVMK project (*.avmk)")
        if path:
            self.doc.load(path); self.refresh(True)

    def save_proj(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save", self.doc.path or "", "AVMK project (*.avmk)")
        if path:
            self.doc.save(path if path.endswith(".avmk") else path + ".avmk")

    def import_points(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import points", "", "Points (*.csv *.txt *.xyz *.pts);;All (*.*)")
        if not path:
            return
        n = 0
        for p in M.read_points(path):
            self.doc.add_point(p["x"], p["y"], p["z"], p["code"], p["no"])
            n += 1
        self.log(f"Imported {n} points from {os.path.basename(path)}")
        self.refresh(True)

    def import_dxf(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import DXF", "", "DXF (*.dxf)")
        if path:
            self.log(f"Imported {M.import_dxf(self.doc, path)} DXF entities")
            self.refresh(True)

    def export_dxf(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export DXF", "", "DXF (*.dxf)")
        if path:
            M.export_dxf(self.doc, path if path.endswith(".dxf") else path + ".dxf")
            self.log(f"DXF saved: {path}")

    def export_points(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export points", "", "CSV (*.csv)")
        if path:
            M.write_points(path, self.doc.points)

    # ------------------------------------------------------------ FMB / land
    def label_polygon(self, pts, layer="DIM", area_layer="TEXT"):
        n = len(pts)
        for i in range(n):
            a, b = pts[i], pts[(i + 1) % n]
            self.doc.add_text(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), f"{G.dist(a, b):.2f}", layer)
        ar = G.polygon_area(pts)
        u = G.area_units(ar)
        self.doc.add_text(G.centroid(pts), f"{ar:.2f} sq.m / {u['cent']:.2f} cent", area_layer)

    def last_boundary(self):
        for e in reversed(self.doc.entities):
            if e["kind"] == "poly" and e["layer"] in ("BOUNDARY", "PLOT") and len(e["pts"]) >= 3:
                return e
        raise ValueError("No closed boundary found. Draw/plot one first.")

    def area_report(self):
        e = self.last_boundary()
        self.log(f"Boundary area: {G.area_text(G.polygon_area(e['pts']))}\nPerimeter: {G.perimeter(e['pts']):.3f} m")

    def ladder(self):
        dlg = TableDialog(self, "Ladder / Chain survey (FMB)", ["Chainage", "Left offset", "Right offset"], 20,
                          [("e", "Baseline start E", "0"), ("n", "Baseline start N", "0"),
                           ("az", "Baseline bearing (D-M-S or decimal)", "0")],
                          "Baseline runs along the bearing. Left/right offsets are measured while facing along "
                          "the baseline. Leave 0/blank where there is no offset. You can paste from Excel.")
        if not dlg.exec():
            return
        v = dlg.values()
        rows = []
        for r in dlg.rows():
            f = lambda s: float(s) if s else 0.0
            rows.append((f(r[0]), f(r[1]), f(r[2]) if len(r) > 2 else 0.0))
        start = (float(v["e"]), float(v["n"]))
        lad = G.ladder_points(start, G.parse_angle(v["az"]), rows)
        base = [p for _, p in lad["base"]]
        if len(base) >= 2:
            self.doc.add_poly([base[0], base[-1]], "SECTION", False)
        for side, code in (("left", "L"), ("right", "R")):
            for ch, p in lad[side]:
                b = dict(lad["base"])[ch]
                self.doc.add_poly([b, p], "SECTION", False)
                self.doc.add_point(p[0], p[1], 0.0, f"{code}@{ch:g}")
        poly = G.ladder_boundary(lad)
        if len(poly) >= 3:
            self.doc.add_poly(poly, "BOUNDARY", True)
            self.label_polygon(poly)
            self.log(f"Ladder plot area: {G.area_text(G.polygon_area(poly))}")
        self.refresh(True)

    def traverse(self):
        dlg = TableDialog(self, "Traverse", ["Bearing", "Distance (m)"], 12,
                          [("e", "Start E", "1000"), ("n", "Start N", "1000"),
                           ("closed", "Closed traverse? (yes/no)", "yes")],
                          "One row per leg. For a closed traverse the LAST leg returns to the start; "
                          "misclosure is distributed by the Bowditch rule.")
        if not dlg.exec():
            return
        v = dlg.values()
        legs = [(G.parse_angle(r[0]), float(r[1])) for r in dlg.rows()]
        start = (float(v["e"]), float(v["n"]))
        if v["closed"].lower().startswith("y"):
            pts, ex, ey, prec = G.bowditch(start, legs)
            self.log(f"Traverse misclosure: dE={ex:.4f} dN={ey:.4f}  Linear error={math.hypot(ex, ey):.4f} m  "
                     f"Precision = 1 : {prec:,.0f}")
            pts = pts[:-1]
            self.doc.add_poly(pts, "BOUNDARY", True)
            self.label_polygon(pts)
            self.log(f"Adjusted area: {G.area_text(G.polygon_area(pts))}")
        else:
            pts = G.traverse(start, legs)
            self.doc.add_poly(pts, "BOUNDARY", False)
        for p in pts:
            self.doc.add_point(p[0], p[1], 0.0, "T")
        self.refresh(True)

    def subdivide(self):
        e = self.last_boundary()
        total = G.polygon_area(e["pts"])
        dlg = FormDialog(self, "Divide plot by area",
                         [("a", "Area of first part", f"{total/2:.2f}"), ("u", "Unit (sqm / cent / acre / sqft)", "sqm"),
                          ("az", "Dividing line bearing", "0")],
                         f"Total area = {total:.2f} sq.m. Line is drawn parallel to the bearing you enter.")
        if not dlg.exec():
            return
        v = dlg.values()
        f = {"sqm": 1.0, "cent": G.CENT_M2, "acre": G.ACRE_M2, "sqft": G.SQFT_M2}[v["u"].lower()]
        part, rest, line = G.split_by_area(e["pts"], G.parse_angle(v["az"]), float(v["a"]) * f)
        for poly in (part, rest):
            self.doc.add_poly(poly, "PLOT", True)
            self.label_polygon(poly, "DIM", "TEXT")
        self.log(f"Part 1: {G.area_text(G.polygon_area(part))}\nPart 2: {G.area_text(G.polygon_area(rest))}")
        if line:
            self.log(f"Dividing line length: {G.dist(*line):.3f} m")
        self.refresh()

    # ------------------------------------------------------------ terrain
    def get_tin(self, max_edge=None):
        pts = self.doc.tin_points()
        if len(pts) < 3:
            raise ValueError("Import/add at least 3 points with levels (Z) first.")
        return TIN(pts, max_edge)

    def contours(self):
        dlg = FormDialog(self, "Contours", [("i", "Contour interval (m)", "1.0"), ("m", "Major contour every N", "5"),
                                            ("me", "Max triangle edge (0 = none)", "0")])
        if not dlg.exec():
            return
        v = dlg.values()
        interval, major = float(v["i"]), max(int(float(v["m"])), 1)
        tin = self.get_tin(float(v["me"]) or None)
        self.doc.entities = [e for e in self.doc.entities if e["layer"] not in ("CONTOUR", "CONTOUR_MAJOR")]
        n = 0
        for lvl, line in tin.contours(interval):
            is_major = abs((lvl / interval) % major) < 1e-6 or abs((lvl / interval) % major - major) < 1e-6
            self.doc.add_poly(line, "CONTOUR_MAJOR" if is_major else "CONTOUR", False)
            if is_major:
                self.doc.add_text(line[len(line) // 2], f"{lvl:g}", "CONTOUR_MAJOR")
            n += 1
        self.log(f"{n} contour lines created (RL {tin.zmin:.2f} to {tin.zmax:.2f}).")
        self.refresh()

    def grid_volume(self):
        tin = self.get_tin()
        mean = sum(p[2] for p in tin.pts) / len(tin.pts)
        dlg = FormDialog(self, "Grid volume", [("l", "Formation / design level", f"{mean:.2f}"),
                                               ("c", "Grid cell size (m)", "5")])
        if not dlg.exec():
            return
        v = dlg.values()
        cut, fill, area = tin.grid_volume(float(v["l"]), float(v["c"]))
        self.log(f"Level {float(v['l']):.3f} | Area {area:.1f} sq.m | CUT {cut:.2f} cu.m | FILL {fill:.2f} cu.m | "
                 f"Net {cut-fill:+.2f} cu.m")

    # ------------------------------------------------------------ road
    def road(self):
        al = next((e for e in reversed(self.doc.entities) if e["layer"] == "ALIGNMENT"), None)
        if not al:
            raise ValueError("Draw an alignment first (Road > Draw alignment).")
        tin = self.get_tin()
        z0 = tin.elevation(*al["pts"][0])
        dlg = FormDialog(self, "Road cut / fill", [
            ("int", "Station interval (m)", "20"),
            ("rl", "Formation RL at start", f"{z0:.2f}" if z0 is not None else "100"),
            ("gr", "Longitudinal grade (%)", "0"),
            ("w", "Formation width (m)", "7"),
            ("sc", "Cut slope (H : 1V)", "1"),
            ("sf", "Fill slope (H : 1V)", "2"),
            ("hw", "Survey half-width each side (m)", "25"),
            ("xs", "Draw cross-sections? (yes/no)", "yes")],
            "Ground levels are taken from the TIN of your points. Points must cover the road corridor.")
        if not dlg.exec():
            return
        v = dlg.values()
        rows, tc, tf = R.road_earthwork(tin, al["pts"], float(v["int"]), float(v["rl"]), float(v["gr"]),
                                        float(v["w"]), float(v["sc"]), float(v["sf"]), float(v["hw"]))
        self.last_road = rows
        lines = [f"{'Chainage':>9} {'Ground':>8} {'Formn':>8} {'CutArea':>9} {'FillArea':>9} {'CutVol':>10} {'FillVol':>10}"]
        for r in rows:
            f = lambda x, w=9: f"{x:>{w}.2f}" if x is not None else f"{'n/a':>{w}}"
            lines.append(f"{r['ch']:>9.2f} {f(r['ground'], 8)} {f(r['formation'], 8)} {f(r['cut'])} {f(r['fill'])} "
                         f"{f(r['cut_vol'], 10)} {f(r['fill_vol'], 10)}")
        lines.append(f"TOTAL  CUT = {tc:.2f} cu.m   FILL = {tf:.2f} cu.m   NET = {tc-tf:+.2f} cu.m")
        bad = [r["ch"] for r in rows if r["sec"] is None]
        if bad:
            lines.append("WARNING: no/insufficient ground data at chainage " + ", ".join(f"{c:.0f}" for c in bad))
        self.log("\n".join(lines))
        if v["xs"].lower().startswith("y"):
            self.draw_sections(rows, float(v["w"]))
        self._profile = ProfileDialog(self, rows)
        self._profile.show()

    def draw_sections(self, rows, width):
        self.doc.entities = [e for e in self.doc.entities if e["layer"] not in ("SECTION_X",)]
        ex = self.doc.extents()
        ox0, oy0 = ex[0], ex[1] - 40
        cell_w, cell_h, cols = width + 40, 30, 4
        k = 0
        for r in rows:
            s = r["sec"]
            if not s:
                continue
            ox = ox0 + (k % cols) * cell_w + cell_w / 2
            oy = oy0 - (k // cols) * cell_h
            F = r["formation"]
            self.doc.add_poly([(ox + x, oy + (z - F)) for x, z in s["ground"]], "SECTION", False)
            self.doc.add_poly([(ox + x, oy + (z - F)) for x, z in s["design"]], "ROAD", False)
            self.doc.add_text((ox - 5, oy - 8), f"CH {r['ch']:.0f}  Cut {s['cut']:.1f}  Fill {s['fill']:.1f} sq.m", "TEXT")
            k += 1

    def export_road(self):
        if not self.last_road:
            raise ValueError("Run the road calculation first.")
        path, _ = QFileDialog.getSaveFileName(self, "Export road table", "", "CSV (*.csv)")
        if path:
            with open(path, "w", newline="") as fh:
                w = csv.writer(fh)
                w.writerow(["Chainage", "E", "N", "Ground RL", "Formation RL", "Cut area", "Fill area", "Cut vol", "Fill vol"])
                for r in self.last_road:
                    w.writerow([r["ch"], r["x"], r["y"], r["ground"], r["formation"], r["cut"], r["fill"],
                                r["cut_vol"], r["fill_vol"]])

    # ------------------------------------------------------------ construction
    def stakeout(self):
        if len(self.doc.points) < 2:
            raise ValueError("Need at least 2 points (station + backsight).")
        dlg = FormDialog(self, "Stake-out", [("occ", "Occupied station point no.", self.doc.points[0]["no"]),
                                             ("bs", "Backsight point no.", self.doc.points[1]["no"])])
        if not dlg.exec():
            return
        v = dlg.values()
        o, b = self.doc.find_point(v["occ"]), self.doc.find_point(v["bs"])
        if not o or not b:
            raise ValueError("Point number not found.")
        o_xy, b_xy = (o["x"], o["y"]), (b["x"], b["y"])
        az_bs = G.azimuth(o_xy, b_xy)
        self.log(f"STAKE-OUT from {o['no']} backsight {b['no']} (azimuth to BS {G.to_dms(az_bs)})\n"
                 f"{'Pt':>6} {'Azimuth':>14} {'Hor.angle':>14} {'Dist(m)':>10}")
        for p in self.doc.points:
            if p is o or p is b:
                continue
            az = G.azimuth(o_xy, (p["x"], p["y"]))
            self.log(f"{str(p['no']):>6} {G.to_dms(az):>14} {G.to_dms((az - az_bs) % 360):>14} "
                     f"{G.dist(o_xy, (p['x'], p['y'])):>10.3f}")


def main():
    app = QApplication(sys.argv)
    w = MainWindow()
    w.show()
    sys.exit(app.exec())
