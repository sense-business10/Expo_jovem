import os
"""Expo Empodera+ — plataforma de partilha de ideias e projetos de jovens.

Arrancar em desenvolvimento:
    flask --app app init-db
    flask --app app seed-demo        (opcional: dados de exemplo)
    flask --app app run --debug
"""
import re
from datetime import date, datetime, timedelta
from pathlib import Path

from flask import url_for, Flask, g, render_template, request
from markupsafe import Markup, escape

import db
from config import Config
from constants import (CATEGORIES, EXPO_NAMES, EXPOS, INSTITUTION_TYPES, LOOKING_FOR, OCCUPATIONS, OPPORTUNITY, PHASE_LABELS, PHASES, SUBTYPES,
                       PROVINCES, ROLE_LABELS, STATUS_LABELS)
from security import current_user, get_csrf_token, security_headers


def create_app(config_class=Config):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(config_class)
    Path(app.config["UPLOAD_FOLDER"]).mkdir(parents=True, exist_ok=True)
    Path(app.config["DATABASE"]).parent.mkdir(parents=True, exist_ok=True)

    db.init_app(app)
    import i18n
    i18n.init_app(app)
    if app.config.get("BEHIND_PROXY"):
        from werkzeug.middleware.proxy_fix import ProxyFix
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
    with app.app_context():
        db.init_db()
        # comunicados automáticos da conta do sistema (só no servidor publicado; cada um sai uma única vez)
        if os.getenv("AUTO_ANNOUNCE", "1" if app.config.get("ON_RAILWAY") or any(k.startswith("RAILWAY_") for k in os.environ) else "0") == "1":
            try:
                from announcements import apply_verified, send_scheduled
                apply_verified(app.logger)
                send_scheduled(app.logger)
            except Exception as exc:  # noqa: BLE001 - nunca impede a app de arrancar
                app.logger.error("Comunicados automáticos: %s", exc)
        try:  # temas dos perfis (rápido, pelas palavras) e, em segundo plano, a IA a ler perfis e publicações
            import topics
            topics.refresh_all(db.get_db())
            from topics_ai import backfill_later
            backfill_later(app)
        except Exception as exc:  # noqa: BLE001
            app.logger.error("Temas por IA: %s", exc)
        if app.config.get("DEMO_MODE"):
            db.seed_demo()  # versão de demonstração (Vercel): há sempre contas e publicações para ver

    from routes.admin import bp as admin_bp
    from routes.auth import bp as auth_bp
    from routes.dashboard import bp as dashboard_bp
    from routes.main import bp as main_bp
    from routes.oauth import bp as oauth_bp
    from routes.projects import bp as projects_bp
    from routes.social import bp as social_bp
    from routes.chat import bp as chat_bp
    from routes.restore import bp as restore_bp
    from routes.directory import bp as directory_bp
    from routes.search import bp as search_bp
    from routes.assistant import bp as assistant_bp

    for bp in (main_bp, auth_bp, projects_bp, dashboard_bp, admin_bp, oauth_bp, social_bp, chat_bp, restore_bp,
               directory_bp, search_bp, assistant_bp):
        app.register_blueprint(bp)

    @app.url_defaults
    def static_version(endpoint, values):
        # ?v=<data do ficheiro>: o navegador carrega logo o CSS/JS novo depois de cada mudança
        if endpoint == "static" and "filename" in values and "v" not in values:
            try:
                values["v"] = int(os.stat(os.path.join(app.static_folder, values["filename"])).st_mtime)
            except OSError:
                pass

    app.after_request(security_headers)

    # Quem criou conta em 3 passos completa o perfil (nome e idade) antes de usar a app
    profile_open = {"auth.complete_profile", "auth.logout", "auth.login", "main.terms", "main.privacy", "static",
                    "projects.avatar", "auth.verify_email", "auth.confirm_email", "directory.municipalities"}

    @app.before_request
    def _profile_gate():
        from flask import jsonify, redirect, request, url_for
        from security import current_user
        ep = request.endpoint or ""
        if ep in profile_open or ep.startswith("static"):
            return None
        u = current_user()
        if u and not u["profile_done"]:
            if request.headers.get("X-Requested-With") == "fetch":
                return jsonify(error="Completa o teu perfil primeiro."), 403
            return redirect(url_for("auth.complete_profile"))
        if u and u["status"] == "ativa" and u["role"] != "admin":
            # comunicados da conta oficial que esta conta ainda não recebeu (contas criadas depois do envio)
            from flask import session
            from db import get_db
            last = get_db().execute("SELECT COALESCE(MAX(id), 0) FROM announcements WHERE for_new = 1").fetchone()[0]
            if last and session.get("ann_for_new") != last:
                try:
                    from announcements import deliver_pending
                    deliver_pending(u)
                    session["ann_for_new"] = last
                except Exception as exc:  # noqa: BLE001 - nunca impede a página de abrir
                    app.logger.error("Comunicados para contas novas: %s", exc)
        return None
    register_template_helpers(app)
    register_error_pages(app)
    return app


def register_template_helpers(app):
    # Globais: disponíveis também dentro de macros importadas
    app.jinja_env.globals.update(
        csrf_token=get_csrf_token, CATEGORIES=CATEGORIES, PHASES=PHASES, PROVINCES=PROVINCES,
        LOOKING_FOR=LOOKING_FOR, OCCUPATIONS=OCCUPATIONS, INSTITUTION_TYPES=INSTITUTION_TYPES,
        ROLE_LABELS=ROLE_LABELS, STATUS_LABELS=STATUS_LABELS, EXPOS=EXPOS, EXPO_NAMES=EXPO_NAMES,
        SUBTYPES=SUBTYPES, PHASE_LABELS=PHASE_LABELS, OPPORTUNITY=OPPORTUNITY,
    )

    @app.context_processor
    def inject():
        return {
            "csrf_token": get_csrf_token,
            "current_user": current_user(),
            "ui_theme": request.cookies.get("ej_tema") if request.cookies.get("ej_tema") in ("escuro", "auto") else "claro",
            "ui_lang": "en" if request.cookies.get("ej_lang") == "en" else "pt",
            "CATEGORIES": CATEGORIES,
            "PHASES": PHASES,
            "PROVINCES": PROVINCES,
            "LOOKING_FOR": LOOKING_FOR,
            "OCCUPATIONS": OCCUPATIONS,
            "INSTITUTION_TYPES": INSTITUTION_TYPES,
            "ROLE_LABELS": ROLE_LABELS,
            "STATUS_LABELS": STATUS_LABELS,
            "APP_NAME": app.config["APP_NAME"],
            "EVENT_START": app.config["EVENT_START"],
            "now_year": date.today().year,
            "admin_counts": _admin_counts(),
            "in_app": "ExpoJovemApp" in (request.headers.get("User-Agent") or ""),
            "unread_count": _unread_count,
            "errors": _pending_errors(),
            "user_likes": _user_likes,
        }

    def _pending_errors():
        # Erros guardados antes de um redirecionamento: aparecem uma vez, junto ao campo certo
        if "pending_errors" not in g:
            from flask import session
            g.pending_errors = session.pop("field_errors", None) or {}
        return g.pending_errors

    def _unread_count():
        user = current_user()
        if not user:
            return 0
        if "unread" not in g:
            from models import new_messages, notifications
            g.unread = sum(1 for n in notifications(user) if n["new"]) + new_messages(user)
        return g.unread

    app.jinja_env.filters["media_url"] = lambda name: url_for("projects.media", name=name)
    from constants import ALLOWED_VIDEO_EXT
    app.jinja_env.filters["is_video"] = lambda name: (name or "").rsplit(".", 1)[-1].lower() in ALLOWED_VIDEO_EXT

    def day_label(at):
        """«24 DEZ 2026» (hoje e ontem por extenso), para agrupar as notificações por dia."""
        from datetime import date, timedelta
        meses = ["JAN", "FEV", "MAR", "ABR", "MAI", "JUN", "JUL", "AGO", "SET", "OUT", "NOV", "DEZ"]
        try:
            y, m, d = (int(x) for x in str(at)[:10].split("-"))
            day = date(y, m, d)
        except (ValueError, TypeError):
            return ""
        today = date.today()
        if day == today:
            return "HOJE"
        if day == today - timedelta(days=1):
            return "ONTEM"
        return f"{d:02d} {meses[m - 1]} {y}"
    app.jinja_env.filters["day_label"] = day_label
    app.jinja_env.globals.update(unread_count=lambda: _unread_count(), user_likes=lambda: _user_likes(), user_saved=lambda: _user_saved(),
                                 user_following=lambda: _user_following(), chat_unread=lambda: _chat_unread())

    def _chat_unread():
        user = current_user()
        if not user:
            return 0
        if "chat_unread" not in g:
            from routes.chat import unread_conversations
            g.chat_unread = unread_conversations(user["id"])
        return g.chat_unread

    def _user_following():
        user = current_user()
        if not user:
            return set()
        if "following" not in g:
            from models import following_ids
            g.following = following_ids(user["id"])
        return g.following

    def _user_likes():
        user = current_user()
        if not user:
            return set()
        if "likes" not in g:
            from db import get_db
            g.likes = {r[0] for r in get_db().execute("SELECT project_id FROM likes WHERE user_id = ?", (user["id"],))}
        return g.likes

    def _user_saved():
        user = current_user()
        if not user:
            return set()
        if "saved" not in g:
            from db import get_db
            g.saved = {r[0] for r in get_db().execute("SELECT project_id FROM saved_posts WHERE user_id = ?", (user["id"],))}
        return g.saved

    def _admin_counts():
        user = current_user()
        if not user or user["role"] != "admin":
            return None
        if "admin_counts" not in g:
            from db import get_db
            db = get_db()
            g.admin_counts = {
                "review": db.execute("SELECT COUNT(*) FROM projects WHERE status = 'em_revisao'").fetchone()[0],
                "reported": db.execute("SELECT COUNT(*) FROM comments WHERE reported = 1").fetchone()[0]
                + db.execute("SELECT COUNT(DISTINCT project_id) FROM post_reports WHERE status = 'aberta'").fetchone()[0],
                "resets": db.execute("SELECT COUNT(*) FROM users WHERE reset_code_plain IS NOT NULL AND reset_expires >= ?",
                                     (datetime.utcnow().isoformat(timespec="seconds"),)).fetchone()[0],
                # avaliações dos comunicados que a equipa ainda não viu
                "feedback": db.execute("SELECT COUNT(*) FROM announcement_feedback WHERE id > CAST(COALESCE((SELECT value FROM settings WHERE key = 'feedback_seen_id'), '0') AS INTEGER)").fetchone()[0],
            }
            g.admin_counts["total"] = sum(g.admin_counts.values())
            # só informativo (não conta como «por tratar»): contas suspensas por denúncia ou abuso
            g.admin_counts["suspended"] = db.execute("SELECT COUNT(*) FROM users WHERE status = 'suspensa'").fetchone()[0]
        return g.admin_counts

    @app.template_filter("nl2br")
    def nl2br(value):
        # Escapa primeiro (S8) e só depois converte quebras de linha
        paragraphs = re.split(r"\n{2,}", str(escape(value or "")).strip())
        return Markup("".join(f"<p>{p.replace(chr(10), '<br>')}</p>" for p in paragraphs if p))

    @app.template_filter("date_pt")
    def date_pt(value):
        if not value:
            return ""
        meses = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
        try:
            d = datetime.fromisoformat(str(value).replace(" ", "T")[:19])
        except ValueError:
            return value
        return f"{d.day} {meses[d.month - 1]} {d.year}"

    # ---- datas e horas das conversas (hora de Angola, UTC+1)
    def _ao(value):
        try:
            return datetime.fromisoformat(str(value).replace(" ", "T")[:19]) + timedelta(hours=1)
        except (TypeError, ValueError):
            return None

    @app.template_filter("hm")
    def hm(value):
        d = _ao(value)
        return f"{d:%H:%M}" if d else ""

    @app.template_filter("chat_day")
    def chat_day(value):
        d = _ao(value)
        if not d:
            return ""
        today = (datetime.utcnow() + timedelta(hours=1)).date()
        if d.date() == today:
            return "Hoje"
        if d.date() == today - timedelta(days=1):
            return "Ontem"
        meses = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro",
                 "outubro", "novembro", "dezembro"]
        return f"{d.day} de {meses[d.month - 1]}" + (f" de {d.year}" if d.year != today.year else "")

    @app.template_filter("chat_when")
    def chat_when(value):
        """Hora se foi hoje, «Ontem», o dia da semana nesta semana, senão a data."""
        d = _ao(value)
        if not d:
            return ""
        today = (datetime.utcnow() + timedelta(hours=1)).date()
        if d.date() == today:
            return f"{d:%H:%M}"
        if d.date() == today - timedelta(days=1):
            return "Ontem"
        if (today - d.date()).days < 7:
            return ["Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo"][d.weekday()]
        return f"{d:%d/%m/%y}"

    _EMOJI = re.compile("^(?:[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\u2300-\u23FF\uFE0F\u200D\u20E3"
                        "\U0001F3FB-\U0001F3FF]|\\s)+$")

    @app.template_filter("emoji_only")
    def emoji_only(text):
        """Mensagem só com 1 a 3 emojis: aparece grande e animada."""
        t = (text or "").strip()
        if not t or not _EMOJI.match(t):
            return False
        base = [c for c in t if not c.isspace() and c not in "\ufe0f\u200d" and not ("\U0001F3FB" <= c <= "\U0001F3FF")]
        return 1 <= len(base) <= 3

    app.jinja_env.filters["dir_photo"] = lambda name: url_for("directory.photo", name=name)
    def ratio_class(dims):
        """Classe com a proporção da 1.ª foto (entre 4:5 em pé e 1,91:1 deitada, como no Instagram)."""
        try:
            w, h = (int(x) for x in str(dims or "").split("x"))
        except ValueError:
            return ""
        if not w or not h:
            return ""
        r = min(1.91, max(0.8, w / h))
        return "ar-" + str(int(round(r * 20) * 5)) if r < 1.91 else "ar-191"
    app.jinja_env.filters["ratio_class"] = ratio_class
    app.jinja_env.filters["clock"] = lambda secs: f"{max(0, int(secs or 0)) // 60}:{max(0, int(secs or 0)) % 60:02d}"
    app.jinja_env.filters["first_word"] = lambda s: (s or "").split()[0] if (s or "").split() else ""

    # ---- @menções: o nome de quem foi mencionado aparece em rosa forte e abre o perfil
    def _people_names():
        if "people_names" not in g:
            from db import get_db
            rows = get_db().execute(
                "SELECT id, full_name FROM users WHERE status = 'ativa' AND role != 'admin' AND length(full_name) >= 2 "
                "ORDER BY length(full_name) DESC LIMIT 5000").fetchall()
            g.people_names = [(r["full_name"], r["full_name"].casefold(), r["id"]) for r in rows]
        return g.people_names

    @app.template_filter("mentions")
    def mentions(text):
        """Escapa o texto e destaca «@Nome Completo» quando é uma pessoa da app (o nome mais comprido que encaixa)."""
        text = text or ""
        if "@" not in text:
            return escape(text)
        names = _people_names()
        low = text.casefold()
        out, i, last = [], 0, 0
        while True:
            i = text.find("@", i)
            if i < 0:
                break
            if i > 0 and (text[i - 1].isalnum() or text[i - 1] == "@"):  # e-mails como ana@exemplo.ao não contam
                i += 1
                continue
            hit = None
            for full, folded, uid in names:  # do mais comprido para o mais curto
                end = i + 1 + len(full)
                if low.startswith(folded, i + 1) and (end >= len(text) or not text[end].isalnum()):
                    hit = (end, uid)
                    break
            if not hit:
                i += 1
                continue
            end, uid = hit
            out.append(escape(text[last:i]))
            out.append(Markup('<a class="mention" href="{}">{}</a>').format(url_for("social.person", user_id=uid), text[i:end]))
            last = i = end
        out.append(escape(text[last:]))
        return Markup("").join(out)

    @app.template_filter("date_long")
    def date_long(value):
        """«19 de dezembro de 2026», como a data por baixo de uma publicação nas redes sociais."""
        if not value:
            return ""
        meses = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro",
                 "outubro", "novembro", "dezembro"]
        try:
            d = datetime.fromisoformat(str(value).replace(" ", "T")[:19])
        except ValueError:
            return value
        return f"{d.day} de {meses[d.month - 1]} de {d.year}"

    @app.template_filter("days_left")
    def days_left(value):
        """Dias até ao prazo (negativo = fechado). None se não houver prazo."""
        try:
            return (date.fromisoformat(str(value)[:10]) - date.today()).days
        except (TypeError, ValueError):
            return None

    @app.template_filter("deadline_label")
    def deadline_label(value):
        d = days_left(value)
        if d is None:
            return ""
        if d < 0:
            return "Candidaturas fechadas"
        if d == 0:
            return "Fecha hoje"
        if d == 1:
            return "Fecha amanhã"
        return f"Fecha em {d} dias"

    @app.template_filter("ago")
    def ago(value):
        """«Há 3 dias», como nas redes sociais (datas guardadas em UTC pelo SQLite)."""
        if not value:
            return ""
        try:
            then = datetime.strptime(str(value)[:19].replace("T", " "), "%Y-%m-%d %H:%M:%S")
        except ValueError:
            try:
                then = datetime.strptime(str(value)[:10], "%Y-%m-%d")
            except ValueError:
                return ""
        secs = (datetime.utcnow() - then).total_seconds()
        if secs < 60:
            return "Agora mesmo"
        if secs < 3600:
            return f"Há {int(secs // 60)} min"
        if secs < 86400:
            return f"Há {int(secs // 3600)} h"
        days = int(secs // 86400)
        if days == 1:
            return "Ontem"
        if days < 7:
            return f"Há {days} dias"
        if days < 30:
            w = days // 7
            return "Há 1 semana" if w == 1 else f"Há {w} semanas"
        months = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
        return f"{then.day} {months[then.month - 1]} {then.year}"

    app.add_template_filter(initials, "initials")
    from constants import APP_VERSION
    app.jinja_env.globals.update(ferr=ferr, finv=finv, vbadge=vbadge, app_version=APP_VERSION)
    app.jinja_env.globals["avatar_html"] = avatar_html

    def topic_labels(p):
        """Os temas de uma publicação, do mais forte para o mais fraco (painel de administração)."""
        from topics import LABEL, post_topics
        return [LABEL[k] for k, _ in sorted(post_topics(p).items(), key=lambda x: -x[1])]
    app.jinja_env.globals["topic_labels"] = topic_labels
    app.jinja_env.globals["group_avatar"] = group_avatar

    def linked_accounts():
        """Contas Google/Apple ligadas à pessoa com sessão iniciada (nomes para mostrar)."""
        from db import get_db
        from security import current_user
        user = current_user()
        if not user:
            return []
        rows = get_db().execute("SELECT provider FROM oauth_accounts WHERE user_id = ? ORDER BY provider DESC",
                                (user["id"],)).fetchall()
        return [{"google": "Google", "apple": "Apple"}[r["provider"]] for r in rows]

    def social_ready(name):
        from routes.oauth import provider_ready
        return provider_ready(name)

    # Páginas que se abrem a partir do menu: ecrã próprio, com seta de voltar e sem a barra de baixo
    MENU_PAGES = {"dashboard.settings", "dashboard.profile", "dashboard.security", "dashboard.privacy_data", "dashboard.notifications_page",
                  "dashboard.activity", "main.help", "main.terms", "main.privacy", "main.event", "projects.explore",
                  "projects.create", "projects.edit", "social.person", "social.people", "projects.expo",
                  "projects.report_post", "chat.room", "chat.new", "chat.new_group", "chat.info", "assistant.index"}

    def is_subpage():
        return request.endpoint in MENU_PAGES

    def firebase_cfg():
        from routes.oauth import firebase_config
        return firebase_config()

    # A marca escrita: «Expo Empodera» com o sinal + a cor; os leitores de ecrã dizem «Expo Empodera Mais»
    from markupsafe import Markup
    from routes.assistant import info as _as_info, widget_allowed as _as_allowed
    app.jinja_env.globals.update(assistant_info=_as_info, assistant_widget=_as_allowed)
    app.jinja_env.globals["brand"] = Markup(
        '<span class="bw" translate="no"><span class="bw-t" aria-hidden="true"><span class="bw-1">Expo</span>'
        '<span class="bw-2">Empodera<svg class="bp bw-p" viewBox="0 0 24 24" aria-hidden="true">'
        '<path d="M9.6 2.5h4.8v7.1h7.1v4.8h-7.1v7.1H9.6v-7.1H2.5V9.6h7.1z"/></svg></span></span></span>'
        '<span class="sr-only">Expo Empodera Mais</span>')

    app.jinja_env.globals.update(linked_accounts=linked_accounts, social_ready=social_ready, is_subpage=is_subpage,
                                 firebase_cfg=firebase_cfg)


def initials(name):
    parts = [p for p in (name or "?").split() if p]
    return (parts[0][0] + (parts[-1][0] if len(parts) > 1 else "")).upper()


def ferr(name, errs):
    """Mensagem de erro por baixo do campo (em vez de avisos no topo da página)."""
    msg = (errs or {}).get(name)
    if not msg:
        return ""
    return Markup(f'<p class="fx-error" id="err-{escape(name)}" role="alert">{escape(msg)}</p>')


def finv(name, errs):
    """Atributos para o campo com erro: borda vermelha e ligação à mensagem (acessibilidade)."""
    if not (errs or {}).get(name):
        return ""
    return Markup(f' aria-invalid="true" aria-describedby="err-{escape(name)}"')


VBADGE_PATH = ("M12.0 1.7L14.3 3.6L17.1 3.1L18.2 5.8L20.9 6.8L20.4 9.7L22.3 12.0L20.4 14.3L20.9 17.1L18.2 18.2L17.1 20.9L14.3 20.4"
               "L12.0 22.3L9.7 20.4L6.9 20.9L5.8 18.2L3.1 17.2L3.6 14.3L1.7 12.0L3.6 9.7L3.1 6.8L5.8 5.8L6.8 3.1L9.7 3.6Z")


def vbadge(size=16):
    """Selo azul de conta verificada pela equipa Expo Empodera+."""
    s = int(size)
    return Markup(f'<svg class="vbadge" viewBox="0 0 24 24" width="{s}" height="{s}" role="img" aria-label="Conta verificada">'
                  f'<title>Conta verificada pela Expo Empodera+</title><path class="vbadge-seal" d="{VBADGE_PATH}"/>'
                  '<path class="vbadge-tick" d="M7.6 12.3l3 3 5.9-6.3"/></svg>')


def avatar_html(name, photo=None, cls="", uid=None):
    """Foto de perfil quando existe; senão, as iniciais. Com uid, mostra a bolinha verde quando a pessoa está ativa."""
    from flask import url_for
    if photo:
        inner = f'<img src="{escape(url_for("projects.avatar", name=photo))}" alt="" loading="lazy">'
    else:
        inner = escape(initials(name))
    data = f' data-uid="{int(uid)}"' if uid else ""
    return Markup(f'<span class="avatar {escape(cls)}{" has-photo" if photo else ""}"{data}>{inner}</span>')


GROUP_ICON = ('<svg viewBox="0 0 24 24" width="{s}" height="{s}" fill="none" stroke="currentColor" stroke-width="1.9" '
              'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="9" cy="8" r="3.5"/>'
              '<path d="M2.5 20c1-3.5 3.6-5.5 6.5-5.5s5.5 2 6.5 5.5"/><path d="M16 4.6a3.5 3.5 0 0 1 0 6.8"/>'
              '<path d="M18 14.6c1.8.8 3 2.6 3.5 5.4"/></svg>')


def group_avatar(photo=None, cls="", size=22):
    """Foto do grupo quando existe; senão, o ícone de pessoas."""
    from flask import url_for
    if photo:
        inner = f'<img src="{escape(url_for("chat.group_photo", name=photo))}" alt="" loading="lazy">'
    else:
        inner = GROUP_ICON.format(s=int(size))
    return Markup(f'<span class="avatar cl-group {escape(cls)}{" has-photo" if photo else ""}" aria-hidden="true">{inner}</span>')


def register_error_pages(app):
    messages = {
        400: ("Pedido inválido", "O pedido não pôde ser processado. Atualiza a página e tenta de novo."),
        403: ("Acesso negado", "Não tens permissão para ver esta página."),
        404: ("Página não encontrada", "O endereço não existe ou o conteúdo foi removido."),
        413: ("Ficheiro demasiado grande", "Os ficheiros enviados ultrapassam o limite permitido."),
        500: ("Erro no servidor", "Algo correu mal do nosso lado. Tenta de novo dentro de momentos."),
    }

    def handler(error):
        code = getattr(error, "code", 500) or 500
        title, text = messages.get(code, messages[500])
        return render_template("errors/error.html", code=code, title=title, text=text), code

    for code in messages:
        app.register_error_handler(code, handler)


app = create_app()

if __name__ == "__main__":
    # S10: nunca debug=True nem host 0.0.0.0 em produção
    app.run(host="127.0.0.1", port=5050, debug=False)
