#!/usr/bin/env bash
# Arranca tudo num só terminal: o servidor Flask (aberto ao Wi-Fi) + a app Expo.
# Ctrl + C desliga os dois.
cd "$(dirname "$0")"

if lsof -ti tcp:5050 >/dev/null 2>&1; then
  echo ""
  echo "  Já há um servidor a usar a porta 5050 (talvez noutra janela do Terminal)."
  echo "  Fecha-o com Ctrl + C nessa janela, ou corre:  kill \$(lsof -ti tcp:5050)"
  echo "  e depois volta a correr ./dev.sh"
  exit 1
fi

./run.sh rede &
FLASK_PID=$!
trap 'kill "$FLASK_PID" 2>/dev/null' EXIT INT TERM

# Espera até o servidor responder de verdade (até 90 segundos) antes de mostrar o QR
echo ""
echo "  A arrancar o servidor da Expo Empodera+..."
for _ in $(seq 1 90); do
  if curl -s -o /dev/null --max-time 2 http://127.0.0.1:5050/login; then
    READY=1
    break
  fi
  if ! kill -0 "$FLASK_PID" 2>/dev/null; then
    echo ""
    echo "  O servidor Flask não arrancou. Vê a mensagem de erro acima."
    exit 1
  fi
  sleep 1
done
if [ -z "$READY" ]; then
  echo ""
  echo "  O servidor demorou demasiado a arrancar. Vê as mensagens acima."
  exit 1
fi
echo "  Servidor pronto. Agora lê o QR: no iPhone com a Câmara, no Android com a app Expo Go."
echo "  O telemóvel tem de estar na mesma rede Wi-Fi que o Mac."
echo ""

cd app-movel
[ -d node_modules ] || npm install
npx expo start
