"""Área de administração: painel, publicações, contas, denúncias, votação e registo de atividade."""
import csv
import io
from datetime import date, datetime, timedelta, timezone

from flask import Blueprint, Response, abort, current_app, flash, redirect, render_template, request, url_for

from constants import CATEGORIES, EXPOS, ROLE_LABELS, STATUS_LABELS
from db import get_db, get_setting, set_setting
from models import project_cards
from security import current_user, log_action, role_required, safe_back, send_email, verify_csrf
from utils import clean

bp = Blueprint("admin", __name__, url_prefix="/admin")

PROJECT_STATES = ("em_revisao", "aprovado", "rejeitado", "rascunho", "arquivado")
PROJECT_TAB_LABELS = {"em_revisao": "Por rever", "aprovado": "Publicadas", "rejeitado": "Rejeitadas",
                      "rascunho": "Rascunhos", "arquivado": "Arquivadas"}
# Organizações já ativas que a equipa ainda não verificou
UNVERIFIED = "status = 'ativa' AND verified = 0 AND role IN ('investidor', 'instituicao')"
# A equipa não aprova contas: cada pessoa ativa a sua ao confirmar o email. Aqui só se gere e modera.
USER_TABS = {"ativa": "Ativas", "por_ativar": "Por ativar", "suspensa": "Suspensas", "todas": "Todas"}
REJECT_REASONS = (
    "Falta informação: explica melhor o que fazes, para quem e em que fase estás.",
    "As imagens não mostram o projeto. Junta fotografias reais ou capturas de ecrã.",
    "A publicação está na Expo errada. Escolhe o pavilhão certo e volta a enviar.",
    "Já existe uma publicação igual. Atualiza a anterior em vez de criar outra.",
)

# Nomes legíveis para o registo de atividade (o código técnico continua guardado)
ACTION_LABELS = {
    "REGISTER": ("Nova conta criada", "conta"),
    "EMAIL_CONFIRMED": ("Email confirmado", "conta"),
    "EMAIL_CHANGED_BEFORE_CONFIRM": ("Email corrigido no registo", "conta"),
    "GUARDIAN_APPROVED": ("Encarregado autorizou a conta", "conta"),
    "PROFILE_UPDATE": ("Perfil atualizado", "conta"),
    "ACCOUNT_DELETE": ("Conta eliminada pelo titular", "conta"),
    "DATA_EXPORT": ("Exportou os próprios dados", "conta"),
    "NOTIFY_PREFS": ("Alterou as notificações", "conta"),
    "LOGIN_SUCCESS": ("Entrou na conta", "sessao"),
    "USER_BADGE": ("Deu o selo azul", "admin"),
    "USER_UNBADGE": ("Tirou o selo azul", "admin"),
    "ANNOUNCEMENT_SENT": ("Comunicado enviado a todas as contas", "admin"),
    "OFFICIAL_POST": ("Publicação da conta oficial", "admin"),
    "ANNOUNCEMENT_RATED": ("Avaliou um comunicado", "conta"),
    "OAUTH_LINK": ("Ligou a conta Google ou Apple", "sessao"),
    "LOGIN_FAILED": ("Tentativa de entrada falhada", "sessao"),
    "LOGOUT": ("Saiu da conta", "sessao"),
    "LOGOUT_OTHERS": ("Terminou as outras sessões", "sessao"),
    "PASSWORD_CHANGE": ("Mudou a palavra-passe", "sessao"),
    "PASSWORD_RESET": ("Recuperou a palavra-passe", "sessao"),
    "PASSWORD_RESET_REQUESTED": ("Pediu para recuperar a palavra-passe", "sessao"),
    "PROJECT_CREATE": ("Criou uma publicação", "publicacao"),
    "PROJECT_EDIT": ("Editou uma publicação", "publicacao"),
    "PROJECT_DELETE": ("Apagou uma publicação", "publicacao"),
    "PDF_DOWNLOAD": ("Descarregou um documento", "publicacao"),
    "MEMBER_ADD": ("Adicionou um membro à equipa", "publicacao"),
    "CONTACT_REQUEST": ("Pedido de contacto enviado", "publicacao"),
    "COMMENT_DELETE": ("Comentário apagado", "publicacao"),
    "COMMENT_EDIT": ("Editou um comentário", "publicacao"),
    "FOLLOW": ("Começou a seguir alguém", "conta"),
    "UNFOLLOW": ("Deixou de seguir alguém", "conta"),
    "PROJECT_SHARE": ("Partilhou uma publicação", "publicacao"),
    "POST_REPORT": ("Denunciou uma publicação", "publicacao"),
    "POST_REPORT_KEEP": ("Manteve uma publicação denunciada", "publicacao"),
    "POST_REPORT_ARCHIVE": ("Arquivou uma publicação denunciada", "publicacao"),
    "POST_REPORT_SUSPEND": ("Suspendeu uma conta por denúncia", "conta"),
    "VOTE": ("Votou numa publicação", "publicacao"),
    "PROJECT_APPROVE": ("Aprovou uma publicação", "admin"),
    "PROJECT_REJECT": ("Rejeitou uma publicação", "admin"),
    "PROJECT_ARCHIVE": ("Arquivou uma publicação", "admin"),
    "PROJECT_EVENT": ("Atualizou stand ou prémio", "admin"),
    "USER_VERIFY": ("Verificou uma organização", "admin"),
    "USER_APPROVE": ("Aprovou uma conta", "admin"),
    "USER_SUSPEND": ("Suspendeu uma conta", "admin"),
    "USER_REACTIVATE": ("Reativou uma conta", "admin"),
    "REPORT_DISMISS": ("Manteve um comentário denunciado", "admin"),
    "VOTING_OPEN": ("Abriu a votação do público", "admin"),
    "VOTING_CLOSE": ("Fechou a votação do público", "admin"),
    "ADMIN_EXPORT": ("Exportou uma lista", "admin"),
}
AUDIT_GROUPS = {"conta": "Contas", "sessao": "Sessões", "publicacao": "Publicações", "admin": "Administração"}


def action_label(code):
    if code in ACTION_LABELS:
        return ACTION_LABELS[code]
    if code.startswith("CONTACT_"):
        return ("Respondeu a um pedido de contacto", "publicacao")
    return (code.replace("_", " ").capitalize(), "conta")


@bp.app_template_filter("action_label")
def _action_label_filter(code):
    return action_label(code or "")[0]


@bp.app_template_filter("action_group")
def _action_group_filter(code):
    return action_label(code or "")[1]


def _link(endpoint, **values):
    return current_app.config["BASE_URL"].rstrip("/") + url_for(endpoint, **values)


def _count(sql, params=()):
    return get_db().execute(sql, params).fetchone()[0]


def _since(days):
    return (datetime.utcnow() - timedelta(days=days)).isoformat(sep=" ", timespec="seconds")


# --------------------------------------------------------------------- Painel

@bp.route("/")
@role_required("admin")
def index():
    from charts import line_chart, stacked
    db = get_db()
    week, fortnight = _since(7), _since(14)
    from mailer import mail_configured
    resets = [] if mail_configured(current_app.config) else db.execute(
        """SELECT id, full_name, email, phone, province, reset_code_plain AS code, reset_sent_at, reset_expires
           FROM users WHERE reset_code_plain IS NOT NULL AND reset_expires >= ? ORDER BY reset_sent_at DESC""",
        (datetime.utcnow().isoformat(timespec="seconds"),)).fetchall()
    counts = {
        "review": _count("SELECT COUNT(*) FROM projects WHERE status = 'em_revisao'"),
        "reported": _count("SELECT COUNT(*) FROM comments WHERE reported = 1"),
        "suspended": _count("SELECT COUNT(*) FROM users WHERE status = 'suspensa'"),
        "active": _count("SELECT COUNT(*) FROM users WHERE status = 'ativa' AND role != 'admin'"),
        "live": _count("SELECT COUNT(*) FROM projects WHERE status = 'aprovado'"),
    }
    # 1) Contas que entraram: pessoas (não equipa) com sessão iniciada nos últimos 7 e 30 dias
    logged = lambda since: db.execute(
        """SELECT COUNT(DISTINCT a.user_id) FROM audit_log a JOIN users u ON u.id = a.user_id
           WHERE a.action = 'LOGIN_SUCCESS' AND u.role != 'admin' AND u.status = 'ativa' AND a.created_at >= ?""",
        (since,)).fetchone()[0]
    l7, l30 = logged(week), logged(_since(30))
    reach = {"n7": l7, "n30": l30, "total": counts["active"],
             "p7": round(100 * l7 / counts["active"]) if counts["active"] else 0,
             "p30": round(100 * l30 / counts["active"]) if counts["active"] else 0}

    # 2) Atividade diária (14 dias): pessoas que entraram e contas novas
    today = datetime.utcnow().date()
    days = [today - timedelta(days=i) for i in range(13, -1, -1)]
    per_day = lambda sql: dict(db.execute(sql, (fortnight,)).fetchall())
    logins = per_day("""SELECT date(a.created_at), COUNT(DISTINCT a.user_id) FROM audit_log a JOIN users u ON u.id = a.user_id
                        WHERE a.action = 'LOGIN_SUCCESS' AND u.role != 'admin' AND a.created_at >= ? GROUP BY 1""")
    signups = per_day("SELECT date(created_at), COUNT(*) FROM users WHERE role != 'admin' AND created_at >= ? GROUP BY 1")
    labels = [f"{d.day}/{d.month}" for d in days]
    daily = line_chart([("Entradas", [logins.get(d.isoformat(), 0) for d in days], "s1"),
                        ("Novas contas", [signups.get(d.isoformat(), 0) for d in days], "s2")], labels)

    # 3) O que aconteceu na app nos últimos 7 dias
    acts = dict(db.execute("SELECT action, COUNT(*) FROM audit_log WHERE created_at >= ? GROUP BY action", (week,)).fetchall())
    events = [
        ("Entradas na conta", acts.get("LOGIN_SUCCESS", 0)),
        ("Contas criadas", acts.get("REGISTER", 0)),
        ("Publicações enviadas", acts.get("PROJECT_CREATE", 0)),
        ("Gostos", _count("SELECT COUNT(*) FROM likes WHERE created_at >= ?", (week,))),
        ("Comentários", _count("SELECT COUNT(*) FROM comments WHERE created_at >= ?", (week,))),
        ("Pedidos de contacto", _count("SELECT COUNT(*) FROM contact_requests WHERE created_at >= ?", (week,))),
        ("Decisões da equipa", sum(acts.get(k, 0) for k in ("PROJECT_APPROVE", "PROJECT_REJECT", "PROJECT_ARCHIVE",
                                                             "USER_APPROVE", "USER_VERIFY", "USER_SUSPEND", "USER_REACTIVATE"))),
    ]
    ev_max = max([v for _, v in events] + [1])

    # 4) Publicações por estado e 5) contas ativas por tipo (partes de um todo)
    st = dict(db.execute("SELECT status, COUNT(*) FROM projects GROUP BY status").fetchall())
    statuses = stacked([("Online", st.get("aprovado", 0), "s1"), ("Por rever", st.get("em_revisao", 0), "s2"),
                        ("Devolvidas", st.get("rejeitado", 0), "s3"), ("Rascunhos", st.get("rascunho", 0), "s4"),
                        ("Arquivadas", st.get("arquivado", 0), "s5")])
    rl = dict(db.execute("SELECT role, COUNT(*) FROM users WHERE status = 'ativa' AND role != 'admin' GROUP BY role").fetchall())
    roles = stacked([("Jovens", rl.get("jovem", 0), "s1"), ("Investidores", rl.get("investidor", 0), "s2"),
                     ("Organizações", rl.get("instituicao", 0), "s3")])

    by_expo = dict(db.execute("SELECT category, COUNT(*) FROM projects WHERE status = 'aprovado' GROUP BY category").fetchall())
    recent = db.execute(
        """SELECT a.*, u.full_name, u.avatar FROM audit_log a LEFT JOIN users u ON u.id = a.user_id
           WHERE a.action NOT IN ('LOGIN_SUCCESS', 'LOGOUT') ORDER BY a.id DESC LIMIT 6""").fetchall()
    start = datetime.fromisoformat(current_app.config["EVENT_START"]).date()
    days_to_fair = max(0, (start - datetime.now(timezone(timedelta(hours=1))).date()).days)
    return render_template(
        "admin/index.html", counts=counts, reach=reach, daily=daily, events=events, ev_max=ev_max,
        statuses=statuses, roles=roles, by_expo=by_expo, by_expo_max=max(list(by_expo.values()) + [1]),
        recent=recent, days_to_fair=days_to_fair, today=date.today(), resets=resets)


# ---------------------------------------------------------------- Publicações

def _project_filters():
    estado = request.args.get("estado", "em_revisao")
    if estado not in PROJECT_STATES:
        estado = "em_revisao"
    expo = request.args.get("expo", "")
    q = clean(request.args.get("q"), 80)
    where, params = ["p.status = ?"], [estado]
    if expo in EXPOS:
        where.append("p.category = ?")
        params.append(expo)
    else:
        expo = ""
    if q:
        where.append("(p.title LIKE ? OR u.full_name LIKE ?)")
        params += [f"%{q}%", f"%{q}%"]
    return estado, expo, q, " AND ".join(where), params


@bp.route("/projetos")
@role_required("admin")
def projects():
    estado, expo, q, where, params = _project_filters()
    order = "p.updated_at ASC" if estado == "em_revisao" else "p.updated_at DESC"
    rows = project_cards(where, tuple(params), order, 100, public=False)
    tab_counts = dict(get_db().execute("SELECT status, COUNT(*) FROM projects GROUP BY status").fetchall())
    return render_template("admin/projects.html", projects=rows, estado=estado, expo=expo, q=q,
                           tab_counts=tab_counts, tabs=PROJECT_TAB_LABELS, reasons=REJECT_REASONS,
                           open_id=request.args.get("abrir", type=int))


@bp.route("/projetos/<int:project_id>/moderar", methods=["POST"])
@role_required("admin")
def moderate(project_id):
    verify_csrf()
    db = get_db()
    project = db.execute(
        """SELECT p.*, u.email AS author_email, u.full_name AS author_name FROM projects p
           JOIN users u ON u.id = p.author_id WHERE p.id = ?""", (project_id,)).fetchone()
    if not project:
        abort(404)
    action = request.form.get("action")
    back = safe_back(request.form.get("back"), url_for("admin.projects"))
    if action == "approve":
        db.execute("""UPDATE projects SET status = 'aprovado', reject_reason = NULL,
                      approved_at = COALESCE(approved_at, CURRENT_TIMESTAMP) WHERE id = ?""", (project_id,))
        flash(f"«{project['title']}» está publicada.", "success")
        send_email(project["author_email"], f"A tua publicação está online — «{project['title']}»",
                   _link("projects.detail", project_id=project_id), show_link=False,
                   intro=f"Boa notícia: «{project['title']}» foi aprovada e já está visível na Expo Empodera+. "
                         "Partilha o link para receberes mais gostos e contactos.",
                   button="Ver publicação", heading="A tua publicação está online")
    elif action == "reject":
        reason = clean(request.form.get("reason"), 400)
        if len(reason) < 5:
            from security import field_errors_later
            field_errors_later({f"reason-{project_id}": "Escreve o motivo, para a pessoa saber o que corrigir."})
            base, _, frag = back.partition("#")
            return redirect(base + ("&" if "?" in base else "?") + f"abrir={project_id}#" + (frag or f"p{project_id}"))
        db.execute("UPDATE projects SET status = 'rejeitado', reject_reason = ? WHERE id = ?", (reason, project_id))
        flash(f"«{project['title']}» foi devolvida ao autor com o motivo.", "info")
        send_email(project["author_email"], f"A tua publicação precisa de ajustes — «{project['title']}»",
                   _link("projects.edit", project_id=project_id), show_link=False,
                   intro=f"A equipa reviu «{project['title']}» e pede uma alteração antes de a publicar: {reason}",
                   button="Corrigir publicação", heading="Falta pouco para publicar")
    elif action == "archive":
        db.execute("UPDATE projects SET status = 'arquivado' WHERE id = ?", (project_id,))
        flash(f"«{project['title']}» foi arquivada e deixou de estar pública.", "info")
    elif action == "event":
        db.execute("UPDATE projects SET stand_number = ?, award = ? WHERE id = ?",
                   (clean(request.form.get("stand_number"), 10) or None,
                    clean(request.form.get("award"), 80) or None, project_id))
        flash("Stand e prémio guardados.", "success")
    else:
        abort(400)
    db.commit()
    log_action(current_user()["id"], "PROJECT_" + action.upper(), f"«{project['title']}» (#{project_id})")
    return redirect(back)


# --------------------------------------------------------------------- Contas

def _user_filters():
    estado = request.args.get("estado", "")
    if estado not in USER_TABS:
        # por defeito mostra o que precisa de decisão; se não houver nada, mostra as ativas
        estado = "ativa"
    role = request.args.get("tipo", "")
    q = clean(request.args.get("q"), 80)
    where, params = ["u.status != 'eliminada'"], []
    if estado == "por_ativar":
        where.append("u.status LIKE 'pendente%'")
    elif estado == "por_verificar":
        where.append("u.status = 'ativa' AND u.verified = 0 AND u.role IN ('investidor', 'instituicao')")
    elif estado != "todas":
        where.append("u.status = ?")
        params.append(estado)
    if role in ROLE_LABELS:
        where.append("u.role = ?")
        params.append(role)
    else:
        role = ""
    if q:
        where.append("(u.full_name LIKE ? OR u.email LIKE ? OR u.phone LIKE ? OR i.name LIKE ? OR ip.company LIKE ?)")
        params += [f"%{q}%"] * 5
    return estado, role, q, " AND ".join(where), params


USER_SELECT = """SELECT u.*, i.name AS org_name, i.nif AS org_nif, i.type AS org_type,
       ip.company, ip.nif AS inv_nif, ip.position, ip.sectors, ip.contact_name,
       (SELECT COUNT(*) FROM projects p WHERE p.author_id = u.id AND p.status = 'aprovado') AS live_count
    FROM users u LEFT JOIN institutions i ON i.user_id = u.id
    LEFT JOIN investor_profiles ip ON ip.user_id = u.id"""


@bp.route("/utilizadores")
@role_required("admin")
def users():
    estado, role, q, where, params = _user_filters()
    rows = get_db().execute(f"{USER_SELECT} WHERE {where} ORDER BY u.created_at DESC LIMIT 200", params).fetchall()
    tab_counts = dict(get_db().execute(
        "SELECT status, COUNT(*) FROM users WHERE status != 'eliminada' GROUP BY status").fetchall())
    tab_counts["todas"] = sum(tab_counts.values())
    tab_counts["por_ativar"] = sum(n for k, n in tab_counts.items() if str(k).startswith("pendente"))
    return render_template("admin/users.html", users=rows, estado=estado, tipo=role, q=q,
                           tab_counts=tab_counts, tabs=USER_TABS)


@bp.route("/utilizadores/<int:user_id>/estado", methods=["POST"])
@role_required("admin")
def user_status(user_id):
    verify_csrf()
    admin = current_user()
    back = safe_back(request.form.get("back"), url_for("admin.users"))
    if user_id == admin["id"]:
        flash("Não podes alterar o estado da tua própria conta.", "warning")
        return redirect(back)
    db = get_db()
    target = db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if not target:
        abort(404)
    action = request.form.get("action")
    if action == "approve" and str(target["status"]).startswith("pendente"):
        db.execute("UPDATE users SET status = 'ativa' WHERE id = ?", (user_id,))
        db.execute("UPDATE guardians SET approved_at = COALESCE(approved_at, CURRENT_TIMESTAMP) WHERE user_id = ?", (user_id,))
        db.execute("UPDATE institutions SET status = 'aprovada' WHERE user_id = ?", (user_id,))
        flash(f"A conta de {target['full_name']} está ativa: já pode entrar normalmente.", "success")
        send_email(target["email"], "A tua conta está ativa — Expo Empodera+", _link("auth.login"), show_link=False,
                   intro="A equipa Expo Empodera+ ativou a tua conta. Já podes entrar e usar a plataforma normalmente.",
                   button="Entrar na Expo Empodera+", heading="A tua conta está ativa")
    elif (action == "verify" and target["status"] == "ativa" and not target["verified"]
          and target["role"] in ("investidor", "instituicao")):
        db.execute("UPDATE users SET verified = 1 WHERE id = ?", (user_id,))
        db.execute("UPDATE institutions SET status = 'aprovada' WHERE user_id = ?", (user_id,))
        flash(f"A organização {target['full_name']} foi verificada.", "success")
    elif action == "badge" and target["status"] == "ativa" and not target["badge"] and target["role"] != "admin":
        db.execute("UPDATE users SET badge = 1 WHERE id = ?", (user_id,))
        flash(f"{target['full_name']} tem agora o selo azul ao lado do nome.", "success")
    elif action == "unbadge" and target["badge"] and target["role"] != "admin":
        db.execute("UPDATE users SET badge = 0 WHERE id = ?", (user_id,))
        flash(f"O selo azul de {target['full_name']} foi retirado.", "info")
    elif action == "suspend" and target["role"] != "admin" and target["status"] != "suspensa":
        db.execute("UPDATE users SET status = 'suspensa', session_version = session_version + 1 WHERE id = ?", (user_id,))
        flash(f"A conta de {target['full_name']} foi suspensa. A pessoa deixou de conseguir entrar.", "info")
    elif action == "reactivate" and target["status"] == "suspensa":
        db.execute("UPDATE users SET status = 'ativa' WHERE id = ?", (user_id,))
        flash(f"A conta de {target['full_name']} foi reativada.", "success")
    else:
        abort(400)
    db.commit()
    log_action(admin["id"], "USER_" + action.upper(), f"{target['full_name']} ({target['email']})")
    return redirect(back)


# --------------------------------------------------------------- Exportações

def _csv(filename, header, rows):
    buf = io.StringIO()
    buf.write("\ufeff")  # o Excel abre os acentos corretamente
    w = csv.writer(buf, delimiter=";")
    w.writerow(header)
    w.writerows(rows)
    log_action(current_user()["id"], "ADMIN_EXPORT", filename)
    return Response(buf.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"', "Cache-Control": "no-store"})


@bp.route("/utilizadores.csv")
@role_required("admin")
def users_csv():
    estado, role, q, where, params = _user_filters()
    rows = get_db().execute(f"{USER_SELECT} WHERE {where} ORDER BY u.created_at DESC", params).fetchall()
    return _csv(f"expo-empodera-contas-{date.today().isoformat()}.csv",
                ["Nome", "Email", "Telefone", "Tipo", "Entidade", "Responsável", "NIF", "Província", "Estado", "Publicações online", "Criada em"],
                [[r["full_name"], r["email"], r["phone"] or "", ROLE_LABELS.get(r["role"], r["role"]),
                  r["org_name"] or r["company"] or "", r["contact_name"] or "", r["org_nif"] or r["inv_nif"] or "", r["province"] or "",
                  STATUS_LABELS.get(r["status"], r["status"]), r["live_count"], (r["created_at"] or "")[:10]] for r in rows])


@bp.route("/projetos.csv")
@role_required("admin")
def projects_csv():
    estado, expo, q, where, params = _project_filters()
    rows = get_db().execute(
        f"""SELECT p.*, u.full_name AS author_name, u.email AS author_email, u.phone AS author_phone,
                   (SELECT COUNT(*) FROM likes l WHERE l.project_id = p.id) AS like_count
            FROM projects p JOIN users u ON u.id = p.author_id WHERE {where} ORDER BY p.category, p.title""",
        params).fetchall()
    return _csv(f"expo-empodera-publicacoes-{STATUS_LABELS.get(estado, estado).lower().replace(' ', '-')}-{date.today().isoformat()}.csv",
                ["Título", "Expo", "Autor", "Email", "Telefone", "Província", "Estado", "Stand", "Prémio", "Gostos", "Visualizações"],
                [[r["title"], CATEGORIES.get(r["category"], r["category"]), r["author_name"], r["author_email"],
                  r["author_phone"] or "", r["province"] or "", STATUS_LABELS.get(r["status"], r["status"]),
                  r["stand_number"] or "", r["award"] or "", r["like_count"], r["views"]] for r in rows])


# --------------------------------------------------------------- Denúncias

@bp.route("/comentarios")
@role_required("admin")
def comments():
    db = get_db()
    rows = db.execute(
        """SELECT c.*, u.full_name, u.avatar, u.email, p.title,
                  (SELECT COUNT(*) FROM comments c2 WHERE c2.user_id = c.user_id AND c2.reported = 1) AS user_reports
           FROM comments c JOIN users u ON u.id = c.user_id
           JOIN projects p ON p.id = c.project_id WHERE c.reported = 1 ORDER BY c.created_at DESC""").fetchall()
    posts = db.execute(
        """SELECT p.id, p.title, p.status, p.category, p.author_id, u.full_name, u.avatar, u.status AS author_status,
                  COUNT(r.id) AS n, MAX(r.created_at) AS last_at,
                  group_concat(DISTINCT r.reason) AS reasons,
                  (SELECT note FROM post_reports r2 WHERE r2.project_id = p.id AND r2.status = 'aberta' AND r2.note IS NOT NULL
                   ORDER BY r2.created_at DESC LIMIT 1) AS note,
                  (SELECT COUNT(DISTINCT r3.project_id) FROM post_reports r3 JOIN projects p3 ON p3.id = r3.project_id
                   WHERE p3.author_id = p.author_id) AS author_reported
           FROM post_reports r JOIN projects p ON p.id = r.project_id JOIN users u ON u.id = p.author_id
           WHERE r.status = 'aberta' GROUP BY p.id ORDER BY n DESC, last_at DESC""").fetchall()
    from constants import POST_REPORT_REASONS
    return render_template("admin/comments.html", comments=rows, posts=posts, reasons=POST_REPORT_REASONS)


@bp.route("/denuncias/publicacao/<int:project_id>", methods=["POST"])
@role_required("admin")
def resolve_post_report(project_id):
    """Decisão sobre uma publicação denunciada: manter, arquivar ou suspender a conta do autor."""
    verify_csrf()
    admin = current_user()
    db = get_db()
    p = db.execute("SELECT p.*, u.full_name, u.email, u.role AS author_role FROM projects p JOIN users u ON u.id = p.author_id "
                   "WHERE p.id = ?", (project_id,)).fetchone()
    if not p:
        abort(404)
    action = request.form.get("action")
    if action == "keep":
        outcome, msg = "mantida", "A publicação mantém-se e a denúncia foi arquivada."
    elif action == "archive":
        db.execute("UPDATE projects SET status = 'arquivado', updated_at = CURRENT_TIMESTAMP WHERE id = ?", (project_id,))
        outcome, msg = "arquivada", f"«{p['title']}» foi arquivada e deixou de estar visível."
    elif action == "suspend" and p["author_role"] != "admin":
        db.execute("UPDATE projects SET status = 'arquivado', updated_at = CURRENT_TIMESTAMP WHERE id = ?", (project_id,))
        db.execute("UPDATE users SET status = 'suspensa', session_version = session_version + 1 WHERE id = ?", (p["author_id"],))
        outcome, msg = "suspensa", f"A conta de {p['full_name']} foi suspensa e as publicações dela deixaram de aparecer."
        log_action(admin["id"], "USER_SUSPEND", f"{p['full_name']} ({p['email']}) por denúncia")
    else:
        abort(400)
    db.execute("""UPDATE post_reports SET status = ?, resolved_at = CURRENT_TIMESTAMP, resolved_by = ?
                  WHERE project_id = ? AND status = 'aberta'""", (outcome, admin["id"], project_id))
    db.commit()
    log_action(admin["id"], "POST_REPORT_" + action.upper(), f"Projeto #{project_id}")
    flash(msg, "success" if action == "keep" else "info")
    return redirect(safe_back(request.form.get("back"), url_for("admin.comments")))


@bp.route("/comentarios/<int:comment_id>/manter", methods=["POST"])
@role_required("admin")
def keep_comment(comment_id):
    verify_csrf()
    db = get_db()
    db.execute("UPDATE comments SET reported = 0 WHERE id = ?", (comment_id,))
    db.commit()
    log_action(current_user()["id"], "REPORT_DISMISS", f"Comentário #{comment_id}")
    flash("O comentário mantém-se e a denúncia foi arquivada.", "info")
    return redirect(safe_back(request.form.get("back"), url_for("admin.comments")))


# ------------------------------------------------------------------ Votação

@bp.route("/votacao", methods=["GET", "POST"])
@role_required("admin")
def voting():
    db = get_db()
    if request.method == "POST":
        verify_csrf()
        new = "1" if request.form.get("open") == "1" else "0"
        set_setting("voting_open", new)
        log_action(current_user()["id"], "VOTING_" + ("OPEN" if new == "1" else "CLOSE"), "")
        flash("A votação do público está aberta." if new == "1" else "A votação do público está fechada.", "success")
        return redirect(url_for("admin.voting"))
    results = db.execute(
        """SELECT p.id, p.title, p.category, u.full_name AS author_name, COUNT(v.user_id) AS votes
           FROM projects p JOIN users u ON u.id = p.author_id LEFT JOIN votes v ON v.project_id = p.id
           WHERE p.status = 'aprovado' GROUP BY p.id ORDER BY votes DESC, p.title""").fetchall()
    groups = {}
    for r in results:
        groups.setdefault(r["category"], []).append(r)
    total_votes = _count("SELECT COUNT(*) FROM votes")
    voters = _count("SELECT COUNT(DISTINCT user_id) FROM votes")
    return render_template("admin/voting.html", groups=groups, voting_open=get_setting("voting_open") == "1",
                           total_votes=total_votes, voters=voters)


# ------------------------------------------------------------------ Registo

@bp.route("/auditoria")
@role_required("admin")
def audit():
    grupo = request.args.get("grupo", "")
    q = clean(request.args.get("q"), 80)
    page = max(1, request.args.get("pagina", 1, type=int))
    where, params = ["1 = 1"], []
    if grupo in AUDIT_GROUPS:
        codes = [c for c, (_, g) in ACTION_LABELS.items() if g == grupo]
        clause = f"a.action IN ({','.join('?' * len(codes))})"
        if grupo == "publicacao":
            clause = f"({clause} OR a.action LIKE 'CONTACT_%')"
        where.append(clause)
        params += codes
    else:
        grupo = ""
    if q:
        where.append("(u.full_name LIKE ? OR u.email LIKE ? OR a.details LIKE ? OR a.ip LIKE ?)")
        params += [f"%{q}%"] * 4
    per = 60
    rows = get_db().execute(
        f"""SELECT a.*, u.full_name, u.email, u.avatar FROM audit_log a LEFT JOIN users u ON u.id = a.user_id
            WHERE {' AND '.join(where)} ORDER BY a.id DESC LIMIT ? OFFSET ?""",
        (*params, per + 1, (page - 1) * per)).fetchall()
    return render_template("admin/audit.html", rows=rows[:per], more=len(rows) > per, page=page,
                           grupo=grupo, q=q, groups=AUDIT_GROUPS)


# ------------------------------------------------------------------ Comunicados (conta oficial)

def _audience():
    from announcements import audience
    return audience()


from announcements import personalize  # noqa: E402


def _email_all(cfg, logger, people, subject, body, link):
    """Emails do comunicado, um de cada vez, em segundo plano (não bloqueia a página)."""
    import threading
    import time as _t
    from mailer import build_message, deliver

    def run():
        sent = 0
        for p in people:
            try:
                msg = build_message(cfg, p["email"], subject, link, personalize(body, p["full_name"]), "Abrir a mensagem na app",
                                    heading=subject, footer="Recebes este comunicado porque tens conta na Expo Empodera+.")
                sent += 1 if deliver(cfg, msg, logger) else 0
            except Exception as exc:  # noqa: BLE001
                logger.error("Comunicado: falha no email para %s: %s", p["email"], exc)
            _t.sleep(0.4)
        logger.info("Comunicado: %s de %s emails enviados", sent, len(people))
    threading.Thread(target=run, daemon=True).start()


def _results(ann_id):
    db = get_db()
    rows = db.execute("""SELECT f.*, u.full_name, u.role, u.avatar FROM announcement_feedback f
                         LEFT JOIN users u ON u.id = f.user_id WHERE f.announcement_id = ? ORDER BY f.id DESC""",
                      (ann_id,)).fetchall()
    dist = {k: 0 for k in range(5, 0, -1)}
    for r in rows:
        dist[r["stars"]] += 1
    n = len(rows)
    avg = round(sum(r["stars"] for r in rows) / n, 1) if n else None
    return {"rows": rows, "n": n, "avg": avg, "dist": dist, "comments": [r for r in rows if r["comment"]]}


@bp.route("/comunicados", methods=["GET", "POST"])
@role_required("admin")
def announcements():
    """Mensagem da conta oficial «Expo Empodera+» (com selo) para as Conversas de todas as contas, com avaliação."""
    from mailer import mail_configured
    db = get_db()
    people = _audience()
    with_email = [p for p in people if p["email"] and "@" in p["email"] and not p["email"].endswith(".invalid")]
    values = {"title": "", "body": "", "survey": "1", "email": "", "for_new": "1"}
    errors, preview = {}, False
    if request.method == "POST":
        verify_csrf()
        values = {"title": clean(request.form.get("title"), 120).strip(), "body": clean(request.form.get("body"), 2500).strip(),
                  "survey": request.form.get("survey") or "", "email": request.form.get("email") or "",
                  "for_new": request.form.get("for_new") or ""}
        if len(values["title"]) < 4:
            errors["title"] = "Escreve um título curto (é também o assunto do email)."
        if len(values["body"]) < 20:
            errors["body"] = "Escreve a mensagem."
        if not errors and request.form.get("action") == "send":
            if request.form.get("confirm") != "1":
                errors["confirm"] = "Confirma que queres enviar a todas as contas."
            else:
                me = current_user()
                from announcements import send
                emailed = len(with_email) if (values["email"] == "1" and mail_configured(current_app.config)) else 0
                aid, n = send(values["title"], values["body"], values["survey"] == "1", author_id=me["id"], emailed=emailed,
                              for_new=values["for_new"] == "1")
                if emailed:
                    _email_all(dict(current_app.config), current_app.logger, [dict(p) for p in with_email], values["title"],
                               values["body"], url_for("chat.index", _external=True))
                log_action(me["id"], "ANNOUNCEMENT_SENT", f"{values['title']} · {n} contas · {emailed} emails")
                flash(f"Comunicado enviado a {n} contas" + (f" e a {emailed} emails." if emailed else "."), "success")
                return redirect(url_for("admin.announcements"))
        preview = not errors
    history = db.execute("SELECT * FROM announcements ORDER BY id DESC LIMIT 20").fetchall()
    results = {a["id"]: _results(a["id"]) for a in history}
    me = current_user()
    sample = personalize(values["body"], me["full_name"] if me else "") if values["body"] else ""
    return render_template("admin/announcements.html", values=values, errors=errors, preview=preview, sample=sample,
                           n_people=len(people), n_email=len(with_email), mail_on=mail_configured(current_app.config),
                           history=history, results=results)


@bp.route("/comunicados/<int:ann_id>/avaliacoes.csv")
@role_required("admin")
def announcement_csv(ann_id):
    """As avaliações de um comunicado numa folha de cálculo, para a equipa de desenvolvimento."""
    db = get_db()
    ann = db.execute("SELECT * FROM announcements WHERE id = ?", (ann_id,)).fetchone()
    if not ann:
        abort(404)
    out = io.StringIO()
    w = csv.writer(out, delimiter=";")
    w.writerow(["Data", "Conta", "Tipo de conta", "Estrelas", "Comentário"])
    for r in _results(ann_id)["rows"]:
        w.writerow([r["created_at"], r["full_name"] or "Conta eliminada", ROLE_LABELS.get(r["role"], r["role"] or ""), r["stars"], r["comment"] or ""])
    return Response("\ufeff" + out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="avaliacoes-comunicado-{ann_id}.csv"'})


# ------------------------------------------------------------------ Avaliações dos comunicados (todas as respostas, pessoa a pessoa)

FEEDBACK_TABS = {"respostas": "Respostas", "comentarios": "Com comentário", "por_responder": "Ainda não responderam"}


def _feedback_rows(ann_id, estado, q, stars, limit=None):
    db = get_db()
    params, where = [ann_id], ["f.announcement_id = ?"]
    if estado == "comentarios":
        where.append("COALESCE(f.comment, '') != ''")
    if stars in (1, 2, 3, 4, 5):
        where.append("f.stars = ?"); params.append(stars)
    if q:
        where.append("(u.full_name LIKE ? OR u.email LIKE ? OR f.comment LIKE ?)"); params += [f"%{q}%"] * 3
    sql = f"""SELECT f.*, u.id AS uid, u.full_name, u.email, u.role, u.avatar, u.province, u.status AS ustatus
              FROM announcement_feedback f LEFT JOIN users u ON u.id = f.user_id
              WHERE {' AND '.join(where)} ORDER BY f.id DESC""" + (f" LIMIT {int(limit)}" if limit else "")
    return db.execute(sql, params).fetchall()


def _not_answered(ann_id, q):
    """Quem recebeu o comunicado e ainda não avaliou."""
    params = [ann_id, ann_id]
    extra = ""
    if q:
        extra = " AND (u.full_name LIKE ? OR u.email LIKE ?)"; params += [f"%{q}%"] * 2
    return get_db().execute(
        f"""SELECT DISTINCT u.id AS uid, u.full_name, u.email, u.role, u.avatar, u.province
            FROM messages m JOIN conversation_members cm ON cm.conversation_id = m.conversation_id
            JOIN users u ON u.id = cm.user_id AND u.official = 0 AND u.role != 'admin'
            WHERE m.announcement_id = ? AND u.status = 'ativa'
              AND NOT EXISTS (SELECT 1 FROM announcement_feedback f WHERE f.announcement_id = ? AND f.user_id = u.id){extra}
            ORDER BY u.full_name""", params).fetchall()


@bp.route("/avaliacoes")
@role_required("admin")
def feedback():
    """Todas as avaliações (estrelas e comentários) que as pessoas deram aos comunicados da conta oficial."""
    db = get_db()
    anns = db.execute("SELECT * FROM announcements WHERE survey = 1 ORDER BY id DESC").fetchall()
    ann = None
    sel = request.args.get("comunicado", type=int)
    if anns:
        ann = next((a for a in anns if a["id"] == sel), anns[0])
    estado = request.args.get("estado") if request.args.get("estado") in FEEDBACK_TABS else "respostas"
    q = clean(request.args.get("q"), 80).strip()
    stars = request.args.get("estrelas", type=int)
    rows, pending, summary, counts = [], [], None, {}
    if ann:
        summary = _results(ann["id"])
        pending_all = _not_answered(ann["id"], "")
        counts = {"respostas": summary["n"], "comentarios": len(summary["comments"]), "por_responder": len(pending_all)}
        if estado == "por_responder":
            pending = _not_answered(ann["id"], q)
        else:
            rows = _feedback_rows(ann["id"], estado, q, stars, limit=500)
    last = db.execute("SELECT COALESCE(MAX(id), 0) FROM announcement_feedback").fetchone()[0]
    seen = int(get_setting("feedback_seen_id") or 0)
    set_setting("feedback_seen_id", str(last))
    return render_template("admin/feedback.html", anns=anns, ann=ann, estado=estado, q=q, stars=stars, rows=rows,
                           pending=pending, summary=summary, tabs=FEEDBACK_TABS, tab_counts=counts, seen=seen)


# ------------------------------------------------------------------ Publicações da conta oficial

@bp.route("/publicar-oficial", methods=["GET", "POST"])
@role_required("admin")
def official_post():
    """A equipa publica no Início em nome da conta oficial «Expo Empodera+» (com selo)."""
    from models import official_account
    from routes.projects import _handle_files
    db = get_db()
    official = official_account()
    values, errors = {"title": "", "text": "", "category": "comunidades"}, {}
    if request.method == "POST":
        verify_csrf()
        values = {"title": clean(request.form.get("title"), 140).strip(), "text": clean(request.form.get("text"), 8000).strip(),
                  "category": request.form.get("category") if request.form.get("category") in EXPOS else "comunidades"}
        if len(values["title"]) < 4:
            errors["title"] = "Escreve um título."
        if len(values["text"]) < 10:
            errors["text"] = "Escreve o texto da publicação."
        if not errors:
            summary = values["text"].split("\n")[0][:300]
            pid = db.execute(
                """INSERT INTO projects (author_id, title, summary, description, category, phase, pdf_visibility, status, approved_at)
                   VALUES (?, ?, ?, ?, ?, '', 'investidores', 'aprovado', CURRENT_TIMESTAMP)""",
                (official["id"], values["title"], summary, values["text"], values["category"])).lastrowid
            db.commit()
            problems = _handle_files(pid, 0)
            from topics_ai import tag_later
            tag_later(current_app._get_current_object(), pid)
            log_action(current_user()["id"], "OFFICIAL_POST", values["title"])
            flash("Publicado no Início pela conta oficial Expo Empodera+." + (" " + " ".join(problems) if problems else ""), "success")
            return redirect(url_for("admin.official_post"))
    posts = project_cards("p.author_id = ? AND p.status = 'aprovado'", (official["id"],), "p.approved_at DESC", limit=30)
    from models import follow_counts
    return render_template("admin/official_post.html", values=values, errors=errors, posts=posts, official=official,
                           followers=follow_counts(official["id"])["followers"])
