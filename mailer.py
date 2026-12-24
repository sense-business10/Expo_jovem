"""Envio de email real com um modelo simples e profissional.

- BREVO_API_KEY (recomendado no Railway): envia pela API da Brevo, por HTTPS. O Railway bloqueia SMTP
  nos planos Trial e Hobby, por isso esta é a forma que funciona lá.
- APPS_SCRIPT_URL + APPS_SCRIPT_SECRET: envia pelo Gmail da Expo Empodera+ através de um Google Apps Script
  (grátis, ~100 emails por dia). O script está em tools/apps_script_email.gs.
- MAIL_SERVER: envia por SMTP (servidores próprios, ou Railway no plano Pro).
- Nenhum dos dois: os emails ficam no terminal (modo desenvolvimento).
"""
import json
import smtplib
import urllib.error
import urllib.request
import ssl
import threading
from email.message import EmailMessage
from email.utils import formataddr, make_msgid
from html import escape

BRAND = "#a8427b"


BREVO_URL = "https://api.brevo.com/v3/smtp/email"


def _apps_script(cfg):
    return bool(cfg.get("APPS_SCRIPT_URL") and cfg.get("APPS_SCRIPT_SECRET"))


def mail_configured(cfg):
    return bool(cfg.get("MAIL_FROM")) and bool(cfg.get("BREVO_API_KEY") or _apps_script(cfg) or cfg.get("MAIL_SERVER"))


def build_message(cfg, to, subject, link, intro, button, code=None, heading=None, footer=None):
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = formataddr(("Expo Empodera+", cfg["MAIL_FROM"]))
    msg["To"] = to
    msg["Message-ID"] = make_msgid(domain=cfg["MAIL_FROM"].split("@")[-1])
    heading = heading or subject.split(" — ")[0]
    code_txt = f"O teu código: {code}\n(válido durante 30 minutos)\n\nOu abre este link: " if code else f"{button}: "
    footer = footer or "Se não foste tu, podes ignorar este email."
    text = f"{intro}\n\n{code_txt}{link}\n\n{footer}\n\n— Equipa Expo Empodera+"
    msg.set_content(text)
    code_html = (f'<p style="margin:0 0 6px;font-size:13px;color:#8b7f8e">O teu código</p>'
                 f'<p style="margin:0 0 6px;font-size:34px;letter-spacing:8px;font-weight:bold;color:#1f1420;font-family:Menlo,Consolas,monospace">{escape(code)}</p>'
                 f'<p style="margin:0 0 22px;font-size:13px;color:#8b7f8e">Válido durante 30 minutos. Também podes tocar no botão.</p>') if code else ""
    html = f"""<!doctype html><html lang="pt"><body style="margin:0;background:#f6f1f4;font-family:Arial,Helvetica,sans-serif;color:#1f1420">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f6f1f4;padding:28px 12px"><tr><td align="center">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:520px;background:#ffffff;border-radius:18px;overflow:hidden">
<tr><td style="background:{BRAND};padding:20px 28px;color:#ffffff;font-size:18px;font-weight:bold">Expo Empodera+</td></tr>
<tr><td style="padding:28px">
<h1 style="margin:0 0 12px;font-size:20px;line-height:1.3;color:#1f1420">{escape(heading)}</h1>
<p style="margin:0 0 22px;font-size:15px;line-height:1.6;color:#43384a">{str(escape(intro)).replace(chr(10), "<br>")}</p>
{code_html}<a href="{escape(link)}" style="display:inline-block;background:{BRAND};color:#ffffff;text-decoration:none;font-weight:bold;font-size:15px;padding:14px 22px;border-radius:12px">{escape(button)}</a>
<p style="margin:22px 0 0;font-size:12px;line-height:1.5;color:#8b7f8e">Se o botão não abrir, copia este link para o navegador:<br><span style="word-break:break-all">{escape(link)}</span></p>
</td></tr>
<tr><td style="padding:16px 28px;border-top:1px solid #ece4ea;font-size:12px;color:#8b7f8e">{escape(footer)} · Expo Empodera+, mercado digital de ideias, Angola</td></tr>
</table></td></tr></table></body></html>"""
    msg.add_alternative(html, subtype="html")
    return msg


def deliver_brevo(cfg, msg, logger):
    """Envia pela API da Brevo (HTTPS)."""
    text = msg.get_body(("plain",)).get_content()
    html = msg.get_body(("html",)).get_content()
    payload = {"sender": {"name": "Expo Empodera+", "email": cfg["MAIL_FROM"]}, "to": [{"email": msg["To"]}],
               "subject": msg["Subject"], "htmlContent": html, "textContent": text}
    req = urllib.request.Request(BREVO_URL, data=json.dumps(payload).encode(), method="POST", headers={
        "api-key": cfg["BREVO_API_KEY"], "accept": "application/json", "content-type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            r.read()
        logger.info("Email enviado (Brevo) para %s: %s", msg["To"], msg["Subject"])
        return True
    except urllib.error.HTTPError as exc:  # 401 chave errada, 400 remetente por validar…
        detail = exc.read().decode("utf-8", "replace")[:300]
        logger.error("Brevo recusou o email para %s (%s): %s", msg["To"], exc.code, detail)
        return False
    except Exception as exc:  # o pedido do utilizador não falha por causa do email
        logger.error("Falha ao enviar email (Brevo) para %s: %s", msg["To"], exc)
        return False


def deliver_apps_script(cfg, msg, logger):
    """Envia pelo Gmail da Expo Empodera+, através do Google Apps Script (HTTPS)."""
    payload = {"secret": cfg["APPS_SCRIPT_SECRET"], "to": msg["To"], "subject": msg["Subject"],
               "text": msg.get_body(("plain",)).get_content(), "html": msg.get_body(("html",)).get_content()}
    req = urllib.request.Request(cfg["APPS_SCRIPT_URL"], data=json.dumps(payload).encode(), method="POST",
                                 headers={"content-type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:  # o Google responde com um redireccionamento: segue-o
            body = r.read().decode("utf-8", "replace")
        try:
            answer = json.loads(body)
        except ValueError:
            answer = {"ok": False, "error": body[:200]}
        if answer.get("ok"):
            logger.info("Email enviado (Gmail) para %s: %s", msg["To"], msg["Subject"])
            return True
        logger.error("O Apps Script recusou o email para %s: %s", msg["To"], answer.get("error"))
        return False
    except Exception as exc:  # o pedido do utilizador não falha por causa do email
        logger.error("Falha ao enviar email (Gmail) para %s: %s", msg["To"], exc)
        return False


def deliver(cfg, msg, logger):
    if cfg.get("BREVO_API_KEY"):
        return deliver_brevo(cfg, msg, logger)
    if _apps_script(cfg):
        return deliver_apps_script(cfg, msg, logger)
    host, port = cfg["MAIL_SERVER"], int(cfg.get("MAIL_PORT") or 587)
    security = (cfg.get("MAIL_SECURITY") or "starttls").lower()
    try:
        ctx = ssl.create_default_context()
        if security == "ssl":
            server = smtplib.SMTP_SSL(host, port, timeout=20, context=ctx)
        else:
            server = smtplib.SMTP(host, port, timeout=20)
            if security == "starttls":
                server.starttls(context=ctx)
        with server:
            if cfg.get("MAIL_USERNAME"):
                server.login(cfg["MAIL_USERNAME"], cfg.get("MAIL_PASSWORD") or "")
            server.send_message(msg)
        logger.info("Email enviado para %s: %s", msg["To"], msg["Subject"])
        return True
    except Exception as exc:  # o pedido do utilizador não falha por causa do email
        logger.error("Falha ao enviar email para %s: %s", msg["To"], exc)
        return False


def send_async(cfg, logger, to, subject, link, intro, button, code=None, heading=None):
    msg = build_message(cfg, to, subject, link, intro, button, code, heading)
    threading.Thread(target=deliver, args=(dict(cfg), msg, logger), daemon=True).start()
