
#define MyAppName "Folder Locker"
#define MyAppVersion "9.0.0"
#define MyAppPublisher "Arnav Bharadwaj"
#define MyAppExeName "Folder Locker.exe"

[Setup]
AppId={{REPLACE-WITH-YOUR-GUID}}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\Folder Locker
DefaultGroupName=Folder Locker
UninstallDisplayIcon={app}\{#MyAppExeName}
OutputDir=Installer
OutputBaseFilename=Folder-Locker-Setup-v9.0.0
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"; Flags: unchecked

[Files]
Source: "dist\Folder Locker\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Folder Locker"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\Folder Locker"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Launch Folder Locker"; Flags: postinstall nowait skipifsilent
