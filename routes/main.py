"""Páginas públicas: início, evento, termos, privacidade."""
from datetime import datetime, timedelta, timezone
from flask import Blueprint, current_app, flash, redirect, render_template, request, send_from_directory, session, url_for

from constants import EXPOS
from db import get_db, get_setting
from models import platform_stats, project_cards
from security import current_user

bp = Blueprint("main", __name__)


@bp.route("/")
def home():
    """Início = o feed: tudo o que foi publicado, com pesquisa e filtro por expo."""
    if not current_user() and not session.get("explorar") and request.args.get("explorar") is None:
        return redirect(url_for("auth.login"))
    if request.args.get("explorar") is not None:
        session["explorar"] = True
    db = get_db()
    user = current_user()
    expo = request.args.get("expo") if request.args.get("expo") in EXPOS else ""
    try:
        page = max(1, int(request.args.get("pagina", 1)))
    except ValueError:
        page = 1
    per = 12
    where, params = "p.status = 'aprovado'", ()
    if expo:
        where, params = where + " AND p.category = ?", (expo,)
    # Publicação aberta a partir de uma conversa: aparece no topo do Início, em destaque
    pinned = None
    pin = request.args.get("p", type=int)
    if pin and page == 1:
        found = project_cards("p.status = 'aprovado' AND p.id = ?", (pin,))
        pinned = found[0] if found else None
        if pinned:
            where, params = where + " AND p.id != ?", (*params, pin)
    # Início: todas as publicações online, primeiro as que têm a ver com a área de quem vê, misturadas com
    # descobertas; a ordem muda a cada visita («semente» nova) e «Ver mais» continua com a mesma semente
    from feed_rank import new_seed, ranked_ids
    seed = request.args.get("s", type=int) if page > 1 else None
    if not seed:
        seed = session.get("feed_seed") if page > 1 else None
    if not seed:
        seed = new_seed()
        session["feed_seed"] = seed
    order, recommended = ranked_ids(user, where, params, seed)
    page_ids = order[(page - 1) * per: page * per]
    has_more = len(order) > page * per
    by_id = {p["id"]: p for p in project_cards(f"p.id IN ({','.join('?' * len(page_ids))})", tuple(page_ids))} if page_ids else {}
    posts = [by_id[i] for i in page_ids if i in by_id]
    for_you = {i: recommended[i] for i in page_ids if i in recommended}
    closing = project_cards(
        "p.status = 'aprovado' AND p.category = 'oportunidades' AND p.deadline >= date('now')", (),
        "p.deadline ASC", limit=3)
    counts = dict(db.execute(
        "SELECT category, COUNT(*) FROM projects WHERE status = 'aprovado' GROUP BY category").fetchall())
    staff = None
    if user and user["role"] == "admin":
        # Início da equipa: o dia de hoje e o que espera decisão
        today = "date(created_at) = date('now')"
        staff = {
            "signups": db.execute(f"SELECT COUNT(*) FROM users WHERE role != 'admin' AND {today}").fetchone()[0],
            "sent": db.execute(f"SELECT COUNT(*) FROM audit_log WHERE action = 'PROJECT_CREATE' AND {today}").fetchone()[0],
            "logins": db.execute(f"SELECT COUNT(DISTINCT user_id) FROM audit_log WHERE action = 'LOGIN_SUCCESS' AND {today}").fetchone()[0],
            "comments": db.execute(f"SELECT COUNT(*) FROM comments WHERE {today}").fetchone()[0],
            "queue": project_cards("p.status = 'em_revisao'", (), "p.updated_at ASC", 3),
        }
        closing = []
    hour = datetime.now(timezone(timedelta(hours=1))).hour  # hora de Angola (WAT)
    greeting = "Bom dia" if 5 <= hour < 12 else ("Boa tarde" if hour < 19 else "Boa noite")
    from presence import active_now
    online = active_now(user, limit=20) if user and page == 1 and not expo else []
    from feed_rank import people_for
    area_people = people_for(user, 12, seed) if user and page == 1 and not expo and user["role"] != "admin" else []
    return render_template("feed.html", posts=posts, has_more=has_more, page=page, expo=expo, pinned=pinned,
                           seed=seed, for_you=for_you, area_people=area_people,
                           pin_missing=bool(pin) and not pinned, online=online,
                           closing=closing, expo_counts=counts, greeting=greeting, staff=staff)


@bp.route("/expos")
def expos():
    """As 7 expos como pavilhões da feira: o conceito, o que está em alta e o caminho até ao Dundo."""
    db = get_db()
    counts = dict(db.execute(
        "SELECT category, COUNT(*) FROM projects WHERE status = 'aprovado' GROUP BY category").fetchall())
    new_week = dict(db.execute(
        """SELECT category, COUNT(*) FROM projects WHERE status = 'aprovado'
           AND COALESCE(approved_at, created_at) >= datetime('now', '-7 day') GROUP BY category""").fetchall())
    trending = []
    start = datetime.fromisoformat(current_app.config["EVENT_START"]).date()
    days_to_fair = max(0, (start - datetime.now(timezone(timedelta(hours=1))).date()).days)
    return render_template("expos.html", expo_counts=counts, new_week=new_week, trending=trending, days_to_fair=days_to_fair,
                           voting_open=get_setting("voting_open") == "1", total=sum(counts.values()))


@bp.route("/ajuda")
def help():
    return render_template("help.html")


@bp.route("/favicon.ico")
def favicon():
    return send_from_directory(current_app.static_folder, "favicon.ico", max_age=86400)


@bp.route("/apple-touch-icon.png")
@bp.route("/apple-touch-icon-precomposed.png")
def touch_icon():
    return send_from_directory(current_app.static_folder + "/img", "apple-touch-icon.png", max_age=86400)


@bp.route("/bem-vindo")
def welcome():
    if current_user():
        return redirect(url_for("dashboard.index"))
    session["welcomed"] = True
    return render_template("welcome.html")


@bp.route("/entrar-com/<provider>")
def social_login(provider):
    """Apple e Google ainda não estão ligados: precisam de contas de programador."""
    nome = {"google": "Google", "apple": "Apple"}.get(provider)
    if not nome:
        return redirect(url_for("main.welcome"))
    flash(f"O acesso com {nome} vai estar disponível em breve. Por agora, cria a conta com o teu email.", "info")
    return redirect(url_for("auth.register"))


@bp.route("/preferencias", methods=["POST"])
def preferences():
    """Tema (claro/escuro/automático) e idioma, guardados neste dispositivo."""
    from flask import make_response
    from security import safe_back, verify_csrf
    verify_csrf()
    resp = make_response(redirect(safe_back(request.form.get("next"), url_for("dashboard.settings"))))
    year = 365 * 24 * 3600
    secure = bool(current_app.config.get("SESSION_COOKIE_SECURE"))
    theme = request.form.get("tema")
    if theme in ("claro", "escuro", "auto"):
        resp.set_cookie("ej_tema", theme, max_age=year, samesite="Lax", secure=secure, httponly=True)
    lang = request.form.get("idioma")
    if lang in ("pt", "en"):
        resp.set_cookie("ej_lang", lang, max_age=year, samesite="Lax", secure=secure, httponly=True)
    return resp


@bp.route("/evento")
def event():
    return render_template("event.html")


@bp.route("/termos")
def terms():
    return render_template("legal.html", page="termos")


@bp.route("/privacidade")
def privacy():
    return render_template("legal.html", page="privacidade")
