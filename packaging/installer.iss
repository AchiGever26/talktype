; Inno Setup script. Per-user install: no admin rights, fewer UAC/AV issues.
; Build: iscc packaging\installer.iss  (after PyInstaller has produced dist\TalkType)

#define AppName "TalkType"
#ifndef AppVersion
  #define AppVersion "0.4.0"
#endif

[Setup]
AppId={{8E1B6E42-3C87-4C11-9A47-TalkType001}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=TalkType contributors
AppPublisherURL=https://github.com/AchiGever26/talktype
DefaultDirName={localappdata}\Programs\{#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputBaseFilename=TalkType-Setup-{#AppVersion}
OutputDir=Output
Compression=lzma2
SolidCompression=yes
UninstallDisplayIcon={app}\TalkType.exe
CloseApplications=yes

[Tasks]
Name: "startup"; Description: "Start {#AppName} when Windows starts"; GroupDescription: "Options:"

[Files]
Source: "..\dist\TalkType\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{userprograms}\{#AppName}"; Filename: "{app}\TalkType.exe"

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; \
    ValueType: string; ValueName: "TalkType"; ValueData: """{app}\TalkType.exe"""; \
    Flags: uninsdeletevalue; Tasks: startup

[Run]
Filename: "{app}\TalkType.exe"; Description: "Launch {#AppName}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; Models are large; remove them. Settings/history in %APPDATA% are left for the user.
Type: filesandordirs; Name: "{localappdata}\TalkType"












