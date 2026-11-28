#!/usr/bin/env bash
# Fabrique le paquet .deb et l'archive .tar.gz à partir de dist/webrenov-equipe
set -euo pipefail
V="$1"
mkdir -p sortie paquet/DEBIAN paquet/opt/webrenov-equipe paquet/usr/bin paquet/usr/share/applications
install -m755 dist/webrenov-equipe paquet/opt/webrenov-equipe/webrenov-equipe
ln -s /opt/webrenov-equipe/webrenov-equipe paquet/usr/bin/webrenov-equipe
cat > paquet/usr/share/applications/webrenov-equipe.desktop <<FIN
[Desktop Entry]
Type=Application
Name=WebRénov Équipe
Comment=Cinq agents qui prospectent et suivent les réponses
Exec=/usr/bin/webrenov-equipe
Terminal=false
Categories=Office;
FIN
cat > paquet/DEBIAN/control <<FIN
Package: webrenov-equipe
Version: $V
Architecture: amd64
Maintainer: WebRenov <webrenov@users.noreply.github.com>
Section: misc
Priority: optional
Depends: libc6, xdg-utils
Description: L'equipe d'agents WebRenov
 Cinq agents qui prospectent, preparent des maquettes et suivent les reponses.
FIN
dpkg-deb --root-owner-group --build paquet sortie/WebRenovEquipe-Linux-amd64.deb
tar -czf sortie/WebRenovEquipe-Linux-x86_64.tar.gz -C dist webrenov-equipe
