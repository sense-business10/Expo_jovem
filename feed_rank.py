"""Ordem do Início, controlada pelos temas profissionais (a IA lê cada perfil e vê cada publicação — topics_ai.py).

Quem tem área no perfil vê, por esta ordem:
  1. publicações do MESMO tema da sua área («Para ti · Tecnologia e programação»), com
  2. publicações das ÁREAS PRÓXIMAS pelo meio («Área próxima · Design e artes»), uma a cada 2 ou 3;
  3. de vez em quando, publicações gerais sem tema (oportunidades, concursos, bolsas para todos);
  4. só no fim, depois de tudo o resto, as de temas sem relação (um programador não vê manicure no topo).
Dentro de cada nível contam a força do tema, as expos de que gosta, quem segue, a província, ser recente, os gostos e
um pouco de sorte diferente a cada visita. A «semente» muda sempre que se abre o Início, por isso a ordem muda ao
atualizar; «Ver mais» usa a mesma semente, para não repetir nem saltar publicações.
Quem ainda não tem área vê tudo misturado (recentes e com gostos primeiro), até preencher o perfil.
"""
import math
import random
from datetime import datetime, timezone

from db import get_db
from topics import LABEL, TOPICS, post_topics, refresh_user, user_topics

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


def viewer_topics(user, liked=None):
    """(temas da pessoa com pesos, áreas próximas) — guardados no perfil; a IA é chamada quando o perfil muda."""
    if not user:
        return {}, set()
    from flask import current_app
    from topics_ai import user_later
    app = current_app._get_current_object()
    main, near = refresh_user(get_db(), user, on_change=lambda uid: user_later(app, uid))
    weights = user_topics(user, liked)
    for i, t in enumerate(main):  # os temas guardados (da IA, quando já leu o perfil) pesam mais
        weights[t] = weights.get(t, 0) + 6 - i
    near = set(near) - set(weights)
    return weights, near


def ranked_ids(user, where="p.status = 'aprovado'", params=(), seed=1):
    """Os ids das publicações pela ordem do Início para esta pessoa, e {id: frase} das recomendadas."""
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
            for t, _ in sorted((topics_of.get(pid) or {}).items(), key=lambda x: -x[1])[:2]:
                liked[t] = liked.get(t, 0) + 1
        for pid in mine + own_ids:  # expos de que gosta, guarda ou onde publica
            c = cat_of.get(pid)
            if c:
                cat_pref[c] = cat_pref.get(c, 0) + 1
    mine_t, near_t = viewer_topics(user, liked)
    total_pref = sum(cat_pref.values()) or 1
    province = (user["province"] if user and "province" in user.keys() else None) or ""

    same, near, plain, far, why = [], [], [], [], {}
    for r in rows:
        pt = topics_of[r["id"]]
        shared = [t for t in pt if t in mine_t]
        close = [t for t in pt if t in near_t]
        topic = sum(min(pt[t], 8) * (1 + min(mine_t[t], 6) / 6) for t in shared) + 0.5 * sum(min(pt[t], 8) for t in close)
        affinity = 1.5 * cat_pref.get(r["category"], 0) / total_pref
        social = 2.5 if r["author_id"] in follows else 0.0
        local = 0.5 if province and r["province"] == province else 0.0
        fresh = 2.5 * math.exp(-_age_days(r["at"]) / 21)
        popular = 0.6 * math.log1p(r["likes"] or 0) + 0.12 * math.log1p((r["views"] or 0) / 10)
        own = 0.0
        if uid and r["author_id"] == uid:  # as próprias descem, menos a que acabou de publicar (24 h lá em cima)
            own = 8.0 if _age_days(r["at"]) < 1 else -3.0
        luck = rng.uniform(0, 3.0)
        # a raiz quadrada do tema: o que é da área sobe, mas não fica sempre a mesma em 1.º lugar
        score = 2.2 * math.sqrt(min(topic, 12.0)) + affinity + social + local + fresh + popular + own + luck
        item = (score, r["id"])
        if own > 0:
            same.append((score + 20, r["id"]))       # acabou de publicar: vê-a logo
        elif not mine_t:
            plain.append(item)                       # perfil sem área: tudo junto
        elif shared and not own:
            same.append(item)
            why[r["id"]] = "Para ti · " + LABEL[max(shared, key=lambda t: pt[t])]
        elif close and not own:
            near.append(item)
            why[r["id"]] = "Área próxima · " + LABEL[max(close, key=lambda t: pt[t])]
        elif not pt or own or r["author_id"] in follows:
            plain.append(item)                       # sem tema (oportunidades gerais), as próprias e as de quem segue
        else:
            far.append(item)                         # tema sem relação: só depois de tudo o resto
    for lst in (same, near, plain, far):
        lst.sort(reverse=True)
    if not mine_t:
        return [i for _, i in same + plain + far], why

    # mesma área, com uma da área próxima a cada 2 ou 3, e uma geral a cada 5 ou 6
    order, si, ni, pi = [], 0, 0, 0
    gap_near, gap_plain, since_near, since_plain = rng.randint(2, 3), rng.randint(5, 6), 0, 0
    while si < len(same) or ni < len(near) or pi < len(plain):
        since_near += 1
        since_plain += 1
        if pi < len(plain) and (since_plain >= gap_plain or (si >= len(same) and ni >= len(near))):
            order.append(plain[pi][1]); pi += 1; since_plain = 0; gap_plain = rng.randint(5, 6)
        elif ni < len(near) and (since_near >= gap_near or si >= len(same)):
            order.append(near[ni][1]); ni += 1; since_near = 0; gap_near = rng.randint(2, 3)
        elif si < len(same):
            order.append(same[si][1]); si += 1
    order += [i for _, i in far]
    return order, why


def people_for(user, limit=12, seed=1):
    """Pessoas da mesma área (e das áreas próximas) para seguir: perfis do mesmo tema, online e da província primeiro."""
    if not user:
        return []
    db = get_db()
    mine, near = viewer_topics(user)
    if not mine:
        return []
    rng = random.Random(seed * 7 + 1)
    follows = {r[0] for r in db.execute("SELECT followed_id FROM follows WHERE follower_id = ?", (user["id"],))}
    rows = db.execute(
        """SELECT id, full_name, avatar, area, service, interest_area, bio, province, municipality, badge AS verified,
                  topics, topics_near, topics_src, last_seen_at, show_active
           FROM users WHERE status = 'ativa' AND official = 0 AND role != 'admin' AND id != ?
             AND COALESCE(in_directory, 1) = 1
           ORDER BY COALESCE(last_seen_at, created_at) DESC LIMIT 3000""", (user["id"],)).fetchall()
    from presence import ONLINE_SECONDS
    picks = []
    for r in rows:
        if r["id"] in follows:
            continue
        their, _ = refresh_user(db, r)
        shared = [t for t in their if t in mine]
        close = [t for t in their if t in near]
        if not shared and not close:
            continue
        online = 0.0
        if r["last_seen_at"] and r["show_active"]:
            online = 2.0 if _age_days(r["last_seen_at"]) * 86400 < ONLINE_SECONDS else 0.0
        score = (6.0 if shared else 2.0) + online + (1.0 if r["province"] == user["province"] else 0.0) \
            + (0.5 if r["avatar"] else 0.0) + rng.uniform(0, 2.0)
        label = LABEL[(shared or close)[0]]
        picks.append((score, {"id": r["id"], "full_name": r["full_name"], "avatar": r["avatar"], "verified": r["verified"],
                              "area": r["area"] or label, "province": r["province"], "same": bool(shared),
                              "online": online > 0}))
    picks.sort(key=lambda x: -x[0])
    return [p for _, p in picks[:limit]]
