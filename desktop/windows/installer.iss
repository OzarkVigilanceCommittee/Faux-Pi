; Installs for the current user only, so Windows never asks for an administrator.
#define V Trim(FileRead(FileOpen("..\VERSION")))
[Setup]
AppId={{6C0E4B0C-7B0D-4B8E-9E63-3C9D1F2A8D15}
AppName=Faux Pi
AppVersion={#V}
AppVerName=Faux Pi {#V}
AppPublisher=Windows fork of Faux Pi by OzarkVigilanceCommittee
DefaultDirName={localappdata}\Programs\Faux Pi
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
OutputDir=..\dist
OutputBaseFilename=Faux-Pi-Windows-{#V}-Setup
SetupIconFile=app.ico
UninstallDisplayIcon={app}\Faux Pi.exe
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes
AppMutex=Local\FauxPiApp,Local\FauxPiStep
CloseApplications=no
[InstallDelete]
Type: filesandordirs; Name: "{app}\*"
[Files]
Source: "..\build\win\Faux Pi\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
[Icons]
Name: "{userprograms}\Faux Pi"; Filename: "{app}\Faux Pi.exe"
Name: "{userdesktop}\Faux Pi"; Filename: "{app}\Faux Pi.exe"; Tasks: desktop
[Tasks]
Name: desktop; Description: "Put a shortcut on the desktop"; Flags: unchecked
[Run]
Filename: "{app}\Faux Pi.exe"; Description: "Open Faux Pi"; Flags: nowait postinstall skipifsilent
; Backups and logs live in the person's "Faux Pi" folder and are never removed.
[UninstallDelete]
Type: filesandordirs; Name: "{localappdata}\Faux Pi\Window"
Type: filesandordirs; Name: "{localappdata}\Faux Pi\kit"
