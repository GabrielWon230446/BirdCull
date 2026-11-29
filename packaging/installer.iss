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

#define AppName "BirdCull"
#ifndef AppVersion
  #define AppVersion "2.0"
#endif
#ifndef Dist
  #define Dist "..\..\dist\BirdCull"
#endif
#ifndef Suffix
  #define Suffix ""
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
OutputBaseFilename=BirdCull-Setup-{#AppVersion}{#Suffix}
SetupIconFile=..\birdcull\gui\birdcull.ico
UninstallDisplayIcon={app}\BirdCull.exe
UninstallDisplayName={#AppName}
Compression=lzma2/fast
SolidCompression=no
DiskSpanning=yes
; under GitHub Releases' 2 GiB limit per file
DiskSliceSize=2000000000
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

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "{#Dist}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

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
  Current, Given: String;
begin
  LangPage := CreateInputOptionPage(wpSelectDir, CustomMessage('AppLangTitle'), CustomMessage('AppLangDesc'),
    CustomMessage('AppLangSub'), True, False);
  LangPage.Add(CustomMessage('AppLangZh'));
  LangPage.Add(CustomMessage('AppLangEn'));
  LangPage.Add(CustomMessage('AppLangAuto'));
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
  if MemoTasksInfo <> '' then
    Result := Result + NewLine + NewLine + MemoTasksInfo;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
    RegWriteStringValue(HKEY_CURRENT_USER, SettingsKey, 'language', LangCode(LangPage.SelectedValueIndex));
end;
