; =============================================================================
; SteamCard.iss — Inno Setup installer script
; Produces:  dist\SteamCard-Setup.exe
;
; Requirements:
;   - Inno Setup 6  (https://jrsoftware.org/isdl.php)
;   - Run "build.bat dist" first to produce dist\SteamCard.exe
;
; Build:
;   ISCC.exe installer\SteamCard.iss
;   — or —
;   build.bat installer
; =============================================================================

#define AppName      "Steam Card"
#define AppVersion   "1.0.0"
#define AppPublisher "Your Name"
#define AppURL       "https://sourceforge.net/projects/steam-card-launcher"
#define AppExeName   "SteamCard.exe"
#define AppId        "{{A1B2C3D4-E5F6-7890-ABCD-EF1234567890}"

[Setup]
AppId                    = {#AppId}
AppName                  = {#AppName}
AppVersion               = {#AppVersion}
AppPublisher             = {#AppPublisher}
AppPublisherURL          = {#AppURL}
AppSupportURL            = {#AppURL}
AppUpdatesURL            = {#AppURL}

; Install to user's AppData by default (no UAC prompt required)
DefaultDirName           = {localappdata}\{#AppName}
DefaultGroupName         = {#AppName}
DisableProgramGroupPage  = yes

; Output
OutputDir                = {#SourcePath}\..\dist
OutputBaseFilename       = SteamCard-Setup
SetupIconFile            = {#SourcePath}\..\assets\icon.ico
UninstallDisplayIcon     = {app}\{#AppExeName}

; Compression
Compression              = lzma2/ultra64
SolidCompression         = yes
LZMAUseSeparateProcess   = yes

; Appearance
WizardStyle              = modern
WizardSmallImageFile     = {#SourcePath}\..\assets\icon.ico

; Minimum Windows version: Windows 10
MinVersion               = 10.0

; Don't require admin — installs per-user
PrivilegesRequired       = lowest
PrivilegesRequiredOverridesAllowed = commandline

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
; Desktop shortcut — off by default, user can opt in
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; \
    GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

; Auto-start with Windows — off by default
Name: "startup"; Description: "Start Steam Card automatically with Windows"; \
    GroupDescription: "Other options:"; Flags: unchecked

[Files]
; Main executable (built by PyInstaller)
Source: "{#SourcePath}\..\dist\{#AppExeName}"; \
    DestDir: "{app}"; \
    Flags: ignoreversion

; App icon (used by shortcuts)
Source: "{#SourcePath}\..\assets\icon.ico"; \
    DestDir: "{app}\assets"; \
    Flags: ignoreversion

[Icons]
; Start Menu shortcut
Name: "{group}\{#AppName}"; \
    Filename: "{app}\{#AppExeName}"; \
    IconFilename: "{app}\assets\icon.ico"; \
    Comment: "Launch Steam games by tapping NFC cards"

; Start Menu — Uninstall entry
Name: "{group}\Uninstall {#AppName}"; \
    Filename: "{uninstallexe}"

; Desktop shortcut (optional, user-selected above)
Name: "{autodesktop}\{#AppName}"; \
    Filename: "{app}\{#AppExeName}"; \
    IconFilename: "{app}\assets\icon.ico"; \
    Tasks: desktopicon

[Registry]
; Auto-start with Windows (optional, user-selected above)
Root: HKCU; \
    Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; \
    ValueType: string; \
    ValueName: "{#AppName}"; \
    ValueData: """{app}\{#AppExeName}"""; \
    Flags: uninsdeletevalue; \
    Tasks: startup

[Run]
; Offer to launch after install
Filename: "{app}\{#AppExeName}"; \
    Description: "{cm:LaunchProgram,{#StringChange(AppName, '&', '&&')}}"; \
    Flags: nowait postinstall skipifsilent

[UninstallRun]
; Kill the running app before uninstall
Filename: "taskkill.exe"; \
    Parameters: "/f /im {#AppExeName}"; \
    Flags: runhidden skipifdoesntexist

[Code]
// Kill any running instance before upgrading
procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssInstall then
  begin
    Exec('taskkill.exe', '/f /im {#AppExeName}', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  end;
end;
