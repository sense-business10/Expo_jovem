"""Áreas (cursos e profissões): escolher da lista ou escrever a sua, sem duplicados por acentos ou maiúsculas."""
import re
import unicodedata

from constants import AREA_GROUP_OF, AREAS


def key(text):
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", text).strip().lower()


_INDEX = {key(a): a for a in AREAS}


def match_area(text):
    """Devolve o nome da lista quando coincide (Electricista = electricista = ELECTRICISTA); senão, o texto limpo."""
    text = re.sub(r"\s+", " ", (text or "")).strip()[:80]
    if not text:
        return ""
    found = _INDEX.get(key(text))
    if found:
        return found
    return text[0].upper() + text[1:]


def group_of(area):
    return AREA_GROUP_OF.get(area or "", "Outras áreas")


def clean_place(text):
    """Município escrito à mão: espaços arrumados e iniciais maiúsculas (ex.: «cacuso» → «Cacuso»)."""
    text = re.sub(r"\s+", " ", (text or "")).strip()[:80]
    small = {"de", "do", "da", "dos", "das", "e"}
    return " ".join(w if (i and w.lower() in small) else w[:1].upper() + w[1:] for i, w in enumerate(text.split(" ")))


def name_from_email(email):
    """Nome provisório até a pessoa escrever o seu (ana.kiluange@… → Ana Kiluange)."""
    local = (email or "").split("@")[0]
    parts = [p for p in re.split(r"[._\-+0-9]+", local) if len(p) > 1]
    name = " ".join(p.capitalize() for p in parts[:3])
    return name if len(name) >= 3 else "Novo membro"
