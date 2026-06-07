; Inno Setup script — builds a normal Windows installer (PersonalAI-Setup.exe)
; Requires Inno Setup 6 (free): https://jrsoftware.org/isdl.php
; Build the app first with PyInstaller (see build_installer.bat).

[Setup]
AppName=Personal AI
AppVersion=1.0
AppPublisher=smafnan
DefaultDirName={autopf}\Personal AI
DefaultGroupName=Personal AI
DisableProgramGroupPage=yes
OutputDir=Output
OutputBaseFilename=PersonalAI-Setup
SetupIconFile=icon.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Additional icons:"

[Files]
Source: "dist\PersonalAI.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "icon.ico"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\Personal AI"; Filename: "{app}\PersonalAI.exe"; IconFilename: "{app}\icon.ico"
Name: "{group}\Uninstall Personal AI"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Personal AI"; Filename: "{app}\PersonalAI.exe"; IconFilename: "{app}\icon.ico"; Tasks: desktopicon

[Run]
Filename: "{app}\PersonalAI.exe"; Description: "Launch Personal AI"; Flags: nowait postinstall skipifsilent
