"""Assistente virtual: um chat de dúvidas sobre a Expo Empodera+, aberto a todos (com ou sem conta)."""
import threading
import time

from flask import Blueprint, current_app, jsonify, render_template, request, session, url_for

import assistant as engine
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
    elif user["role"] in ("investidor", "instituicao"):
        kind = "org"
    else:
        kind = "anon"
    return {"kind": kind, "status": user["status"] if user else None,
            "first_name": (user["full_name"] or "").split()[0] if user and user["full_name"] else None,
            "team_email": current_app.config.get("MAIL_FROM")}


@bp.route("/")
def index():
    ctx = _ctx()
    preset = request.args.get("p", "")
    first = engine.BY_ID[preset]["q"] if preset in engine.BY_ID else clean(request.args.get("q"), 300)
    return render_template("assistant.html", starters=engine.starters(ctx["kind"]), first_q=first,
                           first_name=ctx["first_name"], ai=bool(current_app.config.get("ANTHROPIC_API_KEY")))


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
    res = engine.answer(question, history, url_for, current_app.config, _ctx())
    return jsonify(res)
