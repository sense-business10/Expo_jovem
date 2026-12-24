# Expo Empodera+

**A plataforma onde jovens angolanos mostram o que estão a construir e encontram quem os apoie.**

A Expo Empodera+ liga jovens empreendedores, estudantes, investigadores e criadores a investidores, empresas e organizações. Um jovem publica a sua ideia ou projeto; um investidor descobre-o, comenta, segue e pede contacto; uma universidade ou empresa publica estágios, bolsas e concursos a que os jovens se candidatam.

A plataforma é também o **catálogo digital da Feira Expo Empodera+ 2027** — 26 a 28 de março, no Dundo, Lunda-Norte.

Foi pensada primeiro para o **telemóvel** (dados móveis, ecrãs pequenos, luz exterior), em português de Angola, e funciona como uma rede social: um feed de publicações, perfis, seguidores, comentários e conversas.

<p align="center">
  <a href="https://expojovem-production.up.railway.app">
    <img src="docs/qr-expo-jovem.png" width="200" alt="Código QR que abre a Expo Empodera+ em expojovem-production.up.railway.app">
  </a>
</p>
<p align="center">
  <a href="https://expojovem-production.up.railway.app"><strong>Abrir a Expo Empodera+ →</strong></a><br>
  <sub>expojovem-production.up.railway.app · ou aponta a câmara do telemóvel ao código</sub>
</p>

---

## Aceder à plataforma

A Expo Empodera+ está online em **[expojovem-production.up.railway.app](https://expojovem-production.up.railway.app)**. Funciona no computador e no telemóvel, sem instalar nada: basta abrir o endereço ou ler o código QR acima com a câmara do telemóvel.

**Usar como uma app no telemóvel**

| Telemóvel | Como adicionar |
| --- | --- |
| iPhone (Safari) | **Partilhar** → **Adicionar ao ecrã principal** |
| Android (Chrome) | Menu **⋮** → **Instalar app** (ou **Adicionar ao ecrã principal**) |

O ícone da Expo Empodera+ fica no ecrã principal e a plataforma abre em ecrã inteiro, como uma app.

O código QR está em [`docs/qr-expo-jovem.png`](docs/qr-expo-jovem.png), para usar em cartazes, convites e materiais da feira.

<details>
<summary><strong>Versão de demonstração (dados fictícios)</strong></summary>

<br>

Para mostrar a plataforma sem mexer nos dados reais, há uma demonstração em **[expojovem.vercel.app](https://expojovem.vercel.app)**, com contas de exemplo:

| Para experimentar como | Email | Palavra-passe |
| --- | --- | --- |
| Jovem | `jovem@expojovem.ao` | `ExpoJovem2027!` |
| Investidor / Empresa | `investidor@expojovem.ao` | `ExpoJovem2027!` |
| Organização parceira | `uni@expojovem.ao` | `ExpoJovem2027!` |
| Administração | `admin@expojovem.ao` | `ExpoJovem2027!` |

Os dados da demonstração são repostos periodicamente: tudo o que lá for criado pode desaparecer. Não uses dados pessoais reais. Ficheiros acima de 4,5 MB não são aceites nesta versão.

</details>

---

## Para que serve

| Problema | Como a Expo Empodera+ ajuda |
| --- | --- |
| Os jovens têm ideias, mas ninguém as vê | Publicam o projeto em segundos, com fotos e vídeo, e ele aparece no Início para toda a gente |
| Investidores e empresas não sabem onde encontrar talento | Descobrem projetos por área (as 7 Expos), seguem quem lhes interessa e falam diretamente com os jovens |
| As oportunidades (estágios, bolsas, emprego) estão espalhadas | As organizações publicam-nas num só sítio, com prazo e link de candidatura |
| A feira presencial dura só 3 dias | A plataforma prepara a feira antes e mantém as ligações depois |

---

## Quem usa e o que pode fazer

| Conta | Como fica ativa | O que pode fazer |
| --- | --- | --- |
| **Jovem** (14–35 anos) | Confirma o email. Quem tem menos de 18 anos precisa da autorização do encarregado de educação (recebe um email para autorizar) | Publicar projetos, comentar, gostar, seguir, conversar, votar na feira |
| **Investidor / Empresa** | Confirma o email e fica logo ativa | Ver os detalhes completos dos projetos, pedir contacto, publicar oportunidades, conversar |
| **Organização parceira** (universidade, incubadora, ONG…) | Confirma o email e fica logo ativa | Publicar oportunidades, acompanhar os projetos dos seus membros, conversar e criar grupos |
| **Administração** | Só é criada no servidor (`flask create-admin`), nunca pelo registo público | Aprovar contas, moderar publicações e comentários, tratar denúncias, abrir a votação, ver estatísticas e a auditoria |

Também se pode entrar com **Google** ou **Apple**, quando essas credenciais estiverem configuradas no `.env`.

---

## As 7 Expos (áreas da plataforma)

| Expo | O que lá aparece |
| --- | --- |
| Expo Empreendedorismo | Negócios, startups, produtos, serviços |
| Expo Academia | Trabalhos de fim de curso, projetos académicos, iniciativas universitárias |
| Expo Ciência e Investigação | Pesquisas, descobertas, soluções científicas |
| Expo Tecnologia e Inovação | Soluções digitais, aplicações, novas tecnologias |
| Expo Talentos | Arte, cultura, criatividade, competências profissionais |
| Expo Oportunidades | Estágios, emprego, bolsas, concursos, financiamento |
| Expo Comunidades | Iniciativas locais, projetos comunitários, negócios em expansão |

Cada publicação indica a **fase** (ideia, protótipo, já a funcionar) e o que procura (investimento, mentoria, parceiros, espaço na feira, primeiros clientes).

---

## Como funciona, passo a passo

### 1. Entrar
A app abre com uma animação e o ecrã de login. Quem é novo cria conta em 3 passos e confirma o email com um código.

### 2. Publicar
O botão **Publicar** abre um formulário simples, como no Instagram: fotos (até 10) ou vídeos (até 2), título, texto e a Expo certa. A publicação aparece **logo** no Início — não fica à espera de aprovação. Pode ser editada ou apagada depois.

### 3. Descobrir
- **Início:** todas as publicações de toda a gente, das mais recentes para as mais antigas, com scroll infinito e carrossel de fotos.
- **Expos:** as publicações separadas pelas 7 áreas.
- **Pesquisa:** por nome, título ou tema.
- **Perfil:** foto, capa, biografia, publicações, seguidores e quem se segue. Toca na foto redonda ou na capa para as trocar.

### 4. Interagir
- **Gostos** nas publicações e nos comentários (o número aparece por baixo do coração).
- **Comentários** com respostas, fotos e edição.
- **Menções:** escrever `@Nome Completo` destaca o nome em rosa e liga ao perfil da pessoa.
- **Seguir** pessoas e **partilhar** publicações em conversas.
- **Denunciar** uma publicação: chega à administração, que decide manter, arquivar ou suspender a conta.

### 5. Conversar
- **Conversas privadas** a dois, com vistos como no WhatsApp (✓ enviada, ✓✓ entregue, ✓✓ a cor = lida), "online" e "visto por último".
- **Pedidos de mensagem:** quem não segue a pessoa aparece como pedido, que ela aceita ou recusa.
- **Grupos:** com foto, nome, membros e administradores. O administrador pode definir que **só os administradores enviam mensagens** (os outros continuam a reagir e a votar) e quem pode mudar o nome e a foto.
- **Sondagens** com uma ou várias respostas, barras de resultados e quem votou.
- **Responder** arrastando a mensagem para a direita; tocar na citação leva à mensagem original.
- **Reações** com emoji (carregar e manter, ou tocar duas vezes para ❤️), fotos, PDF e publicações partilhadas.

### 6. A feira
A equipa abre a **votação** quando chegar a altura; cada pessoa vota nos projetos de que gosta (não no seu). A página **Evento** reúne a informação da feira.

### 7. Ao gosto de cada um
**Tema claro ou escuro**, **português ou inglês**, notificações (sino) e definições de privacidade, tudo no menu.

---

## Proteção e privacidade

- **Menores de 18 anos** precisam da autorização do encarregado de educação e só recebem mensagens de quem eles próprios seguem.
- Investidores e organizações criam conta sozinhos: ficam ativos ao confirmar o email. Só depois de **verificados** pela equipa podem abrir planos reservados a investidores e pedir contacto a menores.
- As conversas são **privadas**: só quem está na conversa vê as mensagens, as fotos e os ficheiros.
- Os detalhes completos e o PDF de um projeto só aparecem a quem tem conta; as oportunidades são públicas.
- Publicações de contas suspensas deixam de aparecer.
- Os dados reais (base de dados, fotos, vídeos) ficam na pasta `instance/`, que **não vai para o GitHub**.

---

## Tecnologia

- **Python + Flask + SQLite** — leve, sem dependências pesadas (`Flask`, `python-dotenv`, `PyJWT`).
- **HTML, CSS e JavaScript** simples, sem frameworks; pensado para telemóvel e para ligações lentas.
- **App móvel** (`app-movel/`): uma app **Expo / React Native** que abre a plataforma no telemóvel através do **Expo Go**.
- **Email real** por SMTP (`mailer.py`), configurado no `.env`; sem configuração, os emails aparecem no terminal.

---

## Arrancar no Mac

### Tudo de uma vez (servidor + app no telemóvel)

```bash
./dev.sh
```

Arranca o servidor aberto à rede Wi-Fi e mostra um **código QR**. Lê-o com a Câmara do iPhone ou com a app **Expo Go** no Android. O telemóvel e o Mac têm de estar na mesma rede. Para desligar: `Ctrl + C`.

Na primeira vez, instala as dependências da app: `cd app-movel && npm install`. Mais detalhes em [`app-movel/LEIA-ME.md`](app-movel/LEIA-ME.md).

### Só no computador

```bash
./run.sh
```

Abre http://127.0.0.1:5050. O script cria o ambiente virtual, instala as dependências, gera o `.env` com uma `SECRET_KEY` nova e cria a base de dados.

### Arranque manual

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # e muda a SECRET_KEY
flask --app app init-db       # cria ou atualiza as tabelas (não apaga dados)
flask --app app seed-demo     # opcional: dados de exemplo
flask --app app create-admin  # cria uma conta de administração
flask --app app run --debug
```

### Contas de demonstração

Só existem se correres `flask --app app seed-demo` (nunca em produção). Palavra-passe de todas: `ExpoJovem2027!`

| Conta | Email |
| --- | --- |
| Administração | admin@expojovem.ao |
| Jovem | jovem@expojovem.ao |
| Investidor | investidor@expojovem.ao |
| Organização | uni@expojovem.ao |

---

## Estrutura do projeto

```
app.py            cria a aplicação: filtros, menções, páginas de erro
config.py         configuração (lê o .env)
constants.py      as 7 Expos, fases, províncias, rótulos
db.py             base de dados, atualizações automáticas e comandos (init-db, seed-demo, create-admin)
schema.sql        tabelas
models.py         consultas reutilizadas (feed, perfis, notificações)
security.py       CSRF, sessão, permissões, uploads, auditoria, cabeçalhos de segurança
mailer.py         envio de emails (SMTP)
i18n.py           tradução para inglês (i18n_en.py tem o catálogo)
charts.py         gráficos das estatísticas da administração
utils.py          validações
routes/
  main.py         Início (feed), Expos, evento, ajuda, termos, preferências (tema e idioma)
  auth.py         registo, confirmação de email, encarregado, login, recuperação
  oauth.py        entrar com Google e Apple
  projects.py     publicar, editar, ver, gostos, comentários, denúncias, contactos, votos
  social.py       perfis públicos, seguir, partilhar
  chat.py         conversas, grupos, sondagens, reações, respostas, vistos
  dashboard.py    perfil, fotos, definições, notificações, palavra-passe, apagar conta
  admin.py        aprovação de contas, moderação, denúncias, votação, estatísticas, auditoria
templates/        páginas HTML (Jinja)
static/           CSS (claro e escuro), JavaScript, imagens, fontes
tools/            make_dark.py gera static/css/dark.css a partir de style.css
app-movel/        app Expo (React Native) para abrir a plataforma no telemóvel
instance/         base de dados e ficheiros enviados (fica fora do Git)
```

---

## Email

Sem `MAIL_SERVER` no `.env`, os emails (código de confirmação, autorização do encarregado, recuperação da palavra-passe) aparecem no terminal e, em desenvolvimento, no ecrã. Para enviar a sério, preenche a secção de email no `.env` — o `.env.example` tem um exemplo com Gmail.

---

## Segurança implementada

- Consultas SQL parametrizadas
- Palavras-passe com hash (`werkzeug.security`)
- `session.clear()` e novo token CSRF no login
- CSRF em todos os formulários e pedidos, com `hmac.compare_digest`
- Verificação de permissões e do dono (IDOR) em todas as rotas privadas
- Uploads: extensão, tamanho, assinatura do ficheiro, nome `uuid4`, pasta fora de `static/`, servidos por rota com verificação de acesso
- Autoescape do Jinja em tudo o que as pessoas escrevem
- CSP rigorosa (sem scripts nem estilos inline), `nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`
- Cookies `HttpOnly` e `SameSite=Lax`; `Secure` em produção
- Bloqueio após 5 tentativas de login falhadas (15 minutos) e limite de mensagens por minuto nas conversas
- Mudar ou recuperar a palavra-passe termina todas as sessões
- Proteção contra open redirect
- Registo de auditoria sem palavras-passe

---

## Pôr online com os dados reais (Railway)

A versão da Vercel é só uma demonstração. Para a app funcionar online **exatamente como no computador** (contas, publicações, mensagens, fotos e vídeos guardados), usa um servidor com disco, como o **Railway**. O projeto já está preparado: `railway.json` (arranque com gunicorn), `requirements.txt` e `.python-version`.

1. No Railway: **New Project → Deploy from GitHub repo → Expo_jovem**.
2. Junta um **Volume** ao serviço com o caminho `/data`. A app deteta-o sozinha e guarda lá a base de dados e os ficheiros.
3. Em **Variables**: `SECRET_KEY` (chave longa e aleatória), `SESSION_COOKIE_SECURE=true`, `BASE_URL` (o endereço público do Railway) e, só para o passo 5, `RESTORE_TOKEN` (outra chave longa).
4. Em **Settings → Networking → Generate Domain**, cria o endereço público.
5. **Levar os dados do computador:**
   ```bash
   flask --app app export-data        # cria expo_jovem_dados.zip (fica fora do Git)
   ```
   Abre `https://<o-teu-endereço>/restaurar`, escreve o `RESTORE_TOKEN`, escolhe o `.zip` e carrega em **Restaurar dados**. Os dados que estavam no servidor ficam guardados em `/data/copias/`.
6. Apaga a variável `RESTORE_TOKEN`: a página `/restaurar` deixa de existir.

Atualizações seguintes: `git push` para o ramo `main`, e o Railway publica sozinho, sem tocar nos dados do volume.

## Pôr em produção (resumo)

1. No `.env`: `SECRET_KEY` longa e aleatória, `SESSION_COOKIE_SECURE=true`, `DEV_SHOW_EMAIL_LINKS=false`, `BASE_URL` com o domínio real e a configuração de email.
2. Correr com `gunicorn "app:app"` atrás de Nginx com HTTPS.
3. Fazer cópias de segurança regulares da pasta `instance/`.
4. Nunca correr `seed-demo` no servidor de produção.
