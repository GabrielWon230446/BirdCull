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

from ..i18n import tr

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
    if r.get("keep_dir") and r.get("decision") == "keep":
        rows.append((tr("应用后"), tr("移入“{f}”文件夹", f=r["keep_dir"])))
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
        if self.page.compare_id == r["id"]:  # picked (C) as the first photo of a comparison
            ct = tr("对比")
            p.setFont(bold)
            cw = p.fontMetrics().horizontalAdvance(ct) + 14
            _pill(p, box.right() - 6 - cw, box.bottom() - 26, ct, CURSOR, QColor(255, 255, 255), bold)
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
        if r.get("status") in ("bird", "subject"):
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
            if e.modifiers() & Qt.ControlModifier:  # Ctrl+click: pick for a comparison, like C
                self.page.compare_key(self.rec)
            else:
                self.page.toggle(self.rec)
            self.page.setFocus()

    def mouseDoubleClickEvent(self, e):
        if e.modifiers() & Qt.ControlModifier:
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


class ApplyDialog(MessageBoxBase):
    """What 应用更改 is about to do, as a table: where photos go, which stars are written."""

    def __init__(self, parent, trash, nonbird, counts):
        super().__init__(parent)
        from .ui import Callout, Table, b, hl, rich
        n, files, nd, nn, back, ns, nfolders, (s5, s4, s0) = counts
        self.viewLayout.addWidget(SubtitleLabel(tr("应用更改")))
        if n:
            self.viewLayout.addWidget(rich(BodyLabel(), tr("将处理 {n} 张照片，共 {f} 个文件，包括同名的 RAW、XMP 等文件。",
                                                            n=b(f"{n:,}"), f=b(f"{files:,}"))))
        rows = []
        if nd:
            rows.append([hl(tr("待删"), "danger"), b(f"{nd:,}"), tr("移入 {f}", f=trash)])
        if nn:
            rows.append([hl(tr("非鸟"), "warn"), b(f"{nn:,}"), tr("保留的人物与动物照片及无主体画面，移入 {f}", f=nonbird)])
        if ns:
            rows.append([hl(tr("鸟片"), "ok"), b(f"{ns:,}"), tr("按鸟种移入 {k} 个文件夹；鸟种无法确定的照片保留在原位置", k=nfolders)])
        if back:
            rows.append([hl(tr("改为保留"), "info"), b(f"{back:,}"), tr("移回原位置")])
        if s5:
            rows.append([hl("★★★★★", "warn"), b(f"{s5:,}"), tr("精选，写入 5 星")])
        if s4:
            rows.append([hl("★★★★", "brand"), b(f"{s4:,}"), tr("其余保留的鸟片，写入 4 星")])
        if s0:
            rows.append([b(tr("不打星")), b(f"{s0:,}"), tr("待删、非鸟与无法确定的照片；原有星级会被清除")])
        self.viewLayout.addWidget(Table([tr("类别"), tr("照片"), tr("操作")], rows, stretch=[2, 1, 6]))
        self.viewLayout.addWidget(Callout(FIF.INFO, "", tr("BirdCull {x}：待删照片只会移入“{f}”文件夹，请检查后自行删除。",
                                                          x=b(tr("不会删除任何照片")), f=trash), "warn"))
        self.viewLayout.addWidget(Callout(FIF.HISTORY, "", tr("应用后可随时点击“撤销上次应用”，整批恢复原状。"), "info"))
        self.yesButton.setText(tr("应用"))
        self.cancelButton.setText(tr("取消"))
        self.widget.setMinimumWidth(560)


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
        # what 应用更改 does besides moving (the check boxes stay the settings' source, off screen)
        self.stars_act = Action(tr("应用时写入星级"), self, checkable=True)
        self.folders_act = Action(tr("保留的鸟片按鸟种分文件夹"), self, checkable=True)
        for act in (self.pick_act, self.unpick_act):
            more.addAction(act)
        more.addSeparator()
        for act in (self.stars_act, self.folders_act):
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
        self.stars = CheckBox(tr("写入星级"), self)
        self.stars.setToolTip(tr("应用更改时写入星级，Lightroom 等软件导入时能读到：\n"
                                 "精选 5 星，其余保留的鸟片 4 星，待删、非鸟、拿不准的不打星。\n"
                                 "RAW 写进旁边的 .xmp，JPG 写进文件本身（不改画面）。"))
        self.folders = CheckBox(tr("保留的按鸟种分文件夹"), self)
        self.stars.hide()
        self.folders.hide()
        self.only.setMinimumWidth(self.only.sizeHint().width())  # never cut the (longer English) text off
        self.stars_act.toggled.connect(self.stars.setChecked)
        self.folders_act.toggled.connect(self.folders.setChecked)
        lay.addWidget(ctl_box)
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
        self.folders.stateChanged.connect(lambda _: self._regroup_timer.start())
        self.stars.stateChanged.connect(lambda _: self._regroup_timer.start())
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
        return (self.mode, self.keep, self.only, self.region, self.species_filter, self.species_btn, self.folders,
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

    def fix_species(self):
        """改鸟种…: a fix for every photo of the chosen species in this folder, then decide again."""
        sid = self._chosen_species()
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
                "region": self.region.currentData(), "species_folders": self.folders.isChecked(),
                "ratings": self.stars.isChecked()}

    def load(self, root: Path, result):
        from ..core import cache_dir
        self.root, self.cache = root, cache_dir(root)
        self.compare_id = None
        self._set_enabled(True)
        self._show_params(result["params"])
        self.set_result(result)

    def _show_params(self, p):
        for w in (self.mode, self.keep, self.region, self.folders, self.stars):
            w.blockSignals(True)
        self.mode.setCurrentItem(p.get("cull_mode", "failures"))
        self.keep.setValue(int(round(p.get("keep_ratio", 0.2) * 100)))
        set_region(self.region, p.get("region", "auto"))
        self.folders.setChecked(bool(p.get("species_folders", True)))
        self.stars.setChecked(bool(p.get("ratings", True)))
        for act, cb in ((self.stars_act, self.stars), (self.folders_act, self.folders)):
            act.blockSignals(True)
            act.setChecked(cb.isChecked())
            act.blockSignals(False)
        for w in (self.mode, self.keep, self.region, self.folders, self.stars):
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
        from ..core import _load_json, summary, sync_plan
        from ..files import is_nonbird, is_trash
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
        if c["unsure"]:
            items.append(count(tr("无法确定"), c["unsure"], "neutral", tr("不参与评分，保留在原位置")))
        region = p.get("region_used") or ""
        items.append(count(tr("拍摄地区"), region_label(region) if region else tr("不限地区")))
        from ..files import special_dirs
        trash = special_dirs(p.get("folder_lang", "zh"))[0]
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
        plan = sync_plan(self.result, _load_json(self.cache / "overrides.json", {}))
        nd = nn = back = 0
        folders = set()
        for _, _, want in plan:
            if is_trash(want):
                nd += 1
            elif is_nonbird(want):
                nn += 1
            elif not want:
                back += 1
            else:
                folders.add(want)
        n_species = len(plan) - nd - nn - back
        files = sum(1 + len(r.get("companions", [])) for r, _, _ in plan)
        # star ratings still to write (the photo's tier changed since BirdCull last wrote it)
        from ..ratings import pending
        stars = pending(self.result, self.cache) if p.get("ratings", True) else {}
        n = len({r["id"] for r, _, _ in plan} | set(stars))
        self.apply_n = n  # for 最近打开 (its status column)
        self.apply_btn.setText(tr("应用更改 · {n} 张", n=f"{n:,}") if n else tr("没有待应用的更改"))
        self.apply_btn.setEnabled(bool(n))
        tiers = tuple(sum(v == k for v in stars.values()) for k in (5, 4, 0))
        self._plan_counts = (len(plan), files, nd, nn, back, n_species, len(folders), tiers)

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
            title = subject_label(recs[0].get("subject")) + " · " + tr("仅比较主体清晰度")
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
            kind = " · " + subject_label(recs[0].get("subject")) + " · " + tr("仅比较主体清晰度")
        return tr("第 {g} 组{kind} · {n} 张 · 留 {k} · 删 {d}", g=g + 1, kind=kind, n=n, k=n - nd, d=nd)

    # ---------- manual grouping ----------
    def group_menu(self, tile, pos):
        """Right-click on a photo: is it a bird; take it out of its group, or merge its group with a neighbour."""
        r = tile.rec
        cmp = self._compare_acts(r)
        if r.get("group") is None:  # 无主体画面 / 无法确定: only the comparison
            return self._exec_menu(cmp, set(), pos)
        gi = next((i for i, c in enumerate(self.cards) if tile in c.tiles), None)
        acts = []
        if r.get("status") == "bird":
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
        if k == Qt.Key_Right:
            self._step(1)
        elif k == Qt.Key_Left:
            self._step(-1)
        elif k == Qt.Key_Down:
            self._row(1)
        elif k == Qt.Key_Up:
            self._row(-1)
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
        v.canvas.marked = lambda r: r.get("id") == self.compare_id
        v.exec()
        r, g = items[v.i]
        self.select(g, r)
        self.setFocus()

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
                InfoBar.info(tr("已选为第一张对比照片"), tr("再选一张照片按 C，或按住 Ctrl 单击，即可并排对比"),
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
        from ..core import apply_moves
        from ..files import special_dirs
        trash, nonbird = special_dirs(self.result["params"].get("folder_lang", "zh"))
        n, files, nd, nn, back, ns, nfolders, (s5, s4, s0) = self._plan_counts
        if not ApplyDialog(self.window(), trash, nonbird, self._plan_counts).exec():
            return

        def done(res):
            moved, errs, result = res
            self.set_result(result)
            msg = tr("已移动 {n} 个文件", n=moved)
            if result.get("rated"):
                msg += tr("，已为 {n} 个文件写入星级", n=result["rated"])
            self.info(tr("已应用"), msg + (tr("；{e}", e=errs[0]) if errs else ""), not errs)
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
