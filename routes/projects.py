"""Projetos: explorar, ver, publicar, editar, gostos, comentários, contactos, votos (Partes III e IV)."""
import math
import re
import sqlite3
from datetime import date
from pathlib import Path

from flask import (Blueprint, abort, current_app, flash, jsonify, redirect, render_template, request,
                   send_from_directory, url_for)

from constants import (CATEGORIES, EXPOS, ROLE_LABELS, LOOKING_FOR, MAX_IMAGES, OPPORTUNITY, PHASES, PROVINCES,
                       POST_REPORT_REASONS, ALLOWED_VIDEO_EXT, MAX_VIDEOS)
from db import get_db, get_setting
from imagesize import image_size
from models import approved_institutions, get_project, project_cards, project_images, project_members
from security import (can_edit_project, can_view_details, can_view_project, current_user, delete_upload,
                      is_member, log_action, media_kind, role_required, login_required, safe_back, save_upload, send_email, verify_csrf, field_errors_later)
from utils import age_from, clean, youtube_id

bp = Blueprint("projects", __name__)


def _load(project_id):
    project = get_project(project_id)
    if not project:
        abort(404)
    return project


# ------------------------------------------------------------------ Explorar

def _search(expo="", sub="", q="", phase="", prov="", order="recentes", page=1, aberta=False):
    """Pesquisa partilhada pela página Explorar e pelas páginas de cada Expo."""
    where, params = ["p.status = 'aprovado'"], []
    if q:
        where.append("(p.title LIKE ? OR p.summary LIKE ? OR u.full_name LIKE ?)")
        like = f"%{q}%"
        params += [like, like, like]
    if expo in EXPOS:
        where.append("p.category = ?")
        params.append(expo)
        if sub in EXPOS[expo]["subtypes"]:
            where.append("p.subtype = ?")
            params.append(sub)
    if phase in PHASES:
        where.append("p.phase = ?")
        params.append(phase)
    if prov in PROVINCES:
        where.append("p.province = ?")
        params.append(prov)
    if aberta:
        where.append("(p.deadline IS NULL OR p.deadline >= date('now'))")
    where_sql = " AND ".join(where)
    total = get_db().execute(
        f"SELECT COUNT(*) FROM projects p JOIN users u ON u.id = p.author_id WHERE {where_sql}", params
    ).fetchone()[0]
    per_page = current_app.config["PROJECTS_PER_PAGE"]
    pages = max(math.ceil(total / per_page), 1)
    page = min(max(page, 1), pages)
    order_sql = {
        "populares": "like_count DESC, p.views DESC",
        "vistos": "p.views DESC",
        "prazo": "p.deadline IS NULL, p.deadline ASC",
    }.get(order, "p.approved_at DESC, p.id DESC")
    rows = project_cards(where_sql, tuple(params), order_sql, per_page, (page - 1) * per_page)
    return rows, total, page, pages


@bp.route("/projetos")
def explore():
    f = {
        "q": clean(request.args.get("q"), 80),
        "categoria": request.args.get("categoria", ""),
        "fase": request.args.get("fase", ""),
        "provincia": request.args.get("provincia", ""),
        "ordem": request.args.get("ordem", "recentes"),
    }
    projects, total, page, pages = _search(f["categoria"], "", f["q"], f["fase"], f["provincia"], f["ordem"],
                                           request.args.get("pagina", 1, type=int))
    return render_template("projects/explore.html", projects=projects, total=total, page=page, pages=pages,
                           filters=f)


@bp.route("/expo/<slug>")
def expo(slug):
    """Todas as publicações de uma área, das mais recentes para as mais antigas."""
    if slug not in EXPOS:
        abort(404)
    per = 10
    page = max(1, request.args.get("pagina", 1, type=int))
    where = "p.status = 'aprovado' AND p.category = ?"
    if slug == OPPORTUNITY:
        where += " AND (p.deadline IS NULL OR p.deadline >= date('now'))"
    total = get_db().execute(f"SELECT COUNT(*) FROM projects p WHERE {where}", (slug,)).fetchone()[0]
    projects = project_cards(where, (slug,), "p.approved_at DESC, p.id DESC", limit=per, offset=(page - 1) * per)
    return render_template("projects/expo.html", slug=slug, expo=EXPOS[slug], projects=projects, total=total,
                           page=page, pages=max(1, math.ceil(total / per)))


# ------------------------------------------------------------------ Detalhe

@bp.route("/projetos/<int:project_id>")
def detail(project_id):
    user = current_user()
    project = _load(project_id)
    if not can_view_project(user, project):
        abort(404)  # não revelar que o projeto existe
    db = get_db()
    if project["status"] == "aprovado" and not (user and is_member(user["id"], project_id)):
        db.execute("UPDATE projects SET views = views + 1 WHERE id = ?", (project_id,))
        db.commit()

    comments = comment_thread(project_id, user)
    n_comments = _count(project_id)
    liked = voted = contact = None
    if user:
        liked = db.execute("SELECT 1 FROM likes WHERE user_id = ? AND project_id = ?", (user["id"], project_id)).fetchone()
        voted = db.execute("SELECT project_id FROM votes WHERE user_id = ? AND category = ?",
                           (user["id"], project["category"])).fetchone()
        contact = db.execute("SELECT * FROM contact_requests WHERE sender_id = ? AND project_id = ?",
                             (user["id"], project_id)).fetchone()
    author = db.execute("SELECT id, full_name, email, phone, province, occupation, birth_date, bio FROM users WHERE id = ?",
                        (project["author_id"],)).fetchone()
    institution = None
    if project["institution_id"]:
        institution = db.execute("SELECT name FROM institutions WHERE id = ?", (project["institution_id"],)).fetchone()

    show_contacts = bool(contact and contact["status"] == "aceite" and (age_from(author["birth_date"]) or 99) >= 18) \
        or (user and user["role"] == "admin")
    # Autor menor e pedido aceite: quem pediu fala com o encarregado de educação (que já recebeu os seus dados)
    guardian = None
    if contact and contact["status"] == "aceite" and not show_contacts:
        guardian = db.execute("SELECT name, contact FROM guardians WHERE user_id = ? AND approved_at IS NOT NULL",
                              (project["author_id"],)).fetchone()
    insp = None
    if user and user["role"] == "admin":
        from routes.admin import REJECT_REASONS
        insp = {
            "author": db.execute(
                """SELECT u.id, u.full_name, u.email, u.phone, u.role, u.status, u.avatar, u.created_at,
                          (SELECT COUNT(*) FROM projects p WHERE p.author_id = u.id AND p.status = 'aprovado') AS live_count
                   FROM users u WHERE u.id = ?""", (project["author_id"],)).fetchone(),
            "contacts": db.execute("SELECT COUNT(*) FROM contact_requests WHERE project_id = ?", (project_id,)).fetchone()[0],
            "votes": db.execute("SELECT COUNT(*) FROM votes WHERE project_id = ?", (project_id,)).fetchone()[0],
            "reported": sum(1 for c in comments if c["reported"]),
            "reasons": REJECT_REASONS,
        }
    return render_template(
        "projects/detail.html", project=project, images=project_images(project_id), insp=insp,
        members=project_members(project_id), comments=comments, n_comments=n_comments,
        cctx=comment_ctx(user, project), author=author, institution=institution,
        liked=liked, voted=voted, contact=contact, show_contacts=show_contacts, guardian=guardian,
        can_edit=can_edit_project(user, project), can_details=can_view_details(user, project),
        author_is_minor=(age_from(author["birth_date"]) or 99) < 18,
        voting_open=get_setting("voting_open") == "1", video_id=youtube_id(project["video_url"]),
        official_post=_official_author(project["author_id"]),
    )


# --------------------------------------------------------- Publicar / editar

def _form_values(form):
    looking = [v for v in form.getlist("looking_for") if v in LOOKING_FOR]
    return {
        "title": clean(form.get("title"), 80),
        "summary": clean(form.get("summary"), 2200),  # o texto da publicação, visível a todos
        "description": clean(form.get("description"), 8000),  # opcional: detalhes só para investidores
        "category": form.get("category", ""),
        "subtype": form.get("subtype", ""),
        "phase": form.get("phase", ""),
        "deadline": clean(form.get("deadline"), 10),
        "apply_url": clean(form.get("apply_url"), 300),
        "province": form.get("province", ""),
        "looking_for": ",".join(looking),
        "video_url": clean(form.get("video_url"), 200),
        "pdf_visibility": "investidores" if form.get("pdf_visibility") == "investidores" else "pedido",
        "institution_id": form.get("institution_id", ""),
    }


EMPTY_POST = "Escreve alguma coisa ou junta uma foto, um vídeo ou um PDF."


def allowed_expos(user):
    """Jovens publicam em todas as Expos menos Oportunidades; organizações e investidores publicam
    Oportunidades (e as organizações também na Expo Academia)."""
    if user["role"] == "admin":
        return list(EXPOS)
    if user["role"] == "jovem":
        return [k for k in EXPOS if k != OPPORTUNITY]
    if user["role"] == "instituicao":
        return [OPPORTUNITY, "academia"]
    return [OPPORTUNITY]


def _validate(values, user, has_files=False):
    """Nenhum campo é obrigatório: basta haver algum conteúdo (nome, texto, foto, vídeo ou PDF).
    O que faltar fica com um valor por defeito; só se recusa o que foi preenchido com erros."""
    errors = {}
    is_opp = values["category"] == OPPORTUNITY
    if not (values["title"] or values["summary"] or values["description"] or values["video_url"] or has_files):
        errors["title"] = EMPTY_POST
    if not values["category"]:
        values["category"] = allowed_expos(user)[0]
        is_opp = values["category"] == OPPORTUNITY
    if values["category"] not in allowed_expos(user):
        errors["category"] = "Escolhe onde publicar."
    elif values["subtype"] not in EXPOS[values["category"]]["subtypes"]:
        values["subtype"] = next(iter(EXPOS[values["category"]]["subtypes"]))
    if is_opp:
        values["phase"] = "aberta"
        if values["deadline"]:  # sem prazo, a oportunidade fica sempre aberta
            try:
                if date.fromisoformat(values["deadline"]) < date.today():
                    errors["deadline"] = "O prazo de candidatura já passou."
            except ValueError:
                errors["deadline"] = "Esta data não é válida."
        if values["apply_url"] and not values["apply_url"].startswith("https://"):
            errors["apply_url"] = "O link de candidatura tem de começar por https://"
    else:
        values["deadline"], values["apply_url"] = "", ""
        if values["phase"] not in PHASES:
            values["phase"] = "ideia"
    if values["province"] not in PROVINCES:
        values["province"] = user["province"] if user["province"] in PROVINCES else ""
    if values["video_url"] and not youtube_id(values["video_url"]):
        errors["video_url"] = "O link de vídeo tem de ser do YouTube."
    if not errors and not values["title"]:
        _auto_title(values, user)
    return errors


def _auto_title(values, user):
    """Sem nome: usa a primeira frase do texto (que sai do texto, para não aparecer duas vezes) ou um nome simples."""
    text = values["summary"].strip()
    m = re.match(r"(.{3,80}?)(?:[.!?…]+(?=\s|$)|\n|$)", text)
    if m:
        values["title"] = text[:m.end()].strip().rstrip(".")[:80]
        values["summary"] = text[m.end():].strip()
    else:
        kind = "Oportunidade" if values["category"] == OPPORTUNITY else "Ideia"
        values["title"] = f"{kind} de {user['full_name'].split()[0]}" if user["role"] == "jovem" else f"{kind} · {user['full_name']}"[:80]


def _sent_files():
    """Há fotos, vídeos ou PDF neste envio?"""
    return any(f and f.filename for f in request.files.getlist("images") + request.files.getlist("pdf"))


def _institution_id(raw):
    if not raw.isdigit():
        return None
    row = get_db().execute("SELECT id FROM institutions WHERE id = ? AND status = 'aprovada'", (int(raw),)).fetchone()
    return row["id"] if row else None


def _handle_files(project_id, existing_images):
    """Guarda imagens e PDF. Devolve lista de erros (não bloqueia o resto do formulário)."""
    db = get_db()
    errors = []
    new_images = [f for f in request.files.getlist("images") if f and f.filename]
    free = MAX_IMAGES - existing_images
    if len(new_images) > free:
        errors.append(f"Só podes ter {MAX_IMAGES} fotos e vídeos; foram ignorados {len(new_images) - free}.")
        new_images = new_images[:max(free, 0)]
    videos = db.execute("SELECT COUNT(*) FROM project_images WHERE project_id = ? AND kind = 'video'",
                        (project_id,)).fetchone()[0]
    pos = existing_images
    for f in new_images:
        is_video = media_kind(f) == "video"
        if is_video and videos >= MAX_VIDEOS:
            errors.append(f"Só podes ter {MAX_VIDEOS} vídeos por publicação.")
            continue
        try:
            original, stored = save_upload(f, "video" if is_video else "image")
            size = None if is_video else image_size(Path(current_app.config["UPLOAD_FOLDER"]) / stored)
            db.execute("INSERT INTO project_images (project_id, stored_name, original_name, position, kind, width, height) "
                       "VALUES (?, ?, ?, ?, ?, ?, ?)", (project_id, stored, original, pos, "video" if is_video else "image",
                                                       size[0] if size else None, size[1] if size else None))
            pos += 1
            videos += is_video
        except ValueError as e:
            errors.append(str(e))
    pdf = request.files.get("pdf")
    if pdf and pdf.filename:
        try:
            original, stored = save_upload(pdf, "pdf")
            old = db.execute("SELECT pdf_stored FROM projects WHERE id = ?", (project_id,)).fetchone()
            delete_upload(old["pdf_stored"])
            db.execute("UPDATE projects SET pdf_original = ?, pdf_stored = ? WHERE id = ?", (original, stored, project_id))
        except ValueError as e:
            errors.append(str(e))
    db.commit()
    return errors


@bp.route("/publicar", methods=["GET", "POST"])
@role_required("jovem", "instituicao", "investidor")
def create():
    user = current_user()
    if request.method == "POST":
        verify_csrf()
        values = _form_values(request.form)
        only_files = not (values["title"] or values["summary"] or values["description"] or values["video_url"])
        errors = _validate(values, user, has_files=_sent_files())
        if errors:
            return render_template("projects/form.html", values=values, project=None, images=[], errors=errors,
                                   institutions=approved_institutions(), expos=allowed_expos(user)), 400
        db = get_db()
        pid = db.execute(
            """INSERT INTO projects (author_id, institution_id, title, summary, description, category, subtype, phase,
                                     deadline, apply_url, province, looking_for, video_url, pdf_visibility, status,
                                     approved_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'aprovado', CURRENT_TIMESTAMP)""",
            (user["id"], _institution_id(values["institution_id"]), values["title"], values["summary"],
             values["description"], values["category"], values["subtype"], values["phase"],
             values["deadline"] or None, values["apply_url"] or None, values["province"],
             values["looking_for"], values["video_url"], values["pdf_visibility"]),
        ).lastrowid
        db.execute("INSERT INTO project_members (project_id, user_id) VALUES (?, ?)", (pid, user["id"]))
        db.commit()
        problems = _handle_files(pid, 0)
        if only_files and not db.execute("""SELECT 1 FROM projects p WHERE p.id = ? AND (p.pdf_stored IS NOT NULL
                OR EXISTS (SELECT 1 FROM project_images i WHERE i.project_id = p.id))""", (pid,)).fetchone():
            # só trazia ficheiros e nenhum serviu: não se publica uma página vazia
            db.execute("DELETE FROM projects WHERE id = ?", (pid,))
            db.commit()
            values["title"] = ""
            return render_template("projects/form.html", values=values, project=None, images=[],
                                   errors={"title": " ".join(problems) or EMPTY_POST},
                                   institutions=approved_institutions(), expos=allowed_expos(user)), 400
        for e in problems:
            flash(e, "warning")
        from topics_ai import tag_later
        tag_later(current_app._get_current_object(), pid)
        log_action(user["id"], "PROJECT_CREATE", f"Projeto {pid} (publicado)")
        flash("Publicado! Já está no Início para toda a gente ver.", "success")
        return redirect(url_for("main.home") + f"#p{pid}")

    expos = allowed_expos(user)
    pre = request.args.get("expo", "")
    values = {"province": user["province"], "pdf_visibility": "pedido", "phase": "ideia",
              "institution_id": str(user["institution_id"] or ""),
              "category": pre if pre in expos else (expos[0] if user["role"] != "jovem" else "")}
    return render_template("projects/form.html", values=values, project=None, images=[],
                           institutions=approved_institutions(), expos=expos)


@bp.route("/projetos/<int:project_id>/editar", methods=["GET", "POST"])
@role_required("jovem", "instituicao", "investidor", "admin")
def edit(project_id):
    user = current_user()
    project = _load(project_id)
    if not can_edit_project(user, project):
        abort(403)  # S6: IDOR
    images = project_images(project_id)

    if request.method == "POST":
        verify_csrf()
        values = _form_values(request.form)
        if not values["category"]:
            values["category"] = project["category"]
        errors = _validate(values, user, has_files=bool(images or project["pdf_stored"] or _sent_files()))
        if errors:
            return render_template("projects/form.html", values=values, project=project, images=images, errors=errors,
                                   members=project_members(project_id), institutions=approved_institutions(),
                                   expos=allowed_expos(user)), 400
        # quem edita a sua publicação mantém-na online; uma devolvida volta a aparecer.
        # Uma arquivada pela equipa continua arquivada (só a equipa a volta a publicar).
        if user["role"] == "admin" or project["status"] == "arquivado":
            status = project["status"]
        else:
            status = "aprovado"
        db = get_db()
        db.execute(
            """UPDATE projects SET title = ?, summary = ?, description = ?, category = ?, subtype = ?, phase = ?,
                   deadline = ?, apply_url = ?, province = ?,
                   looking_for = ?, video_url = ?, pdf_visibility = ?, institution_id = ?, status = ?,
                   reject_reason = CASE WHEN ? = 'aprovado' THEN NULL ELSE reject_reason END,
                   approved_at = CASE WHEN status != 'aprovado' AND ? = 'aprovado' THEN CURRENT_TIMESTAMP ELSE approved_at END,
                   updated_at = CURRENT_TIMESTAMP
               WHERE id = ?""",
            (values["title"], values["summary"], values["description"], values["category"], values["subtype"],
             values["phase"], values["deadline"] or None, values["apply_url"] or None,
             values["province"], values["looking_for"], values["video_url"], values["pdf_visibility"],
             _institution_id(values["institution_id"]), status, status, status, project_id),
        )
        db.commit()
        for e in _handle_files(project_id, len(images)):
            flash(e, "warning")
        db.execute("UPDATE projects SET topics_ai_at = NULL WHERE id = ?", (project_id,))  # o texto ou a foto mudou
        db.commit()
        from topics_ai import tag_later
        tag_later(current_app._get_current_object(), project_id)
        log_action(user["id"], "PROJECT_EDIT", f"Projeto {project_id} ({status})")
        flash("Alterações guardadas.", "success")
        return redirect(url_for("projects.detail", project_id=project_id))

    values = dict(project)
    values["institution_id"] = str(project["institution_id"] or "")
    values["deadline"] = values.get("deadline") or ""
    values["apply_url"] = values.get("apply_url") or ""
    expos = allowed_expos(user)
    if project["category"] not in expos:
        expos = expos + [project["category"]]
    return render_template("projects/form.html", values=values, project=project, images=images,
                           members=project_members(project_id), institutions=approved_institutions(), expos=expos)


@bp.route("/projetos/<int:project_id>/imagens/<int:image_id>/remover", methods=["POST"])
@role_required("jovem", "instituicao", "investidor", "admin")
def remove_image(project_id, image_id):
    verify_csrf()
    project = _load(project_id)
    if not can_edit_project(current_user(), project):
        abort(403)
    db = get_db()
    img = db.execute("SELECT * FROM project_images WHERE id = ? AND project_id = ?", (image_id, project_id)).fetchone()
    if not img:
        abort(404)
    delete_upload(img["stored_name"])
    db.execute("DELETE FROM project_images WHERE id = ?", (image_id,))
    db.commit()
    flash("Imagem removida.", "info")
    return redirect(url_for("projects.edit", project_id=project_id))


@bp.route("/projetos/<int:project_id>/membros", methods=["POST"])
@role_required("jovem", "instituicao", "investidor", "admin")
def add_member(project_id):
    verify_csrf()
    user = current_user()
    project = _load(project_id)
    if not can_edit_project(user, project):
        abort(403)
    email = clean(request.form.get("email"), 190).lower()
    db = get_db()
    member = db.execute("SELECT id FROM users WHERE email = ? AND role = 'jovem' AND status = 'ativa'", (email,)).fetchone()
    if not member:
        flash("Não encontrámos um jovem com conta ativa com esse email.", "warning")
    else:
        db.execute("INSERT OR IGNORE INTO project_members (project_id, user_id) VALUES (?, ?)", (project_id, member["id"]))
        db.commit()
        log_action(user["id"], "MEMBER_ADD", f"Projeto {project_id} + utilizador {member['id']}")
        flash("Membro adicionado à equipa.", "success")
    return redirect(url_for("projects.edit", project_id=project_id) + "#equipa")


@bp.route("/projetos/<int:project_id>/membros/<int:user_id>/remover", methods=["POST"])
@role_required("jovem", "instituicao", "investidor", "admin")
def remove_member(project_id, user_id):
    verify_csrf()
    user = current_user()
    project = _load(project_id)
    # Só o autor (ou admin) remove membros; o autor não pode ser removido
    if not (user["role"] == "admin" or user["id"] == project["author_id"]) or user_id == project["author_id"]:
        abort(403)
    db = get_db()
    db.execute("DELETE FROM project_members WHERE project_id = ? AND user_id = ?", (project_id, user_id))
    db.commit()
    flash("Membro removido.", "info")
    return redirect(url_for("projects.edit", project_id=project_id) + "#equipa")


@bp.route("/projetos/<int:project_id>/apagar", methods=["POST"])
@role_required("jovem", "instituicao", "investidor", "admin")
def delete(project_id):
    verify_csrf()
    user = current_user()
    project = _load(project_id)
    if not (user["role"] == "admin" or user["id"] == project["author_id"]):  # R3.2
        abort(403)
    db = get_db()
    for img in project_images(project_id):
        delete_upload(img["stored_name"])
    delete_upload(project["pdf_stored"])
    db.execute("DELETE FROM projects WHERE id = ?", (project_id,))
    db.commit()
    log_action(user["id"], "PROJECT_DELETE", f"Projeto {project_id}: {project['title']}")
    flash("Projeto apagado.", "info")
    return redirect(url_for("admin.projects" if user["role"] == "admin" else "dashboard.index"))


# ------------------------------------------------------------- Ficheiros

@bp.route("/media/<name>")
def media(name):
    """Imagens de projetos: servidas por rota, com verificação de visibilidade (S7)."""
    row = get_db().execute(
        """SELECT p.id, p.status FROM project_images i JOIN projects p ON p.id = i.project_id
           WHERE i.stored_name = ?""", (name,)).fetchone()
    if not row:
        # foto de um comentário: visível como o próprio comentário
        row = get_db().execute(
            """SELECT p.id, p.status FROM comments c JOIN projects p ON p.id = c.project_id
               WHERE c.image = ?""", (name,)).fetchone()
    if not row:
        abort(404)
    if row["status"] != "aprovado":
        user = current_user()
        if not user or not (user["role"] == "admin" or is_member(user["id"], row["id"])):
            abort(404)
    resp = send_from_directory(current_app.config["UPLOAD_FOLDER"], Path(name).name, max_age=86400)
    resp.headers["Content-Disposition"] = "inline"
    return resp


@bp.route("/avatar/<name>")
def avatar(name):
    """Fotos de perfil e de capa: só serve ficheiros que pertencem a uma conta ativa."""
    row = get_db().execute("SELECT status FROM users WHERE avatar = ? OR cover = ?",
                           (Path(name).name, Path(name).name)).fetchone()
    if not row or row["status"] in ("eliminada", "suspensa"):
        abort(404)
    from models import OFFICIAL_AVATAR
    if Path(name).name == OFFICIAL_AVATAR and not (Path(current_app.config["UPLOAD_FOLDER"]) / OFFICIAL_AVATAR).exists():
        return send_from_directory(Path(current_app.static_folder) / "img", "icon-512.png", max_age=86400)
    resp = send_from_directory(current_app.config["UPLOAD_FOLDER"], Path(name).name, max_age=86400)
    resp.headers["Content-Disposition"] = "inline"
    return resp


@bp.route("/projetos/<int:project_id>/plano.pdf")
@login_required
def plan_pdf(project_id):
    user = current_user()
    project = _load(project_id)
    if not project["pdf_stored"]:
        abort(404)
    if not can_view_project(user, project) or not can_view_details(user, project):
        abort(403)
    log_action(user["id"], "PDF_DOWNLOAD", f"Projeto {project_id}")
    return send_from_directory(current_app.config["UPLOAD_FOLDER"], project["pdf_stored"], as_attachment=True,
                               download_name=project["pdf_original"] or "plano.pdf")


# ------------------------------------------------------ Interações

def _approved_or_404(project_id):
    project = _load(project_id)
    if project["status"] != "aprovado":
        abort(404)
    return project


@bp.route("/projetos/<int:project_id>/gosto", methods=["POST"])
@role_required("jovem", "instituicao", "investidor")
def toggle_like(project_id):
    verify_csrf()
    _approved_or_404(project_id)
    uid = current_user()["id"]
    db = get_db()
    if db.execute("SELECT 1 FROM likes WHERE user_id = ? AND project_id = ?", (uid, project_id)).fetchone():
        db.execute("DELETE FROM likes WHERE user_id = ? AND project_id = ?", (uid, project_id))
    else:
        db.execute("INSERT INTO likes (user_id, project_id) VALUES (?, ?)", (uid, project_id))
    db.commit()
    if request.headers.get("X-Requested-With") == "fetch":
        liked = db.execute("SELECT 1 FROM likes WHERE user_id = ? AND project_id = ?", (uid, project_id)).fetchone()
        count = db.execute("SELECT COUNT(*) FROM likes WHERE project_id = ?", (project_id,)).fetchone()[0]
        return jsonify(liked=bool(liked), count=count)
    return redirect(safe_back(request.form.get("next"), url_for("projects.detail", project_id=project_id)))


COMMENT_ROLES = ("jovem", "instituicao", "investidor")
COMMENT_SELECT = """
    SELECT c.*, u.full_name, u.role, u.avatar, u.badge AS verified,
           (SELECT COUNT(*) FROM comment_likes cl WHERE cl.comment_id = c.id) AS likes,
           EXISTS(SELECT 1 FROM comment_likes cl WHERE cl.comment_id = c.id AND cl.user_id = ?) AS liked
    FROM comments c JOIN users u ON u.id = c.user_id
"""


def comment_ctx(user, project):
    """O que a pessoa pode fazer nos comentários desta publicação."""
    return {
        "u": user, "admin": bool(user) and user["role"] == "admin",
        "can_act": bool(user) and user["status"] == "ativa" and user["role"] in COMMENT_ROLES,
        "post_author": project["author_id"],
        "closed": _official_author(project["author_id"]),
    }


def _official_author(user_id):
    row = get_db().execute("SELECT official FROM users WHERE id = ?", (user_id,)).fetchone()
    return bool(row and row["official"])


def comment_thread(project_id, user):
    """Comentários de topo, cada um com as suas respostas (um nível, como no Instagram)."""
    rows = get_db().execute(COMMENT_SELECT + " WHERE c.project_id = ? ORDER BY c.created_at ASC, c.id ASC LIMIT 400",
                            (user["id"] if user else -1, project_id)).fetchall()
    tops, by_id = [], {}
    for r in rows:
        item = dict(r)
        item["replies"] = []
        by_id[r["id"]] = item
    for item in by_id.values():
        parent = by_id.get(item["parent_id"]) if item["parent_id"] else None
        if parent:
            parent["replies"].append(item)
        elif not item["parent_id"]:
            tops.append(item)
    return tops


def _one_comment(comment_id, user):
    row = get_db().execute(COMMENT_SELECT + " WHERE c.id = ?", (user["id"] if user else -1, comment_id)).fetchone()
    item = dict(row)
    item["replies"] = []
    return item


def _render_comment(item, user, project, reply=False):
    from flask import get_template_attribute
    citem = get_template_attribute("partials/comments.html", "citem")
    return str(citem(item, comment_ctx(user, project), reply))


def _count(project_id):
    return get_db().execute("SELECT COUNT(*) FROM comments WHERE project_id = ?", (project_id,)).fetchone()[0]


@bp.route("/projetos/<int:project_id>/comentar", methods=["POST"])
@role_required(*COMMENT_ROLES)
def comment(project_id):
    verify_csrf()
    project = _approved_or_404(project_id)
    user = current_user()
    db = get_db()
    wants_json = request.headers.get("X-Requested-With") == "fetch"
    if _official_author(project["author_id"]):  # a conta oficial não recebe comentários
        if wants_json:
            return jsonify(error="As publicações oficiais não recebem comentários."), 403
        abort(403)
    body = clean(request.form.get("body"), 500)
    photo = request.files.get("image")
    has_photo = bool(photo and photo.filename)

    # resposta: fica sempre presa ao comentário de topo
    parent_id = None
    raw_parent = request.form.get("parent_id", "")
    if raw_parent.isdigit():
        parent = db.execute("SELECT id, parent_id FROM comments WHERE id = ? AND project_id = ?",
                            (int(raw_parent), project_id)).fetchone()
        if parent:
            parent_id = parent["parent_id"] or parent["id"]

    def fail(msg):
        if wants_json:
            return jsonify(error=msg), 400
        field_errors_later({"body": msg})
        return redirect(url_for("projects.detail", project_id=project_id) + "#comentarios")

    if len(body) < 1 and not has_photo:
        return fail("Escreve um comentário ou junta uma foto.")
    stored = None
    if has_photo:
        try:
            _, stored = save_upload(photo, "image")
        except ValueError as e:
            return fail(str(e))
    cur = db.execute("INSERT INTO comments (project_id, user_id, body, parent_id, image) VALUES (?, ?, ?, ?, ?)",
                     (project_id, user["id"], body, parent_id, stored))
    db.commit()
    if wants_json:
        item = _one_comment(cur.lastrowid, user)
        return jsonify(html=_render_comment(item, user, project, reply=bool(parent_id)), parent_id=parent_id,
                       id=cur.lastrowid, count=_count(project_id))
    return redirect(url_for("projects.detail", project_id=project_id) + f"#c{cur.lastrowid}")


@bp.route("/projetos/<int:project_id>/guardar", methods=["POST"])
@login_required
def toggle_save(project_id):
    """Guardar uma publicação para ver mais tarde (só tu vês o que guardaste)."""
    verify_csrf()
    user = current_user()
    project = _load(project_id)
    if not can_view_project(user, project):
        abort(404)
    db = get_db()
    on = db.execute("SELECT 1 FROM saved_posts WHERE user_id = ? AND project_id = ?", (user["id"], project_id)).fetchone()
    if on:
        db.execute("DELETE FROM saved_posts WHERE user_id = ? AND project_id = ?", (user["id"], project_id))
    else:
        db.execute("INSERT OR IGNORE INTO saved_posts (user_id, project_id) VALUES (?, ?)", (user["id"], project_id))
    db.commit()
    if request.headers.get("X-Requested-With") == "fetch":
        return jsonify(saved=not on)
    return redirect(safe_back(request.form.get("next"), url_for("projects.detail", project_id=project_id)))


@bp.route("/projetos/<int:project_id>/ecra")
def reel(project_id):
    """Uma publicação em ecrã inteiro (como no Instagram): foto ou vídeo a ocupar o ecrã, gostos, comentários e partilha."""
    user = current_user()
    project = _load(project_id)
    if not can_view_project(user, project):
        abort(404)
    card = get_project(project_id)
    if not card:
        abort(404)
    db = get_db()
    if project["status"] == "aprovado" and not (user and is_member(user["id"], project_id)):
        db.execute("UPDATE projects SET views = views + 1 WHERE id = ?", (project_id,))
        db.commit()
    return render_template("projects/_reel.html", p=card)


@bp.route("/projetos/<int:project_id>/comentarios")
def comments_json(project_id):
    """Comentários para a folha que abre no feed (o mesmo desenho da página da publicação)."""
    project = _approved_or_404(project_id)
    user = current_user()
    from flask import get_template_attribute
    thread = get_template_attribute("partials/comments.html", "thread")
    items = comment_thread(project_id, user)
    ctx = comment_ctx(user, project)
    return jsonify(
        title=project["title"], count=_count(project_id), html=str(thread(items, ctx)),
        can_comment=ctx["can_act"],
        login_url=url_for("auth.login", next=url_for("projects.detail", project_id=project_id)),
        post_url=url_for("projects.comment", project_id=project_id),
    )


@bp.route("/comentarios/<int:comment_id>/editar", methods=["POST"])
@role_required(*COMMENT_ROLES)
def edit_comment(comment_id):
    """Só quem escreveu o comentário o pode editar."""
    verify_csrf()
    user = current_user()
    db = get_db()
    c = db.execute("SELECT * FROM comments WHERE id = ?", (comment_id,)).fetchone()
    if not c:
        abort(404)
    if c["user_id"] != user["id"]:
        abort(403)
    body = clean(request.form.get("body"), 500)
    if not body and not c["image"]:
        return jsonify(error="Escreve um comentário."), 400
    if body != c["body"]:
        db.execute("UPDATE comments SET body = ?, edited_at = CURRENT_TIMESTAMP WHERE id = ?", (body, comment_id))
        db.commit()
        log_action(user["id"], "COMMENT_EDIT", f"Comentário {comment_id}")
    project = _load(c["project_id"])
    item = _one_comment(comment_id, user)
    if request.headers.get("X-Requested-With") == "fetch":
        return jsonify(html=_render_comment(item, user, project, reply=bool(c["parent_id"])))
    return redirect(url_for("projects.detail", project_id=c["project_id"]) + f"#c{comment_id}")


@bp.route("/comentarios/<int:comment_id>/gosto", methods=["POST"])
@role_required(*COMMENT_ROLES)
def like_comment(comment_id):
    verify_csrf()
    user = current_user()
    db = get_db()
    c = db.execute("SELECT c.project_id FROM comments c JOIN projects p ON p.id = c.project_id "
                   "WHERE c.id = ? AND p.status = 'aprovado'", (comment_id,)).fetchone()
    if not c:
        abort(404)
    on = db.execute("SELECT 1 FROM comment_likes WHERE user_id = ? AND comment_id = ?", (user["id"], comment_id)).fetchone()
    if on:
        db.execute("DELETE FROM comment_likes WHERE user_id = ? AND comment_id = ?", (user["id"], comment_id))
    else:
        db.execute("INSERT OR IGNORE INTO comment_likes (user_id, comment_id) VALUES (?, ?)", (user["id"], comment_id))
    db.commit()
    n = db.execute("SELECT COUNT(*) FROM comment_likes WHERE comment_id = ?", (comment_id,)).fetchone()[0]
    if request.headers.get("X-Requested-With") == "fetch":
        return jsonify(liked=not on, count=n)
    return redirect(url_for("projects.detail", project_id=c["project_id"]) + f"#c{comment_id}")


@bp.route("/comentarios/<int:comment_id>/apagar", methods=["POST"])
@login_required
def delete_comment(comment_id):
    verify_csrf()
    user = current_user()
    db = get_db()
    c = db.execute("SELECT c.*, p.author_id FROM comments c JOIN projects p ON p.id = c.project_id WHERE c.id = ?",
                   (comment_id,)).fetchone()
    if not c:
        abort(404)
    if not (user["role"] == "admin" or user["id"] in (c["user_id"], c["author_id"])):
        abort(403)
    photos = [r[0] for r in db.execute("SELECT image FROM comments WHERE (id = ? OR parent_id = ?) AND image IS NOT NULL",
                                       (comment_id, comment_id))]
    db.execute("DELETE FROM comments WHERE parent_id = ?", (comment_id,))
    db.execute("DELETE FROM comments WHERE id = ?", (comment_id,))
    db.commit()
    for name in photos:
        delete_upload(name)
    log_action(user["id"], "COMMENT_DELETE", f"Comentário {comment_id}")
    if request.headers.get("X-Requested-With") == "fetch":
        return jsonify(ok=True, count=_count(c["project_id"]))
    flash("Comentário apagado.", "info")
    return redirect(safe_back(request.form.get("back"), url_for("projects.detail", project_id=c["project_id"])))


@bp.route("/comentarios/<int:comment_id>/denunciar", methods=["POST"])
@login_required
def report_comment(comment_id):
    verify_csrf()
    db = get_db()
    c = db.execute("SELECT project_id FROM comments WHERE id = ?", (comment_id,)).fetchone()
    if not c:
        abort(404)
    db.execute("UPDATE comments SET reported = 1 WHERE id = ?", (comment_id,))
    db.commit()
    flash("Obrigado. A equipa vai analisar o comentário.", "info")
    return redirect(url_for("projects.detail", project_id=c["project_id"]) + "#comentarios")


@bp.route("/projetos/<int:project_id>/denunciar", methods=["GET", "POST"])
@role_required("jovem", "investidor", "instituicao")
def report_post(project_id):
    """Denunciar uma publicação: a equipa recebe e decide."""
    user = current_user()
    project = _approved_or_404(project_id)
    if project["author_id"] == user["id"]:
        abort(400)
    db = get_db()
    already = db.execute("SELECT 1 FROM post_reports WHERE project_id = ? AND reporter_id = ? AND status = 'aberta'",
                         (project_id, user["id"])).fetchone()
    errors = {}
    if request.method == "POST":
        verify_csrf()
        reason = request.form.get("reason", "")
        note = clean(request.form.get("note"), 300)
        if reason not in POST_REPORT_REASONS:
            errors["reason"] = "Escolhe o motivo da denúncia."
        elif reason == "outro" and len(note) < 5:
            errors["note"] = "Explica em poucas palavras o que se passa."
        if not errors:
            if not already:
                db.execute("INSERT INTO post_reports (project_id, reporter_id, reason, note) VALUES (?, ?, ?, ?)",
                           (project_id, user["id"], reason, note or None))
                db.commit()
                log_action(user["id"], "POST_REPORT", f"Projeto {project_id}: {reason}")
            flash("Obrigado. A equipa Expo Empodera+ vai analisar a publicação.", "success")
            return redirect(url_for("projects.detail", project_id=project_id))
    return render_template("projects/report.html", project=project, reasons=POST_REPORT_REASONS,
                           already=already, errors=errors, values=request.form)


@bp.route("/projetos/<int:project_id>/contactar", methods=["POST"])
@role_required("jovem", "investidor", "instituicao")
def request_contact(project_id):
    verify_csrf()
    user = current_user()
    project = _approved_or_404(project_id)
    if _official_author(project["author_id"]):
        abort(403)
    is_opp = project["category"] == OPPORTUNITY
    # Jovens candidatam-se a Oportunidades; investidores e organizações contactam projetos
    if (user["role"] == "jovem") != is_opp:
        abort(403)
    if is_opp and is_member(user["id"], project_id):
        abort(403)
    db = get_db()
    # Autores menores: o pedido chega ao jovem e, se ele aceitar, os dados vão para o encarregado de educação
    # (nunca os do menor). Não depende de ninguém da equipa.
    message = clean(request.form.get("message"), 500)
    if len(message) < 20:
        field_errors_later({"message": "Escreve pelo menos 20 caracteres a explicar o teu interesse."})
        return redirect(url_for("projects.detail", project_id=project_id) + "#contacto")
    today = db.execute(
        "SELECT COUNT(*) FROM contact_requests WHERE sender_id = ? AND created_at > datetime('now', '-1 day')",
        (user["id"],)).fetchone()[0]
    if today >= current_app.config["CONTACTS_PER_DAY"]:
        flash("Atingiste o limite de pedidos de contacto por dia.", "warning")
        return redirect(url_for("projects.detail", project_id=project_id))
    try:
        db.execute("INSERT INTO contact_requests (sender_id, project_id, message) VALUES (?, ?, ?)",
                   (user["id"], project_id, message))
        db.commit()
    except sqlite3.IntegrityError:
        flash("Já enviaste um pedido de contacto a este projeto.", "info")
        return redirect(url_for("projects.detail", project_id=project_id))
    log_action(user["id"], "CONTACT_REQUEST", f"Projeto {project_id}")
    author = db.execute(
        """SELECT u.email, u.notify_contacts, u.status, p.title FROM projects p JOIN users u ON u.id = p.author_id
           WHERE p.id = ?""", (project_id,)).fetchone()
    if author and author["notify_contacts"] and author["status"] == "ativa":
        send_email(author["email"],
                   ("Nova candidatura" if is_opp else "Novo pedido de contacto") + f" — «{author['title']}»",
                   current_app.config["BASE_URL"].rstrip("/") + url_for("dashboard.index", tab="recebidos"), show_link=False,
                   intro=("Um jovem candidatou-se à tua oportunidade" if is_opp else "Alguém quer falar contigo sobre o teu projeto")
                         + f" «{author['title']}». Abre a tua conta para aceitar ou recusar.",
                   button="Ver pedido")
    flash("Candidatura enviada. A entidade responde no painel dela." if is_opp
          else "Pedido enviado. O jovem vai responder no painel dele.", "success")
    return redirect(url_for("projects.detail", project_id=project_id) + "#contacto")


@bp.route("/projetos/<int:project_id>/votar", methods=["POST"])
@role_required("jovem")
def vote(project_id):
    verify_csrf()
    user = current_user()
    project = _approved_or_404(project_id)
    if get_setting("voting_open") != "1":
        flash("A votação do público não está aberta.", "warning")
    elif is_member(user["id"], project_id):
        flash("Não podes votar no teu próprio projeto.", "warning")
    else:
        db = get_db()
        try:
            db.execute("INSERT INTO votes (user_id, project_id, category) VALUES (?, ?, ?)",
                       (user["id"], project_id, project["category"]))
            db.commit()
            log_action(user["id"], "VOTE", f"Projeto {project_id} ({project['category']})")
            flash("Voto registado. Obrigado!", "success")
        except sqlite3.IntegrityError:  # R4.3
            flash("Já votaste nesta categoria.", "info")
    return redirect(url_for("projects.detail", project_id=project_id))
