"""English interface text: {Chinese source text: English}. Placeholders in braces must match."""

EN = {
    # ---------- analysis / files ----------
    "RAW 文件里没有找到内嵌 JPEG": "No embedded JPEG found in the RAW file",
    "  {done}/{total}  {rate} 张/秒": "  {done}/{total}  {rate} photos/s",
    "  鸟种 {done}/{total}  {rate} 张/秒": "  species {done}/{total}  {rate} photos/s",
    "{n} 张照片不在分析时的位置，可能被别的软件移走或改了名，它们和同名文件都没有移动{hint}。例如 {f}":
        "{n} photos are no longer where they were analysed (another program may have moved or renamed them); "
        "they and their companion files were left alone{hint}. For example {f}",
    "人和动物分成 {g} 组，保留 {keep}（移到 {nonbird}），待删 {delete}；":
        "people and animals in {g} groups: keep {keep} (to {nonbird}), delete {delete}; ",
    "共 {n} 张：鸟片分成 {g} 组，保留 {keep}，待删 {delete}；":
        "{n} photos: birds in {g} groups, keep {keep}, delete {delete}; ",
    "找到 {n} 张 {kind}": "Found {n} {kind} files",
    "模型目录: {d}  设备: {dev}": "Models: {d}  Device: {dev}",
    "没有主体的画面 {n}（移到 {nonbird}）；拿不准 {u}（原地不动）":
        "no subject {n} (to {nonbird}); unsure {u} (left in place)",
    "识别鸟种：{n} 张（之前分析过的照片只补这一步）":
        "Identifying species: {n} photos (photos analysed before only get this step)",
    "需要分析 {n} 张（其余 {m} 张用缓存）": "{n} photos to analyse ({m} from the cache)",
    "（这个文件夹被 SuperPicky 整理过，重新分析时可以先放回原位）":
        " (SuperPicky has organized this folder; put the files back first when you analyse it again)",
    "{f}: 原位置已有同名文件，跳过": "{f}: a file with that name is already in the original place, skipped",
    "{f}: 原名已被占用，跳过": "{f}: the original name is taken, skipped",
    "{f}: 已有同名文件 {name}，跳过": "{f}: {name} already exists, skipped",
    "{f}: 已有同名文件，跳过": "{f}: a file with that name already exists, skipped",
    "{f}: 找不到，跳过": "{f}: not found, skipped",
    "没有可撤销的改名记录": "Nothing to undo: no renames recorded",
    "没有可撤销的移动记录": "Nothing to undo: no moves recorded",
    "对焦点：{found}/{n} 张读到相机对焦位置": "Focus points: read the camera's focus point for {found}/{n} photos",
    "没找到 exiftool，跳过对焦点读取": "exiftool not found, focus points skipped",
    "找不到模型文件 {f}。请先运行 python -m birdcull setup 下载，或用 --models 指定模型文件夹":
        "Model file {f} not found. Run python -m birdcull setup to download it, or point --models to a model folder",
    "找不到眼睛模型 {p}": "Eye model {p} not found",
    # reasons shown for deleted photos
    "主体明显比组内最好的糊": "Subject clearly softer than the group's best",
    "排名在保留比例之外": "Ranked below the share kept per group",
    "曝光失败（组内有曝光正常的）": "Exposure failed (the group has a well-exposed frame)",
    "眼睛和鸟身都明显比组内最好的糊": "Eye and body both clearly softer than the group's best",
    "鸟身明显比组内最好的糊": "Body clearly softer than the group's best",
    "眼睛和鸟身都明显比组内拍同一只鸟最清楚的那张糊":
        "Eye and body both clearly softer than the group's sharpest frame of the same bird",
    "鸟身明显比组内拍同一只鸟最清楚的那张糊": "Body clearly softer than the group's sharpest frame of the same bird",
    # species / regions
    "不限地区": "Any region",
    "自动（照片 GPS）": "Automatic (photo GPS)",
    "鸟种不确定": "Species uncertain",
    "人": "Person",
    "动物": "Animal",
    "无鸟画面": "No bird",

    # ---------- workers ----------
    "CPU（没有可用的 NVIDIA 显卡，分析会慢很多）": "CPU (no usable NVIDIA graphics card, analysis is much slower)",
    "GPU：{name}": "GPU: {name}",
    "GPU（DirectML）：{name}": "GPU (DirectML): {name}",
    "GPU：Apple 芯片（Metal）": "GPU: Apple silicon (Metal)",
    "CPU · Apple 芯片的 GPU 未通过运算校验，因此使用处理器":
        "CPU · the Apple silicon GPU failed its accuracy check, so the processor is used",
    "CPU · 这台电脑的显卡比处理器慢，因此使用处理器": "CPU · this PC's graphics chip is slower than its processor, so the processor is used",
    "CPU · 未检测到可用的显卡，分析速度会明显降低": "CPU · no usable graphics card found; analysis will be considerably slower",
    "已放回 {n} 个文件": "Put back {n} files",
    "无法检测（{e}）": "Could not detect ({e})",
    "正在分组…": "Grouping…",
    "正在把 SuperPicky 整理过的照片放回原位…": "Putting the files SuperPicky organized back in place…",
    "，{k} 个出错（如 {e}）": ", {k} failed (e.g. {e})",

    # ---------- start page ----------
    "BirdCull 的分析结果和你手动改的去留都是按照片原来的位置记的，建议先把它们放回原位"
    "（文件名也改回原样，SuperPicky 写进照片的评分保留）。":
        "BirdCull's analysis and your manual keep/delete changes are recorded by each photo's original place, "
        "so putting them back first is recommended (original file names restored; the ratings SuperPicky wrote "
        "into the photos are kept).",
    "RAW（内嵌预览）": "RAW (embedded preview)",
    "{n} 张新照片还没分析": "{n} new photos not analysed yet",
    "{n} 张鸟片还没识别鸟种（约 {m} 分钟）": "species of {n} bird photos not identified yet (about {m} min)",
    "只删明显失败的：组内比最好的那张明显糊或曝光失败的才删。每组保留前 N%：按组内排名只留前面的。":
        "Only clear failures: delete a photo only when it is clearly blurrier than the group's best, or badly "
        "exposed. Keep top N%: keep only the best-ranked photos of each group.",
    "上次打开 {when} · {n} 张 · 删 {d}": "last opened {when} · {n} photos · delete {d}",
    "不放回的话，这些照片会被当成新照片重新分析，之前手动改的去留对它们不起作用。":
        "If you don't, these photos are analysed again as new ones and your earlier manual changes won't apply to them.",
    "不放回，直接分析": "Don't, just analyse",
    "不补的话先打开已有的结果：": "Otherwise the existing results open as they are: ",
    "新照片不出现在确认页": "new photos are not shown",
    "没识别鸟种的照片分组时不按鸟种分开，也不会按鸟种分文件夹":
        "photos without species are neither separated by species when grouping nor sorted into species folders",
    "{n} 张鸟片还没检查是不是真的鸟（约 {m} 分钟）": "{n} bird photos not checked yet for being really birds (about {m} min)",
    "被误认成鸟的松鼠、昆虫、树叶不会标出来": "squirrels, insects or leaves taken for birds are not flagged",
    "；": "; ",
    "。": ".",
    "也可以把文件夹直接拖进这个窗口。子文件夹会一起扫描。": "You can also drop a folder onto this window. Sub-folders are included.",
    "BirdCull 以 AGPL-3.0 发布（它使用的 Ultralytics YOLO11 是 AGPL-3.0），源代码随程序提供。受 SuperPicky 启发。\n"
    "YOLO11 分割模型（Ultralytics，AGPL-3.0）；BirdTrace 鸟种模型（warden123，CC BY-NC 4.0，仅限非商业使用）；"
    "鸟种分类和各地区鸟种名录来自 eBird（康奈尔鸟类学实验室，eBird API 使用条款适用），国界省界来自 Natural Earth；"
    "ExifTool（Phil Harvey）；眼睛模型由 BirdCull 训练，训练数据含 NABirds（仅限非商业使用）、"
    "宁夏野生鸟类细粒度图像数据集与 PASCAL-Part（这一版的眼睛模型从 SuperPicky 关键点模型的骨干权重开始训练）。整个程序仅供非商业使用。":
        "BirdCull is released under AGPL-3.0 (the Ultralytics YOLO11 it uses is AGPL-3.0); the source code comes "
        "with the program. Inspired by SuperPicky.\n"
        "YOLO11 segmentation model (Ultralytics, AGPL-3.0); BirdTrace species model (warden123, CC BY-NC 4.0, "
        "non-commercial use only); species taxonomy and regional species lists from eBird (Cornell Lab of "
        "Ornithology, eBird API Terms of Use apply), borders from Natural Earth; ExifTool (Phil Harvey); the eye "
        "model was trained by BirdCull on data including NABirds (non-commercial use only), the Ningxia wild bird "
        "fine-grained image dataset and PASCAL-Part (this version of the eye model started from the backbone "
        "weights of SuperPicky's keypoint model). The whole program is for non-commercial use only.",
    "先打开已有结果": "Open existing results",
    "分析哪种文件": "Files to analyse",
    "分析失败": "Analysis failed",
    "分析过": "analysed",
    "删片方式": "Culling mode",
    "只删明显失败的": "Only clear failures",
    "只拍 RAW 的话选 RAW：用 RAW 里内嵌的 JPEG 预览分析，不需要先导出 JPG。同名的另一种文件会跟着一起移动。":
        "If you shoot RAW only, choose RAW: the JPEG preview embedded in each RAW is analysed, no need to export "
        "JPGs first. Files with the same name (the other format, XMP …) always move together.",
    "外观": "Appearance",
    "大多数重复照片都会留下，只删比组内最好那张明显更糊、或曝光严重失败的。":
        "Most duplicates are kept; only frames clearly softer than the group's best, or badly exposed, are deleted.",
    "已分析 {done} / {total} 张": "Analysed {done} / {total} photos",
    "开始": "Start",
    "开始分析": "Analyse",
    "打开所选": "Open selected",
    "把相似的鸟片分成一组，组内比较锐度，帮你挑出可以删的照片。移走的照片随时可以撤销。":
        "Groups similar bird photos, compares sharpness within each group and picks the ones you can delete. "
        "Every move can be undone.",
    "拍摄地区": "Region",
    "改了以后重新打开 BirdCull 生效。": "Takes effect when BirdCull is opened again.",
    "放回原位再分析": "Put back, then analyse",
    "文件夹不在了": "Folder no longer exists",
    "文件夹不存在": "Folder does not exist",
    "最近打开（双击或回车直接进确认页，不用重新分析）": "Recent (double-click or Enter opens the review page, no new analysis)",
    "有 {n} 个文件被 SuperPicky 移进了星级或鸟种子文件夹。": "SuperPicky has moved {n} files into rating or species sub-folders.",
    "模型文件夹：{d}": "Model folder: {d}",
    "正在准备（第一次要加载模型，约十几秒）…": "Getting ready (loading the models takes ten seconds or so the first time)…",
    "正在打开…": "Opening…",
    "正在检测…": "Detecting…",
    "每组保留 {p}%": "Keep {p}% per group",
    "每组保留前 N%": "Keep top N%",
    "每组按排名只留前 N%（至少 1 张），其余待删。": "Each group keeps only its top N% by rank (at least 1); the rest are deleted.",
    "没有找到模型文件": "Model files not found",
    "浅色": "Light",
    "深色": "Dark",
    "照片文件夹": "Photo folder",
    "现在补上": "Do it now",
    "确认": "Review",
    "立即重新打开": "Restart now",
    "必选。认鸟种时只在这个地区有记录的鸟里选；照片带 GPS 时可以选“自动”":
        "Required. Species are chosen among birds recorded in this region; “Automatic” works when photos have GPS",
    "请选择拍摄地区": "Choose a region…",
    "请先选择拍摄地区": "Choose the region first",
    "认鸟种时只在这个地区有记录的鸟里选；不选的话按全世界的鸟认，错得多。":
        "Species are chosen among birds recorded there; without a region they are chosen among all the world's "
        "birds, with many more mistakes.",
    "照片没有 GPS 位置": "The photos have no GPS position",
    "“自动”要靠照片里的 GPS 判断拍摄地区，这个文件夹的照片没有 GPS。请在“拍摄地区”里选拍照的地方（省份或国家）。":
        "“Automatic” finds the region from the photos' GPS, and the photos in this folder have none. Choose "
        "where they were taken (a province or a country) under Region.",
    "去选择": "Choose",
    "选好拍摄地区后再打开。": "Choose the region, then open the folder again.",
    "设置与关于": "Settings & About",
    "跟随系统": "System",
    "运行环境": "Environment",
    "还有没做完的分析": "Analysis not complete",
    "这个文件夹分析过：删片方式已改成上次确认时用的设置。": "This folder was analysed before: the culling mode is set to what you used last time.",
    "这个文件夹被 SuperPicky 整理过": "SuperPicky has organized this folder",
    "这个文件夹还没分析过：点“开始分析”。": "This folder has not been analysed yet: press “Analyse”.",
    "这个文件夹里有 {todo}。现在补上吗？只做缺的部分。": "This folder has {todo}. Complete it now? Only the missing part is done.",
    "选择…": "Browse…",
    "选择一个文件夹…": "Choose a folder…",
    "选择照片文件夹": "Choose a photo folder",
    "（已移走 {n}）": " ({n} moved)",
    "（文件夹不在了）": " (folder no longer exists)",
    "，": ", ",

    # ---------- review page ----------
    "  主体 {b}": "  Subject {b}",
    "  身 {b}": "  Body {b}",
    "{name}（{n} 张）": "{name} ({n})",
    "{n} 张": "{n} photos",
    "{n} 张照片，改名 {k} 个文件": "{n} photos, {k} files renamed",
    "{what}（{n} 张）": "{what} ({n} photos)",
    "· {n} 张保留的人和动物照片、没有主体的画面 → {f}": "· {n} kept people/animal photos and frames without a subject → {f}",
    "· {n} 张保留的鸟片 → 按鸟种放进 {k} 个文件夹（鸟种不确定的留在原处）":
        "· {n} kept bird photos → into {k} species folders (uncertain species stay where they are)",
    "· {n} 张待删照片 → {f}": "· {n} photos to delete → {f}",
    "· {n} 张改成“留”的照片 → 放回原处": "· {n} photos changed to “keep” → back to where they were",
    "·已归类": " · sorted",
    "·已移走": " · moved",
    "·待放回": " · to restore",
    "·待移": " · to move",
    "·手动": " · manual",
    "。地区（自动）：{r}": ". Region (automatic): {r}",
    "。已经移走 {n} 张，移走的照片也能改，改完点“应用更改”":
        ". {n} photos moved already; they can still be changed, then press “Apply changes”",
    "。还没识别鸟种：在“开始”里对这个文件夹点“开始分析”补上":
        ". Species not identified yet: press “Analyse” for this folder on the Start page",
    "人/动物": "Person/animal",
    "会标为精选：{n} 张": "Would mark as picks: {n} photos",
    "保留的按鸟种分文件夹": "Sort kept photos by species",
    "全部": "All",
    "共 {n} 张照片、{f} 个文件（连同 RAW / XMP 等同名文件）：": "{n} photos, {f} files (with their RAW / XMP / … companions):",
    "出错了": "Something went wrong",
    "删": "Delete",
    "删除原因：": "Why delete: ",
    "取消": "Cancel",
    "只看有删的组": "Only groups with deletes",
    "和上一组合并": "Merge with the previous group",
    "和下一组合并": "Merge with the next group",
    "在“开始”里选择文件夹并开始分析。": "Choose a folder on the Start page and analyse it.",
    "地区": "Region",
    "头 ?": "Head ?",
    "头 {v}": "Head {v}",
    "已应用": "Applied",
    "已撤销": "Undone",
    "已撤销精选": "Picks undone",
    "已标为精选": "Marked as picks",
    "应用": "Apply",
    "应用更改": "Apply changes",
    "应用更改时放进 {f} 文件夹": "Goes into the {f} folder on “Apply changes”",
    "在你自己建的 {f} 文件夹里：应用更改不移动它、不改星级（手动改成删才移到 {trash}）":
        "In your own folder {f}: “Apply changes” leaves it and its stars alone (only a manual delete moves it to {trash})",
    "应用更改（{n} 张）": "Apply changes ({n})",
    "拿不准：不评分，留在原处（可能是没认出来的鸟）": "Unsure: not ranked, left in place (possibly birds that were not recognised)",
    "撤销上次应用": "Undo last apply",
    "撤销所有手动分组": "Undo all manual grouping",
    "撤销精选": "Undo picks",
    "改回原名 {n} 个文件": "{n} files renamed back",
    "方向键选 · 空格大图 · 回车留 · X 删 · N 不是鸟 · Tab 换组 · 右键改分组":
        "Arrows select · Space view · Enter keep · X delete · N not a bird · Tab next group · right-click to regroup",
    # ---------- "maybe not a bird" ----------
    "你标成了“不是鸟”：和动物一起分组（N 或右键改回）":
        "You marked this as not a bird: grouped with the animals (N or right-click to undo)",
    "可能不是鸟：BirdTrace 的答案很分散，最像的 {k} 种加起来只有 {p}%（N 或右键确认）":
        "Maybe not a bird: BirdTrace's answer is spread out, its {k} likeliest species add up to only {p}% "
        "(N or right-click to confirm)",
    "   ⚠ 可能不是鸟（N 标为不是鸟）": "   ⚠ maybe not a bird (N: not a bird)",
    "可能不是鸟": "Not a bird?",
    "⚠ 可能不是鸟（{n} 张）": "⚠ Maybe not birds ({n} photos)",
    "。有 {n} 张可能不是鸟：在“鸟种”里选“可能不是鸟”逐张看，不是鸟的按 N":
        ". {n} photos may not be birds: pick “Maybe not birds” under Species and press N on those that aren't",
    "。标成不是鸟的 {n} 张和动物一起分组": ". The {n} photos marked as not birds are grouped with the animals",
    "不是鸟（N）": "Not a bird (N)",
    "是鸟，不用再提示": "It is a bird, stop asking",
    "这一组都不是鸟（{n} 张）": "None of this group are birds ({n} photos)",
    "是鸟，改回去（N）": "It is a bird after all (N)",
    "这一组都改回鸟（{n} 张）": "This whole group is birds after all ({n} photos)",
    "标为精选": "Mark as picks",
    "欠曝 {p}%": "Underexposed {p}%",
    "没有主体": "No subject",
    "没有主体的画面": "No subject",
    "拿不准": "Unsure",
    "没有主体的画面：不评分，移动时放进 {f}（风景、植物等）": "No subject: not ranked, moved to {f} (landscapes, plants …)",
    "没有要应用的更改": "No changes to apply",
    "没有需要删除的组": "No groups with photos to delete",
    "没认出鸟": "No bird found",
    "照片没有 GPS，按全世界的鸟识别。在“地区”里选拍摄地，鸟种会准很多":
        "the photos have no GPS, so species are identified among all the world's birds. Choose where you took "
        "them under Region for much better species",
    "现在在 {f} 里": "Now in {f}",
    "留": "Keep",
    "移动了 {n} 个文件": "Moved {n} files",
    "第 {g} 组{kind} · {n} 张 · 留 {k} · 删 {d}": "Group {g}{kind} · {n} photos · keep {k} · delete {d}",
    "精选": "Picks",
    "精选…": "Picks…",
    "给精选照片（金色星标：每组最清楚的几张，或你按 F 标的）\n在文件名后加 “{tag}”（RAW 等同名文件一起改，不移动文件）。":
        "Picks (gold star: the sharpest few of each group, or the ones you marked with F)\n"
        "get “{tag}” added to their file names (RAW and other companions too; nothing is moved).",
    "读取失败": "Could not read",
    "跳过": "Skip",
    "过曝 {p}%": "Overexposed {p}%",
    "还原了 {n} 个文件": "Restored {n} files",
    "还没有分析结果": "No results yet",
    "这张单独成组": "Put this photo in its own group",
    "随时可以用“撤销上次应用”整批还原。": "“Undo last apply” reverses the whole batch at any time.",
    # ---------- star ratings for Lightroom ----------
    "写入星级": "Write star ratings",
    "应用更改时写入星级，Lightroom 等软件导入时能读到：\n精选 5 星，其余保留的鸟片 4 星，待删、非鸟、拿不准的不打星。\n"
    "RAW 写进旁边的 .xmp，JPG 写进文件本身（不改画面）。":
        "Apply changes also writes star ratings that Lightroom and similar apps read on import:\n"
        "picks 5 stars, other kept bird photos 4 stars, photos to delete, non-birds and unsure ones none.\n"
        "RAW: in the .xmp next to it; JPG: inside the file (the image itself is not changed).",
    "星级：5 星（精选）": "Rating: 5 stars (pick)",
    "星级：{n} 星": "Rating: {n} stars",
    "· 写入星级：": "· Star ratings: ",
    "精选 {n} 张 5 星": "5 stars for {n} picks",
    "保留的鸟片 {n} 张 4 星": "4 stars for {n} kept bird photos",
    "{n} 张不打星（原来有星的清掉）": "no stars for {n} photos (existing stars cleared)",
    "，写入星级 {n} 个文件": ", star ratings written to {n} files",
    "{f}: 星级没写进去": "{f}: star rating not written",
    "{f}: 找不到，星级没有改回": "{f}: not found, star rating not restored",
    "{f}: 星级没有改回": "{f}: star rating not restored",
    "没找到 exiftool，没有写入星级": "exiftool not found, no star ratings written",
    "没找到 exiftool，星级没有改回": "exiftool not found, star ratings not restored",
    "鸟种": "Species",
    "鸟种：": "Species: ",
    "鸟置信度低": "Low bird confidence",
    "（其次 {name} {p}%）": " (next: {name} {p}%)",
    "（只比主体锐度）": " (subject sharpness only)",
    "（手动改过）": "(changed by hand)",
    "，{n} 个失败": ", {n} failed",
    "；{e}": "; {e}",

    # ---------- live view while analysing / focus peaking ----------
    "分析完的照片会显示在这里": "Photos appear here as they are analysed",
    "蓝圈＝眼睛": "blue circle = eye",
    "红十字＝相机对焦点": "red cross = camera focus point",
    "相机没记录对焦点：黄色是按画面估计的合焦位置": "no focus point recorded by the camera: yellow = in focus (estimated from the picture)",
    "相机没记录对焦点，画面里也找不到明显合焦的地方": "no focus point recorded by the camera, and nothing in the picture is clearly in focus",
    "黄色＝按画面估计的合焦位置（P 关闭）": "Yellow = in focus, estimated from the picture (P to turn off)",
    "已关闭合焦高亮": "Focus highlight off",
    "画面里找不到明显合焦的地方": "Nothing in the picture is clearly in focus",

    # ---------- viewer ----------
    "回到{g}": "Back to {g}",
    "已经是最后一张": "This is the last photo",
    "已经是第一张": "This is the first photo",
    "第 {n} 组": "Group {n}",
    "进入{g}": "Entering {g}",
    "适合窗口": "Fit",
    # species fixes (改鸟种)
    "（你改的，原识别为 {name}）": " (changed by you, identified as {name})",
    "鸟种名": "Species name",
    "确定": "OK",
    "改鸟种…": "Change species…",
    "把这个文件夹里认成这个鸟种的照片都改成另一个鸟种，或者给它换个名字":
        "Change every photo in this folder identified as this species to another species, or rename it",
    "改鸟种：{name}": "Change species: {name}",
    "这个文件夹里认成它的 {n} 张照片：\n填鸟种表里的鸟种（中文或英文名），就都改成那个鸟种；\n填别的名字，鸟种不变，只改显示和文件夹用的名字。":
        "{n} photos in this folder are identified as this species.\nEnter a species from the list (English or "
        "Chinese name) to change them all to it;\nenter any other name to keep the species and only change the "
        "name shown and used for its folder.",
    "恢复模型识别": "Back to the model's answer",
    "鸟种表里没有这个名字：鸟种不变，只把名字改成“{t}”":
        "Not a species in the list: the species stays, only its name becomes \u201c{t}\u201d",
    "都改成鸟种：{name}": "All become: {name}",
    # flocks (several birds in the frame: grouped by picture and time, not by species)
    "其中多只鸟的画面（鸟群）{f} 组 {n} 张，按画面和拍摄时间分组、不分鸟种；":
        "of these, frames with several birds (flocks): {f} groups, {n} photos, grouped by picture and time, "
        "not by species; ",
    "鸟群：画面里有好几只鸟，鸟种只作参考；按画面和拍摄时间分组（右键可改）":
        "Flock: several birds in the frame, the species is only a hint; grouped by picture and time "
        "(right-click to change)",
    "鸟群（{n} 张）": "Flocks ({n} photos)",
    "{n} 张有好几只鸟的照片还没逐只识别鸟种（约 {m} 分钟）":
        "{n} photos with several birds whose birds were not identified one by one (about {m} min)",
    "鸟种混杂的鸟群认不出来，可能被分进认错的鸟种组":
        "mixed-species flocks are not recognised and may land in groups of a wrongly named species",
    "鸟群（不分鸟种）": "Flock (any species)",
    "不是鸟群，按鸟种分组": "Not a flock: group by species",
    "算作鸟群（不分鸟种）": "Count as a flock (any species)",
    "这一组都不是鸟群（{n} 张）": "None of this group are flocks ({n} photos)",
    "这一组都算作鸟群（{n} 张）": "Count this whole group as flocks ({n} photos)",
    "。鸟群在“鸟种”里选“鸟群”查看，分错的右键改":
        ". To see the flocks choose “Flocks” under Species; right-click a photo put there wrongly",
    # ---- 2026-11-28 redesign: tiles, detail panel, big view, live view ----
    " · {r} 张/秒 · 还剩约 {m}": " · {r} photos/s · about {m} left",
    " · 曝光补偿 {ev}": " · exposure compensation {ev}",
    " · 精选 {p}": " · picks {p}",
    "{name}  把握 {p}%": "{name}  {p}% sure",
    "{name}组": "{name}",
    "{n} 分钟": "{n} min",
    "{n} 张 · 留 {k} · 删 {d}": "{n} photos · keep {k} · delete {d}",
    "{n} 张可能不是鸟（不是鸟按 N）": "{n} photos may not be birds (N if not)",
    "★ 精选": "★ Pick",
    "不到 1 分钟": "under a minute",
    "严重欠曝": "Very dark",
    "严重过曝": "Very blown",
    "中": "medium",
    "为什么删": "Why delete",
    "主体 {p}%": "Subject {p}%",
    "主体占比": "Subject size",
    "人和动物": "People & animals",
    "人和动物 {n}": "people & animals {n}",
    "你手动标的删。": "You marked it to delete.",
    "保留的鸟片按鸟种分文件夹": "Sort kept birds into species folders",
    "信息": "Info",
    "关闭": "Close",
    "分完组再和同组的照片比": "compared with its group after grouping",
    "删 {n}": "delete {n}",
    "删（X）": "Delete (X)",
    "到目前为止": "So far",
    "只有保留的鸟片能标精选": "Only kept bird photos can be picks",
    "合焦区域": "In focus",
    "回车 留 · X 删 · F 精选 · 空格 大图 · 方向键选 · Tab 换组 · N 不是鸟 · I 收起面板 · 右键改分组":
        "Enter keep · X delete · F pick · Space big view · arrows move · Tab next group · N not a bird · "
        "I hide panel · right-click to regroup",
    "大": "large",
    "头部 {e}": "Head {e}",
    "头部比本组最好的低 {e}，鸟身比本组最好的低 {b}；两项都差 {g} 以上（约多糊 2 像素）才算明显失败。":
        "Head {e} and bird {b} behind the group's best; a clear failure needs both {g} or more behind "
        "(about 2 pixels more blur).",
    "对焦点": "AF point",
    "对焦点不在鸟上": "AF point off the bird",
    "对焦点在头部": "AF point on the head",
    "对焦点在鸟框里、不在鸟上": "AF point in the bird's box, not on the bird",
    "对焦点在鸟身上": "AF point on the bird",
    "小": "small",
    "已移走 {n} 张": "{n} photos moved",
    "应用时写入星级": "Write star ratings when applying",
    "很小": "tiny",
    "找到": "Found",
    "找到（蓝圈，把握 {p}%）": "Found (blue circle, {p}% sure)",
    "把握 {p}%": "{p}% sure",
    "拍摄地区 {r}": "region {r}",
    "拍摄地区：只在这里有记录的鸟里认鸟种": "Region: species are chosen only among birds recorded there",
    "拿不准 {n}": "unsure {n}",
    "换张": "Photo",
    "排名分": "Ranking score",
    "排名分 {s}": "Score {s}",
    "排名在保留比例之外（每组保留前 N%）。": "Ranked outside the share kept (keep top N% per group).",
    "新": "new",
    "明显糊": "Blurred",
    "暗部偏多": "Dark",
    "曝光": "Exposure",
    "曝光正常": "Exp. OK",
    "曝光项 {v}（过曝、死黑扣分，亮一些的略加分）":
        "Exposure term {v} (blown or crushed pixels cost points, a brighter frame gains a little)",
    "更多": "More",
    "本组 #{k} · 100%": "Group #{k} · 100%",
    "本组最大 {p}%": "group's largest {p}%",
    "本组最清楚": "Sharpest",
    "本组最清楚 #{k} · 100%": "Sharpest #{k} · 100%",
    "本组最清楚的 {ref}：{v}": "sharpest {ref}: {v}",
    "标成不是鸟的 {n} 张和动物一起分组": "{n} marked as not birds are grouped with the animals",
    "标记": "Marks",
    "没找到": "Not found",
    "没找到眼睛，鸟身比本组最好的低 {b}（差 {g} 以上算明显失败，约多糊 3 像素）。":
        "No eye found; the bird is {b} behind the group's best ({g} or more is a clear failure, about 3 "
        "pixels more blur).",
    "清晰度": "Sharpness",
    "清楚": "Sharp",
    "照片没有 GPS，按全世界的鸟识别：在“地区”里选拍摄地":
        "The photos have no GPS, so species are chosen among the world's birds: pick the region",
    "留 {n}": "keep {n}",
    "留（回车）": "Keep (Enter)",
    "相机对焦点": "Camera AF point",
    "相机没记录对焦点": "No AF point recorded",
    "看大图（空格）": "Big view (Space)",
    "眼睛": "Eye",
    "眼睛可见": "Eye visible",
    "移走的照片也能改，改完点“应用更改”。可能不是鸟的照片：在“鸟种”里选“可能不是鸟”逐张看。鸟群：在“鸟种”里选“鸟群”，分错的右键改。":
        "Moved photos can still be changed; then click “Apply changes”. Photos that may not be birds: choose "
        "“Maybe not birds” under Species. Flocks: choose “Flocks” under Species; right-click to fix one.",
    "稍软": "Soft",
    "空格": "Space",
    "第 {g} 组": "Group {g}",
    "第 {i} / {n} 张": "photo {i} / {n}",
    "精选 / 取消精选（F）": "Pick / unpick (F)",
    "精选 {n}": "picks {n}",
    "组内 #{k} / {n}": "#{k} of {n} in group",
    "组内比较，0–1": "within the group, 0–1",
    "绿线＝鸟的轮廓": "green = the bird's outline",
    "过曝 {o}% · 死黑 {u}%": "blown {o}% · crushed {u}%",
    "还没识别鸟种：在“开始”里对这个文件夹点“开始分析”补上":
        "Species not identified yet: on Start, click “Analyse” for this folder",
    "这张 · 100%": "This photo · 100%",
    "这张 · 头部 100%": "This photo · head 100%",
    "这张的情况": "This photo",
    "锐度": "Sharpness",
    "高光过曝": "Blown",
    "鸟 {p}%": "Bird {p}%",
    "鸟片": "Birds",
    "鸟片 {g} 组": "{g} bird groups",
    "鸟群在“鸟种”里选“鸟群”查看": "choose “Flocks” under Species to see the flocks",
    "鸟身 {b}": "Bird {b}",
    "鸟身占比": "Bird size",
    "鸟身大小": "Bird size",
    "（没读到相机信息）": "(no camera information)",
    "（等效 {f}mm）": " ({f}mm equiv.)",
    # ---- 2026-11-28: culling modes renamed, share typed in
    "只删废片：和组内最好的那张比，明显糊或曝光失败的才删。按比例保留：每组按排名留下你设的比例。":
        "Rejects only: delete a photo only when it is clearly blurrier than the group's best or badly exposed. "
        "Keep a share: keep the share you set of each group, best-ranked first.",
    "只删废片": "Rejects only",
    "按比例保留": "Keep a share",
    "每组保留": "Keep per group",
    "每组按排名留下前 {p}%（至少 1 张），其余待删。比例可以直接输入。":
        "Each group keeps its best-ranked {p}% (at least one); the rest are deleted. Type the share in.",
    "大多数重复照片都会留下，只删比组内最好那张明显更糊、或曝光严重失败的废片。":
        "Most duplicates are kept; only rejects clearly softer than the group's best, or badly exposed, are deleted.",
    "头部比本组最好的低 {e}，鸟身比本组最好的低 {b}；两项都差 {g} 以上（约多糊 2 像素）才算废片。":
        "Head {e} and bird {b} behind the group's best; a reject needs both {g} or more behind "
        "(about 2 pixels more blur).",
    "没找到眼睛，鸟身比本组最好的低 {b}（差 {g} 以上算废片，约多糊 3 像素）。":
        "No eye found; the bird is {b} behind the group's best ({g} or more makes a reject, about 3 "
        "pixels more blur).",
    "排名在保留比例之外（按比例保留）。": "Ranked outside the share kept (keep a share).",
    "适合窗口 / 100%": "Fit / 100%",
    "缩放": "Zoom",
    "移动": "Pan",
    "收起照片信息（I）": "Hide photo info (I)",
    "展开照片信息（I）": "Show photo info (I)",
    "{n} 张鸟片还没数过画面里有几只鸟、有没有狗猫（约 {m} 分钟）":
        "{n} bird photos not yet checked for how many birds they hold and for dogs or cats (about {m} min)",
    "大群的鸟浪可能认不成鸟群，被当成鸟的狗、猫不会自动排除":
        "big flocks may not be recognised as flocks, and dogs or cats taken for birds are not taken out",
    "识别模型看到的是{a}（把握 {p}%），比看成鸟更有把握": "the detector sees a {a} ({p}% sure), surer than of a bird",
    "鸟种模型的答案很分散，不像任何一种鸟": "the species model's answer is spread out: it looks like no bird in particular",
    "自动判为不是鸟：{why}。和动物一起分组（N 或右键改回鸟）":
        "Taken for not a bird: {why}. Grouped with the animals (N or right-click: it is a bird)",
    "自动判为不是鸟": "Not a bird?",
    "猫": "cat", "狗": "dog", "马": "horse", "羊": "sheep", "牛": "cow", "象": "elephant", "熊": "bear",
    "斑马": "zebra", "长颈鹿": "giraffe",
    # ---- 2026-11-28: formal wording throughout, settings page, dialogs
    "   ⚠ 可能不是鸟（按 N 标记）": "   ⚠ Possibly not a bird (press N to mark)",
    "BirdCull 以 {lic} 许可发布（其使用的 Ultralytics YOLO11 采用该许可），源代码随程序提供。":
        "BirdCull is released under {lic} (the licence of the Ultralytics YOLO11 it uses); the source code ships with the program.",
    "BirdCull 按照片的原始位置记录分析结果和手动调整，建议先将这些文件放回原位（文件名同时恢复，SuperPicky 写入的评分会保留）。":
        "BirdCull records its analysis and your adjustments by each photo's original location. It is recommended to move these "
        "files back first (file names are restored too; ratings written by SuperPicky are kept).",
    "BirdCull 是一款鸟类照片筛选工具：将相似的照片分为一组，在组内比较清晰度与曝光，标出可以删除的照片，并按鸟种整理保留的照片。所有移动与星级写入均可撤销。":
        "BirdCull is a culling tool for bird photography: it groups similar photos, compares sharpness and exposure within "
        "each group, marks the photos that can be deleted and sorts the kept ones by species. Every move and every rating "
        "can be undone.",
    "BirdCull 的设计受 SuperPicky 启发，不包含 SuperPicky 的任何代码或模型。完整的许可条款见程序目录中的 LICENSE 与 NOTICE.txt。":
        "BirdCull was inspired by SuperPicky and contains none of its code or models. The full licence terms are in LICENSE "
        "and NOTICE.txt in the program folder.",
    "BirdCull 自行训练：以 ImageNet 预训练的 ResNet-50（torchvision，BSD）为起点，训练数据为 CUB-200-2011、NABirds、宁夏野生鸟类细粒度图像数据集与 PASCAL-Part（均限非商业或研究用途）":
        "Trained for BirdCull from an ImageNet-pretrained ResNet-50 (torchvision, BSD) on CUB-200-2011, NABirds, the Ningxia "
        "wild bird fine-grained image dataset and PASCAL-Part (all for non-commercial or research use)",
    "BirdTrace 鸟种模型": "BirdTrace species model",
    "CPU（未检测到可用的 NVIDIA 显卡，分析速度会明显降低）":
        "CPU (no usable NVIDIA graphics card found; analysis will be considerably slower)",
    "SuperPicky 已将 {n} 个文件移入星级或鸟种子文件夹。": "SuperPicky has moved {n} files into rating or species sub-folders.",
    "YOLO11 分割模型": "YOLO11 segmentation model",
    "eBird（康奈尔鸟类学实验室，适用 eBird API 使用条款）；国界与省界：Natural Earth（公有领域）":
        "eBird (Cornell Lab of Ornithology; eBird API terms of use apply); borders: Natural Earth (public domain)",
    "warden123 · CC BY-NC 4.0（仅限非商业使用）": "warden123 · CC BY-NC 4.0 (non-commercial use only)",
    "{n} 张可能不是鸟，请确认（不是鸟时按 N）": "{n} photos may not be birds; please check (press N if not)",
    "{n} 张已标为不是鸟，与动物照片一起分组": "{n} photos marked as not birds are grouped with the animals",
    "{n} 张照片，重命名 {k} 个文件": "{n} photos, {k} files renamed",
    "{req}。鸟种只在该地区有记录的鸟类中识别；照片带有 GPS 信息时可选“自动”。":
        "{req}. Species are identified only among birds recorded in this region; choose “Automatic” if the photos carry GPS data.",
    "{x}，且组内有曝光正常的照片": "{x}, while the group has a well-exposed photo",
    "“自动”需要根据照片中的 GPS 信息确定拍摄地区，而这个文件夹中的照片没有 GPS 信息。请在“拍摄地区”中选择拍摄所在的省份或国家。":
        "“Automatic” determines the region from the photos' GPS data, but the photos in this folder have none. Please choose "
        "the province or country where they were taken under “Region”.",
    "下一组": "Next group",
    "不会出现在确认页": "Not shown on the review page",
    "不参与评分，保留在原位置（可能是未能识别的鸟）": "Not scored; kept where they are (possibly birds that could not be recognised)",
    "不打星": "No stars",
    "不按鸟种分组，也不按鸟种归档": "Not grouped or filed by species",
    "不是鸟": "Not a bird",
    "与上一组合并": "Merge with the previous group",
    "与下一组合并": "Merge with the next group",
    "与组内最清晰的照片相比，{x}": "Compared with the sharpest photo of the group, {x}",
    "主题": "Theme",
    "仅供非商业使用": "Non-commercial use only",
    "仅拍摄 RAW 时请选择 RAW：程序读取 RAW 内嵌的预览图，无需先导出 JPG。同名的其他格式文件（RAW、JPG、XMP 等）会随照片一起移动。":
        "If you shoot RAW only, choose RAW: the preview embedded in each RAW file is analysed, so no JPG export is needed. "
        "Files with the same name in other formats (RAW, JPG, XMP …) always move together.",
    "仅限非商业用途": "is for non-commercial use only",
    "位于自建的“{f}”文件夹：应用更改时不移动、不修改星级；手动标为删除后才移入 {trash}":
        "In your own folder “{f}”: “Apply changes” neither moves it nor changes its rating; it moves to {trash} only when "
        "marked for deletion by hand",
    "位置": "Location",
    "保留": "Keep",
    "保留的人和动物照片、没有主体的画面，移入 {f}": "Kept photos of people and animals, and frames without a subject, move to {f}",
    "先打开现有结果": "Open existing results",
    "全部改为：{name}": "All changed to: {name}",
    "关于 {app} {v}": "About {app} {v}",
    "其余保留的鸟片，写入 4 星": "Other kept bird photos: 4 stars",
    "删除": "Delete",
    "删除原因": "Reason for deletion",
    "双击或按回车直接进入确认页，无需重新分析": "Double-click or press Enter to open the review page without analysing again",
    "只修改显示和文件夹名称": "only the display and folder name change",
    "只删废片（推荐）": "Rejects only (recommended)",
    "只有保留的鸟类照片可以标为精选": "Only kept bird photos can be marked as picks",
    "可直接将文件夹拖入此窗口；子文件夹中的照片会一并分析。":
        "You can also drag a folder into this window; photos in sub-folders are analysed as well.",
    "可能不是鸟：最接近的 {k} 个鸟种合计只有 {p}%。请确认；不是鸟时按 N。":
        "Possibly not a bird: the {k} closest species add up to only {p}%. Please check; press N if it is not a bird.",
    "名录中没有这个名称：鸟种不变，只将显示名称改为“{t}”":
        "Not a species on the list: the species stays, only its display name becomes “{t}”",
    "回车": "Enter",
    "多只鸟逐只识别": "Species of each bird",
    "大图": "Big view",
    "大群的鸟可能无法识别为鸟群；误认为鸟的狗、猫不会自动排除":
        "Large flocks may not be recognised; dogs or cats taken for birds are not excluded automatically",
    "头部和鸟身都明显更模糊": "both head and body are clearly blurrier",
    "头部清晰度比本组最好的低 {e}，鸟身低 {b}。两项均低于 {g} 以上（约多模糊 2 个像素）即判为废片。":
        "Head sharpness is {e} and body sharpness {b} below the group's best. A photo is a reject when both are {g} or more "
        "below (about 2 pixels more blur).",
    "如果不放回，这些照片会被当作新照片重新分析，之前的手动调整对它们不再生效。":
        "Otherwise these photos are analysed again as new photos, and earlier adjustments no longer apply to them.",
    "如果不补充": "If skipped",
    "定位眼睛与喙尖，测量头部清晰度": "Locates the eye and bill tip to measure head sharpness",
    "对焦点在鸟附近，不在鸟身上": "AF point near the bird, not on it",
    "将在 {n} 张精选照片的文件名后添加 {tag}。": "{tag} will be added to the file names of {n} picks.",
    "将处理 {n} 张照片，共 {f} 个文件（含 RAW、XMP 等同名文件）。":
        "{n} photos will be processed, {f} files in all (including RAW, XMP and other files of the same name).",
    "将此照片单独成组": "Put this photo in its own group",
    "尚未识别鸟种：请在“开始”页对该文件夹点击“开始分析”补充":
        "Species not identified yet: on the Start page, click “Analyse” for this folder",
    "已恢复 {n} 个文件的原名": "Original names restored for {n} files",
    "已手动标为“不是鸟”，与动物照片一起分组。按 N 或右键可撤销。":
        "Marked as not a bird by hand and grouped with the animals. Press N or right-click to undo.",
    "已手动标为删除。": "Marked for deletion by hand.",
    "已手动调整": "Adjusted by hand",
    "已移动 {n} 个文件": "{n} files moved",
    "已移动 {n} 张": "{n} photos moved",
    "已移动的照片仍可调整，调整后点击“应用更改”生效。“鸟种”中的“可能不是鸟”与“鸟群”可分别筛出对应照片；分错的照片可右键调整。":
        "Moved photos can still be adjusted; click “Apply changes” afterwards. Under Species, “Maybe not birds” and “Flocks” "
        "show those photos; right-click a photo to correct it.",
    "已自动判定为不是鸟：{why}。与动物照片一起分组；按 N 或右键可改回鸟。":
        "Automatically judged not a bird: {why}. Grouped with the animals; press N or right-click to make it a bird again.",
    "已载入该文件夹上次使用的删片方式。": "The culling mode last used for this folder has been loaded.",
    "已还原 {n} 个文件": "{n} files restored",
    "应用后": "After applying",
    "应用后可随时点击“撤销上次应用”，整批恢复原状。": "“Undo last apply” restores the whole batch at any time.",
    "开源许可": "Open-source licence",
    "当前位置": "Current location",
    "待删": "To delete",
    "待删、非鸟与无法确定的照片；原有星级会被清除": "Photos to delete, non-birds and undetermined photos; existing ratings are cleared",
    "必选": "Required",
    "打开": "Open",
    "找出画面中的鸟、人和动物，统计鸟的数量": "Finds birds, people and animals in the frame and counts the birds",
    "按拍摄地区筛选鸟种，显示中英文鸟名": "Limits species to the region; Chinese and English names",
    "按鸟种移入 {k} 个文件夹（鸟种无法确定的保留在原位置）":
        "Move into {k} species folders (photos of undetermined species stay where they are)",
    "排名不在保留比例之内（按比例保留）。": "Ranked outside the share kept (keep a share).",
    "提示": "Note",
    "操作": "Action",
    "收起面板": "Hide panel",
    "改为保留": "Changed to keep",
    "改为该鸟种": "change to that species",
    "改回鸟（N）": "It is a bird (N)",
    "放回原位后分析": "Move back, then analyse",
    "整组改回鸟（{n} 张）": "Whole group back to birds ({n} photos)",
    "整组算作鸟群（{n} 张）": "Whole group as flocks ({n} photos)",
    "整组都不是鸟群（{n} 张）": "Whole group not flocks ({n} photos)",
    "整组都不是鸟（{n} 张）": "Whole group not birds ({n} photos)",
    "文件": "File",
    "文件类型": "File type",
    "新照片": "New photos",
    "无法确定 {n}": "undetermined {n}",
    "星级": "Rating",
    "是否为鸟的检查": "Bird / non-bird check",
    "是鸟，不再提示": "It is a bird; don't ask again",
    "曝光严重失败": "badly exposed",
    "曝光项 {v}：过曝、死黑扣分，画面较亮时略加分":
        "Exposure term {v}: blown or crushed pixels cost points; a brighter frame gains slightly",
    "更改语言后，需要重新启动 BirdCull 才会生效。": "A change of language takes effect after BirdCull restarts.",
    "更正鸟种：{name}": "Correct species: {name}",
    "更正鸟种：将该文件夹中识别为此鸟种的照片改为另一鸟种，或修改显示名称":
        "Correct species: change the photos identified as this species in this folder to another species, or rename it",
    "最近打开": "Recent",
    "未找到模型文件": "Model files not found",
    "未找到眼睛，鸟身清晰度比本组最好的低 {b}；低于 {g} 以上（约多模糊 3 个像素）即判为废片。":
        "No eye found; body sharpness is {b} below the group's best. {g} or more below (about 3 pixels more blur) makes a reject.",
    "来源与许可": "Source and licence",
    "标记精选": "Mark picks",
    "检查并应用更改": "Review and apply",
    "检测模型认为这是{a}（把握 {p}%），高于认作鸟的把握":
        "the detector sees a {a} ({p}% sure), more surely than a bird",
    "模型文件夹": "Model folder",
    "正在准备（首次运行需要加载模型，约十几秒）…": "Preparing (the first run loads the models, about 10–20 seconds)…",
    "每组按排名保留前 {p}（至少 1 张），其余标为待删。比例可直接输入，范围 5%–95%。":
        "Each group keeps its best-ranked {p} (at least one); the rest are marked for deletion. Type any share from 5% to 95%.",
    "混合鸟种的鸟群无法识别，可能被分入错误的鸟种组": "Mixed-species flocks are not recognised and may land in wrong species groups",
    "照片": "Photos",
    "照片没有 GPS 信息": "The photos have no GPS data",
    "照片没有 GPS 信息，当前在全世界的鸟类中识别；请在“地区”中选择拍摄地":
        "The photos have no GPS data, so species are chosen among the world's birds; please choose the region",
    "现在补充分析": "Complete the analysis now",
    "用途": "Purpose",
    "画面中有多只鸟：按画面和拍摄时间分组，不区分鸟种；可右键调整":
        "Several birds in the frame: grouped by picture and capture time, not by species; right-click to adjust",
    "界面语言": "Interface language",
    "直接分析": "Analyse as they are",
    "相机未记录对焦点": "No AF point recorded",
    "眼睛定位模型（{v}）": "Eye locator ({v})",
    "移入 {f}": "Move to {f}",
    "移入“{f}”文件夹": "Moves to the “{f}” folder",
    "移回原位置": "Move back to the original location",
    "立即重新启动": "Restart now",
    "类别": "Category",
    "精选照片：每组中最清晰的几张（金色星标），以及按 F 手动标记的照片。<br>RAW、XMP 等同名文件会一并重命名；文件不会移动，可随时撤销。":
        "Picks are the sharpest few of each group (gold star) and the photos marked with F.<br>RAW, XMP and other files of "
        "the same name are renamed too; nothing is moved, and it can be undone at any time.",
    "精选，写入 5 星": "Picks: 5 stars",
    "约 {m} 分钟": "about {m} min",
    "组件": "Component",
    "组件与许可": "Components and licences",
    "绝大多数重复照片都会保留，只有以下照片会标为待删：": "Most duplicates are kept; only these photos are marked for deletion:",
    "计算设备": "Processor",
    "识别鸟种（约 10,480 种）": "Identifies the species (about 10,480)",
    "该文件夹中识别为此鸟种的照片共 {n} 张。": "{n} photos in this folder are identified as this species.",
    "该文件夹尚未分析，请点击“开始分析”。": "This folder has not been analysed yet. Click “Analyse”.",
    "该文件夹已被 SuperPicky 整理过": "This folder was organised by SuperPicky",
    "该文件夹由较早的版本分析，以下项目尚未完成。补充分析只处理缺少的部分。":
        "This folder was analysed by an earlier version, and the items below are missing. Completing the analysis "
        "processes only what is missing.",
    "误认为鸟的松鼠、昆虫、树叶不会被标出": "Squirrels, insects or leaves taken for birds are not flagged",
    "请先选择拍摄地区，然后再打开。": "Please choose the region first, then open the folder.",
    "请在“开始”页选择文件夹并开始分析。": "Choose a folder on the Start page and analyse it.",
    "读取相机、镜头、曝光参数与对焦点，写入星级": "Reads camera, lens, exposure and AF point; writes ratings",
    "在 AMD、Intel 等显卡上运行上述模型": "Runs the models above on AMD, Intel and other graphics chips",
    "Microsoft · ONNX Runtime 为 MIT 许可；DirectML 依微软的再分发条款随程序提供":
        "Microsoft · ONNX Runtime under MIT; DirectML bundled under Microsoft's redistribution terms",
    "调整": "Adjusted",
    "输入其他名称：鸟种不变，{x}": "Enter any other name: the species stays, {x}",
    "输入名录中的鸟种（中文或英文名）：这些照片{x}": "Enter a species from the list (Chinese or English name): these photos {x}",
    "选择": "Select",
    "选择拍摄地区": "Choose the region",
    "需要补充分析": "Analysis incomplete",
    "非鸟": "Non-birds",
    "项目": "Item",
    "预计时间": "Time",
    "风景、植物等；不参与评分，应用更改时移入 {f}": "Landscapes, plants and the like; not scored, moved to {f} when applying",
    "鸟的数量与动物检查": "Bird count and animal check",
    "鸟种只在该地区有记录的鸟类中识别。不选择地区时会在全世界的鸟类中识别，错误会明显增多。":
        "Species are identified only among birds recorded in the region. Without a region they are chosen among the "
        "world's birds, with considerably more errors.",
    "鸟种名录与地区数据": "Species lists and regions",
    "鸟种识别": "Species identification",
    "鸟种识别模型及眼睛模型的训练数据仅允许非商业使用，因此本程序整体{x}。":
        "The species model and the eye model's training data are licensed for non-commercial use only, so the program as a whole {x}.",
    "鸟种识别结果分散，与任何鸟种都不吻合": "the species answer is spread out and fits no species",
    "鸟类照片筛选：自动将相似照片分组，在组内比较清晰度，标出可以删除的照片。所有移动均可撤销。":
        "Culling for bird photography: similar photos are grouped automatically, sharpness is compared within each group, "
        "and the photos that can be deleted are marked. Every move can be undone.",
    "鸟群": "Flock",
    "鸟群照片可在“鸟种”中选择“鸟群”查看": "choose “Flocks” under Species to see the flock photos",
    "（已手动更正，原识别为 {name}）": " (corrected by hand; identified as {name})",
    "（未读取到相机信息）": "(no camera information)",
    "，已为 {n} 个文件写入星级": ", ratings written to {n} files",
    # ---- 2026-11-28: start page v2, live panel grid, wording without brackets
    "共 {n} 张：鸟类照片分为 {g} 组，保留 {keep} 张，待删 {delete} 张；":
        "{n} photos: bird photos in {g} groups, {keep} kept, {delete} to delete; ",
    "需要分析 {n} 张，其余 {m} 张使用已有结果": "{n} photos to analyse; the other {m} use existing results",
    "其中鸟群画面 {f} 组 {n} 张，按画面与拍摄时间分组，不区分鸟种；":
        "of these, flocks: {f} groups, {n} photos, grouped by picture and capture time, not by species; ",
    "人物与动物分为 {g} 组，保留 {keep} 张并移入 {nonbird}，待删 {delete} 张；":
        "people and animals in {g} groups, {keep} kept and moved to {nonbird}, {delete} to delete; ",
    "无主体画面 {n} 张，移入 {nonbird}；无法确定 {u} 张，保留在原位置":
        "{n} frames without a subject moved to {nonbird}; {u} undetermined photos stay where they are",
    "识别鸟种：{n} 张，已分析过的照片只补充这一步": "Identifying species: {n} photos (only this step for photos analysed before)",
    "；该文件夹曾被 SuperPicky 整理，重新分析时可先将文件放回原位":
        "; this folder was organised by SuperPicky, and its files can be moved back before analysing again",
    "{n} 张照片已不在分析时的位置，可能已被其他软件移动或重命名，这些照片及其同名文件均未移动{hint}。例如 {f}":
        "{n} photos are no longer where they were analysed; they may have been moved or renamed by other software. "
        "These photos and their companion files were not moved{hint}. For example: {f}",
    "曝光失败，且组内有曝光正常的照片": "Badly exposed, while the group has a well-exposed photo",
    "眼部与鸟身均明显不如组内同一只鸟最清晰的照片":
        "Eye and body are both clearly less sharp than the sharpest photo of the same bird in the group",
    "眼部与鸟身均明显不如组内最清晰的照片": "Eye and body are both clearly less sharp than the group's sharpest photo",
    "主体明显不如组内最清晰的照片": "The subject is clearly less sharp than the group's sharpest photo",
    "鸟身明显不如组内同一只鸟最清晰的照片": "The body is clearly less sharp than the sharpest photo of the same bird in the group",
    "鸟身明显不如组内最清晰的照片": "The body is clearly less sharp than the group's sharpest photo",
    "分析完成的照片将显示在这里": "Photos appear here as they are analysed",
    "识别范围": "Detection",
    "主体轮廓": "Outline",
    "新建分析": "New analysis",
    "点击“浏览”选择，或将文件夹拖入窗口；子文件夹中的照片会一并分析":
        "Click Browse or drag a folder into the window; photos in sub-folders are included",
    "尚未选择文件夹": "No folder selected",
    "浏览": "Browse",
    "鸟种仅在该地区有记录的鸟类中识别；照片带 GPS 信息时可选“自动”":
        "Species are chosen among birds recorded in this region; choose Automatic if the photos carry GPS data",
    "分析设置": "Analysis settings",
    "通常保持默认即可；删片方式在确认页中也可以随时更改":
        "The defaults suit most folders; the culling mode can also be changed on the review page",
    "RAW 内嵌预览": "RAW embedded preview",
    "正在准备：首次运行需要加载模型，约需十几秒…": "Preparing: the first run loads the models, which takes 10–20 seconds…",
    "该文件夹已被移动、改名或删除": "The folder has been moved, renamed or deleted",
    "当前照片": "This photo",
    "眼部": "Eye",
    "分析进度": "Progress",
    "鸟类照片": "Bird photos",
    "人物与动物": "People & animals",
    "无主体画面": "No subject",
    "无法确定": "Undetermined",
    "人物或动物": "Person or animal",
    "未识别到鸟": "No bird recognised",
    "鸟的置信度较低": "Low bird confidence",
    "置信度 {p}%": "Confidence {p}%",
    "分组后与同组照片比较": "Compared with its group after grouping",
    "高光溢出 {o}% · 暗部缺失 {u}%": "Blown highlights {o}% · crushed shadows {u}%",
    "鸟类照片筛选工具：相似照片自动分组，组内比较清晰度，标出可删除的照片。所有操作均可撤销。":
        "A culling tool for bird photography: similar photos are grouped automatically, sharpness is compared "
        "within each group, and the photos that can be deleted are marked. Every step can be undone.",
    "只拍 RAW 时选择此项，无需先导出 JPG；同名的 RAW、JPG、XMP 文件始终一起移动":
        "Choose this if you shoot RAW only; no JPG export is needed. RAW, JPG and XMP files of the same name always move together",
    "分析完成后进入确认页，检查结果后再应用更改": "The review page opens when the analysis is complete; nothing changes until you apply",
    "文件夹": "Folder",
    "上次打开": "Last opened",
    "待删除": "To delete",
    "状态": "Status",
    "每组按排名保留前 {p}，至少保留 1 张，其余标为待删。比例可直接输入，范围 5%–95%。":
        "Each group keeps its best-ranked {p}, at least one photo; the rest are marked for deletion. "
        "Type any share from 5% to 95%.",
    "只删废片 · 推荐": "Rejects only · recommended",
    "BirdCull 以 {lic} 许可发布，与其使用的 Ultralytics YOLO11 一致；源代码随程序提供。":
        "BirdCull is released under {lic}, the licence of the Ultralytics YOLO11 it uses; the source code ships with the program.",
    "分析结果已保存，尚未在确认页中打开": "Analysis saved; not yet opened on the review page",
    "鸟种置信度 {p}%": "Species confidence {p}%",
    "已识别": "Found",
    "未识别": "Not found",
    "已分析": "Analysed",
    "分析结果尚未应用，文件夹中的照片都在原位置": "Results not applied yet; all photos are where they were",
    "已应用过更改；之后又有 {n} 张照片的调整尚未应用": "Changes were applied; adjustments to {n} photos since then are not applied yet",
    "主体 {b}": "Subject {b}",
    "识别鸟种，覆盖约 10,480 种": "Identifies the species, about 10,480 in all",
    "warden123 · CC BY-NC 4.0 · 仅限非商业使用": "warden123 · CC BY-NC 4.0 · non-commercial use only",
    "BirdCull 自行训练，以 ImageNet 预训练的 ResNet-50 为起点，来自 torchvision，BSD 许可。训练数据为 CUB-200-2011、NABirds、宁夏野生鸟类细粒度图像数据集与 PASCAL-Part，均限非商业或研究用途":
        "Trained for BirdCull from an ImageNet-pretrained ResNet-50 from torchvision, BSD licence. Training data: "
        "CUB-200-2011, NABirds, the Ningxia wild bird fine-grained image dataset and PASCAL-Part, all for "
        "non-commercial or research use",
    "eBird · 康奈尔鸟类学实验室，适用 eBird API 使用条款；国界与省界来自 Natural Earth，属公有领域":
        "eBird · Cornell Lab of Ornithology, eBird API terms of use apply; borders from Natural Earth, public domain",
    "未应用": "Not applied",
    "待应用 {n} 张": "{n} to apply",
    "更改已全部应用，{n} 张照片已移入待删文件夹": "All changes applied; {n} photos are in the to-delete folder",
    "估计的合焦区域": "Estimated in-focus area",
    "BirdCull 按照片的原始位置记录分析结果和手动调整，建议先将这些文件放回原位：文件名会一并恢复，SuperPicky 写入的评分保留不变。":
        "BirdCull records its analysis and your adjustments by each photo's original location. It is recommended "
        "to move these files back first: file names are restored too, and ratings written by SuperPicky are kept.",
    "眼睛定位模型 {v}": "Eye locator {v}",
    "保留 · 回车": "Keep · Enter",
    "删除 · X": "Delete · X",
    "精选 / 取消精选 · F": "Pick / unpick · F",
    "查看大图 · 空格": "Big view · Space",
    "收起照片信息 · I": "Hide photo details · I",
    "展开照片信息 · I": "Show photo details · I",
    "未读取到相机信息": "No camera information",
    "曝光项 {v}：高光溢出与暗部缺失扣分，画面偏亮时略有加分":
        "Exposure term {v}: blown highlights and crushed shadows cost points; a brighter frame gains slightly",
    "当前照片 · 头部 100%": "This photo · head at 100%",
    "当前照片 · 100%": "This photo · 100%",
    "本组最佳 {ref}：{v}": "Group's best {ref}: {v}",
    "本组最佳 #{k} · 100%": "Group's best #{k} · 100%",
    "对焦点{w}": "AF point: {w}",
    "按比例保留：排名未进入本组的保留范围。": "Keep a share: ranked outside the share this group keeps.",
    "相机未记录": "Not recorded",
    "已记录": "Recorded",
    "头部清晰度比本组最佳低 {e}，鸟身低 {b}。两项差距均超过 {g} 即判为废片，约相当于多出 2 像素的模糊。":
        "Head sharpness is {e} and body sharpness {b} below the group's best. A photo is a reject when both gaps "
        "exceed {g}, about 2 pixels of extra blur.",
    "未识别到眼睛；鸟身清晰度比本组最佳低 {b}。差距超过 {g} 即判为废片，约相当于多出 3 像素的模糊。":
        "No eye found; body sharpness is {b} below the group's best. A gap above {g}, about 3 pixels of extra blur, "
        "makes a reject.",
    "等效 {f}mm": "{f}mm equiv.",
    "本组最清晰": "Sharpest in group",
    "局部过曝": "Partly blown",
    "较小": "Small",
    "清晰": "Sharp",
    "略软": "Slightly soft",
    "明显模糊": "Clearly blurred",
    "适中": "Medium",
    "较大": "Large",
    "位于头部": "On the head",
    "位于鸟身": "On the body",
    "位于鸟附近": "Near the bird",
    "不在鸟上": "Off the bird",
    "自动 · 按照片 GPS": "Automatic · photo GPS",
    "已手动更正，原识别为 {name}": "corrected by hand; identified as {name}",
    "其次为 {name} {p}%": "next {name} {p}%",
    "头部 {v}": "Head {v}",
    "头部 —": "Head —",
    "检测模型判断为{a}，置信度 {p}%，高于判断为鸟的置信度":
        "the detector sees a {a} with {p}% confidence, more than for a bird",
    "{what} · {n} 张": "{what} · {n} photos",
    "可能不是鸟 · 按 N 标记": "Possibly not a bird · press N to mark",
    "精选照片包括每组中最清晰的几张，以金色星标表示，以及按 F 手动标记的照片。<br>RAW、XMP 等同名文件会一并重命名；文件不会移动，可随时撤销。":
        "Picks are the sharpest few of each group, shown with a gold star, and the photos marked with F.<br>"
        "RAW, XMP and other files of the same name are renamed too; nothing is moved, and it can be undone at any time.",
    "鸟群 · {n} 张": "Flocks · {n} photos",
    "{name} · {n} 张": "{name} · {n} photos",
    "{n} 张可能不是鸟，请逐一确认；不是鸟时按 N": "{n} photos may not be birds; please check each and press N if not",
    "应用更改 · {n} 张": "Apply changes · {n}",
    "没有待应用的更改": "No changes to apply",
    "鸟群 · 不区分鸟种": "Flock · any species",
    "仅比较主体清晰度": "subject sharpness only",
    "将处理 {n} 张照片，共 {f} 个文件，包括同名的 RAW、XMP 等文件。":
        "{n} photos will be processed, {f} files in all, including RAW, XMP and other files of the same name.",
    "保留的人物与动物照片及无主体画面，移入 {f}": "Kept photos of people and animals, and frames without a subject, move to {f}",
    "按鸟种移入 {k} 个文件夹；鸟种无法确定的照片保留在原位置":
        "Move into {k} species folders; photos of undetermined species stay where they are",
    "可能不是鸟 · {n} 张": "Maybe not birds · {n} photos",
    "无主体画面：风景、植物等，不参与评分，应用更改时移入 {f}":
        "No subject: landscapes, plants and the like; not scored, moved to {f} when applying",
    "无法确定：不参与评分，保留在原位置，其中可能有未能识别的鸟":
        "Undetermined: not scored and kept where they are; there may be unrecognised birds among them",
    "整组 {n} 张都不是鸟": "None of the group's {n} photos are birds",
    "算作鸟群，不区分鸟种": "Treat as a flock, any species",
    "改回鸟": "It is a bird",
    "操作失败": "The operation failed",
    "整组 {n} 张都不是鸟群": "None of the group's {n} photos are flocks",
    "整组 {n} 张算作鸟群": "Treat the group's {n} photos as flocks",
    "整组 {n} 张改回鸟": "The group's {n} photos are birds",
    "输入名录中的鸟种中文名或英文名：这些照片{x}": "Enter a species from the list by Chinese or English name: these photos {x}",
    "已识别 · 置信度 {p}%": "Found · confidence {p}%",
    "黄色为按画面估计的合焦区域 · 按 P 关闭": "Yellow marks the estimated in-focus area · press P to turn off",
    "CPU · 未检测到可用的 NVIDIA 显卡，分析速度会明显降低":
        "CPU · no usable NVIDIA graphics card found; analysis will be considerably slower",
    "无法检测：{e}": "Detection failed: {e}",
    "；{k} 个出错，例如 {e}": "; {k} failed, for example {e}",
    "·已移动": " · moved",
    "·已归档": " · filed",
    "·待移回": " · to move back",
    "·待移动": " · to move",
    "补充分析：{n} 张已分析过的照片，只处理缺少的项目": "Completing the analysis: {n} photos analysed before, missing items only",
    '鸟片分组': 'Bird groups',
    '每组中最清晰的几张，以及按 F 手动标记的照片；应用更改时写入 5 星': 'The sharpest few of each group and the photos marked with F; written as 5 stars when applying',
    '不参与评分，保留在原位置': 'Not scored; kept where they are',
    '已移动的照片仍可调整，调整后点击“应用更改”生效': 'Moved photos can still be adjusted; click “Apply changes” afterwards',
    '尚未识别鸟种': 'Species not identified yet',
    '请在“开始”页对该文件夹点击“开始分析”补充': 'On the Start page, click “Analyse” for this folder to complete it',
    '点击只看这些照片；确认不是鸟时按 N': 'Click to show only these photos; press N for each one that is not a bird',
    '{n} 张已标为不是鸟': '{n} marked as not birds',
    '与动物照片一起分组；按 N 或右键可改回': 'Grouped with the animals; press N or right-click to undo',
    '鸟群 {n} 张': 'Flocks · {n} photos',
    '画面中有多只鸟，按画面和拍摄时间分组，不区分鸟种；点击只看这些照片': 'Several birds in the frame, grouped by picture and capture time, not by species; click to show only these photos',
    '当前在全世界的鸟类中识别鸟种；请在“地区”中选择拍摄地': "Species are being chosen among the world's birds; please choose the region",
    '{n} 张可能不是鸟': '{n} may not be birds',
    "眼部可见": "Eye visible",
    "Segoe UI 与微软雅黑": "Segoe UI and Microsoft YaHei",
    "前往 OPPO 官方页面下载": "Download from OPPO's page",
    "界面字体": "Interface font",
    "界面设计使用 OPPO Sans 字体。安装后重新打开 BirdCull 即可生效；字体由 OPPO 免费提供，仅可从 OPPO 官方页面下载。":
        "The interface is designed for the OPPO Sans font. Once it is installed, reopen BirdCull to use it; "
        "the font is free from OPPO and available only from OPPO's own page.",
    "界面字体 OPPO Sans 由 OPPO 广东移动通信有限公司提供，依 OPPO Sans Fonts License Agreement 随程序使用，未作修改。":
        "The interface font OPPO Sans is provided by Guangdong OPPO Mobile Telecommunications Corp., Ltd. and used "
        "unmodified under the OPPO Sans Fonts License Agreement.",
    "界面设计使用 OPPO Sans 字体。安装后重新打开 BirdCull 即可生效；字体可从 OPPO 官方页面免费下载。":
        "The interface is designed for the OPPO Sans font. Once it is installed, reopen BirdCull to use it; the font is "
        "free from OPPO's page.",
    "OPPO Sans 4.0 字体": "OPPO Sans 4.0 font",
    "界面的中文与西文字体": "Chinese and Latin type of the interface",
    "OPPO 广东移动通信有限公司 · OPPO Sans Fonts License Agreement，未作修改":
        "Guangdong OPPO Mobile Telecommunications Corp., Ltd. · OPPO Sans Fonts License Agreement, unmodified",
    "设置": "Settings",
    "关于": "About",
    "默认": "default",
    "文字大小": "Text size",
    "文字大小按比例放大整个界面，排版保持不变，重新启动后生效。":
        "Text size enlarges the whole interface proportionally, so the layout stays intact; it takes effect after a restart.",
    "版本 {v}": "Version {v}",
    "更改文字大小后，需重新启动 BirdCull 才能生效。": "A change of text size takes effect after BirdCull restarts.",
    "更改语言后，需重新启动 BirdCull 才能生效。": "A change of language takes effect after BirdCull restarts.",
    "BirdCull 是一款鸟类照片筛选与鸟种识别工具：依据清晰度与曝光，按所选的筛选方式自动标记废片及高度重复的照片并移入待删文件夹，同时将保留的照片按鸟种归入相应的文件夹。":
        "BirdCull culls and identifies bird photographs: judging sharpness and exposure, it marks rejects and close "
        "duplicates according to the chosen culling mode and moves them to a to-delete folder, and files the photos it "
        "keeps into a folder for each species.",
    "本程序及其所用的鸟种识别模型与眼睛定位模型，均{x}。": "BirdCull and the species and eye models it uses {x}.",
    "仅可用于非商业用途": "are for non-commercial use only",
    "界面中文字体": "Chinese type of the interface",
    "OPPO 广东移动通信有限公司": "Guangdong OPPO Mobile Telecommunications Corp., Ltd.",
    "Geist 字体": "Geist font",
    "界面西文与数字字体": "Latin letters and figures of the interface",
    "完整的许可条款见程序目录中的 LICENSE 与 NOTICE.txt。": "The full licence terms are in LICENSE and NOTICE.txt in the program folder.",
    "完整的许可条款见程序包内的 LICENSE 与 NOTICE.txt：在访达中按住 Control 点按 BirdCull，选择“显示包内容”，位于 Contents/Resources。":
        "The full licence terms are in LICENSE and NOTICE.txt inside the app: Control-click BirdCull in the Finder, choose "
        "Show Package Contents, then open Contents/Resources.",
    "应用更改只会将待删照片移入“{f}”文件夹，不会删除任何照片；请检查后自行删除。":
        "Applying changes only moves photos to the “{f}” folder; nothing is ever deleted. Check them, then delete them yourself.",
    "BirdCull {x}：待删照片只会移入“{f}”文件夹，请检查后自行删除。":
        "BirdCull {x}: photos to delete are only moved to the “{f}” folder. Check them, then delete them yourself.",
    "不会删除任何照片": "never deletes a photo",
    # comparing two photos (compare.py)
    "对比": "Compare",
    "换边": "Other side",
    "左右并排": "Side by side",
    "上下并列": "One above the other",
    "联动缩放": "Linked zoom",
    "联动：缩放和移动同时作用于两边": "Linked: zooming and moving act on both sides",
    "两边各自缩放和移动": "Each side zooms and moves on its own",
    "选为对比照片": "Choose to compare",
    "取消对比选择": "Clear the comparison choice",
    "已取消对比选择": "Comparison choice cleared",
    "与 {name} 对比": "Compare with {name}",
    "已选为第一张对比照片": "First photo chosen for comparison",
    "再选一张照片按 C，或按住 {mod} 单击，即可并排对比":
        "Press C on another photo, or {mod}+click it, to compare the two side by side",
    "已选为对比": "Chosen to compare",
    "已选为第一张对比照片 · 换到另一张后按 C 开始对比":
        "First photo chosen for comparison · go to another photo and press C to compare",
    "对比 · C：先选一张，再在另一张上按 C，两张并排比较":
        "Compare · C: choose one photo, then press C on another to see the two side by side",
    "方向键选 · 空格大图 · 回车留 · X 删 · N 不是鸟 · C 对比 · Tab 换组 · 右键改分组":
        "Arrows select · Space view · Enter keep · X delete · N not a bird · C compare · Tab next group · right-click to regroup",
    # 2026-11-30: species by hand, selection, AF frame, frames without a subject, the summary after applying
    '无主体与无法确定的画面分为 {g} 组，保留 {keep} 张，待删 {delete} 张；': 'frames without a subject and uncertain frames in {g} groups, {keep} kept, {delete} to delete; ',
    '补充分析：{n} 张无主体或无法确定的照片，测量画面清晰度': 'Supplementary analysis: measuring the sharpness of {n} frames without a subject or uncertain frames',
    '  画面清晰度 {done}/{total}  {rate} 张/秒': '  frame sharpness {done}/{total}  {rate} photos/s',
    '画面明显不如组内最清晰的照片': 'Clearly less sharp than the sharpest frame of the group',
    '相机对焦框': 'Camera AF frame',
    '仅供参考': 'For reference only',
    '这些照片不分组，也不会标出其中模糊的重复照片': 'These photos are not grouped, and blurred duplicates among them are not marked',
    '无主体与无法确定照片的清晰度': 'Sharpness of frames without a subject and uncertain frames',
    '画面 {b}': 'Frame {b}',
    '更正鸟种 · E：选中多张时一起修改': 'Correct the species · E: with several photos selected, all of them change',
    '改鸟种': 'Species',
    '多选': 'Select several',
    '画面最清晰处 {b}': 'Sharpest part of the frame {b}',
    '相机记录的对焦框 · 仅供参考，不影响评分与去留': 'The AF frame the camera recorded · for reference only; it does not affect the ranking or the decisions',
    '位于另一只鸟': 'On another bird',
    '处理完成': 'Done',
    '完成': 'Done',
    '打开文件夹': 'Open folder',
    '将 {f} 改为下面选择的鸟种。': 'Change {f} to the species chosen below.',
    '将这 {n} 张照片改为同一个鸟种。': 'Change these {n} photos to one species.',
    '输入鸟种的中文名或英文名': "Type the species' English or Chinese name",
    '无主体画面 · 按画面清晰度比较': "No subject · compared on the frame's sharpness",
    '无法确定 · 按画面清晰度比较，其中可能有未识别的鸟': "Uncertain · compared on the frame's sharpness; may include birds that were not recognised",
    '{n} 张照片已改为“{name}”': '{n} photos changed to “{name}”',
    '{n} 张照片已恢复模型识别的鸟种': '{n} photos are back to the identified species',
    '已更正鸟种': 'Species corrected',
    '已手动确认': 'Confirmed by hand',
    '移动了 {n} 张照片，共 {f} 个文件': '{n} photos moved, {f} files in all',
    '写入了 {n} 个星级': '{n} star ratings written',
    '待删照片已移入“{f}”文件夹，BirdCull {x}；请检查后自行删除。': 'Photos to delete were moved to the “{f}” folder; BirdCull {x}. Check them, then delete them yourself.',
    '如需恢复，点击“撤销上次应用”即可整批还原。': 'To restore everything, click “Undo last apply”.',
    '更正鸟种': 'Correct species',
    '改为：{name}': 'Change to: {name}',
    '{n} 张都保留': 'Keep all {n}',
    '{n} 张都删除': 'Delete all {n}',
    '取消选择': 'Clear selection',
    '；其中 {k} 张不在当前视图中，取消勾选“只看有删的组”或切换鸟种筛选即可看到': '; {k} of them are not in the current view: clear “Only groups with deletions” or change the species filter to see them',
    '；其中 {k} 张不在当前视图中': '; {k} of them are not in the current view',
    '本次没有需要移动的照片。': 'No photos needed moving this time.',
    '精选 · 5 星': 'Picks · 5 stars',
    '涉及鸟种 · {n} 种': 'Species · {n}',
    '鸟种无法确定': 'Species uncertain',
    '{n} 个文件未能处理': '{n} files could not be processed',
    ' {n} 张': ' {n}',
    '当前：{s}': 'Now: {s}',
    '改正后照片会按新的鸟种重新分组，保留的照片在应用更改时移入该鸟种的文件夹。整个鸟种都认错时，可在鸟种筛选旁点击编辑按钮一次改完。': "Corrected photos are regrouped by their new species, and kept ones move to that species' folder when you apply changes. When a whole species was misidentified, use the edit button next to the species filter to change all of it at once.",
    '名录中没有这个鸟种，请从下拉列表中选择': 'This species is not in the list; choose one from the suggestions',
    '无主体与无法确定': 'No subject / uncertain',
    '按画面清晰度分组比较；保留的无主体画面移入非鸟文件夹，无法确定的保留在原位置': "Grouped and compared on the frame's sharpness; kept frames without a subject move to the non-bird folder, uncertain ones stay where they are",
    '整组 {n} 张改鸟种…': 'Change species of the whole group ({n})…',
    '恢复模型识别的鸟种': 'Back to the identified species',
    '文件夹内所有识别为“{name}”的照片改为…': 'Change every photo identified as “{name}” in this folder to…',
    '{n} 张都不是鸟': 'None of the {n} is a bird',
    '已选择 {n} 张：回车 保留 · X 删除 · E 改鸟种 · N 不是鸟 · Esc 取消选择。Shift+单击 或 Shift+方向键 选择一段，{mod}+Shift+单击 增减单张。': '{n} selected: Enter keep · X delete · E species · N not a bird · Esc clear. Shift+click or Shift+arrows select a run; {mod}+Shift+click adds or removes one photo.',
    '无法更正鸟种': 'Cannot correct the species',
    '只有鸟类照片可以更正鸟种；人物、动物和无法确定的照片请先按 N 改回鸟': 'Only bird photos have a species; press N first to turn people, animals or uncertain frames back into birds',
    '建议': 'Suggestions',
    '整组恢复模型识别的鸟种': 'Whole group back to the identified species',
    '选中的 {n} 张改鸟种…': 'Change species of the {n} selected…',
    '{n} 张改鸟种…': 'Change species of {n}…',
    ' · 本次 +{n}': ' · +{n}',
    '本次': 'This time',
    '其余 {n} 种': '{n} more species',
    '合焦区域 · 计算中…': 'In focus · working…',
    '未找到明显合焦的区域': 'Nothing clearly in focus',
    '鸟种已更正 · 关闭大图后重新分组': 'Species corrected · regrouped when the viewer closes',
    # ---------- 2026-12-01: folder modes, XMP information for Lightroom, information panel in the big view ----------
    '没找到 exiftool，没有写入 XMP 信息': 'ExifTool not found: no XMP information written',
    '读取相机、镜头、曝光参数与对焦点，写入星级、旗标与关键字':
        'Reads camera, lens, exposure and AF points; writes star ratings, flags and keywords',
    '不移动任何文件': "Don't move any files",
    '只移出待删照片': 'Move only photos to delete',
    '按鸟种分文件夹': 'Folders by species',
    '按星级分文件夹': 'Folders by stars',
    '鸟种文件夹内再按星级分': 'Species folders, then stars',
    '照片和同名文件都留在原位置，只写入 XMP 信息；适合已导入 Lightroom 的照片':
        'Photos and their companion files stay where they are; only the XMP information is written. '
        'Best for photos already in Lightroom',
    '待删照片移入“{t}”，其余照片都留在原位置': 'Photos to delete go to "{t}"; everything else stays where it is',
    '待删照片移入“{t}”，人物、动物与无主体画面移入“{n}”，保留的鸟片按鸟种分文件夹':
        'Photos to delete go to "{t}", people, animals and frames without a subject to "{n}", kept bird photos into '
        'a folder per species',
    '待删照片移入“{t}”，人物、动物与无主体画面移入“{n}”，保留的鸟片分入“{a}”和“{b}”':
        'Photos to delete go to "{t}", people, animals and frames without a subject to "{n}", kept bird photos into '
        '"{a}" and "{b}"',
    '与“按鸟种分文件夹”相同，每个鸟种文件夹内再分“{a}”和“{b}”':
        'As "Folders by species", with "{a}" and "{b}" inside each species folder',
    '文件夹整理': 'Sort files',
    '写入 XMP 信息：星级、排除旗标、鸟种与结论关键字': 'Write XMP information: stars, reject flag, species and verdict keywords',
    'Lightroom 等软件导入照片时读取；精选 5 星、次片 3 星，待删照片加“排除”旗标（Lightroom Classic 13.2 及以上）':
        'Read by Lightroom and similar programs on import: picks 5 stars, keepers 3 stars, photos to delete get the '
        '"Rejected" flag (Lightroom Classic 13.2 and later)',
    '将处理 {n} 张照片': '{n} photos will be processed',
    '，移动其中 {m} 张，共 {f} 个文件，包括同名的 RAW、XMP 等文件':
        '; {m} of them move, {f} files including their RAW, XMP and other companion files',
    '写入 XMP 信息': 'Write XMP information',
    '为 {n} 个文件写入了 XMP 信息': 'wrote XMP information into {n} files',
    '应用更改不会移动或删除任何照片，只写入 XMP 信息。': 'Apply changes moves and deletes no photos; it only writes XMP information.',
    '按当前设置，没有需要应用的更改。': 'With these settings there is nothing to apply.',
    '按星级移入“{a}”和“{b}”': 'Into "{a}" and "{b}" by stars',
    '{n} 张照片已在之前的应用中整理过，将保持现在的位置；如需全部按新方式整理，请先撤销上次应用。':
        '{n} photos were sorted by an earlier apply and stay where they are; to sort everything the new way, '
        'undo the last apply first.',
    '所有照片都留在原位置。在 Lightroom 中可按“排除”旗标、星级或 BirdCull 关键字筛选；已导入的照片请在 Lightroom 中选择“元数据 > 从文件读取元数据”。':
        'Every photo stays where it is. In Lightroom, filter by the "Rejected" flag, stars or the BirdCull keywords; '
        'for photos already imported, choose Metadata > Read Metadata from Files in Lightroom.',
    'BirdCull {x}：待删照片只会移入“{f}”文件夹，请检查后自行删除。已导入 Lightroom 的照片被移动后，Lightroom 会提示找不到文件。':
        'BirdCull {x}: photos to delete only go to the "{f}" folder; check them and delete them yourself. '
        'Photos already in Lightroom are reported missing there once they are moved.',
    '按鸟种移入 {k} 个文件夹，每个文件夹内再分“{a}”和“{b}”；鸟种无法确定的照片保留在原位置':
        'Into {k} species folders, each split into "{a}" and "{b}"; photos of uncertain species stay where they are',
    '次片，即其余保留的鸟片，写入 3 星': 'Keepers, the other kept bird photos: 3 stars',
    '待删照片，在 Lightroom 中显示为“排除”': 'Photos to delete, shown as "Rejected" in Lightroom',
    '鸟种写在“{s}”下，结论（精选、次片、废片等）写在“BirdCull”下':
        'Species under "{s}", the verdict (Pick, Keeper, Reject ...) under "BirdCull"',
    '排除旗标': 'Reject flag',
    '关键字': 'Keywords',
    '所有照片都留在原位置。在 Lightroom 中可按“排除”旗标筛出待删照片；已导入的照片请选择“元数据 > 从文件读取元数据”。':
        'Every photo stays where it is. In Lightroom the "Rejected" flag finds the photos to delete; for photos '
        'already imported, choose Metadata > Read Metadata from Files.',
    '{f}: 找不到，XMP 信息没有改回': '{f}: not found, XMP information not restored',
    '{f}: XMP 信息没有改回': '{f}: XMP information not restored',
    '{f}: XMP 信息没写进去': '{f}: XMP information could not be written',
    '信息面板': 'Info panel',
}
