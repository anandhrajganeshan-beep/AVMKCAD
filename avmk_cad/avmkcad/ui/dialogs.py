from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QLineEdit, QDialogButtonBox,
                               QTableWidget, QTableWidgetItem, QPushButton, QApplication, QFileDialog, QWidget, QLabel)
from PySide6.QtGui import QPainter, QPen, QColor
from PySide6.QtCore import Qt, QPointF


class FormDialog(QDialog):
    """fields = [(key, label, default)] -> .values() dict of strings"""
    def __init__(self, parent, title, fields, note=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        lay = QVBoxLayout(self)
        if note:
            lab = QLabel(note); lab.setWordWrap(True); lay.addWidget(lab)
        form = QFormLayout()
        self.edits = {}
        for key, label, default in fields:
            e = QLineEdit(str(default))
            form.addRow(label, e)
            self.edits[key] = e
        lay.addLayout(form)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def values(self):
        return {k: e.text().strip() for k, e in self.edits.items()}


class TableDialog(QDialog):
    """Editable table with paste-from-Excel and CSV load. Returns rows of strings."""
    def __init__(self, parent, title, headers, rows=15, fields=None, note=None):
        super().__init__(parent)
        self.setWindowTitle(title); self.resize(520, 560)
        lay = QVBoxLayout(self)
        if note:
            lab = QLabel(note); lab.setWordWrap(True); lay.addWidget(lab)
        self.edits = {}
        if fields:
            form = QFormLayout()
            for key, label, default in fields:
                e = QLineEdit(str(default)); form.addRow(label, e); self.edits[key] = e
            lay.addLayout(form)
        self.table = QTableWidget(rows, len(headers))
        self.table.setHorizontalHeaderLabels(headers)
        lay.addWidget(self.table)
        row = QHBoxLayout()
        for text, fn in (("Paste (Excel)", self.paste), ("Load CSV", self.load_csv), ("+ Rows", self.add_rows)):
            b = QPushButton(text); b.clicked.connect(fn); row.addWidget(b)
        lay.addLayout(row)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def _fill(self, rows):
        if len(rows) > self.table.rowCount():
            self.table.setRowCount(len(rows))
        for r, vals in enumerate(rows):
            for c, v in enumerate(vals[: self.table.columnCount()]):
                self.table.setItem(r, c, QTableWidgetItem(v.strip()))

    def paste(self):
        txt = QApplication.clipboard().text()
        rows = [ln.replace(",", "\t").split("\t") for ln in txt.splitlines() if ln.strip()]
        self._fill(rows)

    def load_csv(self):
        path, _ = QFileDialog.getOpenFileName(self, "Load CSV", "", "CSV/TXT (*.csv *.txt)")
        if path:
            rows = []
            with open(path, encoding="utf-8-sig") as f:
                for ln in f:
                    if ln.strip():
                        rows.append(ln.replace(";", ",").strip().split(","))
            self._fill(rows)

    def add_rows(self):
        self.table.setRowCount(self.table.rowCount() + 10)

    def values(self):
        return {k: e.text().strip() for k, e in self.edits.items()}

    def rows(self):
        out = []
        for r in range(self.table.rowCount()):
            vals = []
            for c in range(self.table.columnCount()):
                it = self.table.item(r, c)
                vals.append(it.text().strip() if it else "")
            if any(vals):
                out.append(vals)
        return out


class ProfileDialog(QDialog):
    """Longitudinal profile: ground (cyan) vs formation (yellow)."""
    def __init__(self, parent, rows):
        super().__init__(parent)
        self.setWindowTitle("Longitudinal Profile"); self.resize(900, 420)
        self.rows = [r for r in rows if r["ground"] is not None]

    def paintEvent(self, ev):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(20, 24, 30))
        if len(self.rows) < 2:
            p.setPen(Qt.white); p.drawText(20, 40, "Not enough ground data"); return
        W, H, m = self.width(), self.height(), 50
        chs = [r["ch"] for r in self.rows]
        zs = [r["ground"] for r in self.rows] + [r["formation"] for r in self.rows]
        c0, c1, z0, z1 = min(chs), max(chs), min(zs) - 1, max(zs) + 1
        X = lambda c: m + (c - c0) / ((c1 - c0) or 1) * (W - 2 * m)
        Y = lambda z: H - m - (z - z0) / ((z1 - z0) or 1) * (H - 2 * m)
        p.setPen(QPen(QColor(90, 90, 90), 1))
        for r in self.rows:
            p.drawLine(QPointF(X(r["ch"]), m), QPointF(X(r["ch"]), H - m))
            p.setPen(QColor(200, 200, 200)); p.drawText(int(X(r["ch"])) - 12, H - m + 14, f"{r['ch']:.0f}")
            p.setPen(QPen(QColor(90, 90, 90), 1))
        for key, col in (("ground", QColor(0, 220, 255)), ("formation", QColor(255, 220, 0))):
            p.setPen(QPen(col, 2))
            for a, b in zip(self.rows[:-1], self.rows[1:]):
                p.drawLine(QPointF(X(a["ch"]), Y(a[key])), QPointF(X(b["ch"]), Y(b[key])))
        p.setPen(QColor(0, 220, 255)); p.drawText(m, 20, "Ground RL")
        p.setPen(QColor(255, 220, 0)); p.drawText(m + 100, 20, "Formation RL")
        p.setPen(QColor(200, 200, 200)); p.drawText(10, int(Y(z0 + 1)), f"{z0 + 1:.1f}"); p.drawText(10, int(Y(z1 - 1)), f"{z1 - 1:.1f}")
