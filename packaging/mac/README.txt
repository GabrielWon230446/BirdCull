BirdCull {version} · Mac

====================================================================
中文
====================================================================

系统要求
  · Apple 芯片（M1 及更新）的 Mac，macOS {minos} 或更新。
  · 不支持 Intel 芯片的 Mac：BirdCull 使用的 PyTorch 已不再提供 Intel Mac 版本。

安装
  1. 将 BirdCull 拖入右侧的“应用程序”文件夹。
  2. 在“应用程序”中打开 BirdCull。

第一次打开
  BirdCull 未经 Apple 公证，macOS 第一次会拦下并提示无法验证。
  · 点按“完成”。
  · 打开“系统设置” > “隐私与安全性”，滚动到“安全性”部分，点按 BirdCull 旁的“仍要打开”，
    输入登录密码确认。
  · 此后即可直接打开。

  第一次打开某个文件夹或存储卡时，macOS 会询问是否允许 BirdCull 访问，请点按“允许”：
  BirdCull 需要读取其中的照片，并在应用更改时移动、重命名照片。

运算方式
  在 Apple 芯片的 GPU 上运行模型；若 GPU 运算校验未通过，则改用处理器。
  当前使用的设备见 BirdCull 的“设置” > “运行环境”。

日志
  ~/Library/Logs/BirdCull

许可
  BirdCull 以 AGPL-3.0 许可发布，仅供非商业使用。完整条款见程序包内的 LICENSE 与 NOTICE.txt：
  在访达中按住 Control 点按 BirdCull，选择“显示包内容”，位于 Contents/Resources。


====================================================================
English
====================================================================

Requirements
  · A Mac with Apple silicon (M1 or newer), macOS {minos} or later.
  · Intel Macs are not supported: the PyTorch release BirdCull uses no longer supports them.

Installing
  1. Drag BirdCull into the Applications folder on the right.
  2. Open BirdCull from Applications.

Opening it the first time
  BirdCull is not notarized by Apple, so macOS stops it the first time and says it cannot be verified.
  · Click Done.
  · Open System Settings > Privacy & Security, scroll to the Security section, click Open Anyway next to
    BirdCull and confirm with your login password.
  · From then on it opens normally.

  The first time BirdCull opens a folder or a memory card, macOS asks whether to allow access. Click
  Allow: BirdCull reads the photos there, and moves and renames them when you apply your choices.

Processing
  The models run on the Apple silicon GPU; if the GPU fails its accuracy check, the processor is used.
  BirdCull's Settings > Environment shows which one.

Logs
  ~/Library/Logs/BirdCull

Licence
  BirdCull is released under AGPL-3.0, for non-commercial use only. The full terms are in LICENSE and
  NOTICE.txt inside the app: Control-click BirdCull in the Finder, choose Show Package Contents, then
  open Contents/Resources.
