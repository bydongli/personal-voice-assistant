#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
ip=${1:?Supply the Mac home Wi-Fi IPv4 address}
python3 -c 'import sys,ipaddress as i; a=i.IPv4Address(sys.argv[1]); assert any(a in i.ip_network(n) for n in ["10.0.0.0/8","172.16.0.0/12","192.168.0.0/16"])' "$ip"
mkdir -p data
if [[ ! -f data/ca.key ]]; then
 openssl req -x509 -newkey rsa:3072 -nodes -days 730 -subj '/CN=Daywave home CA' -addext 'basicConstraints=critical,CA:TRUE,pathlen:0' -addext 'keyUsage=critical,keyCertSign,cRLSign' -keyout data/ca.key -out data/daywave.crt
fi
openssl req -newkey rsa:2048 -nodes -subj "/CN=$ip" -keyout data/server.key -out data/server.csr
printf 'subjectAltName=IP:%s,IP:127.0.0.1,DNS:localhost\nbasicConstraints=critical,CA:FALSE\nextendedKeyUsage=serverAuth\n' "$ip" > data/extension
openssl x509 -req -in data/server.csr -CA data/daywave.crt -CAkey data/ca.key -CAcreateserial -out data/server.pem -days 180 -extfile data/extension
test -f .env || cp .env.example .env
python3 - "$ip" <<'PY'
from pathlib import Path
import secrets,sys
p=Path('.env')
lines=[line for line in p.read_text().splitlines() if not line.startswith(('LAN_HOST=','PAIR_TOKEN='))]
p.write_text('\n'.join(lines+['LAN_HOST='+sys.argv[1],'PAIR_TOKEN='+secrets.token_urlsafe(32),'']))
PY
chmod 600 .env
echo "Restart and pair at https://$ip:8443 using PAIR_TOKEN from .env. Transfer only data/daywave.crt."
openssl x509 -in data/daywave.crt -noout -fingerprint -sha256
