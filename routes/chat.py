"""Conversas: privadas (a dois) e grupos. Vistos como no WhatsApp, reações com emoji e ficheiros (foto ou PDF)."""
import sqlite3
import re
import time
from datetime import datetime, timedelta

from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, url_for, current_app

from db import get_db
from security import (current_user, delete_upload, log_action, login_required, save_upload, verify_csrf)
from utils import age_from, clean

bp = Blueprint("chat", __name__, url_prefix="/conversas")

REACTIONS = ["❤️", "👍", "😂", "😮", "😢", "🙏", "🔥", "👏"]
ONLINE_SECONDS = 45
PAGE = 60
_rate = {}


# ------------------------------------------------------------------ ajudas

def _active(user):
    return bool(user) and user["status"] == "ativa"


def touch_presence(user_id):
    """Marca a pessoa como ativa e as mensagens que lhe chegaram como entregues (✓✓)."""
    db = get_db()
    db.execute("UPDATE users SET last_seen_at = CURRENT_TIMESTAMP WHERE id = ?", (user_id,))
    db.execute(
        """UPDATE conversation_members SET last_delivered_id =
               COALESCE((SELECT MAX(id) FROM messages m WHERE m.conversation_id = conversation_members.conversation_id), 0)
           WHERE user_id = ?""", (user_id,))
    db.commit()


def is_online(last_seen):
    if not last_seen:
        return False
    try:
        seen = datetime.fromisoformat(str(last_seen).replace(" ", "T")[:19])
    except ValueError:
        return False
    return datetime.utcnow() - seen <= timedelta(seconds=ONLINE_SECONDS)


def _member(conv_id, user_id):
    return get_db().execute("SELECT * FROM conversation_members WHERE conversation_id = ? AND user_id = ?",
                            (conv_id, user_id)).fetchone()


def _conv_or_404(conv_id, user):
    conv = get_db().execute("SELECT * FROM conversations WHERE id = ?", (conv_id,)).fetchone()
    me = conv and _member(conv_id, user["id"])
    if not conv or not me:
        abort(404)
    return conv, me


def _follows(a, b):
    return bool(get_db().execute("SELECT 1 FROM follows WHERE follower_id = ? AND followed_id = ?", (a, b)).fetchone())


def can_message(me, other):
    """Regras de quem pode escrever a quem. Devolve (pode, motivo)."""
    if not other or other["status"] != "ativa" or other["id"] == me["id"]:
        return False, "Esta conta não está disponível."
    if me["role"] == "admin":
        return True, ""
    if other["role"] == "admin":
        return False, "A equipa Expo Empodera+ fala contigo quando precisar."
    # proteção de menores: só recebem mensagens de quem eles seguem
    if (age_from(other["birth_date"]) or 99) < 18 and not _follows(other["id"], me["id"]):
        return False, "Esta pessoa só recebe mensagens de quem ela segue."
    return True, ""


def _rate_ok(user_id, limit=30, window=60):
    now = time.time()
    hits = [t for t in _rate.get(user_id, []) if now - t < window]
    if len(hits) >= limit:
        _rate[user_id] = hits
        return False
    hits.append(now)
    _rate[user_id] = hits
    return True


def _others(conv_id, user_id):
    return get_db().execute(
        """SELECT u.id, u.full_name, u.avatar, u.role, u.official, u.badge AS verified, CASE WHEN COALESCE(u.show_active, 1) = 1 AND (SELECT COALESCE(show_active, 1) FROM users WHERE id = ?) = 1 THEN u.last_seen_at END AS last_seen_at, cm.role AS conv_role, cm.last_read_id,
                  cm.last_delivered_id, cm.accepted
           FROM conversation_members cm JOIN users u ON u.id = cm.user_id
           WHERE cm.conversation_id = ? AND cm.user_id != ? ORDER BY u.full_name""", (user_id, conv_id, user_id)).fetchall()


TYPING_SECONDS = 6   # "a escrever…" desaparece sozinho se a pessoa parar sem enviar
DELIVER_SECONDS = 20  # quem esteve ativo há tão pouco tempo recebe logo (✓✓)


def _stale(last_seen, secs=10):
    try:
        return datetime.utcnow() - datetime.fromisoformat(str(last_seen).replace(" ", "T")[:19]) > timedelta(seconds=secs)
    except ValueError:
        return True


def _news(user, since):
    """Mensagens que chegaram depois de «since» e ainda não foram lidas: para o aviso que aparece em qualquer página."""
    avatar_html = current_app.jinja_env.globals["avatar_html"]
    rows = get_db().execute(
        """SELECT m.*, u.full_name, u.avatar, c.kind AS conv_kind, c.title AS conv_title, cm.accepted
           FROM messages m JOIN conversation_members cm ON cm.conversation_id = m.conversation_id AND cm.user_id = ?
           JOIN conversations c ON c.id = m.conversation_id JOIN users u ON u.id = m.sender_id
           WHERE m.id > ? AND m.id > cm.last_read_id AND m.sender_id != ? AND m.deleted = 0
             AND m.kind IN ('text', 'post', 'poll') ORDER BY m.id DESC LIMIT 5""", (user["id"], since, user["id"])).fetchall()
    out = []
    for m in reversed([dict(r) for r in rows]):
        group = m["conv_kind"] == "group"
        text = _snippet(m)
        if group:
            text = (m["full_name"] or "").split(" ")[0] + ": " + text
        out.append({"id": m["id"], "conv": m["conversation_id"], "url": url_for("chat.room", conv_id=m["conversation_id"]),
                    "name": (m["conv_title"] or "Grupo") if group else m["full_name"], "text": text,
                    "request": not m["accepted"], "av": str(avatar_html(m["full_name"] or "?", m["avatar"]))})
    return out


def _typing(conv_id, user_id):
    """Quem está a escrever (ou a gravar áudio) nesta conversa, tirando eu."""
    rows = get_db().execute(
        f"""SELECT u.full_name, cm.typing_kind FROM conversation_members cm JOIN users u ON u.id = cm.user_id
           WHERE cm.conversation_id = ? AND cm.user_id != ? AND cm.accepted = 1
             AND cm.typing_at >= datetime('now', '-{TYPING_SECONDS} seconds')""", (conv_id, user_id)).fetchall()
    return [{"n": (r["full_name"] or "").split()[0] if r["full_name"] else "", "k": r["typing_kind"] or "text"} for r in rows]


def _tick(msg_id, others):
    """✓ enviada · ✓✓ entregue (a pessoa está ativa) · ✓✓ cor = lida."""
    if not others:
        return "read"
    if all(o["last_read_id"] >= msg_id for o in others):
        return "read"
    if all(max(o["last_delivered_id"], o["last_read_id"]) >= msg_id for o in others):
        return "delivered"
    return "sent"


def _messages(conv_id, after=0, before=None, limit=PAGE):
    db = get_db()
    if before:
        rows = db.execute(
            """SELECT * FROM (SELECT m.*, u.full_name, u.avatar, u.role, u.official FROM messages m LEFT JOIN users u ON u.id = m.sender_id
               WHERE m.conversation_id = ? AND m.id < ? ORDER BY m.id DESC LIMIT ?) ORDER BY id""",
            (conv_id, before, limit)).fetchall()
    elif after:
        rows = db.execute(
            """SELECT m.*, u.full_name, u.avatar, u.role, u.official FROM messages m LEFT JOIN users u ON u.id = m.sender_id
               WHERE m.conversation_id = ? AND m.id > ? ORDER BY m.id LIMIT 200""", (conv_id, after)).fetchall()
    else:
        rows = db.execute(
            """SELECT * FROM (SELECT m.*, u.full_name, u.avatar, u.role, u.official FROM messages m LEFT JOIN users u ON u.id = m.sender_id
               WHERE m.conversation_id = ? ORDER BY m.id DESC LIMIT ?) ORDER BY id""", (conv_id, limit)).fetchall()
    return [dict(r) for r in rows]


def _reactions(msg_ids, user_id):
    if not msg_ids:
        return {}
    q = ",".join("?" * len(msg_ids))
    out = {}
    for r in get_db().execute(
            f"""SELECT message_id, emoji, COUNT(*) AS n, SUM(user_id = ?) AS mine FROM message_reactions
                WHERE message_id IN ({q}) GROUP BY message_id, emoji ORDER BY MIN(created_at)""", (user_id, *msg_ids)):
        out.setdefault(r["message_id"], []).append({"e": r["emoji"], "n": r["n"], "mine": bool(r["mine"])})
    return out


def _mark_read(conv_id, user_id):
    db = get_db()
    last = db.execute("SELECT COALESCE(MAX(id), 0) FROM messages WHERE conversation_id = ?", (conv_id,)).fetchone()[0]
    db.execute("""UPDATE conversation_members SET last_read_id = ?, last_delivered_id = MAX(last_delivered_id, ?)
                  WHERE conversation_id = ? AND user_id = ?""", (last, last, conv_id, user_id))
    db.commit()


def can_send(conv, me):
    """Nos grupos, os administradores podem fechar o envio de mensagens a toda a gente menos a eles."""
    return conv["kind"] != "group" or me["role"] == "admin" or not conv["send_admins"]


def can_edit_info(conv, me):
    """Mudar o nome e a foto do grupo."""
    return conv["kind"] == "group" and (me["role"] == "admin" or not conv["edit_admins"])


def _polls(msg_ids, user_id):
    """Opções, votos e quem votou, para cada sondagem."""
    if not msg_ids:
        return {}
    db = get_db()
    q = ",".join("?" * len(msg_ids))
    out = {}
    for o in db.execute(f"SELECT * FROM poll_options WHERE message_id IN ({q}) ORDER BY message_id, position, id",
                        tuple(msg_ids)):
        out.setdefault(o["message_id"], {"options": [], "voters": set()})["options"].append(
            {"id": o["id"], "text": o["text"], "n": 0, "mine": False, "who": []})
    by_opt = {o["id"]: o for d in out.values() for o in d["options"]}
    for v in db.execute(
            f"""SELECT v.option_id, v.message_id, v.user_id, u.full_name, u.avatar FROM poll_votes v
                JOIN users u ON u.id = v.user_id WHERE v.message_id IN ({q}) ORDER BY v.created_at, v.user_id""",
            tuple(msg_ids)):
        o = by_opt.get(v["option_id"])
        if not o:
            continue
        o["n"] += 1
        o["mine"] = o["mine"] or v["user_id"] == user_id
        if len(o["who"]) < 3:
            o["who"].append({"name": v["full_name"], "avatar": v["avatar"]})
        out[v["message_id"]]["voters"].add(v["user_id"])
    for d in out.values():
        total = len(d["voters"])
        top = max([o["n"] for o in d["options"]] or [0])
        for o in d["options"]:
            o["pct"] = int(round(o["n"] * 20 / total)) * 5 if total else 0  # de 5 em 5 (classes CSS, sem estilos inline)
            o["top"] = bool(o["n"]) and o["n"] == top
        d["total"] = total
        d["voted"] = any(o["mine"] for o in d["options"])
        d["sig"] = "|".join(f"{o['id']}:{o['n']}:{int(o['mine'])}" for o in d["options"])
        del d["voters"]
    return out


def _snippet(m):
    """Resumo curto de uma mensagem, para a citação de uma resposta."""
    if m["deleted"]:
        return "Mensagem apagada"
    if m["kind"] == "post":
        return "Publicação partilhada"
    if m["kind"] == "poll":
        return "📊 " + (m["body"] or "Sondagem")
    body = " ".join((m["body"] or "").split())
    if m["file_kind"] == "image":
        return "📷 " + (body or "Foto")
    if m["file_kind"] == "pdf":
        return "📄 " + (body or m["file_original"] or "Documento")
    if m["file_kind"] == "audio":
        return "🎤 Mensagem de voz (" + _clock(m.get("audio_secs")) + ")"
    return body[:140] + ("…" if len(body) > 140 else "")


def _clock(secs):
    secs = max(0, int(secs or 0))
    return f"{secs // 60}:{secs % 60:02d}"


def _wave(raw):
    """Forma da onda enviada pelo navegador: até 64 números de 0 a 100, separados por vírgulas."""
    vals = []
    for part in (raw or "").split(",")[:64]:
        try:
            vals.append(min(100, max(0, int(part))))
        except ValueError:
            return None
    return ",".join(map(str, vals)) if len(vals) >= 8 else None


AUDIO_EXT = {"audio/mp4": "m4a", "audio/x-m4a": "m4a", "audio/aac": "m4a", "audio/webm": "webm", "audio/ogg": "ogg",
             "video/mp4": "m4a", "video/webm": "webm"}


def _replies(ids):
    """As mensagens citadas (para mostrar por cima da resposta)."""
    if not ids:
        return {}
    q = ",".join("?" * len(ids))
    out = {}
    for r in get_db().execute(
            f"""SELECT m.id, m.conversation_id, m.sender_id, m.kind, m.body, m.file_kind, m.file_stored, m.file_original,
                       m.audio_secs, m.deleted, u.full_name FROM messages m LEFT JOIN users u ON u.id = m.sender_id WHERE m.id IN ({q})""",
            tuple(ids)):
        d = dict(r)
        d["text"] = _snippet(d)
        out[d["id"]] = d
    return out


def _title(conv, others):
    if conv["kind"] == "group":
        return conv["title"] or "Grupo"
    return others[0]["full_name"] if others else "Conversa"


def _system(conv_id, text):
    db = get_db()
    db.execute("INSERT INTO messages (conversation_id, sender_id, kind, body) VALUES (?, NULL, 'system', ?)", (conv_id, text))
    db.execute("UPDATE conversations SET last_msg_at = CURRENT_TIMESTAMP WHERE id = ?", (conv_id,))


def unread_conversations(user_id):
    """Quantas conversas têm mensagens por ler (para o número no botão Conversas)."""
    return get_db().execute(
        """SELECT COUNT(*) FROM conversation_members cm
           WHERE cm.user_id = ? AND cm.accepted = 1 AND EXISTS (
               SELECT 1 FROM messages m WHERE m.conversation_id = cm.conversation_id AND m.id > cm.last_read_id
               AND (m.sender_id IS NULL OR m.sender_id != cm.user_id))""", (user_id,)).fetchone()[0]


def _connections(user_id, q=""):
    """Pessoas para começar uma conversa: quem eu sigo e quem me segue primeiro; com pesquisa, toda a gente ativa."""
    db = get_db()
    if q:
        like = f"%{q}%"
        return db.execute(
            """SELECT u.id, u.full_name, u.avatar, u.role, u.province, CASE WHEN COALESCE(u.show_active, 1) = 1 AND (SELECT COALESCE(show_active, 1) FROM users WHERE id = ?) = 1 THEN u.last_seen_at END AS last_seen_at FROM users u
               WHERE u.status = 'ativa' AND u.role != 'admin' AND u.id != ? AND u.full_name LIKE ?
               ORDER BY (u.id IN (SELECT followed_id FROM follows WHERE follower_id = ?)) DESC, u.full_name LIMIT 40""",
            (user_id, user_id, like, user_id)).fetchall()
    return db.execute(
        """SELECT u.id, u.full_name, u.avatar, u.role, u.province, CASE WHEN COALESCE(u.show_active, 1) = 1 AND (SELECT COALESCE(show_active, 1) FROM users WHERE id = ?) = 1 THEN u.last_seen_at END AS last_seen_at FROM users u
           WHERE u.status = 'ativa' AND u.role != 'admin' AND u.id != ? AND (
               u.id IN (SELECT followed_id FROM follows WHERE follower_id = ?)
               OR u.id IN (SELECT follower_id FROM follows WHERE followed_id = ?))
           ORDER BY u.full_name LIMIT 200""", (user_id, user_id, user_id, user_id)).fetchall()


def _shared_posts(ids, user):
    """Dados das publicações partilhadas; None se já não estiver visível para esta pessoa."""
    if not ids:
        return {}
    from models import CARD_SELECT
    from security import can_view_project
    q = ",".join("?" * len(ids))
    out = {}
    for p in get_db().execute(f"{CARD_SELECT} WHERE p.id IN ({q})", tuple(ids)).fetchall():
        out[p["id"]] = p if can_view_project(user, p) else None
    return out


def _listened(ids, user, others):
    """Estado de cada mensagem de voz: s = novo | ouvido | '' e n = quantas pessoas ouviram (só para quem enviou, nos grupos).
    Quem recebe vê se já a ouviu; quem envia vê se já foi ouvida por quem aceitou a conversa."""
    if not ids:
        return {}
    from db import get_setting
    since = int(get_setting("audio_listens_from", "0") or 0)
    db = get_db()
    q = ",".join("?" * len(ids))
    who = {}
    for r in db.execute(f"SELECT message_id, user_id FROM audio_listens WHERE message_id IN ({q})", tuple(ids)):
        who.setdefault(r["message_id"], set()).add(r["user_id"])
    peers = {o["id"] for o in others if o["accepted"]}
    out = {}
    for m in db.execute(f"SELECT id, sender_id FROM messages WHERE file_kind = 'audio' AND deleted = 0 AND id IN ({q})",
                        tuple(ids)):
        heard = who.get(m["id"], set())
        if m["sender_id"] == user["id"]:
            n = len(heard & peers)
            out[m["id"]] = {"s": "ouvido" if n else "", "n": n if n and n < len(peers) else 0}
        else:
            out[m["id"]] = {"s": "ouvido" if user["id"] in heard else ("novo" if m["id"] > since else ""), "n": 0}
    return out


def _surveys(ids, user_id):
    """Para cada comunicado com avaliação: se esta pessoa já respondeu (e o que respondeu)."""
    ids = [i for i in ids if i]
    if not ids:
        return {}
    db = get_db()
    marks = ",".join("?" * len(ids))
    out = {r["id"]: {"id": r["id"], "done": None} for r in db.execute(
        f"SELECT id FROM announcements WHERE survey = 1 AND id IN ({marks})", ids)}
    for r in db.execute(f"SELECT announcement_id, stars, comment FROM announcement_feedback WHERE user_id = ? AND announcement_id IN ({marks})",
                        (user_id, *ids)):
        if r["announcement_id"] in out:
            out[r["announcement_id"]]["done"] = dict(r)
    return out


def _render_msgs(msgs, user, others, conv):
    from flask import get_template_attribute
    bubble = get_template_attribute("chat/_msg.html", "bubble")
    reacts = _reactions([m["id"] for m in msgs], user["id"])
    posts = _shared_posts({m["project_id"] for m in msgs if m.get("project_id")}, user)
    polls = _polls([m["id"] for m in msgs if m["kind"] == "poll" and not m["deleted"]], user["id"])
    listened = _listened([m["id"] for m in msgs if m["file_kind"] == "audio"], user, others)
    quoted = _replies({m["reply_to"] for m in msgs if m.get("reply_to") and not m["deleted"]})
    surveys = _surveys({m.get("announcement_id") for m in msgs if m.get("announcement_id")}, user["id"])
    out = []
    for m in msgs:
        q = quoted.get(m.get("reply_to"))
        m["reply"] = q if q and q["conversation_id"] == m["conversation_id"] else None
        m["snippet"] = _snippet(m)
        m["post"] = posts.get(m.get("project_id")) if m.get("project_id") else None
        m["poll"] = polls.get(m["id"])
        m["survey"] = surveys.get(m.get("announcement_id")) if m.get("announcement_id") else None
        m["listened"] = listened.get(m["id"], {"s": "", "n": 0})
        m["reacts"] = reacts.get(m["id"], [])
        m["tick"] = _tick(m["id"], others) if m["sender_id"] == user["id"] else None
        out.append(str(bubble(m, user, conv)))
    return "".join(out)


# ------------------------------------------------------------------ páginas

@bp.route("/")
@login_required
def index():
    user = current_user()
    touch_presence(user["id"])
    tab = "pedidos" if request.args.get("ver") == "pedidos" else "conversas"
    rows = get_db().execute(
        """SELECT c.*, cm.accepted, cm.last_read_id, cm.role AS my_role,
                  (SELECT COUNT(*) FROM messages m WHERE m.conversation_id = c.id AND m.id > cm.last_read_id
                     AND (m.sender_id IS NULL OR m.sender_id != cm.user_id) AND m.kind IN ('text', 'post', 'poll')) AS unread,
                  lm.id AS lm_id, lm.body AS lm_body, lm.kind AS lm_kind, lm.sender_id AS lm_sender, lm.file_kind AS lm_file, lm.audio_secs AS lm_secs,
                  lm.deleted AS lm_deleted, lm.created_at AS lm_at, lu.full_name AS lm_name, lm.project_id AS lm_post
           FROM conversation_members cm JOIN conversations c ON c.id = cm.conversation_id
           LEFT JOIN messages lm ON lm.id = (SELECT MAX(id) FROM messages WHERE conversation_id = c.id)
           LEFT JOIN users lu ON lu.id = lm.sender_id
           WHERE cm.user_id = ? AND (c.kind = 'group' OR lm.id IS NOT NULL)
           ORDER BY COALESCE(c.last_msg_at, c.created_at) DESC""", (user["id"],)).fetchall()
    items, requests = [], 0
    for r in rows:
        others = _others(r["id"], user["id"])
        item = dict(r)
        item["title"] = _title(r, others)
        item["peer"] = others[0] if (r["kind"] == "direct" and others) else None
        item["online"] = bool(item["peer"]) and is_online(item["peer"]["last_seen_at"])
        item["n_members"] = len(others) + 1
        item["tick"] = _tick(r["lm_id"], others) if r["lm_sender"] == user["id"] else None
        if r["accepted"]:
            items.append(item) if tab == "conversas" else None
        else:
            requests += 1
            items.append(item) if tab == "pedidos" else None
    from presence import active_now
    return render_template("chat/list.html", items=items, tab=tab, requests=requests,
                           active=active_now(user) if tab == "conversas" else [])


@bp.route("/procurar")
@login_required
def find_people():
    """Lupa das Conversas: pessoas cujo nome começa (ou tem uma palavra que começa) pelo que se escreveu."""
    from routes.search import fold, match
    user = current_user()
    q = fold(clean(request.args.get("q"), 60).strip())
    if not q:
        return ""
    db = get_db()
    follows = {r[0] for r in db.execute("SELECT followed_id FROM follows WHERE follower_id = ?", (user["id"],))}
    rows = db.execute(
        """SELECT u.id, u.full_name, u.avatar, u.role, u.province,
                  CASE WHEN COALESCE(u.show_active, 1) = 1 AND ? = 1 THEN u.last_seen_at END AS last_seen_at
           FROM users u WHERE u.status = 'ativa' AND u.role != 'admin' AND u.id != ?""",
        (0 if user["show_active"] == 0 else 1, user["id"])).fetchall()
    found = []
    for r in rows:
        at = match(r["full_name"], q)
        if at >= 0:
            found.append((r["id"] not in follows, at > 0, fold(r["full_name"]), r))
    found.sort(key=lambda t: t[:3])
    people = [t[3] for t in found[:20]]
    return render_template("chat/_people.html", people=people, can_chat=_active(user), is_online=is_online)


@bp.route("/nova")
@login_required
def new():
    user = current_user()
    if not _active(user):
        abort(403)
    q = clean(request.args.get("q"), 60)
    people = _connections(user["id"], q)
    return render_template("chat/new.html", people=people, q=q, is_online=is_online)


def direct_conversation(me, other):
    """Devolve o id da conversa a dois com esta pessoa (cria-a se for preciso), ou (None, motivo)."""
    ok, why = can_message(me, other)
    if not ok:
        return None, why
    db = get_db()
    key = f"{min(me['id'], other['id'])}:{max(me['id'], other['id'])}"
    conv = db.execute("SELECT id FROM conversations WHERE direct_key = ?", (key,)).fetchone()
    if conv:
        return conv["id"], ""
    cid = db.execute("INSERT INTO conversations (kind, direct_key, created_by) VALUES ('direct', ?, ?)",
                     (key, me["id"])).lastrowid
    # quem recebe aceita automaticamente se já segue quem escreve (ou se é a equipa)
    accepted = 1 if (me["role"] == "admin" or _follows(other["id"], me["id"])) else 0
    db.execute("INSERT INTO conversation_members (conversation_id, user_id, accepted) VALUES (?, ?, 1)", (cid, me["id"]))
    db.execute("INSERT INTO conversation_members (conversation_id, user_id, accepted) VALUES (?, ?, ?)",
               (cid, other["id"], accepted))
    db.commit()
    return cid, ""


def post_message(conv_id, sender, body="", project_id=None, kind="text", file=None):
    """Grava uma mensagem e marca-a como lida por quem a enviou."""
    db = get_db()
    stored, original, fkind = file or (None, None, None)
    mid = db.execute(
        """INSERT INTO messages (conversation_id, sender_id, kind, body, file_stored, file_original, file_kind, project_id)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (conv_id, sender["id"], kind, body, stored, original, fkind, project_id)).lastrowid
    db.execute("UPDATE conversations SET last_msg_at = CURRENT_TIMESTAMP WHERE id = ?", (conv_id,))
    # responder a um pedido de mensagem é aceitá-lo; e quem envia deixa de estar «a escrever»
    db.execute("UPDATE conversation_members SET accepted = 1, last_read_id = ?, last_delivered_id = ?, typing_at = NULL "
               "WHERE conversation_id = ? AND user_id = ?", (mid, mid, conv_id, sender["id"]))
    # quem está ligado neste momento recebe logo: ✓✓ como no WhatsApp
    db.execute(f"""UPDATE conversation_members SET last_delivered_id = MAX(last_delivered_id, ?)
                   WHERE conversation_id = ? AND user_id != ? AND user_id IN
                     (SELECT id FROM users WHERE last_seen_at >= datetime('now', '-{DELIVER_SECONDS} seconds'))""",
               (mid, conv_id, sender["id"]))
    return mid


def recent_conversations(user_id, limit=8):
    """Conversas recentes (para partilhar uma publicação)."""
    rows = get_db().execute(
        """SELECT c.* FROM conversation_members cm JOIN conversations c ON c.id = cm.conversation_id
           WHERE cm.user_id = ? AND cm.accepted = 1 AND c.last_msg_at IS NOT NULL
           ORDER BY c.last_msg_at DESC LIMIT ?""", (user_id, limit)).fetchall()
    out = []
    for r in rows:
        others = _others(r["id"], user_id)
        if r["kind"] == "direct" and (not others or others[0]["official"] or others[0]["role"] == "admin"):
            continue  # a conta oficial e a equipa não recebem mensagens nem partilhas
        out.append({"id": r["id"], "kind": r["kind"], "title": _title(r, others), "photo": r["photo"],
                    "peer": others[0] if r["kind"] == "direct" else None, "n": len(others) + 1})
    return out


@bp.route("/com/<int:user_id>")
@login_required
def direct(user_id):
    """Abre (ou cria) a conversa a dois com esta pessoa."""
    user = current_user()
    if not _active(user):
        abort(403)
    other = get_db().execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    cid, why = direct_conversation(user, other) if other else (None, "Esta conta não está disponível.")
    if not cid:
        flash(why, "warning")
        return redirect(request.referrer or url_for("chat.new"))
    return redirect(url_for("chat.room", conv_id=cid))


@bp.route("/grupo/novo", methods=["GET", "POST"])
@login_required
def new_group():
    user = current_user()
    if not _active(user):
        abort(403)
    people = _connections(user["id"])
    errors = {}
    if request.method == "POST":
        verify_csrf()
        title = clean(request.form.get("title"), 60)
        allowed = {p["id"] for p in people}
        chosen = [int(v) for v in request.form.getlist("members") if v.isdigit() and int(v) in allowed][:100]
        if len(title) < 2:
            errors["title"] = "Dá um nome ao grupo."
        if not chosen:
            errors["members"] = "Escolhe pelo menos uma pessoa."
        if not errors:
            db = get_db()
            cid = db.execute("INSERT INTO conversations (kind, title, created_by) VALUES ('group', ?, ?)",
                             (title, user["id"])).lastrowid
            db.execute("INSERT INTO conversation_members (conversation_id, user_id, role) VALUES (?, ?, 'admin')",
                       (cid, user["id"]))
            for uid in chosen:
                other = db.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
                if can_message(user, other)[0]:
                    db.execute("INSERT OR IGNORE INTO conversation_members (conversation_id, user_id) VALUES (?, ?)", (cid, uid))
            _system(cid, f"{user['full_name']} criou o grupo «{title}»")
            db.commit()
            log_action(user["id"], "CHAT_GROUP_CREATE", f"Grupo {cid}")
            return redirect(url_for("chat.room", conv_id=cid))
    return render_template("chat/group_new.html", people=people, errors=errors, values=request.form)


@bp.route("/<int:conv_id>")
@login_required
def room(conv_id):
    user = current_user()
    conv, me = _conv_or_404(conv_id, user)
    touch_presence(user["id"])
    others = _others(conv_id, user["id"])
    msgs = _messages(conv_id)
    if me["accepted"]:
        _mark_read(conv_id, user["id"])
    peer = others[0] if conv["kind"] == "direct" and others else None
    blocked = None
    if peer:
        other = get_db().execute("SELECT * FROM users WHERE id = ?", (peer["id"],)).fetchone()
        ok, why = can_message(user, other)
        blocked = None if ok else why
    official = bool(peer and peer["official"])
    if official:
        blocked = "Conta oficial da Expo Empodera+: aqui recebes os comunicados importantes."
    return render_template(
        "chat/room.html", conv=conv, me=me, others=others, peer=peer, title=_title(conv, others), official=official,
        html=_render_msgs(msgs, user, others, conv), last_id=msgs[-1]["id"] if msgs else 0,
        first_id=msgs[0]["id"] if msgs else 0, has_older=len(msgs) >= PAGE, online=bool(peer) and is_online(peer["last_seen_at"]),
        reactions=REACTIONS, blocked=blocked or (None if can_send(conv, me) else "Só os administradores podem enviar mensagens."))


@bp.route("/<int:conv_id>/info")
@login_required
def info(conv_id):
    user = current_user()
    conv, me = _conv_or_404(conv_id, user)
    others = _others(conv_id, user["id"])
    if conv["kind"] == "direct":
        return redirect(url_for("social.person", user_id=others[0]["id"])) if others and others[0]["role"] != "admin" \
            else redirect(url_for("chat.room", conv_id=conv_id))
    member_ids = {o["id"] for o in others}
    candidates = [p for p in _connections(user["id"]) if p["id"] not in member_ids] if me["role"] == "admin" else []
    return render_template("chat/info.html", conv=conv, me=me, others=others, candidates=candidates, is_online=is_online,
                           can_edit=can_edit_info(conv, me))


# ------------------------------------------------------------------ ações (JSON)

def _json(**kw):
    return jsonify(**kw)


def can_post_in(conv_id, user):
    """Pode esta pessoa pôr alguma coisa nesta conversa? (nunca na conversa com a conta oficial)"""
    db = get_db()
    conv = db.execute("SELECT * FROM conversations WHERE id = ?", (conv_id,)).fetchone()
    me = db.execute("SELECT * FROM conversation_members WHERE conversation_id = ? AND user_id = ?", (conv_id, user["id"])).fetchone()
    if not conv or not me:
        return False
    return _send_problem(conv, me, user, count=False) is None


def _send_problem(conv, me, user, count=True):
    """Porque é que esta pessoa não pode escrever aqui agora (ou None)."""
    if not _active(user):
        return "A tua conta ainda não está ativa.", 403
    if not can_send(conv, me):
        return "Só os administradores podem enviar mensagens.", 403
    others = _others(conv["id"], user["id"])
    if conv["kind"] == "direct" and others:
        other = get_db().execute("SELECT * FROM users WHERE id = ?", (others[0]["id"],)).fetchone()
        ok, why = can_message(user, other)
        if not ok:
            return why, 403
    if count and not _rate_ok(user["id"]):
        return "Estás a enviar mensagens demasiado depressa. Espera um pouco.", 429
    return None


@bp.route("/<int:conv_id>/enviar", methods=["POST"])
@login_required
def send(conv_id):
    verify_csrf()
    user = current_user()
    conv, me = _conv_or_404(conv_id, user)
    why = _send_problem(conv, me, user)
    if why:
        return _json(error=why[0]), why[1]
    body = (request.form.get("body") or "").strip()[:4000]
    body = re.sub(r"\n{3,}", "\n\n", body)
    f = request.files.get("file")
    voice = request.files.get("audio")
    stored = original = fkind = None
    secs = wave = None
    if voice and voice.filename:
        # mensagem de voz: o navegador grava em MP4 (Safari, Chrome) ou WebM/Ogg (Android, Firefox)
        secs = request.form.get("secs", type=int)
        wave = _wave(request.form.get("wave"))
        if not secs or not 1 <= secs <= 600:
            return _json(error="A gravação é demasiado curta."), 400
        mime = (voice.mimetype or "").split(";")[0].strip().lower()
        voice.filename = "voz." + AUDIO_EXT.get(mime, "webm")
        fkind, body = "audio", ""
        try:
            original, stored = save_upload(voice, "audio")
        except ValueError:
            return _json(error="Não foi possível enviar a mensagem de voz."), 400
    elif f and f.filename:
        fkind = "pdf" if f.filename.lower().endswith(".pdf") or (f.mimetype or "") == "application/pdf" else "image"
        try:
            original, stored = save_upload(f, fkind)
        except ValueError as e:
            return _json(error=str(e)), 400
    if not body and not stored:
        return _json(error="Escreve uma mensagem."), 400
    db = get_db()
    mid = post_message(conv_id, user, body, file=(stored, original, fkind))
    if fkind == "audio":
        db.execute("UPDATE messages SET audio_secs = ?, audio_wave = ? WHERE id = ?", (secs, wave, mid))
    reply_to = request.form.get("reply_to", type=int)
    if reply_to and db.execute("SELECT 1 FROM messages WHERE id = ? AND conversation_id = ? AND kind != 'system'",
                               (reply_to, conv_id)).fetchone():
        db.execute("UPDATE messages SET reply_to = ? WHERE id = ?", (reply_to, mid))
    db.commit()
    msgs = _messages(conv_id, after=mid - 1)
    return _json(html=_render_msgs(msgs, user, _others(conv_id, user["id"]), conv), last_id=mid)


@bp.route("/<int:conv_id>/sondagem", methods=["POST"])
@login_required
def new_poll(conv_id):
    """Criar uma sondagem: uma pergunta e de 2 a 12 opções."""
    verify_csrf()
    user = current_user()
    conv, me = _conv_or_404(conv_id, user)
    why = _send_problem(conv, me, user)
    if why:
        return _json(error=why[0]), why[1]
    question = clean(request.form.get("question"), 200)
    options, seen = [], set()
    for v in request.form.getlist("option"):
        t = clean(v, 80)
        if t and t.lower() not in seen:
            seen.add(t.lower())
            options.append(t)
    if len(question) < 2:
        return _json(error="Escreve a pergunta."), 400
    if len(options) < 2:
        return _json(error="Escreve pelo menos duas opções diferentes."), 400
    options = options[:12]
    db = get_db()
    mid = post_message(conv_id, user, question, kind="poll")
    db.execute("UPDATE messages SET poll_multi = ? WHERE id = ?", (1 if request.form.get("multi") == "1" else 0, mid))
    for i, t in enumerate(options):
        db.execute("INSERT INTO poll_options (message_id, position, text) VALUES (?, ?, ?)", (mid, i, t))
    db.commit()
    msgs = _messages(conv_id, after=mid - 1)
    return _json(html=_render_msgs(msgs, user, _others(conv_id, user["id"]), conv), last_id=mid)


@bp.route("/sondagem/<int:msg_id>/votar", methods=["POST"])
@login_required
def vote(msg_id):
    """Votar (ou tirar o voto). Numa sondagem de uma resposta, votar noutra opção troca o voto."""
    verify_csrf()
    user = current_user()
    db = get_db()
    m = db.execute("SELECT * FROM messages WHERE id = ? AND kind = 'poll' AND deleted = 0", (msg_id,)).fetchone()
    if not m or not _member(m["conversation_id"], user["id"]) or not _active(user):
        abort(404)
    opt = db.execute("SELECT id FROM poll_options WHERE id = ? AND message_id = ?",
                     (request.form.get("option", type=int), msg_id)).fetchone()
    if not opt:
        abort(400)
    had = db.execute("SELECT 1 FROM poll_votes WHERE option_id = ? AND user_id = ?", (opt["id"], user["id"])).fetchone()
    if had:
        db.execute("DELETE FROM poll_votes WHERE option_id = ? AND user_id = ?", (opt["id"], user["id"]))
    else:
        if not m["poll_multi"]:
            db.execute("DELETE FROM poll_votes WHERE message_id = ? AND user_id = ?", (msg_id, user["id"]))
        db.execute("INSERT INTO poll_votes (option_id, message_id, user_id) VALUES (?, ?, ?)", (opt["id"], msg_id, user["id"]))
    db.commit()
    from flask import get_template_attribute
    box = get_template_attribute("chat/_msg.html", "poll_box")
    p = _polls([msg_id], user["id"]).get(msg_id)
    return _json(html=str(box(dict(m), p)), sig=p["sig"] if p else "", voted=not had)


@bp.route("/<int:conv_id>/atualizar")
@login_required
def poll(conv_id):
    """Novas mensagens, vistos (✓/✓✓) e reações; chamado de poucos em poucos segundos com a conversa aberta."""
    user = current_user()
    conv, me = _conv_or_404(conv_id, user)
    touch_presence(user["id"])
    after = request.args.get("depois", 0, type=int)
    before = request.args.get("antes", 0, type=int)
    if before:
        msgs = _messages(conv_id, before=before)
        others = _others(conv_id, user["id"])
        return _json(html=_render_msgs(msgs, user, others, conv), first_id=msgs[0]["id"] if msgs else 0,
                     has_older=len(msgs) >= PAGE)
    msgs = _messages(conv_id, after=after)
    if me["accepted"] and request.args.get("visivel") == "1":
        _mark_read(conv_id, user["id"])
    others = _others(conv_id, user["id"])
    db = get_db()
    # vistos e reações das últimas mensagens já mostradas
    recent = [r[0] for r in db.execute(
        "SELECT id FROM messages WHERE conversation_id = ? AND id <= ? ORDER BY id DESC LIMIT 60", (conv_id, after))]
    mine = [r[0] for r in db.execute(
        "SELECT id FROM messages WHERE conversation_id = ? AND sender_id = ? AND id <= ? ORDER BY id DESC LIMIT 60",
        (conv_id, user["id"], after))]
    from flask import get_template_attribute
    chips = get_template_attribute("chat/_msg.html", "reactions")
    reacts = _reactions(recent, user["id"])
    deleted = [r[0] for r in db.execute(
        f"SELECT id FROM messages WHERE deleted = 1 AND id IN ({','.join('?' * len(recent)) or 'NULL'})", recent)]
    poll_rows = [dict(r) for r in db.execute(
        f"SELECT * FROM messages WHERE kind = 'poll' AND deleted = 0 AND id IN ({','.join('?' * len(recent)) or 'NULL'})",
        recent)]
    box = get_template_attribute("chat/_msg.html", "poll_box")
    pdata = _polls([r["id"] for r in poll_rows], user["id"])
    polls = {str(r["id"]): {"sig": pdata[r["id"]]["sig"], "html": str(box(r, pdata[r["id"]]))}
             for r in poll_rows if r["id"] in pdata}
    peer = others[0] if conv["kind"] == "direct" and others else None
    return _json(
        html=_render_msgs(msgs, user, others, conv) if msgs else "", last_id=msgs[-1]["id"] if msgs else after,
        ticks={str(i): _tick(i, others) for i in mine},
        reacts={str(i): str(chips(reacts.get(i, []), i)) for i in recent},
        deleted=deleted, polls=polls, listened={str(k): v for k, v in _listened(recent, user, others).items()}, online=bool(peer) and is_online(peer["last_seen_at"]),
        typing=_typing(conv_id, user["id"]),
        seen=_seen_label(peer["last_seen_at"]) if peer else "")


def _seen_label(last_seen):
    if is_online(last_seen):
        return "online"
    if not last_seen:
        return ""
    try:
        d = datetime.fromisoformat(str(last_seen).replace(" ", "T")[:19]) + timedelta(hours=1)  # hora de Angola
    except ValueError:
        return ""
    today = (datetime.utcnow() + timedelta(hours=1)).date()
    if d.date() == today:
        return f"visto por último hoje às {d:%H:%M}"
    if d.date() == today - timedelta(days=1):
        return f"visto por último ontem às {d:%H:%M}"
    return f"visto por último a {d:%d/%m} às {d:%H:%M}"


@bp.route("/mensagem/<int:msg_id>/reagir", methods=["POST"])
@login_required
def react(msg_id):
    verify_csrf()
    user = current_user()
    db = get_db()
    m = db.execute("SELECT * FROM messages WHERE id = ? AND deleted = 0 AND kind IN ('text', 'post', 'poll')", (msg_id,)).fetchone()
    if not m or not _member(m["conversation_id"], user["id"]):
        abort(404)
    if db.execute("SELECT 1 FROM users WHERE id = ? AND official = 1", (m["sender_id"] or 0,)).fetchone():
        return _json(error="A conta oficial não recebe respostas nem reações."), 403
    emoji = request.form.get("emoji", "")
    if emoji not in REACTIONS:
        abort(400)
    cur = db.execute("SELECT emoji FROM message_reactions WHERE message_id = ? AND user_id = ?", (msg_id, user["id"])).fetchone()
    if cur and cur["emoji"] == emoji:
        db.execute("DELETE FROM message_reactions WHERE message_id = ? AND user_id = ?", (msg_id, user["id"]))
        added = False
    else:
        db.execute("INSERT OR REPLACE INTO message_reactions (message_id, user_id, emoji) VALUES (?, ?, ?)",
                   (msg_id, user["id"], emoji))
        added = True
    db.commit()
    from flask import get_template_attribute
    chips = get_template_attribute("chat/_msg.html", "reactions")
    return _json(html=str(chips(_reactions([msg_id], user["id"]).get(msg_id, []), msg_id)), added=added, emoji=emoji)


@bp.route("/mensagem/<int:msg_id>/ouvido", methods=["POST"])
@login_required
def listened(msg_id):
    """A mensagem de voz começou a tocar: fica marcada como ouvida por esta pessoa."""
    verify_csrf()
    user = current_user()
    db = get_db()
    m = db.execute("SELECT conversation_id, sender_id FROM messages WHERE id = ? AND deleted = 0 AND file_kind = 'audio'",
                   (msg_id,)).fetchone()
    if not m or not _member(m["conversation_id"], user["id"]):
        abort(404)
    if m["sender_id"] != user["id"]:  # ouvir o próprio áudio não conta
        db.execute("INSERT OR IGNORE INTO audio_listens (message_id, user_id) VALUES (?, ?)", (msg_id, user["id"]))
        db.commit()
    return _json(ok=True)


@bp.route("/mensagem/<int:msg_id>/apagar", methods=["POST"])
@login_required
def delete_message(msg_id):
    """Apagar para todos (só quem enviou)."""
    verify_csrf()
    user = current_user()
    db = get_db()
    m = db.execute("SELECT * FROM messages WHERE id = ?", (msg_id,)).fetchone()
    if not m or m["sender_id"] != user["id"]:
        abort(404)
    delete_upload(m["file_stored"])
    db.execute("UPDATE messages SET deleted = 1, body = '', file_stored = NULL, file_original = NULL, file_kind = NULL, "
               "project_id = NULL, audio_secs = NULL, audio_wave = NULL WHERE id = ?", (msg_id,))
    db.execute("DELETE FROM message_reactions WHERE message_id = ?", (msg_id,))
    db.execute("DELETE FROM audio_listens WHERE message_id = ?", (msg_id,))
    db.execute("DELETE FROM poll_votes WHERE message_id = ?", (msg_id,))
    db.execute("DELETE FROM poll_options WHERE message_id = ?", (msg_id,))
    db.commit()
    return _json(ok=True)


@bp.route("/<int:conv_id>/aceitar", methods=["POST"])
@login_required
def accept(conv_id):
    verify_csrf()
    user = current_user()
    _conv_or_404(conv_id, user)
    get_db().execute("UPDATE conversation_members SET accepted = 1 WHERE conversation_id = ? AND user_id = ?",
                     (conv_id, user["id"]))
    get_db().commit()
    _mark_read(conv_id, user["id"])
    return redirect(url_for("chat.room", conv_id=conv_id))


@bp.route("/<int:conv_id>/recusar", methods=["POST"])
@login_required
def decline(conv_id):
    """Recusar um pedido de mensagem: a conversa desaparece."""
    verify_csrf()
    user = current_user()
    conv, me = _conv_or_404(conv_id, user)
    if conv["kind"] != "direct" or me["accepted"]:
        abort(400)
    db = get_db()
    for r in db.execute("SELECT file_stored FROM messages WHERE conversation_id = ? AND file_stored IS NOT NULL", (conv_id,)):
        delete_upload(r[0])
    db.execute("DELETE FROM conversations WHERE id = ?", (conv_id,))
    db.commit()
    flash("Pedido de mensagem recusado.", "info")
    return redirect(url_for("chat.index", ver="pedidos"))


@bp.route("/<int:conv_id>/membros", methods=["POST"])
@login_required
def members(conv_id):
    """Grupos: adicionar ou tirar pessoas, mudar o nome, sair."""
    verify_csrf()
    user = current_user()
    conv, me = _conv_or_404(conv_id, user)
    if conv["kind"] != "group":
        abort(400)
    db = get_db()
    action = request.form.get("action")
    if action == "leave":
        db.execute("DELETE FROM conversation_members WHERE conversation_id = ? AND user_id = ?", (conv_id, user["id"]))
        left = db.execute("SELECT user_id, role FROM conversation_members WHERE conversation_id = ?", (conv_id,)).fetchall()
        if not left:
            db.execute("DELETE FROM conversations WHERE id = ?", (conv_id,))
        else:
            if me["role"] == "admin" and not any(r["role"] == "admin" for r in left):
                db.execute("UPDATE conversation_members SET role = 'admin' WHERE conversation_id = ? AND user_id = ?",
                           (conv_id, left[0]["user_id"]))
            _system(conv_id, f"{user['full_name']} saiu do grupo")
        db.commit()
        flash("Saíste do grupo.", "info")
        return redirect(url_for("chat.index"))
    if action == "rename":
        if not can_edit_info(conv, me):
            abort(403)
        title = clean(request.form.get("title"), 60)
        if len(title) >= 2 and title != conv["title"]:
            db.execute("UPDATE conversations SET title = ? WHERE id = ?", (title, conv_id))
            _system(conv_id, f"{user['full_name']} mudou o nome do grupo para «{title}»")
            db.commit()
            flash("Nome do grupo atualizado.", "success")
        return redirect(url_for("chat.info", conv_id=conv_id))
    if me["role"] != "admin":
        abort(403)
    if action == "add":
        allowed = {p["id"] for p in _connections(user["id"])}
        names = []
        for v in request.form.getlist("members"):
            if v.isdigit() and int(v) in allowed:
                other = db.execute("SELECT * FROM users WHERE id = ?", (int(v),)).fetchone()
                if can_message(user, other)[0]:
                    cur = db.execute("INSERT OR IGNORE INTO conversation_members (conversation_id, user_id) VALUES (?, ?)",
                                     (conv_id, other["id"]))
                    if cur.rowcount:
                        names.append(other["full_name"])
        if names:
            _system(conv_id, f"{user['full_name']} adicionou {', '.join(names)}")
    elif action == "remove":
        uid = request.form.get("user_id", type=int)
        target = db.execute("SELECT full_name FROM users WHERE id = ?", (uid,)).fetchone()
        if target and uid != user["id"]:
            db.execute("DELETE FROM conversation_members WHERE conversation_id = ? AND user_id = ?", (conv_id, uid))
            _system(conv_id, f"{user['full_name']} removeu {target['full_name']}")
    elif action == "admin":
        uid = request.form.get("user_id", type=int)
        db.execute("UPDATE conversation_members SET role = 'admin' WHERE conversation_id = ? AND user_id = ?", (conv_id, uid))
    elif action == "settings":
        send = 1 if request.form.get("send") == "admins" else 0
        edit = 1 if request.form.get("edit") == "admins" else 0
        if send != conv["send_admins"]:
            _system(conv_id, f"{user['full_name']} mudou as definições: só os administradores podem enviar mensagens"
                    if send else f"{user['full_name']} mudou as definições: todos podem enviar mensagens")
        if edit != conv["edit_admins"]:
            _system(conv_id, f"{user['full_name']} mudou as definições: só os administradores mudam o nome e a foto"
                    if edit else f"{user['full_name']} mudou as definições: todos podem mudar o nome e a foto")
        db.execute("UPDATE conversations SET send_admins = ?, edit_admins = ? WHERE id = ?", (send, edit, conv_id))
        if send != conv["send_admins"] or edit != conv["edit_admins"]:
            flash("Definições do grupo guardadas.", "success")
    else:
        abort(400)
    db.commit()
    return redirect(url_for("chat.info", conv_id=conv_id))


@bp.route("/<int:conv_id>/foto", methods=["POST"])
@login_required
def group_photo_set(conv_id):
    """Trocar ou tirar a foto do grupo."""
    verify_csrf()
    user = current_user()
    conv, me = _conv_or_404(conv_id, user)
    if not can_edit_info(conv, me):
        abort(403)
    db = get_db()
    if request.form.get("remove") == "1":
        if conv["photo"]:
            db.execute("UPDATE conversations SET photo = NULL WHERE id = ?", (conv_id,))
            _system(conv_id, f"{user['full_name']} tirou a foto do grupo")
            db.commit()
            delete_upload(conv["photo"])
            flash("Foto do grupo removida.", "success")
        return redirect(url_for("chat.info", conv_id=conv_id))
    f = request.files.get("photo")
    try:
        _, stored = save_upload(f, "image")
    except ValueError as e:
        flash(f"{e} Escolhe uma foto JPG, PNG ou WebP.", "danger")
        return redirect(url_for("chat.info", conv_id=conv_id))
    db.execute("UPDATE conversations SET photo = ? WHERE id = ?", (stored, conv_id))
    _system(conv_id, f"{user['full_name']} mudou a foto do grupo")
    db.commit()
    delete_upload(conv["photo"])
    flash("Foto do grupo atualizada.", "success")
    return redirect(url_for("chat.info", conv_id=conv_id))


@bp.route("/foto/<name>")
@login_required
def group_photo(name):
    """Foto de um grupo: só para quem está nele."""
    from pathlib import Path
    from flask import send_from_directory
    user = current_user()
    c = get_db().execute("SELECT id FROM conversations WHERE photo = ?", (Path(name).name,)).fetchone()
    if not c or not _member(c["id"], user["id"]):
        abort(404)
    resp = send_from_directory(current_app.config["UPLOAD_FOLDER"], Path(name).name, max_age=3600)
    resp.headers["Cache-Control"] = "private, max-age=3600"
    return resp


@bp.route("/<int:conv_id>/a-escrever", methods=["POST"])
@login_required
def typing(conv_id):
    """«A escrever…» / «a gravar áudio…»: o navegador avisa enquanto a pessoa escreve, e quando pára."""
    verify_csrf()
    user = current_user()
    conv, me = _conv_or_404(conv_id, user)
    kind = request.form.get("estado", "")
    db = get_db()
    if kind in ("text", "audio") and me["accepted"] and not _send_problem(conv, me, user, count=False):
        db.execute("UPDATE conversation_members SET typing_at = CURRENT_TIMESTAMP, typing_kind = ? "
                   "WHERE conversation_id = ? AND user_id = ?", (kind, conv_id, user["id"]))
    else:
        db.execute("UPDATE conversation_members SET typing_at = NULL WHERE conversation_id = ? AND user_id = ?",
                   (conv_id, user["id"]))
    db.commit()
    return _json(ok=True)


@bp.route("/estado")
@login_required
def state():
    """Chamado pela app de vez em quando: a pessoa está ativa (✓✓ para quem lhe escreveu), quantas conversas por ler
    e, na lista de conversas, quem está a escrever."""
    user = current_user()
    db, uid = get_db(), user["id"]
    last = db.execute("""SELECT COALESCE(MAX(m.id), 0) FROM messages m JOIN conversation_members cm
                         ON cm.conversation_id = m.conversation_id AND cm.user_id = ?""", (uid,)).fetchone()[0]
    # pergunta-se de 2 em 2 segundos: só se escreve na base de dados quando há mensagens por entregar ou de 10 em 10 s
    if request.args.get("fundo") != "1" and (_stale(user["last_seen_at"]) or db.execute(
            """SELECT 1 FROM conversation_members cm WHERE cm.user_id = ? AND cm.last_delivered_id <
               COALESCE((SELECT MAX(id) FROM messages m WHERE m.conversation_id = cm.conversation_id), 0) LIMIT 1""",
            (uid,)).fetchone()):
        touch_presence(uid)
    out = {"unread": unread_conversations(uid), "last": last, "me": uid}
    from models import new_messages, notifications
    out["bell_msgs"] = new_messages(user)
    if request.args.get("sino") == "1":  # gostos, comentários, seguidores…: mais pesado, pede-se menos vezes
        out["bell_other"] = sum(1 for n in notifications(user) if n["new"])
    since = request.args.get("desde", type=int)
    if since is not None and since < last:
        out["news"] = _news(user, since)
    ids = request.args.get("u", "")
    if ids:
        from presence import online_ids, shares_activity
        out["on"] = online_ids(user, ids.split(",")[:200])
        out["vis"] = shares_activity(user)
    if request.args.get("escrever") == "1":
        rows = get_db().execute(
            f"""SELECT c.id, c.kind, u.full_name, o.typing_kind FROM conversation_members cm
                JOIN conversations c ON c.id = cm.conversation_id
                JOIN conversation_members o ON o.conversation_id = cm.conversation_id AND o.user_id != cm.user_id
                JOIN users u ON u.id = o.user_id
                WHERE cm.user_id = ? AND cm.accepted = 1 AND o.accepted = 1
                  AND o.typing_at >= datetime('now', '-{TYPING_SECONDS} seconds')""", (user["id"],)).fetchall()
        typing = {}
        for r in rows:
            typing.setdefault(str(r["id"]), {"g": r["kind"] == "group", "p": []})["p"].append(
                {"n": (r["full_name"] or "").split()[0] if r["full_name"] else "", "k": r["typing_kind"] or "text"})
        out["typing"] = typing
    return _json(**out)


@bp.route("/ficheiro/<name>")
@login_required
def file(name):
    """Fotos e PDF enviados numa conversa: só para quem está nela."""
    from pathlib import Path
    from flask import send_from_directory
    user = current_user()
    m = get_db().execute("SELECT conversation_id, file_original, file_kind FROM messages WHERE file_stored = ?",
                         (Path(name).name,)).fetchone()
    if not m or not _member(m["conversation_id"], user["id"]):
        abort(404)
    mime = None
    if m["file_kind"] == "audio":
        mime = {"m4a": "audio/mp4", "ogg": "audio/ogg"}.get(Path(name).suffix.lstrip(".").lower(), "audio/webm")
    resp = send_from_directory(current_app.config["UPLOAD_FOLDER"], Path(name).name, max_age=3600, mimetype=mime)
    if m["file_kind"] == "pdf":
        resp.headers["Content-Disposition"] = f'inline; filename="{m["file_original"] or "documento.pdf"}"'
    resp.headers["Cache-Control"] = "private, max-age=3600"
    return resp


@bp.route("/comunicado/<int:ann_id>/avaliar", methods=["POST"])
@login_required
def rate_announcement(ann_id):
    """Avaliação de um comunicado da conta oficial: estrelas (obrigatórias) e um comentário opcional. Só uma vez."""
    verify_csrf()
    user = current_user()
    db = get_db()
    msg = db.execute("""SELECT m.id, m.conversation_id FROM messages m JOIN conversation_members cm
                          ON cm.conversation_id = m.conversation_id AND cm.user_id = ?
                        JOIN announcements a ON a.id = m.announcement_id AND a.survey = 1
                        WHERE m.announcement_id = ? LIMIT 1""", (user["id"], ann_id)).fetchone()
    if not msg:
        abort(404)
    back = url_for("chat.room", conv_id=msg["conversation_id"]) + f"#m{msg['id']}"
    stars = request.form.get("stars", type=int)
    if stars not in (1, 2, 3, 4, 5):
        flash("Escolhe de 1 a 5 estrelas para enviar a tua avaliação.", "warning")
        return redirect(back)
    comment = clean(request.form.get("comment"), 1000).strip() or None
    try:
        db.execute("INSERT INTO announcement_feedback (announcement_id, user_id, stars, comment) VALUES (?, ?, ?, ?)",
                   (ann_id, user["id"], stars, comment))
        db.commit()
    except sqlite3.IntegrityError:
        flash("Já enviaste a tua avaliação deste comunicado.", "info")
        return redirect(back)
    log_action(user["id"], "ANNOUNCEMENT_RATED", f"comunicado {ann_id} · {stars} estrelas")
    flash("Obrigado! A tua avaliação foi enviada à equipa Expo Empodera+.", "success")
    return redirect(back)
