"""Ordem do Início: primeiro o que é do mesmo tema profissional de quem vê, misturado com descobertas.

Cada publicação tem temas (topics.py): os que a IA viu na imagem e no texto (topics_ai.py) e os que saem das
palavras do título, do resumo e da descrição. Cada perfil tem temas pela área/curso, serviço, interesse,
apresentação e pelo que a pessoa costuma gostar ou guardar. «Para ti» = os dois têm um tema em comum.

Também contam: as expos de que a pessoa gosta, quem ela segue, a província, ser recente e ter gostos, e um pouco
de sorte diferente a cada visita. A lista alterna recomendações com publicações de outros temas (de 2 em 2 ou de
3 em 3 entra uma), para ninguém ficar só com um assunto. A «semente» muda sempre que se abre o Início, por isso a
ordem muda ao atualizar; «Ver mais» usa a mesma semente, para não repetir nem saltar publicações.
"""
import math
import random
from datetime import datetime, timezone

from db import get_db
from topics import LABEL, post_topics, user_topics

MAX_POOL = 1500          # publicações mais recentes consideradas
DISCOVERY_EVERY = 3      # a cada 2 ou 3 lugares, um vai para uma publicação de outro tema


def _age_days(at):
    try:
        t = datetime.fromisoformat(str(at).replace("Z", "")[:19])
    except (TypeError, ValueError):
        return 30.0
    return max(0.0, (datetime.now(timezone.utc).replace(tzinfo=None) - t).total_seconds() / 86400)


def new_seed():
    return random.SystemRandom().randrange(1, 2 ** 31)


def ranked_ids(user, where="p.status = 'aprovado'", params=(), seed=1):
    """Os ids das publicações pela ordem do Início para esta pessoa, e {id: tema} das que lhe são recomendadas."""
    db = get_db()
    rows = db.execute(
        f"""SELECT p.id, p.title, p.summary, p.description, p.looking_for, p.category, p.province, p.author_id,
                   p.topics_ai, COALESCE(p.approved_at, p.created_at) AS at, p.views, COALESCE(lk.n, 0) AS likes
            FROM projects p JOIN users u ON u.id = p.author_id
            LEFT JOIN (SELECT project_id, COUNT(*) AS n FROM likes GROUP BY project_id) lk ON lk.project_id = p.id
            WHERE ({where}) AND u.status != 'suspensa'
            ORDER BY COALESCE(p.approved_at, p.created_at) DESC, p.id DESC LIMIT {MAX_POOL}""", params).fetchall()
    if not rows:
        return [], {}
    rng = random.Random(seed)
    topics_of = {r["id"]: post_topics(r) for r in rows}
    uid = user["id"] if user else None
    follows, cat_pref, liked = set(), {}, {}
    if uid:
        follows = {r[0] for r in db.execute("SELECT followed_id FROM follows WHERE follower_id = ?", (uid,))}
        mine = [r[0] for r in db.execute(
            """SELECT project_id FROM likes WHERE user_id = ? UNION ALL SELECT project_id FROM saved_posts WHERE user_id = ?
               ORDER BY 1 DESC LIMIT 200""", (uid, uid))]
        own_ids = [r[0] for r in db.execute("SELECT id FROM projects WHERE author_id = ?", (uid,))]
        cat_of = {r["id"]: r["category"] for r in rows}
        for pid in mine:
            for t, v in sorted((topics_of.get(pid) or {}).items(), key=lambda x: -x[1])[:2]:
                liked[t] = liked.get(t, 0) + 1
        for pid in mine + own_ids:  # expos de que gosta, guarda ou onde publica
            c = cat_of.get(pid)
            if c:
                cat_pref[c] = cat_pref.get(c, 0) + 1
    mine_t = user_topics(user, liked)
    total_pref = sum(cat_pref.values()) or 1
    province = (user["province"] if user and "province" in user.keys() else None) or ""

    related, others, why = [], [], {}
    for r in rows:
        pt = topics_of[r["id"]]
        shared = [t for t in pt if t in mine_t]
        topic = min(12.0, sum(min(pt[t], 8) * (1 + min(mine_t[t], 6) / 6) for t in shared))
        affinity = 1.5 * cat_pref.get(r["category"], 0) / total_pref
        social = 2.5 if r["author_id"] in follows else 0.0
        local = 0.5 if province and r["province"] == province else 0.0
        fresh = 2.5 * math.exp(-_age_days(r["at"]) / 21)
        popular = 0.6 * math.log1p(r["likes"] or 0) + 0.12 * math.log1p((r["views"] or 0) / 10)
        # as próprias publicações descem, menos a que acabou de publicar (nas primeiras 24 h fica lá em cima)
        own = 0.0
        if uid and r["author_id"] == uid:
            own = 8.0 if _age_days(r["at"]) < 1 else -3.0
        luck = rng.uniform(0, 3.0)
        # a raiz quadrada do tema: o que é do mesmo tema sobe, mas não fica sempre a mesma em 1.º lugar
        score = 2.2 * math.sqrt(topic) + affinity + social + local + fresh + popular + own + luck
        if shared and not own:
            related.append((score, r["id"]))
            why[r["id"]] = LABEL[max(shared, key=lambda t: pt[t])]
        else:
            others.append((score, r["id"]))

    related.sort(reverse=True)
    others.sort(reverse=True)
    if not related:
        return [i for _, i in others], why
    # recomendações primeiro, com uma descoberta a cada 2 ou 3 lugares (ao acaso)
    order, ri, oi, n = [], 0, 0, 0
    slot = rng.randint(DISCOVERY_EVERY - 1, DISCOVERY_EVERY)
    while ri < len(related) or oi < len(others):
        n += 1
        if (n % slot == 0 and oi < len(others)) or ri >= len(related):
            order.append(others[oi][1]); oi += 1
            slot = rng.randint(DISCOVERY_EVERY - 1, DISCOVERY_EVERY)
            n = 0
        else:
            order.append(related[ri][1]); ri += 1
    return order, why
