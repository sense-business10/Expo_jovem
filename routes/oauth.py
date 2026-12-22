"""Entrar com Google e com Apple (OpenID Connect, fluxo com código de autorização).

Como funciona:
1. /entrar/<fornecedor> guarda um 'state' e um 'nonce' num cookie assinado e envia a pessoa para o Google/Apple.
2. O fornecedor devolve a pessoa a /entrar/<fornecedor>/retorno com um código.
3. Trocamos o código por um id_token diretamente com o fornecedor (HTTPS), validamos a assinatura,
   o emissor, o destinatário, a validade e o nonce.
4. Se o email já tem conta, entra (e liga a conta Google/Apple). Se não, segue para o registo com o
   nome e o email já preenchidos, sem palavra-passe nem código de confirmação.
"""
import json
import re
import secrets
import time
import urllib.parse
import urllib.request
from pathlib import Path

from flask import Blueprint, abort, current_app, redirect, request, session, url_for
from itsdangerous import BadSignature, URLSafeTimedSerializer

from db import get_db
from security import field_errors_later, log_action, login_user

bp = Blueprint("oauth", __name__)

PROVIDERS = {
    "google": {
        "label": "Google",
        "authorize": "https://accounts.google.com/o/oauth2/v2/auth",
        "token": "https://oauth2.googleapis.com/token",
        "jwks": "https://www.googleapis.com/oauth2/v3/certs",
        "issuers": ("https://accounts.google.com", "accounts.google.com"),
        "scope": "openid email profile",
    },
    "apple": {
        "label": "Apple",
        "authorize": "https://appleid.apple.com/auth/authorize",
        "token": "https://appleid.apple.com/auth/token",
        "jwks": "https://appleid.apple.com/auth/keys",
        "issuers": ("https://appleid.apple.com",),
        "scope": "name email",
    },
}
COOKIE = "ej_oauth"
MAX_AGE = 600  # 10 minutos para concluir a entrada
_jwk_clients = {}


class OAuthError(Exception):
    pass


FIREBASE_JWKS = "https://www.googleapis.com/service_accounts/v1/jwk/securetoken@system.gserviceaccount.com"


def firebase_config():
    """A «firebaseConfig» para o navegador, ou None se o Firebase não estiver configurado."""
    cfg = current_app.config
    if not (cfg.get("FIREBASE_API_KEY") and cfg.get("FIREBASE_AUTH_DOMAIN") and cfg.get("FIREBASE_PROJECT_ID")):
        return None
    out = {"apiKey": cfg["FIREBASE_API_KEY"], "authDomain": cfg["FIREBASE_AUTH_DOMAIN"], "projectId": cfg["FIREBASE_PROJECT_ID"]}
    if cfg.get("FIREBASE_APP_ID"):
        out["appId"] = cfg["FIREBASE_APP_ID"]
    return out


def verify_firebase_token(token):
    """Valida o ID token do Firebase: assinatura (chaves públicas da Google), projeto, emissor, validade e Google."""
    import jwt
    pid = current_app.config["FIREBASE_PROJECT_ID"]
    try:
        client = _jwk_clients.get("firebase")
        if client is None:
            client = _jwk_clients["firebase"] = jwt.PyJWKClient(FIREBASE_JWKS, cache_keys=True)
        key = client.get_signing_key_from_jwt(token).key
        claims = jwt.decode(token, key, algorithms=["RS256"], audience=pid, issuer=f"https://securetoken.google.com/{pid}",
                            options={"require": ["exp", "iat", "sub", "iss", "aud"]}, leeway=60)
    except Exception as exc:
        current_app.logger.error("Firebase: ID token inválido: %s", exc)
        raise OAuthError("firebase")
    if not claims.get("sub") or (claims.get("firebase") or {}).get("sign_in_provider") != "google.com":
        raise OAuthError("firebase-provider")
    if time.time() - float(claims.get("auth_time", 0)) > 600:  # a entrada tem de ser de agora
        raise OAuthError("firebase-old")
    return claims


def provider_ready(name):
    try:
        import jwt  # noqa: F401  (PyJWT[crypto]: valida os tokens do Google/Apple)
    except ImportError:
        return False
    cfg = current_app.config
    if name == "google":
        return bool((cfg.get("GOOGLE_CLIENT_ID") and cfg.get("GOOGLE_CLIENT_SECRET")) or firebase_config())
    if name == "apple":
        return bool(cfg.get("APPLE_CLIENT_ID") and cfg.get("APPLE_TEAM_ID") and cfg.get("APPLE_KEY_ID")
                    and _apple_key())
    return False


def _client_id(name):
    return current_app.config["GOOGLE_CLIENT_ID" if name == "google" else "APPLE_CLIENT_ID"]


def _redirect_uri(name):
    return current_app.config["BASE_URL"].rstrip("/") + url_for("oauth.callback", provider=name)


def _serializer():
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt="oauth-state")


def _fail(message, provider=None):
    field_errors_later({"_social": message})
    if provider:
        log_action(None, "LOGIN_FAILED", f"Entrada com {PROVIDERS[provider]['label']}: {message}")
    resp = redirect(url_for("auth.login"))
    resp.delete_cookie(COOKIE, path="/entrar")
    return resp


def _apple_key():
    """A chave privada da Apple (.p8): colada na variável APPLE_PRIVATE_KEY ou num ficheiro."""
    cfg = current_app.config
    key = cfg.get("APPLE_PRIVATE_KEY") or ""
    if "BEGIN PRIVATE KEY" in key:
        return key
    path = cfg.get("APPLE_PRIVATE_KEY_FILE")
    if path and Path(path).is_file():
        return Path(path).read_text()
    return ""


def _apple_client_secret():
    import jwt  # PyJWT[crypto]
    cfg = current_app.config
    key = _apple_key()
    now = int(time.time())
    return jwt.encode({"iss": cfg["APPLE_TEAM_ID"], "iat": now, "exp": now + 600,
                       "aud": "https://appleid.apple.com", "sub": cfg["APPLE_CLIENT_ID"]},
                      key, algorithm="ES256", headers={"kid": cfg["APPLE_KEY_ID"]})


def exchange_code(name, code):
    """Troca o código pelo id_token (pedido direto ao fornecedor, por HTTPS)."""
    data = {"code": code, "client_id": _client_id(name), "redirect_uri": _redirect_uri(name),
            "grant_type": "authorization_code",
            "client_secret": current_app.config["GOOGLE_CLIENT_SECRET"] if name == "google" else _apple_client_secret()}
    req = urllib.request.Request(PROVIDERS[name]["token"], data=urllib.parse.urlencode(data).encode(),
                                 headers={"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=12) as r:
            payload = json.loads(r.read().decode())
    except Exception as exc:  # rede, código expirado, credenciais erradas
        current_app.logger.error("OAuth %s: troca do código falhou: %s", name, exc)
        raise OAuthError("token")
    if not payload.get("id_token"):
        raise OAuthError("token")
    return payload["id_token"]


def verify_id_token(name, token, nonce):
    """Valida assinatura (chaves públicas do fornecedor), emissor, destinatário, validade e nonce."""
    import jwt
    try:
        client = _jwk_clients.get(name)
        if client is None:
            client = _jwk_clients[name] = jwt.PyJWKClient(PROVIDERS[name]["jwks"], cache_keys=True)
        key = client.get_signing_key_from_jwt(token).key
        claims = jwt.decode(token, key, algorithms=["RS256"], audience=_client_id(name),
                            options={"require": ["exp", "iat", "sub", "iss"]}, leeway=60)
    except Exception as exc:
        current_app.logger.error("OAuth %s: id_token inválido: %s", name, exc)
        raise OAuthError("id_token")
    if claims.get("iss") not in PROVIDERS[name]["issuers"]:
        raise OAuthError("iss")
    if not secrets.compare_digest(str(claims.get("nonce", "")), nonce):
        raise OAuthError("nonce")
    return claims


# navegadores dentro de outras apps, que o Google recusa («disallowed_useragent»)
EMBEDDED_UA = re.compile(r"FBAN|FBAV|FB_IAB|Instagram|BytedanceWebview|musical_ly|TikTok|Line/|Snapchat|; wv\)", re.I)


@bp.route("/entrar/<provider>")
def start(provider):
    if provider not in PROVIDERS:
        abort(404)
    label = PROVIDERS[provider]["label"]
    if not provider_ready(provider):
        return _fail(f"A entrada com {label} ainda não está disponível. Entra com o teu email e palavra-passe.")
    if provider == "google" and not (current_app.config.get("GOOGLE_CLIENT_ID") and current_app.config.get("GOOGLE_CLIENT_SECRET")):
        # Só Firebase: o botão entra por JavaScript; sem JavaScript, explica
        return _fail("Para entrares com Google, atualiza a página e toca outra vez no botão Google.")
    if provider == "google" and EMBEDDED_UA.search(request.headers.get("User-Agent", "")):
        # O Google não deixa entrar dentro do navegador do Instagram, Facebook, TikTok…
        return _fail("Para entrares com Google, abre a Expo Jovem no Chrome ou no Safari: toca nos três pontos (⋯) "
                     "e escolhe «Abrir no navegador».")
    state, nonce = secrets.token_urlsafe(24), secrets.token_urlsafe(24)
    params = {"client_id": _client_id(provider), "redirect_uri": _redirect_uri(provider), "response_type": "code",
              "scope": PROVIDERS[provider]["scope"], "state": state, "nonce": nonce}
    if provider == "google":
        params["prompt"] = "select_account"
    else:
        params["response_mode"] = "form_post"  # obrigatório na Apple quando se pede nome e email
    resp = redirect(PROVIDERS[provider]["authorize"] + "?" + urllib.parse.urlencode(params))
    secure = request.is_secure or current_app.config.get("SESSION_COOKIE_SECURE")
    # A Apple devolve com um POST vindo de outro site: o cookie precisa de SameSite=None (só em HTTPS).
    resp.set_cookie(COOKIE, _serializer().dumps({"p": provider, "s": state, "n": nonce}), max_age=MAX_AGE,
                    path="/entrar", httponly=True, secure=bool(secure), samesite="None" if secure else "Lax")
    return resp


@bp.route("/entrar/google/firebase", methods=["POST"])
def firebase_login():
    """O navegador entrou com Google no Firebase e envia o ID token; aqui confirma-se e entra-se na Expo Jovem."""
    from flask import jsonify
    from security import verify_csrf
    verify_csrf()
    if not firebase_config():
        return jsonify(error="A entrada com Google ainda não está disponível."), 404
    try:
        claims = verify_firebase_token(str(request.form.get("token", ""))[:4096])
    except OAuthError:
        return jsonify(error="Não foi possível entrar com Google. Tenta de novo ou usa o teu email."), 400
    email = (claims.get("email") or "").strip().lower()
    if not email or claims.get("email_verified") not in (True, "true"):
        return jsonify(error="A tua conta Google não tem um email confirmado. Entra com o teu email e palavra-passe."), 400
    # o mesmo identificador da conta Google que a entrada direta com Google usa: as duas formas dão na mesma conta
    gid = ((claims.get("firebase") or {}).get("identities") or {}).get("google.com") or []
    subject = str(gid[0]) if gid else "fb:" + str(claims["sub"])
    resp = _finish("google", subject, email, (claims.get("name") or "").strip()[:120])
    if isinstance(resp, str):  # conta à espera de aprovação: a página de aviso abre-se no início de sessão
        field_errors_later({"_form": "A tua conta ainda está à espera de aprovação. Vais receber um aviso por email."})
        return jsonify(go=url_for("auth.login"))
    go = resp.headers.get("Location") if resp.status_code in (301, 302, 303) else url_for("auth.login")
    return jsonify(go=go)


@bp.route("/entrar/<provider>/retorno", methods=["GET", "POST"])
def callback(provider):
    if provider not in PROVIDERS:
        abort(404)
    label = PROVIDERS[provider]["label"]
    data = request.form if request.method == "POST" else request.args
    if data.get("error"):
        if data.get("error") in ("access_denied", "user_cancelled_authorize"):
            return _fail(f"Cancelaste a entrada com {label}. Podes tentar de novo ou usar o teu email.")
        return _fail(f"O {label} não concluiu a entrada. Tenta de novo ou usa o teu email.", provider)
    try:
        st = _serializer().loads(request.cookies.get(COOKIE, ""), max_age=MAX_AGE)
    except BadSignature:
        return _fail(f"A entrada com {label} demorou demasiado. Tenta de novo.", provider)
    if st.get("p") != provider or not secrets.compare_digest(str(data.get("state", "")), st.get("s", "")):
        return _fail(f"Não foi possível confirmar a entrada com {label}. Tenta de novo.", provider)
    code = data.get("code", "")
    if not code:
        return _fail(f"O {label} não concluiu a entrada. Tenta de novo.", provider)
    try:
        claims = verify_id_token(provider, exchange_code(provider, code), st["n"])
    except OAuthError:
        return _fail(f"Não foi possível entrar com {label}. Tenta de novo ou usa o teu email.", provider)

    email = (claims.get("email") or "").strip().lower()
    verified = claims.get("email_verified") in (True, "true")
    if not email or not verified:
        return _fail(f"A tua conta {label} não tem um email confirmado. Entra com o teu email e palavra-passe.", provider)
    name = claims.get("name") or ""
    if provider == "apple" and request.form.get("user"):
        # A Apple só envia o nome na primeira autorização, fora do id_token
        try:
            n = json.loads(request.form["user"]).get("name") or {}
            name = " ".join(x for x in (n.get("firstName"), n.get("lastName")) if x)
        except (ValueError, AttributeError):
            pass
    resp = _finish(provider, str(claims["sub"]), email, name.strip()[:120])
    resp.delete_cookie(COOKIE, path="/entrar")
    return resp


def _finish(provider, subject, email, name):
    from routes.auth import _activate, _after_activation  # evita import circular
    db = get_db()
    label = PROVIDERS[provider]["label"]
    user = db.execute("""SELECT u.* FROM oauth_accounts o JOIN users u ON u.id = o.user_id
                         WHERE o.provider = ? AND o.subject = ?""", (provider, subject)).fetchone()
    if not user:
        user = db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        if user and user["status"] != "eliminada":
            # O fornecedor confirmou que a pessoa é dona deste email: liga as contas
            db.execute("INSERT OR IGNORE INTO oauth_accounts (user_id, provider, subject, email) VALUES (?, ?, ?, ?)",
                       (user["id"], provider, subject, email))
            db.commit()
            log_action(user["id"], "OAUTH_LINK", label)

    if not user or user["status"] == "eliminada":
        # Conta nova: segue para o registo com o nome e o email já preenchidos
        session.pop("field_errors", None)
        session["oauth_signup"] = {"p": provider, "sub": subject, "email": email, "name": name,
                                   "exp": int(time.time()) + 1800}
        return redirect(url_for("auth.register", via=provider))

    if user["status"] == "suspensa":
        field_errors_later({"_form": "Esta conta está suspensa. Contacta a equipa Expo Jovem."})
        return redirect(url_for("auth.login"))
    if user["status"] == "pendente_email":
        # O email acabou de ser confirmado pelo Google/Apple: não é preciso o código
        return _after_activation(user, _activate(user))
    login_user(user)
    log_action(user["id"], "LOGIN_SUCCESS", f"{user['email']} entrou com {label}")
    return redirect(url_for("admin.index" if user["role"] == "admin" else "dashboard.index"))


def pending_signup():
    """Dados do Google/Apple à espera de registo (válidos 30 minutos)."""
    data = session.get("oauth_signup")
    if not data or data.get("exp", 0) < time.time():
        session.pop("oauth_signup", None)
        return None
    return data


def link_after_signup(user_id, data):
    get_db().execute("INSERT OR IGNORE INTO oauth_accounts (user_id, provider, subject, email) VALUES (?, ?, ?, ?)",
                     (user_id, data["p"], data["sub"], data["email"]))
