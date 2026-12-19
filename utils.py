"""Funções auxiliares de validação."""
import re
from datetime import date

EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,190}\.[a-zA-Z]{2,}$")
PHONE_RE = re.compile(r"^\+?[0-9 ]{9,16}$")
YOUTUBE_RE = re.compile(
    r"^(?:https?://)?(?:www\.|m\.)?(?:youtube\.com/(?:watch\?v=|shorts/|embed/)|youtu\.be/)([A-Za-z0-9_-]{11})"
)


def valid_email(value):
    return bool(EMAIL_RE.match(value or ""))


def valid_phone(value):
    return bool(PHONE_RE.match(value or ""))


def age_from(birth_date_str):
    try:
        born = date.fromisoformat(birth_date_str)
    except (TypeError, ValueError):
        return None
    today = date.today()
    return today.year - born.year - ((today.month, today.day) < (born.month, born.day))


def youtube_id(url):
    m = YOUTUBE_RE.match((url or "").strip())
    return m.group(1) if m else None


def clean(value, max_len):
    return (value or "").strip()[:max_len]


def password_problems(pw, confirm=None):
    problems = []
    if len(pw or "") < 10:
        problems.append("A palavra-passe tem de ter pelo menos 10 caracteres.")
    elif not (re.search(r"[A-Za-z]", pw) and re.search(r"\d", pw)):
        problems.append("A palavra-passe tem de ter letras e números.")
    if confirm is not None and pw != confirm:
        problems.append("As palavras-passe não coincidem.")
    return problems
