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
Name: "contextmenu"; Description: "Меню «Office Studio» по правому клику на файле (В PDF, Сжать, Распознать…)"; GroupDescription: "Дополнительно:"
Name: "autostart"; Description: "Запускать вместе с Windows в трее (для папок-наблюдателей и Win+Shift+O)"; GroupDescription: "Дополнительно:"; Flags: unchecked

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Files]
; программа
Source: "..\dist\OfficeStudio\*"; DestDir: "{app}"; Excludes: "\ai\*"; Flags: ignoreversion recursesubdirs createallsubdirs
; движок встроенного ИИ
Source: "..\dist\OfficeStudio\ai\*"; DestDir: "{app}\ai"; Excludes: "\models\*"; Flags: ignoreversion recursesubdirs createallsubdirs
; модель: уже сжата; при обновлении программы те же файлы заново не копируются
Source: "..\dist\OfficeStudio\ai\models\*"; DestDir: "{app}\ai\models"; Flags: nocompression onlyifdoesntexist recursesubdirs createallsubdirs

[Registry]
Root: HKCU; Subkey: "Software\Classes\*\shell\OfficeStudio"; ValueType: string; ValueName: "MUIVerb"; ValueData: "Office Studio"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\*\shell\OfficeStudio"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\OfficeStudio.exe"; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\*\shell\OfficeStudio"; ValueType: string; ValueName: "SubCommands"; ValueData: ""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\*\shell\OfficeStudio\shell\01open"; ValueType: string; ValueName: "MUIVerb"; ValueData: "Открыть в Office Studio"; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\*\shell\OfficeStudio\shell\01open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\OfficeStudio.exe"" ""%1"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\*\shell\OfficeStudio\shell\02topdf"; ValueType: string; ValueName: "MUIVerb"; ValueData: "В PDF"; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\*\shell\OfficeStudio\shell\02topdf\command"; ValueType: string; ValueName: ""; ValueData: """{app}\OfficeStudio.exe"" --run topdf ""%1"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\*\shell\OfficeStudio\shell\03compress"; ValueType: string; ValueName: "MUIVerb"; ValueData: "Сжать"; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\*\shell\OfficeStudio\shell\03compress\command"; ValueType: string; ValueName: ""; ValueData: """{app}\OfficeStudio.exe"" --run compress ""%1"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\*\shell\OfficeStudio\shell\04ocr"; ValueType: string; ValueName: "MUIVerb"; ValueData: "Распознать текст"; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\*\shell\OfficeStudio\shell\04ocr\command"; ValueType: string; ValueName: ""; ValueData: """{app}\OfficeStudio.exe"" --run ocr ""%1"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\*\shell\OfficeStudio\shell\05toword"; ValueType: string; ValueName: "MUIVerb"; ValueData: "PDF → Word"; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\*\shell\OfficeStudio\shell\05toword\command"; ValueType: string; ValueName: ""; ValueData: """{app}\OfficeStudio.exe"" --run toword ""%1"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\*\shell\OfficeStudio\shell\06bg"; ValueType: string; ValueName: "MUIVerb"; ValueData: "Убрать фон с фото"; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\*\shell\OfficeStudio\shell\06bg\command"; ValueType: string; ValueName: ""; ValueData: """{app}\OfficeStudio.exe"" --run bgremove ""%1"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\*\shell\OfficeStudio\shell\07ask"; ValueType: string; ValueName: "MUIVerb"; ValueData: "Спросить ИИ…"; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\*\shell\OfficeStudio\shell\07ask\command"; ValueType: string; ValueName: ""; ValueData: """{app}\OfficeStudio.exe"" --run ask ""%1"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\*\shell\OfficeStudio\shell\08zip"; ValueType: string; ValueName: "MUIVerb"; ValueData: "Упаковать в ZIP"; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\*\shell\OfficeStudio\shell\08zip\command"; ValueType: string; ValueName: ""; ValueData: """{app}\OfficeStudio.exe"" --run zip ""%1"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\*\shell\OfficeStudio\shell\09unzip"; ValueType: string; ValueName: "MUIVerb"; ValueData: "Распаковать здесь"; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\*\shell\OfficeStudio\shell\09unzip\command"; ValueType: string; ValueName: ""; ValueData: """{app}\OfficeStudio.exe"" --run unzip ""%1"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\*\shell\OfficeStudio\shell\10lock"; ValueType: string; ValueName: "MUIVerb"; ValueData: "Зашифровать паролем…"; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\*\shell\OfficeStudio\shell\10lock\command"; ValueType: string; ValueName: ""; ValueData: """{app}\OfficeStudio.exe"" --run lock ""%1"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\*\shell\OfficeStudio\shell\11clean"; ValueType: string; ValueName: "MUIVerb"; ValueData: "Очистить скрытые данные"; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\*\shell\OfficeStudio\shell\11clean\command"; ValueType: string; ValueName: ""; ValueData: """{app}\OfficeStudio.exe"" --run clean ""%1"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "OfficeStudio"; ValueData: """{app}\OfficeStudio.exe"" --tray"; Flags: uninsdeletevalue; Tasks: autostart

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
