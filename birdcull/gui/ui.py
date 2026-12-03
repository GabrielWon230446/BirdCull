"""Small visual building blocks for explanations, so the pages show structure instead of paragraphs:
Callout (coloured box with icon, bold title and short text), Steps (numbered step bar), KeyCaps (keyboard keys
with what they do), Table (a plain grid with a header row), and rich-text helpers (bold, highlight)."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget
from qfluentwidgets import BodyLabel, CaptionLabel, IconWidget, StrongBodyLabel, isDarkTheme

from .info import font

ACCENT = {"info": QColor(74, 163, 255), "ok": QColor(63, 185, 110), "warn": QColor(240, 160, 48),
          "danger": QColor(239, 95, 92), "brand": QColor(76, 195, 138), "gold": QColor(243, 193, 75)}


def b(s):
    """Bold, for rich-text labels."""
    return f"<b>{s}</b>"


def hl(s, level="brand"):
    """Bold in the accent colour, for the one thing a sentence is about."""
    return f'<b style="color:{ACCENT[level].name()}">{s}</b>'


def rich(label, text=""):
    """A Fluent label set up for rich text (bold / highlight / line breaks)."""
    label.setTextFormat(Qt.RichText)
    label.setWordWrap(True)
    label.setText(text)
    return label


class Callout(QFrame):
    """A tinted box with a coloured edge: icon, bold title, a short rich-text body."""

    def __init__(self, icon, title="", body="", level="info", parent=None):
        super().__init__(parent)
        self.level = level
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 11)
        lay.setSpacing(12)
        self.icon = IconWidget(icon)
        self.icon.setFixedSize(18, 18)
        lay.addWidget(self.icon, 0, Qt.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(3)
        self.title = StrongBodyLabel(title)
        self.body = rich(BodyLabel(), body)
        col.addWidget(self.title)
        col.addWidget(self.body)
        lay.addLayout(col, 1)
        self.title.setVisible(bool(title))
        self._style()

    def set(self, title=None, body=None, level=None, icon=None):
        if title is not None:
            self.title.setText(title)
            self.title.setVisible(bool(title))
        if body is not None:
            self.body.setText(body)
        if level is not None:
            self.level = level
        if icon is not None:
            self.icon.setIcon(icon)
        self._style()

    def _style(self):
        c = ACCENT[self.level]
        bg = QColor(c)
        bg.setAlpha(26 if isDarkTheme() else 20)
        self.setObjectName("callout")
        self.setStyleSheet(
            f"QFrame#callout{{background: rgba({bg.red()},{bg.green()},{bg.blue()},{bg.alpha()});"
            f"border: 1px solid rgba({c.red()},{c.green()},{c.blue()},70); border-left: 3px solid {c.name()};"
            "border-radius: 6px}")

    def showEvent(self, e):
        self._style()  # follows a theme change
        super().showEvent(e)


class Steps(QWidget):
    """① ── ② ── ③ ── ④ with a label under each number; `current` (0-based) is highlighted."""

    def __init__(self, labels, current=0, parent=None):
        super().__init__(parent)
        self.labels, self.current = list(labels), current
        self.setFixedHeight(56)

    def set_current(self, i):
        self.current = i
        self.update()

    def paintEvent(self, _):
        dark = isDarkTheme()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        n = len(self.labels)
        w = self.width()
        step = w / n
        r = 12
        line = QColor(255, 255, 255, 40) if dark else QColor(0, 0, 0, 40)
        for i in range(n - 1):
            x1, x2 = step * (i + 0.5) + r + 6, step * (i + 1.5) - r - 6
            p.setPen(QPen(ACCENT["brand"] if i < self.current else line, 2))
            p.drawLine(int(x1), 14, int(x2), 14)
        for i, text in enumerate(self.labels):
            cx = step * (i + 0.5)
            done, now = i < self.current, i == self.current
            p.setPen(Qt.NoPen)
            p.setBrush(ACCENT["brand"] if (done or now) else (QColor(255, 255, 255, 30) if dark else QColor(0, 0, 0, 22)))
            p.drawEllipse(QRectF(cx - r, 14 - r, 2 * r, 2 * r))
            p.setFont(font(12, bold=True))
            p.setPen(QColor(11, 42, 27) if (done or now) else (QColor(200, 200, 200) if dark else QColor(90, 90, 90)))
            p.drawText(QRectF(cx - r, 14 - r, 2 * r, 2 * r), Qt.AlignCenter, "✓" if done else str(i + 1))
            p.setFont(font(12.5, bold=now))
            p.setPen((QColor(240, 240, 240) if dark else QColor(20, 20, 20)) if now or done
                     else (QColor(160, 160, 160) if dark else QColor(110, 110, 110)))
            p.drawText(QRectF(cx - step / 2, 32, step, 22), Qt.AlignHCenter | Qt.AlignVCenter, text)


class KeyCaps(QWidget):
    """Keyboard keys drawn as keycaps, each followed by what it does; wraps to as many lines as needed."""

    def __init__(self, keys=(), parent=None):
        super().__init__(parent)
        self.keys = list(keys)

    def set(self, keys):
        self.keys = list(keys)
        self.updateGeometry()
        self.update()

    def _layout(self, width):
        fk, fl = QFontMetrics(font(11.5, bold=True)), QFontMetrics(font(12))
        x = y = 0
        out = []
        for k, label in self.keys:
            kw = fk.horizontalAdvance(k) + 12
            w = kw + 5 + fl.horizontalAdvance(label)
            if x and x + w > width:
                x, y = 0, y + 26
            out.append((x, y, k, kw, label))
            x += w + 14
        return out, (y + 22 if self.keys else 0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        return self._layout(w)[1]

    def sizeHint(self):
        from PySide6.QtCore import QSize
        return QSize(300, self._layout(300)[1])

    def resizeEvent(self, e):
        self.setMinimumHeight(self._layout(self.width())[1])

    def paintEvent(self, _):
        dark = isDarkTheme()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        for x, y, k, kw, label in self._layout(self.width())[0]:
            p.setPen(QPen(QColor(255, 255, 255, 70) if dark else QColor(0, 0, 0, 60), 1))
            p.setBrush(QColor(255, 255, 255, 14) if dark else QColor(0, 0, 0, 6))
            p.drawRoundedRect(QRectF(x + 0.5, y + 1.5, kw, 19), 4, 4)
            p.setFont(font(11.5, bold=True))
            p.setPen(QColor(235, 235, 235) if dark else QColor(40, 40, 40))
            p.drawText(QRectF(x, y + 1, kw, 20), Qt.AlignCenter, k)
            p.setFont(font(12))
            p.setPen(QColor(185, 185, 185) if dark else QColor(90, 90, 90))
            p.drawText(QRectF(x + kw + 5, y, 400, 22), Qt.AlignLeft | Qt.AlignVCenter, label)


class Table(QFrame):
    """A plain table: a bold header row, then rows of rich-text cells, light lines between rows."""

    def __init__(self, headers, rows, stretch=None, parent=None):
        super().__init__(parent)
        self.setObjectName("table")
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(0)
        self._lines = []
        for c, h in enumerate(headers):
            lab = CaptionLabel(h)
            lab.setFont(font(12, bold=True))
            lab.setContentsMargins(0, 4, 0, 6)
            grid.addWidget(lab, 0, c)
        for r, row in enumerate(rows, 1):
            for c, cell in enumerate(row):
                if isinstance(cell, QWidget):
                    grid.addWidget(cell, r, c)
                    continue
                lab = rich(BodyLabel() if c == 0 else CaptionLabel(), cell)
                lab.setContentsMargins(0, 7, 0, 7)
                lab.setAlignment(Qt.AlignLeft | Qt.AlignTop)
                grid.addWidget(lab, r, c)
        for c, s in enumerate(stretch or []):
            grid.setColumnStretch(c, s)
        self._rows = len(rows)
        self._grid = grid

    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self)
        p.setPen(QColor(255, 255, 255, 22) if isDarkTheme() else QColor(0, 0, 0, 20))
        for r in range(self._rows + 1):
            rect = self._grid.cellRect(r, 0)
            if rect.isValid():
                y = rect.bottom() + 1
                p.drawLine(0, y, self.width(), y)


# ---------- dialogs whose content is word-wrapped text ----------
DIALOG_GAP = 24     # px kept free above and below a dialog inside the window
MIN_SCROLL = 120    # the scrolling part of a dialog never gets lower than this


def scroll_box(widget):
    """A borderless, transparent vertical ScrollArea holding widget (resized to the scroll area's width)."""
    from qfluentwidgets import ScrollArea
    box = ScrollArea()
    box.setWidget(widget)
    box.setWidgetResizable(True)
    box.setFrameShape(QFrame.NoFrame)
    box.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    box.setStyleSheet("QScrollArea{background: transparent; border: none}")
    widget.setObjectName(widget.objectName() or "scrollbody")
    widget.setStyleSheet(f"#{widget.objectName()}{{background: transparent}}")
    return box


def fit_dialog(dlg, scroll=None, width=600, max_scroll=None):
    """Size a qfluentwidgets MessageBoxBase to its content. Its centring layout gives the dialog only the plain
    size hint of its word-wrapped labels, so in a window lower than the dialog (not maximised) every wrapped
    label was squeezed to half a line or less. Here the dialog gets the height its text needs at its width;
    when the window is too low for that, scroll (a scroll_box in the dialog) gives up height and scrolls, so
    the buttons stay on screen; max_scroll caps it even in a high window (a long list). Call it after building
    or changing the content and from resizeEvent (FitDialog does both)."""
    if not hasattr(dlg, "vBoxLayout"):  # a resize while MessageBoxBase is still being built
        return
    lay = dlg.vBoxLayout

    def total(width_):
        # a nested layout keeps its height-for-width cached, and a hidden dialog's layouts are not told that a
        # widget's size changed: forget everything before measuring, or the scroll area keeps its old height
        # in the sum and the dialog comes out too low (the scroll area then lies over the buttons)
        for la in (dlg.viewLayout, dlg.buttonLayout, lay):
            la.invalidate()
        return lay.totalHeightForWidth(width_)

    w = max(width, lay.minimumSize().width())
    if dlg.width() > 2 * DIALOG_GAP:
        w = min(w, dlg.width() - 2 * DIALOG_GAP)
    room = dlg.height() - 2 * DIALOG_GAP if dlg.height() > 4 * DIALOG_GAP else 10 ** 6
    if scroll is not None and scroll.widget() is not None:
        m = dlg.viewLayout.contentsMargins()
        body = scroll.widget()
        inner = w - m.left() - m.right()
        if body.layout() is not None:
            body.layout().invalidate()
        need = body.layout().totalHeightForWidth(inner) if body.layout() is not None else -1
        if need < 0:
            need = body.sizeHint().height()
        if max_scroll:
            need = min(need, max_scroll)
        scroll.setFixedHeight(need)
        h = total(w)
        if h > room:
            scroll.setFixedHeight(max(min(need, MIN_SCROLL), need - (h - room)))
    h = total(w)
    dlg.widget.setFixedSize(w, h if h > 0 else lay.sizeHint().height())


class FitDialog:
    """Mixin for a MessageBoxBase (put it first): keeps the dialog fitted to its content and to the window
    (fit_dialog) when it is shown and when the window is resized. Set _fit_scroll / _fit_width / _fit_max."""
    _fit_scroll = None
    _fit_width = 600
    _fit_max = None

    def fit(self):
        fit_dialog(self, self._fit_scroll, self._fit_width, self._fit_max)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.fit()

    def showEvent(self, e):
        super().showEvent(e)
        self.fit()
        from PySide6.QtCore import QTimer
        QTimer.singleShot(0, self, self.fit)  # once the labels are polished (their final fonts); not after deletion


# ---------- page structure: subtle text, numbered sections, pills, stat tiles, the recent-folders table ----------
def subtle(label):
    """Secondary text colour for explanations under a heading or a control (instead of brackets)."""
    label.setTextColor(QColor(88, 88, 88), QColor(165, 165, 165))
    return label


def _ink(dark):
    return (QColor(242, 242, 242), QColor(200, 200, 200), QColor(150, 150, 150)) if dark else \
        (QColor(25, 25, 25), QColor(60, 60, 60), QColor(92, 92, 92))


def _luminance(c):
    def ch(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * ch(c.red()) + 0.7152 * ch(c.green()) + 0.0722 * ch(c.blue())


def contrast(a, b):
    la, lb = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def over(fg, bg):
    """fg (with its alpha) painted on the opaque bg."""
    a = fg.alphaF()
    return QColor(*(round(getattr(fg, k)() * a + getattr(bg, k)() * (1 - a)) for k in ("red", "green", "blue")))


def readable(c, bg, ratio=4.5):
    """c, darkened on a light background (lightened on a dark one) until it reaches `ratio` against bg:
    coloured text on its own pale tint was 3.2-4.1:1 in light mode, under the 4.5:1 small text needs."""
    c = QColor(c)
    towards = QColor(0, 0, 0) if _luminance(bg) > 0.4 else QColor(255, 255, 255)
    for _ in range(20):
        if contrast(c, bg) >= ratio:
            break
        c = QColor(*(round(getattr(c, k)() * 0.85 + getattr(towards, k)() * 0.15) for k in ("red", "green", "blue")))
    return c


def surface(dark):
    """The card colour most labels sit on."""
    return QColor(43, 43, 43) if dark else QColor(251, 251, 251)


class NumberDot(QWidget):
    """A filled accent circle with the step number, or a check mark once the step is done."""

    def __init__(self, n, parent=None):
        super().__init__(parent)
        self.n, self.done = n, False
        self.setFixedSize(26, 26)

    def set_done(self, done):
        if done != self.done:
            self.done = done
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(ACCENT["brand"])
        p.drawEllipse(QRectF(1, 1, 24, 24))
        p.setPen(QColor(16, 14, 40) if isDarkTheme() else QColor(255, 255, 255))  # as on Fluent's accent buttons
        p.setFont(font(13, bold=True))
        p.drawText(QRectF(1, 1, 24, 24), Qt.AlignCenter, "✓" if self.done else str(self.n))


class Pill(QWidget):
    """A small rounded label in a tinted accent colour: 必选, 已应用, 待应用 ..."""

    def __init__(self, text="", level="neutral", parent=None):
        super().__init__(parent)
        self.set(text, level)

    def set(self, text, level="neutral"):
        self.text, self.level = text, level
        self.setFixedSize(QFontMetrics(font(12, bold=True)).horizontalAdvance(text) + 18 if text else 0, 22)
        self.update()

    @staticmethod
    def paint(p, rect, text, level):
        dark = isDarkTheme()
        c = QColor(150, 150, 150) if level == "neutral" else ACCENT[level]
        bg = QColor(c)
        bg.setAlpha(46 if dark else 30)
        p.setPen(Qt.NoPen)
        p.setBrush(bg)
        p.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)
        p.setFont(font(12, bold=True))
        p.setPen(readable(c.lighter(125) if dark else c.darker(135), over(bg, surface(dark))))
        p.drawText(rect, Qt.AlignCenter, text)

    def paintEvent(self, _):
        if self.text:
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            Pill.paint(p, QRectF(self.rect()), self.text, self.level)


class Section(QWidget):
    """A numbered step: big title (optionally a pill such as 必选), a subtle explanation under it, then the
    controls, all indented to the title so the number stands out on the left."""

    def __init__(self, n, title, hint="", pill=None, parent=None):
        super().__init__(parent)
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(3)
        self.dot = NumberDot(n)
        grid.addWidget(self.dot, 0, 0, Qt.AlignTop)
        head = QHBoxLayout()
        head.setSpacing(10)
        self.title = StrongBodyLabel(title)
        self.title.setFont(font(16, bold=True))
        head.addWidget(self.title)
        if pill:
            head.addWidget(Pill(*pill))
        head.addStretch(1)
        grid.addLayout(head, 0, 1)
        self.hint = subtle(CaptionLabel(hint))
        self.hint.setWordWrap(True)
        grid.addWidget(self.hint, 1, 1)
        # only once it has a parent: showing a parentless label opens it as a window of its own (it flashed on
        # the screen at start-up, before the main window)
        self.hint.setVisible(bool(hint))
        self.body = QVBoxLayout()
        self.body.setSpacing(10)
        self.body.setContentsMargins(0, 8, 0, 0)
        grid.addLayout(self.body, 2, 1)
        grid.setColumnStretch(1, 1)


class Heading(QWidget):
    """A small bold heading in the secondary colour with a hairline to the right edge."""

    def __init__(self, text, parent=None):
        super().__init__(parent)
        self.text = text
        self.setFixedHeight(24)

    def paintEvent(self, _):
        dark = isDarkTheme()
        p = QPainter(self)
        f = font(12.5, bold=True)
        p.setFont(f)
        p.setPen(_ink(dark)[2])
        w = QFontMetrics(f).horizontalAdvance(self.text)
        p.drawText(QRectF(0, 0, w + 2, self.height()), Qt.AlignLeft | Qt.AlignVCenter, self.text)
        p.setPen(QColor(255, 255, 255, 26) if dark else QColor(0, 0, 0, 22))
        y = self.height() // 2 + 1
        p.drawLine(int(w + 10), y, self.width(), y)


class StatTiles(QWidget):
    """Counts as tiles: a big number over a short label, `cols` per row, a coloured dot per kind."""

    TILE, GAP = 58, 8

    def __init__(self, cols=2, parent=None):
        super().__init__(parent)
        self.cols, self.items = cols, []

    def set(self, items):
        """items: [(number text, label, level or None)]."""
        self.items = list(items)
        rows = (len(self.items) + self.cols - 1) // self.cols
        self.setFixedHeight(rows * self.TILE + max(rows - 1, 0) * self.GAP)
        self.update()

    def paintEvent(self, _):
        dark = isDarkTheme()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        hi, _, lo = _ink(dark)
        w = (self.width() - (self.cols - 1) * self.GAP) / self.cols
        for i, (num, label, level) in enumerate(self.items):
            x, y = (i % self.cols) * (w + self.GAP), (i // self.cols) * (self.TILE + self.GAP)
            r = QRectF(x, y, w, self.TILE)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, 12) if dark else QColor(0, 0, 0, 8))
            p.drawRoundedRect(r, 6, 6)
            p.setFont(font(19, bold=True))
            p.setPen(hi)
            p.drawText(QRectF(x + 12, y + 5, w - 20, 28), Qt.AlignLeft | Qt.AlignVCenter, num)
            lx = 12
            if level:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(150, 150, 150) if level == "neutral" else ACCENT[level])
                p.drawEllipse(QRectF(x + 12, y + 39, 7, 7))
                lx = 24
            p.setFont(font(12))
            p.setPen(lo)
            p.drawText(QRectF(x + lx, y + 32, w - lx - 6, 20), Qt.AlignLeft | Qt.AlignVCenter, label)


class RecentTable(QWidget):
    """Recently opened folders as an aligned table: folder name over its path, last opened, photos, to delete
    and a status pill. Click selects, double-click / Enter opens; Up / Down move the selection."""
    from PySide6.QtCore import Signal
    selected = Signal(str)
    activated = Signal(str)

    ROW, HEAD = 54, 30

    def __init__(self, headers, parent=None):
        super().__init__(parent)
        self.headers = headers  # name, when, photos, delete, status
        self.rows, self.cur, self.hover = [], -1, -1
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)

    def set_rows(self, rows):
        """rows: dicts with path, name, sub, when, n, delete, status (text, level), tip."""
        self.rows, self.cur, self.hover = list(rows), -1, -1
        self.setFixedHeight(self.HEAD + len(self.rows) * self.ROW + 2)
        self.update()

    def _cols(self):
        w = self.width()
        status, num, when = 150, 80, 116
        x4 = w - status
        x3 = x4 - num - 16
        x2 = x3 - num - 12
        x1 = x2 - when - 12
        return [(0, x1 - 16), (x1, when), (x2, num), (x3, num), (x4 + 16, status - 16)]

    def _row_at(self, y):
        i = int((y - self.HEAD) // self.ROW)
        return i if y >= self.HEAD and 0 <= i < len(self.rows) else -1

    def mouseMoveEvent(self, e):
        i = self._row_at(e.position().y())
        if i != self.hover:
            self.hover = i
            self.setToolTip(self.rows[i].get("tip", "") if i >= 0 else "")
            self.update()

    def leaveEvent(self, e):
        self.hover = -1
        self.update()

    def mousePressEvent(self, e):
        i = self._row_at(e.position().y())
        if i >= 0:
            self._select(i)

    def mouseDoubleClickEvent(self, e):
        i = self._row_at(e.position().y())
        if i >= 0:
            self.activated.emit(self.rows[i]["path"])

    def keyPressEvent(self, e):
        if not self.rows:
            return super().keyPressEvent(e)
        if e.key() in (Qt.Key_Down, Qt.Key_Up):
            self._select(min(max(self.cur + (1 if e.key() == Qt.Key_Down else -1), 0), len(self.rows) - 1))
        elif e.key() in (Qt.Key_Return, Qt.Key_Enter) and self.cur >= 0:
            self.activated.emit(self.rows[self.cur]["path"])
        else:
            super().keyPressEvent(e)

    def _select(self, i):
        self.cur = i
        self.update()
        self.selected.emit(self.rows[i]["path"])

    def current(self):
        return self.rows[self.cur]["path"] if 0 <= self.cur < len(self.rows) else None

    def paintEvent(self, _):
        dark = isDarkTheme()
        hi, mid, lo = _ink(dark)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        cols = self._cols()
        line = QColor(255, 255, 255, 22) if dark else QColor(0, 0, 0, 18)
        p.setFont(font(12, bold=True))
        p.setPen(lo)
        for c, (x, w) in enumerate(cols):
            align = Qt.AlignRight if c in (2, 3) else Qt.AlignLeft
            p.drawText(QRectF(x + (12 if c == 0 else 0), 0, w, self.HEAD - 4), align | Qt.AlignVCenter, self.headers[c])
        p.setPen(line)
        p.drawLine(0, self.HEAD - 1, self.width(), self.HEAD - 1)
        for i, r in enumerate(self.rows):
            y = self.HEAD + i * self.ROW
            if i == self.cur or i == self.hover:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(255, 255, 255, 20 if i == self.cur else 10) if dark
                           else QColor(0, 0, 0, 14 if i == self.cur else 7))
                p.drawRoundedRect(QRectF(0, y + 2, self.width(), self.ROW - 4), 6, 6)
            if i == self.cur:
                p.setPen(Qt.NoPen)
                p.setBrush(ACCENT["brand"])
                p.drawRoundedRect(QRectF(1, y + 16, 3, self.ROW - 32), 1.5, 1.5)
            gone = r["status"][1] == "danger"
            x, w = cols[0]
            nf, sf = font(13.5, bold=True), font(11.5)
            p.setFont(nf)
            p.setPen(lo if gone else hi)
            p.drawText(QRectF(x + 12, y + 7, w - 12, 22), Qt.AlignLeft | Qt.AlignVCenter,
                       QFontMetrics(nf).elidedText(r["name"], Qt.ElideRight, int(w - 12)))
            p.setFont(sf)
            p.setPen(lo)
            p.drawText(QRectF(x + 12, y + 28, w - 12, 18), Qt.AlignLeft | Qt.AlignVCenter,
                       QFontMetrics(sf).elidedText(r["sub"], Qt.ElideMiddle, int(w - 12)))
            p.setFont(font(13))
            for c, key in ((1, "when"), (2, "n"), (3, "delete")):
                x, w = cols[c]
                p.setPen(mid if c == 1 else hi)
                p.drawText(QRectF(x, y, w, self.ROW), (Qt.AlignRight if c > 1 else Qt.AlignLeft) | Qt.AlignVCenter,
                           r[key])
            x, w = cols[4]
            text, level = r["status"]
            pw = QFontMetrics(font(12, bold=True)).horizontalAdvance(text) + 18
            Pill.paint(p, QRectF(x, y + (self.ROW - 22) / 2, pw, 22), text, level)
            if i < len(self.rows) - 1 and self.cur not in (i, i + 1) and self.hover not in (i, i + 1):
                p.setPen(line)
                p.drawLine(12, int(y + self.ROW), self.width() - 12, int(y + self.ROW))


class BadgeRow(QWidget):
    """Counts and notices in one row that wraps: a count is a short label with a bold number (and a dot in
    its colour), a notice is a tinted pill. Items may carry a tooltip and an action (a click runs it)."""

    H, GAP = 26, 8

    def __init__(self, parent=None):
        super().__init__(parent)
        self.items = []
        self.setMouseTracking(True)

    def set(self, items):
        """items: dicts with kind 'count' (label, num, level) or 'note' (text, level); optional tip, action."""
        self.items = list(items)
        self.setMinimumHeight(self._layout(max(self.width(), 300))[1])
        self.updateGeometry()
        self.update()

    def _width(self, it):
        if it["kind"] == "note":
            return QFontMetrics(font(12, bold=True)).horizontalAdvance(it["text"]) + 20
        w = QFontMetrics(font(12.5)).horizontalAdvance(it["label"]) + 6
        w += QFontMetrics(font(13, bold=True)).horizontalAdvance(it["num"]) + 20
        return w + (12 if it.get("level") else 0)

    def _layout(self, width):
        x = y = 0
        out = []
        for it in self.items:
            w = self._width(it)
            if x and x + w > width:
                x, y = 0, y + self.H + 6
            out.append((QRectF(x, y, w, self.H), it))
            x += w + self.GAP
        return out, (y + self.H if self.items else 0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        return self._layout(w)[1]

    def sizeHint(self):
        from PySide6.QtCore import QSize
        return QSize(400, self._layout(400)[1])

    def resizeEvent(self, e):
        self.setMinimumHeight(self._layout(self.width())[1])

    def _at(self, pos):
        return next((it for r, it in self._layout(self.width())[0] if r.contains(pos)), None)

    def mouseMoveEvent(self, e):
        it = self._at(e.position())
        self.setToolTip(it.get("tip", "") if it else "")
        self.setCursor(Qt.PointingHandCursor if it and it.get("action") else Qt.ArrowCursor)

    def mousePressEvent(self, e):
        it = self._at(e.position())
        if it and it.get("action"):
            it["action"]()

    def paintEvent(self, _):
        dark = isDarkTheme()
        hi, _, lo = _ink(dark)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        for r, it in self._layout(self.width())[0]:
            if it["kind"] == "note":
                Pill.paint(p, r, it["text"], it.get("level", "neutral"))
                continue
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, 14) if dark else QColor(0, 0, 0, 9))
            p.drawRoundedRect(r, 6, 6)
            x = r.x() + 10
            if it.get("level"):
                p.setBrush(QColor(150, 150, 150) if it["level"] == "neutral" else ACCENT[it["level"]])
                p.drawEllipse(QRectF(x, r.y() + 10, 6, 6))
                x += 12
            lf, nf = font(12.5), font(13, bold=True)
            p.setFont(lf)
            p.setPen(lo)
            lw = QFontMetrics(lf).horizontalAdvance(it["label"])
            p.drawText(QRectF(x, r.y(), lw + 2, r.height()), Qt.AlignLeft | Qt.AlignVCenter, it["label"])
            p.setFont(nf)
            p.setPen(hi)
            p.drawText(QRectF(x + lw + 6, r.y(), r.right() - x - lw - 6, r.height()), Qt.AlignLeft | Qt.AlignVCenter,
                       it["num"])
