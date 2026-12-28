; Установщик Office Studio (Inno Setup 6)
#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif

[Setup]
AppId={{81827158-396A-48CB-999C-E139ACDB92C6}
AppName=Office Studio
AppVersion={#AppVersion}
AppVerName=Office Studio {#AppVersion}
AppPublisher=Office Studio
DefaultDirName={localappdata}\Programs\Office Studio
DefaultGroupName=Office Studio
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=OfficeStudio-Setup
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\OfficeStudio.exe
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes

[Languages]
Name: "ru"; MessagesFile: "compiler:Languages\Russian.isl"

[Tasks]
Name: "desktopicon"; Description: "Значок на рабочем столе"; GroupDescription: "Дополнительно:"
Name: "sendto"; Description: "Пункт «Отправить → Office Studio» в меню файлов"; GroupDescription: "Дополнительно:"

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\OfficeStudio\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Office Studio"; Filename: "{app}\OfficeStudio.exe"
Name: "{group}\Удалить Office Studio"; Filename: "{uninstallexe}"
Name: "{userdesktop}\Office Studio"; Filename: "{app}\OfficeStudio.exe"; Tasks: desktopicon
Name: "{usersendto}\Office Studio"; Filename: "{app}\OfficeStudio.exe"; Tasks: sendto

[Run]
Filename: "{app}\OfficeStudio.exe"; Description: "Запустить Office Studio"; Flags: nowait postinstall skipifsilent
