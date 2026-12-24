"""Painel pessoal: projetos, contactos, perfil, palavra-passe, apagar conta."""
import json
from datetime import datetime

from flask import Blueprint, Response, current_app, abort, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from areas import clean_place, match_area
from constants import AREA_GROUPS, OCCUPATIONS, POPULAR_AREAS, PROVINCES
from db import get_db
from models import message_notifications, notifications, project_cards
from security import (current_user, delete_upload, log_action, login_required, pending_message, save_upload,
                      send_email, verify_csrf)
from utils import age_from, clean, password_problems, valid_phone

bp = Blueprint("dashboard", __name__, url_prefix="/painel")


@bp.route("/")
@login_required
def index():
    user = current_user()
    db = get_db()
    if user["role"] == "admin":
        return _staff_account(user, db)
    return render_template("dashboard/index.html", age_from=age_from, **_account_ctx(user, db, request.args.get("tab")))


ACTIVITY = {"recebidos": "Pedidos recebidos", "enviados": "Pedidos enviados", "gostos": "Gostos guardados"}


@bp.route("/atividade/<kind>")
@login_required
def activity(kind):
    """Páginas abertas a partir do menu: só a lista pedida, sem o perfil à volta."""
    user = current_user()
    if kind not in ACTIVITY or user["role"] == "admin":
        abort(404)
    ctx = _account_ctx(user, get_db(), kind)
    title = ACTIVITY[kind]
    if kind == "recebidos" and user["role"] != "jovem":
        title = "Candidaturas recebidas"
    elif kind == "enviados":
        title = "Candidaturas enviadas" if user["role"] == "jovem" else "Contactos pedidos"
    return render_template("dashboard/index.html", age_from=age_from, standalone=True, page_title=title, **ctx)


def _account_ctx(user, db, tab):
    from models import follow_counts
    ctx = {"pending": pending_message(user) if user["status"] != "ativa" else None, "follows": follow_counts(user["id"])}

    # Projetos/anúncios de que sou membro (jovens: projetos; organizações e investidores: oportunidades)
    ctx["projects"] = project_cards(
        "p.id IN (SELECT project_id FROM project_members WHERE user_id = ?)", (user["id"],), "p.updated_at DESC")
    # Pedidos recebidos nos meus projetos/oportunidades
    ctx["contacts"] = db.execute(
        """SELECT c.*, p.title, p.category, u.full_name AS sender_name, u.role AS sender_role, u.email AS sender_email,
                  u.phone AS sender_phone, u.province AS sender_province, ip.company
           FROM contact_requests c JOIN projects p ON p.id = c.project_id JOIN users u ON u.id = c.sender_id
           LEFT JOIN investor_profiles ip ON ip.user_id = u.id
           WHERE p.author_id = ? ORDER BY c.status = 'pendente' DESC, c.created_at DESC""",
        (user["id"],)).fetchall()
    # Pedidos que eu enviei (investidores: contactos; jovens: candidaturas)
    ctx["sent"] = db.execute(
        """SELECT c.*, p.title, p.id AS pid, p.category, p.deadline, u.full_name AS author_name, u.email AS author_email,
                  u.phone AS author_phone, u.birth_date AS author_birth,
                  g.name AS guardian_name, g.contact AS guardian_contact
           FROM contact_requests c JOIN projects p ON p.id = c.project_id JOIN users u ON u.id = p.author_id
           LEFT JOIN guardians g ON g.user_id = u.id AND g.approved_at IS NOT NULL
           WHERE c.sender_id = ? ORDER BY c.created_at DESC""", (user["id"],)).fetchall()
    ctx["totals"] = {
        "views": sum(p["views"] for p in ctx["projects"]),
        "likes": sum(p["like_count"] for p in ctx["projects"]),
        "contacts": len(ctx["contacts"]),
        "pending": sum(1 for c in ctx["contacts"] if c["status"] == "pendente"),
    }
    tabs = ["publicacoes", "guardados", "recebidos", "enviados", "gostos"] + (["membros"] if user["role"] == "instituicao" else [])
    ctx["tab"] = tab if tab in tabs else "publicacoes"
    ctx["tabs"] = tabs
    ctx["saved"] = project_cards(
        "p.status = 'aprovado' AND p.id IN (SELECT project_id FROM saved_posts WHERE user_id = ?)", (user["id"],),
        order="(SELECT created_at FROM saved_posts s WHERE s.project_id = p.id AND s.user_id = %d) DESC" % user["id"])
    ctx["favorites"] = project_cards(
        "p.status = 'aprovado' AND p.id IN (SELECT project_id FROM likes WHERE user_id = ?)", (user["id"],))
    if user["role"] == "investidor":
        ctx["profile"] = db.execute("SELECT * FROM investor_profiles WHERE user_id = ?", (user["id"],)).fetchone()
    elif user["role"] == "instituicao":
        ctx["institution"] = db.execute("SELECT * FROM institutions WHERE id = ?", (user["institution_id"],)).fetchone()
        ctx["org_projects"] = project_cards("p.status = 'aprovado' AND p.institution_id = ?",
                                            (user["institution_id"] or -1,))
        ctx["members"] = db.execute(
            "SELECT id, full_name, province, occupation FROM users WHERE institution_id = ? AND role = 'jovem' AND status = 'ativa' ORDER BY full_name",
            (user["institution_id"] or -1,)).fetchall()
    return ctx


def _staff_account(user, db):
    """Conta da equipa: igual a um perfil (foto e nome) com o resumo do trabalho feito."""
    mine = lambda codes: db.execute(
        f"SELECT COUNT(*) FROM audit_log WHERE user_id = ? AND action IN ({','.join('?' * len(codes))})",
        (user["id"], *codes)).fetchone()[0]
    stats = {
        "decisions": mine(("PROJECT_APPROVE", "PROJECT_REJECT", "PROJECT_ARCHIVE")),
        "accounts": mine(("USER_APPROVE", "USER_VERIFY", "USER_SUSPEND", "USER_REACTIVATE")),
        "reports": mine(("REPORT_DISMISS", "COMMENT_DELETE")),
    }
    recent = db.execute(
        """SELECT action, details, created_at FROM audit_log WHERE user_id = ?
           AND action NOT IN ('LOGIN_SUCCESS', 'LOGOUT', 'LOGIN_FAILED') ORDER BY id DESC LIMIT 8""",
        (user["id"],)).fetchall()
    last_login = db.execute(
        "SELECT created_at FROM audit_log WHERE user_id = ? AND action = 'LOGIN_SUCCESS' ORDER BY id DESC LIMIT 1 OFFSET 1",
        (user["id"],)).fetchone()
    return render_template("dashboard/staff.html", stats=stats, recent=recent,
                           last_login=last_login["created_at"] if last_login else None)


@bp.route("/contactos/<int:contact_id>", methods=["POST"])
@login_required
def answer_contact(contact_id):
    verify_csrf()
    user = current_user()
    db = get_db()
    c = db.execute(
        "SELECT c.*, p.author_id FROM contact_requests c JOIN projects p ON p.id = c.project_id WHERE c.id = ?",
        (contact_id,)).fetchone()
    if not c:
        abort(404)
    if c["author_id"] != user["id"]:  # S6: só o autor do projeto responde
        abort(403)
    decision = request.form.get("decision")
    if decision not in ("aceite", "recusado") or c["status"] != "pendente":
        abort(400)
    db.execute("UPDATE contact_requests SET status = ?, answered_at = CURRENT_TIMESTAMP WHERE id = ?",
               (decision, contact_id))
    db.commit()
    log_action(user["id"], "CONTACT_" + decision.upper(), f"Pedido {contact_id}")
    sender = db.execute(
        """SELECT u.email, u.notify_answers, p.title, p.id AS pid FROM contact_requests c
           JOIN users u ON u.id = c.sender_id JOIN projects p ON p.id = c.project_id WHERE c.id = ?""",
        (contact_id,)).fetchone()
    if decision == "aceite":
        _tell_guardian(user, contact_id)
    if sender and sender["notify_answers"]:
        send_email(sender["email"], f"Tens uma resposta sobre «{sender['title']}» — Expo Empodera+",
                   current_app.config["BASE_URL"].rstrip("/") + url_for("dashboard.index", tab="enviados"), show_link=False,
                   intro=f"Responderam ao teu pedido sobre «{sender['title']}». Abre a tua conta para ver a resposta.",
                   button="Ver resposta")
    flash("Pedido aceite: o contacto passou a ver os teus dados." if decision == "aceite" else "Pedido recusado.",
          "success" if decision == "aceite" else "info")
    return redirect(url_for("dashboard.index") + "#contactos")


def _tell_guardian(author, contact_id):
    """Autor menor aceitou um pedido: o encarregado recebe os dados de quem pediu e fala com ele.
    Assim a ligação faz-se entre as famílias e as organizações, sem esperar pela equipa."""
    if (age_from(author["birth_date"]) or 99) >= 18:
        return
    db = get_db()
    g = db.execute("SELECT name, contact FROM guardians WHERE user_id = ? AND approved_at IS NOT NULL",
                   (author["id"],)).fetchone()
    who = db.execute(
        """SELECT u.full_name, u.email, u.phone, p.title, c.message,
                  COALESCE(i.name, ip.company) AS org
           FROM contact_requests c JOIN users u ON u.id = c.sender_id JOIN projects p ON p.id = c.project_id
           LEFT JOIN institutions i ON i.user_id = u.id LEFT JOIN investor_profiles ip ON ip.user_id = u.id
           WHERE c.id = ?""", (contact_id,)).fetchone()
    if not g or not who:
        return
    org = f" ({who['org']})" if who["org"] and who["org"] != who["full_name"] else ""
    phone = f" · telefone {who['phone']}" if who["phone"] else ""
    send_email(g["contact"], f"{author['full_name'].split()[0]} aceitou um contacto sobre «{who['title']}» — Expo Empodera+",
               "mailto:" + who["email"], show_link=False,
               heading="Um pedido de contacto foi aceite",
               intro=(f"Olá {g['name'].split()[0]}. {author['full_name']} aceitou o pedido de {who['full_name']}{org} "
                      f"sobre «{who['title']}». Como é menor, os dados de contacto foram partilhados contigo e não com ele/ela. "
                      f"Contacto: {who['email']}{phone}. Mensagem: «{who['message']}»"),
               button="Responder por email")


@bp.route("/foto", methods=["POST"])
@login_required
def photo():
    """Trocar a foto de perfil (círculo) ou a capa logo a partir do perfil, sem passar pela página de edição."""
    verify_csrf()
    user = current_user()
    kind = request.form.get("kind")
    if kind not in ("avatar", "cover"):
        abort(400)
    try:
        _, stored = save_upload(request.files.get("photo"), "image")
    except ValueError as exc:
        flash(f"{exc} Escolhe uma foto JPG, PNG ou WebP.", "danger")
        return redirect(url_for("dashboard.index"))
    db = get_db()
    db.execute(f"UPDATE users SET {kind} = ? WHERE id = ?", (stored, user["id"]))  # kind só pode ser avatar ou cover
    db.commit()
    delete_upload(user[kind])
    log_action(user["id"], "PROFILE_PHOTO" if kind == "avatar" else "PROFILE_COVER", "")
    flash("Foto de perfil atualizada." if kind == "avatar" else "Foto de capa atualizada.", "success")
    return redirect(url_for("dashboard.index"))


@bp.route("/perfil", methods=["GET", "POST"])
@login_required
def profile():
    user = current_user()
    db = get_db()
    if request.method == "POST":
        verify_csrf()
        form = request.form
        errors = {}
        name = clean(form.get("full_name"), 120)
        phone = clean(form.get("phone"), 20)
        if len(name) < 3:
            errors["full_name"] = "Indica o nome completo."
        if phone and not valid_phone(phone):
            errors["phone"] = "Telefone inválido. Usa 9 a 16 dígitos, ex.: +244 923 000 000."
        if form.get("province") not in PROVINCES:
            errors["province"] = "Escolhe a província."
        occupation = (form.get("occupation") or None) if user["role"] == "jovem" else None
        if occupation and occupation not in OCCUPATIONS:
            errors["occupation"] = "Escolhe uma ocupação da lista."
        if errors:
            investor = db.execute("SELECT * FROM investor_profiles WHERE user_id = ?", (user["id"],)).fetchone()
            return render_template("dashboard/profile.html", investor=investor, errors=errors, form=form, **_svc_ctx(user)), 400
        else:
            db.execute(
                "UPDATE users SET full_name = ?, phone = ?, province = ?, occupation = ?, interest_area = ?, bio = ? WHERE id = ?",
                (name, phone, form["province"], occupation,
                 clean(form.get("interest_area"), 120) if user["role"] != "jovem" else user["interest_area"],
                 clean(form.get("bio"), 600), user["id"]))
            if user["role"] == "jovem":
                problem = _save_service(user, form, db)
                if problem:
                    db.rollback()
                    investor = None
                    return render_template("dashboard/profile.html", investor=investor, errors=problem, form=form,
                                           **_svc_ctx(user)), 400
            if user["role"] == "investidor":
                db.execute("UPDATE investor_profiles SET position = ?, sectors = ? WHERE user_id = ?",
                           (clean(form.get("position"), 100), clean(form.get("sectors"), 200), user["id"]))
            photo = request.files.get("avatar")
            if form.get("remove_avatar") == "1" and user["avatar"]:
                delete_upload(user["avatar"])
                db.execute("UPDATE users SET avatar = NULL WHERE id = ?", (user["id"],))
            elif photo and photo.filename:
                try:
                    _, stored = save_upload(photo, "image")
                except ValueError as exc:
                    db.commit()
                    investor = db.execute("SELECT * FROM investor_profiles WHERE user_id = ?", (user["id"],)).fetchone()
                    return render_template("dashboard/profile.html", investor=investor, form=form, **_svc_ctx(user),
                                           errors={"avatar": str(exc) + " Escolhe uma foto JPG, PNG ou WebP."}), 400
                else:
                    db.execute("UPDATE users SET avatar = ? WHERE id = ?", (stored, user["id"]))
                    delete_upload(user["avatar"])
            cover = request.files.get("cover")
            if form.get("remove_cover") == "1" and user["cover"]:
                delete_upload(user["cover"])
                db.execute("UPDATE users SET cover = NULL WHERE id = ?", (user["id"],))
            elif cover and cover.filename:
                try:
                    _, stored_cover = save_upload(cover, "image")
                except ValueError as exc:
                    db.commit()
                    investor = db.execute("SELECT * FROM investor_profiles WHERE user_id = ?", (user["id"],)).fetchone()
                    return render_template("dashboard/profile.html", investor=investor, form=form, **_svc_ctx(user),
                                           errors={"cover": str(exc) + " Escolhe uma foto JPG, PNG ou WebP."}), 400
                else:
                    db.execute("UPDATE users SET cover = ? WHERE id = ?", (stored_cover, user["id"]))
                    delete_upload(user["cover"])
            db.commit()
            log_action(user["id"], "PROFILE_UPDATE", "")
            flash("Perfil atualizado.", "success")
            # volta ao perfil, onde se vê o que mudou
            return redirect(url_for("dashboard.index"))
    investor = db.execute("SELECT * FROM investor_profiles WHERE user_id = ?", (user["id"],)).fetchone()
    return render_template("dashboard/profile.html", investor=investor, **_svc_ctx(user))


def _svc_ctx(user):
    age = age_from(user["birth_date"])
    return {"area_groups": AREA_GROUPS, "popular_areas": POPULAR_AREAS,
            "svc_photos": [p for p in (user["service_photos"] or "").split(",") if p],
            "is_minor": age is not None and age < 18}


def _save_service(user, form, db):
    """Área, município, serviço e fotos do trabalho (pesquisa de profissionais). Devolve um erro ou None."""
    area = match_area(form.get("area")) or None
    keep = [p for p in (user["service_photos"] or "").split(",") if p]
    drop = set(form.getlist("remove_photo"))
    new = [f for f in request.files.getlist("service_photos") if f and f.filename][:max(0, 6 - len(keep) + len(drop & set(keep)))]
    stored = []
    for f in new:
        try:
            stored.append(save_upload(f, "image")[1])
        except ValueError as exc:
            for st in stored:
                delete_upload(st)
            return {"service_photos": str(exc) + " Usa fotos JPG, PNG ou WebP."}
    for p in keep:
        if p in drop:
            delete_upload(p)
    photos = ([p for p in keep if p not in drop] + stored)[:6]
    age = age_from(user["birth_date"])
    listed = 1 if form.get("in_directory") == "on" and (age is None or age >= 18) else 0
    db.execute("""UPDATE users SET area = ?, interest_area = ?, municipality = ?, service = ?, service_photos = ?,
                  in_directory = ? WHERE id = ?""",
               (area, area, clean_place(form.get("municipality")) or None, clean(form.get("service"), 300) or None,
                ",".join(photos) or None, listed, user["id"]))
    return None


@bp.route("/palavra-passe", methods=["POST"])
@login_required
def change_password():
    verify_csrf()
    user = current_user()
    # quem entrou com Google/Apple ainda não tem palavra-passe: cria uma sem pedir a atual
    if user["password_set"] and not check_password_hash(user["password_hash"], request.form.get("current", "")):
        return render_template("dashboard/security.html", errors={"current": "A palavra-passe atual está incorreta."}), 400
    problems = password_problems(request.form.get("password", ""), request.form.get("password2", ""))
    if problems:
        errs = {}
        for prob in problems:
            errs.setdefault("password2" if "coincidem" in prob else "password", prob)
        return render_template("dashboard/security.html", errors=errs), 400
    db = get_db()
    db.execute("UPDATE users SET password_hash = ?, password_set = 1, session_version = session_version + 1 WHERE id = ?",
               (generate_password_hash(request.form["password"]), user["id"]))
    db.commit()
    log_action(user["id"], "PASSWORD_CHANGE", "")
    session.clear()
    flash("Palavra-passe alterada. Inicia sessão de novo.", "success")
    return redirect(url_for("auth.login"))


@bp.route("/apagar-conta", methods=["POST"])
@login_required
def delete_account():
    verify_csrf()
    user = current_user()
    if user["role"] == "admin":
        abort(403)
    if not user["password_set"]:
        if clean(request.form.get("confirm"), 20).upper() != "ELIMINAR":
            return render_template("dashboard/privacy.html",
                                   errors={"del_confirm": "Escreve ELIMINAR para confirmar. A conta não foi eliminada."}), 400
    elif not check_password_hash(user["password_hash"], request.form.get("password", "")):
        return render_template("dashboard/privacy.html",
                               errors={"del_password": "Palavra-passe incorreta. A conta não foi eliminada."}), 400
    db = get_db()
    # Projetos deixam de aparecer logo; dados pessoais anonimizados (2.6)
    db.execute("UPDATE projects SET status = 'arquivado' WHERE author_id = ?", (user["id"],))
    delete_upload(user["avatar"])
    for p in (user["service_photos"] or "").split(","):
        if p:
            delete_upload(p)
    db.execute(
        """UPDATE users SET status = 'eliminada', deleted_at = CURRENT_TIMESTAMP, phone = NULL, bio = NULL, avatar = NULL,
               service = NULL, service_photos = NULL, in_directory = 0, session_version = session_version + 1 WHERE id = ?""", (user["id"],))
    db.execute("DELETE FROM oauth_accounts WHERE user_id = ?", (user["id"],))
    db.commit()
    log_action(user["id"], "ACCOUNT_DELETE", "")
    session.clear()
    flash("A tua conta foi eliminada. Os dados pessoais são apagados definitivamente ao fim de 30 dias.", "info")
    return redirect(url_for("main.home"))


# ------------------------------------------------------------------ Definições

@bp.route("/definicoes")
@login_required
def settings():
    return render_template("dashboard/settings.html")


@bp.route("/seguranca")
@login_required
def security():
    return render_template("dashboard/security.html")


@bp.route("/privacidade")
@login_required
def privacy_data():
    """Privacidade e dados: quem te vê ativo, descarregar os teus dados e eliminar a conta."""
    return render_template("dashboard/privacy.html")


@bp.route("/definicoes/notificacoes", methods=["POST"])
@login_required
def save_notifications():
    verify_csrf()
    user = current_user()
    contacts = 1 if request.form.get("notify_contacts") == "on" else 0
    answers = 1 if request.form.get("notify_answers") == "on" else 0
    db = get_db()
    db.execute("UPDATE users SET notify_contacts = ?, notify_answers = ? WHERE id = ?", (contacts, answers, user["id"]))
    db.commit()
    log_action(user["id"], "NOTIFY_PREFS", f"contactos={contacts} respostas={answers}")
    flash("Preferências de notificação guardadas.", "success")
    return redirect(url_for("dashboard.settings") + "#notificacoes")


@bp.route("/definicoes/atividade", methods=["POST"])
@login_required
def save_activity():
    verify_csrf()
    user = current_user()
    on = 1 if request.form.get("show_active") == "on" else 0
    db = get_db()
    db.execute("UPDATE users SET show_active = ? WHERE id = ?", (on, user["id"]))
    db.commit()
    log_action(user["id"], "ACTIVITY_STATUS", f"mostrar={on}")
    return redirect(url_for("dashboard.privacy_data"))


@bp.route("/definicoes/sessoes", methods=["POST"])
@login_required
def logout_others():
    verify_csrf()
    user = current_user()
    db = get_db()
    db.execute("UPDATE users SET session_version = session_version + 1 WHERE id = ?", (user["id"],))
    db.commit()
    # esta sessão continua válida; todas as outras deixam de o ser
    session["sv"] = db.execute("SELECT session_version FROM users WHERE id = ?", (user["id"],)).fetchone()[0]
    log_action(user["id"], "LOGOUT_OTHERS", "")
    flash("Terminámos a sessão em todos os outros dispositivos.", "success")
    return redirect(url_for("dashboard.security") + "#sessoes")


@bp.route("/definicoes/dados")
@login_required
def export_data():
    user = current_user()
    db = get_db()
    hidden = {"password_hash", "session_version"}
    data = {
        "exportado_em": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
        "conta": {k: user[k] for k in user.keys() if k not in hidden},
        "publicacoes": [dict(r) for r in db.execute(
            "SELECT id, title, category, subtype, summary, description, province, phase, status, views, deadline, "
            "apply_url, created_at, updated_at FROM projects WHERE author_id = ? ORDER BY id", (user["id"],)).fetchall()],
        "pedidos_enviados": [dict(r) for r in db.execute(
            "SELECT c.project_id, p.title, c.message, c.status, c.created_at, c.answered_at FROM contact_requests c "
            "JOIN projects p ON p.id = c.project_id WHERE c.sender_id = ? ORDER BY c.id", (user["id"],)).fetchall()],
        "pedidos_recebidos": [dict(r) for r in db.execute(
            "SELECT c.project_id, p.title, c.message, c.status, c.created_at, c.answered_at FROM contact_requests c "
            "JOIN projects p ON p.id = c.project_id WHERE p.author_id = ? ORDER BY c.id", (user["id"],)).fetchall()],
        "comentarios": [dict(r) for r in db.execute(
            "SELECT project_id, body, created_at FROM comments WHERE user_id = ? ORDER BY id", (user["id"],)).fetchall()],
    }
    log_action(user["id"], "DATA_EXPORT", "")
    body = json.dumps(data, ensure_ascii=False, indent=2, default=str)
    return Response(body, mimetype="application/json",
                    headers={"Content-Disposition": "attachment; filename=expo-empodera-os-meus-dados.json",
                             "Cache-Control": "no-store"})


@bp.route("/notificacoes")
@login_required
def notifications_page():
    user = current_user()
    db = get_db()
    last = db.execute("SELECT COALESCE(MAX(id), 0) FROM messages").fetchone()[0]
    items = sorted(notifications(user, limit=60) + message_notifications(user), key=lambda i: i["at"] or "", reverse=True)
    # abrir o sino é ver: o número desaparece logo, já nesta página
    db.execute("UPDATE users SET notif_seen_at = CURRENT_TIMESTAMP, notif_seen_msg = MAX(notif_seen_msg, ?) WHERE id = ?",
               (last, user["id"]))
    db.commit()
    g.unread = 0
    return render_template("dashboard/notifications.html", items=items)
