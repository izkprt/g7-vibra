#!/bin/bash
# Starts the G7 Pro rumble bridge with the computer.
# Faz a ponte de vibracao do G7 Pro iniciar com o PC.
#   sudo bash install.sh            install or update / instala ou atualiza
#   sudo bash install.sh --remove   undo everything / desfaz tudo (--remover)
set -euo pipefail
DEST=/usr/local/lib/g7-vibra/g7-vibra.py
UNIT=/etc/systemd/system/g7-vibra.service

LOCAL="${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}"
say() { case "$LOCAL" in pt*) echo "$2" ;; *) echo "$1" ;; esac; }

[ "$(id -u)" = 0 ] || { say "Run with sudo." "Rode com sudo."; exit 1; }

case "${1:-}" in
    --remove|--remover)
        systemctl disable --now g7-vibra.service 2>/dev/null || true
        rm -f "$UNIT" "$DEST"
        rmdir /usr/local/lib/g7-vibra 2>/dev/null || true
        systemctl daemon-reload
        say "Removed." "Removido."
        exit 0 ;;
    "") ;;
    *) say "Unknown option: $1" "Opcao desconhecida: $1"; exit 1 ;;
esac

systemctl stop g7-vibra.service 2>/dev/null || true
if pgrep -f 'python3.*g7-vibra\.py' >/dev/null; then
    say "A bridge is running in a terminal. Stop it with Ctrl+C and run this again." \
        "Ha uma ponte aberta em um terminal. Feche com Ctrl+C e rode de novo."
    exit 1
fi

# Root-owned copy: the service must not run a file other programs can edit.
install -D -o root -g root -m 755 "$(dirname "$(readlink -f "$0")")/g7-vibra.py" "$DEST"
cat > "$UNIT" <<UNIDADE
[Unit]
Description=GameSir G7 Pro rumble bridge (g7-vibra)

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
sleep 4
if [ "$(systemctl is-active g7-vibra.service)" = active ]; then
    say "Installed and running. Last messages:" "Instalado e rodando. Ultimas mensagens:"
    journalctl -u g7-vibra.service -n 3 --no-pager -o cat
else
    say "The service did not start. Log:" "O servico nao iniciou. Log:"
    journalctl -u g7-vibra.service -n 30 --no-pager
    exit 1
fi
