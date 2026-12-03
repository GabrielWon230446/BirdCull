"""Two photos at once: side by side (左右并排) or one above the other (上下并列), each zoomed and moved on its own.

Opened from the review page: C picks the first photo, C on a second photo opens both (also Ctrl+click,
the right-click menu, the detail panel's button, and C in the big view).

Keys (the side the keys act on has a coloured frame; a click or the mouse wheel on a side makes it active):
  Tab             the other side
  Left / Right    the active side shows the previous / next shown photo (across groups, like the big view);
                  zoom and position stay inside a group, a new group starts on its own eye
  Enter / X / F   keep / delete / 精选 for the active side's photo (no step: both stay in view)
  Z               fit <-> 100% (on each photo's own eye)
  + / -, wheel    zoom steps; the mouse wheel zooms round the pointer, up to 400%
  W A S D, drag   move the picture
  V               左右并排 <-> 上下并列 (remembered)
  L               联动: zoom and moves act on both sides at once, at the same scale (off: each side on its own)
  O / I / P       overlays / the info at the bottom / in-focus highlight, on both sides
  Space / Esc     close; the review page's cursor goes to the active side's photo
"""
from collections import OrderedDict

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QDialog, QLabel, QWidget

from ..i18n import tr
from .info import DELETE, KEEP
from .viewer import Canvas, load_qimage

SIDE, STACK = "side", "stack"
BAR_H = 46       # the top bar: layout, 联动 and the keys
GAP = 4          # px between the two sides
EDGE = 6         # px of the translucent keep (green) / delete (red) frame round each side
WHEEL_STEP = 1.25
CACHE_N = 4      # full-size photos kept in memory while flipping (a 45 MP photo is ~135 MB)
KEYS = (("Tab", "换边"), ("←  →", "换张"), ("Z", "适合窗口 / 100%"), ("+  −", "缩放"), ("W A S D", "移动"),
        ("Enter", "留"), ("X", "删"), ("F", "精选"), ("P", "合焦区域"), ("O", "标记"), ("I", "信息"), ("空格", "关闭"))


def _settings():
    from PySide6.QtCore import QSettings
    try:
        from .app import SETTINGS_NAME
    except Exception:  # pragma: no cover - the app module is always there in the program
        SETTINGS_NAME = "BirdCull"
    return QSettings(SETTINGS_NAME, SETTINGS_NAME)


def best_layout(w, h, sizes):
    """SIDE or STACK, whichever shows the two photos (sizes = [(width, height)] * 2) bigger in a w x h area."""
    def area(pw, ph):
        return sum(min(pw / iw, ph / ih) ** 2 * iw * ih for iw, ih in sizes)
    return SIDE if area((w - GAP) / 2, h) >= area(w, (h - GAP) / 2) else STACK


class Pane(Canvas):
    """One side: the photo with its overlays, the decision frame, file / place in group on top, the verdicts
    and the shooting values at the bottom."""

    def __init__(self, dlg, tag):
        super().__init__(dlg)
        self.dlg, self.tag = dlg, tag
        self.active = False
        self._last = None

    # ---------- painting ----------
    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(13, 13, 13))
        r = self._draw_photo(p) if self.img is not None else {}
        p.setRenderHint(QPainter.Antialiasing)
        self._chrome(p, r)

    def _chrome(self, p, r):
        from ..core import is_pick
        from .info import CURSOR, GOLD, expo_verdict, exposure_parts, font, sharp_verdict, size_text
        from .review import _chip, _pill, badge_text, is_manual, meta_text, species_text
        from .viewer import _chip_plain
        W, H, e = self.width(), self.height(), EDGE
        col = {"keep": KEEP, "delete": DELETE}.get(r.get("decision"))
        if col is not None:
            edge = QColor(col)
            edge.setAlpha(150)
            p.setPen(Qt.NoPen)
            p.setBrush(edge)
            for rect in (QRectF(0, 0, W, e), QRectF(0, H - e, W, e), QRectF(0, e, e, H - 2 * e),
                         QRectF(W - e, e, e, H - 2 * e)):
                p.drawRect(rect)
        # dark bands under the texts, dense enough to read over a white sky
        g = QLinearGradient(0, e, 0, e + 80)
        g.setColorAt(0, QColor(0, 0, 0, 190))
        g.setColorAt(0.75, QColor(0, 0, 0, 150))
        g.setColorAt(1, QColor(0, 0, 0, 0))
        p.fillRect(QRectF(e, e, W - 2 * e, 80), g)
        if self.show_info and r:
            g = QLinearGradient(0, H - e - 84, 0, H - e)
            g.setColorAt(0, QColor(0, 0, 0, 0))
            g.setColorAt(0.25, QColor(0, 0, 0, 165))
            g.setColorAt(1, QColor(0, 0, 0, 215))
            p.fillRect(QRectF(e, H - e - 84, W - 2 * e, 84), g)
        if self.active:  # the side the keys act on
            p.setPen(QPen(CURSOR, 3))
            p.setBrush(Qt.NoBrush)
            p.drawRect(QRectF(e + 1.5, e + 1.5, W - 2 * e - 3, H - 2 * e - 3))
        # top: A / B, decision, 精选, file name; place in the group on the right; species and zoom under it
        x, y = e + 12, e + 10
        bold = font(13, bold=True)
        x += _pill(p, x, y, self.tag, CURSOR if self.active else QColor(255, 255, 255, 46), QColor(255, 255, 255),
                   bold, h=24) + 6
        if col is not None:
            ink = QColor(6, 33, 15) if r.get("decision") == "keep" else QColor(42, 6, 6)
            x += _pill(p, x, y, badge_text(r) + (tr("·手动") if is_manual(r) else ""), col, ink, bold, h=24) + 6
        if is_pick(r):
            x += _pill(p, x, y, "", GOLD, QColor(42, 31, 0), bold, h=24, icon="star") + 6
        from .viewer import peak_pill
        x += peak_pill(p, x, y, self.peak_state, h=24)
        p.setFont(font(12.5))
        where = p.fontMetrics().elidedText(self.where_text, Qt.ElideLeft, int(max(0, (W - 2 * e) * 0.45)))
        ww = p.fontMetrics().horizontalAdvance(where)
        p.setPen(QColor(205, 205, 205))
        p.drawText(QRectF(W - e - 12 - ww, y, ww, 24), Qt.AlignRight | Qt.AlignVCenter, where)
        p.setFont(font(14, bold=True))
        name = r.get("path", "").rsplit("/", 1)[-1]
        name = p.fontMetrics().elidedText(name, Qt.ElideMiddle, int(max(0, W - e - 24 - ww - x)))
        p.setPen(QColor(245, 245, 245))
        p.drawText(QRectF(x + 2, y, W, 24), Qt.AlignLeft | Qt.AlignVCenter, name)
        y += 30
        p.setFont(font(12))
        zt = tr("适合窗口") if self.scale is None else f"{self.scale * 100:.0f}%"
        zw = p.fontMetrics().horizontalAdvance(zt) + 16
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 160))
        p.drawRoundedRect(QRectF(e + 12, y, zw, 22), 4, 4)
        p.setPen(QColor(220, 220, 220))
        p.drawText(QRectF(e + 12, y, zw, 22), Qt.AlignCenter, zt)
        p.setFont(font(12.5))
        p.setPen(QColor(200, 200, 200))
        sp = p.fontMetrics().elidedText(species_text(r), Qt.ElideRight, int(max(0, W - 2 * e - 36 - zw)))
        p.drawText(QRectF(e + 12 + zw + 10, y, W, 22), Qt.AlignLeft | Qt.AlignVCenter, sp)
        if not self.show_info or not r:
            return
        # bottom: verdicts against the group + the sharpness numbers; shooting values + ranking score
        right = W - e - 12
        x, y = e + 12, H - e - 62
        f = font(12)
        p.setFont(f)
        from ..grouping import is_ranked
        if is_ranked(r) and r.get("decision") in ("keep", "delete"):
            for text, level in (sharp_verdict(r), expo_verdict(r), (size_text(r), "neutral")):
                if text and x + p.fontMetrics().horizontalAdvance(text) + 22 <= right:
                    x += _chip(p, x, y, text, level, True, f) + 6
                    p.setFont(f)
        p.setFont(font(12.5))
        p.setPen(QColor(215, 215, 215))
        p.drawText(QRectF(x + 4, y, max(0, right - x - 4), 20), Qt.AlignLeft | Qt.AlignVCenter,
                   p.fontMetrics().elidedText(meta_text(r), Qt.ElideRight, int(max(0, right - x - 4))))
        x, y = e + 12, H - e - 34
        score = tr("排名分 {s}", s=f"{r['score']:.2f}") if r.get("score") is not None and r.get("rank") else ""
        p.setFont(font(12))
        sw = p.fontMetrics().horizontalAdvance(score) + 8 if score else 0
        for text in exposure_parts(r.get("info") or {}):
            p.setFont(font(12.5))
            if x + p.fontMetrics().horizontalAdvance(text) + 16 > right - sw:
                break
            x += _chip_plain(p, x, y, text) + 6
        if score:
            p.setFont(font(12))
            p.setPen(QColor(170, 170, 170))
            p.drawText(QRectF(right - sw, y, sw, 22), Qt.AlignRight | Qt.AlignVCenter, score)

    # ---------- mouse ----------
    def mousePressEvent(self, e):
        self.dlg.activate(self)
        if e.button() == Qt.LeftButton:
            self._last = e.position()

    def mouseMoveEvent(self, e):
        if self._last is not None:
            d = e.position() - self._last
            self._last = e.position()
            self.dlg.pan_px(self, d.x(), d.y())

    def mouseReleaseEvent(self, e):
        self._last = None

    def mouseDoubleClickEvent(self, e):
        self.dlg.activate(self)
        self.dlg.toggle_full()

    def wheelEvent(self, e):
        steps = e.angleDelta().y() / 120
        if steps:
            self.dlg.activate(self)
            self.dlg.zoom_at(self, WHEEL_STEP ** steps, e.position())


class CompareBar(QWidget):
    """The strip on top: 左右并排 | 上下并列 (V), 联动 (L), then every key; the first two are clickable."""

    def __init__(self, dlg):
        super().__init__(dlg)
        self.dlg = dlg
        self._hits = []
        self.setMouseTracking(True)

    def _keycap(self, p, x, y, k):
        from .info import font
        p.setFont(font(11.5, bold=True))
        kw = p.fontMetrics().horizontalAdvance(k) + 12
        p.setPen(QPen(QColor(255, 255, 255, 90), 1))
        p.setBrush(QColor(255, 255, 255, 18))
        p.drawRoundedRect(QRectF(x, y, kw, 18), 4, 4)
        p.setPen(QColor(235, 235, 235))
        p.drawText(QRectF(x, y, kw, 18), Qt.AlignCenter, k)
        return kw

    def paintEvent(self, _):
        from .info import CURSOR, font
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        W, H = self.width(), self.height()
        p.fillRect(self.rect(), QColor(22, 22, 22))
        p.setPen(QColor(255, 255, 255, 22))
        p.drawLine(0, H - 1, W, H - 1)
        self._hits = []
        x, y, h = 14, (H - 28) / 2, 28
        # layout: a two-part switch
        p.setFont(font(12.5))
        segs = [(SIDE, tr("左右并排")), (STACK, tr("上下并列"))]
        widths = [p.fontMetrics().horizontalAdvance(t) + 26 for _, t in segs]
        p.setPen(QPen(QColor(255, 255, 255, 40), 1))
        p.setBrush(QColor(255, 255, 255, 10))
        p.drawRoundedRect(QRectF(x, y, sum(widths), h), 6, 6)
        for (key, text), w in zip(segs, widths):
            rect = QRectF(x, y, w, h)
            on = self.dlg.layout_mode == key
            if on:
                p.setPen(Qt.NoPen)
                p.setBrush(CURSOR)
                p.drawRoundedRect(rect.adjusted(2, 2, -2, -2), 5, 5)
            p.setPen(QColor(255, 255, 255) if on else QColor(200, 200, 200))
            p.drawText(rect, Qt.AlignCenter, text)
            self._hits.append((rect, key))
            x += w
        x += 6 + self._keycap(p, x + 6, y + 5, "V") + 18
        # 联动 on / off
        p.setFont(font(12.5))
        text = tr("联动缩放")
        w = p.fontMetrics().horizontalAdvance(text) + 40
        rect = QRectF(x, y, w, h)
        on = self.dlg.linked
        p.setPen(QPen(QColor(255, 255, 255, 40), 1) if not on else Qt.NoPen)
        p.setBrush(CURSOR if on else QColor(255, 255, 255, 10))
        p.drawRoundedRect(rect, 6, 6)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255) if on else QColor(120, 120, 120))
        p.drawEllipse(QRectF(x + 12, y + h / 2 - 4, 8, 8))
        p.setPen(QColor(255, 255, 255) if on else QColor(200, 200, 200))
        p.drawText(QRectF(x + 26, y, w - 30, h), Qt.AlignLeft | Qt.AlignVCenter, text)
        self._hits.append((rect, "link"))
        x += w + 6 + self._keycap(p, x + w + 6, y + 5, "L") + 24
        # keys, right of the switches; a narrow window drops the last ones (空格 last of all)
        fk, fl = font(11.5, bold=True), font(12)
        items = []
        for k, label in KEYS:
            k, label = tr(k), tr(label)
            p.setFont(fk)
            kw = p.fontMetrics().horizontalAdvance(k) + 12
            p.setFont(fl)
            items.append((k, label, kw, p.fontMetrics().horizontalAdvance(label)))
        gap = 16
        total = sum(kw + 6 + lw for _, _, kw, lw in items) + gap * (len(items) - 1)
        while items and total > W - x - 14:
            k, label, kw, lw = items.pop(-2 if len(items) > 1 else -1)
            total -= kw + 6 + lw + gap
        x = max(x, W - 14 - total)
        for k, label, kw, lw in items:
            x += self._keycap(p, x, (H - 18) / 2, k) + 6
            p.setFont(fl)
            p.setPen(QColor(205, 205, 205))
            p.drawText(QRectF(x, 0, lw + 2, H), Qt.AlignLeft | Qt.AlignVCenter, label)
            x += lw + gap

    def _hit(self, pos):
        return next((key for rect, key in self._hits if rect.contains(pos)), None)

    def mouseMoveEvent(self, e):
        self.setCursor(Qt.PointingHandCursor if self._hit(e.position()) else Qt.ArrowCursor)

    def mousePressEvent(self, e):
        key = self._hit(e.position())
        if key == "link":
            self.dlg.toggle_link()
        elif key in (SIDE, STACK):
            self.dlg.set_layout(key)


class CompareDialog(QDialog):
    """Two of the shown photos, items = [(record, group number)], starting at items[a] and items[b].

    group_label / short_label(group number) -> text, as for the big view. Emits decide(record, 'keep'|'delete')
    and pick(record) like the big view; current() is the active side's (record, group) when it closes."""
    decide = Signal(object, str)
    pick = Signal(object)

    def __init__(self, parent, root, items, a, b, group_label=None, short_label=None):
        super().__init__(parent)
        from ..core import moved_dir
        self.root, self.items, self.idx = root, items, [a, b]
        self._moved_dir = moved_dir
        self.layout_mode = SIDE  # until the photos are loaded and the real choice is made below
        self.group_label = group_label or (lambda g: tr("第 {n} 组", n=g + 1))
        self.short_label = short_label or self.group_label
        self.pos, self.size_of = [], {}
        for _, g in items:
            self.pos.append(self.size_of.get(g, 0))
            self.size_of[g] = self.size_of.get(g, 0) + 1
        self._cache = OrderedDict()  # path -> QImage
        self.peaking = False
        self.active = 0
        self.setWindowTitle(tr("对比") + " · BirdCull")
        self.setWindowFlag(Qt.WindowMaximizeButtonHint, True)
        self.setStyleSheet("QDialog{background: rgb(13,13,13)}")
        self.bar = CompareBar(self)
        self.panes = [Pane(self, "A"), Pane(self, "B")]
        self.toast = QLabel(self)
        self.toast.setAlignment(Qt.AlignCenter)
        self.toast.setStyleSheet("QLabel{background: rgba(0,0,0,185); color: white; border-radius: 10px;"
                                 "padding: 10px 22px; font-size: 15px}")
        self.toast.hide()
        self._toast_timer = QTimer(self, singleShot=True, interval=1600, timeout=self.toast.hide)
        top = parent.window() if parent is not None else None
        if top is not None:  # the size of the big view: over the big view exactly, over the main window 95 %
            self.resize(top.size() if isinstance(top, QDialog) else top.size() * 0.95)
        st = _settings()
        self.linked = str(st.value("compare_linked", "false")).lower() == "true"
        chosen = st.value("compare_layout", "")
        for k in (0, 1):
            self._show(k)
        if chosen in (SIDE, STACK):
            self.layout_mode = chosen
        else:  # the first time: whichever shows these two photos bigger
            sizes = [(pn.img.width(), pn.img.height()) for pn in self.panes]
            self.layout_mode = best_layout(self.width(), self.height() - BAR_H, sizes)
        self._sync_active()

    # ---------- layout ----------
    def resizeEvent(self, e):
        self._place()

    def _place(self):
        W, H = self.width(), self.height()
        self.bar.setGeometry(0, 0, W, BAR_H)
        h = H - BAR_H
        if self.layout_mode == SIDE:
            w1 = (W - GAP) // 2
            self.panes[0].setGeometry(0, BAR_H, w1, h)
            self.panes[1].setGeometry(w1 + GAP, BAR_H, W - w1 - GAP, h)
        else:
            h1 = (h - GAP) // 2
            self.panes[0].setGeometry(0, BAR_H, W, h1)
            self.panes[1].setGeometry(0, BAR_H + h1 + GAP, W, h - h1 - GAP)
        self.bar.update()
        self._place_toast()

    def set_layout(self, mode):
        if mode == self.layout_mode:
            return
        self.layout_mode = mode
        _settings().setValue("compare_layout", mode)
        self._place()
        for pn in self.panes:
            pn.update()

    def toggle_layout(self):
        self.set_layout(STACK if self.layout_mode == SIDE else SIDE)
        self.say(tr("上下并列") if self.layout_mode == STACK else tr("左右并排"))

    def toggle_link(self):
        self.linked = not self.linked
        _settings().setValue("compare_linked", "true" if self.linked else "false")
        if self.linked:  # both at the active side's scale (each on its own eye when it comes from fit)
            self.other().set_scale(self.pane().scale)
        self.bar.update()
        self.say(tr("联动：缩放和移动同时作用于两边") if self.linked else tr("两边各自缩放和移动"))

    # ---------- toast ----------
    def _place_toast(self):
        self.toast.adjustSize()
        self.toast.move((self.width() - self.toast.width()) // 2, BAR_H + 90)

    def say(self, text):
        self.toast.setText(text)
        self._place_toast()
        self.toast.show()
        self.toast.raise_()
        self._toast_timer.start()

    # ---------- photos ----------
    def pane(self):
        return self.panes[self.active]

    def other(self):
        return self.panes[1 - self.active]

    def current(self):
        return self.items[self.idx[self.active]]

    def _image(self, rec):
        f = self.root / self._moved_dir(rec) / rec["path"]
        key = str(f)
        if key in self._cache:
            self._cache.move_to_end(key)
            return self._cache[key]
        self.setCursor(Qt.WaitCursor)
        try:
            img = load_qimage(f)
        except Exception:
            img = QImage(800, 600, QImage.Format_RGB888)
            img.fill(QColor(40, 40, 40))
            return img  # not kept: the next look tries again
        finally:
            self.unsetCursor()
        self._cache[key] = img
        while len(self._cache) > CACHE_N:
            self._cache.popitem(last=False)
        return img

    def _show(self, k, recenter=False):
        r, g = self.items[self.idx[k]]
        pn = self.panes[k]
        pn.group = [m for m, gg in self.items if gg == g]
        short = self.short_label(g) if g is not None and g >= 0 else ""
        place = tr("第 {i} / {n} 张", i=self.pos[self.idx[k]] + 1, n=self.size_of[g])
        pn.where_text = (short + " · " if short else "") + place + (f" · #{r['rank']}" if r.get("rank") else "")
        pn.set_photo(self._image(r), r, recenter)
        self._refresh_peak(k)

    def _refresh_peak(self, k):
        """In-focus highlight of side k, computed off the UI thread like the big view's."""
        from .viewer import _JOBS, qimage_rgb, sharpness_overlay
        from .workers import TaskWorker
        pn = self.panes[k]
        pn.peak = None
        pn.peak_state = "busy" if self.peaking and pn.img is not None else None
        pn.update()
        if not self.peaking or pn.img is None:
            return
        img, i = pn.img, self.idx[k]
        bbox = (pn.rec or {}).get("bbox")
        job = TaskWorker(lambda: sharpness_overlay(qimage_rgb(img, None), bbox))
        _JOBS.add(job)

        def done(peak):
            if self.peaking and self.idx[k] == i and pn.img is img:
                pn.peak = peak
                pn.peak_state = "on" if peak is not None else "none"
                pn.update()
        job.done.connect(done)
        job.finished.connect(lambda: _JOBS.discard(job))
        job.start()

    def step(self, d):
        k = self.active
        j = max(0, min(len(self.items) - 1, self.idx[k] + d))
        if j == self.idx[k]:
            self.say(tr("已经是最后一张") if d > 0 else tr("已经是第一张"))
            return
        new_group = self.items[j][1] != self.items[self.idx[k]][1]
        self.idx[k] = j
        self._show(k, recenter=new_group)
        g = self.items[j][1]
        if new_group and g is not None and g >= 0:
            self.say((tr("进入{g}") if d > 0 else tr("回到{g}")).format(g=self.group_label(g)))

    def activate(self, pane):
        k = self.panes.index(pane)
        if k != self.active:
            self.active = k
            self._sync_active()

    def _sync_active(self):
        for k, pn in enumerate(self.panes):
            pn.active = k == self.active
            pn.update()
        r, g = self.current()
        self.setWindowTitle(f"{tr('对比')} · {'AB'[self.active]} · {r['path']}")

    def refresh(self):
        for pn in self.panes:
            pn.update()

    # ---------- zoom / move (the active side, or both when linked) ----------
    def toggle_full(self):
        to = 1.0 if self.pane().scale is None else None
        for pn in (self.panes if self.linked else [self.pane()]):
            pn.set_scale(to)

    def zoom_step(self, d):
        self.pane().zoom_step(d)
        if self.linked:
            self.other().set_scale(self.pane().scale)

    def zoom_at(self, pane, factor, pos):
        pane.zoom_at(factor, pos)
        if self.linked:
            o = self.panes[1 - self.panes.index(pane)]
            o.zoom_to(pane.scale, QPointF(pos.x() / pane.width() * o.width(), pos.y() / pane.height() * o.height()))

    def pan(self, dx, dy):
        for pn in (self.panes if self.linked else [self.pane()]):
            pn.pan(dx, dy)

    def pan_px(self, pane, dx, dy):
        for pn in (self.panes if self.linked else [pane]):
            pn.pan_px(dx, dy)

    # ---------- keys ----------
    def event(self, e):
        from PySide6.QtCore import QEvent
        if e.type() == QEvent.KeyPress and e.key() in (Qt.Key_Tab, Qt.Key_Backtab):
            self.active = 1 - self.active
            self._sync_active()
            return True  # not Qt's focus chain
        return super().event(e)

    def keyPressEvent(self, e):
        k = e.key()
        pan = {Qt.Key_W: (0, -1), Qt.Key_S: (0, 1), Qt.Key_A: (-1, 0), Qt.Key_D: (1, 0)}
        if k == Qt.Key_Right:
            self.step(1)
        elif k == Qt.Key_Left:
            self.step(-1)
        elif k in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_X):
            r = self.current()[0]
            if r.get("decision") in ("keep", "delete"):
                self.decide.emit(r, "delete" if k == Qt.Key_X else "keep")
                self.refresh()
        elif k == Qt.Key_F:
            self.pick.emit(self.current()[0])
            self.refresh()
        elif k in pan:
            self.pan(*pan[k])
        elif k == Qt.Key_Z:
            self.toggle_full()
        elif k in (Qt.Key_Plus, Qt.Key_Equal):
            self.zoom_step(1)
        elif k in (Qt.Key_Minus, Qt.Key_Underscore):
            self.zoom_step(-1)
        elif k == Qt.Key_V:
            self.toggle_layout()
        elif k == Qt.Key_L:
            self.toggle_link()
        elif k == Qt.Key_O:
            for pn in self.panes:
                pn.overlay = not pn.overlay
                pn.update()
        elif k == Qt.Key_I:
            for pn in self.panes:
                pn.show_info = not pn.show_info
                pn.update()
        elif k == Qt.Key_P:
            self.peaking = not self.peaking
            for i in (0, 1):
                self._refresh_peak(i)
            self.say(tr("黄色为按画面估计的合焦区域 · 按 P 关闭") if self.peaking else tr("已关闭合焦高亮"))
        elif k in (Qt.Key_Space, Qt.Key_Escape):
            self.close()
        else:
            super().keyPressEvent(e)
