#!/bin/bash
# Faz a ponte de vibracao do G7 Pro iniciar com o PC.
#   sudo bash instalar-g7-vibra.sh            instala ou atualiza
#   sudo bash instalar-g7-vibra.sh --remover  desfaz tudo
set -euo pipefail
DEST=/usr/local/lib/g7-vibra/g7-vibra.py
UNIT=/etc/systemd/system/g7-vibra.service

[ "$(id -u)" = 0 ] || { echo "Rode com sudo."; exit 1; }

if [ "${1:-}" = "--remover" ]; then
    systemctl disable --now g7-vibra.service 2>/dev/null || true
    rm -f "$UNIT" "$DEST"
    rmdir /usr/local/lib/g7-vibra 2>/dev/null || true
    systemctl daemon-reload
    echo "Removido."
    exit 0
fi

# Copia propriedade do root: o servico nao roda arquivo editavel por outros programas.
install -D -o root -g root -m 755 "$(dirname "$(readlink -f "$0")")/g7-vibra.py" "$DEST"
cat > "$UNIT" <<UNIDADE
[Unit]
Description=Ponte de vibracao do GameSir G7 Pro

[Service]
ExecStartPre=-/usr/bin/modprobe uinput
ExecStart=/usr/bin/python3 -I $DEST
Restart=on-failure
RestartSec=3
PrivateNetwork=yes
ProtectSystem=strict
ProtectHome=yes

[Install]
WantedBy=multi-user.target
UNIDADE
systemctl daemon-reload
systemctl enable g7-vibra.service
systemctl restart g7-vibra.service
sleep 3
systemctl --no-pager status g7-vibra.service
