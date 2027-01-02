; Instalador oficial nativo do Apex AI (Inno Setup 6)
; Substitui o antigo empacotamento PyInstaller --onefile + PowerShell para eliminar falsos positivos heuristicos.

#ifndef AppVersion
  #define AppVersion "2.3.0"
#endif
#ifndef SourceDir
  #error SourceDir obrigatorio (/DSourceDir=...)
#endif
#ifndef OutputDir
  #error OutputDir obrigatorio (/DOutputDir=...)
#endif
#ifndef OutputBaseFilename
  #define OutputBaseFilename "ApexAI-Setup-" + AppVersion
#endif
#ifndef IconFile
  #error IconFile obrigatorio (/DIconFile=...)
#endif
#ifndef IconHash
  #define IconHash "00000000"
#endif
; Mesmo nome de APP_RUNNING_MUTEX em src/diagnostics/single_instance.py: o app o segura enquanto esta aberto.
#define AppRunningMutex "ApexAI_Running"

[Setup]
AppId={{4F8A9C2E-7B3D-4A1E-9C6F-2B8D5E1A4700}
AppName=Apex AI
AppVersion={#AppVersion}
AppVerName=Apex AI v{#AppVersion}
AppPublisher=Paddock 47 / Apex AI
AppPublisherURL=https://github.com/ErikPervious/apex-ai
AppSupportURL=https://github.com/ErikPervious/apex-ai/issues
AppUpdatesURL=https://github.com/ErikPervious/apex-ai/releases
DefaultDirName={localappdata}\ApexAI
DefaultGroupName=Apex AI
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
UsePreviousAppDir=yes
OutputDir={#OutputDir}
OutputBaseFilename={#OutputBaseFilename}
SetupIconFile={#IconFile}
UninstallDisplayIcon={app}\apex_ai_{#IconHash}.ico
UninstallDisplayName=Apex AI
WizardStyle=modern
#ifdef WizardImageFile
WizardImageFile={#WizardImageFile}
#endif
#ifdef WizardSmallImageFile
WizardSmallImageFile={#WizardSmallImageFile}
#endif
Compression=lzma2/normal
SolidCompression=no
CloseApplications=force
CloseApplicationsFilter=*.exe
RestartApplications=no
ChangesAssociations=yes
VersionInfoVersion={#AppVersion}.0
VersionInfoCompany=Paddock 47 / Apex AI
VersionInfoDescription=Instalador Oficial do Apex AI (iRacing e Le Mans Ultimate)
VersionInfoProductName=Apex AI
VersionInfoProductVersion={#AppVersion}
VersionInfoCopyright=Copyright (C) 2026 Paddock 47 / Apex AI (MIT)

[Languages]
Name: "ptbr"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "Criar atalho do Apex AI na Área de Trabalho"; GroupDescription: "Atalhos adicionais:"
Name: "mockicon"; Description: "Criar atalho de Teste (Modo Mock, sem abrir o jogo) na Área de Trabalho"; GroupDescription: "Atalhos adicionais:"

[InstallDelete]
Type: filesandordirs; Name: "{app}\app"
Type: files; Name: "{app}\apex_ai_*.ico"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}\app"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#IconFile}"; DestDir: "{app}"; DestName: "apex_ai.ico"; Flags: ignoreversion
Source: "{#IconFile}"; DestDir: "{app}"; DestName: "apex_ai_{#IconHash}.ico"; Flags: ignoreversion

[Icons]
Name: "{group}\Apex AI"; Filename: "{app}\app\ApexAI.exe"; WorkingDir: "{app}\app"; IconFilename: "{app}\apex_ai_{#IconHash}.ico"; Comment: "Apex AI — Engenheiro de Corrida para iRacing e Le Mans Ultimate"
Name: "{group}\Apex AI (Teste Mock)"; Filename: "{app}\app\ApexAI.exe"; Parameters: "--mode mock"; WorkingDir: "{app}\app"; IconFilename: "{app}\apex_ai_{#IconHash}.ico"; Comment: "Apex AI em modo de simulacao (sem precisar abrir o jogo)"
Name: "{group}\Desinstalar Apex AI"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Apex AI"; Filename: "{app}\app\ApexAI.exe"; WorkingDir: "{app}\app"; IconFilename: "{app}\apex_ai_{#IconHash}.ico"; Comment: "Apex AI — Engenheiro de Corrida para iRacing e Le Mans Ultimate"; Tasks: desktopicon
Name: "{autodesktop}\Apex AI (Teste Mock)"; Filename: "{app}\app\ApexAI.exe"; Parameters: "--mode mock"; WorkingDir: "{app}\app"; IconFilename: "{app}\apex_ai_{#IconHash}.ico"; Comment: "Apex AI em modo de simulacao (sem precisar abrir o jogo)"; Tasks: mockicon

[Run]
Filename: "{app}\app\ApexAI.exe"; Description: "Abrir o Apex AI agora"; WorkingDir: "{app}\app"; Flags: nowait postinstall skipifsilent
Filename: "{app}\app\ApexAI.exe"; WorkingDir: "{app}\app"; Flags: nowait skipifnotsilent; Check: ShouldRelaunch

[UninstallDelete]
Type: filesandordirs; Name: "{app}\app"
Type: files; Name: "{app}\apex_ai.ico"
Type: files; Name: "{app}\apex_ai_*.ico"
Type: dirifempty; Name: "{app}"

[Code]
function HasCmdArg(const Target: string): Boolean;
var
  I: Integer;
  Arg: string;
  UpperTarget: string;
begin
  Result := False;
  UpperTarget := Uppercase(Target);
  for I := 1 to ParamCount do
  begin
    Arg := Uppercase(ParamStr(I));
    if Arg = UpperTarget then
    begin
      Result := True;
      Exit;
    end;
  end;
end;

function ShouldRelaunch: Boolean;
begin
  Result := WizardSilent and (HasCmdArg('/RELAUNCH') or HasCmdArg('--relaunch'));
end;

function InitializeSetup(): Boolean;
var
  Params: string;
  ResultCode: Integer;
begin
  Result := True;
  { Compatibilidade transparente com auto-updater legado (v1.2.0 / v2.0.0) que passa --silent }
  if HasCmdArg('--silent') and (not WizardSilent) then
  begin
    Params := '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /CLOSEAPPLICATIONS /SP-';
    if HasCmdArg('--relaunch') or HasCmdArg('/RELAUNCH') then
      Params := Params + ' /RELAUNCH';
    Exec(ExpandConstant('{srcexe}'), Params, '', SW_SHOW, ewNoWait, ResultCode);
    Result := False;
  end;
end;

{ Com o app aberto (inclusive so na bandeja) os arquivos de app\ ficam presos e a pasta seria apagada pela metade. }
function InitializeUninstall(): Boolean;
var
  Waited: Integer;
begin
  Result := True;
  Waited := 0;
  while CheckForMutexes('{#AppRunningMutex}') do
  begin
    if UninstallSilent then
    begin
      { Sem ninguem para responder: espera ate 10 s o app sair e desiste sem apagar nada }
      if Waited >= 10000 then
      begin
        Result := False;
        Exit;
      end;
      Sleep(500);
      Waited := Waited + 500;
    end
    else if MsgBox('O Apex AI está aberto (ele pode estar só na bandeja, ao lado do relógio).' + #13#10 + #13#10 +
      'Feche o Apex AI e clique em Repetir para desinstalar, ou em Cancelar para desistir.',
      mbError, MB_RETRYCANCEL) <> IDRETRY then
    begin
      Result := False;
      Exit;
    end;
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
  begin
    { Remove entrada legada do instalador antigo para evitar duplicidade em Aplicativos Instalados }
    RegDeleteKeyIncludingSubkeys(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Uninstall\ApexAI');
  end;
end;
