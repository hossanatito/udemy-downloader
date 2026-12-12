; Inno Setup 6 script for YouDemall Offline (Windows 10/11 64-bit, per-user installer).
;
; Installs to %LOCALAPPDATA%\Programs\YouDemall Offline without requiring administrator rights,
; adds a Start menu shortcut and a standard uninstaller, and installs the Microsoft Edge
; WebView2 Runtime automatically on Windows 10 machines that don't have it yet.
;
; Build via packaging/build-installer.ps1:
;   ISCC.exe /DAppVersion=0.1.0 /DDistDir="packaging\dist\YouDemall Offline" /DOutDir="release" packaging\installer.iss

#ifndef AppVersion
  #define AppVersion "1.7.0"
#endif
#ifndef DistDir
  #define DistDir "dist\YouDemall Offline"
#endif
#ifndef OutDir
  #define OutDir "dist"
#endif

[Setup]
AppId={{9A6B5C41-7C1D-4E2A-9B0E-3F4C8E7D21A0}
AppName=YouDemall Offline
AppVersion={#AppVersion}
AppVerName=YouDemall Offline {#AppVersion}
AppPublisher=YouDemall Offline
AppPublisherURL=https://github.com/hossanatito/udemy-downloader
AppSupportURL=https://github.com/hossanatito/udemy-downloader/releases
AppUpdatesURL=https://github.com/hossanatito/udemy-downloader/releases
AppComments=YouDemall Offline isn't made by or connected with Udemy.
DefaultDirName={autopf}\YouDemall Offline
DefaultGroupName=YouDemall Offline
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir={#OutDir}
OutputBaseFilename=YouDemall-Offline-{#AppVersion}-win64-setup
SetupIconFile=..\docs\gui\icon\icon.ico
UninstallDisplayIcon={app}\YouDemall Offline.exe
UninstallDisplayName=YouDemall Offline
Compression=lzma2/normal
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[InstallDelete]
; Remove stale hashed frontend bundles from previous versions on in-place upgrades
Type: filesandordirs; Name: "{app}\_internal\ui"

[Files]
Source: "{#DistDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
#ifdef WebView2Bootstrapper
Source: "{#WebView2Bootstrapper}"; DestDir: "{tmp}"; Flags: deleteafterinstall; Check: NeedsWebView2
#endif

[Icons]
Name: "{autoprograms}\YouDemall Offline"; Filename: "{app}\YouDemall Offline.exe"; Comment: "Save Udemy courses to watch offline"
Name: "{autodesktop}\YouDemall Offline"; Filename: "{app}\YouDemall Offline.exe"; Tasks: desktopicon

[Run]
#ifdef WebView2Bootstrapper
Filename: "{tmp}\MicrosoftEdgeWebview2Setup.exe"; Parameters: "/silent /install"; StatusMsg: "Installing Microsoft Edge WebView2 Runtime..."; Flags: waituntilterminated; Check: NeedsWebView2
#endif
Filename: "{app}\YouDemall Offline.exe"; Description: "{cm:LaunchProgram,YouDemall Offline}"; Flags: nowait postinstall skipifsilent

[Code]
const
  WebView2ClientKey = 'Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';
  WebView2ClientKeyWow64 = 'SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';

function HasWebView2Version(RootKey: Integer; SubKey: String): Boolean;
var
  Version: String;
begin
  Result := RegQueryStringValue(RootKey, SubKey, 'pv', Version) and (Version <> '') and (Version <> '0.0.0.0');
end;

function NeedsWebView2(): Boolean;
begin
  Result := not (
    HasWebView2Version(HKEY_LOCAL_MACHINE, WebView2ClientKeyWow64) or
    HasWebView2Version(HKEY_LOCAL_MACHINE, WebView2ClientKey) or
    HasWebView2Version(HKEY_CURRENT_USER, WebView2ClientKey)
  );
end;
