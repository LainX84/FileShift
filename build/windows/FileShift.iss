; Installer Windows di FileShift (Inno Setup 6.3+).
; Si usa tramite build/build.py --installer, che passa le definizioni:
;   AppVersion, SourceDir (cartella da installare), RepoRoot, OutputDir, OutputBase
; Compilazione manuale (dopo una build a cartella):
;   ISCC /DAppVersion=1.0.0 /DSourceDir=..\..\.build-cache\installer\FileShift ^
;        /DRepoRoot=..\.. /DOutputDir=..\..\dist /DOutputBase=FileShift-setup FileShift.iss
;
; Installazione per l'utente corrente (senza diritti di amministratore) oppure per
; tutti gli utenti: lo sceglie l'utente all'avvio. Impostazioni e log restano in
; %APPDATA%\FileShift e non vengono toccati dalla disinstallazione.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef RepoRoot
  #define RepoRoot "..\.."
#endif
#ifndef SourceDir
  #define SourceDir RepoRoot + "\.build-cache\installer\FileShift"
#endif
#ifndef OutputDir
  #define OutputDir RepoRoot + "\dist"
#endif
#ifndef OutputBase
  #define OutputBase "FileShift-" + AppVersion + "-windows-x64-setup"
#endif
#ifndef AppURL
  #define AppURL "https://github.com/LainX84/FileShift"
#endif

#define AppName "FileShift"
#define AppExe "FileShift.exe"

[Setup]
; AppId identifica l'app per aggiornamenti e disinstallazione: non cambiarlo mai.
AppId={{6F1C2B9E-3D4A-4F8B-9E27-5A0C1D7E8B42}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=LainX84
AppPublisherURL={#AppURL}
AppSupportURL={#AppURL}/issues
AppUpdatesURL={#AppURL}/releases
VersionInfoVersion={#AppVersion}
VersionInfoProductName={#AppName}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#OutputDir}
OutputBaseFilename={#OutputBase}
SetupIconFile={#RepoRoot}\assets\icon.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName} {#AppVersion}
LicenseFile={#RepoRoot}\LICENSE
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
ChangesEnvironment=yes
ShowLanguageDialog=auto

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "italian"; MessagesFile: "compiler:Languages\Italian.isl"

[CustomMessages]
english.AddToPath=Add FileShift-cli to the PATH (use it from any terminal)
italian.AddToPath=Aggiungi FileShift-cli al PATH (utilizzabile da qualsiasi terminale)
english.FolderMenu=Add "Rename with FileShift" to the folder context menu
italian.FolderMenu=Aggiungi "Rinomina con FileShift" al menu contestuale delle cartelle
english.FolderMenuText=Rename with FileShift
italian.FolderMenuText=Rinomina con FileShift
english.Integration=Integration:
italian.Integration=Integrazione:

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "foldermenu"; Description: "{cm:FolderMenu}"; GroupDescription: "{cm:Integration}"; Flags: unchecked
Name: "addtopath"; Description: "{cm:AddToPath}"; GroupDescription: "{cm:Integration}"; Flags: unchecked

[InstallDelete]
; file di una versione precedente che non esistono più nella nuova
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Registry]
; "Rinomina con FileShift" sulle cartelle (HKA = utente corrente o tutti gli utenti)
Root: HKA; Subkey: "Software\Classes\Directory\shell\FileShift"; ValueType: string; ValueName: ""; ValueData: "{cm:FolderMenuText}"; Flags: uninsdeletekey; Tasks: foldermenu
Root: HKA; Subkey: "Software\Classes\Directory\shell\FileShift"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\{#AppExe}"",0"; Tasks: foldermenu
Root: HKA; Subkey: "Software\Classes\Directory\shell\FileShift\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" ""%1"""; Tasks: foldermenu

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent

[Code]
const
  UserEnvKey = 'Environment';
  SystemEnvKey = 'SYSTEM\CurrentControlSet\Control\Session Manager\Environment';

function EnvRoot: Integer;
begin
  if IsAdminInstallMode then
    Result := HKEY_LOCAL_MACHINE
  else
    Result := HKEY_CURRENT_USER;
end;

function EnvKey: String;
begin
  if IsAdminInstallMode then
    Result := SystemEnvKey
  else
    Result := UserEnvKey;
end;

{ Aggiunge Dir al PATH (utente o sistema) se non c'è già. }
procedure AddToPath(Dir: String);
var
  Paths: String;
begin
  if not RegQueryStringValue(EnvRoot, EnvKey, 'Path', Paths) then
    Paths := '';
  if Pos(';' + Uppercase(Dir) + ';', ';' + Uppercase(Paths) + ';') > 0 then
    exit;
  if (Paths <> '') and (Copy(Paths, Length(Paths), 1) <> ';') then
    Paths := Paths + ';';
  RegWriteExpandStringValue(EnvRoot, EnvKey, 'Path', Paths + Dir);
end;

{ Toglie Dir dal PATH lasciando intatte le altre voci. }
procedure RemoveFromPath(Dir: String);
var
  Paths, Wrapped: String;
  P: Integer;
begin
  if not RegQueryStringValue(EnvRoot, EnvKey, 'Path', Paths) then
    exit;
  Wrapped := ';' + Paths + ';';
  P := Pos(';' + Uppercase(Dir) + ';', Uppercase(Wrapped));
  if P = 0 then
    exit;
  Delete(Wrapped, P, Length(Dir) + 1);
  Paths := Copy(Wrapped, 2, Length(Wrapped) - 2);
  RegWriteExpandStringValue(EnvRoot, EnvKey, 'Path', Paths);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
  begin
    if WizardIsTaskSelected('addtopath') then
      AddToPath(ExpandConstant('{app}'))
    else
      RemoveFromPath(ExpandConstant('{app}'));
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
    RemoveFromPath(ExpandConstant('{app}'));
end;
