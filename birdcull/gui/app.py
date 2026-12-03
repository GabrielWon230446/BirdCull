"""BirdCull desktop app: main window, start page, about page.

  python -m birdcull.gui        (or the packaged BirdCull.exe / BirdCull.app)
"""
import os
import sys
from pathlib import Path

from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QFileDialog, QHBoxLayout, QVBoxLayout, QWidget
from qfluentwidgets import (BodyLabel, CaptionLabel, ComboBox, FluentWindow, IconWidget, InfoBar, InfoBarPosition, LineEdit,
                            ListWidget, MessageBox, MessageBoxBase, NavigationItemPosition, PrimaryPushButton, ProgressBar, PushButton,
                            ScrollArea,
                            SegmentedWidget, SimpleCardWidget, Slider, StrongBodyLabel, SubtitleLabel, Theme, TitleLabel, setTheme,
                            setThemeColor)
from qfluentwidgets import FluentIcon as FIF

from ..i18n import tr
from .review import ReviewPage

APP_NAME = "BirdCull"
SETTINGS_NAME = APP_NAME  # QSettings key (test and screenshot scripts use their own, the window title stays BirdCull)
VERSION = "2.2"
ICON = Path(__file__).with_name("birdcull.ico")
MAC = sys.platform == "darwin"


def card(title, desc=None, icon=None, right=None):
    """A card with a clear heading (optional icon, a subtle explanation to its right or under it, and a
    widget at the right end such as a button); returns (card, layout for the content)."""
    from .ui import subtle
    from .info import font
    c = SimpleCardWidget()
    lay = QVBoxLayout(c)
    lay.setContentsMargins(24, 18, 24, 20)
    lay.setSpacing(12)
    head = QHBoxLayout()
    head.setSpacing(10)
    if icon is not None:
        ic = IconWidget(icon)
        ic.setFixedSize(20, 20)
        head.addWidget(ic)
    t = StrongBodyLabel(title)
    t.setFont(font(18, bold=True))
    head.addWidget(t)
    head.addStretch(1)
    if right is not None:
        head.addWidget(right)
    lay.addLayout(head)
    if desc:
        d = subtle(CaptionLabel(desc))
        d.setWordWrap(True)
        lay.addWidget(d)
    return c, lay


class LivePreview(SimpleCardWidget):
    """Live view while analysing: the photo just analysed, the detected bird boxed and outlined, the eye
    circle when an eye was found, and the camera's focus point - or, when the camera recorded none, where
    the picture is in focus (sharpmap.py) highlighted. On the right: species, camera and exposure, what was
    measured on this photo (an aligned label / value grid) and how many photos of each kind so far (tiles)."""

    def __init__(self):
        super().__init__()
        from .detail import ChipRow, info_row
        from .info import font
        from .ui import Heading, StatTiles, rich, subtle
        from .viewer import Canvas
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 14, 18, 14)
        lay.setSpacing(20)
        left = QVBoxLayout()
        left.setSpacing(8)
        self.canvas = Canvas(self)
        self.canvas.preview = True
        self.canvas.setMinimumHeight(420)
        self.legend = rich(subtle(CaptionLabel()))
        left.addWidget(self.canvas, 1)
        left.addWidget(self.legend)
        lay.addLayout(left, 1)

        side = QWidget()
        side.setFixedWidth(320)
        s = QVBoxLayout(side)
        s.setContentsMargins(0, 0, 0, 0)
        s.setSpacing(2)
        self.name = subtle(CaptionLabel())
        self.species = StrongBodyLabel()
        self.species.setFont(font(19, bold=True))
        self.species_note = subtle(CaptionLabel())
        self.camera = subtle(CaptionLabel())
        self.camera.setWordWrap(True)
        self.values = ChipRow()
        s.addWidget(self.name)
        s.addWidget(self.species)
        s.addWidget(self.species_note)
        s.addSpacing(8)
        s.addWidget(self.camera)
        s.addSpacing(4)
        s.addWidget(self.values)
        s.addSpacing(14)
        s.addWidget(Heading(tr("当前照片")))
        s.addSpacing(4)
        rows = QVBoxLayout()
        rows.setSpacing(9)
        self.rows = {}
        for key, label in (("eye", tr("眼部")), ("focus", tr("对焦点")), ("sharp", tr("清晰度")),
                           ("expo", tr("曝光")), ("size", tr("主体占比"))):
            self.rows[key] = info_row(rows, label)
        s.addLayout(rows)
        s.addSpacing(14)
        s.addWidget(Heading(tr("分析进度")))
        s.addSpacing(6)
        self.tally = StatTiles(2)
        s.addWidget(self.tally)
        s.addStretch(1)
        lay.addWidget(side)
        self.region = ""

    def clear(self):
        self.canvas.img, self.canvas.rec, self.canvas.peak = None, None, None
        self.legend.setText(tr("分析完成的照片将显示在这里"))
        for w in (self.name, self.species, self.species_note, self.camera):
            w.setText("")
        self.values.set([])
        self.set_tally({})
        for k in self.rows:
            self._row(k, "", None)
        self.canvas.update()

    def set_tally(self, counts):
        names = (("bird", tr("鸟类照片"), "ok"), ("subject", tr("人物与动物"), "info"),
                 ("not_bird", tr("无主体画面"), "neutral"), ("unsure", tr("无法确定"), "warn"))
        self.tally.set([(f"{counts.get(k, 0):,}", label, level) for k, label, level in names])

    def _row(self, key, word, level, sub=""):
        lab, chip, s = self.rows[key]
        chip.set(word, level)
        chip.setVisible(bool(word))
        s.setText(sub)
        s.setVisible(bool(sub))
        lab.setVisible(bool(word or sub))

    def show_photo(self, rec, rgb, peak):
        from PySide6.QtGui import QImage
        from .info import bird_area, camera_line, expo_verdict, exposure_parts, focus_text, size_word
        from .review import meta_text
        h, w = rgb.shape[:2]
        img = QImage(rgb.data, w, h, 3 * w, QImage.Format_RGB888).copy()
        r = dict(rec)
        r["eye_ok"] = rec.get("status") == "bird" and rec.get("eye_vis", 0) >= rec.get("eye_min", 0.3)
        self.canvas.peak = peak
        self.canvas.set_photo(img, r)
        self.name.setText(Path(rec["path"]).name)
        sp, note = "", ""
        if rec.get("status") == "bird" and rec.get("bt"):
            from ..species import name, probs
            p = probs(rec["bt"], self.region)
            if p:
                sp, note = name(p[0][0]), tr("鸟种置信度 {p}%", p=f"{p[0][1] * 100:.0f}")
        self.species.setText(sp or meta_text(r))
        self.species_note.setText(note)
        self.species_note.setVisible(bool(note))
        info = rec.get("info") or {}
        self.camera.setText(camera_line(info))
        self.camera.setVisible(bool(self.camera.text()))
        self.values.set(exposure_parts(info))
        from ..grouping import is_ranked
        ranked = is_ranked(rec)
        bird = rec.get("status") == "bird"
        if bird:
            self._row("eye", tr("已识别") if r["eye_ok"] else tr("未识别"), "ok" if r["eye_ok"] else "mid",
                      tr("置信度 {p}%", p=f"{rec.get('eye_vis', 0) * 100:.0f}"))
            from .info import focus_level
            self._row("focus", focus_text(r), focus_level(rec), tr("仅供参考") if rec.get("focus") else "")
        else:
            self._row("eye", "", None)
            self._row("focus", "", None)
        if ranked:
            parts = ([tr("头部 {e}", e=f"{rec['eye_sharp']:.0f}")] if r["eye_ok"] and rec.get("eye_sharp") else []) \
                + [tr("鸟身 {b}", b=f"{rec.get('bird_sharp', 0):.0f}") if bird else
                   tr("主体 {b}", b=f"{rec.get('bird_sharp', 0):.0f}") if rec.get("bbox") else
                   tr("画面 {b}", b=f"{rec.get('bird_sharp', 0):.0f}")]
            self._row("sharp", " · ".join(parts), "neutral", tr("分组后与同组照片比较"))
            xw, xl = expo_verdict(rec)
            self._row("expo", xw, xl, tr("高光溢出 {o}% · 暗部缺失 {u}%", o=f"{rec.get('over', 0) * 100:.1f}",
                                         u=f"{rec.get('under', 0) * 100:.1f}"))
            a = bird_area(rec)
            self._row("size", f"{a * 100:.1f}% · {size_word(a)}" if rec.get("bbox") else "", "neutral")
        else:
            for k in ("sharp", "expo", "size"):
                self._row(k, "", None)
        self.legend.setText(legend(rec, peak) if ranked else "")


def legend(rec, peak):
    """What the marks on the live preview mean, as coloured symbols with short labels."""
    def item(colour, mark, text):
        return f'<span style="color:{colour}">{mark}</span>&nbsp;{text}'
    parts = [item("#9aa0a6", "┅", tr("识别范围")), item("#7cf0b0", "━", tr("主体轮廓"))]
    if rec.get("status") == "bird" and rec.get("eye_vis", 0) >= rec.get("eye_min", 0.3):
        parts.append(item("#4aa3ff", "◯", tr("眼睛")))
    if rec.get("focus"):
        parts.append(item("#ff4d4d", "⌜⌟" if rec["focus"].get("w") else "✚", tr("相机对焦框")))
    elif peak is not None:
        parts.append(item("#f3c14b", "■", tr("估计的合焦区域")) + "&nbsp;&nbsp;" + tr("相机未记录对焦点"))
    else:
        parts.append(tr("相机未记录对焦点"))
    return "&nbsp;&nbsp;&nbsp;&nbsp;".join(parts)


class StartPage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setObjectName("start")
        self.setAcceptDrops(True)
        s = win.settings
        # scrollable, so nothing is cut off in a small window or at high display scaling
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = ScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea{background: transparent; border: none}")
        inner = QWidget()
        inner.setStyleSheet("background: transparent")
        scroll.setWidget(inner)
        outer.addWidget(scroll)
        self.scroll = scroll
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(36, 28, 36, 28)
        lay.setSpacing(18)
        from qfluentwidgets import SpinBox
        from PySide6.QtWidgets import QGridLayout
        from .ui import Callout, RecentTable, Section, subtle
        head = QVBoxLayout()
        head.setSpacing(4)
        head.addWidget(TitleLabel(APP_NAME))
        sub = subtle(BodyLabel(tr("鸟类照片筛选工具：相似照片自动分组，组内比较清晰度，标出可删除的照片。所有操作均可撤销。")))
        sub.setWordWrap(True)
        head.addWidget(sub)
        lay.addLayout(head)

        # ---- 新建分析: three numbered steps, then the main button ----
        c, cl = card(tr("新建分析"), icon=FIF.ADD)
        cl.setSpacing(22)
        top = QHBoxLayout()
        top.setSpacing(36)
        self.sec_folder = Section(1, tr("照片文件夹"), tr("点击“浏览”选择，或将文件夹拖入窗口；子文件夹中的照片会一并分析"))
        row = QHBoxLayout()
        row.setSpacing(8)
        self.folder = LineEdit()
        self.folder.setPlaceholderText(tr("尚未选择文件夹"))
        self.folder.setText(s.value("folder", ""))
        browse = PushButton(FIF.FOLDER, tr("浏览"))
        browse.clicked.connect(self.browse)
        row.addWidget(self.folder, 1)
        row.addWidget(browse)
        self.sec_folder.body.addLayout(row)
        top.addWidget(self.sec_folder, 3)
        # required: without a region species are chosen among the world's birds
        # (魔术林2610, no GPS and no region: Royal Spoonbills, sicklebills and New Zealand Falcons)
        from .review import region_combo
        self.sec_region = Section(2, tr("拍摄地区"), tr("鸟种仅在该地区有记录的鸟类中识别；照片带 GPS 信息时可选“自动”"),
                                  pill=(tr("必选"), "warn"))
        self.region = region_combo(required=True)
        self.region.setMinimumWidth(260)
        self._region_from_folder = False  # set by folder_params (not the user): reset for another folder
        self.region.currentIndexChanged.connect(lambda _: setattr(self, "_region_from_folder", False))
        self.sec_region.body.addWidget(self.region, 0, Qt.AlignLeft)
        top.addWidget(self.sec_region, 2)
        cl.addLayout(top)

        sec = Section(3, tr("分析设置"), tr("通常保持默认即可；删片方式在确认页中也可以随时更改"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(12)
        grid.addWidget(BodyLabel(tr("文件类型")), 0, 0)
        self.source = SegmentedWidget()
        self.source.addItem("jpg", "JPG")
        self.source.addItem("raw", tr("RAW 内嵌预览"))
        self.source.setCurrentItem(s.value("source", "jpg"))
        grid.addWidget(self.source, 0, 1, Qt.AlignLeft)
        note = subtle(CaptionLabel(tr("只拍 RAW 时选择此项，无需先导出 JPG；同名的 RAW、JPG、XMP 文件始终一起移动")))
        note.setWordWrap(True)
        grid.addWidget(note, 0, 2)
        grid.addWidget(BodyLabel(tr("删片方式")), 1, 0)
        self.mode = SegmentedWidget()
        self.mode.addItem("failures", tr("只删废片"))
        self.mode.addItem("top", tr("按比例保留"))
        self.mode.setCurrentItem(s.value("cull_mode", "failures"))
        grid.addWidget(self.mode, 1, 1, Qt.AlignLeft)
        krow = QHBoxLayout()
        krow.setSpacing(8)
        self.keep_label = BodyLabel(tr("每组保留"))
        self.keep = SpinBox()  # typed or stepped; 5 % steps with the arrows
        self.keep.setRange(5, 95)
        self.keep.setSingleStep(5)
        self.keep.setSuffix("%")
        self.keep.setFixedWidth(130)
        self.keep.setKeyboardTracking(False)  # regroup once the number is typed, not per keystroke
        self.keep.setValue(int(s.value("keep", 20)))
        krow.addWidget(self.keep_label)
        krow.addWidget(self.keep)
        krow.addStretch(1)
        grid.addLayout(krow, 1, 2)
        grid.setColumnStretch(2, 1)
        sec.body.addLayout(grid)
        self.mode_desc = Callout(FIF.INFO, level="brand")
        sec.body.addWidget(self.mode_desc)
        cl.addWidget(sec)

        # the main action: prominent and centred, with what happens next under it
        bcol = QVBoxLayout()
        bcol.setSpacing(8)
        self.start_btn = PrimaryPushButton(FIF.PLAY, tr("开始分析"))
        self.start_btn.setFixedSize(300, 48)
        f = self.start_btn.font()
        f.setPointSizeF(f.pointSizeF() * 1.25)
        f.setBold(True)
        self.start_btn.setFont(f)
        self.start_btn.clicked.connect(self.start)
        bcol.addWidget(self.start_btn, 0, Qt.AlignHCenter)
        nxt = subtle(CaptionLabel(tr("分析完成后进入确认页，检查结果后再应用更改")))
        bcol.addWidget(nxt, 0, Qt.AlignHCenter)
        # progress and messages right under the button that started them
        self.bar = ProgressBar()
        self.bar.setVisible(False)
        self.state = CaptionLabel()
        self.state.setAlignment(Qt.AlignCenter)
        self.state.setWordWrap(True)
        bcol.addSpacing(4)
        bcol.addWidget(self.bar)
        bcol.addWidget(self.state)
        cl.addLayout(bcol)
        lay.addWidget(c)

        self.live = LivePreview()
        self.live.setVisible(False)
        lay.addWidget(self.live)

        # ---- 最近打开: an aligned table, straight to the review page ----
        self.open_btn = PushButton(FIF.PHOTO, tr("打开所选"))
        self.open_btn.setEnabled(False)
        self.open_btn.clicked.connect(lambda: self.recent.current() and self.open_recent(self.recent.current()))
        hint = subtle(CaptionLabel(tr("双击或按回车直接进入确认页，无需重新分析")))
        right = QWidget()
        rl = QHBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(14)
        rl.addWidget(hint)
        rl.addWidget(self.open_btn)
        self.recent_card, cl = card(tr("最近打开"), icon=FIF.HISTORY, right=right)
        self.recent = RecentTable([tr("文件夹"), tr("上次打开"), tr("照片"), tr("待删除"), tr("状态")])
        self.recent.selected.connect(lambda path: (self.folder.setText(path), self.open_btn.setEnabled(True)))
        self.recent.activated.connect(self.open_recent)
        cl.addWidget(self.recent)
        lay.addWidget(self.recent_card)
        lay.addStretch(1)

        self.mode.currentItemChanged.connect(lambda _: self.sync())
        self.keep.valueChanged.connect(lambda _: self.sync())
        self.folder.textChanged.connect(lambda _: self.folder_params())
        self.folder.textChanged.connect(lambda _: self.update_steps())
        self.region.currentIndexChanged.connect(lambda _: self.update_steps())
        self.update_steps()
        self.sync()
        self.folder_params()

    def folder_params(self):
        """A folder analysed before reopens with the settings it was last grouped with.

        The page's own remembered settings used to win, so reopening a folder regrouped it
        and the groups the user had gone through and marked looked different. (Reads the
        cache directly: cache_dir() creates it.) Grouping tolerance is fixed (grouping.DEFAULTS).
        """
        from ..core import USER_PARAMS, _load_json
        from ..files import CACHE_DIR
        from .review import set_region
        text = self.folder.text().strip()
        p = _load_json(Path(text) / CACHE_DIR / "params.json", {}) if text else {}
        p = {k: v for k, v in p.items() if k in USER_PARAMS} if isinstance(p, dict) else {}
        # the region it was grouped with (不限地区 is not offered here: it has to be chosen again); a region
        # another folder filled in is no guess for this one, one the user picked stays
        region = p.get("region")
        if isinstance(region, str) and region and set_region(self.region, region):
            self._region_from_folder = True  # after set_region, whose signal clears it
        elif self._region_from_folder:
            self.region.setCurrentIndex(-1)
            self._region_from_folder = False
        if not p:
            return
        if p.get("cull_mode") in ("failures", "top"):
            self.mode.setCurrentItem(p["cull_mode"])
        if isinstance(p.get("keep_ratio"), (int, float)):
            self.keep.setValue(int(round(p["keep_ratio"] * 100)))
        self.sync()
        self.state.setText(tr("已载入该文件夹上次使用的删片方式。"))

    def update_steps(self):
        """The step numbers turn into check marks once the folder exists and a region is chosen."""
        t = self.folder.text().strip()
        self.sec_folder.dot.set_done(bool(t) and Path(t).is_dir())
        self.sec_region.dot.set_done(self.region.currentData() is not None)

    def sync(self):
        from .ui import b
        top = self.mode.currentRouteKey() == "top"
        self.keep.setVisible(top)
        self.keep_label.setVisible(top)
        if top:
            self.mode_desc.set(tr("按比例保留"), tr("每组按排名保留前 {p}，至少保留 1 张，其余标为待删。比例可直接输入，范围 5%–95%。",
                                                  p=b(f"{self.keep.value()}%")))
        else:
            self.mode_desc.set(tr("只删废片 · 推荐"),
                               tr("绝大多数重复照片都会保留，只有以下照片会标为待删：") + "<br>"
                               + "• " + tr("与组内最清晰的照片相比，{x}", x=b(tr("头部和鸟身都明显更模糊"))) + "<br>"
                               + "• " + tr("{x}，且组内有曝光正常的照片", x=b(tr("曝光严重失败"))))

    def region_ok(self, root, source):
        """The chosen region, or None (and the user is told why) when none is chosen yet, or 自动 is
        chosen but the photos carry no GPS position (自动 would then mean the whole world)."""
        region = self.region.currentData()
        if region is None:
            InfoBar.warning(tr("请先选择拍摄地区"),
                            tr("鸟种只在该地区有记录的鸟类中识别。不选择地区时会在全世界的鸟类中识别，错误会明显增多。"),
                            orient=Qt.Horizontal, isClosable=True, position=InfoBarPosition.TOP_RIGHT,
                            duration=6000, parent=self)
            self.region.setFocus()
            return None
        if region == "auto":
            from ..core import has_gps
            if not has_gps(root, source):
                box = MessageBox(tr("照片没有 GPS 信息"),
                                 tr("“自动”需要根据照片中的 GPS 信息确定拍摄地区，而这个文件夹中的照片没有 GPS 信息。"
                                    "请在“拍摄地区”中选择拍摄所在的省份或国家。"), self.window())
                box.yesButton.setText(tr("去选择"))
                box.cancelButton.hide()
                box.exec()
                self.region.setFocus()
                return None
        return region

    def browse(self):
        d = QFileDialog.getExistingDirectory(self, tr("选择照片文件夹"), self.folder.text() or "")
        if d:
            self.folder.setText(d)

    # ---------- 最近打开 ----------
    def showEvent(self, e):
        super().showEvent(e)
        self.fill_recent()

    def fill_recent(self):
        from ..files import CACHE_DIR
        items = recent_list(self.win.settings)
        last = self.win.settings.value("folder", "")
        if not items and last and (Path(last) / CACHE_DIR / "analysis.json").exists():
            items = [{"path": last}]  # folders analysed before 最近打开 existed
        self.recent.set_rows([recent_row(it) for it in items])
        self.open_btn.setEnabled(False)
        self.recent_card.setVisible(bool(items))  # nothing recent yet: no empty box

    def open_recent(self, path):
        """Straight to the review page with the saved analysis and decisions (no scan, no models)."""
        from ..core import folder_status
        from ..files import superpicky_plan
        root = Path(path)
        if not root.is_dir():
            InfoBar.warning(tr("文件夹不存在"), str(root), orient=Qt.Horizontal, isClosable=True,
                            position=InfoBarPosition.TOP_RIGHT, duration=3000, parent=self)
            return
        self.folder.setText(str(root))  # also picks up the folder's saved settings
        st = folder_status(root)
        if st is None:
            self.state.setText(tr("该文件夹尚未分析，请点击“开始分析”。"))
            return
        self.source.setCurrentItem(st["source"])
        region = self.region_ok(root, st["source"])
        if region is None:
            self.state.setText(tr("请先选择拍摄地区，然后再打开。"))
            return
        if superpicky_plan(root):  # let 开始分析 offer to undo SuperPicky's organizing first
            self.start()
            return
        if st["new"] or st["no_species"] or st.get("no_check") or st.get("no_flock") or st.get("no_crowd") \
                or st.get("no_frame"):
            if SupplementDialog(self.window(), st).exec():
                self.start()
                return
        from ..core import cache_dir, reopen
        from .workers import TaskWorker
        self.state.setText(tr("正在打开…"))
        self.opener = TaskWorker(reopen, root, cache_dir(root), {"region": region})
        self.opener.done.connect(lambda res: self.on_done(root, res))
        self.opener.failed.connect(self.on_failed)
        self.opener.start()

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        for u in e.mimeData().urls():
            p = Path(u.toLocalFile())
            if p.is_dir():
                self.folder.setText(str(p))
                return

    def start(self):
        root = Path(self.folder.text().strip())
        if not root.is_dir():
            InfoBar.warning(tr("文件夹不存在"), str(root), orient=Qt.Horizontal, isClosable=True,
                            position=InfoBarPosition.TOP_RIGHT, duration=3000, parent=self)
            return
        region = self.region_ok(root, self.source.currentRouteKey())
        if region is None:
            return
        s = self.win.settings
        s.setValue("folder", str(root))
        s.setValue("source", self.source.currentRouteKey())
        s.setValue("cull_mode", self.mode.currentRouteKey())
        s.setValue("keep", self.keep.value())
        params = {"cull_mode": self.mode.currentRouteKey(), "keep_ratio": self.keep.value() / 100, "region": region}
        from ..files import superpicky_plan
        restore = False
        pending = superpicky_plan(root)
        if pending:
            box = MessageBox(
                tr("该文件夹已被 SuperPicky 整理过"),
                tr("SuperPicky 已将 {n} 个文件移入星级或鸟种子文件夹。", n=len(pending)) + "\n\n"
                + tr("BirdCull 按照片的原始位置记录分析结果和手动调整，建议先将这些文件放回原位："
                     "文件名会一并恢复，SuperPicky 写入的评分保留不变。") + "\n\n"
                + tr("如果不放回，这些照片会被当作新照片重新分析，之前的手动调整对它们不再生效。"),
                self.window())
            box.yesButton.setText(tr("放回原位后分析"))
            box.cancelButton.setText(tr("直接分析"))
            restore = bool(box.exec())
        from .workers import ScanWorker
        self.worker = ScanWorker(root, self.source.currentRouteKey(), params, restore_superpicky=restore)
        self.worker.progress.connect(self.on_progress)
        self.worker.log.connect(self.state.setText)
        self.worker.photo.connect(self.live.show_photo)
        self.worker.tally.connect(self.live.set_tally)
        self._t0 = None
        self.live.region = "" if params.get("region") == "auto" else (params.get("region") or "")
        self.live.clear()
        self.live.setVisible(True)
        self.recent_card.setVisible(False)  # one thing at a time while analysing; fill_recent shows it again
        # bring progress bar and live view into sight once the panel is laid out
        from PySide6.QtCore import QTimer
        QTimer.singleShot(60, lambda: self.scroll.verticalScrollBar().setValue(
            self.bar.mapTo(self.scroll.widget(), self.bar.rect().topLeft()).y() - 16))
        self.worker.done.connect(lambda res: self.on_done(root, res))
        self.worker.failed.connect(self.on_failed)
        self.start_btn.setEnabled(False)
        self.bar.setVisible(True)
        self.bar.setRange(0, 0)
        self.state.setText(tr("正在准备：首次运行需要加载模型，约需十几秒…"))
        self.worker.start()

    def on_progress(self, done, total):
        import time
        self.bar.setRange(0, total)
        self.bar.setValue(done)
        text = tr("已分析 {done} / {total} 张", done=f"{done:,}", total=f"{total:,}")
        if getattr(self, "_t0", None) is None:
            self._t0 = (time.time(), done)
        t0, d0 = self._t0
        if done - d0 >= 5:  # speed from this run's own photos (the first ones include loading the models)
            rate = (done - d0) / max(time.time() - t0, 1e-6)
            left = (total - done) / rate
            text += tr(" · {r} 张/秒 · 还剩约 {m}", r=f"{rate:.1f}",
                       m=tr("{n} 分钟", n=max(1, round(left / 60))) if left >= 60 else tr("不到 1 分钟"))
        self.state.setText(text)

    def on_done(self, root, result):
        self.start_btn.setEnabled(True)
        self.live.setVisible(False)
        self.bar.setVisible(False)
        self.state.setText("")
        self.win.review.load(root, result)
        self.win.switchTo(self.win.review)

    def on_failed(self, msg):
        self.start_btn.setEnabled(True)
        self.live.setVisible(False)
        self.bar.setVisible(False)
        self.state.setText("")
        self.fill_recent()
        MessageBox(tr("分析失败"), msg[-1500:], self.window()).exec()


class SupplementDialog(MessageBoxBase):
    """A folder analysed by an older version: what is missing, as a table, and what skipping it means."""

    def __init__(self, parent, st):
        super().__init__(parent)
        from .ui import Table, b
        self.viewLayout.addWidget(SubtitleLabel(tr("需要补充分析")))
        intro = BodyLabel(tr("该文件夹由较早的版本分析，以下项目尚未完成。补充分析只处理缺少的部分。"))
        intro.setWordWrap(True)
        self.viewLayout.addWidget(intro)

        def mins(n, per_min):
            return tr("约 {m} 分钟", m=max(1, round(n / per_min)))
        rows = []
        if st["new"]:
            rows.append([b(tr("新照片")), str(st["new"]), "—", tr("不会出现在确认页")])
        if st["no_species"]:
            rows.append([b(tr("鸟种识别")), str(st["no_species"]), mins(st["no_species"], 300),
                         tr("不按鸟种分组，也不按鸟种归档")])
        if st.get("no_check"):
            rows.append([b(tr("是否为鸟的检查")), str(st["no_check"]), mins(st["no_check"], 300),
                         tr("误认为鸟的松鼠、昆虫、树叶不会被标出")])
        if st.get("no_flock"):
            rows.append([b(tr("多只鸟逐只识别")), str(st["no_flock"]), mins(st["no_flock"], 300),
                         tr("混合鸟种的鸟群无法识别，可能被分入错误的鸟种组")])
        if st.get("no_crowd"):
            rows.append([b(tr("鸟的数量与动物检查")), str(st["no_crowd"]), mins(st["no_crowd"], 200),
                         tr("大群的鸟可能无法识别为鸟群；误认为鸟的狗、猫不会自动排除")])
        if st.get("no_frame"):
            rows.append([b(tr("无主体与无法确定照片的清晰度")), str(st["no_frame"]), mins(st["no_frame"], 150),
                         tr("这些照片不分组，也不会标出其中模糊的重复照片")])
        self.viewLayout.addWidget(Table([tr("项目"), tr("照片"), tr("预计时间"), tr("如果不补充")], rows,
                                        stretch=[3, 1, 2, 5]))
        self.yesButton.setText(tr("现在补充分析"))
        self.cancelButton.setText(tr("先打开现有结果"))
        self.widget.setMinimumWidth(620)


UI_SCALES = (("0.9", "90%"), ("1", "100%"), ("1.1", "110%"), ("1.25", "125%"), ("1.5", "150%"))


def ui_scale(settings):
    """The interface size chosen in the settings (1 = as designed); applied at start (main) as QT_SCALE_FACTOR."""
    try:
        v = float(settings.value("ui_scale", "1"))
    except (TypeError, ValueError):
        return 1.0
    return v if 0.75 <= v <= 2.0 else 1.0


def _page(title):
    """A scrolling page with a big title; returns (page widget parts) as (outer layout's scroll, content layout)."""
    scroll = ScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setStyleSheet("QScrollArea{background: transparent; border: none}")
    inner = QWidget()
    inner.setStyleSheet("background: transparent")
    scroll.setWidget(inner)
    lay = QVBoxLayout(inner)
    lay.setContentsMargins(36, 28, 36, 28)
    lay.setSpacing(14)
    lay.addWidget(TitleLabel(title))
    return scroll, lay


def setting_row(cl, icon, label, widget, extra=None):
    row = QHBoxLayout()
    row.setSpacing(12)
    ic = IconWidget(icon)
    ic.setFixedSize(18, 18)
    row.addWidget(ic)
    lab = BodyLabel(label)
    lab.setMinimumWidth(110)
    row.addWidget(lab)
    row.addWidget(widget)
    if extra is not None:
        row.addWidget(extra)
    row.addStretch(1)
    cl.addLayout(row)


class SettingsPage(QWidget):
    """设置: appearance (theme, interface size, font), language, and the device the models run on."""

    def __init__(self, win):
        super().__init__()
        from .ui import subtle
        self.setObjectName("settings")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll, lay = _page(tr("设置"))
        outer.addWidget(scroll)

        c, cl = card(tr("外观"), icon=FIF.PALETTE)
        self.theme = ComboBox()
        self.theme.addItems([tr("跟随系统"), tr("浅色"), tr("深色")])
        self.theme.setCurrentIndex(int(win.settings.value("theme", 0)))
        self.theme.currentIndexChanged.connect(lambda i: (win.settings.setValue("theme", i), apply_theme(i)))
        setting_row(cl, FIF.BRIGHTNESS, tr("主题"), self.theme)
        # the whole interface at another size (text, thumbnails and spacing together, so nothing is cut off)
        self.scale = ComboBox()
        now = ui_scale(win.settings)
        for key, label in UI_SCALES:
            self.scale.addItem(label + (" · " + tr("默认") if key == "1" else ""), userData=key)
        self.scale.setCurrentIndex(min(range(len(UI_SCALES)), key=lambda k: abs(float(UI_SCALES[k][0]) - now)))
        self.scale_restart = PrimaryPushButton(FIF.SYNC, tr("立即重新启动"))
        self.scale_restart.setVisible(False)
        self.scale_restart.clicked.connect(restart)
        self.scale.currentIndexChanged.connect(lambda _: (win.settings.setValue("ui_scale", self.scale.currentData()),
                                                          self.scale_restart.setVisible(True)))
        setting_row(cl, FIF.ZOOM_IN, tr("文字大小"), self.scale, self.scale_restart)
        cl.addWidget(subtle(CaptionLabel(tr("更改文字大小后，需重新启动 BirdCull 才能生效。"))))
        lay.addWidget(c)

        # interface language; every widget is built in one language, so a change needs a restart
        c, cl = card("语言 / Language", icon=FIF.LANGUAGE)
        self.lang = ComboBox()
        for key, label in (("auto", tr("跟随系统") + " / System"), ("zh", "中文"), ("en", "English")):
            self.lang.addItem(label, userData=key)
        self.lang.setCurrentIndex(max(self.lang.findData(win.settings.value("language", "auto")), 0))
        self.lang.currentIndexChanged.connect(lambda _: self.language_changed(win))
        self.restart_btn = PrimaryPushButton(FIF.SYNC, tr("立即重新启动"))
        self.restart_btn.setVisible(False)
        self.restart_btn.clicked.connect(restart)
        setting_row(cl, FIF.LANGUAGE, tr("界面语言"), self.lang, self.restart_btn)
        cl.addWidget(subtle(CaptionLabel(tr("更改语言后，需重新启动 BirdCull 才能生效。"))))
        lay.addWidget(c)

        c, cl = card(tr("运行环境"), icon=FIF.SPEED_HIGH)
        self.device = BodyLabel(tr("正在检测…"))
        setting_row(cl, FIF.SPEED_HIGH, tr("计算设备"), self.device)
        try:
            from ..models import find_model_dir
            self.model_dir = find_model_dir()
            md = str(self.model_dir)
        except FileNotFoundError:
            self.model_dir, md = None, tr("未找到模型文件")
        mlab = CaptionLabel(md)
        mlab.setTextInteractionFlags(Qt.TextSelectableByMouse)
        open_btn = PushButton(FIF.FOLDER, tr("打开"))
        open_btn.setEnabled(self.model_dir is not None)
        open_btn.clicked.connect(lambda: self.model_dir and open_folder(self.model_dir))
        setting_row(cl, FIF.FOLDER, tr("模型文件夹"), mlab, open_btn)
        lay.addWidget(c)
        lay.addStretch(1)
        self.probe = None

    def language_changed(self, win):
        win.settings.setValue("language", self.lang.currentData())
        self.restart_btn.setVisible(True)

    def showEvent(self, e):
        super().showEvent(e)
        if self.probe is None:  # torch loads only when this page is first opened
            from .workers import DeviceProbe
            self.probe = DeviceProbe()
            self.probe.done.connect(self.device.setText)
            self.probe.start()


class AboutPage(QWidget):
    """关于: what BirdCull is, the non-commercial and open-source terms, and what it is made of (with licences)."""

    def __init__(self, win):
        super().__init__()
        from PySide6.QtGui import QPixmap
        from PySide6.QtWidgets import QLabel
        from .info import font
        from .ui import Callout, Pill, Table, b, subtle
        self.setObjectName("about")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll, lay = _page(tr("关于"))
        outer.addWidget(scroll)

        # who we are: icon, name and version, one sentence
        c, cl = card(APP_NAME, right=Pill(tr("版本 {v}", v=VERSION), "brand"))
        hero = QHBoxLayout()
        hero.setSpacing(18)
        png = Path(__file__).with_name("birdcull.png")
        if png.exists():
            icon = QLabel()
            icon.setPixmap(QPixmap(str(png)).scaled(64, 64, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            hero.addWidget(icon, 0, Qt.AlignTop)
        intro = BodyLabel(tr("BirdCull 是一款鸟类照片筛选与鸟种识别工具：依据清晰度与曝光，按所选的筛选方式自动标记废片及"
                             "高度重复的照片并移入待删文件夹，同时将保留的照片按鸟种归入相应的文件夹。"))
        intro.setWordWrap(True)
        hero.addWidget(intro, 1)
        cl.addLayout(hero)
        cl.addWidget(Callout(FIF.INFO, tr("仅供非商业使用"),
                             tr("本程序及其所用的鸟种识别模型与眼睛定位模型，均{x}。", x=b(tr("仅可用于非商业用途"))), "warn"))
        cl.addWidget(Callout(FIF.CODE, tr("开源许可"),
                             tr("BirdCull 以 {lic} 许可发布，与其使用的 Ultralytics YOLO11 一致；源代码随程序提供。",
                                lic=b("AGPL-3.0")), "info"))
        lay.addWidget(c)

        eye = "v3"
        try:
            import json
            from ..models import find_model_dir
            eye = json.loads((find_model_dir() / "eye_locator.json").read_text(encoding="utf-8")).get("name", eye)
        except Exception:
            pass
        c, cl = card(tr("组件与许可"), icon=FIF.LIBRARY)
        cl.addWidget(Table(
            [tr("组件"), tr("用途"), tr("来源与许可")],
            [[b(tr("YOLO11 分割模型")), tr("找出画面中的鸟、人和动物，统计鸟的数量"), tr("Ultralytics · AGPL-3.0")],
             [b(tr("BirdTrace 鸟种模型")), tr("识别鸟种，覆盖约 10,480 种"),
              tr("warden123 · CC BY-NC 4.0 · 仅限非商业使用")],
             [b(tr("眼睛定位模型 {v}", v=eye)), tr("定位眼睛与喙尖，测量头部清晰度"),
              tr("BirdCull 自行训练，以 ImageNet 预训练的 ResNet-50 为起点，来自 torchvision，BSD 许可。"
                 "训练数据为 CUB-200-2011、NABirds、宁夏野生鸟类细粒度图像数据集与 PASCAL-Part，均限非商业或研究用途")],
             [b(tr("鸟种名录与地区数据")), tr("按拍摄地区筛选鸟种，显示中英文鸟名"),
              tr("eBird · 康奈尔鸟类学实验室，适用 eBird API 使用条款；国界与省界来自 Natural Earth，属公有领域")],
             [b("ExifTool"), tr("读取相机、镜头、曝光参数与对焦点，写入星级、旗标与关键字"), tr("Phil Harvey · Artistic License / GPL")],
             *([] if MAC else [[b("ONNX Runtime · DirectML"), tr("在 AMD、Intel 等显卡上运行上述模型"),
                                tr("Microsoft · ONNX Runtime 为 MIT 许可；DirectML 依微软的再分发条款随程序提供")]]),
             [b(tr("OPPO Sans 4.0 字体")), tr("界面中文字体"), tr("OPPO 广东移动通信有限公司")],
             [b(tr("Geist 字体")), tr("界面西文与数字字体"), "Vercel"]],
            stretch=[2, 3, 5]))
        foot = subtle(CaptionLabel(
            tr("完整的许可条款见程序包内的 LICENSE 与 NOTICE.txt：在访达中按住 Control 点按 BirdCull，选择“显示包内容”，"
               "位于 Contents/Resources。") if MAC else tr("完整的许可条款见程序目录中的 LICENSE 与 NOTICE.txt。")))
        foot.setWordWrap(True)
        cl.addSpacing(4)
        cl.addWidget(foot)
        lay.addWidget(c)
        lay.addStretch(1)


def open_folder(path):
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QDesktopServices
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


ACCENT_LIGHT, ACCENT_DARK = "#4F46E5", "#4F46E5"  # interactive elements: indigo (Fluent lightens it in dark mode)


def apply_theme(i):
    """Light / dark / system theme, and the accent of buttons, switches, selections for it."""
    from PySide6.QtGui import QColor
    from qfluentwidgets import isDarkTheme, themeColor
    from . import info, ui
    setTheme([Theme.AUTO, Theme.LIGHT, Theme.DARK][int(i)])
    dark = isDarkTheme()
    setThemeColor(ACCENT_DARK if dark else ACCENT_LIGHT)
    ui.ACCENT["brand"] = QColor(themeColor())  # what Fluent draws with (in dark mode a lighter shade of the base)
    info.CURSOR.setRgb(*((129, 140, 248) if dark else (79, 70, 229)))  # the review page's selection frame


def restart():
    """Start a fresh BirdCull (packaged exe / app, or python + this script) and close this one."""
    from PySide6.QtCore import QProcess
    frozen = getattr(sys, "frozen", False)
    args = sys.argv[1:] if frozen else sys.argv
    bundle = Path(sys.executable).resolve().parents[2] if frozen and MAC else None
    if bundle is not None and bundle.suffix == ".app":
        # through Launch Services, so the new one is a proper app (Dock icon, menu bar), not a child process
        QProcess.startDetached("/usr/bin/open", ["-n", str(bundle), "--args", *args])
    else:
        QProcess.startDetached(sys.executable, args)
    QApplication.instance().quit()


RECENT_MAX = 10


def recent_row(it):
    """One row of the 最近打开 table: the same columns for every folder, and one status in words."""
    p = Path(it["path"])
    n, d = it.get("n"), it.get("delete")
    row = {"path": str(p), "name": p.name or str(p), "sub": str(p.parent) if p.name else "",
           "when": it.get("when") or "—", "n": f"{n:,}" if n is not None else "—",
           "delete": f"{d:,}" if d is not None else "—"}
    moved, pending, trash = it.get("moved", it.get("trash", 0)), it.get("pending"), it.get("trash", 0)
    if not p.is_dir():
        row["status"], tip = (tr("文件夹不存在"), "danger"), tr("该文件夹已被移动、改名或删除")
    elif not it.get("when"):
        row["status"], tip = (tr("已分析"), "neutral"), tr("分析结果已保存，尚未在确认页中打开")
    elif not moved:
        row["status"], tip = (tr("未应用"), "neutral"), tr("分析结果尚未应用，文件夹中的照片都在原位置")
    elif pending:
        row["status"] = (tr("待应用 {n} 张", n=f"{pending:,}"), "warn")
        tip = tr("已应用过更改；之后又有 {n} 张照片的调整尚未应用", n=f"{pending:,}")
    else:
        row["status"], tip = (tr("已应用"), "ok"), tr("更改已全部应用，{n} 张照片已移入待删文件夹", n=f"{trash:,}")
    row["tip"] = str(p) + "\n" + tip
    return row


def recent_list(settings):
    import json
    try:
        v = json.loads(settings.value("recent", "[]"))
        return [x for x in v if isinstance(x, dict) and x.get("path")]
    except Exception:
        return []


def remember(settings, root, result, pending=None):
    """Put the folder first in 最近打开, with what the review page shows of it (pending: photos with
    changes not applied yet, as the 应用更改 button counts them)."""
    import json
    import time
    from ..files import is_trash
    recs = result["records"]
    item = {"path": str(root), "when": time.strftime("%m-%d %H:%M"), "n": len(recs),
            "delete": sum(1 for r in recs if r.get("decision") == "delete"),
            "trash": sum(1 for r in recs if is_trash(r.get("moved"))),
            "moved": sum(1 for r in recs if r.get("moved"))}
    if pending is not None:
        item["pending"] = pending
    key = os.path.normcase(os.path.abspath(str(root)))
    rest = [x for x in recent_list(settings) if os.path.normcase(os.path.abspath(x["path"])) != key]
    settings.setValue("recent", json.dumps([item] + rest[:RECENT_MAX - 1], ensure_ascii=False))


class MainWindow(FluentWindow):
    def __init__(self):
        from .info import setup_app_font
        # before any widget, the window's own title bar and navigation too: one family list everywhere
        # (no Hei / Song mix in a label), OPPO Sans first when it is available
        setup_app_font(QApplication.instance())
        super().__init__()
        self.settings = QSettings(SETTINGS_NAME, SETTINGS_NAME)
        apply_theme(self.settings.value("theme", 0))
        self.setWindowTitle(APP_NAME)
        if ICON.exists():
            self.setWindowIcon(QIcon(str(ICON)))
        self.start = StartPage(self)
        self.review = ReviewPage(self)
        self.review.shown.connect(lambda root, res: remember(self.settings, root, res,
                                                             getattr(self.review, "apply_n", None)))
        self.settings_page = SettingsPage(self)
        self.about = AboutPage(self)
        self.addSubInterface(self.start, FIF.HOME, tr("开始"))
        self.addSubInterface(self.review, FIF.PHOTO, tr("确认"))
        self.addSubInterface(self.settings_page, FIF.SETTING, tr("设置"), NavigationItemPosition.BOTTOM)
        self.addSubInterface(self.about, FIF.INFO, tr("关于"), NavigationItemPosition.BOTTOM)
        self.navigationInterface.setExpandWidth(180)
        avail = QApplication.primaryScreen().availableGeometry()  # fit the screen at any display scaling
        w, h = min(1320, int(avail.width() * 0.9)), min(880, int(avail.height() * 0.9))
        self.resize(w, h)
        self.move(avail.x() + (avail.width() - w) // 2, avail.y() + (avail.height() - h) // 2)


def log_dir() -> Path:
    """%LOCALAPPDATA%\\BirdCull on Windows, ~/Library/Logs/BirdCull on macOS (where Console.app looks)."""
    if MAC:
        d = Path.home() / "Library" / "Logs" / APP_NAME
    else:
        d = Path(os.environ.get("LOCALAPPDATA", Path.home())) / APP_NAME
    d.mkdir(parents=True, exist_ok=True)
    return d


def _install_crash_log():
    """The packaged app has no console: write uncaught errors to error.log in log_dir()."""
    import traceback

    def hook(t, v, tb):
        with open(log_dir() / "error.log", "a", encoding="utf-8") as f:
            f.write("".join(traceback.format_exception(t, v, tb)) + "\n")
        sys.__excepthook__(t, v, tb)
    sys.excepthook = hook
    if sys.stdout is None:  # windowed exe: print() must not fail
        sys.stdout = sys.stderr = open(log_dir() / "output.log", "a", encoding="utf-8")


def selftest(folder):
    """BirdCull.exe --selftest <folder> (macOS: BirdCull.app/Contents/MacOS/BirdCull --selftest <folder>): analyse
    headless (checks models and libraries in a packaged build). Writes selftest.log in log_dir()."""
    from ..core import cache_dir, regroup, scan, summary
    out = log_dir() / "selftest.log"
    with open(out, "w", encoding="utf-8") as f:
        def log(s):
            f.write(s + "\n")
            f.flush()
        try:
            import torch
            log(f"torch {torch.__version__}, cuda {torch.cuda.is_available()}")
            from ..models import choose_backend
            b = choose_backend()
            log(f"backend {b}" + "".join(f"; {n}" for n in b.notes))
            root = Path(folder)
            source = "raw" if "--raw" in sys.argv else "jpg"
            scan(root, cache_dir(root), log=log, source=source)
            log(summary(regroup(root, cache_dir(root))))
            import json
            recs = json.loads((cache_dir(root) / "analysis.json").read_text(encoding="utf-8"))
            errs = [r for r in recs if r.get("status") == "error"]
            for r in errs[:5]:
                log(f"error: {r['path']}: {r.get('error')}")
            log("SELFTEST OK" if not errs else f"SELFTEST FAILED ({len(errs)} photos could not be analysed)")
        except Exception:
            import traceback
            log(traceback.format_exc())
            log("SELFTEST FAILED")
    _close_exiftool()
    _hard_exit(0)  # don't wait for CUDA / helper threads on the way out


def _hard_exit(code):
    """End the process at once, without unloading its DLLs.

    os._exit already skips Python's own shutdown, but on Windows it still unloads every DLL, and there Qt's
    leftover global objects call back into PySide6: about one close in twenty crashed in
    shiboken6.cp39-win_amd64.dll (access violation, offset 0x20360 in the Windows event log), after the window,
    exiftool and the settings were all closed. TerminateProcess skips that step; logs are flushed first."""
    for f in (sys.stdout, sys.stderr):
        try:
            if f is not None:
                f.flush()
        except Exception:
            pass
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes
        k = ctypes.windll.kernel32
        # typed: untyped, the pseudo-handle -1 goes in as a 32-bit int and the call fails (invalid handle)
        k.GetCurrentProcess.restype = wintypes.HANDLE
        k.TerminateProcess.argtypes = (wintypes.HANDLE, wintypes.UINT)
        k.TerminateProcess.restype = wintypes.BOOL
        k.TerminateProcess(k.GetCurrentProcess(), code & 0xFFFFFFFF)
    os._exit(code)  # not Windows, or TerminateProcess failed


def _close_exiftool():
    try:
        from .. import exiftool
        exiftool.close()
    except Exception:
        pass


def main():
    _install_crash_log()
    if "--selftest" in sys.argv:
        selftest(sys.argv[sys.argv.index("--selftest") + 1])
        return
    os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "1")
    from .. import i18n
    settings = QSettings(SETTINGS_NAME, SETTINGS_NAME)
    i18n.set_lang(settings.value("language", "auto"))
    # interface size (设置 → 文字大小): Qt scales everything (text, thumbnails, spacing) by this on top of the
    # Windows display scaling. Always set, so a restart does not inherit the previous size from this process
    os.environ["QT_SCALE_FACTOR"] = f"{ui_scale(settings):g}"
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.aboutToQuit.connect(_close_exiftool)  # the persistent exiftool process must not outlive the app
    w = MainWindow()
    w.show()
    code = app.exec()
    _close_exiftool()
    w.settings.sync()
    _hard_exit(code)


if __name__ == "__main__":
    main()
