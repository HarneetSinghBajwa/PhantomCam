#ifndef AppVersion
  #error Use package.py to supply the release version
#endif
#ifndef LauncherHash
  #error Use package.py to supply the verified launcher hash
#endif
#define Vendor "PhantomCam contributors"
#define Project "https://github.com/HarneetSinghBajwa/PhantomCam"
#define Payload "{app}\versions\" + AppVersion

[Setup]
AppId={{D4E326B3-5F45-47A4-9532-814EA5DADC95}
AppName=PhantomCam
AppVersion={#AppVersion}
AppPublisher={#Vendor}
AppPublisherURL={#Project}
AppSupportURL={#Project}/issues
AppUpdatesURL={#Project}/releases
VersionInfoVersion={#WinVersion}
VersionInfoProductVersion={#WinVersion}
VersionInfoProductTextVersion={#AppVersion}
VersionInfoCompany={#Vendor}
AppMutex=Local\PhantomCamDesktop_4ea71
CloseApplications=no
RestartApplications=no
MinVersion=10.0.22000
ArchitecturesAllowed=x64os
ArchitecturesInstallIn64BitMode=x64os
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\PhantomCam
DisableDirPage=yes
DisableProgramGroupPage=yes
WizardStyle=modern
SetupIconFile=..\.build\PhantomCam.ico
LicenseFile=..\LICENSE
InfoBeforeFile=Welcome.txt
OutputDir=..\.build\release
Compression=lzma2/fast
SolidCompression=yes
DiskSpanning=no
AllowCancelDuringInstall=yes
UninstallDisplayIcon={#Payload}\PhantomCam.exe
#ifdef Smoke
OutputBaseFilename=Smoke
Uninstallable=no
CreateUninstallRegKey=no
UsePreviousAppDir=no
UsePreviousTasks=no
#else
OutputBaseFilename=PhantomCam-{#AppVersion}-Setup-x64
#endif

[Files]
Source: "..\.build\dist\PhantomCam\*"; DestDir: "{#Payload}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\.build\Inno\license.txt"; DestDir: "{#Payload}\_internal\licenses"; DestName: "InnoSetup.txt"; Flags: ignoreversion; AfterInstall: CheckPayload

#ifndef Smoke
[Tasks]
Name: "desktopicon"; Description: "Add a desktop shortcut"; Flags: unchecked

[Icons]
Name: "{userprograms}\PhantomCam"; Filename: "{#Payload}\PhantomCam.exe"; WorkingDir: "{#Payload}"
Name: "{userdesktop}\PhantomCam"; Filename: "{#Payload}\PhantomCam.exe"; WorkingDir: "{#Payload}"; Tasks: desktopicon

[Run]
Filename: "{#Payload}\PhantomCam.exe"; Description: "Open PhantomCam and choose meeting setup or private practice"; Flags: postinstall skipifsilent nowait runasoriginaluser
#endif

[Code]
function InitializeSetup(): Boolean;
var
  OS: TWindowsVersion;
begin
  GetWindowsVersionEx(OS);
  Result := (OS.ProductType = 1) and (OS.Build >= 22000);
  if not Result then
    SuppressibleMsgBox('PhantomCam needs Windows 11 on an x64 PC.', mbError, MB_OK, IDOK);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Settings, Backup: String;
begin
  Result := '';
  if (not FileExists(ExpandConstant('{sys}\mf.dll'))) or
     (not FileExists(ExpandConstant('{sys}\mfplat.dll'))) or
     (not FileExists(ExpandConstant('{sys}\mfreadwrite.dll'))) then begin
    Result := 'Windows media components are missing. On Windows 11 N, add Media Feature Pack in Settings > Optional features, restart, then retry.';
    exit;
  end;
#ifndef Smoke
  Settings := ExpandConstant('{localappdata}\PhantomCam\settings.json');
  Backup := ExpandConstant('{app}\before-{#AppVersion}.json');
  if FileExists(Settings) and not FileExists(Backup) then begin
    if not ForceDirectories(ExpandConstant('{app}')) or not CopyFile(Settings, Backup, True) then
      Result := 'Could not back up your settings. Quit PhantomCam and check available space and folder permissions.';
  end;
#endif
end;

procedure CheckPayload();
var
  Code: Integer;
begin
  WizardForm.StatusLabel.Caption := 'Checking local runtime and model files...';
  if CompareText(GetSHA256OfFile(ExpandConstant('{#Payload}\PhantomCam.exe')), '{#LauncherHash}') <> 0 then
    RaiseException('The application file did not match this installer. Verify your download before trying again.');
  if not Exec(ExpandConstant('{#Payload}\PhantomCam.exe'), '--preflight',
              ExpandConstant('{#Payload}'), SW_HIDE, ewWaitUntilTerminated, Code) or (Code <> 0) then
    RaiseException('The offline runtime check failed. Quit PhantomCam, verify setup and repair Windows media features and Microsoft Visual C++ x64 runtime if necessary. Your previous version remains in the versions folder.');
end;

#ifndef Smoke
function InitializeUninstall(): Boolean;
begin
  Result := not CheckForMutexes('Local\PhantomCamDesktop_4ea71');
  if not Result then
    SuppressibleMsgBox('Please quit PhantomCam from the system tray first.', mbError, MB_OK, IDOK);
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Item: TFindRec;
  Dir: String;
begin
  if (CurUninstallStep = usUninstall) and not UninstallSilent then begin
    if MsgBox('Also erase your PhantomCam preferences, Snap calibration and upgrade backups? Choose No to keep them.', mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then begin
      DeleteFile(ExpandConstant('{localappdata}\PhantomCam\settings.json'));
      DeleteFile(ExpandConstant('{localappdata}\PhantomCam\settings.tmp'));
      Dir := ExpandConstant('{app}\');
      if FindFirst(Dir + 'before-*.json', Item) then begin
        try
          repeat
            if Pos('before-', Item.Name) = 1 then DeleteFile(Dir + Item.Name);
          until not FindNext(Item);
        finally
          FindClose(Item);
        end;
      end;
    end;
  end;
end;
#endif
