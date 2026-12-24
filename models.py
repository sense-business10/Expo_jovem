"""Consultas reutilizadas por várias rotas (todas parametrizadas — S1)."""
from db import get_db

CARD_SELECT = """
    SELECT p.*, u.full_name AS author_name, u.avatar AS author_avatar, u.status AS author_status, u.badge AS author_verified, u.official AS author_official,
           (SELECT stored_name FROM project_images i WHERE i.project_id = p.id ORDER BY position, id LIMIT 1) AS cover,
           (SELECT COALESCE(width, 0) || 'x' || COALESCE(height, 0) FROM project_images i3 WHERE i3.project_id = p.id
             ORDER BY position, id LIMIT 1) AS cover_dims,
           (SELECT group_concat(stored_name, ',') FROM (SELECT stored_name FROM project_images i2
             WHERE i2.project_id = p.id ORDER BY position, id)) AS gallery,
           (SELECT COUNT(*) FROM likes l WHERE l.project_id = p.id) AS like_count,
           (SELECT COUNT(*) FROM comments c WHERE c.project_id = p.id) AS comment_count,
           (SELECT u2.full_name FROM likes l2 JOIN users u2 ON u2.id = l2.user_id
             WHERE l2.project_id = p.id ORDER BY l2.created_at DESC LIMIT 1) AS last_liker
    FROM projects p JOIN users u ON u.id = p.author_id
"""


def project_cards(where="p.status = 'aprovado'", params=(), order="p.approved_at DESC, p.id DESC", limit=None, offset=0,
                  public=True):
    # contas suspensas pela equipa deixam de aparecer nas listas públicas
    sql = f"{CARD_SELECT} WHERE ({where}){' AND u.status != ' + chr(39) + 'suspensa' + chr(39) if public else ''} ORDER BY {order}"
    if limit:
        sql += " LIMIT ? OFFSET ?"
        params = (*params, limit, offset)
    return get_db().execute(sql, params).fetchall()


def get_project(project_id):
    return get_db().execute(
        f"{CARD_SELECT} WHERE p.id = ?", (project_id,)
    ).fetchone()


def project_images(project_id):
    return get_db().execute(
        "SELECT * FROM project_images WHERE project_id = ? ORDER BY position, id", (project_id,)
    ).fetchall()


def project_members(project_id):
    return get_db().execute(
        """SELECT u.id, u.full_name, u.email, u.province, u.occupation, u.avatar
           FROM project_members m JOIN users u ON u.id = m.user_id
           WHERE m.project_id = ? ORDER BY u.full_name""",
        (project_id,),
    ).fetchall()


def approved_institutions():
    return get_db().execute(
        "SELECT id, name FROM institutions WHERE status = 'aprovada' ORDER BY name"
    ).fetchall()


def platform_stats():
    db = get_db()
    return {
        "projects": db.execute("SELECT COUNT(*) FROM projects WHERE status = 'aprovado'").fetchone()[0],
        "youth": db.execute("SELECT COUNT(*) FROM users WHERE role = 'jovem' AND status = 'ativa'").fetchone()[0],
        "investors": db.execute("SELECT COUNT(*) FROM users WHERE role = 'investidor' AND status = 'ativa'").fetchone()[0],
        "provinces": db.execute(
            "SELECT COUNT(DISTINCT province) FROM projects WHERE status = 'aprovado' AND province IS NOT NULL"
        ).fetchone()[0],
    }


def message_notifications(user, limit=20):
    """Mensagens recebidas, uma linha por conversa: as que falta ler e as dos últimos 7 dias.
    São «novas» (contam no sino) até se abrir o sino ou ler a conversa; n = quantas mensagens."""
    from routes.chat import _snippet
    db, uid, seen = get_db(), user["id"], user["notif_seen_msg"] or 0
    items = []
    for r in db.execute(
            """SELECT c.id AS cid, c.kind, c.title, MAX(m.id) AS mid, SUM(m.id > cm.last_read_id) AS unread,
                      SUM(m.id > cm.last_read_id AND m.id > ?) AS fresh
               FROM conversation_members cm JOIN conversations c ON c.id = cm.conversation_id
               JOIN messages m ON m.conversation_id = c.id AND m.sender_id != cm.user_id AND m.deleted = 0
                    AND m.kind IN ('text', 'post', 'poll')
               WHERE cm.user_id = ? AND (m.id > cm.last_read_id OR m.created_at >= datetime('now', '-7 days'))
               GROUP BY c.id ORDER BY mid DESC LIMIT ?""", (seen, uid, limit)).fetchall():
        m = dict(db.execute("SELECT m.*, u.full_name, u.avatar FROM messages m JOIN users u ON u.id = m.sender_id WHERE m.id = ?",
                            (r["mid"],)).fetchone() or {})
        if not m:
            continue
        n, note = r["fresh"] or r["unread"] or 1, _snippet(m)
        if r["kind"] == "group":
            actor, note = r["title"] or "Grupo", (m["full_name"] or "").split(" ")[0] + ": " + note
            text = f"tem {n} mensagens" if n > 1 else "tem uma mensagem"
        else:
            actor, text = m["full_name"], f"enviou-te {n} mensagens" if n > 1 else "enviou-te uma mensagem"
        items.append({"at": m["created_at"], "kind": "message", "actor": actor, "avatar": m["avatar"], "title": None,
                      "text": text, "note": note[:120], "url": f"/conversas/{r['cid']}", "new": bool(r["fresh"]), "n": n})
    return items


def new_messages(user):
    """Quantas mensagens por ler chegaram desde que se abriu o sino (consulta leve, feita de 2 em 2 segundos)."""
    return get_db().execute(
        """SELECT COUNT(*) FROM messages m JOIN conversation_members cm
           ON cm.conversation_id = m.conversation_id AND cm.user_id = ?
           WHERE m.id > cm.last_read_id AND m.id > ? AND m.sender_id != ? AND m.deleted = 0
             AND m.kind IN ('text', 'post', 'poll')""",
        (user["id"], user["notif_seen_msg"] or 0, user["id"])).fetchone()[0]


def notifications(user, limit=40):
    """Atividade recente à volta do utilizador, sem tabela própria: lida das tabelas que já existem."""
    db = get_db()
    uid = user["id"]
    items = []
    for r in db.execute(
            """SELECT c.created_at AS at, u.full_name AS actor, u.avatar AS actor_avatar, p.title, p.id, p.category FROM contact_requests c
               JOIN projects p ON p.id = c.project_id JOIN users u ON u.id = c.sender_id
               WHERE p.author_id = ? ORDER BY c.created_at DESC LIMIT ?""", (uid, limit)):
        opp = r["category"] == "oportunidades"
        items.append({"at": r["at"], "kind": "contact", "actor": r["actor"], "avatar": r["actor_avatar"], "title": r["title"],
                      "text": "candidatou-se a" if opp else "pediu contacto sobre", "url": "/painel/?tab=recebidos"})
    for r in db.execute(
            """SELECT c.answered_at AS at, c.status, a.full_name AS actor, a.avatar AS actor_avatar, p.title, p.id FROM contact_requests c
               JOIN projects p ON p.id = c.project_id JOIN users a ON a.id = p.author_id
               WHERE c.sender_id = ? AND c.answered_at IS NOT NULL ORDER BY c.answered_at DESC LIMIT ?""", (uid, limit)):
        items.append({"at": r["at"], "kind": "answer" if r["status"] == "aceite" else "declined", "actor": r["actor"], "avatar": r["actor_avatar"],
                      "title": r["title"],
                      "text": "aceitou o teu pedido sobre" if r["status"] == "aceite" else "recusou o teu pedido sobre",
                      "url": f"/projetos/{r['id']}"})
    for r in db.execute(
            """SELECT cm.created_at AS at, u.full_name AS actor, u.avatar AS actor_avatar, p.title, p.id FROM comments cm
               JOIN projects p ON p.id = cm.project_id JOIN users u ON u.id = cm.user_id
               WHERE p.author_id = ? AND cm.user_id != ? AND cm.parent_id IS NULL ORDER BY cm.created_at DESC LIMIT ?""", (uid, uid, limit)):
        items.append({"at": r["at"], "kind": "comment", "actor": r["actor"], "avatar": r["actor_avatar"], "title": r["title"],
                      "text": "comentou em", "url": f"/projetos/{r['id']}#comentarios"})
    for r in db.execute(
            """SELECT l.created_at AS at, u.full_name AS actor, u.avatar AS actor_avatar, p.title, p.id FROM likes l
               JOIN projects p ON p.id = l.project_id JOIN users u ON u.id = l.user_id
               WHERE p.author_id = ? AND l.user_id != ? ORDER BY l.created_at DESC LIMIT ?""", (uid, uid, limit)):
        items.append({"at": r["at"], "kind": "like", "actor": r["actor"], "avatar": r["actor_avatar"], "title": r["title"],
                      "text": "gostou de", "url": f"/projetos/{r['id']}"})
    for r in db.execute(
            """SELECT f.created_at AS at, u.id AS uid, u.full_name AS actor, u.avatar AS actor_avatar FROM follows f
               JOIN users u ON u.id = f.follower_id WHERE f.followed_id = ? ORDER BY f.created_at DESC LIMIT ?""", (uid, limit)):
        items.append({"at": r["at"], "kind": "follow", "actor": r["actor"], "avatar": r["actor_avatar"], "title": None,
                      "text": "começou a seguir-te", "url": f"/pessoa/{r['uid']}"})
    for r in db.execute(
            """SELECT s.created_at AS at, s.note, u.full_name AS actor, u.avatar AS actor_avatar, p.title, p.id FROM shares s
               JOIN users u ON u.id = s.sender_id JOIN projects p ON p.id = s.project_id
               WHERE s.recipient_id = ? AND p.status = 'aprovado' ORDER BY s.created_at DESC LIMIT ?""", (uid, limit)):
        items.append({"at": r["at"], "kind": "share", "actor": r["actor"], "avatar": r["actor_avatar"], "title": r["title"],
                      "text": "partilhou contigo", "note": r["note"], "url": f"/projetos/{r['id']}"})
    for r in db.execute(
            """SELECT cl.created_at AS at, u.full_name AS actor, u.avatar AS actor_avatar, p.title, p.id, c.id AS cid
               FROM comment_likes cl JOIN comments c ON c.id = cl.comment_id JOIN users u ON u.id = cl.user_id
               JOIN projects p ON p.id = c.project_id
               WHERE c.user_id = ? AND cl.user_id != ? ORDER BY cl.created_at DESC LIMIT ?""", (uid, uid, limit)):
        items.append({"at": r["at"], "kind": "clike", "actor": r["actor"], "avatar": r["actor_avatar"], "title": r["title"],
                      "text": "adorou o teu comentário em", "url": f"/projetos/{r['id']}#c{r['cid']}"})
    for r in db.execute(
            """SELECT c.created_at AS at, u.full_name AS actor, u.avatar AS actor_avatar, p.title, p.id, c.id AS cid
               FROM comments c JOIN comments pc ON pc.id = c.parent_id JOIN users u ON u.id = c.user_id
               JOIN projects p ON p.id = c.project_id
               WHERE pc.user_id = ? AND c.user_id != ? ORDER BY c.created_at DESC LIMIT ?""", (uid, uid, limit)):
        items.append({"at": r["at"], "kind": "reply", "actor": r["actor"], "avatar": r["actor_avatar"], "title": r["title"],
                      "text": "respondeu ao teu comentário em", "url": f"/projetos/{r['id']}#c{r['cid']}"})
    for r in db.execute(
            """SELECT updated_at AS at, title, id FROM projects WHERE author_id = ? AND status = 'rejeitado'
               ORDER BY updated_at DESC LIMIT ?""", (uid, limit)):
        items.append({"at": r["at"], "kind": "rejected", "actor": None, "title": r["title"],
                      "text": "precisa de alterações antes de ser publicado", "url": f"/projetos/{r['id']}/editar"})
    items.sort(key=lambda i: i["at"] or "", reverse=True)
    items = items[:limit]
    seen = user["notif_seen_at"] or ""
    for i in items:
        i["new"] = (i["at"] or "") > seen
    return items


# ------------------------------------------------------------------ Rede (seguir)

def follow_counts(user_id):
    db = get_db()
    return {
        "followers": db.execute("SELECT COUNT(*) FROM follows WHERE followed_id = ?", (user_id,)).fetchone()[0],
        "following": db.execute("SELECT COUNT(*) FROM follows WHERE follower_id = ?", (user_id,)).fetchone()[0],
    }


def following_ids(user_id):
    return {r[0] for r in get_db().execute("SELECT followed_id FROM follows WHERE follower_id = ?", (user_id,))}


# ------------------------------------------------------------------ Conta oficial (comunicados)
OFFICIAL_NAME = "Expo Empodera+"
OFFICIAL_AVATAR = "oficial-expo-empodera.png"
OFFICIAL_EMAIL = "oficial@expoempodera.invalid"  # endereço que não existe: ninguém recebe códigos nem entra nesta conta


def official_account(create=True):
    """A conta «Expo Empodera+» com selo de verificação. Não é de nenhuma pessoa: só envia comunicados."""
    import secrets
    import shutil
    from pathlib import Path
    from flask import current_app
    from werkzeug.security import generate_password_hash
    db = get_db()
    row = db.execute("SELECT * FROM users WHERE official = 1 ORDER BY id LIMIT 1").fetchone()
    if row and not row["badge"]:
        db.execute("UPDATE users SET badge = 1 WHERE id = ?", (row["id"],))
        db.commit()
        row = db.execute("SELECT * FROM users WHERE id = ?", (row["id"],)).fetchone()
    if row or not create:
        return row
    try:
        dest = Path(current_app.config["UPLOAD_FOLDER"]) / OFFICIAL_AVATAR
        if not dest.exists():
            shutil.copyfile(Path(current_app.static_folder) / "img" / "icon-512.png", dest)
    except OSError:
        pass
    db.execute(
        """INSERT INTO users (full_name, email, password_hash, role, status, official, verified, email_confirmed,
                              avatar, in_directory, password_set, bio)
           VALUES (?, ?, ?, 'admin', 'ativa', 1, 1, 1, ?, 0, 0, ?)""",
        (OFFICIAL_NAME, OFFICIAL_EMAIL, generate_password_hash(secrets.token_urlsafe(48)), OFFICIAL_AVATAR,
         "Conta oficial da Expo Empodera+. Comunicados importantes para toda a comunidade."))
    db.execute("UPDATE users SET badge = 1 WHERE official = 1")
    db.commit()
    return db.execute("SELECT * FROM users WHERE official = 1 ORDER BY id LIMIT 1").fetchone()
