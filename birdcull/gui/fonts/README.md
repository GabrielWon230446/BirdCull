# 界面字体 / UI fonts

BirdCull 的界面字体：西文与数字用 **Geist**（Vercel），中文用 **OPPO Sans 4.0**（OPPO 广东移动通信有限公司）。
字体族顺序是 Geist → OPPO Sans → Segoe UI / 微软雅黑，所以字母和数字由 Geist 显示，中文自动落到 OPPO Sans。

需要放进这个文件夹的文件（都不进 Git 仓库，.gitignore 已排除；`packaging/BirdCull.spec` 会把它们一起打包，
字体旁缺少许可文件时打包会停下）：

| 文件 | 来源 |
| --- | --- |
| `Geist-Light.ttf`、`Geist-Regular.ttf`、`Geist-Medium.ttf`、`Geist-SemiBold.ttf`、`Geist-Bold.ttf` | https://github.com/vercel/geist-font/releases （v1.9.2 的 `geist-font/Geist/ttf/`） |
| `Geist License (OFL).txt` | 同一压缩包里的 `geist-font/OFL.txt`，改名使打包脚本认得 |
| `OPPO Sans 4.0.ttf`、`OPPO Sans 4.0 License Notice.txt` | https://open.oppomobile.com/documentation/page/info?id=13223 |

许可：Geist 是 SIL Open Font License 1.1，可随软件分发，保留许可全文即可。OPPO Sans 的 License Agreement 第 2 条允许把
**未经修改**的字体随软件分发，条件是软件里注明使用了 OPPO Sans（关于页组件表）、保留协议原文、不单独分发或出售字体。
没有这些文件时界面使用 Segoe UI 与微软雅黑。
