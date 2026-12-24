#!/usr/bin/env bash
# Arranque rápido em desenvolvimento (macOS / Linux)
set -e
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  python3 -m venv .venv
fi
source .venv/bin/activate
# Instala as bibliotecas só quando o requirements.txt muda; se falhar (ex.: sem internet), arranca na mesma
REQ_HASH=$(shasum requirements.txt 2>/dev/null | cut -d' ' -f1)
if [ "$(cat .venv/.requisitos 2>/dev/null)" != "$REQ_HASH" ]; then
  if pip install -q -r requirements.txt; then
    echo "$REQ_HASH" > .venv/.requisitos
  else
    echo "  Aviso: não consegui instalar as bibliotecas (sem internet?). O servidor arranca na mesma."
  fi
fi
if [ ! -f .env ]; then
  cp .env.example .env
  KEY=$(python3 -c "import secrets; print(secrets.token_hex(32))")
  sed -i.bak "s/muda-isto-para-uma-chave-longa-e-aleatoria/$KEY/" .env && rm -f .env.bak
  echo "Criado .env com uma SECRET_KEY nova."
fi
if [ ! -f instance/expo_jovem.sqlite ]; then
  flask --app app init-db
  echo ""
  echo "  Plataforma nova e vazia. Cria a tua conta na app e depois, noutro terminal:"
  echo "    cd ~/EXPO_JOVEM && source .venv/bin/activate && flask --app app tornar-admin --email o.teu@email"
fi
HOST=127.0.0.1
if [ "$1" = "rede" ]; then
  # Abre o servidor à rede Wi-Fi local (para o telemóvel / Expo Go). Só em desenvolvimento.
  HOST=0.0.0.0
  IP=$(ipconfig getifaddr en0 2>/dev/null || ipconfig getifaddr en1 2>/dev/null || hostname -I 2>/dev/null | awk '{print $1}')
fi
echo ""
echo "  Expo Empodera+ a correr em:  http://127.0.0.1:5050"
if [ -n "$IP" ]; then
  echo "  No telemóvel (mesmo Wi-Fi): http://$IP:5050"
fi
echo "  (para desligar: Ctrl + C)"
echo ""
exec flask --app app run --host "$HOST" --port 5050
