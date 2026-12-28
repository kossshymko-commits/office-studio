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
Compression=lzma2/normal
SolidCompression=no
; встроенный ИИ весит несколько гигабайт: установщик делится на части по ~1,9 ГБ (лимит GitHub — 2 ГБ на файл)
DiskSpanning=yes
DiskSliceSize=1900000000
SlicesPerDisk=1
ReserveBytes=0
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
; программа
Source: "..\dist\OfficeStudio\*"; DestDir: "{app}"; Excludes: "\ai\*"; Flags: ignoreversion recursesubdirs createallsubdirs
; движок встроенного ИИ
Source: "..\dist\OfficeStudio\ai\*"; DestDir: "{app}\ai"; Excludes: "\models\*"; Flags: ignoreversion recursesubdirs createallsubdirs
; модель: уже сжата; при обновлении программы те же файлы заново не копируются
Source: "..\dist\OfficeStudio\ai\models\*"; DestDir: "{app}\ai\models"; Flags: nocompression onlyifdoesntexist recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Office Studio"; Filename: "{app}\OfficeStudio.exe"
Name: "{group}\Удалить Office Studio"; Filename: "{uninstallexe}"
Name: "{userdesktop}\Office Studio"; Filename: "{app}\OfficeStudio.exe"; Tasks: desktopicon
Name: "{usersendto}\Office Studio"; Filename: "{app}\OfficeStudio.exe"; Tasks: sendto

[UninstallDelete]
Type: filesandordirs; Name: "{app}\ai"

[Run]
Filename: "{app}\OfficeStudio.exe"; Description: "Запустить Office Studio"; Flags: nowait postinstall skipifsilent

[Code]
procedure StopBundledAI();
var
  Code: Integer;
begin
  { останавливаем только встроенный движок ИИ этой программы; отдельно установленную Ollama человека не трогаем }
  Exec(ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'),
       '-NoProfile -ExecutionPolicy Bypass -Command "Get-Process ollama -ErrorAction SilentlyContinue | ' +
       'Where-Object { $_.Path -like ''' + ExpandConstant('{app}') + '\ai\*'' } | Stop-Process -Force"',
       '', SW_HIDE, ewWaitUntilTerminated, Code);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  StopBundledAI();
  Result := '';
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usUninstall then
    StopBundledAI();
end;
