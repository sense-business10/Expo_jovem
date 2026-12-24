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


def norm(text):
    """Para comparar profissões: sem acentos e com a grafia antiga e a nova iguais (electricista = eletricista)."""
    import re
    f = fold(text)
    f = re.sub(r"([aeiou])c(t)", r"\1\2", f)   # electricista, projecto, actor
    f = re.sub(r"([aeiou])p(t)", r"\1\2", f)   # óptimo, adoptar
    return f


def match_work(person, q):
    """A pessoa faz o que se procurou? (curso ou profissão, o serviço que oferece ou a ocupação)."""
    nq = norm(q)
    if len(nq) < 3:
        return None
    for field in ("area", "service", "occupation"):
        txt = person[field] if field in person.keys() else None
        if not txt:
            continue
        nt = norm(txt)
        if nt.startswith(nq) or (" " + nq) in nt or ("-" + nq) in nt:
            return txt
    return None


def find_people(q, me, limit=None):
    """Pessoas pelo nome e, a partir de 3 letras, também pela profissão ou serviço (como nas redes sociais)."""
    from presence import ONLINE_SECONDS, shares_activity
    db = get_db()
    rows = db.execute(
        f"""SELECT id, full_name, avatar, role, area, service, occupation, province, municipality, badge AS verified,
                   CASE WHEN COALESCE(show_active, 1) = 1 AND last_seen_at >= datetime('now', '-{ONLINE_SECONDS} seconds')
                        THEN 1 ELSE 0 END AS online
            FROM users WHERE status = 'ativa' AND role IN ('jovem', 'investidor', 'instituicao') AND profile_done = 1""").fetchall()
    hits = []
    for r in rows:
        pos = match(r["full_name"] or "", q)
        if pos >= 0:
            hits.append((0 if pos == 0 else 1, fold(r["full_name"] or ""), r, None))
            continue
        why = match_work(r, q)
        if why:
            hits.append((2, fold(r["full_name"] or ""), r, why))
    # quem está online aparece primeiro dentro de cada grupo
    hits.sort(key=lambda h: (h[0], -h[2]["online"], h[1]))
    total = len(hits)
    hits = hits[:limit] if limit else hits
    show_online = bool(me) and shares_activity(me)
    ids = [h[2]["id"] for h in hits]
    followers = {}
    if ids:
        marks = ",".join("?" * len(ids))
        followers = dict(db.execute(f"SELECT followed_id, COUNT(*) FROM follows WHERE followed_id IN ({marks}) GROUP BY followed_id",
                                    ids).fetchall())
    out = []
    for grp, _k, r, why in hits:
        d = dict(r)
        d["why"] = why
        d["followers"] = followers.get(r["id"], 0)
        d["online"] = bool(r["online"]) and show_online and not (me and me["id"] == r["id"])
        out.append(d)
    return out, total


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
    people, n_people = find_people(q, me, limit=8)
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


@bp.route("/pesquisar/pessoas")
def people():
    """Todas as contas que correspondem à pesquisa: pelo nome, pela profissão ou pelo serviço."""
    raw = " ".join((request.args.get("q") or "").split())[:60]
    q = fold(raw)
    found, total = find_people(q, current_user(), limit=200) if q else ([], 0)
    return render_template("search_people.html", raw=raw, q=q, people=found, total=total, mark=mark)


@bp.route("/online")
def online():
    """Quem está online agora na Expo Empodera+."""
    from presence import active_now, shares_activity
    me = current_user()
    rows = [dict(r, online=True) for r in (active_now(me, limit=200) if me else [])]
    return render_template("online.html", people=rows, hidden=bool(me) and not shares_activity(me))
