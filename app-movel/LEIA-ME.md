# Expo Empodera+ no telemóvel (Expo Go)

Esta pasta é uma app Expo que abre a plataforma Expo Empodera+, a correr no teu Mac, dentro do Expo Go.
Vês as mudanças no telemóvel assim que as fazes no código Flask.

## Uma vez só

1. Instala o **Expo Go** no telemóvel (App Store ou Play Store).
2. Instala o **Node.js** (versão LTS) no Mac: https://nodejs.org
3. No terminal, dentro desta pasta:

   ```bash
   cd ~/EXPO_JOVEM/app-movel
   npm install
   ```

## Sempre que quiseres testar

Precisas de **dois terminais** e de o telemóvel e o Mac estarem **no mesmo Wi-Fi**.

**Terminal 1 — servidor da plataforma (aberto à rede):**

```bash
cd ~/EXPO_JOVEM
./run.sh rede
```

Se o macOS perguntar se o Python pode aceitar ligações de entrada, carrega em **Permitir**.

**Terminal 2 — app Expo:**

```bash
cd ~/EXPO_JOVEM/app-movel
npx expo start
```

Aparece um código QR:
- **iPhone:** abre a Câmara, aponta para o QR e toca na notificação do Expo Go.
- **Android:** abre o Expo Go e usa "Scan QR code".

A app descobre sozinha o endereço do Mac e abre `http://<IP-do-Mac>:5050`. Começa no login.

## O que a app já faz

- Barra de estado clara sobre o topo escuro do login, e escura nas outras páginas.
- Puxar para baixo para recarregar; botão "voltar" do Android recua nas páginas.
- Links para outros sites (por exemplo, candidaturas externas) abrem no navegador.
- Se o servidor estiver desligado, mostra um ecrã com os passos para resolver e um botão "Tentar outra vez".

## Problemas comuns

- **"Não consegui ligar ao servidor"**: confirma que o Terminal 1 está a correr com `./run.sh rede` e que os dois aparelhos estão no mesmo Wi-Fi. Redes de escola, empresa ou hotel às vezes bloqueiam ligações entre aparelhos; usa o hotspot do telemóvel nesse caso.
- **Usaste `npx expo start --tunnel`**: o túnel serve o código da app, mas não o Flask. Escreve o endereço à mão num ficheiro `.env` nesta pasta:

  ```
  EXPO_PUBLIC_WEB_URL=http://192.168.1.20:5050
  ```

  (troca pelo IP que o `./run.sh rede` mostra) e volta a correr `npx expo start`.
- **O código "playground" do Expo Snack** corre na nuvem e não consegue ver o teu Mac. Para ver a tua app tem de ser esta pasta, a correr no teu Mac.

## Segurança

`./run.sh rede` abre o servidor de desenvolvimento a quem estiver no mesmo Wi-Fi. Usa-o em redes de confiança e desliga-o (Ctrl + C) quando acabares. Para publicar a sério, o servidor deve ir para um alojamento com HTTPS.
