# Expo Jovem — Plataforma

Plataforma de partilha de ideias e projetos de jovens. Liga jovens empreendedores, investigadores e criadores a investidores, empresas e organizações. Serve também de catálogo digital da Feira Expo Jovem (26–28 de março de 2027, Dundo, Lunda-Norte).

Feita em **Python + Flask + SQLite**, sem dependências pesadas.

## Arrancar (macOS)

```bash
./run.sh
```

Abre http://127.0.0.1:5050

O script cria o ambiente virtual, instala as dependências, gera o `.env` com uma `SECRET_KEY` nova e cria dados de demonstração.

### Contas de demonstração

Palavra-passe de todas: `ExpoJovem2027!`

| Conta | Email |
| --- | --- |
| Admin | admin@expojovem.ao |
| Jovem | jovem@expojovem.ao |
| Investidor | investidor@expojovem.ao |
| Organização | uni@expojovem.ao |

### Arranque manual

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # e muda a SECRET_KEY
flask --app app init-db       # cria as tabelas
flask --app app seed-demo     # opcional: dados de exemplo
flask --app app create-admin  # cria um admin real
flask --app app run --debug
```

Para recomeçar do zero, apaga a pasta `instance/`.

## Emails em desenvolvimento

Ainda não há servidor de email. Os links de confirmação, autorização do encarregado e recuperação de palavra-passe aparecem no terminal e numa mensagem roxa no ecrã. Para produção, liga um serviço (SMTP, SendGrid, Mailgun…) na função `send_email` em `security.py` e põe `DEV_SHOW_EMAIL_LINKS=false`.

## Estrutura

```
app.py            criação da aplicação, filtros, páginas de erro
config.py         configuração (lê o .env)
constants.py      categorias, fases, províncias, rótulos
db.py             base de dados e comandos (init-db, seed-demo, create-admin)
schema.sql        tabelas
models.py         consultas reutilizadas
security.py       CSRF, sessão, permissões, uploads, auditoria, cabeçalhos
utils.py          validações
routes/
  main.py         início, feira, termos, privacidade
  auth.py         registo, confirmação, encarregado, login, recuperação
  projects.py     explorar, ver, publicar, editar, gostos, comentários, contactos, votos
  dashboard.py    painel pessoal, perfil, palavra-passe, apagar conta
  admin.py        moderação, contas, denúncias, votação, auditoria
templates/        páginas HTML (Jinja)
static/           CSS, JS e logótipo
instance/         base de dados e ficheiros enviados (não vai para o Git)
```

## Tipos de conta

| Tipo | Como fica ativa | O que pode fazer |
| --- | --- | --- |
| Jovem (14–35 anos) | Confirma o email; menores precisam da autorização do encarregado | Publicar projetos, comentar, gostar, votar, aceitar contactos |
| Investidor / Empresa | Confirma o email + aprovação do admin | Ver detalhes, pedir contacto, favoritos |
| Organização parceira | Confirma o email + aprovação do admin | Ver projetos dos membros, pedir contacto |
| Admin | Só por `flask create-admin` | Moderar tudo |

## Segurança implementada

- Consultas SQL parametrizadas
- Palavras-passe com hash (`werkzeug.security`)
- `session.clear()` e novo token CSRF no login
- CSRF em todos os formulários, com `hmac.compare_digest`
- `role_required` e verificação do dono (IDOR) em todas as rotas privadas
- Uploads: extensão, tamanho, assinatura do ficheiro, `secure_filename`, nome `uuid4`, pasta fora de `static/` e servidos por rota com verificação
- Autoescape do Jinja (sem `|safe` em texto do utilizador)
- CSP, `nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`
- Cookies `HttpOnly` e `SameSite=Lax`; `Secure` em produção
- Bloqueio após 5 tentativas de login falhadas (15 minutos)
- Mudar ou recuperar a palavra-passe termina todas as sessões
- Proteção contra open redirect
- Registo de auditoria sem palavras-passe

## Produção (resumo)

1. `SECRET_KEY` longa e aleatória no `.env`, `SESSION_COOKIE_SECURE=true`, `DEV_SHOW_EMAIL_LINKS=false`, `BASE_URL` com o domínio real.
2. Correr com `gunicorn "app:app"` atrás de Nginx com HTTPS.
3. Fazer cópias de segurança regulares de `instance/`.
4. Ligar um serviço de email real em `send_email`.
