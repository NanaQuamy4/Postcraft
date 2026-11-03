; Inno Setup script for Postcraft-Setup.exe
; Build everything with: powershell -File packaging\build.ps1
;
; Installs for the current user only (no admin rights needed).
; The user's designs and settings live in %LOCALAPPDATA%\Postcraft and are
; kept on uninstall, so reinstalling or updating never loses them.

#define AppName "Postcraft"
#define AppVersion "0.3.0"
#define AppExe "Postcraft.exe"

[Setup]
; Never change AppId: Windows uses it to recognise updates of the same app
AppId={{04412DD9-717E-4113-A6CF-38657AB7440B}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppName}
AppPublisherURL=https://github.com/NanaQuamy4/Postcraft
AppSupportURL=https://github.com/NanaQuamy4/Postcraft/issues
LicenseFile=..\LICENSE
DefaultDirName={localappdata}\Programs\{#AppName}
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=Output
OutputBaseFilename=Postcraft-Setup-{#AppVersion}
SetupIconFile=postcraft.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
WizardStyle=modern
Compression=lzma2/ultra
SolidCompression=yes

[Tasks]
Name: "desktopicon"; Description: "Put a Postcraft shortcut on my desktop"
Name: "startup"; Description: "Start Postcraft when I sign in, so scheduled posts go out while my PC is on"

[Files]
Source: "..\dist\Postcraft\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\LICENSE"; DestDir: "{app}"; DestName: "LICENSE.txt"; Flags: ignoreversion

[Icons]
Name: "{userprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{userdesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Registry]
; Same entry the tray menu's "Start when I sign in" switches on and off
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "{#AppName}"; \
  ValueData: """{app}\{#AppExe}"" --background"; Tasks: startup; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueName: "{#AppName}"; \
  Flags: deletevalue uninsdeletevalue; Tasks: not startup

[Run]
Filename: "{app}\{#AppExe}"; Description: "Open Postcraft now"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/f /im {#AppExe}"; Flags: runhidden; RunOnceId: "StopPostcraft"

[Code]
// Close a running Postcraft before updating its files
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  ResultCode: Integer;
begin
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/f /im {#AppExe}', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  Result := '';
end;
