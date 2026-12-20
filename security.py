"""Segurança: CSRF, sessão, permissões, uploads, auditoria e cabeçalhos HTTP.

Cada função indica a regra do guia que cumpre (S1–S11, R2.x, R3.x).
"""
import hmac
import secrets
from functools import wraps
from pathlib import Path
from uuid import uuid4

from flask import abort, current_app, flash, g, redirect, request, session, url_for
from werkzeug.utils import secure_filename

from constants import ALLOWED_AUDIO_EXT, ALLOWED_IMAGE_EXT, ALLOWED_PDF_EXT, ALLOWED_VIDEO_EXT
from db import get_db


# --------------------------------------------------------------------- CSRF (S4)

def get_csrf_token():
    token = session.get("csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["csrf_token"] = token
    return token


def verify_csrf():
    supplied = request.form.get("csrf_token", "")
    expected = session.get("csrf_token", "")
    if not supplied or not expected or not hmac.compare_digest(supplied, expected):
        abort(400, "Pedido inválido: token CSRF em falta ou incorreto.")


# ------------------------------------------------------------- Sessão (S3, R2.x)

def login_user(user):
    session.clear()
    session.permanent = True
    session["user_id"] = user["id"]
    session["sv"] = user["session_version"]
    session["csrf_token"] = secrets.token_urlsafe(32)


def current_user():
    if "user" in g:
        return g.user
    g.user = None
    uid = session.get("user_id")
    if uid:
        row = get_db().execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
        # Sessão inválida se a conta foi suspensa/eliminada ou a palavra-passe mudou (2.5)
        if row and row["status"] not in ("suspensa", "eliminada", "pendente_email") and row["session_version"] == session.get("sv"):
            g.user = row
        else:
            session.clear()
    return g.user


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not current_user():
            flash("Inicia sessão para continuar.", "warning")
            return redirect(url_for("auth.login", next=request.path))
        return view(*args, **kwargs)
    return wrapped


def role_required(*roles):
    """S5: só deixa passar as funções indicadas e com conta ativa."""
    def decorator(view):
        @wraps(view)
        @login_required
        def wrapped(*args, **kwargs):
            user = current_user()
            if user["role"] not in roles:
                abort(403)
            if user["status"] != "ativa":
                flash(pending_message(user), "warning")
                return redirect(url_for("dashboard.index"))
            return view(*args, **kwargs)
        return wrapped
    return decorator


def pending_message(user):
    return {
        "pendente_encarregado": "A tua conta está à espera da autorização do encarregado de educação.",
        "pendente_aprovacao": "A tua conta está a ser verificada pela equipa Expo Jovem.",
    }.get(user["status"], "A tua conta ainda não está ativa.")


# ----------------------------------------------------- Permissões de projeto (S6)

def is_member(user_id, project_id):
    return get_db().execute(
        "SELECT 1 FROM project_members WHERE project_id = ? AND user_id = ?", (project_id, user_id)
    ).fetchone() is not None


def can_edit_project(user, project):
    if not user:
        return False
    if user["role"] == "admin":
        return True
    return (user["role"] in ("jovem", "instituicao", "investidor") and user["status"] == "ativa"
            and is_member(user["id"], project["id"]))


def can_view_project(user, project):
    """Um projeto não aprovado só é visível à equipa e ao admin; o de uma conta suspensa só ao admin."""
    if project["status"] == "aprovado" and ("author_status" not in project.keys() or project["author_status"] != "suspensa"):
        return True
    return bool(user) and (user["role"] == "admin" or is_member(user["id"], project["id"]))


def can_view_details(user, project):
    """Regra 3.3 / 5.2: descrição completa e PDF. Oportunidades são públicas por natureza."""
    if project["category"] == "oportunidades":
        return True
    if not user:
        return False
    if user["role"] == "admin" or is_member(user["id"], project["id"]):
        return True
    if user["status"] != "ativa":
        return False
    if user["role"] == "investidor":
        if project["pdf_visibility"] == "investidores":
            return True
        return accepted_contact(user["id"], project["id"])
    if user["role"] == "instituicao":
        return bool(project["institution_id"]) and user["institution_id"] == project["institution_id"]
    return False


def accepted_contact(user_id, project_id):
    return get_db().execute(
        "SELECT 1 FROM contact_requests WHERE sender_id = ? AND project_id = ? AND status = 'aceite'",
        (user_id, project_id),
    ).fetchone() is not None


# -------------------------------------------------------------- Uploads (S7)

def _ext(filename):
    return filename.rsplit(".", 1)[1].lower() if "." in filename else ""


def _size(file_storage):
    pos = file_storage.stream.tell()
    file_storage.stream.seek(0, 2)
    size = file_storage.stream.tell()
    file_storage.stream.seek(pos)
    return size


def _looks_like(file_storage, kind):
    head = file_storage.stream.read(16)
    file_storage.stream.seek(0)
    if kind == "pdf":
        return head.startswith(b"%PDF")
    if kind == "video":
        return head[4:8] == b"ftyp" or head.startswith(b"\x1a\x45\xdf\xa3")
    if kind == "audio":  # MP4/M4A (Safari, Chrome), WebM (Chrome, Android) ou Ogg (Firefox)
        return head[4:8] == b"ftyp" or head.startswith(b"\x1a\x45\xdf\xa3") or head.startswith(b"OggS")
    return (head.startswith(b"\xff\xd8\xff") or head.startswith(b"\x89PNG")
            or (head[:4] == b"RIFF" and head[8:12] == b"WEBP"))


def save_upload(file_storage, kind):
    """Valida e guarda um ficheiro. Devolve (original, stored) ou lança ValueError."""
    if not file_storage or not file_storage.filename:
        raise ValueError("Nenhum ficheiro enviado.")
    original = secure_filename(file_storage.filename) or "ficheiro"
    ext = _ext(original)
    allowed = {"pdf": ALLOWED_PDF_EXT, "video": ALLOWED_VIDEO_EXT, "audio": ALLOWED_AUDIO_EXT}.get(kind, ALLOWED_IMAGE_EXT)
    limit = current_app.config[{"pdf": "MAX_PDF_BYTES", "video": "MAX_VIDEO_BYTES",
                                "audio": "MAX_AUDIO_BYTES"}.get(kind, "MAX_IMAGE_BYTES")]
    if ext not in allowed:
        raise ValueError(f"Tipo de ficheiro não permitido ({original}).")
    if _size(file_storage) > limit:
        raise ValueError(f"{original} é demasiado grande (máx. {limit // (1024 * 1024)} MB).")
    if not _looks_like(file_storage, kind):
        raise ValueError(f"O conteúdo de {original} não corresponde ao tipo indicado.")
    stored = f"{uuid4().hex}.{ext}"
    folder = Path(current_app.config["UPLOAD_FOLDER"])
    folder.mkdir(parents=True, exist_ok=True)
    file_storage.save(folder / stored)
    return original, stored


def delete_upload(stored):
    if stored:
        path = Path(current_app.config["UPLOAD_FOLDER"]) / Path(stored).name
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass


def safe_back(value, default):
    """Só aceita caminhos internos (evita open redirect)."""
    if value and value.startswith("/") and not value.startswith("//") and "\\" not in value:
        return value
    return default


# ---------------------------------------------------------------- Auditoria (S11)

def log_action(user_id, action, details=""):
    db = get_db()
    db.execute(
        "INSERT INTO audit_log (user_id, action, details, ip) VALUES (?, ?, ?, ?)",
        (user_id, action, details[:500], request.remote_addr if request else None),
    )
    db.commit()


# ------------------------------------------------------- Limite de tentativas (R2.2)

def too_many_attempts(email):
    cfg = current_app.config
    row = get_db().execute(
        "SELECT COUNT(*) AS n FROM login_attempts WHERE email = ? AND attempted_at > datetime('now', ?)",
        (email, f"-{cfg['LOGIN_LOCK_MINUTES']} minutes"),
    ).fetchone()
    return row["n"] >= cfg["LOGIN_MAX_ATTEMPTS"]


def record_failed_attempt(email):
    db = get_db()
    db.execute("INSERT INTO login_attempts (email) VALUES (?)", (email,))
    db.commit()


def clear_attempts(email):
    db = get_db()
    db.execute("DELETE FROM login_attempts WHERE email = ?", (email,))
    db.commit()


# --------------------------------------------------------------------- Email

def send_email(to, subject, link, show_link=True, intro=None, button=None, code=None, heading=None):
    """Ponto único de envio de email.

    Com MAIL_SERVER no .env: envia de verdade (SMTP), em segundo plano.
    Sem ele: escreve no terminal e, em desenvolvimento, mostra o link no ecrã.
    """
    from mailer import mail_configured, send_async
    cfg = current_app.config
    intro = intro or "Tens novidades na tua conta Expo Jovem."
    button = button or "Abrir a Expo Jovem"
    if mail_configured(cfg):
        send_async(cfg, current_app.logger, to, subject, link, intro, button, code, heading)
        return
    current_app.logger.warning("EMAIL para %s | %s | %s", to, subject, link)
    print(f"\n=== EMAIL (modo desenvolvimento) ===\nPara: {to}\nAssunto: {subject}\n"
          + (f"Código: {code}\n" if code else "") + f"Link: {link}\n", flush=True)
    # show_link=False: avisos enviados a OUTRA pessoa nunca aparecem no ecrã de quem fez a ação
    if cfg["DEV_SHOW_EMAIL_LINKS"] and show_link:
        if code:
            flash(f"Modo de teste (o email ainda não está configurado): o código para {to} é {code}", "dev")
        else:
            flash(f"[Modo desenvolvimento] Email para {to}: {link}", "dev")


# -------------------------------------------------------- Cabeçalhos HTTP (S9)

def security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(self), geolocation=()"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'self'; script-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; "
        "font-src 'self'; object-src 'none'; frame-src https://www.youtube-nocookie.com; "
        "frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
    )
    return response


def field_errors_later(errors):
    """Guarda erros por campo para a próxima página (quando a resposta é um redirecionamento)."""
    session["field_errors"] = dict(errors)
