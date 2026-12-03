"""Review page, right side (and the big view's, I): everything about the photo under the cursor.

The photo with its overlays, the head at 100% next to the group's sharpest frame (so a "blurry" verdict
can be checked at a glance), camera / lens / exposure, the three verdicts in plain words with their
numbers, why it is to be deleted, how its ranking score is made up, and the keys.

The panel works for a host: the review page, or the big view (viewer.Viewer). The host has root, cache and
by_id, and decide_cur(d), toggle_pick(), species_key(), compare_key() acting on its current photo.
"""
from collections import OrderedDict
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget
from qfluentwidgets import (BodyLabel, CaptionLabel, FlowLayout, PushButton, ScrollArea, StrongBodyLabel,
                            isDarkTheme)
from qfluentwidgets import FluentIcon as FIF

from ..i18n import tr
from .info import (CURSOR, DELETE, EYE, GOLD, KEEP, LEVEL, bird_area, camera_line, expo_verdict, exposure_parts,
                   focus_level, focus_text, font, sharp_verdict, size_word, why_text)

PANEL_W = 360
IMG_W, IMG_H = 308, 182
CROP_W, CROP_H = 150, 96


def _ink(dark):
    return (QColor(242, 242, 242), QColor(200, 200, 200), QColor(150, 150, 150)) if dark else \
        (QColor(25, 25, 25), QColor(60, 60, 60), QColor(92, 92, 92))


class PhotoView(QWidget):
    """A photo fitted into the widget, with the bird box (dashed), eye circle (blue) and AF point (red)."""

    def __init__(self, w, h, overlays=True, parent=None):
        super().__init__(parent)
        self.setFixedSize(w, h)
        self.img, self.rec, self.overlays, self.border = None, None, overlays, None

    def set(self, img, rec=None, border=None):
        self.img, self.rec, self.border = img, rec, border
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(self.rect()), 6, 6)
        p.fillPath(clip, QColor(0, 0, 0))
        if self.img is not None and not self.img.isNull():
            p.save()
            p.setClipPath(clip)
            iw, ih = self.img.width(), self.img.height()
            k = min(self.width() / iw, self.height() / ih) if self.overlays else max(self.width() / iw, self.height() / ih)
            t = QRectF((self.width() - iw * k) / 2, (self.height() - ih * k) / 2, iw * k, ih * k)
            p.drawImage(t, self.img)
            p.restore()
            r = self.rec
            if self.overlays and r:
                def pt(x, y):
                    return QPointF(t.x() + x * t.width(), t.y() + y * t.height())
                if r.get("bbox"):
                    b = r["bbox"]
                    p.setPen(QPen(QColor(255, 255, 255, 190), 1, Qt.DashLine))
                    p.drawRect(QRectF(pt(b[0], b[1]), pt(b[2], b[3])))
                if r.get("eye_ok") and r.get("head"):
                    c = pt(r["head"][0], r["head"][1])
                    rad = max(r["head"][2] * t.width(), 4)
                    p.setPen(QPen(EYE, 1.5))
                    p.drawEllipse(c, rad, rad)
                from .viewer import draw_af
                draw_af(p, r, t, pen=1.5, cross=6)
        if self.border is not None:
            p.setPen(QPen(self.border, 2))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 6, 6)


class Chip(QWidget):
    """Verdict chip (coloured dot + text) or a plain value chip."""

    def __init__(self, text="", level=None, parent=None):
        super().__init__(parent)
        self.text, self.level = text, level
        self._fit()

    def set(self, text, level=None):
        self.text, self.level = text, level
        self._fit()
        self.update()

    def _fit(self):
        from PySide6.QtGui import QFontMetrics
        w = QFontMetrics(font(12)).horizontalAdvance(self.text) + (24 if self.level else 14)
        self.setFixedSize(w, 22)

    def paintEvent(self, _):
        dark = isDarkTheme()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 16) if dark else QColor(0, 0, 0, 12))
        p.drawRoundedRect(QRectF(self.rect()), 4, 4)
        x = 7
        if self.level:
            p.setBrush(LEVEL.get(self.level, LEVEL["neutral"]))
            p.drawEllipse(QRectF(7, 8, 6, 6))
            x = 17
        p.setFont(font(12))
        hi, mid, _ = _ink(dark)
        p.setPen(QColor(255, 180, 178) if self.level == "bad" and dark else QColor(190, 40, 40) if self.level == "bad"
                 else (hi if self.level else mid))
        p.drawText(QRectF(x, 0, self.width() - x, self.height()), Qt.AlignLeft | Qt.AlignVCenter, self.text)


class ChipRow(QWidget):
    """Plain value chips (focal length, aperture ...), wrapped onto as many lines as they need."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.texts = []

    def set(self, texts):
        self.texts = list(texts)
        self.setFixedHeight(self._layout(self.width() or PANEL_W - 36)[1])
        self.update()

    def _layout(self, width):
        from PySide6.QtGui import QFontMetrics
        fm = QFontMetrics(font(12))
        x = y = 0
        boxes = []
        for t in self.texts:
            w = fm.horizontalAdvance(t) + 14
            if x and x + w > width:
                x, y = 0, y + 28
            boxes.append((QRectF(x, y, w, 22), t))
            x += w + 6
        return boxes, (y + 22 if self.texts else 0)

    def resizeEvent(self, e):
        self.setFixedHeight(self._layout(self.width())[1])

    def paintEvent(self, _):
        dark = isDarkTheme()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setFont(font(12))
        for r, t in self._layout(self.width())[0]:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, 16) if dark else QColor(0, 0, 0, 12))
            p.drawRoundedRect(r, 4, 4)
            p.setPen(_ink(dark)[1])
            p.drawText(r, Qt.AlignCenter, t)


class Badge(QWidget):
    """留 / 删 pill (with ·已移走 / ·手动 ...)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.text, self.color = "", KEEP

    def set(self, text, color):
        from PySide6.QtGui import QFontMetrics
        self.text, self.color = text, color
        self.setFixedSize(QFontMetrics(font(12, bold=True)).horizontalAdvance(text) + 16, 22)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(self.color)
        p.drawRoundedRect(QRectF(self.rect()), 11, 11)
        p.setFont(font(12, bold=True))
        p.setPen(QColor(6, 33, 15) if self.color == KEEP else QColor(42, 6, 6) if self.color == DELETE
                 else QColor(42, 31, 0) if self.color == GOLD else QColor(255, 255, 255))
        p.drawText(QRectF(self.rect()), Qt.AlignCenter, self.text)


class Bar(QWidget):
    """One part of the ranking score: label (weight) ▮▮▮▯ value."""

    def __init__(self, label, weight, color, new=False, parent=None):
        super().__init__(parent)
        self.label, self.weight, self.color, self.new, self.value = label, weight, color, new, 0.0
        self.setFixedHeight(22)

    def set(self, v):
        self.value = float(v)
        self.update()

    def paintEvent(self, _):
        dark = isDarkTheme()
        hi, mid, low = _ink(dark)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setFont(font(12))
        p.setPen(mid)
        p.drawText(QRectF(0, 0, 70, 22), Qt.AlignLeft | Qt.AlignVCenter, self.label)
        p.setPen(low)
        x = p.fontMetrics().horizontalAdvance(self.label) + 6
        p.drawText(QRectF(x, 0, 40, 22), Qt.AlignLeft | Qt.AlignVCenter, self.weight)
        if self.new:
            x += p.fontMetrics().horizontalAdvance(self.weight) + 6
            p.setFont(font(10.5))
            w = p.fontMetrics().horizontalAdvance(tr("新")) + 8
            p.setPen(QPen(QColor(76, 195, 138, 140), 1))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(QRectF(x, 4, w, 14), 3, 3)
            p.setPen(QColor(76, 195, 138))
            p.drawText(QRectF(x, 4, w, 14), Qt.AlignCenter, tr("新"))
        bx, bw = 124, self.width() - 124 - 42
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 22) if dark else QColor(0, 0, 0, 18))
        p.drawRoundedRect(QRectF(bx, 8, bw, 6), 3, 3)
        p.setBrush(self.color)
        p.drawRoundedRect(QRectF(bx, 8, bw * max(0.0, min(1.0, self.value)), 6), 3, 3)
        p.setFont(font(12))
        p.setPen(hi)
        p.drawText(QRectF(self.width() - 40, 0, 40, 22), Qt.AlignRight | Qt.AlignVCenter, f"{self.value:.2f}")


def _crops(paths_heads, size):
    """Background job: (QImage of the photo scaled for the panel, [100% crop QImage per (path, centre)])."""
    from ..analyze import load_image
    out = []
    cache = {}
    for path, centre in paths_heads:
        if path not in cache:
            cache[path] = load_image(path)
        im = cache[path]
        W, H = im.size
        w, h = size
        cx, cy = centre[0] * W, centre[1] * H
        x0 = int(min(max(cx - w / 2, 0), max(W - w, 0)))
        y0 = int(min(max(cy - h / 2, 0), max(H - h, 0)))
        c = im.crop((x0, y0, x0 + w, y0 + h)).convert("RGB")
        out.append(QImage(c.tobytes(), c.width, c.height, 3 * c.width, QImage.Format_RGB888).copy())
    return out


def head_centre(r):
    """Where the 100% crop is centred: the eye, else the top third of the bird box, else the sharpest spot of a
    frame without a subject (analyze.measure_frame), else the middle."""
    if r.get("eye_ok") and r.get("head"):
        return r["head"][0], r["head"][1]
    b = r.get("bbox")
    if b:
        return (b[0] + b[2]) / 2, b[1] + (b[3] - b[1]) / 3
    from ..analyze import frame_spot
    return frame_spot(r) or (0.5, 0.5)


class EdgeHandle(QWidget):
    """The thin strip between the photos and the panel: a tab with a chevron; a click hides the panel to the
    page's edge (the strip stays, pointing back) or brings it back."""
    clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedWidth(18)
        self.setCursor(Qt.PointingHandCursor)
        self.setMouseTracking(True)
        self.open, self.hover = True, False
        self.set_open(True)

    def set_open(self, v):
        self.open = v
        self.setToolTip(tr("收起照片信息 · I") if v else tr("展开照片信息 · I"))
        self.update()

    def enterEvent(self, e):
        self.hover = True
        self.update()

    def leaveEvent(self, e):
        self.hover = False
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit()

    def paintEvent(self, _):
        dark = isDarkTheme()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self.hover:
            p.fillRect(self.rect(), QColor(255, 255, 255, 10) if dark else QColor(0, 0, 0, 8))
        tab = QRectF(2, self.height() / 2 - 34, self.width() - 4, 68)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 40 if self.hover else 22) if dark else QColor(0, 0, 0, 30 if self.hover else 16))
        p.drawRoundedRect(tab, 5, 5)
        c = tab.center()
        d = 4 if self.open else -4  # › hides to the right, ‹ brings it back
        p.setPen(QPen(QColor(230, 230, 230) if dark else QColor(60, 60, 60), 1.8, Qt.SolidLine, Qt.RoundCap,
                      Qt.RoundJoin))
        p.drawLine(QPointF(c.x() - d / 2, c.y() - 6), QPointF(c.x() + d / 2, c.y()))
        p.drawLine(QPointF(c.x() + d / 2, c.y()), QPointF(c.x() - d / 2, c.y() + 6))


def info_row(parent_layout, label, label_w=76):
    """One 'label | verdict chip / explanation under it' row; returns (label, chip, explanation).

    The chip is added left-aligned: a fixed-size chip alone (no explanation under it) otherwise leaves the
    row nothing that can grow, and Qt spreads the spare width between label and chip - rows without an
    explanation then sat further right than the others."""
    from .ui import subtle
    row = QHBoxLayout()
    row.setSpacing(10)
    lab = subtle(BodyLabel(label))
    lab.setFixedWidth(label_w)
    lab.setFixedHeight(22)
    chip = Chip()
    sub = subtle(CaptionLabel())
    sub.setWordWrap(True)
    box = QVBoxLayout()
    box.setSpacing(3)
    box.addWidget(chip, 0, Qt.AlignLeft)
    box.addWidget(sub)
    row.addWidget(lab, 0, Qt.AlignTop)
    row.addLayout(box, 1)
    parent_layout.addLayout(row)
    return lab, chip, sub


class DetailPanel(QWidget):
    def __init__(self, page, viewer=False):
        """page: the host (see the module's docstring); viewer: inside the big view (an opaque background, no
        "big view" button, no key list: the big view lists its keys along its top)."""
        super().__init__(page)
        self.page, self.rec, self.group, self.viewer = page, None, [], viewer
        self._crop_cache = OrderedDict()  # (id, w, h) -> QImage
        self._jobs = set()
        self.setFixedWidth(PANEL_W)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.scroll = ScrollArea(self)
        self.scroll.setWidgetResizable(True)
        self.scroll.setFocusPolicy(Qt.NoFocus)
        self.scroll.setStyleSheet("QScrollArea{background: transparent; border: none}")
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget()
        inner.setStyleSheet("background: transparent")
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(8)
        self.scroll.setWidget(inner)
        outer.addWidget(self.scroll)

        self.photo = PhotoView(IMG_W, IMG_H)
        lay.addWidget(self.photo)
        crops = QHBoxLayout()
        crops.setSpacing(8)
        self.crop_a, self.crop_b = PhotoView(CROP_W, CROP_H, False), PhotoView(CROP_W, CROP_H, False)
        self.cap_a, self.cap_b = CaptionLabel(), CaptionLabel()
        for c in (self.cap_a, self.cap_b):
            c.setWordWrap(True)
            c.setFixedWidth(CROP_W)
        for v, c in ((self.crop_a, self.cap_a), (self.crop_b, self.cap_b)):
            col = QVBoxLayout()
            col.setSpacing(3)
            col.addWidget(v)
            col.addWidget(c)
            crops.addLayout(col)
        lay.addLayout(crops)

        head = QHBoxLayout()
        head.setSpacing(8)
        self.badge = Badge()
        self.star = Badge()
        self.name = StrongBodyLabel()
        self.name.setFont(font(15, bold=True))
        self.rank = CaptionLabel()
        self.name.setMinimumWidth(10)
        head.addWidget(self.badge)
        head.addWidget(self.star)
        head.addWidget(self.name, 1)
        lay.addSpacing(4)
        lay.addLayout(head)
        self.species = BodyLabel()
        self.species.setWordWrap(True)
        self.camera = CaptionLabel()
        self.camera.setWordWrap(True)
        sp_row = QHBoxLayout()
        sp_row.setSpacing(4)
        sp_row.addWidget(self.species, 1)
        from qfluentwidgets import TransparentToolButton
        self.sp_btn = TransparentToolButton(FIF.EDIT)
        self.sp_btn.setFixedSize(26, 26)
        self.sp_btn.setFocusPolicy(Qt.NoFocus)
        self.sp_btn.setToolTip(tr("更正鸟种 · E：选中多张时一起修改"))
        self.sp_btn.clicked.connect(lambda: self.page.species_key())
        sp_row.addWidget(self.sp_btn, 0, Qt.AlignTop)
        sp_row.addWidget(self.rank, 0, Qt.AlignTop)
        lay.addLayout(sp_row)
        lay.addWidget(self.camera)
        self.chips = ChipRow()
        lay.addWidget(self.chips)

        self.why = QFrame()
        wl = QVBoxLayout(self.why)
        wl.setContentsMargins(12, 8, 12, 9)
        wl.setSpacing(2)
        self.why_title = StrongBodyLabel(tr("删除原因"))
        self.why_text = CaptionLabel()
        self.why_text.setWordWrap(True)
        wl.addWidget(self.why_title)
        wl.addWidget(self.why_text)
        lay.addWidget(self.why)

        self.eval_box = QWidget()
        rows_lay = QVBoxLayout(self.eval_box)
        rows_lay.setContentsMargins(0, 0, 0, 0)
        rows_lay.setSpacing(6)
        self.rows = {}
        for key, label in (("sharp", tr("清晰度")), ("focus", tr("对焦点")), ("expo", tr("曝光")), ("size", tr("鸟身占比"))):
            self.rows[key] = info_row(rows_lay, label)
        lay.addSpacing(2)
        lay.addWidget(self.eval_box)

        self.score_box = QWidget()
        sl = QVBoxLayout(self.score_box)
        sl.setContentsMargins(0, 6, 0, 0)
        sl.setSpacing(2)
        top = QHBoxLayout()
        top.addWidget(StrongBodyLabel(tr("排名分")))
        cap = CaptionLabel(tr("组内比较，0–1"))
        top.addWidget(cap)
        top.addStretch(1)
        self.total = StrongBodyLabel()
        top.addWidget(self.total)
        sl.addLayout(top)
        self.bars = {"sharp": Bar(tr("清晰度"), "70%", KEEP), "eye": Bar(tr("眼部可见"), "10%", EYE),
                     "size": Bar(tr("鸟身大小"), "10%", QColor(76, 195, 138), new=True)}
        for b in self.bars.values():
            sl.addWidget(b)
        self.expo_note = CaptionLabel()
        self.expo_note.setWordWrap(True)
        sl.addWidget(self.expo_note)
        lay.addWidget(self.score_box)

        btns = QHBoxLayout()
        btns.setSpacing(6)
        from qfluentwidgets import ToolButton
        self.keep_btn = PushButton(FIF.ACCEPT, tr("留"))
        self.del_btn = PushButton(FIF.CLOSE, tr("删"))
        self.pick_btn = ToolButton(FIF.HEART)
        self.view_btn = ToolButton(FIF.ZOOM_IN)
        self.cmp_btn = ToolButton(FIF.TILES)
        self.keep_btn.setToolTip(tr("保留 · 回车"))
        self.del_btn.setToolTip(tr("删除 · X"))
        self.pick_btn.setToolTip(tr("精选 / 取消精选 · F"))
        self.view_btn.setToolTip(tr("查看大图 · 空格"))
        self.cmp_btn.setToolTip(tr("对比 · C：先选一张，再在另一张上按 C，两张并排比较"))
        for b in (self.keep_btn, self.del_btn):
            b.setFocusPolicy(Qt.NoFocus)
            btns.addWidget(b, 1)
        for b in (self.pick_btn, self.view_btn, self.cmp_btn):
            b.setFocusPolicy(Qt.NoFocus)
            btns.addWidget(b)
        lay.addSpacing(4)
        lay.addLayout(btns)
        from .ui import KeyCaps
        self.keys = KeyCaps([(tr("回车"), tr("保留")), ("X", tr("删除")), ("F", tr("精选")), (tr("空格"), tr("大图")),
                             ("E", tr("改鸟种")), ("C", tr("对比")), ("← → ↑ ↓", tr("选择")), ("Shift", tr("多选")),
                             ("Tab", tr("下一组")), ("N", tr("不是鸟")), ("I", tr("收起面板"))])
        lay.addWidget(self.keys)
        lay.addStretch(1)
        if viewer:
            self.keys.hide()

        self.keep_btn.clicked.connect(lambda: self.page.decide_cur("keep"))
        self.del_btn.clicked.connect(lambda: self.page.decide_cur("delete"))
        self.pick_btn.clicked.connect(lambda: self.page.toggle_pick())
        self.view_btn.clicked.connect(lambda: self.page.open_viewer(self.page.cur) if self.page.cur else None)
        self.cmp_btn.clicked.connect(lambda: self.page.compare_key())
        self._timer = QTimer(self, singleShot=True, interval=160, timeout=self._load_crops)
        self.show_rec(None, [])

    def paintEvent(self, _):
        p = QPainter(self)
        dark = isDarkTheme()
        if self.viewer:  # over the big view's own (dialog) background
            p.fillRect(self.rect(), QColor(32, 32, 32) if dark else QColor(243, 243, 243))
        p.fillRect(self.rect(), QColor(255, 255, 255, 5) if dark else QColor(0, 0, 0, 5))
        p.setPen(QColor(255, 255, 255, 16) if dark else QColor(0, 0, 0, 22))
        p.drawLine(0, 0, 0, self.height())

    # ---------- content ----------
    def show_rec(self, rec, group):
        from ..core import is_pick, moved_dir
        from .review import badge_text, is_manual, meta_text, species_text, thumb_pixmap
        self.rec, self.group = rec, list(group)
        dark = isDarkTheme()
        self.why.setStyleSheet("QFrame{background: %s; border: 1px solid %s; border-radius: 6px}"
                               % (("rgba(239,95,92,26)", "rgba(239,95,92,64)") if dark else
                                  ("rgba(239,95,92,20)", "rgba(239,95,92,80)")))
        self.why_title.setStyleSheet("color: %s; border: none; background: transparent" % ("#ffb4b2" if dark else "#b42318"))
        # its own colour: the label's stylesheet is replaced here, and the big view's dialog has a dark palette
        self.why_text.setStyleSheet("color: %s; border: none; background: transparent" % ("#e6e6e6" if dark else "#3a1d1b"))
        visible = rec is not None
        for w in (self.photo, self.crop_a, self.crop_b, self.cap_a, self.cap_b, self.badge, self.star, self.name,
                  self.rank, self.species, self.sp_btn, self.camera, self.chips, self.why, self.eval_box, self.score_box, self.keep_btn,
                  self.del_btn, self.pick_btn, self.view_btn):
            w.setVisible(visible)
        self.view_btn.setVisible(visible and not self.viewer)
        if not visible:
            return
        dec = rec.get("decision")
        col = KEEP if dec == "keep" else DELETE if dec == "delete" else QColor(140, 140, 140)
        # photo: the cached thumbnail now, the original's head crops when they are loaded
        cache = getattr(self.page, "cache", None)
        pix = thumb_pixmap(cache / "thumbs" / f"{rec['id']}.jpg", IMG_W, IMG_H, self.devicePixelRatioF()) \
            if cache is not None else None
        self.photo.set(pix.toImage() if pix is not None and not pix.isNull() else None, rec)
        from ..grouping import is_ranked
        ranked = is_ranked(rec) and dec in ("keep", "delete")
        self.badge.set(badge_text(rec) + (tr("·手动") if is_manual(rec) else ""), col)
        self.star.set(tr("★ 精选"), GOLD)
        self.star.setVisible(is_pick(rec))
        self.name.setText(rec["path"].rsplit("/", 1)[-1])
        self.rank.setText(tr("组内 #{k} / {n}", k=rec.get("rank"), n=len(group)) if ranked and rec.get("rank") else "")
        sp = species_text(rec)
        self.species.setText(sp if sp else meta_text(rec))
        self.sp_btn.setVisible(rec.get("status") == "bird")
        info = rec.get("info") or {}
        self.camera.setText(camera_line(info) or tr("未读取到相机信息"))
        self.camera.setVisible(True)
        when = ""
        if rec.get("time"):
            import time as _t
            when = _t.strftime("%H:%M:%S", _t.localtime(rec["time"]))
        self.chips.set(exposure_parts(info) + ([when] if when else []))
        # why deleted
        ref = self.page.by_id.get(rec.get("ref")) if rec.get("ref") else None
        why = why_text(rec, ref) if dec == "delete" else ""
        self.why_text.setText(why)
        self.why.setVisible(bool(why))
        # verdicts
        self.eval_box.setVisible(ranked)
        self.score_box.setVisible(ranked)
        if ranked:
            best = [x for x in group if x.get("status") == rec.get("status")]
            sw, sl = sharp_verdict(rec)
            parts = []
            if rec.get("eye_ok") and rec.get("eye_sharp"):
                parts.append(tr("头部 {e}", e=f"{rec['eye_sharp']:.0f}"))
            parts.append(tr("鸟身 {b}", b=f"{rec.get('bird_sharp', 0):.0f}") if rec.get("status") == "bird" else
                         tr("主体 {b}", b=f"{rec.get('bird_sharp', 0):.0f}") if rec.get("bbox") else
                         tr("画面最清晰处 {b}", b=f"{rec.get('bird_sharp', 0):.0f}"))
            if ref is not None and ref is not rec:
                parts.append(tr("本组最佳 {ref}：{v}", ref=ref["path"].rsplit("/", 1)[-1].rsplit(".", 1)[0],
                                v=" / ".join(f"{ref[k]:.0f}" for k in ("eye_sharp", "bird_sharp")
                                             if ref.get(k) and (k != "eye_sharp" or ref.get("eye_ok")))))
            self._row("sharp", sw, sl, " · ".join(parts))
            bird = rec.get("status") == "bird"
            for w in self.rows["focus"]:
                w.setVisible(bird)
            if bird:
                self._row("focus", focus_text(rec), focus_level(rec),
                          tr("相机记录的对焦框 · 仅供参考，不影响评分与去留") if rec.get("focus") else "")
            xw, xl = expo_verdict(rec)
            ev = info.get("ev")
            self._row("expo", xw, xl, tr("高光溢出 {o}% · 暗部缺失 {u}%", o=f"{rec.get('over', 0) * 100:.1f}",
                                         u=f"{rec.get('under', 0) * 100:.1f}")
                      + (tr(" · 曝光补偿 {ev}", ev=f"{ev:+.1f} EV") if ev else ""))
            a = bird_area(rec)
            big = max((bird_area(x) for x in best), default=a)
            self.rows["size"][0].setText(tr("鸟身占比") if rec.get("status") == "bird" else tr("主体占比"))
            self._row("size", f"{size_word(a)} · {a * 100:.1f}%", "neutral",
                      tr("本组最大 {p}%", p=f"{big * 100:.1f}") if len(best) > 1 else "")
            for w in self.rows["size"]:  # a frame measured as a whole picture has no subject size
                w.setVisible(bool(rec.get("bbox")) and (w is not self.rows["size"][2] or len(best) > 1))
            t = rec.get("terms") or {}
            for k, b in self.bars.items():
                b.set(t.get(k, 0.0))
            self.bars["eye"].setVisible(rec.get("status") == "bird")
            self.bars["size"].setVisible(bool(rec.get("bbox")))
            self.total.setText(f"{rec.get('score', 0):.2f}")
            self.expo_note.setText(tr("曝光项 {v}：高光溢出与暗部缺失扣分，画面偏亮时略有加分", v=f"{t.get('expo', 0):+.2f}"))
        self.pick_btn.setEnabled(rec.get("status") == "bird" and dec == "keep")
        self.keep_btn.setEnabled(dec in ("keep", "delete"))
        self.del_btn.setEnabled(dec in ("keep", "delete"))
        # 100% crops: this photo and the group's sharpest (or, if this is it, the runner-up)
        other = ref if ref is not None and ref is not rec else next(
            (x for x in sorted(group, key=lambda x: x.get("rank") or 99) if x is not rec), None)
        self._crop_pair = (rec, other if ranked else None)
        self.crop_a.set(None, None, col)
        self.crop_b.set(None)
        self.cap_a.setText(tr("当前照片 · 头部 100%") if rec.get("eye_ok") else tr("当前照片 · 100%"))
        if self._crop_pair[1] is not None:
            o = self._crop_pair[1]
            self.cap_b.setText(tr("本组 #{k} · 100%", k=o.get("rank")) if o is not ref else
                               tr("本组最佳 #{k} · 100%", k=o.get("rank")))
        else:
            self.cap_b.setText("")
        self.crop_b.setVisible(self._crop_pair[1] is not None)
        self.cap_b.setVisible(self._crop_pair[1] is not None)
        self._root_dirs = {x["id"]: self.page.root / moved_dir(x) / x["path"] for x in (rec, self._crop_pair[1]) if x}
        self._timer.start()

    def _row(self, key, word, level, sub):
        lab, chip, s = self.rows[key]
        chip.set(word, level)
        s.setText(sub)
        s.setVisible(bool(sub))

    def _load_crops(self):
        rec, other = getattr(self, "_crop_pair", (None, None))
        if rec is None:
            return
        dpr = self.devicePixelRatioF()
        size = (int(CROP_W * dpr), int(CROP_H * dpr))
        want = [x for x in (rec, other) if x is not None]
        keys = [(x["id"], *size) for x in want]
        if all(k in self._crop_cache for k in keys):
            return self._show_crops(rec, want, [self._crop_cache[k] for k in keys])
        from .workers import TaskWorker
        job = TaskWorker(_crops, [(self._root_dirs[x["id"]], head_centre(x)) for x in want], size)
        self._jobs.add(job)

        def done(imgs):
            for k, im in zip(keys, imgs):
                self._crop_cache[k] = im
                while len(self._crop_cache) > 60:
                    self._crop_cache.popitem(last=False)
            if self.rec is rec:
                self._show_crops(rec, want, imgs)
        job.done.connect(done)
        job.finished.connect(lambda: self._jobs.discard(job))
        job.start()

    def _show_crops(self, rec, want, imgs):
        dpr = self.devicePixelRatioF()
        for img in imgs:
            img.setDevicePixelRatio(dpr)
        col = KEEP if rec.get("decision") == "keep" else DELETE if rec.get("decision") == "delete" else None
        self.crop_a.set(imgs[0], None, col)
        if len(imgs) > 1:
            o = want[1]
            self.crop_b.set(imgs[1], None, KEEP if o.get("decision") == "keep" else DELETE)
