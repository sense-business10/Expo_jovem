"""Pesquisa ao vivo: a cada letra aparece tudo o que começa por ela (pessoas, cursos e profissões, províncias,
Expos e publicações). Com uma letra só, vale o início do nome; a partir de duas, também o início de qualquer palavra."""
import unicodedata

from flask import Blueprint, render_template, request
from markupsafe import Markup, escape

from constants import AREAS, EXPOS, PROVINCES
from db import get_db
from security import current_user

bp = Blueprint("search", __name__)


def _fold_char(c):
    d = unicodedata.normalize("NFD", c)
    out = "".join(x for x in d if not unicodedata.combining(x)).lower()
    return out[:1] or c


def fold(text):
    """Sem acentos e em minúsculas, letra a letra (mantém as posições para destacar a parte escrita)."""
    return "".join(_fold_char(c) for c in (text or ""))


def match(text, q):
    """Posição onde começa a correspondência (0 = início do nome) ou -1."""
    f = fold(text)
    if f.startswith(q):
        return 0
    if len(q) >= 2:
        i = f.find(" " + q)
        if i != -1:
            return i + 1
        i = f.find("-" + q)
        if i != -1:
            return i + 1
    return -1


def mark(text, q):
    """O texto com a parte escrita em destaque."""
    i = match(text, q)
    if i < 0:
        return escape(text)
    n = len(q)
    return Markup(f"{escape(text[:i])}<mark>{escape(text[i:i + n])}</mark>{escape(text[i + n:])}")


def _rank(items, key, q, limit):
    hits = []
    for it in items:
        pos = match(key(it), q)
        if pos >= 0:
            hits.append((pos != 0, fold(key(it)), it))
    hits.sort(key=lambda h: (h[0], h[1]))
    return [h[2] for h in hits[:limit]], len(hits)


@bp.route("/pesquisar/ao-vivo")
def live():
    raw = " ".join((request.args.get("q") or "").split())[:60]
    q = fold(raw)
    if not q:
        return ""
    db = get_db()
    me = current_user()
    people = db.execute(
        """SELECT id, full_name, avatar, role, area, province, badge AS verified FROM users
           WHERE status = 'ativa' AND role IN ('jovem', 'investidor', 'instituicao') AND profile_done = 1""").fetchall()
    people, n_people = _rank(people, lambda r: r["full_name"] or "", q, 60)
    used = {r[0] for r in db.execute("SELECT DISTINCT area FROM users WHERE COALESCE(area, '') != '' AND status = 'ativa'")}
    areas, n_areas = _rank(sorted(set(AREAS) | used), lambda a: a, q, 12)
    provinces, _ = _rank(PROVINCES, lambda p: p, q, 6)
    expos, _ = _rank([(k, v["name"]) for k, v in EXPOS.items()], lambda e: e[1].replace("Expo ", "", 1), q, 7)
    posts = db.execute(
        """SELECT p.id, p.title, p.category, u.full_name AS author_name,
                  (SELECT stored_name FROM project_images i WHERE i.project_id = p.id ORDER BY position, id LIMIT 1) AS cover
           FROM projects p JOIN users u ON u.id = p.author_id
           WHERE p.status = 'aprovado' AND u.status != 'suspensa'""").fetchall()
    posts, n_posts = _rank(posts, lambda r: r["title"] or "", q, 20)
    return render_template("partials/_live_search.html", q=q, raw=raw, people=people, n_people=n_people, areas=areas,
                           provinces=provinces, expos=expos, posts=posts, n_posts=n_posts, mark=mark, me=me,
                           known_areas=set(AREAS))
