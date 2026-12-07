; Inno Setup script: builds PriceChangeExplainer-Setup-<version>.exe from dist\PriceChangeExplainer
; iscc /DMyAppVersion=1.0.0 installer\setup.iss   (run from the repo root, after PyInstaller)
#ifndef MyAppVersion
  #define MyAppVersion "1.0.0"
#endif
#define MyAppName "Price Change Explainer"
#define MyAppExe "PriceChangeExplainer.exe"

[Setup]
AppId={{6A2E7C1D-4B7F-4E7B-9C1A-2F5D8E3B7A10}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher=Nur Hannani Hanis
DefaultDirName={autopf}\PriceChangeExplainer
DefaultGroupName={#MyAppName}
OutputDir=..\dist
OutputBaseFilename=PriceChangeExplainer-Setup-{#MyAppVersion}
Compression=lzma2
SolidCompression=yes
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=lowest
LicenseFile=..\LICENSE
UninstallDisplayIcon={app}\{#MyAppExe}

[Files]
Source: "..\dist\PriceChangeExplainer\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"
Name: "{group}\Uninstall {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"

[Run]
Filename: "{app}\{#MyAppExe}"; Description: "Start {#MyAppName} now"; Flags: nowait postinstall skipifsilent

[Code]
// Settings, logs and answers live in %APPDATA%\PriceChangeExplainer (never in the install folder).
// Updating keeps them; uninstalling asks, default No.
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
    if DirExists(ExpandConstant('{userappdata}\PriceChangeExplainer')) then
      if MsgBox('Also remove my data (settings, saved key, logs and answers)?',
                mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
        DelTree(ExpandConstant('{userappdata}\PriceChangeExplainer'), True, True, True);
end;
