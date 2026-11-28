; Installateur Windows (Inno Setup). Installation pour l'utilisateur courant, sans droits administrateur.
[Setup]
AppId={{7B1E0C52-6B2B-4E55-9C55-7B0C3C3D9A11}
AppName=WebRénov Équipe
AppVersion={#Version}
AppPublisher=WebRénov
DefaultDirName={autopf}\WebRenovEquipe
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
Name: "demarrage"; Description: "Lancer l'équipe à l'ouverture de ma session"; Flags: unchecked

[Files]
Source: "..\dist\WebRenovEquipe.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\WebRénov Équipe"; Filename: "{app}\WebRenovEquipe.exe"
Name: "{autodesktop}\WebRénov Équipe"; Filename: "{app}\WebRenovEquipe.exe"; Tasks: bureau
Name: "{userstartup}\WebRénov Équipe"; Filename: "{app}\WebRenovEquipe.exe"; Parameters: "--sans-navigateur"; Tasks: demarrage

[Run]
Filename: "{app}\WebRenovEquipe.exe"; Description: "Ouvrir WebRénov Équipe"; Flags: nowait postinstall skipifsilent
