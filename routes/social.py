"""Rede: perfil público de cada pessoa, seguir, seguidores e partilhar publicações com quem se segue."""
from flask import Blueprint, abort, jsonify, redirect, render_template, request, url_for

from db import get_db
from models import follow_counts, following_ids, project_cards
from security import current_user, log_action, role_required, safe_back, verify_csrf
from utils import clean

bp = Blueprint("social", __name__)

SOCIAL_ROLES = ("jovem", "instituicao", "investidor")
MAX_SHARE = 20


def _person_or_404(user_id):
    """Só contas ativas que publicam têm perfil público (a equipa não)."""
    row = get_db().execute(
        "SELECT * FROM users WHERE id = ? AND status = 'ativa' AND role IN ('jovem', 'instituicao', 'investidor')",
        (user_id,)).fetchone()
    if not row:
        abort(404)
    return row


def can_follow(user):
    return bool(user) and user["status"] == "ativa" and user["role"] in SOCIAL_ROLES


@bp.route("/pessoa/<int:user_id>")
def person(user_id):
    me = current_user()
    if me and me["id"] == user_id:
        return redirect(url_for("dashboard.index"))
    person = _person_or_404(user_id)
    posts = project_cards("p.status = 'aprovado' AND p.author_id = ?", (user_id,))
    from presence import activity_label
    return render_template("social/person.html", person=person, posts=posts, counts=follow_counts(user_id),
                           activity=activity_label(me, person),
                           follows_me=bool(me) and bool(get_db().execute(
                               "SELECT 1 FROM follows WHERE follower_id = ? AND followed_id = ?",
                               (user_id, me["id"])).fetchone()))


@bp.route("/pessoa/<int:user_id>/<any(seguidores, 'a-seguir'):kind>")
def people(user_id, kind):
    me = current_user()
    person = get_db().execute("SELECT id, full_name, role, status FROM users WHERE id = ?", (user_id,)).fetchone()
    if not person or person["role"] == "admin" or (person["status"] != "ativa" and not (me and me["id"] == user_id)):
        abort(404)
    if kind == "seguidores":
        sql = """SELECT u.id, u.full_name, u.avatar, u.role, u.province FROM follows f JOIN users u ON u.id = f.follower_id
                 WHERE f.followed_id = ? AND u.status = 'ativa' ORDER BY f.created_at DESC"""
    else:
        sql = """SELECT u.id, u.full_name, u.avatar, u.role, u.province FROM follows f JOIN users u ON u.id = f.followed_id
                 WHERE f.follower_id = ? AND u.status = 'ativa' ORDER BY f.created_at DESC"""
    rows = get_db().execute(sql, (user_id,)).fetchall()
    return render_template("social/people.html", person=person, kind=kind, rows=rows,
                           own=bool(me) and me["id"] == user_id)


@bp.route("/pessoa/<int:user_id>/seguir", methods=["POST"])
@role_required(*SOCIAL_ROLES)
def follow(user_id):
    verify_csrf()
    me = current_user()
    if me["id"] == user_id:
        abort(400)
    _person_or_404(user_id)
    db = get_db()
    on = db.execute("SELECT 1 FROM follows WHERE follower_id = ? AND followed_id = ?", (me["id"], user_id)).fetchone()
    if on:
        db.execute("DELETE FROM follows WHERE follower_id = ? AND followed_id = ?", (me["id"], user_id))
    else:
        db.execute("INSERT OR IGNORE INTO follows (follower_id, followed_id) VALUES (?, ?)", (me["id"], user_id))
    db.commit()
    log_action(me["id"], "UNFOLLOW" if on else "FOLLOW", f"Utilizador {user_id}")
    if request.headers.get("X-Requested-With") == "fetch":
        return jsonify(following=not on, followers=follow_counts(user_id)["followers"])
    return redirect(safe_back(request.form.get("next"), url_for("social.person", user_id=user_id)))


@bp.route("/projetos/<int:project_id>/partilhar")
@role_required(*SOCIAL_ROLES)
def share_sheet(project_id):
    """Com quem partilhar: conversas recentes (pessoas e grupos) e depois quem eu sigo."""
    from routes.chat import recent_conversations
    me = current_user()
    if not get_db().execute("SELECT 1 FROM projects WHERE id = ? AND status = 'aprovado'", (project_id,)).fetchone():
        abort(404)
    recent = recent_conversations(me["id"])
    in_recent = {c["peer"]["id"] for c in recent if c["peer"]}
    people = [r for r in get_db().execute(
        """SELECT u.id, u.full_name, u.avatar, u.role, u.province FROM follows f JOIN users u ON u.id = f.followed_id
           WHERE f.follower_id = ? AND u.status = 'ativa' ORDER BY u.full_name""", (me["id"],)).fetchall()
        if r["id"] not in in_recent]
    return jsonify(html=render_template("social/_share_list.html", recent=recent, rows=people),
                   count=len(recent) + len(people), post_url=url_for("social.share", project_id=project_id))


@bp.route("/projetos/<int:project_id>/partilhar", methods=["POST"])
@role_required(*SOCIAL_ROLES)
def share(project_id):
    """Envia a publicação para as conversas escolhidas (aparece como um cartão, como no Instagram)."""
    from routes.chat import direct_conversation, post_message
    verify_csrf()
    me = current_user()
    db = get_db()
    if not db.execute("SELECT 1 FROM projects WHERE id = ? AND status = 'aprovado'", (project_id,)).fetchone():
        abort(404)
    note = clean(request.form.get("note"), 500)
    convs, skipped = [], []
    for raw in request.form.getlist("to")[:MAX_SHARE]:
        kind, _, num = raw.partition(":")
        if not num.isdigit():
            continue
        if kind == "c":  # conversa onde já estou (pessoa ou grupo)
            if db.execute("SELECT 1 FROM conversation_members WHERE conversation_id = ? AND user_id = ?",
                          (int(num), me["id"])).fetchone():
                convs.append(int(num))
        elif kind == "u" and int(num) in following_ids(me["id"]):  # alguém que eu sigo
            other = db.execute("SELECT * FROM users WHERE id = ?", (int(num),)).fetchone()
            cid, why = direct_conversation(me, other) if other else (None, "")
            if cid:
                convs.append(cid)
            else:
                skipped.append(other["full_name"] if other else "")
    convs = list(dict.fromkeys(convs))
    if not convs:
        msg = f"Não foi possível enviar a {skipped[0]}." if skipped else "Escolhe pelo menos uma conversa ou pessoa."
        return jsonify(error=msg), 400
    for cid in convs:
        post_message(cid, me, "", project_id=project_id, kind="post")
        if note:
            post_message(cid, me, note)
    db.commit()
    log_action(me["id"], "PROJECT_SHARE", f"Projeto {project_id} em {len(convs)} conversa(s)")
    return jsonify(sent=len(convs), skipped=skipped,
                   chat_url=url_for("chat.room", conv_id=convs[0]) if len(convs) == 1 else url_for("chat.index"))
