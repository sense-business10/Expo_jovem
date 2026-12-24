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
    """Para comparar: sem acentos e com a grafia antiga e a nova iguais (electricista = eletricista)."""
    import re
    f = fold(text)
    f = re.sub(r"([aeiou])c(t)", r"\1\2", f)   # electricista, projecto, actor
    f = re.sub(r"([aeiou])p(t)", r"\1\2", f)   # óptimo, adoptar
    return f


# terminações que mudam entre o curso e a profissão (eletricidade/eletricista, contabilidade/contabilista…)
SUFFIXES = ("idades", "idade", "istas", "ista", "ismos", "ismo", "icos", "icas", "ico", "ica", "acoes", "acao", "coes", "cao",
            "agem", "eiros", "eiras", "eiro", "eira", "dores", "doras", "dor", "dora", "toras", "tora", "tores", "tor",
            "uras", "ura", "ias", "ia", "ores", "or", "os", "as", "es", "o", "a", "e", "s")
# áreas da mesma família
SAME_FAMILY = {
    "eletric": ("eletrotecn",), "eletrotecn": ("eletric",),
    "advog": ("direit",), "jurist": ("direit",), "jurid": ("direit",),
    "professor": ("ensin", "educ", "explic"), "docent": ("ensin", "educ"), "explicador": ("explic", "ensin"),
    "program": ("informat", "desenvolviment"), "informat": ("program",), "desenvolvedor": ("program", "informat"),
    "motorist": ("transport",), "condutor": ("motorist", "transport"), "taxist": ("transport", "motorist"),
    "dentist": ("dentar",), "arquitet": ("arquitetur",), "cozinh": ("cozinh", "pastelar", "catering"),
    "chef": ("cozinh", "catering"), "farmaceut": ("farmac",), "enfermeir": ("enferm",),
    "cabeleireir": ("cabeleireir", "estet"), "barbeir": ("cabeleireir",), "fotograf": ("fotograf", "vide"),
    "jornalist": ("jornal", "comunic"), "tradutor": ("lingu", "tradu"), "agronom": ("agronom", "agricult", "agropecu"),
    "veterinar": ("veterinar",), "seguranc": ("seguranc",), "vendedor": ("comerci", "vend"), "comerciant": ("comerci", "vend"),
    "marketing": ("marketing",), "designer": ("design",), "pintor": ("pintor", "artes"), "music": ("music",),
}


def stem(word):
    """Raiz da palavra (sem acentos e sem a terminação), para «eletricidade» encontrar «electricista»."""
    w = norm(word)
    for suf in SUFFIXES:
        if len(w) - len(suf) >= 4 and w.endswith(suf):
            return w[:-len(suf)]
    return w


def _words(text):
    import re
    return [w for w in re.split(r"[^a-z0-9]+", norm(text)) if w]


def hits_text(text, q):
    """O texto tem uma palavra que começa pelo que se escreveu (ou da mesma família, a partir de 4 letras)?"""
    if not text or not q:
        return False
    nq = norm(q).strip()
    if not nq:
        return False
    words = _words(text)
    if any(w.startswith(nq) for w in words):
        return True
    if len(nq) >= 4:
        qs = stem(nq)
        fam = (qs,)
        for k, v in SAME_FAMILY.items():
            if qs.startswith(k) or (len(qs) >= 4 and k.startswith(qs)):
                fam += v
        for w in words:
            ws = stem(w)
            if len(ws) >= 4 and any(ws.startswith(x) or (len(ws) >= 5 and x.startswith(ws)) for x in fam):
                return True
    return False


def find_people(q, me, limit=None):
    """Contas pelo nome, pelo curso/profissão/serviço e pela localização, logo desde a primeira letra."""
    from constants import OCCUPATIONS
    from presence import ONLINE_SECONDS, shares_activity
    db = get_db()
    rows = db.execute(
        f"""SELECT id, full_name, avatar, role, area, service, occupation, province, municipality, badge AS verified,
                   CASE WHEN COALESCE(show_active, 1) = 1 AND last_seen_at >= datetime('now', '-{ONLINE_SECONDS} seconds')
                        THEN 1 ELSE 0 END AS online
            FROM users WHERE status = 'ativa' AND (role IN ('jovem', 'investidor', 'instituicao') OR official = 1) AND profile_done = 1""").fetchall()
    fq = fold(q).strip()
    hits = []
    for r in rows:
        name = r["full_name"] or ""
        occ = OCCUPATIONS.get(r["occupation"] or "", "")
        if fold(name).startswith(fq):
            grp, why = 0, None
        elif hits_text(name, q):
            grp, why = 1, None
        elif hits_text(r["area"], q):
            grp, why = 2, r["area"]
        elif hits_text(r["service"], q):
            grp, why = 2, r["service"]
        elif hits_text(occ, q):
            grp, why = 2, occ
        elif hits_text(r["province"], q) or hits_text(r["municipality"], q):
            grp, why = 3, None
        else:
            continue
        hits.append((grp, -r["online"], fold(name), r, why))
    hits.sort(key=lambda h: (h[0], h[1], h[2]))
    total = len(hits)
    hits = hits[:limit] if limit else hits
    show_online = bool(me) and shares_activity(me)
    out = []
    for grp, _o, _k, r, why in hits:
        d = dict(r)
        d["why"] = why
        d["place"] = ", ".join(x for x in (r["municipality"], r["province"]) if x)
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
    people, n_people = find_people(raw, me, limit=60)
    expos, _ = _rank([(k, v["name"]) for k, v in EXPOS.items()], lambda e: e[1].replace("Expo ", "", 1), q, 7)
    posts = db.execute(
        """SELECT p.id, p.title, p.category, u.full_name AS author_name,
                  (SELECT stored_name FROM project_images i WHERE i.project_id = p.id ORDER BY position, id LIMIT 1) AS cover
           FROM projects p JOIN users u ON u.id = p.author_id
           WHERE p.status = 'aprovado' AND u.status != 'suspensa'""").fetchall()
    posts, n_posts = _rank(posts, lambda r: r["title"] or "", q, 20)
    return render_template("partials/_live_search.html", q=q, raw=raw, people=people, n_people=n_people,
                           expos=expos, posts=posts, n_posts=n_posts, mark=mark, me=me)


@bp.route("/pesquisar/pessoas")
def people():
    """Todas as contas que correspondem à pesquisa: pelo nome, pela profissão ou pelo serviço."""
    raw = " ".join((request.args.get("q") or "").split())[:60]
    q = fold(raw)
    found, total = find_people(raw, current_user(), limit=300) if q else ([], 0)
    return render_template("search_people.html", raw=raw, q=q, people=found, total=total, mark=mark)


@bp.route("/online")
def online():
    """Quem está online agora na Expo Empodera+."""
    from presence import active_now, shares_activity
    me = current_user()
    rows = [dict(r, online=True) for r in (active_now(me, limit=200) if me else [])]
    return render_template("online.html", people=rows, hidden=bool(me) and not shares_activity(me))
