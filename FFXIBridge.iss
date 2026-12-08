; Inno Setup script for FFXI Controller Bridge
; Build with Inno Setup 6.3+ (https://jrsoftware.org/isinfo.php), or just run build.bat.

#define MyAppName "FFXI Controller Bridge"
#ifndef MyAppVersion
  #define MyAppVersion "1.0.0"
#endif
#define MyAppPublisher "FFXI Controller Bridge"
#define MyAppExeName "ffxi_bridge.exe"
; Put the official ViGEmBus installer (from its GitHub releases page) in the redist folder.
#define ViGEmInstaller "ViGEmBus_1.22.0_x64_x86_arm64.exe"

[Setup]
AppId={{866282DC-A01F-4D9B-8C0D-39AF947301BA}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
OutputDir=installer
OutputBaseFilename=FFXIControllerBridge-Setup-{#MyAppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayIcon={app}\{#MyAppExeName}
InfoAfterFile=README.txt

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"; Flags: unchecked

[Files]
Source: "dist\ffxi_bridge\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "README.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "LICENSE"; DestDir: "{app}"; DestName: "LICENSE.txt"; Flags: ignoreversion
Source: "redist\{#ViGEmInstaller}"; DestDir: "{tmp}"; Flags: deleteafterinstall; Check: not ViGEmBusInstalled

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\Setup instructions"; Filename: "{app}\README.txt"
Name: "{group}\Uninstall {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{tmp}\{#ViGEmInstaller}"; StatusMsg: "Installing the ViGEmBus virtual controller driver..."; Flags: waituntilterminated; Check: not ViGEmBusInstalled
Filename: "{app}\README.txt"; Description: "Open the Steam setup instructions"; Flags: postinstall shellexec skipifsilent

[Code]
function ViGEmBusInstalled: Boolean;
begin
  Result := RegKeyExists(HKLM, 'SYSTEM\CurrentControlSet\Services\ViGEmBus');
end;
