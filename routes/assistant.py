"""Assistente virtual: um chat de dúvidas sobre a Expo Empodera+, aberto a todos (com ou sem conta)."""
import threading
import time

from flask import Blueprint, abort, current_app, jsonify, render_template, request, send_file, session, url_for

import assistant as engine
import tts
from security import current_user, verify_csrf
from utils import clean

bp = Blueprint("assistant", __name__, url_prefix="/assistente")

# Limite simples por pessoa: 30 perguntas a cada 10 minutos (protege a IA de abusos e de custos)
WINDOW, LIMIT = 600, 30
_hits, _lock = {}, threading.Lock()


def _allowed(key):
    now = time.time()
    with _lock:
        hits = [t for t in _hits.get(key, []) if now - t < WINDOW]
        if len(hits) >= LIMIT:
            _hits[key] = hits
            return False
        hits.append(now)
        _hits[key] = hits
        if len(_hits) > 5000:  # não deixa a memória crescer sem fim
            for k in list(_hits)[:1000]:
                _hits.pop(k, None)
    return True


def _ctx():
    user = current_user()
    if not user:
        kind = "anon"
    elif user["role"] == "jovem":
        kind = "jovem"
    elif user["role"] == "instituicao":
        kind = "inst"
    elif user["role"] == "investidor":
        kind = "org"
    else:
        kind = "anon"
    return {"kind": kind, "status": user["status"] if user else None,
            "first_name": (user["full_name"] or "").split()[0] if user and user["full_name"] else None,
            "team_email": current_app.config.get("MAIL_FROM")}


def _profile_card(user_id, role, name_has):
    """Cartão de perfil para aparecer na conversa (só se a conta existir e tiver o nome esperado)."""
    from db import get_db
    row = get_db().execute("SELECT id, full_name, avatar, area, province, municipality, badge FROM users "
                           "WHERE id = ? AND status = 'ativa'", (user_id,)).fetchone()
    if not row or name_has.lower() not in (row["full_name"] or "").lower():
        return None
    return {"name": row["full_name"], "href": url_for("social.person", user_id=row["id"]),
            "avatar": url_for("projects.avatar", name=row["avatar"]) if row["avatar"] else "",
            "initials": "".join(w[0] for w in (row["full_name"] or "?").split()[:2]).upper(),
            "role": role,
            "sub": " · ".join(x for x in (row["area"], row["municipality"] or row["province"]) if x),
            "verified": bool(row["badge"])}


def _creator_cards(question):
    """Quem teve a ideia (Osvaldo) e quem desenvolveu (Geraldo Sense), conforme a pergunta."""
    from constants import DEVELOPER_ID, IDEA_AUTHOR_ID
    idea, dev = engine.about_idea(question), engine.about_developer(question)
    cards = []
    if idea or dev:  # a resposta sobre quem criou a app fala sempre da ideia do Osvaldo
        cards.append(_profile_card(IDEA_AUTHOR_ID, "Teve a ideia inicial da app", "osvaldo"))
    if dev or idea:
        cards.append(_profile_card(DEVELOPER_ID, "Programador: desenvolveu a app", "geraldo"))
    return [c for c in cards if c]


def info():
    """O que o chat precisa para se desenhar (página e botão flutuante)."""
    ctx = _ctx()
    return {"starters": engine.starters(ctx["kind"]), "first_name": ctx["first_name"],
            "ai": bool(engine.ai_provider(current_app.config))}


# Páginas onde o botão flutuante não aparece (têm a sua própria barra em baixo, ou são o próprio assistente)
NO_WIDGET = {"assistant.index", "chat.room", "chat.new_group", "projects.create", "projects.edit", "restore.restore",
             "auth.verify_email", "auth.reset_code", "auth.reset_password"}


def widget_allowed():
    ep = request.endpoint or ""
    user = current_user()
    return ep not in NO_WIDGET and not ep.startswith("admin.") and not (user and user["role"] == "admin")


@bp.route("/")
def index():
    preset = request.args.get("p", "")
    first = engine.BY_ID[preset]["q"] if preset in engine.BY_ID else clean(request.args.get("q"), 300)
    return render_template("assistant.html", first_q=first)


@bp.route("/perguntar", methods=["POST"])
def ask():
    verify_csrf()
    question = clean(request.form.get("q"), 500).strip()
    if not question:
        return jsonify(error="Escreve a tua pergunta."), 400
    user = current_user()
    key = f"u{user['id']}" if user else f"ip{request.headers.get('X-Forwarded-For', request.remote_addr or '').split(',')[0].strip()}"
    if not _allowed(key):
        return jsonify(error="Fizeste muitas perguntas seguidas. Espera uns minutos e tenta de novo."), 429
    history = []
    try:
        import json
        raw = json.loads(request.form.get("history") or "[]")
        if isinstance(raw, list):
            history = [{"role": h.get("role"), "text": clean(str(h.get("text", "")), 1200)} for h in raw[-6:] if isinstance(h, dict)]
    except ValueError:
        history = []
    voice = request.form.get("voice") == "1"
    res = engine.answer(question, history, url_for, current_app.config, _ctx(), voice=voice)
    if not res.get("illicit"):
        cards = _creator_cards(question)
        if cards:
            res["profiles"] = cards
    token = tts.prepare(res.get("speech"))
    if token:
        res["audio"] = url_for("assistant.voice", token=token)
        tts.warm(token, current_app.logger)
    return jsonify(res)


@bp.route("/voz/<token>.mp3")
def voice(token):
    """A resposta do assistente lida em voz alta (só para textos que o próprio assistente escreveu)."""
    if not tts.TOKEN.match(token):
        abort(404)
    path = tts.synth(token, current_app.logger)
    if not path:
        abort(404)
    resp = send_file(path, mimetype="audio/mpeg", conditional=True, max_age=86400)
    resp.headers["Cache-Control"] = "private, max-age=86400"
    return resp
