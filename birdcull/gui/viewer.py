"""Full-window photo viewer with overlays (AF point, eye circle, outline).

Red cross = camera focus point, blue circle = eye (only when an eye was
found), green = subject outline.

Keys (the whole culling pass can be done from the keyboard):
  Left / Right   previous / next photo; past the end of a group it carries on into
                 the next (or previous) group and says so on screen
  Enter / X      keep / delete, then the next photo
  Z              fit window <-> 100% (the first time on the eye, or focus point)
  + / -          zoom steps 50% / 100% / 200%
  W A S D        move the picture while zoomed in
  F              精选 on / off (by hand)
  C              pick this photo to compare; C on a second photo opens both (compare.py)
  O              overlays on / off
  I              the card with the verdicts on / off
  P              highlight where the picture is in focus, estimated from the image (sharpmap.py)
  Space          back to the thumbnails (Space also opens the viewer; Esc closes as a fallback)
Zoom level and position stay the same from photo to photo inside a group, so the
same detail can be compared frame by frame; a new group starts on its own eye.
"""
from pathlib import Path

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QDialog, QLabel, QWidget

from ..i18n import tr
from .info import DELETE, KEEP

ZOOM_LEVELS = (0.5, 1.0, 2.0)  # 1.0 = one image pixel per screen pixel
MAX_SCALE = 4.0                # the mouse wheel zooms up to 400%
PAN_STEP = 0.15                # W/A/S/D move the view by this share of the window
BORDER = 14                    # px of the translucent keep (green) / delete (red) frame


def sharpness_overlay(rgb, color=(255, 214, 0)):
    """Where the picture is in focus, as a translucent RGBA QImage (draw it scaled over the photo), or
    None when nothing is clearly sharp. Measures how blurred each edge is, not how strong it is
    (sharpmap.py), so a soft high-contrast outline does not light up."""
    from ..sharpmap import focus_mask, work_copy
    small = work_copy(rgb)
    mask = focus_mask(small)
    if mask is None:
        return None
    h, w = mask.shape
    a = np.zeros((h, w, 4), np.uint8)
    a[mask] = (*color, 170)
    return QImage(a.data, w, h, 4 * w, QImage.Format_RGBA8888).copy()


def qimage_rgb(img: QImage, max_side=2400):
    """A downscaled numpy RGB copy of a QImage (for sharpness_overlay)."""
    small = img.scaled(max_side, max_side, Qt.KeepAspectRatio, Qt.SmoothTransformation)         if max(img.width(), img.height()) > max_side else img
    small = small.convertToFormat(QImage.Format_RGB888)
    w, h, bpl = small.width(), small.height(), small.bytesPerLine()
    buf = np.frombuffer(small.constBits(), np.uint8, count=bpl * h).reshape(h, bpl)
    # always a real copy: without padding the slice is already contiguous, and a view would point into
    # the temporary QImage's memory, which is freed when this function returns
    return buf[:, :w * 3].reshape(h, w, 3).copy()


def _chip_plain(p, x, y, text):
    """A value chip (focal length, shutter ...) on the bottom bar; returns its width."""
    from .info import font
    p.setFont(font(12.5))
    w = p.fontMetrics().horizontalAdvance(text) + 16
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(255, 255, 255, 30))
    p.drawRoundedRect(QRectF(x, y, w, 22), 4, 4)
    p.setPen(QColor(240, 240, 240))
    p.drawText(QRectF(x, y, w, 22), Qt.AlignCenter, text)
    return w


def load_qimage(path: Path) -> QImage:
    from ..analyze import load_image
    im = load_image(path)
    a = np.ascontiguousarray(np.asarray(im))
    h, w = a.shape[:2]
    return QImage(a.data, w, h, 3 * w, QImage.Format_RGB888).copy()


class Canvas(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.img, self.rec = None, None
        self.scale = None  # None = fit the window; else image pixels per screen pixel
        self.overlay = True
        self.preview = False  # live view while analysing: bird box, no zoom label, no decision frame
        self.peak = None      # sharpness_overlay() of the current photo, drawn when set
        self.center = QPointF(0.5, 0.5)  # view centre in image fractions (zoomed in)
        self._drag = None
        self.where_text = ""   # top right: group and place in it
        self.group = []        # the shown photo's group (for "本组最大")
        self.show_info = True  # I: the card with the verdicts
        self.marked = None     # record -> True when it is the photo picked (C) to compare with another
        self.setMouseTracking(True)

    def set_photo(self, img: QImage, rec: dict, recenter=False):
        """Show another photo; zoom and position stay unless recenter (a new group)."""
        self.img, self.rec = img, rec
        if recenter and self.scale is not None:
            self.center = self.zoom_target()
        self.update()

    def zoom_target(self):
        r = self.rec or {}
        if r.get("eye_ok") and r.get("head"):
            return QPointF(r["head"][0], r["head"][1])
        if r.get("focus"):
            return QPointF(r["focus"]["x"], r["focus"]["y"])
        b = r.get("bbox")
        return QPointF((b[0] + b[2]) / 2, (b[1] + b[3]) / 2) if b else QPointF(0.5, 0.5)

    def fit_scale(self):
        if self.img is None:
            return 1.0
        return min(self.width() / self.img.width(), self.height() / self.img.height()) * self.devicePixelRatioF()

    def set_scale(self, s):
        if self.scale is None and s is not None:
            self.center = self.zoom_target()
        self.scale = s
        self.update()

    def toggle_full(self):
        self.set_scale(1.0 if self.scale is None else None)

    def zoom_step(self, d):
        fit = self.fit_scale()
        levels = [z for z in ZOOM_LEVELS if z > fit * 1.05]
        if not levels:
            return
        if self.scale is None:
            self.set_scale(levels[0] if d > 0 else None)
            return
        i = min(range(len(levels)), key=lambda j: abs(levels[j] - self.scale)) + d
        self.set_scale(levels[min(i, len(levels) - 1)] if i >= 0 else None)

    def pan(self, dx, dy):
        """Move the view by dx/dy window widths/heights (zoomed in only)."""
        if self.scale is None or self.img is None:
            return
        s = self.scale / self.devicePixelRatioF()
        x = self.center.x() + dx * PAN_STEP * self.width() / (self.img.width() * s)
        y = self.center.y() + dy * PAN_STEP * self.height() / (self.img.height() * s)
        self.center = QPointF(min(max(x, 0.0), 1.0), min(max(y, 0.0), 1.0))
        self.update()

    def _target_rect(self):
        iw, ih = self.img.width(), self.img.height()
        if self.scale is None:
            s = min(self.width() / iw, self.height() / ih)
            w, h = iw * s, ih * s
            return QRectF((self.width() - w) / 2, (self.height() - h) / 2, w, h)
        s = self.scale / self.devicePixelRatioF()
        return QRectF(self.width() / 2 - self.center.x() * iw * s, self.height() / 2 - self.center.y() * ih * s,
                      iw * s, ih * s)

    def zoom_to(self, s, pos):
        """Zoom to s image pixels per screen pixel (None or below fit: fit the window), keeping the image
        point under pos (widget coordinates) where it is."""
        if self.img is None:
            return
        fit = self.fit_scale()
        if s is None or s <= fit * 1.001:
            self.scale = None
            self.update()
            return
        t = self._target_rect()
        fx, fy = (pos.x() - t.x()) / t.width(), (pos.y() - t.y()) / t.height()
        k = s / self.devicePixelRatioF()
        cx = fx - (pos.x() - self.width() / 2) / (self.img.width() * k)
        cy = fy - (pos.y() - self.height() / 2) / (self.img.height() * k)
        self.center = QPointF(min(max(cx, 0.0), 1.0), min(max(cy, 0.0), 1.0))
        self.scale = s
        self.update()

    def zoom_at(self, factor, pos):
        """Mouse wheel: zoom by factor round pos, from fit up to MAX_SCALE."""
        cur = self.scale if self.scale is not None else self.fit_scale()
        self.zoom_to(min(cur * factor, max(MAX_SCALE, self.fit_scale())), pos)

    def pan_px(self, dx, dy):
        """Move the picture by dx / dy screen pixels (zoomed in only)."""
        if self.scale is None or self.img is None:
            return
        k = self.scale / self.devicePixelRatioF()
        self.center = QPointF(min(max(self.center.x() - dx / (self.img.width() * k), 0.0), 1.0),
                              min(max(self.center.y() - dy / (self.img.height() * k), 0.0), 1.0))
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(13, 13, 13) if not self.preview else QColor(20, 20, 20))
        if self.img is None:
            return
        r = self._draw_photo(p)
        if self.preview:
            return
        # the decision, impossible to miss: a translucent green (keep) / red (delete) frame round the window
        W, H, bw = self.width(), self.height(), BORDER
        col = {"keep": KEEP, "delete": DELETE}.get(r.get("decision"))
        if col is not None:
            edge = QColor(col)
            edge.setAlpha(150)
            p.setPen(Qt.NoPen)
            p.setBrush(edge)
            for rect in (QRectF(0, 0, W, bw), QRectF(0, H - bw, W, bw), QRectF(0, bw, bw, H - 2 * bw),
                         QRectF(W - bw, bw, bw, H - 2 * bw)):
                p.drawRect(rect)
        self._chrome(p, W, H, bw, col)

    def _draw_photo(self, p):
        """The photo at the current zoom, with the in-focus highlight and the overlays; returns the record."""
        p.setRenderHint(QPainter.SmoothPixmapTransform, self.scale is None or self.scale < 1)
        t = self._target_rect()
        p.drawImage(t, self.img)
        if self.peak is not None and self.overlay:
            p.drawImage(t, self.peak)
        r = self.rec or {}
        p.setRenderHint(QPainter.Antialiasing)
        if self.overlay and r:
            def pt(x, y):
                return QPointF(t.x() + x * t.width(), t.y() + y * t.height())
            if self.preview and r.get("bbox"):  # the detected bird / subject, boxed
                b = r["bbox"]
                p.setPen(QPen(QColor(255, 255, 255, 190), 1.5, Qt.DashLine))
                p.drawRect(QRectF(pt(b[0], b[1]), pt(b[2], b[3])))
            if r.get("poly"):
                path = QPainterPath(pt(*r["poly"][0]))
                for x, y in r["poly"][1:]:
                    path.lineTo(pt(x, y))
                path.closeSubpath()
                p.setPen(QPen(QColor(124, 240, 176, 220), 2))
                p.setBrush(Qt.NoBrush)
                p.drawPath(path)
            if r.get("eye_ok") and r.get("head"):
                c = pt(r["head"][0], r["head"][1])
                rad = r["head"][2] * t.width()
                p.setPen(QPen(QColor(74, 163, 255), 2.5))
                p.drawEllipse(c, rad, rad)
            if r.get("focus"):
                c = pt(r["focus"]["x"], r["focus"]["y"])
                col = QColor(255, 77, 77) if r["focus"].get("ok", True) else QColor(255, 160, 40)
                p.setPen(QPen(col, 2.5))
                s = 14
                p.drawLine(c + QPointF(-s, 0), c + QPointF(s, 0))
                p.drawLine(c + QPointF(0, -s), c + QPointF(0, s))
        return r

    KEYS = (("←  →", "换张"), ("Enter", "留"), ("X", "删"), ("F", "精选"), ("C", "对比"), ("Z", "适合窗口 / 100%"),
            ("+  −", "缩放"), ("W A S D", "移动"), ("P", "合焦区域"), ("O", "标记"), ("I", "信息"), ("空格", "关闭"))

    def _key_line(self, p, W, bw):
        """Every key of the big view in one translucent line across the top; returns its height."""
        from .info import font
        h = 30
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 150))
        p.drawRect(QRectF(bw, bw, W - 2 * bw, h))
        fk, fl = font(11.5, bold=True), font(12)
        items = []
        for k, label in self.KEYS:
            k, label = tr(k), tr(label)
            p.setFont(fk)
            kw = p.fontMetrics().horizontalAdvance(k) + 12
            p.setFont(fl)
            items.append((k, label, kw, p.fontMetrics().horizontalAdvance(label)))
        gap = 18
        total = sum(kw + 6 + lw for _, _, kw, lw in items) + gap * (len(items) - 1)
        while items and total > W - 2 * bw - 24:  # a narrow window drops the last ones (空格 last of all)
            k, label, kw, lw = items.pop(-2 if len(items) > 1 else -1)
            total -= kw + 6 + lw + gap
        x = (W - total) / 2
        for k, label, kw, lw in items:
            p.setPen(QPen(QColor(255, 255, 255, 90), 1))
            p.setBrush(QColor(255, 255, 255, 18))
            p.drawRoundedRect(QRectF(x, bw + 6, kw, 18), 4, 4)
            p.setFont(fk)
            p.setPen(QColor(235, 235, 235))
            p.drawText(QRectF(x, bw + 6, kw, 18), Qt.AlignCenter, k)
            x += kw + 6
            p.setFont(fl)
            p.setPen(QColor(205, 205, 205))
            p.drawText(QRectF(x, bw, lw + 2, h), Qt.AlignLeft | Qt.AlignVCenter, label)
            x += lw + gap
        return h

    def _chrome(self, p, W, H, bw, col):
        """Key line (every key, one translucent line at the very top), top bar (decision, 精选, file, species,
        place in the group), bottom bar (camera, lens, exposure) and, with I, the card with the verdicts."""
        from PySide6.QtGui import QLinearGradient
        from ..core import is_pick
        from .info import (GOLD, bird_area, camera_line, expo_verdict, exposure_parts, focus_text, font,
                           sharp_verdict, size_word, why_text)
        from .review import _chip, _pill, badge_text, is_manual, species_text
        r = self.rec or {}
        top = bw + self._key_line(p, W, bw)
        # top bar
        g = QLinearGradient(0, top, 0, top + 70)
        g.setColorAt(0, QColor(0, 0, 0, 170))
        g.setColorAt(1, QColor(0, 0, 0, 0))
        p.fillRect(QRectF(bw, top, W - 2 * bw, 70), g)
        x, y = bw + 14, top + 12
        if col is not None:
            ink = QColor(6, 33, 15) if r.get("decision") == "keep" else QColor(42, 6, 6)
            x += _pill(p, x, y, badge_text(r) + (tr("·手动") if is_manual(r) else ""), col, ink,
                       font(13, bold=True), h=26) + 6
        if is_pick(r):
            x += _pill(p, x, y, tr("精选"), GOLD, QColor(42, 31, 0), font(13, bold=True), h=26, icon="star") + 6
        if self.marked is not None and self.marked(r):  # picked with C as the first photo of a comparison
            from .info import CURSOR
            x += _pill(p, x, y, tr("已选为对比"), CURSOR, QColor(255, 255, 255), font(13, bold=True), h=26) + 6
        p.setFont(font(15, bold=True))
        p.setPen(QColor(245, 245, 245))
        name = r.get("path", "").rsplit("/", 1)[-1]
        p.drawText(QRectF(x + 4, y, 600, 26), Qt.AlignLeft | Qt.AlignVCenter, name)
        x += p.fontMetrics().horizontalAdvance(name) + 16
        p.setFont(font(13))
        p.setPen(QColor(205, 205, 205))
        p.drawText(QRectF(x, y, max(0, W / 2 - x), 26), Qt.AlignLeft | Qt.AlignVCenter, species_text(r))
        p.drawText(QRectF(W / 2, y, W / 2 - bw - 16, 26), Qt.AlignRight | Qt.AlignVCenter, self.where_text)
        # zoom level under the bar
        p.setFont(font(12))
        zt = tr("适合窗口") if self.scale is None else f"{self.scale * 100:.0f}%"
        zw = p.fontMetrics().horizontalAdvance(zt) + 16
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 160))
        p.drawRoundedRect(QRectF(bw + 14, top + 48, zw, 22), 4, 4)
        p.setPen(QColor(220, 220, 220))
        p.drawText(QRectF(bw + 14, top + 48, zw, 22), Qt.AlignCenter, zt)
        # bottom bar
        g = QLinearGradient(0, H - bw - 96, 0, H - bw)
        g.setColorAt(0, QColor(0, 0, 0, 0))
        g.setColorAt(1, QColor(0, 0, 0, 210))
        p.fillRect(QRectF(bw, H - bw - 96, W - 2 * bw, 96), g)
        info = r.get("info") or {}
        y = H - bw - 50
        x = bw + 16
        p.setFont(font(13))
        p.setPen(QColor(240, 240, 240))
        model, lens = info.get("model", ""), info.get("lens", "")
        p.drawText(QRectF(x, y - 2, 420, 20), Qt.AlignLeft | Qt.AlignVCenter, model)
        p.setFont(font(12))
        p.setPen(QColor(165, 165, 165))
        p.drawText(QRectF(x, y + 18, 420, 18), Qt.AlignLeft | Qt.AlignVCenter, lens)
        cw = max(p.fontMetrics().horizontalAdvance(lens), 120) + 24
        p.setFont(font(13))
        cw = max(cw, p.fontMetrics().horizontalAdvance(model) + 24)
        x += cw
        for text in exposure_parts(info):
            x += _chip_plain(p, x, y + 4, text) + 6
        if r.get("time"):
            import time as _t
            p.setFont(font(12))
            p.setPen(QColor(165, 165, 165))
            p.drawText(QRectF(x + 8, y + 4, 200, 22), Qt.AlignLeft | Qt.AlignVCenter,
                       _t.strftime("%Y-%m-%d %H:%M:%S", _t.localtime(r["time"])))
        # info card (I)
        if not self.show_info or r.get("status") not in ("bird", "subject") or r.get("decision") not in ("keep", "delete"):
            return
        group = [m for m in self.group if m.get("status") == r.get("status")] or [r]
        rows = []
        sw, sl = sharp_verdict(r)
        rows.append((tr("清晰度"), sw, sl, ""))
        if r.get("status") == "bird":
            rows.append((tr("对焦点"), focus_text(r), None, ""))
            rows.append((tr("眼部"), tr("已识别 · 置信度 {p}%", p=f"{r.get('eye_vis', 0) * 100:.0f}") if r.get("eye_ok")
                         else tr("未识别"), None, ""))
        xw, xl = expo_verdict(r)
        rows.append((tr("曝光"), xw, xl, tr("高光溢出 {o}% · 暗部缺失 {u}%", o=f"{r.get('over', 0) * 100:.1f}",
                                              u=f"{r.get('under', 0) * 100:.1f}")))
        a = bird_area(r)
        big = max(bird_area(m) for m in group)
        rows.append((tr("鸟身占比") if r.get("status") == "bird" else tr("主体占比"),
                     f"{a * 100:.1f}% · {size_word(a)}", None,
                     tr("本组最大 {p}%", p=f"{big * 100:.1f}") if len(group) > 1 else ""))
        why = why_text(r) if r.get("decision") == "delete" else ""
        cw, x0, y0 = 320, W - bw - 16 - 320, top + 82
        lh = 26
        why_h = 0
        if why:
            from PySide6.QtCore import QRect
            p.setFont(font(12))
            why_h = p.fontMetrics().boundingRect(QRect(0, 0, cw - 32, 2000), Qt.TextWordWrap, why).height() + 30
        ch = 52 + lh * len(rows) + why_h
        p.setPen(QPen(QColor(255, 255, 255, 30), 1))
        p.setBrush(QColor(30, 30, 30, 232))
        p.drawRoundedRect(QRectF(x0, y0, cw, ch), 8, 8)
        p.setFont(font(14, bold=True))
        p.setPen(QColor(245, 245, 245))
        head = tr("组内 #{k} / {n}", k=r.get("rank"), n=len(self.group)) if r.get("rank") else ""
        p.drawText(QRectF(x0 + 16, y0 + 12, cw - 32, 22), Qt.AlignLeft | Qt.AlignVCenter, head)
        p.setFont(font(12))
        p.setPen(QColor(160, 160, 160))
        p.drawText(QRectF(x0 + 16, y0 + 12, cw - 32, 22), Qt.AlignRight | Qt.AlignVCenter,
                   tr("排名分 {s}", s=f"{r.get('score', 0):.2f}"))
        yy = y0 + 44
        for label, value, level, sub in rows:
            p.setFont(font(12))
            p.setPen(QColor(155, 155, 155))
            p.drawText(QRectF(x0 + 16, yy, 70, 22), Qt.AlignLeft | Qt.AlignVCenter, label)
            if level:
                vx = x0 + 90 + _chip(p, x0 + 90, yy + 1, value, level, True, font(12)) + 6
            else:
                p.setFont(font(12.5))
                p.setPen(QColor(225, 225, 225))
                p.drawText(QRectF(x0 + 90, yy, cw - 100, 22), Qt.AlignLeft | Qt.AlignVCenter, value)
                vx = x0 + 90 + p.fontMetrics().horizontalAdvance(value) + 8
            if sub:
                p.setFont(font(11.5))
                p.setPen(QColor(150, 150, 150))
                p.drawText(QRectF(vx, yy, x0 + cw - 12 - vx, 22), Qt.AlignLeft | Qt.AlignVCenter, sub)
            yy += lh
        if why:
            p.setFont(font(12, bold=True))
            p.setPen(QColor(255, 180, 178))
            p.drawText(QRectF(x0 + 16, yy + 2, cw - 32, 20), Qt.AlignLeft | Qt.AlignVCenter, tr("为什么删"))
            p.setFont(font(12))
            p.setPen(QColor(210, 210, 210))
            p.drawText(QRectF(x0 + 16, yy + 22, cw - 32, ch - (yy + 22 - y0) - 8), Qt.TextWordWrap | Qt.AlignTop, why)

    def mousePressEvent(self, e):
        if self.scale is not None and e.button() == Qt.LeftButton:
            self._drag = (e.position(), QPointF(self.center))

    def mouseMoveEvent(self, e):
        if self._drag and self.img is not None and self.scale is not None:
            d = e.position() - self._drag[0]
            s = self.scale / self.devicePixelRatioF()
            self.center = QPointF(self._drag[1].x() - d.x() / (self.img.width() * s),
                                  self._drag[1].y() - d.y() / (self.img.height() * s))
            self.update()

    def mouseReleaseEvent(self, e):
        self._drag = None

    def mouseDoubleClickEvent(self, e):
        self.toggle_full()


_JOBS = set()  # running background overlay computations


class Viewer(QDialog):
    """Opened on every shown photo in order: items = [(record, group number)].

    group_label(group number) -> text shown when stepping into that group.
    Emits decide(record, 'keep'|'delete'); self.i is the photo shown last.
    """
    decide = Signal(object, str)
    pick = Signal(object)  # F: 精选 on / off for this record

    def __init__(self, parent, root: Path, items, index: int, label_fn, group_label=None, short_label=None):
        super().__init__(parent)
        self.root, self.items, self.i, self.label_fn = root, items, index, label_fn
        self.short_label = short_label
        self.compare_fn = None  # C: record -> "marked" / "unmarked" / "opened" (the review page's compare_key)
        self.peaking = False  # P: highlight the sharpest parts of the picture
        self.group_label = group_label or (lambda g: tr("第 {n} 组", n=g + 1))
        # position of each photo inside its group, and the group's size
        self.pos, self.size_of = [], {}
        for rec, g in items:
            self.pos.append(self.size_of.get(g, 0))
            self.size_of[g] = self.size_of.get(g, 0) + 1
        self.setWindowTitle("BirdCull")
        self.setWindowFlag(Qt.WindowMaximizeButtonHint, True)
        self.canvas = Canvas(self)
        self.toast = QLabel(self)
        self.toast.setAlignment(Qt.AlignCenter)
        self.toast.setStyleSheet("QLabel{background: rgba(0,0,0,175); color: white; border-radius: 10px;"
                                 "padding: 10px 22px; font-size: 15px}")
        self.toast.hide()
        self._toast_timer = QTimer(self, singleShot=True, interval=1600, timeout=self.toast.hide)
        self.resize(parent.window().size() * 0.95 if parent else self.size())
        self.show_current()

    def resizeEvent(self, e):
        self.canvas.setGeometry(0, 0, self.width(), self.height())
        self._place_toast()

    def _place_toast(self):
        self.toast.adjustSize()
        self.toast.move((self.width() - self.toast.width()) // 2, 96)  # below the key line and top bar

    def say(self, text):
        self.toast.setText(text)
        self._place_toast()
        self.toast.show()
        self.toast.raise_()
        self._toast_timer.start()

    def current(self):
        return self.items[self.i][0]

    def show_current(self, recenter=False):
        from ..core import moved_dir
        r, g = self.items[self.i]
        f = self.root / moved_dir(r) / r["path"]
        self.setCursor(Qt.WaitCursor)
        try:
            img = load_qimage(f)
        except Exception:
            img = QImage(800, 600, QImage.Format_RGB888)
            img.fill(QColor(40, 40, 40))
        self.canvas.peak = None
        self.unsetCursor()
        short = self.short_label(g) if self.short_label else self.group_label(g)
        self.canvas.where_text = short + " · " + tr("第 {i} / {n} 张", i=self.pos[self.i] + 1, n=self.size_of[g])
        self.canvas.group = [rec for rec, gg in self.items if gg == g]
        self.canvas.set_photo(img, r, recenter)
        self._refresh_peak()
        self.setWindowTitle(f"{self.group_label(g)}   {self.pos[self.i] + 1}/{self.size_of[g]}   "
                            f"{r['path']}   {self.label_fn(r)}")

    def _refresh_peak(self):
        """Compute the in-focus highlight off the UI thread (~0.3 s) and draw it when it is ready,
        if the same photo is still shown and P is still on."""
        self.canvas.peak = None
        self.canvas.update()
        if not self.peaking or self.canvas.img is None:
            return
        from .workers import TaskWorker
        img, i = self.canvas.img, self.i
        job = TaskWorker(lambda: sharpness_overlay(qimage_rgb(img)))
        _JOBS.add(job)  # keep the thread object alive until it finishes, even if the viewer closes

        def done(peak):
            if self.peaking and self.i == i and self.canvas.img is img:
                self.canvas.peak = peak
                self.canvas.update()
                if peak is None:
                    self.say(tr("画面里找不到明显合焦的地方"))
        job.done.connect(done)
        job.finished.connect(lambda: _JOBS.discard(job))
        job.start()

    def step(self, d):
        j = max(0, min(len(self.items) - 1, self.i + d))
        if j == self.i:
            self.say(tr("已经是最后一张") if d > 0 else tr("已经是第一张"))
            return
        new_group = self.items[j][1] != self.items[self.i][1]
        self.i = j
        self.show_current(recenter=new_group)
        if new_group:
            g = self.items[j][1]
            self.say((tr("进入{g}") if d > 0 else tr("回到{g}")).format(g=self.group_label(g)))

    def keyPressEvent(self, e):
        k = e.key()
        pan = {Qt.Key_W: (0, -1), Qt.Key_S: (0, 1), Qt.Key_A: (-1, 0), Qt.Key_D: (1, 0)}
        if k == Qt.Key_Right:
            self.step(1)
        elif k == Qt.Key_Left:
            self.step(-1)
        elif k in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_X):
            r = self.current()
            if r.get("decision") in ("keep", "delete"):
                self.decide.emit(r, "delete" if k == Qt.Key_X else "keep")
                if self.i < len(self.items) - 1:
                    self.step(1)
                else:
                    self.show_current()
        elif k in pan:
            self.canvas.pan(*pan[k])
        elif k == Qt.Key_Z:
            self.canvas.toggle_full()
        elif k in (Qt.Key_Plus, Qt.Key_Equal):
            self.canvas.zoom_step(1)
        elif k in (Qt.Key_Minus, Qt.Key_Underscore):
            self.canvas.zoom_step(-1)
        elif k == Qt.Key_F:
            self.pick.emit(self.current())
            self.canvas.update()
        elif k == Qt.Key_C and self.compare_fn is not None:
            what = self.compare_fn(self.current())
            if what == "marked":
                self.say(tr("已选为第一张对比照片 · 换到另一张后按 C 开始对比"))
            elif what == "unmarked":
                self.say(tr("已取消对比选择"))
            self.canvas.update()  # the comparison may have changed decisions
        elif k == Qt.Key_O:
            self.canvas.overlay = not self.canvas.overlay
            self.canvas.update()
        elif k == Qt.Key_I:
            self.canvas.show_info = not self.canvas.show_info
            self.canvas.update()
        elif k == Qt.Key_P:
            self.peaking = not self.peaking
            self._refresh_peak()
            self.say(tr("黄色为按画面估计的合焦区域 · 按 P 关闭") if self.peaking else tr("已关闭合焦高亮"))
        elif k in (Qt.Key_Space, Qt.Key_Escape):  # Space opens and closes; Esc only as a fallback
            self.close()
        else:
            super().keyPressEvent(e)
