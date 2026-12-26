"""Ordem do Início: primeiro o que tem a ver com a área e a profissão de quem vê, misturado com descobertas.

Cada publicação ganha pontos por:
  - ter a ver com o perfil (área/curso, serviço, interesse, apresentação) — a mesma família de palavras da pesquisa,
    para «eletricidade» bater com «electricista» e «Engenharia Electrotécnica»;
  - ser de uma área (expo) de que a pessoa costuma gostar ou guardar, ou de alguém que ela segue;
  - ser recente e ter gostos; e um pouco de sorte, diferente a cada visita.

A lista final alterna recomendações com outras publicações (de 3 em 3 entra uma de fora da área), para ninguém ficar
só com um tema. A «semente» muda sempre que se abre o Início, por isso a ordem muda ao atualizar; «Ver mais» usa a
mesma semente, para não repetir nem saltar publicações entre páginas.
"""
import math
import random
import re
from datetime import datetime, timezone

from db import get_db
from routes.search import SAME_FAMILY, norm, stem

MAX_POOL = 1500          # publicações mais recentes consideradas
DISCOVERY_EVERY = 3      # a cada 3 lugares, um vai para uma publicação fora da área
STOP = {"para", "como", "pela", "pelo", "pelas", "pelos", "mais", "muito", "muita", "sobre", "entre", "sem", "com",
        "uma", "umas", "uns", "que", "das", "dos", "nas", "nos", "este", "esta", "isto", "esse", "essa", "minha", "meu",
        "nossa", "nosso", "todo", "toda", "todos", "todas", "onde", "quando", "tambem", "ainda", "cada", "outro",
        "outra", "aqui", "angola", "angolano", "angolana", "jovem", "jovens", "projeto", "projetos", "ideia", "ideias",
        "trabalho", "pessoa", "pessoas", "ano", "anos", "sou", "estou", "tenho", "faco", "gosto", "area", "curso"}
# palavras que existem em muitos cursos: contam pouco sozinhas
GENERIC = {"engenhar", "licenciatur", "tecnic", "cienci", "gesta", "superior", "medio", "instituto", "universidad",
           "estudant", "formaca", "servic", "empres", "negoci", "desenvolviment"}


def _stems(text):
    out = set()
    for w in re.split(r"[^a-z0-9]+", norm(text or "")):
        if len(w) >= 4 and w not in STOP:
            out.add(stem(w))
    return out


def _family(stems):
    """As raízes do perfil, mais as da mesma família (programador → informática, advogado → direito…)."""
    fam = set(stems)
    for s in stems:
        for k, v in SAME_FAMILY.items():
            if s.startswith(k) or (len(s) >= 5 and k.startswith(s)):
                fam.update(v)
    return fam


def _hits(profile, words):
    """Quantas raízes do perfil aparecem nas palavras (a começar igual, como na pesquisa)."""
    score = 0.0
    for p in profile:
        if len(p) < 4:
            continue
        if any(w.startswith(p) or (len(w) >= 5 and p.startswith(w)) for w in words):
            score += 0.4 if p in GENERIC else 1.0
    return score


def _age_days(at):
    try:
        t = datetime.fromisoformat(str(at).replace("Z", "")[:19])
    except (TypeError, ValueError):
        return 30.0
    return max(0.0, (datetime.now(timezone.utc).replace(tzinfo=None) - t).total_seconds() / 86400)


def new_seed():
    return random.SystemRandom().randrange(1, 2 ** 31)


def profile_terms(user):
    """O que diz o perfil: área/curso (pesa mais), serviço, interesse e apresentação."""
    if not user:
        return set(), set()
    keys = user.keys() if hasattr(user, "keys") else []
    get = lambda k: (user[k] if k in keys else None) or ""
    strong = _family(_stems(get("area")) | _stems(get("service")) | _stems(get("interest_area")))
    weak = _family(_stems(get("bio"))) - strong
    return strong, weak


def ranked_ids(user, where="p.status = 'aprovado'", params=(), seed=1):
    """Os ids das publicações pela ordem do Início para esta pessoa, e os que lhe são recomendados pela área."""
    db = get_db()
    rows = db.execute(
        f"""SELECT p.id, p.title, p.summary, p.description, p.category, p.subtype, p.looking_for, p.province, p.author_id,
                   COALESCE(p.approved_at, p.created_at) AS at, p.views,
                   u.area AS a_area, u.service AS a_service,
                   COALESCE(lk.n, 0) AS likes
            FROM projects p JOIN users u ON u.id = p.author_id
            LEFT JOIN (SELECT project_id, COUNT(*) AS n FROM likes GROUP BY project_id) lk ON lk.project_id = p.id
            WHERE ({where}) AND u.status != 'suspensa'
            ORDER BY COALESCE(p.approved_at, p.created_at) DESC, p.id DESC LIMIT {MAX_POOL}""", params).fetchall()
    if not rows:
        return [], set()
    rng = random.Random(seed)
    strong, weak = profile_terms(user)
    uid = user["id"] if user else None
    follows, cat_pref = set(), {}
    if uid:
        follows = {r[0] for r in db.execute("SELECT followed_id FROM follows WHERE follower_id = ?", (uid,))}
        # áreas de que gosta, guarda ou onde publica
        for cat, n in db.execute(
                """SELECT p.category, COUNT(*) FROM (
                       SELECT project_id FROM likes WHERE user_id = ?
                       UNION ALL SELECT project_id FROM saved_posts WHERE user_id = ?
                       UNION ALL SELECT id FROM projects WHERE author_id = ?) x
                   JOIN projects p ON p.id = x.project_id GROUP BY p.category""", (uid, uid, uid)):
            cat_pref[cat] = n
    total_pref = sum(cat_pref.values()) or 1
    province = (user["province"] if user and "province" in user.keys() else None) or ""

    related, others = [], []
    for r in rows:
        title = {stem(w) for w in re.split(r"[^a-z0-9]+", norm(r["title"] or "")) if len(w) >= 4}
        body = _stems(" ".join(x or "" for x in (r["summary"], r["subtype"], r["looking_for"], r["category"])))
        desc = _stems(r["description"])
        author = _stems(f"{r['a_area'] or ''} {r['a_service'] or ''}")
        topic = (3.0 * _hits(strong, title) + 2.0 * _hits(strong, body) + 1.0 * _hits(strong, desc) + 0.6 * _hits(strong, author)
                 + 0.8 * _hits(weak, title | body))
        topic = min(topic, 9.0)
        affinity = 2.0 * cat_pref.get(r["category"], 0) / total_pref
        social = 2.5 if r["author_id"] in follows else 0.0
        local = 0.5 if province and r["province"] == province else 0.0
        fresh = 2.5 * math.exp(-_age_days(r["at"]) / 21)
        popular = 0.6 * math.log1p(r["likes"] or 0) + 0.12 * math.log1p((r["views"] or 0) / 10)
        # as próprias publicações descem, menos a que acabou de publicar (nas primeiras 24 h fica lá em cima)
        own = 0.0
        if uid and r["author_id"] == uid:
            own = 8.0 if _age_days(r["at"]) < 1 else -3.0
        luck = rng.uniform(0, 3.0)
        # a raiz quadrada do tema: o que tem a ver com a área sobe, mas não fica sempre a mesma em 1.º lugar
        score = 2.2 * math.sqrt(topic) + affinity + social + local + fresh + popular + own + luck
        # só o autor ser da mesma área não chega para «Para ti»; as próprias publicações também não
        (related if topic >= 1.0 and not own else others).append((score, r["id"]))

    related.sort(reverse=True)
    others.sort(reverse=True)
    rec = {i for _, i in related}
    if not related:
        return [i for _, i in others], rec
    # recomendações primeiro, com uma descoberta a cada DISCOVERY_EVERY lugares (a 2.ª ou 3.ª, ao acaso)
    order, ri, oi, n = [], 0, 0, 0
    slot = rng.randint(DISCOVERY_EVERY - 1, DISCOVERY_EVERY)
    while ri < len(related) or oi < len(others):
        n += 1
        take_other = (n % slot == 0 and oi < len(others)) or ri >= len(related)
        if take_other:
            order.append(others[oi][1]); oi += 1
            slot = rng.randint(DISCOVERY_EVERY - 1, DISCOVERY_EVERY)
            n = 0
        else:
            order.append(related[ri][1]); ri += 1
    return order, rec
