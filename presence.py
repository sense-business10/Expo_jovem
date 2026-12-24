"""Quem está ativo agora: a bolinha verde nas fotos, «Ativo agora» no perfil e a fila «Ativos agora» nas Conversas.

A presença é marcada pela app (routes/chat.touch_presence) enquanto a pessoa a tem aberta.
Cada pessoa pode esconder o seu estado nas Definições; quem o esconde também deixa de ver o dos outros,
como no Instagram e no WhatsApp."""
from datetime import datetime, timedelta

from db import get_db

ONLINE_SECONDS = 45   # o mesmo intervalo das conversas
MAX_IDS = 150         # fotos de uma página que a app pergunta de cada vez


def _when(value):
    try:
        return datetime.fromisoformat(str(value).replace(" ", "T")[:19])
    except (TypeError, ValueError):
        return None


def shares_activity(user):
    """A pessoa mostra o seu estado (e, por isso, vê o dos outros)."""
    if not user:
        return False
    try:
        return bool(user["show_active"])
    except (KeyError, IndexError):
        return True


def activity_label(viewer, person):
    """«Ativo agora», «Ativa há 5 min», «Ativo há 3 h»; vazio quando não se deve mostrar."""
    if not viewer or not person or viewer["id"] == person["id"]:
        return ""
    if not (shares_activity(viewer) and shares_activity(person)):
        return ""
    seen = _when(person["last_seen_at"])
    if not seen:
        return ""
    secs = (datetime.utcnow() - seen).total_seconds()
    if secs <= ONLINE_SECONDS:
        return "Ativo agora"
    if secs < 3600:
        return f"Ativo há {max(1, int(secs // 60))} min"
    if secs < 86400:
        return f"Ativo há {int(secs // 3600)} h"
    return ""


def online_ids(viewer, ids):
    """Das pessoas pedidas, as que estão ativas agora e mostram o seu estado."""
    if not viewer or not shares_activity(viewer):
        return []
    clean = []
    for x in ids:
        if isinstance(x, int) or (isinstance(x, str) and x.isdigit()):
            n = int(x)
            if n != viewer["id"] and n not in clean:
                clean.append(n)
        if len(clean) >= MAX_IDS:
            break
    if not clean:
        return []
    rows = get_db().execute(
        f"""SELECT id FROM users WHERE id IN ({','.join('?' * len(clean))}) AND status = 'ativa' AND role != 'admin'
              AND COALESCE(show_active, 1) = 1 AND last_seen_at >= datetime('now', '-{ONLINE_SECONDS} seconds')""",
        clean).fetchall()
    return [r[0] for r in rows]


def active_now(viewer, limit=24):
    """Para a fila «Ativos agora»: primeiro quem segues e com quem falas, depois as outras pessoas."""
    if not viewer or not shares_activity(viewer):
        return []
    uid = viewer["id"]
    return get_db().execute(
        f"""SELECT u.id, u.full_name, u.avatar, u.area, u.role, u.province, u.municipality, u.badge AS verified FROM users u
            WHERE u.id != ? AND u.status = 'ativa' AND u.role != 'admin' AND COALESCE(u.show_active, 1) = 1
              AND u.last_seen_at >= datetime('now', '-{ONLINE_SECONDS} seconds')
            ORDER BY (u.id IN (SELECT o.user_id FROM conversation_members o JOIN conversation_members m
                                 ON m.conversation_id = o.conversation_id AND m.user_id = ?)) DESC,
                     (u.id IN (SELECT followed_id FROM follows WHERE follower_id = ?)) DESC,
                     u.last_seen_at DESC
            LIMIT ?""", (uid, uid, uid, limit)).fetchall()
