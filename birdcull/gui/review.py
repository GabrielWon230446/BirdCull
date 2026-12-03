"""Review page: groups of similar photos, green = keep, red = delete."""
import time
from pathlib import Path

from PySide6.QtCore import QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QCompleter, QFrame, QHBoxLayout, QVBoxLayout, QWidget
from qfluentwidgets import (Action, BodyLabel, CaptionLabel, CardWidget, CheckBox, ComboBox, FlowLayout, InfoBar,
                            InfoBarPosition, LineEdit, MessageBox, MessageBoxBase, PrimaryPushButton, PushButton,
                            RoundMenu,
                            ScrollArea, SegmentedWidget, Slider, SpinBox, StrongBodyLabel, SubtitleLabel, isDarkTheme)
from qfluentwidgets import FluentIcon as FIF

from ..i18n import MOD_KEY, tr
from .ui import FitDialog

TILE_W, THUMB_H, META_H = 208, 139, 50
CHUNK = 20  # groups added per scroll step

KEEP, DELETE, GREY = QColor(46, 160, 67), QColor(209, 36, 47), QColor(140, 140, 140)
WARN = QColor(214, 128, 0)  # "maybe not a bird"
NB_FILTER = "maybe_nonbird"  # species-filter entry: groups with a photo that may not be a bird
FLOCK_FILTER = "flock"       # species-filter entry: the flock groups (several birds, grouped without species)


def thumb_pixmap(path: Path, w: int, h: int, dpr: float = 1.0) -> QPixmap:
    """Thumbnail decoded with Pillow (Qt's JPEG plugin is not always shipped), sharp on high-DPI screens."""
    from PIL import Image
    try:
        with Image.open(path) as im:
            im = im.convert("RGB")
            im.thumbnail((int(w * dpr), int(h * dpr)), Image.LANCZOS)
            data = im.tobytes()
            qi = QImage(data, im.width, im.height, 3 * im.width, QImage.Format_RGB888).copy()
    except Exception:
        return QPixmap()
    pix = QPixmap.fromImage(qi)
    pix.setDevicePixelRatio(dpr)
    return pix


def subject_label(s):
    return tr(s if s in ("人", "无鸟画面") else "动物")


def region_combo(required=False):
    """Region picker for the species list: 自动 (GPS), 不限地区, then each country and its provinces.

    required (start page): no 不限地区, and nothing chosen at first (currentData() is None) until the user
    picks the place the photos were taken (without a region BirdTrace chooses among the world's birds)."""
    from ..i18n import LANG
    from ..species import regions
    cb = ComboBox()
    cb.addItem(tr("自动 · 按照片 GPS"), userData="auto")
    if not required:
        cb.addItem(tr("不限地区"), userData="")
    label = (lambda zh, en: en) if LANG == "en" else (lambda zh, en: zh)
    names = {code: label(zh, en) for code, parent, zh, en in regions() if not parent}
    for code, parent, zh, en in regions():  # each country, then its provinces / states as "中国 · 云南省"
        cb.addItem(f"{names.get(parent, parent)} · {label(zh, en)}" if parent else label(zh, en), userData=code)
    cb.setMaxVisibleItems(18)
    cb.setFixedWidth(200)
    if required:
        cb.setPlaceholderText(tr("请选择拍摄地区"))
        cb.setCurrentIndex(-1)
    return cb


def set_region(cb, code):
    i = cb.findData("auto" if code is None else code)
    if i >= 0:
        cb.setCurrentIndex(i)
    return i >= 0


def pick_tag(result):
    """File-name tag for 精选 in this folder's naming language: _精选 or _pick."""
    from ..core import PICK_TAGS
    return PICK_TAGS.get(result["params"].get("folder_lang", "zh"), PICK_TAGS["zh"])


def species_text(r):
    """'白颊噪鹛 99%' (+ the runner-up when it is not negligible), or '' when not identified."""
    from ..species import name
    sp = r.get("sp")
    if not sp:
        return ""
    if r.get("sp_mark") is not None:
        s = name(sp[0][0]) + " · "
        return s + (tr("已手动更正，原识别为 {name}", name=name(r["sp_from"])) if r.get("sp_from") is not None
                    else tr("已手动确认"))
    s = f"{name(sp[0][0])} {sp[0][1] * 100:.0f}%"
    if r.get("sp_from") is not None:
        s += " · " + tr("已手动更正，原识别为 {name}", name=name(r["sp_from"]))
    if len(sp) > 1 and sp[1][1] >= 0.05:
        s += " · " + tr("其次为 {name} {p}%", name=name(sp[1][0]), p=f"{sp[1][1] * 100:.0f}")
    return s


def badge_text(r):
    """留 / 删, plus where the photo is after a move: ·已移走, or ·待放回 / ·待移 until 应用更改."""
    from ..core import desired_dir, moved_dir, same_place
    d = tr({"keep": "留", "delete": "删"}.get(r.get("decision"), "跳过"))
    cur = moved_dir(r)
    if not cur:
        return d
    from ..files import is_nonbird, is_trash
    want = desired_dir(r)
    if same_place(cur, want):
        return d + tr("·已移动" if is_trash(cur) or is_nonbird(cur) else "·已归档")
    return d + tr("·待移回" if not want else "·待移动")


def is_manual(r):
    """Decided by hand (overrides.json): shown as ·手动, also after 应用更改 moved the photo."""
    return bool(r.get("manual")) and r.get("decision") in ("keep", "delete")


def meta_text(r):
    st = r.get("status")
    from ..grouping import FRAME_KINDS
    if st in FRAME_KINDS and r.get("bird_sharp") is not None:  # measured as a whole picture
        what = "无主体画面" if FRAME_KINDS[st] == "无主体" else "未识别到鸟" if st == "unsure" else "鸟的置信度较低"
        return tr(what) + " · " + tr("画面 {b}", b=f"{r['bird_sharp']:.0f}")
    if st == "bird":
        head = tr("头部 {v}", v=f"{r['eye_sharp']:.0f}") if r.get("eye_ok") and r.get("eye_sharp") else tr("头部 —")
        return head + " · " + tr("鸟身 {b}", b=f"{r.get('bird_sharp', 0):.0f}")
    if st == "subject":
        return subject_label(r.get("subject")) + " · " + tr("主体 {b}", b=f"{r.get('bird_sharp', 0):.0f}")
    return tr({"not_bird": "无主体画面", "other_subject": "人物或动物", "unsure": "未识别到鸟",
               "low_conf": "鸟的置信度较低", "error": "读取失败"}.get(st, st or ""))


def nonbird_text(r):
    """Why the photo is flagged "maybe not a bird" (or that the user said it is not one), else ''."""
    if r.get("nb_mark") == "nonbird":
        return tr("已手动标为“不是鸟”，与动物照片一起分组。按 N 或右键可撤销。")
    if auto_nonbird(r):
        if r["nb_auto"] == "beast" and r.get("beast"):
            why = tr("检测模型判断为{a}，置信度 {p}%，高于判断为鸟的置信度", a=tr(r["beast"][0]),
                     p=f"{r['beast'][1] * 100:.0f}")
        else:
            why = tr("鸟种识别结果分散，与任何鸟种都不吻合")
        return tr("已自动判定为不是鸟：{why}。与动物照片一起分组；按 N 或右键可改回鸟。", why=why)
    if r.get("maybe_nonbird"):
        from ..species import NB_ANY_TOP, NB_TOP
        k = NB_TOP if len(r["nb_spread"]) == 2 else NB_ANY_TOP
        return tr("可能不是鸟：最接近的 {k} 个鸟种合计只有 {p}%。请确认；不是鸟时按 N。",
                  k=k, p=f"{r['nb_spread'][0] * 100:.1f}")  # one decimal: 94.7 must not read as 95
    return ""


def auto_nonbird(r):
    """Taken for a non-bird automatically (species.auto_not_birds) and not overruled by the user."""
    return bool(r.get("nb_auto")) and r.get("status") == "subject" and not r.get("nb_mark")


def info_text(r):
    """One line for the big view: decision, species, numbers, and the "maybe not a bird" warning."""
    s = f"{badge_text(r)}   {species_text(r)}   {meta_text(r)}"
    return s + ("   ⚠ " + tr("可能不是鸟 · 按 N 标记") if r.get("maybe_nonbird") else "")


def tooltip(r):
    """Hover text of a photo: a small two-column table (bold label, value)."""
    import html
    rows = [(tr("文件"), r["path"])]
    if species_text(r):
        rows.append((tr("鸟种"), species_text(r)))
    if nonbird_text(r):
        rows.append((tr("提示"), nonbird_text(r)))
    if r.get("flock"):
        rows.append((tr("鸟群"), tr("画面中有多只鸟：按画面和拍摄时间分组，不区分鸟种；可右键调整")))
    own = r.get("user_dir") and not r.get("moved")
    from ..core import desired_dir, moved_dir, same_place
    dest = desired_dir(r)
    if dest and r.get("decision") == "keep" and not same_place(dest, moved_dir(r)):
        rows.append((tr("应用后"), tr("移入“{f}”文件夹", f=dest)))
    if own:
        from ..files import special_dirs
        rows.append((tr("位置"), tr("位于自建的“{f}”文件夹：应用更改时不移动、不修改星级；手动标为删除后才移入 {trash}",
                                    f=r["user_dir"], trash=special_dirs(r.get("dir_lang", "zh"))[0])))
    from ..core import star_rating
    stars = 0 if own else star_rating(r)
    if stars:
        rows.append((tr("星级"), "★" * stars + ("　" + tr("精选") if stars == 5 else "")))
    if r.get("why") and r.get("decision") == "delete":
        rows.append((tr("删除原因"), r["why"]))
    if is_manual(r):
        rows.append((tr("调整"), tr("已手动调整")))
    if r.get("moved"):
        rows.append((tr("当前位置"), r["moved"]))
    expo = []
    if r.get("over", 0) >= 0.05:
        expo.append(tr("过曝 {p}%", p=f"{r['over'] * 100:.0f}"))
    if r.get("under", 0) >= 0.15:
        expo.append(tr("欠曝 {p}%", p=f"{r['under'] * 100:.0f}"))
    if expo:
        rows.append((tr("曝光"), " · ".join(expo)))
    body = "".join(f'<tr><td style="padding:1px 12px 1px 0; white-space:nowrap"><b>{html.escape(k)}</b></td>'
                   f'<td style="padding:1px 0">{html.escape(str(v))}</td></tr>' for k, v in rows)
    return f'<table cellspacing="0" style="max-width:420px">{body}</table>'


def _pill(p, x, y, text, bg, fg, f, h=20, icon=None):
    """A rounded label at (x, y); returns its width."""
    p.setFont(f)
    w = p.fontMetrics().horizontalAdvance(text) + (14 if text else 6) + (14 if icon else 0)
    p.setPen(Qt.NoPen)
    p.setBrush(bg)
    p.drawRoundedRect(QRectF(x, y, w, h), h / 2, h / 2)
    tx = x
    if icon == "star":
        _star(p, QRectF(x + 5, y + 4, h - 8, h - 8), fg)
        tx += 14
    p.setPen(fg)
    if text:
        p.drawText(QRectF(tx, y, w - (tx - x), h), Qt.AlignCenter, text)
    return w


def _star(p, r, col, filled=True):
    import math
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QPolygonF
    cx, cy, rad = r.center().x(), r.center().y(), r.width() / 2
    pts = [QPointF(cx + (rad if k % 2 == 0 else rad * 0.45) * math.sin(k * math.pi / 5),
                   cy - (rad if k % 2 == 0 else rad * 0.45) * math.cos(k * math.pi / 5)) for k in range(10)]
    p.save()
    p.setPen(QPen(col, 1.2))
    p.setBrush(col if filled else Qt.NoBrush)
    p.drawPolygon(QPolygonF(pts))
    p.restore()


def _chip(p, x, y, text, level, dark, f):
    """A small verdict chip: coloured dot + text; returns its width."""
    from .info import LEVEL
    p.setFont(f)
    w = p.fontMetrics().horizontalAdvance(text) + 22
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(255, 255, 255, 14) if dark else QColor(0, 0, 0, 12))
    p.drawRoundedRect(QRectF(x, y, w, 20), 4, 4)
    p.setBrush(LEVEL.get(level, LEVEL["neutral"]))
    p.drawEllipse(QRectF(x + 7, y + 7, 6, 6))
    if level == "bad":
        p.setPen(QColor(255, 180, 178) if dark else QColor(190, 40, 40))
    else:
        p.setPen(QColor(215, 215, 215) if dark else QColor(60, 60, 60))
    p.drawText(QRectF(x + 17, y, w - 19, 20), Qt.AlignLeft | Qt.AlignVCenter, text)
    return w


class Tile(QWidget):
    """One photo: thumbnail framed green (keep) / red (delete) with its badges; under it the file name
    with shutter / aperture / ISO, and chips for sharpness (against the group's sharpest), exposure and
    how much of the frame the bird fills."""

    def __init__(self, page, rec, recs):
        super().__init__()
        self.page, self.rec, self.recs = page, rec, recs
        self.setFixedSize(TILE_W, THUMB_H + META_H)
        self.setCursor(Qt.PointingHandCursor)
        self.setMouseTracking(True)
        self._pix = None
        self.refresh()

    def refresh(self):
        self.setToolTip(tooltip(self.rec))
        self.update()

    def pixmap(self):
        if self._pix is None:
            self._pix = thumb_pixmap(self.page.cache / "thumbs" / f"{self.rec['id']}.jpg", TILE_W, THUMB_H,
                                     self.devicePixelRatioF())
        return self._pix

    def paintEvent(self, _):
        from ..core import is_pick
        from .info import (CURSOR, DELETE, GOLD, GREY, KEEP, WARN, expo_verdict, exposure_short, font,
                           sharp_verdict, size_text)
        r = self.rec
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        dark = isDarkTheme()
        dec = r.get("decision")
        col = GREY if dec not in ("keep", "delete") else (KEEP if dec == "keep" else DELETE)
        box = QRectF(1, 1, TILE_W - 2, THUMB_H - 2)
        if self.page.cur is self:  # keyboard / mouse cursor: a blue ring round the photo
            p.setPen(QPen(CURSOR, 2.5))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(box, 9, 9)
            box = box.adjusted(3.5, 3.5, -3.5, -3.5)
        clip = QPainterPath()
        clip.addRoundedRect(box, 7, 7)
        p.fillPath(clip, QColor(0, 0, 0) if dark else QColor(225, 225, 225))
        pix = self.pixmap()
        if not pix.isNull():
            p.save()
            p.setClipPath(clip)
            pw, ph = pix.width() / pix.devicePixelRatio(), pix.height() / pix.devicePixelRatio()
            k = max(box.width() / pw, box.height() / ph)  # fill the frame
            target = QRectF(box.center().x() - pw * k / 2, box.center().y() - ph * k / 2, pw * k, ph * k)
            if dec == "delete":
                p.setOpacity(0.45)
            p.drawPixmap(target, pix, QRectF(0, 0, pix.width(), pix.height()))
            p.restore()
        p.setPen(QPen(col, 2))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(box.adjusted(1, 1, -1, -1), 6, 6)
        # badges: decision (+ where it is, ·手动), 精选 star, rank; "maybe not a bird" at the bottom
        bold = font(12, bold=True)
        x0, y0 = box.x() + 6, box.y() + 6
        txt = badge_text(r) + (tr("·手动") if is_manual(r) else "")
        ink = QColor(6, 33, 15) if dec == "keep" else QColor(42, 6, 6) if dec == "delete" else QColor(255, 255, 255)
        x = x0 + _pill(p, x0, y0, txt, col, ink, bold) + 4
        if is_pick(r):
            _pill(p, x, y0, "", GOLD, QColor(42, 31, 0), bold, icon="star")
        if r.get("rank") and dec in ("keep", "delete"):
            rt = f"#{r['rank']}"
            p.setFont(bold)
            rw = p.fontMetrics().horizontalAdvance(rt) + 14
            _pill(p, box.right() - 6 - rw, y0, rt, QColor(0, 0, 0, 160), QColor(255, 255, 255), bold)
        if r.get("maybe_nonbird"):
            _pill(p, x0, box.bottom() - 26, tr("可能不是鸟"), WARN, QColor(255, 255, 255), bold)
        elif auto_nonbird(r):
            _pill(p, x0, box.bottom() - 26, tr("自动判为不是鸟"), WARN, QColor(255, 255, 255), bold)
        right = box.right() - 6
        if self.page.compare_id == r["id"]:  # picked (C) as the first photo of a comparison
            ct = tr("对比")
            p.setFont(bold)
            cw = p.fontMetrics().horizontalAdvance(ct) + 14
            _pill(p, right - cw, box.bottom() - 26, ct, CURSOR, QColor(255, 255, 255), bold)
            right -= cw + 4
        if r["id"] in self.page.sel_ids:  # selected: a tint and a check mark
            from PySide6.QtCore import QPointF
            tint = QColor(CURSOR)
            tint.setAlpha(70)
            p.fillPath(clip, tint)
            p.setPen(QPen(CURSOR, 2.5))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(box.adjusted(1, 1, -1, -1), 6, 6)
            c = QPointF(right - 10, box.bottom() - 16)
            p.setPen(QPen(QColor(255, 255, 255), 2))
            p.setBrush(CURSOR)
            p.drawEllipse(c, 10, 10)
            p.drawLine(c + QPointF(-4.5, 0.5), c + QPointF(-1.2, 3.8))
            p.drawLine(c + QPointF(-1.2, 3.8), c + QPointF(4.8, -3.5))
        # file name + shutter / aperture / ISO
        y = THUMB_H + 4
        p.setFont(font(12.5))
        p.setPen(QColor(240, 240, 240) if dark else QColor(25, 25, 25))
        stem = r["path"].rsplit("/", 1)[-1].rsplit(".", 1)[0]
        p.drawText(QRectF(1, y, TILE_W, 18), Qt.AlignLeft | Qt.AlignVCenter, stem)
        nw = p.fontMetrics().horizontalAdvance(stem) + 8
        p.setFont(font(12))
        p.setPen(QColor(150, 150, 150) if dark else QColor(92, 92, 92))
        ex = p.fontMetrics().elidedText(exposure_short(r.get("info") or {}), Qt.ElideLeft, int(TILE_W - nw))
        p.drawText(QRectF(nw, y, TILE_W - nw - 1, 18), Qt.AlignRight | Qt.AlignVCenter, ex)
        # verdict chips
        y += 24
        f = font(11.5)
        from ..grouping import is_ranked
        if is_ranked(r) and dec in ("keep", "delete"):
            x = 1
            p.setFont(f)
            for text, level in (sharp_verdict(r), expo_verdict(r), (size_text(r), "neutral")):
                if text and x + p.fontMetrics().horizontalAdvance(text) + 22 <= TILE_W:
                    x += _chip(p, x, y, text, level, dark, f) + 4
        else:
            _chip(p, 1, y, meta_text(r), "neutral", dark, f)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.page.set_cur(self, scroll=False)
            mods = e.modifiers()
            if mods & Qt.ShiftModifier and mods & Qt.ControlModifier:  # Ctrl+Shift+click: add / drop one photo
                self.page.toggle_sel(self)
            elif mods & Qt.ShiftModifier:  # Shift+click: select from the first Shift+clicked photo to this one
                self.page.shift_click(self)
            elif mods & Qt.ControlModifier:  # Ctrl+click: pick for a comparison, like C
                self.page.compare_key(self.rec)
            elif self.page.sel:  # a plain click ends a selection (and changes nothing else)
                self.page.clear_sel()
            else:
                self.page.toggle(self.rec)
            self.page.setFocus()

    def mouseDoubleClickEvent(self, e):
        if e.modifiers() & (Qt.ControlModifier | Qt.ShiftModifier):
            return
        self.page.toggle(self.rec)  # undo the first click's toggle
        self.page.open_viewer(self)

    def mouseMoveEvent(self, e):
        # the cursor follows the mouse only when the mouse really moves: scrolling with the
        # keyboard slides other tiles under a resting mouse and must not steal the cursor
        self.page.mouse_over(self, e.globalPosition().toPoint())

    def contextMenuEvent(self, e):
        self.page.set_cur(self, scroll=False)
        self.page.group_menu(self, e.globalPos())


class GroupCard(CardWidget):
    """A group: its name (species, 鸟群, 人 ...) with counts, the time span on the right, its photos."""

    def __init__(self, page, title, recs):
        super().__init__()
        self.page, self.recs = page, recs
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 14)
        lay.setSpacing(10)
        self.head = StrongBodyLabel()
        self.counts = CaptionLabel()
        self.sub = CaptionLabel(title)
        top = QHBoxLayout()
        top.setSpacing(10)
        top.addWidget(self.head)
        top.addWidget(self.counts)
        top.addStretch(1)
        top.addWidget(self.sub)
        lay.addLayout(top)
        body = QWidget()
        self.flow = FlowLayout(body, needAni=False)
        self.flow.setContentsMargins(0, 0, 0, 0)
        self.flow.setHorizontalSpacing(12)
        self.flow.setVerticalSpacing(12)
        self.tiles = []
        for r in recs:
            t = Tile(page, r, recs)
            self.tiles.append(t)
            self.flow.addWidget(t)
        lay.addWidget(body)
        self.refresh()

    def refresh(self):
        name, counts = self.page.group_parts(self.recs)
        self.head.setText(name)
        self.counts.setText(counts)
        for t in self.tiles:
            t.refresh()


FOLDER_MODE_TEXT = (("none", "不移动任何文件"), ("trash", "只移出待删照片"), ("species", "按鸟种分文件夹"),
                    ("stars", "按星级分文件夹"), ("species_stars", "鸟种文件夹内再按星级分"))


def folder_mode_note(mode, lang):
    """One line under the folder-mode choice: where the photos go."""
    from ..core import STAR_FOLDERS
    from ..files import special_dirs
    trash, nonbird = special_dirs(lang)
    a, b = STAR_FOLDERS.get(lang, STAR_FOLDERS["zh"])[5], STAR_FOLDERS.get(lang, STAR_FOLDERS["zh"])[3]
    return {
        "none": tr("照片和同名文件都留在原位置，只写入 XMP 信息；适合已导入 Lightroom 的照片"),
        "trash": tr("待删照片移入“{t}”，其余照片都留在原位置", t=trash),
        "species": tr("待删照片移入“{t}”，人物、动物与无主体画面移入“{n}”，保留的鸟片按鸟种分文件夹", t=trash, n=nonbird),
        "stars": tr("待删照片移入“{t}”，人物、动物与无主体画面移入“{n}”，保留的鸟片分入“{a}”和“{b}”",
                    t=trash, n=nonbird, a=a, b=b),
        "species_stars": tr("与“按鸟种分文件夹”相同，每个鸟种文件夹内再分“{a}”和“{b}”", a=a, b=b),
    }[mode]


class ApplyDialog(FitDialog, MessageBoxBase):
    """What 应用更改 is about to do: how the files are sorted (FOLDER_MODES) and whether the XMP information is
    written, chosen here, and a table of what that does to this folder (core.apply_preview), following the choice.
    The table and the notes under it scroll when the window is too low for them (FitDialog)."""

    _fit_width = 640

    def __init__(self, parent, result, cache, folders, ratings):
        super().__init__(parent)
        from .ui import scroll_box, subtle
        self.result, self.cache = result, cache
        self.lang = result["params"].get("folder_lang", "zh")
        self.viewLayout.addWidget(SubtitleLabel(tr("应用更改")))
        grid = QHBoxLayout()
        grid.setSpacing(12)
        lab = BodyLabel(tr("文件夹整理"))
        lab.setFixedHeight(32)
        self.mode = ComboBox()
        for key, text in FOLDER_MODE_TEXT:
            self.mode.addItem(tr(text), userData=key)
        self.mode.setCurrentIndex(max(self.mode.findData(folders), 0))
        self.mode.setMinimumWidth(240)
        grid.addWidget(lab)
        grid.addWidget(self.mode)
        grid.addStretch(1)
        self.viewLayout.addLayout(grid)
        self.mode_note = subtle(CaptionLabel())
        self.mode_note.setWordWrap(True)
        self.viewLayout.addWidget(self.mode_note)
        self.xmp = CheckBox(tr("写入 XMP 信息：星级、排除旗标、鸟种与结论关键字"))
        self.xmp.setChecked(bool(ratings))
        self.viewLayout.addWidget(self.xmp)
        self.xmp_note = subtle(CaptionLabel(tr("Lightroom 等软件导入照片时读取；精选 5 星、次片 3 星，待删照片加“排除”旗标"
                                                "（Lightroom Classic 13.2 及以上）")))
        self.xmp_note.setWordWrap(True)
        self.viewLayout.addWidget(self.xmp_note)
        self.box = QWidget()
        self.box_lay = QVBoxLayout(self.box)
        self.box_lay.setContentsMargins(0, 4, 10, 0)  # right: room for the scroll bar when it scrolls
        self.box_lay.setSpacing(10)
        self._fit_scroll = scroll_box(self.box)
        self.viewLayout.addWidget(self._fit_scroll)
        self.yesButton.setText(tr("应用"))
        self.cancelButton.setText(tr("取消"))
        self.mode.currentIndexChanged.connect(lambda _: self._refresh())
        self.xmp.stateChanged.connect(lambda _: self._refresh())
        self._refresh()

    def value(self):
        """(folder mode, write the XMP information)."""
        return self.mode.currentData(), self.xmp.isChecked()

    def _refresh(self):
        from ..core import STAR_FOLDERS, apply_preview
        from ..files import special_dirs
        from ..ratings import KEYWORDS
        from .ui import Callout, Table, b, hl, rich
        mode, on = self.value()
        self.mode_note.setText(folder_mode_note(mode, self.lang))
        self.xmp_note.setVisible(on)
        while self.box_lay.count():
            w = self.box_lay.takeAt(0).widget()
            if w is not None:  # off screen at once, deleted when the event loop gets to it
                w.setParent(None)
                w.deleteLater()
        c = apply_preview(self.result, self.cache, mode, on)
        trash, nonbird = special_dirs(self.lang)
        stars = STAR_FOLDERS.get(self.lang, STAR_FOLDERS["zh"])
        x = c["xmp"]

        def add(wd):  # shown at once: a widget added to a shown dialog is only shown later, and fit() would
            self.box_lay.addWidget(wd)  # not count it (the scroll area came out 4 px high after a new choice)
            wd.show()
        if not c["photos"]:
            add(rich(BodyLabel(), tr("按当前设置，没有需要应用的更改。")))
        else:
            moved = c["trash"] + c["nonbird"] + c["back"] + c["sorted"]
            text = tr("将处理 {n} 张照片", n=b(f"{c['photos']:,}"))
            if moved:
                text += tr("，移动其中 {m} 张，共 {f} 个文件，包括同名的 RAW、XMP 等文件", m=b(f"{moved:,}"), f=b(f"{c['files']:,}"))
            add(rich(BodyLabel(), text + tr("。")))
            rows = []
            if c["trash"]:
                rows.append([hl(tr("待删"), "danger"), b(f"{c['trash']:,}"), tr("移入 {f}", f=trash)])
            if c["nonbird"]:
                rows.append([hl(tr("非鸟"), "warn"), b(f"{c['nonbird']:,}"),
                             tr("保留的人物与动物照片及无主体画面，移入 {f}", f=nonbird)])
            if c["sorted"]:
                if mode == "stars":
                    how = tr("按星级移入“{a}”和“{b}”", a=stars[5], b=stars[3])
                elif mode == "species_stars":
                    how = tr("按鸟种移入 {k} 个文件夹，每个文件夹内再分“{a}”和“{b}”；鸟种无法确定的照片保留在原位置",
                             k=c["bases"], a=stars[5], b=stars[3])
                else:
                    how = tr("按鸟种移入 {k} 个文件夹；鸟种无法确定的照片保留在原位置", k=c["bases"])
                rows.append([hl(tr("鸟片"), "ok"), b(f"{c['sorted']:,}"), how])
            if c["back"]:
                rows.append([hl(tr("改为保留"), "info"), b(f"{c['back']:,}"), tr("移回原位置")])
            if x["s5"]:
                rows.append([hl("★★★★★", "warn"), b(f"{x['s5']:,}"), tr("精选，写入 5 星")])
            if x["s3"]:
                rows.append([hl("★★★", "brand"), b(f"{x['s3']:,}"), tr("次片，即其余保留的鸟片，写入 3 星")])
            if x["s0"]:
                rows.append([b(tr("不打星")), b(f"{x['s0']:,}"), tr("待删、非鸟与无法确定的照片；原有星级会被清除")])
            if x["flag"]:
                rows.append([hl(tr("排除旗标"), "danger"), b(f"{x['flag']:,}"), tr("待删照片，在 Lightroom 中显示为“排除”")])
            if x["kw"]:
                rows.append([hl(tr("关键字"), "info"), b(f"{x['kw']:,}"),
                             tr("鸟种写在“{s}”下，结论（精选、次片、废片等）写在“BirdCull”下",
                                s=KEYWORDS.get(self.lang, KEYWORDS["zh"])["species"])])
            if rows:
                add(Table([tr("类别"), tr("照片"), tr("操作")], rows, stretch=[2, 1, 6]))
        if c["stay"]:
            add(Callout(FIF.INFO, "", tr("{n} 张照片已在之前的应用中整理过，将保持现在的位置；如需全部按新方式整理，请先撤销上次应用。",
                                          n=b(f"{c['stay']:,}")), "info"))
        if mode == "none":
            add(Callout(FIF.INFO, "", tr("所有照片都留在原位置。在 Lightroom 中可按“排除”旗标、星级或 BirdCull 关键字筛选；"
                                          "已导入的照片请在 Lightroom 中选择“元数据 > 从文件读取元数据”。"), "info"))
        else:
            add(Callout(FIF.INFO, "", tr("BirdCull {x}：待删照片只会移入“{f}”文件夹，请检查后自行删除。"
                                          "已导入 Lightroom 的照片被移动后，Lightroom 会提示找不到文件。",
                                          x=b(tr("不会删除任何照片")), f=trash), "warn"))
        add(Callout(FIF.HISTORY, "", tr("应用后可随时点击“撤销上次应用”，整批恢复原状。"), "info"))
        self.yesButton.setEnabled(bool(c["photos"]))
        self.preview = c
        self.fit()


class ApplyDoneDialog(FitDialog, MessageBoxBase):
    """Shown when 应用更改 is done: what this run did to the files, and what the folder now holds by species."""

    MAX_ROWS = 30  # species listed one by one (the table scrolls); the rest summed up in one row
    _fit_max = 300  # px of the species table at most, even in a high window
    _fit_width = 640

    def __init__(self, parent, root, before, moved, rated, errs, result):
        super().__init__(parent)
        from qfluentwidgets import IconWidget
        from ..core import overview
        from ..files import special_dirs
        from .ui import Callout, Heading, StatTiles, Table, b, hl, rich, scroll_box, subtle
        n_photos = before["trash"] + before["nonbird"] + before["back"] + before["sorted"]
        nd = before["trash"]
        trash, nonbird = special_dirs(result["params"].get("folder_lang", "zh"))
        o = overview(result)
        self.root = root
        head = QHBoxLayout()
        head.setSpacing(12)
        icon = IconWidget(FIF.COMPLETED)
        icon.setFixedSize(34, 34)
        head.addWidget(icon)
        titles = QVBoxLayout()
        titles.setSpacing(0)
        t = SubtitleLabel(tr("处理完成"))
        titles.addWidget(t)
        titles.addWidget(subtle(CaptionLabel(Path(str(root)).name)))
        head.addLayout(titles, 1)
        self.viewLayout.addLayout(head)
        done = []
        if moved:
            done.append(tr("移动了 {n} 张照片，共 {f} 个文件", n=b(f"{n_photos:,}"), f=b(f"{moved:,}")))
        if rated:
            done.append(tr("为 {n} 个文件写入了 XMP 信息", n=b(f"{rated:,}")))
        self.viewLayout.addWidget(rich(BodyLabel(), tr("本次") + "：" + "；".join(done) + tr("。") if done
                                       else tr("本次没有需要移动的照片。")))
        tiles = StatTiles(cols=4)
        tiles.set([(f"{o['delete']:,}", tr("待删除") + (tr(" · 本次 +{n}", n=nd) if nd and moved else ""), "danger"),
                   (f"{o['keep']:,}", tr("保留"), "ok"),
                   (f"{o['pick']:,}", tr("精选 · 5 星"), "gold"),
                   (f"{o['nonbird']:,}", tr("非鸟"), "warn")])
        self.viewLayout.addWidget(tiles)
        sp = o["species"]
        if sp or o["flock"] != (0, 0) or o["unknown"] != (0, 0):
            self.viewLayout.addWidget(Heading(tr("涉及鸟种 · {n} 种", n=len(sp))))
            rows = [[b(nm), f"{k:,}", hl(f"{d:,}", "danger") if d else "0"] for nm, k, d in sp[:self.MAX_ROWS]]
            rest = sp[self.MAX_ROWS:]
            if rest:
                rows.append([subtle(CaptionLabel(tr("其余 {n} 种", n=len(rest)))), f"{sum(k for _, k, _ in rest):,}",
                             f"{sum(d for _, _, d in rest):,}"])
            for label, (k, d) in ((tr("鸟群 · 不区分鸟种"), o["flock"]), (tr("鸟种无法确定"), o["unknown"])):
                if k or d:
                    rows.append([subtle(CaptionLabel(label)), f"{k:,}", f"{d:,}"])
            table = Table([tr("鸟种"), tr("保留"), tr("待删除")], rows, stretch=[5, 1, 1])
            table.layout().setContentsMargins(0, 0, 10, 0)  # right: room for the scroll bar
            # a long species list scrolls: the dialog's buttons always stay on screen (FitDialog)
            self._fit_scroll = scroll_box(table)
            self.viewLayout.addWidget(self._fit_scroll)
        if errs:
            self.viewLayout.addWidget(Callout(FIF.INFO, tr("{n} 个文件未能处理", n=len(errs)),
                                              "<br>".join(str(e) for e in errs[:3]), "danger"))
        if before.get("mode") == "none":
            self.viewLayout.addWidget(Callout(FIF.INFO, "", tr("所有照片都留在原位置。在 Lightroom 中可按“排除”旗标筛出待删照片；"
                                                               "已导入的照片请选择“元数据 > 从文件读取元数据”。")
                                              + "<br>" + tr("如需恢复，点击“撤销上次应用”即可整批还原。"), "info"))
        else:
            self.viewLayout.addWidget(Callout(FIF.DELETE, "", tr("待删照片已移入“{f}”文件夹，BirdCull {x}；请检查后自行删除。",
                                                                 f=trash, x=b(tr("不会删除任何照片")))
                                              + "<br>" + tr("如需恢复，点击“撤销上次应用”即可整批还原。"), "warn"))
        self.yesButton.setText(tr("完成"))
        self.cancelButton.hide()
        open_btn = PushButton(FIF.FOLDER, tr("打开文件夹"), self.buttonGroup)
        open_btn.clicked.connect(self._open)
        self.buttonLayout.insertWidget(0, open_btn, 1, Qt.AlignVCenter)
        self.fit()

    def _open(self):
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.root)))
        self.accept()


class PickDialog(MessageBoxBase):
    """Confirm tagging the 精选 photos in their file names, with how many it will be."""

    def __init__(self, parent, result):
        super().__init__(parent)
        from ..core import pick_plan
        tag = pick_tag(result)
        from .ui import Callout, b, rich
        self.viewLayout.addWidget(SubtitleLabel(tr("标记精选")))
        self.viewLayout.addWidget(rich(BodyLabel(), tr("将在 {n} 张精选照片的文件名后添加 {tag}。",
                                                        n=b(len(pick_plan(result, tag))), tag=b(tag))))
        self.viewLayout.addWidget(Callout(FIF.INFO, "", tr(
            "精选照片包括每组中最清晰的几张，以金色星标表示，以及按 F 手动标记的照片。<br>"
            "RAW、XMP 等同名文件会一并重命名；文件不会移动，可随时撤销。"), "info"))
        self.yesButton.setText(tr("标为精选"))
        self.cancelButton.setText(tr("取消"))
        self.widget.setMinimumWidth(420)


class SpeciesDialog(MessageBoxBase):
    """Fix the species of every photo the model took for one species, or give it this folder's own name."""

    def __init__(self, parent, sid, count, has_fix):
        super().__init__(parent)
        from ..i18n import LANG
        from ..species import all_species, find_species, name
        self.sid, self.find, self.name, self.undo = sid, find_species, name, False
        from .ui import b, rich
        self.viewLayout.addWidget(SubtitleLabel(tr("更正鸟种：{name}", name=name(sid))))
        self.viewLayout.addWidget(rich(BodyLabel(), tr("该文件夹中识别为此鸟种的照片共 {n} 张。", n=b(count)) + "<br>"
                                       + "• " + tr("输入名录中的鸟种中文名或英文名：这些照片{x}", x=b(tr("改为该鸟种"))) + "<br>"
                                       + "• " + tr("输入其他名称：鸟种不变，{x}", x=b(tr("只修改显示和文件夹名称")))))
        self.edit = LineEdit()
        self.edit.setPlaceholderText(tr("鸟种名"))
        names = [zh for _, zh, _ in all_species()] + [en for _, _, en in all_species()]
        if LANG != "zh":
            names = names[len(names) // 2:] + names[:len(names) // 2]
        comp = QCompleter(list(dict.fromkeys(names)), self.edit)
        comp.setCaseSensitivity(Qt.CaseInsensitive)
        comp.setFilterMode(Qt.MatchContains)
        comp.setMaxVisibleItems(12)
        self.edit.setCompleter(comp)
        self.viewLayout.addWidget(self.edit)
        self.what = CaptionLabel()
        self.viewLayout.addWidget(self.what)
        self.edit.textChanged.connect(self._show_what)
        self.yesButton.setText(tr("确定"))
        self.cancelButton.setText(tr("取消"))
        if has_fix:
            back = PushButton(tr("恢复模型识别"), self.buttonGroup)
            back.clicked.connect(self._back)
            self.buttonLayout.insertWidget(0, back, 1, Qt.AlignVCenter)
        self.widget.setMinimumWidth(460)
        self._show_what()

    def value(self):
        """None: back to the model's answer; an int: that species; a str: this folder's name for it;
        False: nothing to change."""
        if self.undo:
            return None
        t = " ".join(self.edit.text().split())
        if not t or t == self.name(self.sid):
            return False
        sid = self.find(t)
        if sid is None:
            return t
        return int(sid) if sid != self.sid else False

    def _show_what(self, *_):
        v = self.value()
        self.yesButton.setEnabled(v is not False)
        if isinstance(v, str):
            self.what.setText(tr("名录中没有这个名称：鸟种不变，只将显示名称改为“{t}”", t=v))
        elif v is False:
            self.what.setText("")
        else:
            self.what.setText(tr("全部改为：{name}", name=self.name(v)))

    def _back(self):
        self.undo = True
        self.accept()


class PhotoSpeciesDialog(MessageBoxBase):
    """改鸟种 for one photo, the selected photos or a whole group: type a species (Chinese or English name, from
    the list) or click one of the suggestions (the model's other answers for these photos, recently used ones)."""

    def __init__(self, parent, recs, recent=()):
        super().__init__(parent)
        from qfluentwidgets import PillPushButton
        from ..i18n import LANG
        from ..species import all_species, find_species, name
        from .ui import b, rich, subtle
        self.find, self.name, self.undo, self.recs = find_species, name, False, recs
        self.viewLayout.addWidget(SubtitleLabel(tr("更正鸟种")))
        if len(recs) == 1:
            intro = tr("将 {f} 改为下面选择的鸟种。", f=b(recs[0]["path"].rsplit("/", 1)[-1]))
        else:
            intro = tr("将这 {n} 张照片改为同一个鸟种。", n=b(len(recs)))
        self.viewLayout.addWidget(rich(BodyLabel(), intro))
        now = {}
        for r in recs:
            k = r["sp"][0][0] if r.get("sp") else None
            now[k] = now.get(k, 0) + 1
        parts = [(name(k) if k is not None else tr("未识别")) + (tr(" {n} 张", n=c) if len(recs) > 1 else "")
                 for k, c in sorted(now.items(), key=lambda kv: -kv[1])[:4]]
        self.viewLayout.addWidget(subtle(CaptionLabel(tr("当前：{s}", s=" · ".join(parts)))))
        self.edit = LineEdit()
        self.edit.setPlaceholderText(tr("输入鸟种的中文名或英文名"))
        names = [zh for _, zh, _ in all_species()] + [en for _, _, en in all_species()]
        if LANG != "zh":
            names = names[len(names) // 2:] + names[:len(names) // 2]
        comp = QCompleter(list(dict.fromkeys(names)), self.edit)
        comp.setCaseSensitivity(Qt.CaseInsensitive)
        comp.setFilterMode(Qt.MatchContains)
        comp.setMaxVisibleItems(12)
        self.edit.setCompleter(comp)
        self.viewLayout.addWidget(self.edit)
        # suggestions: what the model also considered for these photos, then the species used last
        votes = {}
        for r in recs:
            for sid, pr in (r.get("sp_auto") or r.get("sp") or [])[:3]:
                if pr >= 0.03 and sid not in now:
                    votes[sid] = votes.get(sid, 0.0) + pr
        sugg = [sid for sid, _ in sorted(votes.items(), key=lambda kv: -kv[1])][:4]
        sugg += [sid for sid in recent if sid not in sugg and sid not in now][:6 - len(sugg)]
        if sugg:
            box = QWidget()
            flow = FlowLayout(box, needAni=False)
            flow.setContentsMargins(0, 0, 0, 0)
            flow.setHorizontalSpacing(6)
            flow.setVerticalSpacing(6)
            for sid in sugg:
                btn = PillPushButton(name(sid))
                btn.setCheckable(False)
                btn.clicked.connect(lambda _=False, t=name(sid): self.edit.setText(t))
                flow.addWidget(btn)
            self.viewLayout.addWidget(subtle(CaptionLabel(tr("建议"))))
            self.viewLayout.addWidget(box)
        self.what = CaptionLabel()
        self.viewLayout.addWidget(self.what)
        self.viewLayout.addWidget(subtle(CaptionLabel(tr(
            "改正后照片会按新的鸟种重新分组，保留的照片在应用更改时移入该鸟种的文件夹。"
            "整个鸟种都认错时，可在鸟种筛选旁点击编辑按钮一次改完。"))))
        for w in self.viewLayout.parentWidget().findChildren(CaptionLabel):
            w.setWordWrap(True)
        self.edit.textChanged.connect(self._show_what)
        self.yesButton.setText(tr("确定"))
        self.cancelButton.setText(tr("取消"))
        if any(r.get("sp_mark") is not None for r in recs):
            back = PushButton(tr("恢复模型识别"), self.buttonGroup)
            back.clicked.connect(self._back)
            self.buttonLayout.insertWidget(0, back, 1, Qt.AlignVCenter)
        self.widget.setMinimumWidth(480)
        self.widget.setMaximumWidth(560)
        self._show_what()
        self.edit.setFocus()

    def value(self):
        """A species id, None (back to the model's answer) or False (nothing chosen)."""
        if self.undo:
            return None
        t = " ".join(self.edit.text().split())
        sid = self.find(t) if t else None
        return int(sid) if sid is not None else False

    def _show_what(self, *_):
        v = self.value()
        self.yesButton.setEnabled(v is not False)
        t = self.edit.text().strip()
        if v is False:
            self.what.setText(tr("名录中没有这个鸟种，请从下拉列表中选择") if t else "")
        else:
            self.what.setText(tr("改为：{name}", name=self.name(v)))

    def _back(self):
        self.undo = True
        self.accept()


class ReviewPage(QWidget):
    status = Signal(str)
    shown = Signal(object, object)  # (folder, result) whenever a result is shown: for 最近打开

    def __init__(self, parent=None):
        super().__init__(parent)
        from qfluentwidgets import DropDownPushButton, TransparentPushButton
        from .detail import DetailPanel, EdgeHandle
        from .info import font
        self.setObjectName("review")
        self.root = self.cache = self.result = None
        self.by_id = {}
        self.cur, self._last_mouse, self._fallback_ids = None, None, []
        self.compare_id = None  # C / Ctrl+click: the first photo picked for a comparison (its id)
        self.sel, self.sel_ids, self.sel_anchor = [], set(), None  # Shift+click / Shift+arrows: selected ids
        self._recent_species = []  # species chosen with 改鸟种 this session, offered first next time
        self._after_regroup = None  # called once the next regroup is shown
        self._species_dirty = False  # species changed in the big view: regroup when it closes
        self.cards, self.pending, self.display, self.workers = [], [], [], []
        self.setFocusPolicy(Qt.StrongFocus)

        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        left = QWidget()
        lay = QVBoxLayout(left)
        lay.setContentsMargins(24, 16, 16, 0)
        lay.setSpacing(10)
        outer.addWidget(left, 1)
        self.handle = EdgeHandle(self)
        outer.addWidget(self.handle)
        self.panel = DetailPanel(self)
        outer.addWidget(self.panel)
        self._panel_pref = None  # None: shown when the window is wide enough; True / False: the user's choice
        self.handle.clicked.connect(self.toggle_panel)

        # row 1: folder, one-line summary, notes; undo / more / apply on the right
        head = QHBoxLayout()
        head.setSpacing(8)
        self.title = SubtitleLabel(tr("还没有分析结果"))
        self.title.setFont(font(20, bold=True))
        from .ui import BadgeRow, subtle
        self.summary = subtle(CaptionLabel(tr("请在“开始”页选择文件夹并开始分析。")))
        self.summary.setWordWrap(True)  # a long line must never widen the window
        self.counts = BadgeRow()  # what is in the folder, as label + number badges
        self.counts.hide()
        self.notes = BadgeRow()   # what needs attention, as coloured pills (a click opens the matching filter)
        self.notes.hide()
        head.addWidget(self.title)
        head.addStretch(1)
        self.undo_btn = TransparentPushButton(FIF.RETURN, tr("撤销上次应用"))
        self.more_btn = DropDownPushButton(FIF.MORE, tr("更多"))
        more = RoundMenu(parent=self)
        self.pick_act = Action(FIF.HEART, tr("精选…"), self)
        self.unpick_act = Action(FIF.CANCEL, tr("撤销精选"), self)
        for act in (self.pick_act, self.unpick_act):
            more.addAction(act)
        self.more_btn.setMenu(more)
        self.apply_btn = PrimaryPushButton(FIF.MOVE, tr("应用更改"))
        for b in (self.undo_btn, self.more_btn, self.apply_btn):
            head.addWidget(b)
        lay.addLayout(head)
        # right under 应用更改: what it does to the files (moves only; deleting is the user's own step)
        from qfluentwidgets import IconWidget
        safe = QHBoxLayout()
        safe.setSpacing(6)
        safe.addStretch(1)
        self.safe_icon = IconWidget(FIF.INFO)
        self.safe_icon.setFixedSize(14, 14)
        self.safe_note = subtle(CaptionLabel())
        safe.addWidget(self.safe_icon)
        safe.addWidget(self.safe_note)
        lay.addLayout(safe)
        self.safe_icon.hide()
        self.safe_note.hide()
        texts = QVBoxLayout()
        texts.setSpacing(8)
        texts.addWidget(self.summary)
        texts.addWidget(self.counts)
        texts.addWidget(self.notes)
        lay.addLayout(texts)

        # row 2: how to cull, region, species filter; what 应用更改 does on the right
        ctl_box = QWidget()
        ctl = FlowLayout(ctl_box, needAni=False)  # wraps onto a second line in a narrow window / in English
        ctl.setContentsMargins(0, 0, 0, 0)
        ctl.setHorizontalSpacing(10)
        ctl.setVerticalSpacing(8)
        self.mode = SegmentedWidget()
        self.mode.addItem("failures", tr("只删废片"))
        self.mode.addItem("top", tr("按比例保留"))
        ctl.addWidget(self.mode)
        self.keep_label = CaptionLabel(tr("每组保留"))
        self.keep_label.setFixedHeight(32)
        from qfluentwidgets import SpinBox
        self.keep = SpinBox()  # typed or stepped; 5 % steps with the arrows
        self.keep.setRange(5, 95)
        self.keep.setSingleStep(5)
        self.keep.setSuffix("%")
        self.keep.setFixedWidth(130)
        self.keep.setKeyboardTracking(False)  # regroup once the number is typed, not per keystroke
        ctl.addWidget(self.keep_label)
        ctl.addWidget(self.keep)
        self.region = region_combo()
        self.region.setToolTip(tr("拍摄地区：只在这里有记录的鸟里认鸟种"))
        self.region.setFixedWidth(160)
        ctl.addWidget(self.region)
        species_lab = CaptionLabel(tr("鸟种"))
        species_lab.setFixedHeight(32)
        ctl.addWidget(species_lab)
        self.species_filter = ComboBox()
        self.species_filter.setFixedWidth(170)
        self.species_filter.setMaxVisibleItems(18)
        ctl.addWidget(self.species_filter)
        from qfluentwidgets import TransparentToolButton
        self.species_btn = TransparentToolButton(FIF.EDIT)
        self.species_btn.setToolTip(tr("更正鸟种：将该文件夹中识别为此鸟种的照片改为另一鸟种，或修改显示名称"))
        ctl.addWidget(self.species_btn)
        self.only = CheckBox(tr("只看有删的组"))
        self.only.setChecked(True)
        self.only.setFixedHeight(32)  # level with the combo boxes in the wrapping row
        ctl.addWidget(self.only)
        # what 应用更改 does besides deciding: chosen in its dialog (ApplyDialog), kept here as the settings' source
        self.stars = CheckBox(tr("写入 XMP 信息"), self)  # the XMP information for Lightroom (ratings.py)
        self.stars.hide()
        self.folder_mode = "species"  # how 应用更改 sorts the files (core.FOLDER_MODES)
        self.only.setMinimumWidth(self.only.sizeHint().width())  # never cut the (longer English) text off
        lay.addWidget(ctl_box)
        from .ui import Callout
        self.selbar = Callout(FIF.CHECKBOX, "", "", "info")  # what the keys do to the selected photos
        self.selbar.hide()
        lay.addWidget(self.selbar)
        # kept for callers / tests that look for it; the keys are listed in the detail panel
        self.hint = CaptionLabel(tr("方向键选 · 空格大图 · 回车留 · X 删 · N 不是鸟 · C 对比 · Tab 换组 · 右键改分组"))
        self.hint.hide()
        # keys belong to the photo grid: controls never keep the keyboard focus
        # (an arrow key on a focused slider would silently regroup the folder)
        for w in self._controls():
            w.setFocusPolicy(Qt.NoFocus)
        self.keep.setFocusPolicy(Qt.ClickFocus)
        self.keep.editingFinished.connect(self.setFocus)

        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet("background: rgba(128,128,128,40); border: none")
        lay.addWidget(line)
        self.scroll = ScrollArea()
        self.scroll.setFocusPolicy(Qt.NoFocus)
        self.scroll.setWidgetResizable(True)
        self.scroll.setStyleSheet("QScrollArea{background: transparent; border: none}")
        self.inner = QWidget()
        self.inner.setStyleSheet("background: transparent")
        self.list = QVBoxLayout(self.inner)
        self.list.setContentsMargins(0, 4, 8, 12)
        self.list.setSpacing(12)
        self.list.addStretch(1)
        self.scroll.setWidget(self.inner)
        lay.addWidget(self.scroll, 1)

        self._regroup_timer = QTimer(self, singleShot=True, interval=350, timeout=self.regroup)
        self.mode.currentItemChanged.connect(lambda _: (self._sync_controls(), self._regroup_timer.start()))
        self.keep.valueChanged.connect(lambda _: (self._sync_controls(), self._regroup_timer.start()))
        self.region.currentIndexChanged.connect(lambda _: self._regroup_timer.start())
        self.only.stateChanged.connect(lambda _: self.render())
        self.species_filter.currentIndexChanged.connect(lambda _: (self._sync_species_btn(), self.render()))
        self.species_btn.clicked.connect(self.fix_species)
        self.scroll.verticalScrollBar().valueChanged.connect(self._maybe_more)
        self.apply_btn.clicked.connect(self.apply_moves)
        self.undo_btn.clicked.connect(self.undo_moves)
        self.pick_act.triggered.connect(lambda _=False: self.pick())
        self.unpick_act.triggered.connect(lambda _=False: self.unpick())
        self._set_enabled(False)

    # ---------- data ----------
    def _controls(self):
        return (self.mode, self.keep, self.only, self.region, self.species_filter, self.species_btn,
                self.stars, self.apply_btn, self.undo_btn, self.more_btn)

    def _set_enabled(self, on):
        for w in self._controls():
            w.setEnabled(on)
        self._sync_species_btn()

    def _chosen_species(self):
        """The species picked in the 鸟种 filter (an id), or None for 全部 / 可能不是鸟 / 鸟种不确定."""
        d = self.species_filter.currentData()
        return None if d is None or isinstance(d, str) else int(d)

    def _sync_species_btn(self):
        self.species_btn.setEnabled(self.root is not None and self._chosen_species() is not None)

    def fix_species(self, sid=None):
        """改鸟种… next to the species filter (or "every photo taken for X" on a photo's menu): a fix for every
        photo of the chosen species in this folder, then decide again."""
        sid = self._chosen_species() if sid is None else sid
        if sid is None:
            return
        from ..core import SPECIES_EDITS, _load_json, edit_species
        from ..species import code_of
        edits, x = _load_json(self.cache / SPECIES_EDITS, {}), code_of(sid)
        has_fix = x in edits or any(v.get("to") == x for v in edits.values())
        n = sum(len(g["members"]) for g in self.result["groups"] if g.get("kind") == "bird" and g.get("species") == sid)
        dlg = SpeciesDialog(self.window(), sid, n, has_fix)
        if not dlg.exec():
            return
        new = dlg.value()
        if new is False:
            return
        edit_species(self.cache, sid, new)
        self._want_species = new if isinstance(new, int) else sid
        self.regroup()

    def _sync_controls(self):
        top = self.mode.currentRouteKey() == "top"
        self.keep.setVisible(top)
        self.keep_label.setVisible(top)


    def params(self):
        return {"cull_mode": self.mode.currentRouteKey(), "keep_ratio": self.keep.value() / 100,
                "region": self.region.currentData(), "folders": self.folder_mode,
                "ratings": self.stars.isChecked()}

    def load(self, root: Path, result):
        from ..core import cache_dir
        self.root, self.cache = root, cache_dir(root)
        self.compare_id = None
        self._set_enabled(True)
        self._show_params(result["params"])
        self.set_result(result)

    def _show_params(self, p):
        from ..core import folder_mode
        for w in (self.mode, self.keep, self.region, self.stars):
            w.blockSignals(True)
        self.mode.setCurrentItem(p.get("cull_mode", "failures"))
        self.keep.setValue(int(round(p.get("keep_ratio", 0.2) * 100)))
        set_region(self.region, p.get("region", "auto"))
        self.folder_mode = folder_mode(p)
        self.stars.setChecked(bool(p.get("ratings", True)))
        for w in (self.mode, self.keep, self.region, self.stars):
            w.blockSignals(False)
        self._sync_controls()

    def set_result(self, result):
        self.result = result
        self.by_id = {r["id"]: r for r in result["records"]}
        self.title.setText(Path(result["root"]).name)
        self._fill_species_filter()
        self.update_summary()
        self.render()
        self.setFocus()
        self.shown.emit(self.root, result)

    def _fill_species_filter(self):
        from ..species import name
        keep = getattr(self, "_want_species", None)
        keep = self.species_filter.currentData() if keep is None else keep
        self._want_species = None
        n, flock = {}, 0
        for g in self.result["groups"]:
            if g.get("flock"):
                flock += len(g["members"])
            elif g.get("kind") == "bird":
                n[g.get("species")] = n.get(g.get("species"), 0) + len(g["members"])
        self.species_filter.blockSignals(True)
        self.species_filter.clear()
        self.species_filter.addItem(tr("全部"), userData="all")
        nb = sum(1 for r in self.result["records"] if r.get("maybe_nonbird"))
        if nb:
            self.species_filter.addItem("⚠ " + tr("可能不是鸟 · {n} 张", n=nb), userData=NB_FILTER)
        if flock:
            self.species_filter.addItem(tr("鸟群 · {n} 张", n=flock), userData=FLOCK_FILTER)
        for sid, c in sorted(n.items(), key=lambda kv: -kv[1]):
            self.species_filter.addItem(tr("{name} · {n} 张", name=name(sid), n=c),
                                        userData=sid if sid is not None else "none")
        i = self.species_filter.findData(keep) if keep is not None else -1
        self.species_filter.setCurrentIndex(max(i, 0))
        self.species_filter.blockSignals(False)
        self._sync_species_btn()

    def update_summary(self):
        from ..species import region_label
        from ..core import counts, is_pick
        p = self.result["params"]
        recs = self.result["records"]
        c = counts(self.result)
        bird_groups = sum(1 for g in self.result["groups"] if g.get("kind") == "bird")
        def count(label, n, level=None, tip=""):
            return {"kind": "count", "label": label, "num": n if isinstance(n, str) else f"{n:,}", "level": level,
                    "tip": tip}
        items = [count(tr("照片"), len(recs)), count(tr("鸟片分组"), bird_groups),
                 count(tr("保留"), c["keep"], "ok"), count(tr("待删除"), c["delete"], "danger"),
                 count(tr("精选"), sum(1 for r in recs if is_pick(r)), "gold",
                       tr("每组中最清晰的几张，以及按 F 手动标记的照片；应用更改时写入 5 星"))]
        if c["subj_keep"] + c["subj_delete"]:
            items.append(count(tr("人物与动物"), c["subj_keep"] + c["subj_delete"], "info"))
        if c["frame_keep"] + c["frame_delete"]:
            items.append(count(tr("无主体与无法确定"), c["frame_keep"] + c["frame_delete"], "neutral",
                               tr("按画面清晰度分组比较；保留的无主体画面移入非鸟文件夹，无法确定的保留在原位置")))
        if c["unsure"]:
            items.append(count(tr("无法确定"), c["unsure"], "neutral", tr("不参与评分，保留在原位置")))
        region = p.get("region_used") or ""
        items.append(count(tr("拍摄地区"), region_label(region) if region else tr("不限地区")))
        from ..files import special_dirs
        trash = special_dirs(p.get("folder_lang", "zh"))[0]
        if p.get("folders") == "none":
            self.safe_note.setText(tr("应用更改不会移动或删除任何照片，只写入 XMP 信息。"))
        else:
            self.safe_note.setText(tr("应用更改只会将待删照片移入“{f}”文件夹，不会删除任何照片；请检查后自行删除。", f=trash))
        self.safe_note.show()
        self.safe_icon.show()
        self.summary.hide()
        self.counts.set(items)
        self.counts.show()

        def note(text, level, tip="", action=None):
            return {"kind": "note", "text": text, "level": level, "tip": tip, "action": action}

        def show_filter(key):
            i = self.species_filter.findData(key)
            if i >= 0:
                self.species_filter.setCurrentIndex(i)
        notes = []
        moved = sum(1 for r in recs if r.get("moved"))
        if moved:
            notes.append(note(tr("已移动 {n} 张", n=f"{moved:,}"), "neutral",
                              tr("已移动的照片仍可调整，调整后点击“应用更改”生效")))
        if not any(r.get("bt") for r in recs if r.get("status") == "bird"):
            notes.append(note(tr("尚未识别鸟种"), "warn", tr("请在“开始”页对该文件夹点击“开始分析”补充")))
        elif p.get("region") == "auto" and not p.get("region_used"):
            notes.append(note(tr("照片没有 GPS 信息"), "warn",
                              tr("当前在全世界的鸟类中识别鸟种；请在“地区”中选择拍摄地")))
        nb = sum(1 for r in recs if r.get("maybe_nonbird"))
        if nb:
            notes.append(note("⚠ " + tr("{n} 张可能不是鸟", n=f"{nb:,}"), "warn",
                              tr("点击只看这些照片；确认不是鸟时按 N"), lambda: show_filter(NB_FILTER)))
        marked = sum(1 for r in recs if r.get("nb_mark") == "nonbird")
        if marked:
            notes.append(note(tr("{n} 张已标为不是鸟", n=f"{marked:,}"), "neutral",
                              tr("与动物照片一起分组；按 N 或右键可改回")))
        flock = sum(len(g["members"]) for g in self.result["groups"] if g.get("flock"))
        if flock:
            notes.append(note(tr("鸟群 {n} 张", n=f"{flock:,}"), "info",
                              tr("画面中有多只鸟，按画面和拍摄时间分组，不区分鸟种；点击只看这些照片"),
                              lambda: show_filter(FLOCK_FILTER)))
        self.notes.set(notes)
        self.notes.setVisible(bool(notes))
        # photos to move, and XMP information still to write (what a photo should carry changed since BirdCull wrote it)
        from ..core import apply_preview
        self._plan = apply_preview(self.result, self.cache)
        n = self._plan["photos"]
        self.apply_n = n  # for 最近打开 (its status column)
        self.apply_btn.setText(tr("应用更改 · {n} 张", n=f"{n:,}") if n else tr("没有待应用的更改"))
        # the dialog lets another folder mode be chosen: it opens whenever there is something to decide
        self.apply_btn.setEnabled(True)

    def regroup(self):
        """Settings changed: decide again in the background (a new region also regroups by species).

        One at a time (they all write results.json): a change made meanwhile (N pressed again) runs
        one more regroup afterwards, which then shows the result."""
        if not self.root:
            return
        if getattr(self, "_regrouping", False):
            self._regroup_again = True
            return
        from ..core import regroup
        self._regrouping, self._regroup_again = True, False

        def then(res):
            self._regrouping = False
            if self._regroup_again:
                self.regroup()
            else:
                self.set_result(res)
                after, self._after_regroup = self._after_regroup, None
                if after:
                    after()

        def failed():
            self._regrouping = False
        self._run(regroup, self.root, self.cache, self.params(), then=then, failed=failed)

    # ---------- groups ----------
    def group_parts(self, recs):
        """(name, counts) for a group card's heading: '红喉姬鹟', '13 张 · 留 8 · 删 5 · 精选 1'."""
        from ..core import is_pick
        n = len(recs)
        if not recs or recs[0].get("group") is None:  # 没有主体的画面 / 拿不准
            what = "没有主体的画面" if recs and recs[0].get("status") in ("not_bird", "other_subject") else "无法确定"
            return tr(what), tr("{n} 张", n=n)
        nd = sum(1 for r in recs if r.get("decision") == "delete")
        np_ = sum(1 for r in recs if is_pick(r))
        if recs[0].get("status") == "bird":
            from ..species import name
            g = recs[0]["group"]
            grp = self.result["groups"][g] if g < len(self.result["groups"]) else {}
            if grp.get("flock"):
                title = tr("鸟群 · 不区分鸟种")
            elif any(r.get("sp") for r in recs):
                title = name(grp.get("species"))
            else:
                title = tr("鸟种不确定")
        else:
            title = self._other_kind(recs[0])
        counts = tr("{n} 张 · 留 {k} · 删 {d}", n=n, k=n - nd, d=nd)
        if np_:
            counts += tr(" · 精选 {p}", p=np_)
        return title, counts

    def group_title(self, recs, nd):
        n = len(recs)
        g = recs[0].get("group")
        if g is None:  # 没有主体的画面 / 拿不准: not grouped (the card's heading is replaced by its count)
            return tr("{n} 张", n=n)
        if recs[0].get("status") == "bird":
            from ..species import name
            grp = self.result["groups"][g] if g < len(self.result["groups"]) else {}
            if grp.get("flock"):
                kind = " · " + tr("鸟群 · 不区分鸟种")
            else:
                kind = f" · {name(grp.get('species'))}" if any(r.get("sp") for r in recs) else ""
        else:
            kind = " · " + self._other_kind(recs[0])
        return tr("第 {g} 组{kind} · {n} 张 · 留 {k} · 删 {d}", g=g + 1, kind=kind, n=n, k=n - nd, d=nd)

    @staticmethod
    def _other_kind(r):
        """Heading of a group that is not birds: people / animals by the subject, frames by the picture."""
        from ..grouping import FRAME_KINDS, kind
        k = kind(r)
        if k == "无主体":
            return tr("无主体画面 · 按画面清晰度比较")
        if k == "无法确定":
            return tr("无法确定 · 按画面清晰度比较，其中可能有未识别的鸟")
        return subject_label(r.get("subject")) + " · " + tr("仅比较主体清晰度")

    # ---------- manual grouping ----------
    def group_menu(self, tile, pos):
        """Right-click on a photo: is it a bird; take it out of its group, or merge its group with a neighbour."""
        r = tile.rec
        cmp = self._compare_acts(r)
        if r.get("group") is None:  # 无主体画面 / 无法确定: only the comparison
            return self._exec_menu(cmp, set(), pos)
        gi = next((i for i, c in enumerate(self.cards) if tile in c.tiles), None)
        acts = []
        if len(self.sel) > 1 and r["id"] in self.sel_ids:  # the menu acts on the selection
            return self._exec_menu(*self._selection_acts(), pos)
        if self.sel:
            self.clear_sel()
        if r.get("status") == "bird":
            acts += self._species_acts(r, tile.recs)
            sp_n = len(acts)
            acts.append((tr("不是鸟"), lambda: self.mark_nonbird([r["id"]], "nonbird"), "N"))
            if r.get("maybe_nonbird"):
                acts.append((tr("是鸟，不再提示"), lambda: self.mark_nonbird([r["id"]], "bird")))
            others = [m["id"] for m in tile.recs if m.get("status") == "bird"]
            if len(others) > 1:
                acts.append((tr("整组 {n} 张都不是鸟", n=len(others)), lambda: self.mark_nonbird(others, "nonbird")))
            # flock frames (several birds) are grouped apart from the species groups; the user can move them
            fl = "single" if r.get("flock") else "flock"
            flock_acts = [(tr("不是鸟群，按鸟种分组") if r.get("flock") else tr("算作鸟群，不区分鸟种"),
                           lambda: self.mark_flock([r["id"]], fl))]
            if len(others) > 1:
                flock_acts.append((tr("整组 {n} 张都不是鸟群", n=len(others)) if r.get("flock")
                                   else tr("整组 {n} 张算作鸟群", n=len(others)),
                                   lambda: self.mark_flock(others, fl)))
        elif r.get("nb_mark") == "nonbird" or auto_nonbird(r):
            acts.append((tr("改回鸟"), lambda: self.mark_nonbird([r["id"]], "bird"), "N"))
            marked = [m["id"] for m in tile.recs if m.get("nb_mark") == "nonbird" or auto_nonbird(m)]
            if len(marked) > 1:
                acts.append((tr("整组 {n} 张改回鸟", n=len(marked)), lambda: self.mark_nonbird(marked, "bird")))
        breaks = {len(acts)}
        if r.get("status") == "bird":
            breaks.add(sp_n)
            acts += flock_acts
            breaks.add(len(acts))
        if len(tile.recs) > 1:
            acts.append((tr("将此照片单独成组"), lambda: self.edit_groups(["own", r["id"]])))
        for label, d in ((tr("与上一组合并"), -1), (tr("与下一组合并"), 1)):
            j = gi + d if gi is not None else -1
            if 0 <= j < len(self.display):
                other = self.display[j][1]
                if (other and other[0].get("group") is not None and other[0].get("status") == r.get("status")
                        and bool(other[0].get("flock")) == bool(r.get("flock"))):
                    acts.append((label, lambda o=other[0]["id"]: self.edit_groups(["join", r["id"], o])))
        from ..core import _load_json
        if _load_json(self.cache / "group_edits.json", []):
            acts.append((tr("撤销所有手动分组"), lambda: self.edit_groups(None)))
        self._exec_menu(cmp + acts, {b + len(cmp) for b in breaks} | {len(cmp)}, pos)

    def _species_acts(self, r, group):
        """Right-click entries to set the species: this photo, its whole group, back to the model, every photo
        the model took for the group's species."""
        acts = [(tr("改鸟种…"), lambda: self.species_key([r]), "E")]
        birds = [m for m in group if m.get("status") == "bird"]
        if len(birds) > 1:
            acts.append((tr("整组 {n} 张改鸟种…", n=len(birds)), lambda: self.species_key(birds)))
        marked = [m["id"] for m in birds if m.get("sp_mark") is not None]
        if r.get("sp_mark") is not None:
            acts.append((tr("恢复模型识别的鸟种"), lambda: self.set_species([r["id"]], None)))
        elif len(marked) > 1:
            acts.append((tr("整组恢复模型识别的鸟种"), lambda: self.set_species(marked, None)))
        g = self.result["groups"][r["group"]] if r.get("group") is not None and r["group"] < len(self.result["groups"]) else {}
        if g.get("species") is not None and not g.get("flock"):
            from ..species import name
            acts.append((tr("文件夹内所有识别为“{name}”的照片改为…", name=name(g["species"])),
                         lambda sid=g["species"]: self.fix_species(sid)))
        return acts

    def _selection_acts(self):
        """Right-click on a selected photo: what to do with all of them; (entries, separator places)."""
        recs = self.sel_recs()
        n = len(recs)
        birds = [m for m in recs if m.get("status") == "bird"]
        acts = [(tr("选中的 {n} 张改鸟种…", n=len(birds)) if len(birds) != n else tr("{n} 张改鸟种…", n=n),
                 lambda: self.species_key(birds), "E")] if birds else []
        first = len(acts)
        acts += [(tr("{n} 张都保留", n=n), lambda: self.decide_sel("keep"), "Enter"),
                 (tr("{n} 张都删除", n=n), lambda: self.decide_sel("delete"), "X")]
        if birds:
            acts.append((tr("{n} 张都不是鸟", n=len(birds)), lambda: self.mark_nonbird([m["id"] for m in birds], "nonbird"), "N"))
        acts.append((tr("取消选择"), self.clear_sel, "Esc"))
        return acts, {first, len(acts) - 1}

    # ---------- selection (Shift+click, Shift+arrows) ----------
    def sel_recs(self):
        return [self.by_id[i] for i in self.sel if i in self.by_id]

    def set_sel(self, ids, anchor=None):
        old = self.sel_ids
        self.sel = list(dict.fromkeys(ids))
        self.sel_ids = set(self.sel)
        if anchor is not None:
            self.sel_anchor = anchor
        if not self.sel:
            self.sel_anchor = None
        for t in self.all_tiles():
            if (t.rec["id"] in old) != (t.rec["id"] in self.sel_ids):
                t.update()
        self._sync_selbar()

    def clear_sel(self):
        if self.sel:
            self.set_sel([])

    def _range_to(self, tile):
        """Select from the anchor (the first photo of the selection) to tile, in the order shown."""
        tiles = self.all_tiles()
        ids = [t.rec["id"] for t in tiles]
        if self.sel_anchor not in ids or tile not in tiles:
            return self.set_sel([tile.rec["id"]], tile.rec["id"])
        a, b = ids.index(self.sel_anchor), tiles.index(tile)
        self.set_sel(ids[min(a, b):max(a, b) + 1])

    def shift_click(self, tile):
        if not self.sel:
            self.set_sel([tile.rec["id"]], tile.rec["id"])
        else:
            self._range_to(tile)

    def toggle_sel(self, tile):
        i = tile.rec["id"]
        self.set_sel([x for x in self.sel if x != i] if i in self.sel_ids else self.sel + [i],
                     self.sel_anchor or i)

    def _sync_selbar(self):
        n = len(self.sel)
        self.selbar.setVisible(n > 0)
        if n:
            self.selbar.set(body=tr("已选择 {n} 张：回车 保留 · X 删除 · E 改鸟种 · N 不是鸟 · Esc 取消选择。"
                                    "Shift+单击 或 Shift+方向键 选择一段，{mod}+Shift+单击 增减单张。", n=n, mod=MOD_KEY))

    def decide_sel(self, d):
        """Enter / X on a selection: keep / delete every selected photo that is decided, then end the selection."""
        recs = [m for m in self.sel_recs() if m.get("decision") in ("keep", "delete")]
        self.toggle_many(recs, d)
        self.clear_sel()

    # ---------- species by hand ----------
    def species_key(self, recs=None, parent=None, defer=False):
        """E (also right-click, the panel's button, E in the big view): set the species of the selected photos,
        or of the photo under the cursor, or of recs. True when something was changed."""
        if recs is None:
            recs = self.sel_recs() if self.sel else ([self.cur.rec] if self.cur is not None else [])
        birds = [m for m in recs if m.get("status") == "bird"]
        if not birds:
            if recs:
                self.info(tr("无法更正鸟种"), tr("只有鸟类照片可以更正鸟种；人物、动物和无法确定的照片请先按 N 改回鸟"), False)
            return False
        dlg = PhotoSpeciesDialog(parent or self.window(), birds, self._recent_species)
        if not dlg.exec():
            return False
        v = dlg.value()
        if v is False:
            return False
        self.set_species([m["id"] for m in birds], v, defer=defer, recs=birds)
        return True

    def set_species(self, ids, sid, defer=False, recs=None):
        """Save the species of these photos (None: the model's answer again), then group again. defer (the big
        view is open): shown on the photos at once, grouped again when the big view closes."""
        from ..core import mark_species
        mark_species(self.cache, ids, sid)
        if sid is not None:
            self._recent_species = [sid] + [x for x in self._recent_species if x != sid][:7]
        if defer:
            for m in recs or [self.by_id[i] for i in ids if i in self.by_id]:
                if sid is None:
                    if "sp_auto" in m:
                        m["sp"] = m.pop("sp_auto")
                    m.pop("sp_mark", None)
                    m.pop("sp_from", None)
                    continue
                first = m.get("sp_from", m["sp"][0][0] if m.get("sp") else None)
                m.setdefault("sp_auto", m.get("sp"))
                m["sp"], m["sp_mark"] = [[sid, 1.0]], sid
                if first is not None and first != sid:
                    m["sp_from"] = first
                else:
                    m.pop("sp_from", None)
            self._species_dirty = True
            return
        self.clear_sel()
        sf = self.species_filter.currentData()
        if sid is not None and isinstance(sf, int) and sf != sid:  # a species filter follows the photos
            self._want_species = sid
        tiles = self.all_tiles()
        if self.cur in tiles:
            self._fallback_ids = [t.rec["id"] for t in tiles[tiles.index(self.cur) + 1:] if t.rec["id"] not in ids]
        self._after_regroup = lambda: self._species_done(ids, sid)
        self.regroup()

    def _species_done(self, ids, sid):
        from ..species import name
        shown = {t.rec["id"] for t in self.all_tiles()} | {r["id"] for _, ms in self.pending for r in ms}
        hidden = sum(1 for i in ids if i not in shown)
        msg = tr("{n} 张照片已改为“{name}”", n=len(ids), name=name(sid)) if sid is not None \
            else tr("{n} 张照片已恢复模型识别的鸟种", n=len(ids))
        if hidden:
            msg += tr("；其中 {k} 张不在当前视图中，取消勾选“只看有删的组”或切换鸟种筛选即可看到", k=hidden) \
                if self.only.isChecked() else tr("；其中 {k} 张不在当前视图中", k=hidden)
        self.info(tr("已更正鸟种"), msg)

    def _compare_acts(self, r):
        """Right-click entries for comparing two photos (what C does on this photo)."""
        first = self.by_id.get(self.compare_id) if self.compare_id else None
        if first is None:
            return [(tr("选为对比照片"), lambda: self.compare_key(r), "C")]
        if first["id"] == r["id"]:
            return [(tr("取消对比选择"), lambda: self.compare_key(r), "C")]
        return [(tr("与 {name} 对比", name=first["path"].rsplit("/", 1)[-1]), lambda: self.compare_key(r), "C"),
                (tr("取消对比选择"), lambda: self._set_compare(None))]

    def _exec_menu(self, acts, breaks, pos):
        """A right-click menu of (label, function[, key shown on the right]); a separator before each break."""
        menu = RoundMenu(parent=self)
        for k, (label, fn, *key) in enumerate(acts):
            if k in breaks and k and k < len(acts):
                menu.addSeparator()
            a = Action(label, self)
            if key:  # shown right-aligned in the menu (the page handles the key itself)
                from PySide6.QtGui import QKeySequence
                a.setShortcut(QKeySequence(key[0]))
                a.setShortcutContext(Qt.WidgetShortcut)
            a.triggered.connect(lambda _=False, f=fn: f())
            menu.addAction(a)
        if acts:
            menu.exec(pos)

    def mark_nonbird(self, ids, value):
        """The user's answer to "is this a bird": saved, then decided again (the photo moves between
        the bird and animal groups); the cursor goes on to the next photo if this one leaves the view."""
        from ..core import mark_nonbird
        mark_nonbird(self.cache, ids, value)
        tiles = self.all_tiles()
        if self.cur in tiles:  # its whole group may leave a filtered view too: try every later photo
            self._fallback_ids = [t.rec["id"] for t in tiles[tiles.index(self.cur) + 1:] if t.rec["id"] not in ids]
        self.regroup()

    def mark_flock(self, ids, value):
        """The user's answer to "is this a flock frame": saved, then decided again (the photos move between
        the flock groups and the species groups)."""
        from ..core import mark_flock
        mark_flock(self.cache, ids, value)
        tiles = self.all_tiles()
        if self.cur in tiles:  # under the 鸟群 filter the photos leave the view
            self._fallback_ids = [t.rec["id"] for t in tiles[tiles.index(self.cur) + 1:] if t.rec["id"] not in ids]
        self.regroup()

    def edit_groups(self, edit):
        from ..core import _load_json, _save_json
        edits = _load_json(self.cache / "group_edits.json", []) if edit is not None else []
        if edit is not None:
            edits.append(edit)
        _save_json(self.cache / "group_edits.json", edits)
        self.regroup()

    def display_short(self, gi):
        """Short name of the gi-th shown group for the big view's top bar: '红喉姬鹟组'."""
        name, _ = self.group_parts(self.display[gi][1])
        return tr("{name}组", name=name) if self.display[gi][1] and self.display[gi][1][0].get("group") is not None else name

    def display_title(self, gi):
        """Heading of the gi-th shown group (also what the viewer says when it steps into it)."""
        title, ms = self.display[gi]
        if ms and ms[0].get("decision") == "skip":
            what = "无主体画面" if ms[0].get("status") in ("not_bird", "other_subject") else "无法确定"
            return tr("{what} · {n} 张", what=tr(what), n=len(ms))
        return self.group_title(ms, sum(1 for r in ms if r.get("decision") == "delete"))

    def render(self):
        keep_id = self.cur.rec["id"] if self.cur is not None else None
        for c in self.cards:
            c.setParent(None)
            c.deleteLater()
        self.cards, self.cur = [], None
        if not self.result:
            return
        only = self.only.isChecked()
        sf = self.species_filter.currentData()
        groups = []
        for g in self.result["groups"]:
            ms = sorted((self.by_id[m] for m in g["members"]), key=lambda r: r.get("rank", 0))
            if sf == NB_FILTER:  # every group with a flagged photo, deletes or not
                if not any(r.get("maybe_nonbird") for r in ms):
                    continue
            elif sf == FLOCK_FILTER:
                if not g.get("flock"):
                    continue
                if only and not any(r.get("decision") == "delete" for r in ms):
                    continue
            elif sf not in (None, "all") and (g.get("kind") != "bird" or g.get("flock")
                                              or g.get("species") != (None if sf == "none" else sf)):
                continue
            # moved photos count: after 应用更改 the groups and their decisions stay visible
            elif only and not any(r.get("decision") == "delete" for r in ms):
                continue
            a, b = time.localtime(g["start"]), time.localtime(g.get("end", g["start"]))
            span = time.strftime("%m-%d %H:%M:%S", a) + (
                "–" + time.strftime("%H:%M:%S", b) if time.strftime("%H:%M:%S", b) != time.strftime("%H:%M:%S", a) else "")
            groups.append((tr("第 {g} 组", g=g["id"] + 1) + " · " + span, ms))
        skipped = [r for r in self.result["records"] if r.get("decision") == "skip" and sf not in (NB_FILTER, FLOCK_FILTER)]
        nonbird = sorted((r for r in skipped if r.get("status") in ("not_bird", "other_subject")), key=lambda r: r["time"])
        unsure = sorted((r for r in skipped if r.get("status") not in ("not_bird", "other_subject")), key=lambda r: r["time"])
        from ..files import special_dirs
        if nonbird:
            groups.append((tr("无主体画面：风景、植物等，不参与评分，应用更改时移入 {f}",
                              f=special_dirs(self.result["params"].get("folder_lang", "zh"))[1]), nonbird))
        if unsure:
            groups.append((tr("无法确定：不参与评分，保留在原位置，其中可能有未能识别的鸟"), unsure))
        self.display, self.pending = groups, list(groups)
        shown = {r["id"] for _, ms in groups for r in ms}
        if any(i not in shown for i in self.sel):
            self.sel = [i for i in self.sel if i in shown]
            self.sel_ids = set(self.sel)
            self._sync_selbar()
        if not groups:
            self.status.emit(tr("没有需要删除的组"))
        self._add_chunk()
        # after a regroup / 应用更改 the cursor stays on the same photo if it is still shown, else (a photo
        # marked "not a bird" left the filtered view) it goes on to the photo that came after it
        fallback, self._fallback_ids = self._fallback_ids, []
        where = {r["id"]: (gi, r) for gi, (_, ms) in enumerate(self.display) for r in ms}
        for want in (keep_id, *fallback):
            if want in where:
                self.select(*where[want], scroll=want != keep_id)
                return
        if self.cards and self.cards[0].tiles:  # the panel always shows a photo when there is one
            self.set_cur(self.cards[0].tiles[0], scroll=False)
        else:
            self.panel.show_rec(None, [])

    def _add_chunk(self):
        batch, self.pending = self.pending[:CHUNK], self.pending[CHUNK:]
        for title, ms in batch:
            card = GroupCard(self, title, ms)
            self.list.insertWidget(self.list.count() - 1, card)
            self.cards.append(card)

    def _maybe_more(self, v):
        sb = self.scroll.verticalScrollBar()
        if self.pending and v > sb.maximum() - 1500:
            self._add_chunk()

    def _nonbird_key(self):
        """N: this photo is not a bird / is a bird after all (photos the user marked as not birds)."""
        if self.cur is None:
            return self._step(0)
        r = self.cur.rec
        if r.get("status") == "bird":
            self.mark_nonbird([r["id"]], "nonbird")
        elif r.get("nb_mark") == "nonbird" or auto_nonbird(r):
            self.mark_nonbird([r["id"]], "bird")

    # ---------- cursor & keys ----------
    def all_tiles(self):
        return [t for c in self.cards for t in c.tiles]

    def set_cur(self, tile, scroll=True):
        old, self.cur = self.cur, tile
        if old is not None and old is not tile:
            old.update()
        if tile is not None:
            tile.update()
            if scroll:
                self.scroll.ensureWidgetVisible(tile, 0, 60)
        if old is not tile or tile is None:
            self.panel.show_rec(tile.rec if tile is not None else None, tile.recs if tile is not None else [])

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._show_panel()

    def _show_panel(self):
        # the grid keeps room for its controls (about 880 px): on a narrower window the panel waits at the edge
        on = self._panel_pref if self._panel_pref is not None else self.width() >= 1240
        self.panel.setVisible(on)
        self.handle.set_open(on)

    def toggle_panel(self):
        """The edge tab / I: hide the photo info to the page's edge, or bring it back."""
        self._panel_pref = not self.panel.isVisible()
        self._show_panel()
        if self.panel.isVisible() and self.cur is not None:
            self.panel.show_rec(self.cur.rec, self.cur.recs)
        self.setFocus()

    def decide_cur(self, d):
        """留 / 删 from the detail panel's buttons: like Enter / X."""
        if self.cur is not None and self.toggle(self.cur.rec, d):
            self._step(1)
        self.setFocus()

    def toggle_pick(self, rec=None):
        """F: 精选 on / off for the photo under the cursor, or rec (by hand; wins over the automatic choice)."""
        from ..core import is_pick, mark_pick
        if rec is None and self.cur is None:
            return
        r = rec if rec is not None else self.cur.rec
        if r.get("status") != "bird" or r.get("decision") != "keep":
            self.status.emit(tr("只有保留的鸟类照片可以标为精选"))
            return
        want = not is_pick(r)
        value = None if want == bool(r.get("pick")) else ("pick" if want else "no")
        mark_pick(self.cache, [r["id"]], value)
        if value:
            r["pick_mark"] = value
        else:
            r.pop("pick_mark", None)
        for c in self.cards:
            if r in c.recs:
                c.refresh()
        if self.panel.rec is r:
            self.panel.show_rec(r, self.panel.group)
        self.update_summary()
        self.setFocus()

    def mouse_over(self, tile, pos):
        if pos != self._last_mouse:
            self._last_mouse = pos
            if tile is not self.cur:
                self.set_cur(tile, scroll=False)

    def _load_more(self):
        """Add the next chunk of groups (the grid loads lazily); True if anything was added."""
        if not self.pending:
            return False
        self._add_chunk()
        from PySide6.QtWidgets import QApplication
        QApplication.processEvents()  # lay the new cards out so positions are known
        return True

    def select(self, gi, rec, scroll=True):
        """Put the cursor on rec in the gi-th shown group, loading groups up to it."""
        while len(self.cards) <= gi and self._load_more():
            pass
        if gi < len(self.cards):
            for t in self.cards[gi].tiles:
                if t.rec is rec or t.rec["id"] == rec["id"]:
                    self.set_cur(t, scroll)
                    return

    def _step(self, d):
        tiles = self.all_tiles()
        if not tiles:
            return
        if self.cur not in tiles:
            self.set_cur(tiles[0])
            return
        i = tiles.index(self.cur) + d
        if i >= len(tiles) and self._load_more():
            tiles = self.all_tiles()
        if 0 <= i < len(tiles):
            self.set_cur(tiles[i])

    def _row(self, d):
        """Up / down: the nearest tile in the row above / below, across group cards."""
        tiles = self.all_tiles()
        if self.cur not in tiles:
            return self._step(0)
        from PySide6.QtCore import QPoint

        def centre(t):
            p = t.mapTo(self.inner, QPoint(t.width() // 2, t.height() // 2))
            return p.x(), p.y()
        for _ in range(2):
            cx, cy = centre(self.cur)
            pts = [(t, *centre(t)) for t in tiles]
            if d > 0:
                below = [(t, x, y) for t, x, y in pts if y > cy + self.cur.height() // 2]
                if below:
                    ry = min(y for _, _, y in below)
                    row = [(t, x) for t, x, y in below if y - ry < 10]
                    return self.set_cur(min(row, key=lambda tx: abs(tx[1] - cx))[0])
                if not self._load_more():
                    return
                tiles = self.all_tiles()
            else:
                above = [(t, x, y) for t, x, y in pts if y < cy - self.cur.height() // 2]
                if above:
                    ry = max(y for _, _, y in above)
                    row = [(t, x) for t, x, y in above if ry - y < 10]
                    return self.set_cur(min(row, key=lambda tx: abs(tx[1] - cx))[0])
                return

    def _group_jump(self, d):
        if not self.cards:
            return
        gi = next((i for i, c in enumerate(self.cards) if self.cur in c.tiles), -1)
        gi = max(gi + d, 0)
        if gi >= len(self.cards):
            self._load_more()
        if gi < len(self.cards) and self.cards[gi].tiles:
            self.set_cur(self.cards[gi].tiles[0])

    def event(self, e):
        from PySide6.QtCore import QEvent
        if e.type() == QEvent.KeyPress and e.key() in (Qt.Key_Tab, Qt.Key_Backtab):
            self._group_jump(-1 if e.key() == Qt.Key_Backtab or e.modifiers() & Qt.ShiftModifier else 1)
            return True  # not Qt's focus chain
        return super().event(e)

    def keyPressEvent(self, e):
        k = e.key()
        if not self.cards:
            return super().keyPressEvent(e)
        moves = {Qt.Key_Right: lambda: self._step(1), Qt.Key_Left: lambda: self._step(-1),
                 Qt.Key_Down: lambda: self._row(1), Qt.Key_Up: lambda: self._row(-1)}
        if k in moves:
            before = self.cur
            if e.modifiers() & Qt.ShiftModifier:  # Shift+arrows: select from where the cursor was
                if not self.sel and before is not None:
                    self.set_sel([before.rec["id"]], before.rec["id"])
                moves[k]()
                if self.cur is not None:
                    self._range_to(self.cur)
            else:
                self.clear_sel()
                moves[k]()
        elif k == Qt.Key_Escape and self.sel:
            self.clear_sel()
        elif k in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_X) and self.sel:
            self.decide_sel("delete" if k == Qt.Key_X else "keep")
        elif k == Qt.Key_N and self.sel:
            birds = [m["id"] for m in self.sel_recs() if m.get("status") == "bird"]
            back = [m["id"] for m in self.sel_recs() if m.get("nb_mark") == "nonbird" or auto_nonbird(m)]
            if birds or back:
                self.mark_nonbird(birds or back, "nonbird" if birds else "bird")
            self.clear_sel()
        elif k == Qt.Key_E:
            self.species_key()
        elif k == Qt.Key_Space:
            if self.cur is None:
                self._step(0)
            if self.cur is not None:
                self.open_viewer(self.cur)
        elif k in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_X):
            if self.cur is None:
                self._step(0)
            elif self.toggle(self.cur.rec, "delete" if k == Qt.Key_X else "keep"):
                self._step(1)
        elif k == Qt.Key_N:
            self._nonbird_key()
        elif k == Qt.Key_F:
            self.toggle_pick()
        elif k == Qt.Key_C:
            self.compare_key()
        elif k == Qt.Key_I:
            self.toggle_panel()
        else:
            super().keyPressEvent(e)

    def open_viewer(self, tile):
        """Big view of every shown photo in order, starting at tile; the cursor follows it back."""
        from .viewer import Viewer
        gi = next(i for i, c in enumerate(self.cards) if tile in c.tiles)
        items = [(r, g) for g, (_, ms) in enumerate(self.display) for r in ms]
        start = sum(len(ms) for _, ms in self.display[:gi]) + self.cards[gi].tiles.index(tile)
        v = Viewer(self, self.root, items, start, info_text, self.display_title, self.display_short)
        v.decide.connect(lambda r, d: self.toggle(r, d))
        v.pick.connect(lambda r: self.toggle_pick(r))
        v.compare_fn = lambda r: self.compare_key(r, parent=v)
        v.species_fn = lambda r: self.species_key([r], parent=v, defer=True)
        v.canvas.marked = lambda r: r.get("id") == self.compare_id
        self._species_dirty = False
        v.exec()
        r, g = items[v.i]
        self.select(g, r)
        self.setFocus()
        if self._species_dirty:  # species set in the big view: the photos may now belong to other groups
            self._species_dirty = False
            self.regroup()

    # ---------- comparing two photos ----------
    def _set_compare(self, rid):
        """Mark rid as the first photo of a comparison (None: no mark); repaint the tiles concerned."""
        old, self.compare_id = self.compare_id, rid
        for t in self.all_tiles():
            if t.rec["id"] in (old, rid):
                t.update()

    def compare_key(self, rec=None, parent=None):
        """C (also Ctrl+click, right-click, the panel's button, C in the big view) on rec or the photo under the
        cursor: the first time it picks the photo; on a second photo it opens both side by side; on the picked
        photo it drops the pick. Returns "marked", "unmarked" or "opened" (the big view says it on screen)."""
        if rec is None:
            if self.cur is None:
                self._step(0)
                return None
            rec = self.cur.rec
        first = self.by_id.get(self.compare_id) if self.compare_id else None
        if first is None:
            self._set_compare(rec["id"])
            if parent is None:
                InfoBar.info(tr("已选为第一张对比照片"), tr("再选一张照片按 C，或按住 {mod} 单击，即可并排对比", mod=MOD_KEY),
                             orient=Qt.Horizontal, isClosable=True, position=InfoBarPosition.TOP_RIGHT,
                             duration=3500, parent=self)
            return "marked"
        self._set_compare(None)
        if first["id"] == rec["id"]:
            return "unmarked"
        self.open_compare(first, rec, parent)
        return "opened"

    def open_compare(self, a, b, parent=None):
        """Photos a and b side by side (or one above the other), each zoomed on its own; ← / → on either side
        go through every shown photo, as in the big view. Without parent the cursor follows the active side back."""
        from .compare import CompareDialog
        items = [(r, g) for g, (_, ms) in enumerate(self.display) for r in ms]
        where = {r["id"]: i for i, (r, _) in enumerate(items)}
        for k, r in enumerate((a, b)):
            if r["id"] not in where:  # not shown under the current filter: still compared, on its own
                where[r["id"]] = len(items)
                items.append((r, -1 - k))
        dlg = CompareDialog(parent or self, self.root, items, where[a["id"]], where[b["id"]],
                            self.display_title, self.display_short)
        dlg.decide.connect(lambda r, d: self.toggle(r, d))
        dlg.pick.connect(lambda r: self.toggle_pick(r))
        dlg.exec()
        r, g = dlg.current()
        if parent is None:
            if g >= 0:
                self.select(g, r)
            self.setFocus()

    # ---------- decisions ----------
    def toggle_many(self, recs, to):
        """Keep / delete several photos by hand at once (a selection): one save, one repaint."""
        from ..core import _load_json, _save_json
        recs = [m for m in recs if m.get("decision") in ("keep", "delete")]
        if not recs:
            return
        ov = _load_json(self.cache / "overrides.json", {})
        for m in recs:
            if to == m.get("auto"):
                ov.pop(m["id"], None)
            else:
                ov[m["id"]] = to
            m["decision"] = to
            if m["id"] in ov:
                m["manual"] = True
            else:
                m.pop("manual", None)
        _save_json(self.cache / "overrides.json", ov)
        ids = {m["id"] for m in recs}
        for c in self.cards:
            if any(m["id"] in ids for m in c.recs):
                c.refresh()
        if self.panel.rec is not None and self.panel.rec["id"] in ids:
            self.panel.show_rec(self.panel.rec, self.panel.group)
        self.update_summary()

    def toggle(self, rec, to=None):
        """Set keep/delete by hand (also for photos already moved: 应用更改 then moves them back / away)."""
        if rec.get("decision") not in ("keep", "delete"):
            return False
        new = to or ("delete" if rec["decision"] == "keep" else "keep")
        if new == rec["decision"]:
            return True
        from ..core import _load_json, _save_json
        ov = _load_json(self.cache / "overrides.json", {})
        if new == rec.get("auto"):
            ov.pop(rec["id"], None)
        else:
            ov[rec["id"]] = new
        _save_json(self.cache / "overrides.json", ov)
        rec["decision"] = new
        if rec["id"] in ov:
            rec["manual"] = True
        else:
            rec.pop("manual", None)
        for c in self.cards:
            if rec in c.recs:
                c.refresh()
        if self.panel.rec is rec:
            self.panel.show_rec(rec, self.panel.group)
        self.update_summary()
        return True

    # ---------- actions ----------
    def _run(self, fn, *args, then, failed=None):
        from .workers import TaskWorker
        w = TaskWorker(fn, *args)
        self.workers.append(w)
        self.setCursor(Qt.WaitCursor)
        self._set_enabled(False)

        def finish(res):
            self.unsetCursor()
            self._set_enabled(True)
            self._sync_controls()
            then(res)

        def fail(msg):
            self.unsetCursor()
            self._set_enabled(True)
            if failed:
                failed()
            MessageBox(tr("操作失败"), msg[-1500:], self.window()).exec()
        w.done.connect(finish)
        w.failed.connect(fail)
        w.start()

    def info(self, title, text, ok=True):
        (InfoBar.success if ok else InfoBar.warning)(title, text, orient=Qt.Horizontal, isClosable=True,
                                                     position=InfoBarPosition.TOP_RIGHT, duration=4000, parent=self)

    def apply_moves(self):
        """应用更改: its dialog shows what happens and takes the folder mode and the XMP setting (saved with the
        folder's settings once applied), then the files are brought in line in the background."""
        from ..core import apply_moves
        dlg = ApplyDialog(self.window(), self.result, self.cache, self.folder_mode, self.stars.isChecked())
        if not dlg.exec():
            return
        self.folder_mode, on = dlg.value()
        self.stars.setChecked(on)
        before = dlg.preview

        def done(res):
            moved, errs, result = res
            self.set_result(result)
            ApplyDoneDialog(self.window(), self.root, before, moved, result.get("rated", 0), errs, result).exec()
        self._run(apply_moves, self.root, self.cache, self.params(), then=done)

    def undo_moves(self):
        from ..core import undo

        def done(res):
            n, errs, result = res
            self.set_result(result)
            self.info(tr("已撤销"), tr("已还原 {n} 个文件", n=n) + (tr("；{e}", e=errs[0]) if errs else ""), not errs)
        self._run(undo, self.root, self.cache, then=done)

    def pick(self):
        from ..core import apply_picks
        if not PickDialog(self.window(), self.result).exec():
            return

        def done(res):
            plan, renamed, errs, result = res
            self.set_result(result)
            self.info(tr("已标为精选"), tr("{n} 张照片，重命名 {k} 个文件", n=len(plan), k=len(renamed))
                      + (tr("，{n} 个失败", n=len(errs)) if errs else ""), not errs)
        self._run(apply_picks, self.root, self.cache, pick_tag(self.result), then=done)

    def unpick(self):
        from ..core import undo_picks

        def done(res):
            n, errs, result = res
            self.set_result(result)
            self.info(tr("已撤销精选"), tr("已恢复 {n} 个文件的原名", n=n) + (tr("；{e}", e=errs[0]) if errs else ""), not errs)
        self._run(undo_picks, self.root, self.cache, then=done)
