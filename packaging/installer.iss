; Inno Setup 6 script: turns the PyInstaller output (BirdCull\BirdCull.exe + _internal\) into an installer.
;   "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" packaging\installer.iss
;   options: /DDist=<folder with BirdCull.exe>  /DSuffix=-test (added to the file name)  /O<output folder>
; The app is ~6 GB (GPU PyTorch + models), so the setup is split into slices (setup.exe + .bin files, keep them together).
;
; What the person installing chooses:
;   - the language of the installer (English / 简体中文; preselected from the Windows display language),
;   - for all users (Program Files, needs administrator) or only for themselves (no administrator),
;   - the install folder,
;   - BirdCull's interface language (中文 / English / follow Windows): written to the per-user setting BirdCull reads
;     at start (HKCU\Software\BirdCull\BirdCull, value "language", the same one 设置 > 语言 changes).
;     Silent installs take /APPLANG=zh|en|auto.
; languages\ChineseSimplified.isl is the user-contributed Chinese (Simplified) translation from the Inno Setup
; repository (jrsoftware/issrc, Files\Languages\Unofficial, tag is-6_7_3), saved with a UTF-8 BOM.
;
; Online installer (/DOnline /DPayloadDir=<folder from packaging\build_online.py>): one small Setup.exe that
; downloads while installing. BirdCull's own files (about 0.5 GB, zip parts) come from the GitHub release
; v<AppVersion>; PyTorch comes from its official wheels, from download.pytorch.org or, when Windows' region is set to China, from the Aliyun
; mirror first (the other source is tried when one fails). A page asks for "NVIDIA graphics (CUDA)" (PyTorch GPU
; wheel, 3.3 GB) or "AMD or Intel graphics (DirectML)" (CPU wheels of torch and torchvision, 0.2 GB, plus the ONNX
; part of BirdCull, 0.4 GB: BirdCull runs those models through DirectML on AMD / Intel GPUs, integrated ones too, or
; on the CPU when the GPU is slower), preselected from the NVIDIA driver (nvcuda.dll). The second choice is not
; called "CPU only": owners of fast AMD cards would read that as "no acceleration for AMD".
; Each choice shows its whole download; the Ready page splits it into BirdCull, DirectML models and PyTorch.
; Every download is checked against its SHA-256; after a failure, Retry goes on from the file that failed.
; Options: /TORCH=gpu|cpu  /MIRROR=aliyun|pytorch  /PARTSURL=<base URL of the parts, ending in />.

#define AppName "BirdCull"
#ifndef AppVersion
  #define AppVersion "2.1"
#endif
#ifndef Dist
  #define Dist "..\..\dist\BirdCull"
#endif
#ifndef Suffix
  #define Suffix ""
#endif
#ifdef Online
  #ifndef PayloadDir
    #error Online needs /DPayloadDir=<output folder of packaging\build_online.py>
  #endif
  #define PartsUrl "https://github.com/GabrielWon230446/BirdCull/releases/download/v" + AppVersion + "/"
#endif

[Setup]
AppId={{6C1E2B4A-7D3F-4B8E-9A51-0B1DC0110001}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppName}
DefaultDirName={autopf}\{#AppName}
DisableDirPage=no
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ShowLanguageDialog=yes
LanguageDetectionMethod=uilanguage
OutputDir=..\..\dist
#ifdef Online
OutputBaseFilename=BirdCull-Setup-{#AppVersion}-online{#Suffix}
#else
OutputBaseFilename=BirdCull-Setup-{#AppVersion}{#Suffix}
#endif
SetupIconFile=..\birdcull\gui\birdcull.ico
UninstallDisplayIcon={app}\BirdCull.exe
UninstallDisplayName={#AppName}
#ifdef Online
Compression=lzma2/max
SolidCompression=yes
; .zip parts and .whl wheels (mapped to .zip in InitializeSetup)
ArchiveExtraction=full
#else
Compression=lzma2/fast
SolidCompression=no
DiskSpanning=yes
; under GitHub Releases' 2 GiB limit per file
DiskSliceSize=2000000000
#endif
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
WizardStyle=modern
LicenseFile={#Dist}\_internal\NOTICE.txt
CloseApplications=yes

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "zh"; MessagesFile: "languages\ChineseSimplified.isl"

[CustomMessages]
en.AppLangTitle=BirdCull interface language
en.AppLangDesc=Which language should BirdCull use?
en.AppLangSub=BirdCull opens in the language chosen here. It can be changed later under Settings > Language (after a restart).
en.AppLangZh=中文 (Chinese)
en.AppLangEn=English
en.AppLangAuto=Follow Windows: Chinese when the Windows display language is Chinese, otherwise English
en.AppLangReady=BirdCull interface language:
zh.AppLangTitle=BirdCull 界面语言
zh.AppLangDesc=BirdCull 使用哪种语言？
zh.AppLangSub=BirdCull 将以这里选择的语言打开。之后可在“设置 > 语言”中更改，重新启动后生效。
zh.AppLangZh=中文
zh.AppLangEn=English（英文）
zh.AppLangAuto=跟随 Windows：Windows 显示语言为中文时使用中文，否则使用英文
zh.AppLangReady=BirdCull 界面语言：
#ifdef Online
en.ComputeTitle=Processing
en.ComputeDesc=How should BirdCull run its models?
en.ComputeSub=Both choices use the graphics card: NVIDIA cards through CUDA, AMD and Intel graphics through DirectML. How much faster BirdCull runs depends on the card itself.%n%nOn a computer without a dedicated graphics card, choose the second option: BirdCull compares the integrated graphics with the processor and uses whichever is faster.%n%nBirdCull is downloaded from GitHub; PyTorch, which runs the models, from the official PyTorch site (when Windows' region is set to China, its Aliyun mirror is tried first).
en.ComputeGpuName=NVIDIA graphics (CUDA acceleration)
en.ComputeCpuName=AMD or Intel graphics (DirectML acceleration)
en.ComputeSize=: %1 to download in all
en.ComputeGpuMissing=(no NVIDIA graphics card found on this computer)
en.ComputeReady=Processing:
en.DownloadReady=To download:
en.DownloadTotal=%1 in all (BirdCull %2, PyTorch %3)
en.DownloadTotalDml=%1 in all (BirdCull %2, DirectML models %3, PyTorch %4)
en.DownloadTitle=Downloading
en.DownloadDesc=Downloading BirdCull and PyTorch. Keep the computer connected to the internet.
en.DownloadItem=File %1 of %2: %3 (%4)
en.DownloadFailed=Could not download %1:%n%n%2%nClick Retry to go on from this file; files already downloaded are kept. If downloading keeps failing, use the offline installer (BirdCull-Setup-{#AppVersion}.exe and its .bin files).
en.NoSpace=Not enough space on %1 for the downloads: about %2 is needed, %3 is free.
zh.ComputeTitle=运算方式
zh.ComputeDesc=BirdCull 用什么运行识别模型？
zh.ComputeSub=两种方式都使用显卡加速：NVIDIA 显卡通过 CUDA，AMD 和 Intel 显卡通过 DirectML。加速效果取决于显卡本身的性能。%n%n没有独立显卡的电脑请选第二项：BirdCull 会比较核显和处理器的速度，自动选用较快的一个。%n%nBirdCull 从 GitHub 下载；运行模型所需的 PyTorch 从 PyTorch 官方网站下载，Windows 地区设为中国时优先使用阿里云镜像。
zh.ComputeGpuName=NVIDIA 显卡（CUDA 加速）
zh.ComputeCpuName=AMD / Intel 显卡（DirectML 加速）
zh.ComputeSize=：共需下载约 %1
zh.ComputeGpuMissing=（这台电脑上未检测到 NVIDIA 显卡）
zh.ComputeReady=运算方式：
zh.DownloadReady=需要下载：
zh.DownloadTotal=共约 %1（BirdCull %2，PyTorch %3）
zh.DownloadTotalDml=共约 %1（BirdCull %2，DirectML 模型 %3，PyTorch %4）
zh.DownloadTitle=正在下载
zh.DownloadDesc=正在下载 BirdCull 和 PyTorch，请保持网络连接。
zh.DownloadItem=第 %1 / %2 个文件：%3（%4）
zh.DownloadFailed=无法下载 %1：%n%n%2%n点击“重试”从这个文件继续，已下载完的文件会保留。如果一直无法下载，可以改用离线安装包（BirdCull-Setup-{#AppVersion}.exe 及同名的 .bin 文件）。
zh.NoSpace=%1 空间不足，无法下载：约需 %2，目前可用 %3。
#endif

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
#ifdef Online
#include AddBackslash(PayloadDir) + "payload_files.iss"
#else
Source: "{#Dist}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
#endif

#ifdef Online
[UninstallDelete]
; unpacked from the downloaded archives
Type: filesandordirs; Name: "{app}\_internal"
Type: files; Name: "{app}\BirdCull.exe"
#endif

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\BirdCull.exe"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\BirdCull.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\BirdCull.exe"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent

[Code]
const
  SettingsKey = 'Software\BirdCull\BirdCull';  { QSettings("BirdCull", "BirdCull") on Windows }

var
  LangPage: TInputOptionWizardPage;
#ifdef Online
  ComputePage: TInputOptionWizardPage;
  DownloadPage: TDownloadWizardPage;
  INames, IShas, IUrl1, IUrl2, IKinds: TArrayOfString;
  ISizes: array of Int64;
  IDone: array of Boolean;
  Aborted: Boolean;

function GetUserGeoID(GeoClass: Integer): Integer; external 'GetUserGeoID@kernel32.dll stdcall';

function PartsBase: String;
begin
  Result := ExpandConstant('{param:PARTSURL|{#PartsUrl}}');
end;

procedure AddItem(const Name, Sha: String; const Size: Int64; const Url1, Url2, Kind: String);
var
  N: Integer;
begin
  N := GetArrayLength(INames);
  SetArrayLength(INames, N + 1); SetArrayLength(IShas, N + 1); SetArrayLength(ISizes, N + 1);
  SetArrayLength(IUrl1, N + 1); SetArrayLength(IUrl2, N + 1); SetArrayLength(IKinds, N + 1);
  SetArrayLength(IDone, N + 1);
  INames[N] := Name; IShas[N] := Sha; ISizes[N] := Size; IUrl1[N] := Url1; IUrl2[N] := Url2; IKinds[N] := Kind;
  IDone[N] := False;
end;

#include AddBackslash(PayloadDir) + "payload_code.iss"

function HasNvidia: Boolean;
begin
  Result := FileExists(ExpandConstant('{sys}\nvcuda.dll'));  { installed with every NVIDIA driver }
end;

function DefaultGpu: Boolean;
var
  T: String;
begin
  T := Lowercase(ExpandConstant('{param:TORCH|}'));
  if T = 'gpu' then
    Result := True
  else if T = 'cpu' then
    Result := False
  else
    Result := HasNvidia;
end;

function UseGpu: Boolean;
begin
  if ComputePage = nil then  { [Files] checks also run before the wizard pages exist }
    Result := DefaultGpu
  else
    Result := ComputePage.SelectedValueIndex = 0;
end;

function PreferAliyun: Boolean;
var
  M: String;
begin
  M := Lowercase(ExpandConstant('{param:MIRROR|}'));
  if M = 'aliyun' then
    Result := True
  else if M = 'pytorch' then
    Result := False
  else begin
    { mainland China: Windows' region setting is China (geo id 45). Not the display language: many people
      outside China use Windows in Chinese, and the mirror is slow from abroad (a slow download is not retried
      from the other source, only a failed one) }
    Result := GetUserGeoID(16) = 45;
    if Result then
      Log('Windows region: China (geo id 45), PyTorch from the Aliyun mirror first')
    else
      Log('Windows region: geo id ' + IntToStr(GetUserGeoID(16)) + ', PyTorch from download.pytorch.org first');
  end;
end;

{ 'app': always; 'gpu': PyTorch GPU wheel, NVIDIA choice; 'cpu': PyTorch CPU wheels and 'dml': the ONNX part
  (DirectML), with the AMD / Intel choice (which also covers computers that end up analysing on the CPU) }
function Needed(I: Integer): Boolean;
begin
  if IKinds[I] = 'app' then
    Result := True
  else if IKinds[I] = 'gpu' then
    Result := UseGpu
  else
    Result := not UseGpu;
end;

function KindBytes(const Kind: String): Int64;
var
  I: Integer;
begin
  Result := 0;
  for I := 0 to GetArrayLength(INames) - 1 do
    if IKinds[I] = Kind then
      Result := Result + ISizes[I];
end;

function SizeText(B: Int64): String;
var
  T: Int64;
begin
  if B >= 1000000000 then begin
    T := (B + 50000000) div 100000000;
    Result := IntToStr(T div 10) + '.' + IntToStr(T mod 10) + ' GB';
  end else
    Result := IntToStr((B + 500000) div 1000000) + ' MB';
end;

function TorchBytes: Int64;
begin
  if UseGpu then
    Result := KindBytes('gpu')
  else
    Result := KindBytes('cpu');
end;

{ BirdCull's own downloads for the chosen setup (the ONNX part only without the NVIDIA choice) }
function AppBytes: Int64;
begin
  Result := KindBytes('app');
  if not UseGpu then
    Result := Result + KindBytes('dml');
end;

function TryDownload(I, K, Total: Integer; var Err: String): Boolean;
var
  Urls: TArrayOfString;
  J: Integer;
begin
  Result := False;
  if IUrl2[I] = '' then begin
    SetArrayLength(Urls, 1);
    Urls[0] := IUrl1[I];
  end else begin
    SetArrayLength(Urls, 2);
    if PreferAliyun then begin
      Urls[0] := IUrl2[I];
      Urls[1] := IUrl1[I];
    end else begin
      Urls[0] := IUrl1[I];
      Urls[1] := IUrl2[I];
    end;
  end;
  for J := 0 to GetArrayLength(Urls) - 1 do begin
    try
      Log('Downloading ' + Urls[J]);
      if WizardSilent then
        DownloadTemporaryFile(Urls[J], INames[I], IShas[I], nil)
      else begin
        DownloadPage.Clear;
        DownloadPage.Add(Urls[J], INames[I], IShas[I]);
        { (no line may start with "[" here: Inno would read it as a section) }
        DownloadPage.Description := FmtMessage(CustomMessage('DownloadItem'), [IntToStr(K), IntToStr(Total),
          INames[I], SizeText(ISizes[I])]);
        DownloadPage.Download;
      end;
      Result := True;
      Exit;
    except
      if (not WizardSilent) and DownloadPage.AbortedByUser then begin
        Aborted := True;
        Exit;
      end;
      Err := Err + Urls[J] + #13#10 + GetExceptionMessage + #13#10;
      Log('Download failed: ' + Urls[J] + ': ' + GetExceptionMessage);
    end;
  end;
end;

function EnoughTempSpace: Boolean;
var
  Free, Total, Need: Int64;
  Drive: String;
begin
  Result := True;
  Need := AppBytes + TorchBytes + 300000000;
  Drive := ExtractFileDrive(ExpandConstant('{tmp}'));
  if GetSpaceOnDisk64(Drive, Free, Total) and (Free < Need) then begin
    SuppressibleMsgBox(FmtMessage(CustomMessage('NoSpace'), [Drive, SizeText(Need), SizeText(Free)]),
      mbCriticalError, MB_OK, IDOK);
    Result := False;
  end;
end;

{ Downloads every file the chosen setup needs into the temporary folder; files already downloaded (and checked)
  are skipped, so Retry goes on from the file that failed. }
function DownloadAll: Boolean;
var
  I, K, Total: Integer;
  Ok: Boolean;
  Err: String;
begin
  Result := False;
  Aborted := False;
  if not EnoughTempSpace then
    Exit;
  Total := 0;
  for I := 0 to GetArrayLength(INames) - 1 do
    if Needed(I) then
      Total := Total + 1;
  if not WizardSilent then
    DownloadPage.Show;
  try
    K := 0;
    for I := 0 to GetArrayLength(INames) - 1 do begin
      if not Needed(I) then
        Continue;
      K := K + 1;
      if IDone[I] then
        Continue;
      repeat
        Err := '';
        Ok := TryDownload(I, K, Total, Err);
        if (not Ok) and (Aborted or WizardSilent or
            (SuppressibleMsgBox(FmtMessage(CustomMessage('DownloadFailed'), [INames[I], Err]),
             mbError, MB_RETRYCANCEL, IDCANCEL) <> IDRETRY)) then
          Exit;
      until Ok;
      IDone[I] := True;
    end;
    Result := True;
  finally
    if not WizardSilent then
      DownloadPage.Hide;
  end;
end;

function InitializeSetup: Boolean;
begin
  MapArchiveExtensions('.whl', '.zip');  { a wheel is a zip archive }
  Result := True;
end;
#endif

function LangCode(Index: Integer): String;
begin
  case Index of
    0: Result := 'zh';
    1: Result := 'en';
  else
    Result := 'auto';
  end;
end;

procedure InitializeWizard;
var
  Current, Given, Caption: String;
begin
  LangPage := CreateInputOptionPage(wpSelectDir, CustomMessage('AppLangTitle'), CustomMessage('AppLangDesc'),
    CustomMessage('AppLangSub'), True, False);
  LangPage.Add(CustomMessage('AppLangZh'));
  LangPage.Add(CustomMessage('AppLangEn'));
  LangPage.Add(CustomMessage('AppLangAuto'));
#ifdef Online
  AddPayloads;
  ComputePage := CreateInputOptionPage(LangPage.ID, CustomMessage('ComputeTitle'), CustomMessage('ComputeDesc'),
    CustomMessage('ComputeSub'), True, False);
  { each choice shows its whole download (BirdCull included), so it matches the total on the Ready page }
  Caption := CustomMessage('ComputeGpuName')
    + FmtMessage(CustomMessage('ComputeSize'), [SizeText(KindBytes('app') + KindBytes('gpu'))]);
  if not HasNvidia then
    Caption := Caption + ' ' + CustomMessage('ComputeGpuMissing');
  ComputePage.Add(Caption);
  ComputePage.Add(CustomMessage('ComputeCpuName')
    + FmtMessage(CustomMessage('ComputeSize'), [SizeText(KindBytes('app') + KindBytes('dml') + KindBytes('cpu'))]));
  if DefaultGpu then
    ComputePage.SelectedValueIndex := 0
  else
    ComputePage.SelectedValueIndex := 1;
  DownloadPage := CreateDownloadPage(CustomMessage('DownloadTitle'), CustomMessage('DownloadDesc'), nil);
  DownloadPage.ShowBaseNameInsteadOfUrl := True;
#endif
  { preselected: /APPLANG=, else what BirdCull already uses on this account, else the installer's language }
  Given := Lowercase(ExpandConstant('{param:APPLANG|}'));
  if (Given = '') and RegQueryStringValue(HKEY_CURRENT_USER, SettingsKey, 'language', Current) then
    Given := Lowercase(Current);
  if Given = '' then
    Given := ActiveLanguage;
  if Given = 'zh' then
    LangPage.SelectedValueIndex := 0
  else if Given = 'en' then
    LangPage.SelectedValueIndex := 1
  else
    LangPage.SelectedValueIndex := 2;
end;

function UpdateReadyMemo(Space, NewLine, MemoUserInfoInfo, MemoDirInfo, MemoTypeInfo, MemoComponentsInfo,
  MemoGroupInfo, MemoTasksInfo: String): String;
begin
  Result := MemoDirInfo + NewLine + NewLine + CustomMessage('AppLangReady') + NewLine + Space
    + LangPage.CheckListBox.ItemCaption[LangPage.SelectedValueIndex];
#ifdef Online
  if UseGpu then
    Result := Result + NewLine + NewLine + CustomMessage('ComputeReady') + NewLine + Space
      + CustomMessage('ComputeGpuName') + NewLine + NewLine + CustomMessage('DownloadReady') + NewLine + Space
      + FmtMessage(CustomMessage('DownloadTotal'), [SizeText(AppBytes + TorchBytes),
        SizeText(KindBytes('app')), SizeText(TorchBytes)])
  else
    Result := Result + NewLine + NewLine + CustomMessage('ComputeReady') + NewLine + Space
      + CustomMessage('ComputeCpuName') + NewLine + NewLine + CustomMessage('DownloadReady') + NewLine + Space
      + FmtMessage(CustomMessage('DownloadTotalDml'), [SizeText(AppBytes + TorchBytes),
        SizeText(KindBytes('app')), SizeText(KindBytes('dml')), SizeText(TorchBytes)]);
#endif
  if MemoTasksInfo <> '' then
    Result := Result + NewLine + NewLine + MemoTasksInfo;
end;

#ifdef Online
function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := True;
  if CurPageID = wpReady then
    Result := DownloadAll;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  if WizardSilent and not DownloadAll then  { interactive installs downloaded on the Ready page already }
    Result := 'Download failed (see the setup log).';
end;
#endif

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
    RegWriteStringValue(HKEY_CURRENT_USER, SettingsKey, 'language', LangCode(LangPage.SelectedValueIndex));
end;
