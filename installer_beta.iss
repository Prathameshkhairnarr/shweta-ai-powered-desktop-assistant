[Setup]
AppId=ShwetaPublicBeta
AppName=Shweta Public Beta
AppVersion=0.1.0
AppPublisher=Shweta
DefaultDirName={localappdata}\Programs\ShwetaBeta
DefaultGroupName=Shweta Public Beta
OutputDir=release_beta
OutputBaseFilename=ShwetaBeta-0.1.0-Setup
Compression=lzma2
SolidCompression=yes
PrivilegesRequired=lowest
WizardStyle=modern
MinVersion=10.0
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes

[Files]
Source: "dist_beta\ShwetaBeta\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Shweta Public Beta"; Filename: "{app}\ShwetaBeta.exe"
Name: "{group}\Connection settings"; Filename: "{app}\ShwetaBeta.exe"; Parameters: "--setup"
Name: "{autodesktop}\Shweta Public Beta"; Filename: "{app}\ShwetaBeta.exe"

[Run]
Filename: "{app}\ShwetaBeta.exe"; Description: "Set up Shweta Public Beta"; Flags: nowait postinstall skipifsilent
