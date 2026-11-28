; Installateur Windows (Inno Setup). Installation pour l'utilisateur courant, sans droits administrateur.
[Setup]
AppId={{3F8A2D61-9C47-4B8E-A1F3-58D2C6E4B907}
AppName=Web Rénov Équipe
AppVersion={#Version}
AppPublisher=WebRénov
DefaultDirName={autopf}\WebRenovEquipe8
DefaultGroupName=WebRénov Équipe
PrivilegesRequired=lowest
OutputDir=..\sortie
OutputBaseFilename=WebRenovEquipe-Windows-installateur
Compression=lzma2
SolidCompression=yes
UninstallDisplayIcon={app}\WebRenovEquipe.exe
CloseApplications=yes

[Languages]
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"

[Tasks]
Name: "bureau"; Description: "Créer une icône sur le Bureau"
Name: "demarrage"; Description: "Faire démarrer les agents avec Windows"; Flags: unchecked

[Files]
Source: "..\dist\WebRenovEquipe.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\WebRénov Équipe"; Filename: "{app}\WebRenovEquipe.exe"
Name: "{autodesktop}\WebRénov Équipe"; Filename: "{app}\WebRenovEquipe.exe"; Tasks: bureau
Name: "{userstartup}\WebRénov Équipe"; Filename: "{app}\WebRenovEquipe.exe"; Parameters: "--silencieux"; Tasks: demarrage

[Run]
Filename: "{app}\WebRenovEquipe.exe"; Description: "Ouvrir WebRénov Équipe"; Flags: nowait postinstall skipifsilent
