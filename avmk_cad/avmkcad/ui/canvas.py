from PySide6.QtCore import Qt, Signal, QRectF, QPointF
from PySide6.QtGui import QPen, QColor, QPainter, QPainterPath, QBrush, QTransform
from PySide6.QtWidgets import (QGraphicsView, QGraphicsScene, QGraphicsSimpleTextItem, QGraphicsItem,
                               QGraphicsEllipseItem, QGraphicsPathItem)

LAYER_RGB = {"BOUNDARY": (80, 255, 120), "DIM": (120, 220, 255), "TEXT": (230, 230, 230),
             "CONTOUR": (255, 150, 255), "CONTOUR_MAJOR": (255, 90, 90), "ALIGNMENT": (90, 160, 255),
             "ROAD": (90, 160, 255), "POINTS": (255, 255, 0), "SECTION": (160, 160, 160), "PLOT": (255, 200, 0)}


def _pen(rgb, w=0):
    p = QPen(QColor(*rgb)); p.setCosmetic(True); p.setWidth(w); return p


class Canvas(QGraphicsView):
    mouse_moved = Signal(float, float)
    picked = Signal(float, float)
    finished = Signal()

    def __init__(self, doc):
        super().__init__()
        self.doc = doc
        self.sc = QGraphicsScene(self)
        self.sc.setSceneRect(-1000, -1000, 2000, 2000)
        self.setScene(self.sc)
        self.setRenderHint(QPainter.Antialiasing)
        self.setBackgroundBrush(QColor(20, 24, 30))
        self.scale(1, -1)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setMouseTracking(True)
        self.tool_active = False
        self.show_pno = True
        self.show_z = True
        self._pan = None
        self._temp = []

    # ----- drawing -----
    def update_scene_rect(self):
        ex = self.doc.extents()
        if not ex:
            self.sc.setSceneRect(-1000, -1000, 2000, 2000)
            return
        x0, y0, x1, y1 = ex
        s = max(x1 - x0, y1 - y0, 10.0) * 20
        self.sc.setSceneRect(x0 - s, y0 - s, (x1 - x0) + 2 * s, (y1 - y0) + 2 * s)

    def redraw(self):
        self.sc.clear()
        self.update_scene_rect()
        self._temp = []
        for e in self.doc.entities:
            rgb = LAYER_RGB.get(e["layer"], (230, 230, 230))
            if e["kind"] == "poly":
                path = QPainterPath()
                pts = e["pts"]
                if not pts:
                    continue
                path.moveTo(*pts[0])
                for p in pts[1:]:
                    path.lineTo(*p)
                if e.get("closed"):
                    path.closeSubpath()
                it = QGraphicsPathItem(path)
                it.setPen(_pen(rgb, 2 if e["layer"] == "CONTOUR_MAJOR" else 0))
                self.sc.addItem(it)
            else:
                self._text(e["p"], e["text"], rgb)
        for p in self.doc.points:
            dot = QGraphicsEllipseItem(-3, -3, 6, 6)
            dot.setFlag(QGraphicsItem.ItemIgnoresTransformations)
            dot.setPen(_pen(LAYER_RGB["POINTS"])); dot.setPos(p["x"], p["y"])
            self.sc.addItem(dot)
            if self.show_pno:
                self._text((p["x"], p["y"]), str(p["no"]), (255, 255, 255), dx=6, dy=-14)
            if self.show_z and p["z"]:
                self._text((p["x"], p["y"]), f"{p['z']:.2f}", (150, 150, 150), dx=6, dy=2)

    def _text(self, pos, text, rgb, dx=4, dy=-12):
        t = QGraphicsSimpleTextItem(text)
        t.setBrush(QBrush(QColor(*rgb)))
        t.setFlag(QGraphicsItem.ItemIgnoresTransformations)
        t.setPos(pos[0], pos[1])
        t.setTransform(QTransform.fromTranslate(dx, dy))
        self.sc.addItem(t)

    def set_temp(self, pts, cursor=None):
        for it in self._temp:
            self.sc.removeItem(it)
        self._temp = []
        seq = list(pts) + ([cursor] if cursor else [])
        if len(seq) >= 2:
            path = QPainterPath(); path.moveTo(*seq[0])
            for p in seq[1:]:
                path.lineTo(*p)
            it = QGraphicsPathItem(path); it.setPen(_pen((255, 255, 0)))
            self.sc.addItem(it); self._temp.append(it)

    def zoom_extents(self):
        ex = self.doc.extents()
        if not ex:
            return
        x0, y0, x1, y1 = ex
        pad = max(x1 - x0, y1 - y0, 1.0) * 0.08
        self.fitInView(QRectF(x0 - pad, y0 - pad, x1 - x0 + 2 * pad, y1 - y0 + 2 * pad), Qt.KeepAspectRatio)

    # ----- interaction -----
    def snap(self, sp):
        tol = 12.0 / max(abs(self.transform().m11()), 1e-12)
        best, bd = None, tol
        for p in self.doc.points:
            d = ((p["x"] - sp.x()) ** 2 + (p["y"] - sp.y()) ** 2) ** 0.5
            if d < bd:
                best, bd = (p["x"], p["y"]), d
        return best or (sp.x(), sp.y())

    def wheelEvent(self, ev):
        f = 1.2 if ev.angleDelta().y() > 0 else 1 / 1.2
        self.scale(f, f)

    def mousePressEvent(self, ev):
        if ev.button() == Qt.MiddleButton:
            self._pan = ev.position(); self.setCursor(Qt.ClosedHandCursor); return
        if ev.button() == Qt.LeftButton and self.tool_active:
            x, y = self.snap(self.mapToScene(ev.position().toPoint()))
            self.picked.emit(x, y); return
        if ev.button() == Qt.RightButton and self.tool_active:
            self.finished.emit(); return
        super().mousePressEvent(ev)

    def mouseDoubleClickEvent(self, ev):
        if self.tool_active and ev.button() == Qt.LeftButton:
            self.finished.emit()

    def mouseMoveEvent(self, ev):
        if self._pan is not None:
            d = ev.position() - self._pan
            self._pan = ev.position()
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - int(d.x()))
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - int(d.y()))
            return
        sp = self.snap(self.mapToScene(ev.position().toPoint()))
        self.mouse_moved.emit(*sp)
        super().mouseMoveEvent(ev)

    def mouseReleaseEvent(self, ev):
        if ev.button() == Qt.MiddleButton:
            self._pan = None
            self.setCursor(Qt.CrossCursor if self.tool_active else Qt.ArrowCursor)
        super().mouseReleaseEvent(ev)

    def keyPressEvent(self, ev):
        if ev.key() == Qt.Key_Escape and self.tool_active:
            self.finished.emit()
        super().keyPressEvent(ev)
