"""Comunicados da conta do sistema «Expo Empodera+»: chegam às Conversas de todas as contas ativas.

A conta não pertence a ninguém (ninguém consegue entrar nela). Os comunicados saem de duas formas:
- pela Administração → Comunicados;
- automaticamente, ao publicar a app: os de SCHEDULED que ainda não foram enviados saem uma única vez.
"""
import re

from db import get_db

# Comunicados automáticos. Cada um sai uma só vez (a «key» fica guardada). Para enviar outro, junta um novo com outra key.
SCHEDULED = [
    {
        "key": "2026-12-novidades-testes",
        "title": "A Expo Empodera+ está de cara nova, e precisamos de ti",
        "survey": 1,
        "for_new": 1,   # quem criar conta depois também recebe, logo que a conta fique ativa
        "body": """Olá, {nome}!

A Expo Empodera+ nasceu para dar palco às ideias dos jovens angolanos e ligá-las a quem as pode fazer crescer. Nas últimas semanas trabalhámos para que a plataforma esteja à altura do que tens para mostrar. Agora queremos que sejas tu a pô-la à prova.

Antes da feira presencial no Dundo, de 26 a 28 de março de 2027, pedimos-te uns minutos para experimentares as áreas abaixo. Cada erro que encontrares e cada sugestão que deres ajudam a construir uma plataforma melhor para todos.

O que deves experimentar:

1. Assistente virtual: toca na foto no canto do ecrã. Faz uma pergunta sobre a app e outra sobre a tua ideia de negócio. Experimenta também falar pelo microfone e ouvir a resposta em voz alta.

2. Menu: toca no ☰ no topo do ecrã. Abre o Centro de atividade, as Ferramentas de negócio e as Definições e privacidade, e vê se encontras tudo com facilidade.

3. Conversas: toca na lupa, procura uma pessoa pelo nome e envia-lhe uma mensagem.

4. Publicar: publica uma ideia, um projecto ou uma oportunidade, com fotos e uma descrição.

5. A tua conta: em Menu → Definições e privacidade, revê os teus dados pessoais, a palavra-passe e segurança, e quem pode ver a tua atividade.

6. Aparência: em Menu → Definições e privacidade → Preferências da app, muda para o tema escuro e troca o idioma para English e de volta.

Quando terminares, avalia a experiência com as estrelas aqui em baixo. Se algo falhou, conta-nos no comentário em que ecrã aconteceu e o que estavas a fazer. Cada comentário é lido pela equipa de desenvolvimento.

Obrigado por fazeres parte desta construção. O futuro do empreendedorismo jovem em Angola também passa por ti.

Equipa Expo Empodera+""",
    },
]


# Contas que recebem o selo de verificado ao publicar (uma única vez; depois a equipa gere na Administração → Contas)
VERIFY = [{"key": "selo-azul-geraldo-sense", "id": 2, "name": "Geraldo Sense"}]


def apply_verified(logger=None):
    from db import get_setting, set_setting
    db = get_db()
    for v in VERIFY:
        if get_setting("done_" + v["key"]):
            continue
        row = db.execute("SELECT id, full_name FROM users WHERE id = ? AND status = 'ativa' AND official = 0", (v["id"],)).fetchone()
        if row and " ".join((row["full_name"] or "").lower().split()) == v["name"].lower():
            db.execute("UPDATE users SET badge = 1 WHERE id = ?", (v["id"],))
            db.commit()
            set_setting("done_" + v["key"], "1")
            if logger:
                logger.info("Selo de verificado dado a %s", v["name"])


def personalize(text, full_name):
    """«{nome}» passa a ser o primeiro nome da pessoa (ou desaparece, se não houver nome)."""
    first = (full_name or "").split()[0] if (full_name or "").strip() else ""
    if first:
        return text.replace("{nome}", first)
    return re.sub(r",?\s*\{nome\}", "", text)


def audience():
    return get_db().execute("SELECT id, email, full_name FROM users WHERE status = 'ativa' AND role != 'admin' AND official = 0 "
                            "ORDER BY id").fetchall()


def send(title, body, survey=1, author_id=None, emailed=0, key=None, for_new=0):
    """Envia o comunicado pela conta oficial a todas as contas ativas. Devolve (id do comunicado, n.º de contas).

    Com key: se já existir um comunicado com essa key, não envia de novo (devolve (None, 0))."""
    from models import official_account
    from routes.chat import direct_conversation, post_message
    db = get_db()
    official = official_account()
    try:
        aid = db.execute("INSERT INTO announcements (title, body, survey, recipients, emailed, author_id, key, for_new) "
                         "VALUES (?, ?, ?, 0, ?, ?, ?, ?)",
                         (title, body, 1 if survey else 0, emailed, author_id, key, 1 if for_new else 0)).lastrowid
        db.commit()  # a key fica reservada já: outro processo que arranque ao mesmo tempo não envia em duplicado
    except Exception:  # noqa: BLE001 - key repetida: já foi enviado
        db.rollback()
        return None, 0
    n = 0
    for p in audience():
        if _deliver(db, official, aid, title, body, p["id"]):
            n += 1
    db.execute("UPDATE announcements SET recipients = ? WHERE id = ?", (n, aid))
    db.commit()
    return aid, n


def _deliver(db, official, aid, title, body, user_id):
    """Põe o comunicado na conversa desta pessoa com a conta oficial, uma única vez."""
    from routes.chat import direct_conversation, post_message
    if db.execute("INSERT OR IGNORE INTO announcement_deliveries (announcement_id, user_id) VALUES (?, ?)",
                  (aid, user_id)).rowcount != 1:
        return False
    person = db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    cid, _why = direct_conversation(official, person)
    if not cid:
        return False
    mid = post_message(cid, official, title + "\n\n" + personalize(body, person["full_name"]))
    db.execute("UPDATE messages SET announcement_id = ? WHERE id = ?", (aid, mid))
    return True


def deliver_pending(user):
    """Quem criou conta depois do envio: recebe os comunicados marcados «também para contas novas»."""
    if not user or user["status"] != "ativa" or user["role"] == "admin" or user["official"] or not user["profile_done"]:
        return 0
    db = get_db()
    rows = db.execute("""SELECT a.* FROM announcements a WHERE a.for_new = 1
                         AND NOT EXISTS (SELECT 1 FROM announcement_deliveries d WHERE d.announcement_id = a.id AND d.user_id = ?)
                         AND NOT EXISTS (SELECT 1 FROM messages m JOIN conversation_members cm
                                           ON cm.conversation_id = m.conversation_id AND cm.user_id = ?
                                         WHERE m.announcement_id = a.id)
                         ORDER BY a.id""", (user["id"], user["id"])).fetchall()
    if not rows:
        return 0
    from models import official_account
    official = official_account()
    n = 0
    for a in rows:
        if _deliver(db, official, a["id"], a["title"], a["body"], user["id"]):
            db.execute("UPDATE announcements SET recipients = recipients + 1 WHERE id = ?", (a["id"],))
            n += 1
    db.commit()
    return n


def send_scheduled(logger=None):
    """Envia, uma única vez, os comunicados de SCHEDULED que ainda não saíram."""
    from security import log_action
    db = get_db()
    for a in SCHEDULED:
        if db.execute("SELECT 1 FROM announcements WHERE key = ?", (a["key"],)).fetchone():
            # já enviado: confirma se também chega a quem criar conta depois (e com o texto atual)
            db.execute("UPDATE announcements SET for_new = ?, title = ?, body = ? WHERE key = ?",
                       (1 if a.get("for_new") else 0, a["title"], a["body"], a["key"]))
            db.commit()
            continue
        aid, n = send(a["title"], a["body"], a.get("survey", 1), key=a["key"], for_new=a.get("for_new", 0))
        if aid:
            try:
                log_action(None, "ANNOUNCEMENT_SENT", f"{a['title']} · {n} contas · automático")
            except Exception:  # noqa: BLE001
                pass
            if logger:
                logger.info("Comunicado automático «%s» enviado a %s contas", a["key"], n)
