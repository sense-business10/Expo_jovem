"""Contas: registo, confirmação de email, encarregado, login, logout, recuperação (Parte II)."""
import hashlib
import hmac
import re
import secrets
from datetime import datetime, timedelta

from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from areas import clean_place, match_area, name_from_email
from constants import AREA_GROUPS, INSTITUTION_TYPES, OCCUPATIONS, POPULAR_AREAS, PROVINCES
from db import get_db
from models import approved_institutions
from security import (clear_attempts, current_user, delete_upload, field_errors_later, log_action, login_required,
                      login_user, record_failed_attempt, save_upload, send_email, too_many_attempts, verify_csrf)
from utils import age_from, clean, password_problems, valid_email, valid_phone

bp = Blueprint("auth", __name__)

ACCOUNT_TYPES = ("jovem", "instituicao", "investidor")


def _link(endpoint, **values):
    return current_app.config["BASE_URL"].rstrip("/") + url_for(endpoint, **values)


@bp.route("/registar", methods=["GET", "POST"])
def register():
    from routes.oauth import PROVIDERS, link_after_signup, pending_signup
    if current_user():
        return redirect(url_for("dashboard.index"))
    tipo = request.values.get("tipo", "")
    social = pending_signup()
    # Contas normais: email + palavra-passe (o resto pede-se no «completar perfil»).
    # Organizações e empresas: nome, email, telefone do responsável e palavra-passe.
    legacy_youth = request.method == "POST" and tipo == "jovem" and request.form.get("full_name")  # página antiga aberta
    if request.values.get("conta") == "organizacao" and tipo not in ("investidor", "instituicao"):
        return _register_org()
    if (not social and not legacy_youth and tipo not in ("investidor", "instituicao")):
        return _register_simple()
    if social and request.method == "GET" and request.args.get("via") is None:
        social = None  # abriu o registo normal: esquece a entrada com Google/Apple que ficou a meio
        session.pop("oauth_signup", None)
    if social and tipo not in ("investidor", "instituicao") and not legacy_youth:
        # Conta nova com Google/Apple que ficou a meio: cria-se já (o nome e o email vêm confirmados)
        return create_social_account(dict(social, label=PROVIDERS[social["p"]]["label"]))
    if social:
        social = dict(social, label=PROVIDERS[social["p"]]["label"])
    form = request.form
    if request.method == "POST":
        verify_csrf()
        if social:
            form = form.copy()
            form["email"] = social["email"]  # o email vem confirmado pelo Google/Apple e não se altera
        errors = ({"tipo": "Escolhe o tipo de conta."} if tipo not in ACCOUNT_TYPES
                  else _validate_registration(tipo, form, social=bool(social)))
        if errors:
            # volta ao primeiro passo com erro; a palavra-passe nunca é devolvida, por isso o passo 2 aparece sempre que falta
            start = 1 if "tipo" in errors else 2
            return render_template("auth/register.html", tipo=tipo, form=form, start=start, errors=errors,
                                   institutions=approved_institutions(), social=social,
                                   org_only=not social and tipo != "jovem"), 400
        email = clean(form.get("email"), 190).lower()
        if social:
            db = get_db()
            user = db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
            if user and user["status"] != "eliminada":
                session.pop("oauth_signup", None)
                field_errors_later({"_form": "Este email já tem conta. Entra com o teu email ou com o botão "
                                             f"{social['label']}."})
                return redirect(url_for("auth.login"))
            uid = _create_account(tipo, form, email, social=social)
            link_after_signup(uid, social)
            db.commit()
            log_action(uid, "OAUTH_LINK", social["label"])
            session.pop("oauth_signup", None)
            user = db.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
            return _after_activation(user, _activate(user))
        db = get_db()
        if db.execute("SELECT id FROM users WHERE email = ? AND status != 'eliminada'", (email,)).fetchone():
            return render_template("auth/register.html", tipo=tipo, form=form, start=2, errors={"email": "Este email já tem conta. Entra com ele ou recupera a palavra-passe."},
                                   institutions=approved_institutions(), social=None, org_only=tipo != "jovem"), 400
        return _enter_now(_create_account(tipo, form, email))

    start = 2 if tipo in ACCOUNT_TYPES else 1
    if tipo not in ACCOUNT_TYPES:
        tipo = ""
    if social and not form:
        form = {"full_name": social["name"], "email": social["email"]}
    return render_template("auth/register.html", tipo=tipo, form=form, start=start,
                           institutions=approved_institutions(), social=social, org_only=not social)


def _area_ctx():
    return {"area_groups": AREA_GROUPS, "popular_areas": POPULAR_AREAS}


def _register_simple():
    """Criar conta em 2 passos: 1) email, 2) palavra-passe. O nome, a idade e a área pedem-se a seguir."""
    form = request.form
    if request.method == "POST":
        verify_csrf()
        errors = {}
        email = clean(form.get("email"), 190).lower()
        if not valid_email(email):
            errors["email"] = "Escreve um email válido, por exemplo nome@exemplo.ao."
        for prob in password_problems(form.get("password", ""), None):
            errors.setdefault("password", prob)
        area = match_area(form.get("area")) if form.get("area") else ""  # páginas antigas ainda podem enviar a área
        if errors:
            start = 1 if "email" in errors else 2
            return render_template("auth/register_simple.html", form=form, errors=errors, start=start), 400
        db = get_db()
        if db.execute("SELECT id FROM users WHERE email = ? AND status != 'eliminada'", (email,)).fetchone():
            return render_template("auth/register_simple.html", form=form, start=1, has_account=True,
                                   errors={"email": "Este email já tem conta. Entra com ele ou recupera a palavra-passe."}), 400
        else:
            uid = db.execute(
                """INSERT INTO users (full_name, email, password_hash, role, status, area, interest_area, profile_done,
                                      email_token)
                   VALUES (?, ?, ?, 'jovem', 'pendente_email', ?, ?, 0, ?)""",
                (name_from_email(email), email, generate_password_hash(form["password"]), area or None, area or None,
                 secrets.token_urlsafe(32))).lastrowid
            db.commit()
            log_action(uid, "REGISTER", "Nova conta (email e palavra-passe)")
            return _enter_now(uid)
    return render_template("auth/register_simple.html", form=form, errors={}, start=1)


def _register_org():
    """Conta de organização ou empresa: nome, email, telefone do responsável e palavra-passe.
    Ao confirmar o email, a conta fica logo ativa, sem aprovação de ninguém."""
    form = request.form
    if request.method == "POST":
        verify_csrf()
        errors = {}
        org = clean(form.get("org_name"), 160)
        if len(org) < 2:
            errors["org_name"] = "Escreve o nome da empresa ou instituição."
        email = clean(form.get("email"), 190).lower()
        if not valid_email(email):
            errors["email"] = "Escreve um email válido, por exemplo geral@empresa.ao."
        phone = clean(form.get("phone"), 20)
        if not phone:
            errors["phone"] = "Indica o número de telefone do responsável."
        elif not valid_phone(phone):
            errors["phone"] = "O número deve ter entre 9 e 16 dígitos (ex.: +244 923 000 000)."
        for prob in password_problems(form.get("password", ""), None):
            errors.setdefault("password", prob)
        if errors:
            return render_template("auth/register_org.html", form=form, errors=errors), 400
        db = get_db()
        if db.execute("SELECT id FROM users WHERE email = ? AND status != 'eliminada'", (email,)).fetchone():
            return render_template("auth/register_org.html", form=form, has_account=True,
                                   errors={"email": "Este email já tem conta. Entra com ele ou recupera a palavra-passe."}), 400
        else:
            uid = db.execute(
                """INSERT INTO users (full_name, email, phone, password_hash, role, status, profile_done, email_token)
                   VALUES (?, ?, ?, ?, 'investidor', 'pendente_email', 1, ?)""",
                (org, email, phone, generate_password_hash(form["password"]), secrets.token_urlsafe(32))).lastrowid
            db.execute("INSERT INTO investor_profiles (user_id, company) VALUES (?, ?)", (uid, org))
            db.commit()
            log_action(uid, "REGISTER", f"Nova conta de organização · {org}")
            return _enter_now(uid)
    return render_template("auth/register_org.html", form=form, errors={})


def create_social_account(social):
    """Conta nova com Google/Apple, como nas outras apps: escolhe-se a conta e já se entra.
    O nome e o email vêm confirmados; a idade e a área pedem-se no «completar perfil»."""
    from routes.oauth import link_after_signup
    db = get_db()
    email = social["email"]
    if db.execute("SELECT id FROM users WHERE email = ? AND status != 'eliminada'", (email,)).fetchone():
        session.pop("oauth_signup", None)
        field_errors_later({"_form": f"Este email já tem conta. Entra com o botão {social['label']} outra vez."})
        return redirect(url_for("auth.login"))
    name = clean(social.get("name"), 120) or name_from_email(email)
    # Sem palavra-passe própria: entra sempre com o Google/Apple (pode criar uma em «Esqueceste a palavra-passe?»)
    uid = db.execute(
        """INSERT INTO users (full_name, email, password_hash, role, status, profile_done, email_token)
           VALUES (?, ?, ?, 'jovem', 'pendente_email', 0, NULL)""",
        (name, email, generate_password_hash(secrets.token_urlsafe(32)))).lastrowid
    link_after_signup(uid, social)
    db.commit()
    log_action(uid, "REGISTER", f"Nova conta com {social['label']}")
    log_action(uid, "OAUTH_LINK", social["label"])
    session.pop("oauth_signup", None)
    user = db.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
    return _after_activation(user, _activate(user))


def _ask_guardian(user):
    """Menor de 18: pede autorização ao encarregado por email."""
    guardian = get_db().execute("SELECT * FROM guardians WHERE user_id = ?", (user["id"],)).fetchone()
    send_email(guardian["contact"], f"Autorização para {user['full_name']} — Expo Empodera+",
               _link("auth.guardian_approve", token=guardian["token"]),
               intro=f"{user['full_name']} criou conta na Expo Empodera+, a plataforma onde jovens angolanos partilham "
                     "ideias e se candidatam a oportunidades. Como tem menos de 18 anos, precisa da tua autorização "
                     "antes de publicar.",
               button="Ver e autorizar", show_link=False)


@bp.route("/completar-perfil", methods=["GET", "POST"])
@login_required
def complete_profile():
    """Logo depois do registo simples: nome, idade e onde trabalha; o serviço e as fotos são opcionais."""
    user = current_user()
    if user["profile_done"]:
        return redirect(url_for("main.home"))
    cfg = current_app.config
    form = request.form if request.method == "POST" else {
        "full_name": "" if user["full_name"] == "Novo membro" else user["full_name"], "area": user["area"] or ""}
    errors = {}
    if request.method == "POST":
        verify_csrf()
        name = clean(form.get("full_name"), 120)
        if len(name) < 3 or " " not in name:
            errors["full_name"] = "Escreve o nome e o apelido, como queres que apareça."
        age = age_from(form.get("birth_date"))
        minor = False
        if age is None:
            errors["birth_date"] = "Indica a data de nascimento."
        elif age < cfg["MIN_AGE"]:
            errors["birth_date"] = f"A idade mínima para usar a Expo Empodera+ é {cfg['MIN_AGE']} anos."
        elif age > cfg["MAX_AGE"]:
            errors["birth_date"] = (f"A Expo Empodera+ é para jovens até {cfg['MAX_AGE']} anos. "
                                    "Se representas uma empresa ou organização, cria uma conta de organização.")
        elif age < 18:
            minor = True
            if len(clean(form.get("guardian_name"), 120)) < 3:
                errors["guardian_name"] = "Indica o nome do encarregado de educação."
            if not valid_email(clean(form.get("guardian_contact"), 190)):
                errors["guardian_contact"] = "Indica o email do encarregado de educação."
        if form.get("province") not in PROVINCES:
            errors["province"] = "Escolhe a província."
        municipality = clean_place(form.get("municipality"))
        if len(municipality) < 2:
            errors["municipality"] = "Escreve o município onde estás ou trabalhas."
        area = match_area(form.get("area"))
        if len(area) < 2:
            errors["area"] = "Escolhe o teu curso ou profissão."
        service = clean(form.get("service"), 300)
        photos = [f for f in request.files.getlist("service_photos") if f and f.filename][:6]
        stored = []
        if not errors:
            for f in photos:
                try:
                    stored.append(save_upload(f, "image")[1])
                except ValueError as exc:
                    for st in stored:
                        delete_upload(st)
                    errors["service_photos"] = str(exc) + " Usa fotos JPG, PNG ou WebP."
                    break
        if errors:
            return render_template("auth/complete.html", form=form, errors=errors, provinces=PROVINCES,
                                   **_area_ctx()), 400
        db = get_db()
        db.execute("""UPDATE users SET full_name = ?, birth_date = ?, province = ?, municipality = ?, area = ?,
                      interest_area = ?, service = ?, service_photos = ?, in_directory = ?, profile_done = 1
                      WHERE id = ?""",
                   (name, form.get("birth_date"), form["province"], municipality, area, area, service or None,
                    ",".join(stored) or None, 0 if minor or form.get("in_directory") != "on" else 1, user["id"]))
        if minor:
            db.execute("INSERT OR REPLACE INTO guardians (user_id, name, contact, token) VALUES (?, ?, ?, ?)",
                       (user["id"], clean(form.get("guardian_name"), 120),
                        clean(form.get("guardian_contact"), 190).lower(), secrets.token_urlsafe(32)))
            db.execute("UPDATE users SET status = 'pendente_encarregado' WHERE id = ? AND status = 'ativa'", (user["id"],))
        db.commit()
        log_action(user["id"], "PROFILE_COMPLETED", area)
        fresh = db.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone()
        if minor:
            _ask_guardian(fresh)
            return render_template("auth/pending.html", state="pendente_encarregado", name=name.split()[0])
        return redirect(url_for("auth.welcome"))
    return render_template("auth/complete.html", form=form, errors=errors, provinces=PROVINCES, **_area_ctx())


@bp.route("/registar/enviado")
def register_sent():
    return redirect(url_for("auth.verify_email"))


# ------------------------------------------------ Código de confirmação (6 dígitos)
CODE_MINUTES = 30
RESEND_SECONDS = 60
MAX_CODE_ATTEMPTS = 5


def _now():
    return datetime.utcnow().isoformat(timespec="seconds")


def _code_hash(uid, code):
    key = current_app.config["SECRET_KEY"].encode()
    return hmac.new(key, f"{uid}:{code}".encode(), hashlib.sha256).hexdigest()


def _send_code(user_id):
    """Gera um código novo (o anterior deixa de valer) e envia-o por email."""
    db = get_db()
    user = db.execute("SELECT id, email, email_token FROM users WHERE id = ?", (user_id,)).fetchone()
    token = user["email_token"] or secrets.token_urlsafe(32)
    code = f"{secrets.randbelow(1_000_000):06d}"
    expires = (datetime.utcnow() + timedelta(minutes=CODE_MINUTES)).isoformat(timespec="seconds")
    db.execute("""UPDATE users SET email_token = ?, email_code_hash = ?, email_code_expires = ?,
                  email_code_attempts = 0, email_code_sent_at = ? WHERE id = ?""",
               (token, _code_hash(user_id, code), expires, _now(), user_id))
    db.commit()
    send_email(user["email"], f"{code} é o teu código da Expo Empodera+", _link("auth.confirm_email", token=token),
               intro="Bem-vindo à Expo Empodera+! A tua conta já está ativa. Para confirmares que este email é teu, "
                     "escreve este código na app ou toca no botão. É rápido e ajuda a proteger a tua conta.",
               button="Confirmar email", code=code, heading="Confirma o teu email")


def _resend_wait(user):
    """Segundos que faltam até poder pedir outro código."""
    if not user or not user["email_code_sent_at"]:
        return 0
    sent = datetime.fromisoformat(user["email_code_sent_at"])
    return max(0, RESEND_SECONDS - int((datetime.utcnow() - sent).total_seconds()))


def _enter_now(uid):
    """Conta nova com email e palavra-passe: fica ativa e a pessoa entra já, sem esperar por ninguém.
    Enviamos um código para confirmar o email, mas isso é opcional e nunca bloqueia o acesso."""
    user = get_db().execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
    try:
        _send_code(uid)
    except Exception:  # o email pode falhar; a pessoa entra na mesma
        current_app.logger.exception("Falha ao enviar o código de confirmação")
    return _after_activation(user, _activate(user, confirmed=False))


def _activate(user, confirmed=True):
    """Decide o estado da conta (ativa, ou à espera do encarregado se for menor) e devolve-o.
    confirmed=True quando o email ficou confirmado (código, link, Google/Apple)."""
    db = get_db()
    if user["role"] == "jovem":
        guardian = db.execute("SELECT * FROM guardians WHERE user_id = ?", (user["id"],)).fetchone()
        if guardian and not guardian["approved_at"]:
            new_status = "pendente_encarregado"
            send_email(guardian["contact"], f"Autorização para {user['full_name']} — Expo Empodera+",
                       _link("auth.guardian_approve", token=guardian["token"]),
                       intro=f"{user['full_name']} criou conta na Expo Empodera+, a plataforma onde jovens angolanos partilham "
                             "ideias e se candidatam a oportunidades. Como tem menos de 18 anos, precisa da tua autorização "
                             "antes de publicar.",
                       button="Ver e autorizar", show_link=False)
        else:
            new_status = "ativa"
    else:
        # Organizações e empresas não dependem de ninguém: confirmado o email, a conta fica logo ativa.
        # A verificação da equipa é um passo à parte (users.verified) e não bloqueia a conta.
        new_status = "ativa"
    if confirmed:
        db.execute("""UPDATE users SET status = ?, email_confirmed = 1, email_token = NULL, email_code_hash = NULL,
                      email_code_expires = NULL, email_code_attempts = 0 WHERE id = ?""", (new_status, user["id"]))
        log_action(user["id"], "EMAIL_CONFIRMED", new_status)
    else:
        db.execute("UPDATE users SET status = ? WHERE id = ?", (new_status, user["id"]))
        log_action(user["id"], "ACCOUNT_ACTIVE", new_status)
    db.commit()
    return new_status


def _after_activation(user, new_status):
    session.pop("verify_uid", None)
    session.pop("reg_email", None)
    if new_status == "ativa":
        fresh = get_db().execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone()
        login_user(fresh)
        if not fresh["profile_done"]:
            return redirect(url_for("auth.complete_profile"))
        return redirect(url_for("auth.welcome"))
    return render_template("auth/pending.html", state=new_status, name=user["full_name"].split()[0])


def _mark_confirmed(user):
    db = get_db()
    db.execute("""UPDATE users SET email_confirmed = 1, email_token = NULL, email_code_hash = NULL,
                  email_code_expires = NULL, email_code_attempts = 0 WHERE id = ?""", (user["id"],))
    db.commit()
    log_action(user["id"], "EMAIL_CONFIRMED", user["email"])


@bp.route("/registar/confirmar", methods=["GET", "POST"])
def verify_email():
    """Confirmar o email (opcional): a conta já está ativa; aqui a pessoa prova que o email é seu."""
    me = current_user()
    if not me:
        return redirect(url_for("auth.login"))
    db = get_db()
    user = db.execute("SELECT * FROM users WHERE id = ?", (me["id"],)).fetchone()
    if user["email_confirmed"]:
        flash("O teu email já está confirmado.", "info")
        return redirect(url_for("dashboard.index"))
    errors, notice = {}, request.args.get("aviso", "")

    if request.method == "POST":
        verify_csrf()
        action = request.form.get("action", "confirm")
        if action == "resend":
            if _resend_wait(user) == 0:
                _send_code(user["id"])
            return redirect(url_for("auth.verify_email", aviso="reenviado"))
        if action == "change":
            new_email = clean(request.form.get("email"), 190).lower()
            if not valid_email(new_email):
                errors["new_email"] = "Escreve um email válido, por exemplo nome@exemplo.ao."
            elif new_email != user["email"] and db.execute("SELECT 1 FROM users WHERE email = ?", (new_email,)).fetchone():
                errors["new_email"] = "Não é possível usar este email. Escreve outro."
            else:
                db.execute("UPDATE users SET email = ? WHERE id = ?", (new_email, user["id"]))
                db.commit()
                log_action(user["id"], "EMAIL_CHANGED_BEFORE_CONFIRM", new_email)
                _send_code(user["id"])
                return redirect(url_for("auth.verify_email", aviso="email"))
        else:
            code = re.sub(r"\D", "", request.form.get("code", ""))
            if len(code) != 6:
                errors["code"] = "Escreve os 6 dígitos do código."
            elif user["email_code_attempts"] >= MAX_CODE_ATTEMPTS:
                errors["code"] = "Erraste o código demasiadas vezes. Pede um código novo."
            elif (user["email_code_expires"] or "") < _now():
                errors["code"] = "Este código expirou. Pede um código novo."
            elif hmac.compare_digest(user["email_code_hash"] or "", _code_hash(user["id"], code)):
                _mark_confirmed(user)
                flash("Email confirmado. Obrigado!", "success")
                return redirect(url_for("dashboard.index"))
            else:
                db.execute("UPDATE users SET email_code_attempts = email_code_attempts + 1 WHERE id = ?", (user["id"],))
                db.commit()
                left = MAX_CODE_ATTEMPTS - user["email_code_attempts"] - 1
                errors["code"] = ("Código incorreto. " + (f"Tens mais {left} tentativa{'s' if left != 1 else ''}."
                                  if left > 0 else "Pede um código novo."))
        user = db.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone()
    elif (user["email_code_expires"] or "") < _now() and _resend_wait(user) == 0:
        _send_code(user["id"])  # abriu a página e não há código válido: envia um agora
        user = db.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone()

    return render_template("auth/verify.html", email=user["email"], errors=errors, notice=notice,
                           wait=_resend_wait(user)), (400 if errors else 200)


@bp.route("/registar/pronto")
def welcome():
    user = current_user()
    if not user:
        return redirect(url_for("auth.login"))
    return render_template("auth/welcome.html", u=user)


def _validate_registration(tipo, form, social=False):
    cfg = current_app.config
    errors = {}

    def add(field, msg):
        errors.setdefault(field, msg)

    name = clean(form.get("full_name"), 120)
    if len(name) < 3:
        add("full_name", "Indica o nome completo.")
    if not valid_email(clean(form.get("email"), 190)):
        add("email", "Escreve um email válido, por exemplo nome@exemplo.ao.")
    phone = clean(form.get("phone"), 20)
    if phone and not valid_phone(phone):
        add("phone", "O telefone deve ter entre 9 e 16 dígitos (ex.: +244 923 000 000).")
    if form.get("province") not in PROVINCES:
        add("province", "Escolhe a província.")
    if not social:  # quem entra com Google/Apple não precisa de palavra-passe
        for prob in password_problems(form.get("password", ""), form.get("password2") or None):
            add("password2" if "coincidem" in prob else "password", prob)
    if form.get("terms") != "on":
        add("terms", "Tens de aceitar os Termos de Uso e a Política de Privacidade.")

    if tipo == "jovem":
        age = age_from(form.get("birth_date"))
        if age is None:
            add("birth_date", "Indica a data de nascimento.")
        elif age < cfg["MIN_AGE"]:
            add("birth_date", f"A idade mínima para criar conta é {cfg['MIN_AGE']} anos.")
        elif age > cfg["MAX_AGE"]:
            add("birth_date", f"A Expo Empodera+ é para jovens até {cfg['MAX_AGE']} anos. Podes registar-te como investidor ou organização.")
        elif age < 18:
            if len(clean(form.get("guardian_name"), 120)) < 3:
                add("guardian_name", "Indica o nome do encarregado de educação.")
            if not valid_email(clean(form.get("guardian_contact"), 190)):
                add("guardian_contact", "Indica o email do encarregado de educação.")
        if form.get("occupation") and form.get("occupation") not in OCCUPATIONS:
            add("occupation", "Escolhe uma ocupação da lista.")
    elif tipo == "instituicao":
        if len(clean(form.get("org_name"), 160)) < 3:
            add("org_name", "Indica o nome oficial da organização.")
        if form.get("org_type") not in INSTITUTION_TYPES:
            add("org_type", "Escolhe o tipo de organização.")
        if len(clean(form.get("nif"), 20)) < 6:
            add("nif", "Indica o NIF da organização.")
    elif tipo == "investidor":
        if len(clean(form.get("company"), 160)) < 2:
            add("company", "Indica a empresa ou entidade.")
        if len(clean(form.get("nif"), 20)) < 6:
            add("nif", "Indica o NIF da empresa ou entidade.")
    return errors


def _create_account(tipo, form, email, social=None):
    db = get_db()
    token = secrets.token_urlsafe(32)
    inst_id = None
    if tipo == "jovem" and form.get("institution_id", "").isdigit():
        row = db.execute("SELECT id FROM institutions WHERE id = ? AND status = 'aprovada'",
                         (int(form["institution_id"]),)).fetchone()
        inst_id = row["id"] if row else None

    cur = db.execute(
        """INSERT INTO users (full_name, email, phone, password_hash, role, status, province, birth_date,
                              occupation, interest_area, institution_id, email_token)
           VALUES (?, ?, ?, ?, ?, 'pendente_email', ?, ?, ?, ?, ?, ?)""",
        (clean(form.get("full_name"), 120), email, clean(form.get("phone"), 20),
         generate_password_hash(secrets.token_urlsafe(32) if social else form["password"]), tipo, form["province"],
         form.get("birth_date") if tipo == "jovem" else None,
         (form.get("occupation") or None) if tipo == "jovem" else None,
         clean(form.get("interest_area"), 120), inst_id, token),
    )
    uid = cur.lastrowid

    if tipo == "jovem" and (age_from(form.get("birth_date")) or 99) < 18:
        db.execute("INSERT INTO guardians (user_id, name, contact, token) VALUES (?, ?, ?, ?)",
                   (uid, clean(form.get("guardian_name"), 120), clean(form.get("guardian_contact"), 190).lower(),
                    secrets.token_urlsafe(32)))
    elif tipo == "instituicao":
        inst = db.execute(
            "INSERT INTO institutions (name, type, nif, province, user_id, status) VALUES (?, ?, ?, ?, ?, 'pendente')",
            (clean(form.get("org_name"), 160), form["org_type"], clean(form.get("nif"), 20), form["province"], uid),
        ).lastrowid
        db.execute("UPDATE users SET institution_id = ? WHERE id = ?", (inst, uid))
    elif tipo == "investidor":
        db.execute("INSERT INTO investor_profiles (user_id, company, nif, position, sectors) VALUES (?, ?, ?, ?, ?)",
                   (uid, clean(form.get("company"), 160), clean(form.get("nif"), 20),
                    clean(form.get("position"), 100), clean(form.get("sectors"), 200)))
    db.commit()
    if social:
        db.execute("UPDATE users SET password_set = 0 WHERE id = ?", (uid,))
        db.commit()
        log_action(uid, "REGISTER", f"Nova conta {tipo} com {social['label']}")
    else:
        log_action(uid, "REGISTER", f"Nova conta {tipo}")
        _send_code(uid)
    return uid


@bp.route("/confirmar/<token>")
def confirm_email(token):
    db = get_db()
    user = db.execute("SELECT * FROM users WHERE email_token = ? AND email_confirmed = 0 AND status != 'eliminada'",
                      (token,)).fetchone()
    if not user:
        flash("Este link já foi usado ou expirou.", "info")
        return redirect(url_for("dashboard.index" if current_user() else "auth.login"))
    if user["status"] == "pendente_email":
        return _after_activation(user, _activate(user))
    _mark_confirmed(user)
    flash("Email confirmado. Obrigado!", "success")
    return redirect(url_for("dashboard.index" if current_user() else "auth.login"))


@bp.route("/encarregado/<token>", methods=["GET", "POST"])
def guardian_approve(token):
    db = get_db()
    row = db.execute(
        """SELECT g.*, u.full_name, u.birth_date, u.status FROM guardians g JOIN users u ON u.id = g.user_id
           WHERE g.token = ?""", (token,)).fetchone()
    if not row:
        abort(404)
    if request.method == "POST":
        verify_csrf()
        if request.form.get("authorize") != "on":
            flash("Confirma a autorização para continuar.", "warning")
            return redirect(request.url)
        db.execute("UPDATE guardians SET approved_at = CURRENT_TIMESTAMP, token = ? WHERE id = ?",
                   (secrets.token_urlsafe(32), row["id"]))
        if row["status"] == "pendente_encarregado":
            db.execute("UPDATE users SET status = 'ativa' WHERE id = ?", (row["user_id"],))
        db.commit()
        log_action(row["user_id"], "GUARDIAN_APPROVED", row["name"])
        return render_template("auth/guardian_done.html", name=row["full_name"])
    return render_template("auth/guardian.html", g_row=row)


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user():
        return redirect(url_for("dashboard.index"))
    if request.method == "POST":
        verify_csrf()
        email = clean(request.form.get("email"), 190).lower()
        password = request.form.get("password", "")

        if too_many_attempts(email):
            return render_template("auth/login.html", email=email, errors={
                "_form": f"Demasiadas tentativas. Tenta de novo dentro de {current_app.config['LOGIN_LOCK_MINUTES']} minutos."}), 429

        user = get_db().execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        if not user or user["official"] or not check_password_hash(user["password_hash"], password) or user["status"] == "eliminada":
            record_failed_attempt(email)
            log_action(user["id"] if user else None, "LOGIN_FAILED", email)
            errs = {"email": "Escreve o teu email."} if not email else {"password": "Email ou palavra-passe incorretos. Confirma e tenta de novo."}
            return render_template("auth/login.html", email=email, errors=errs), 401
        if user["status"] == "pendente_email":  # contas antigas: entram na mesma
            _activate(user, confirmed=False)
            user = get_db().execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone()
        if user["status"] == "suspensa":
            return render_template("auth/login.html", email=email, errors={
                "_form": "Esta conta está suspensa. Contacta a equipa Expo Empodera+."}), 403

        clear_attempts(email)
        login_user(user)
        log_action(user["id"], "LOGIN_SUCCESS", f"{user['email']} iniciou sessão")
        nxt = request.args.get("next", "")
        # Evita redirecionamentos para outros sites (open redirect)
        if nxt.startswith("/") and not nxt.startswith("//"):
            return redirect(nxt)
        return redirect(url_for("admin.index" if user["role"] == "admin" else "dashboard.index"))
    return render_template("auth/login.html", email="")


@bp.route("/logout", methods=["POST"])
def logout():
    verify_csrf()
    user = current_user()
    if user:
        log_action(user["id"], "LOGOUT", "")
    session.clear()
    flash("Sessão terminada.", "info")
    return redirect(url_for("main.home"))


@bp.route("/recuperar", methods=["GET", "POST"])
def forgot_password():
    """Esqueci-me da palavra-passe: enviamos um código de 6 dígitos (como no registo) e um link, válidos 30 minutos."""
    if request.method == "POST":
        verify_csrf()
        email = clean(request.form.get("email"), 190).lower()
        if not valid_email(email):
            return render_template("auth/forgot.html", errors={"email": "Escreve um email válido, por exemplo nome@exemplo.ao."},
                                   email=email), 400
        user = get_db().execute("SELECT id FROM users WHERE email = ? AND status NOT IN ('eliminada','suspensa')",
                                (email,)).fetchone()
        if user:
            _send_reset_code(user["id"])
        session["reset_email"] = email
        session.pop("reset_ok", None)
        return redirect(url_for("auth.reset_code"))   # o mesmo ecrã exista ou não a conta (não revelar emails)
    return render_template("auth/forgot.html", errors={}, email="")


def _send_reset_code(user_id):
    """Gera um código novo para mudar a palavra-passe e envia-o só por email.
    Nunca aparece no ecrã: quem pede pode não ser o dono da conta."""
    db = get_db()
    user = db.execute("SELECT id, email FROM users WHERE id = ?", (user_id,)).fetchone()
    code = f"{secrets.randbelow(1_000_000):06d}"
    token = secrets.token_urlsafe(32)
    expires = (datetime.utcnow() + timedelta(minutes=CODE_MINUTES)).isoformat(timespec="seconds")
    # Com o envio de emails ligado, o código vai só para o email da pessoa (ela trata de tudo sozinha).
    # Sem emails, fica também visível à equipa (Painel › Pedidos de nova palavra-passe) como recurso.
    from mailer import mail_configured
    plain = None if mail_configured(current_app.config) else code
    db.execute("""UPDATE users SET reset_token = ?, reset_expires = ?, reset_code_hash = ?, reset_attempts = 0,
                  reset_sent_at = ?, reset_code_plain = ? WHERE id = ?""",
               (token, expires, _code_hash(user_id, "r" + code), _now(), plain, user_id))
    db.commit()
    log_action(user_id, "PASSWORD_RESET_REQUESTED", "")
    send_email(user["email"], f"{code} é o teu código para mudar a palavra-passe", _link("auth.reset_password", token=token),
               intro="Pediste para criar uma nova palavra-passe. Escreve este código na app. "
                     "Se não foste tu, ignora este email: a tua palavra-passe continua igual.",
               button="Criar nova palavra-passe", code=code, heading="Recuperar a palavra-passe",
               show_link=bool(current_app.debug or current_app.testing))


def _reset_wait(user):
    if not user or not user["reset_sent_at"]:
        return 0
    return max(0, RESEND_SECONDS - int((datetime.utcnow() - datetime.fromisoformat(user["reset_sent_at"])).total_seconds()))


def _set_new_password(user, password):
    db = get_db()
    # session_version + 1 termina todas as sessões abertas (2.5)
    db.execute("""UPDATE users SET password_hash = ?, reset_token = NULL, reset_expires = NULL, reset_code_hash = NULL,
                  reset_code_plain = NULL, reset_attempts = 0, session_version = session_version + 1 WHERE id = ?""",
               (generate_password_hash(password), user["id"]))
    db.commit()
    clear_attempts(user["email"])
    log_action(user["id"], "PASSWORD_RESET", "")


@bp.route("/recuperar/codigo", methods=["GET", "POST"])
def reset_code():
    email = session.get("reset_email")
    if not email:
        return redirect(url_for("auth.forgot_password"))
    db = get_db()
    user = db.execute("SELECT * FROM users WHERE email = ? AND status NOT IN ('eliminada','suspensa')", (email,)).fetchone()
    errors, stage = {}, ("password" if session.get("reset_ok") and user and session["reset_ok"] == user["id"] else "code")
    notice = request.args.get("aviso", "")
    if request.method == "POST":
        verify_csrf()
        action = request.form.get("action", "confirm")
        if action == "resend":
            if user and _reset_wait(user) == 0:
                _send_reset_code(user["id"])
            return redirect(url_for("auth.reset_code", aviso="reenviado"))
        if action == "password" and stage == "password":
            problems = password_problems(request.form.get("password", ""), None)
            if problems:
                errors["password"] = problems[0]
            else:
                _set_new_password(user, request.form["password"])
                session.pop("reset_ok", None); session.pop("reset_email", None)
                flash("Palavra-passe alterada. Já podes entrar com a nova.", "success")
                return redirect(url_for("auth.login"))
        elif action == "confirm":
            code = re.sub(r"\D", "", request.form.get("code", ""))
            if len(code) != 6:
                errors["code"] = "Escreve os 6 dígitos do código."
            elif user and user["reset_attempts"] >= MAX_CODE_ATTEMPTS:
                errors["code"] = "Erraste o código demasiadas vezes. Pede um código novo."
            elif user and (user["reset_expires"] or "") < _now():
                errors["code"] = "Este código expirou. Pede um código novo."
            elif user and user["reset_code_hash"] and hmac.compare_digest(user["reset_code_hash"], _code_hash(user["id"], "r" + code)):
                session["reset_ok"] = user["id"]
                db.execute("UPDATE users SET reset_code_hash = NULL, reset_code_plain = NULL WHERE id = ?", (user["id"],))
                db.commit()
                stage = "password"
            else:
                if user:
                    db.execute("UPDATE users SET reset_attempts = reset_attempts + 1 WHERE id = ?", (user["id"],))
                    db.commit()
                errors["code"] = "Código incorreto. Confirma o código no email."
            user = db.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone() if user else None
    return render_template("auth/reset_code.html", email=email, errors=errors, stage=stage, notice=notice,
                           wait=_reset_wait(user) if user else 0), (400 if errors else 200)


@bp.route("/recuperar/<token>", methods=["GET", "POST"])
def reset_password(token):
    db = get_db()
    user = db.execute("SELECT * FROM users WHERE reset_token = ?", (token,)).fetchone()
    if not user or not user["reset_expires"] or user["reset_expires"] < datetime.utcnow().isoformat(timespec="seconds"):
        flash("O link expirou ou é inválido. Pede um novo.", "danger")
        return redirect(url_for("auth.forgot_password"))
    if request.method == "POST":
        verify_csrf()
        problems = password_problems(request.form.get("password", ""), request.form.get("password2", ""))
        if problems:
            errs = {}
            for prob in problems:
                errs.setdefault("password2" if "coincidem" in prob else "password", prob)
            return render_template("auth/reset.html", errors=errs), 400
        _set_new_password(user, request.form["password"])
        flash("Palavra-passe alterada. Inicia sessão com a nova palavra-passe.", "success")
        return redirect(url_for("auth.login"))
    return render_template("auth/reset.html")
