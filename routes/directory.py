"""Profissionais e fornecedores: escolher a província, o município e a categoria de serviço e encontrar quem está
disponível na região, com nome, serviço e fotos do trabalho."""
import re
from pathlib import Path

from flask import Blueprint, abort, current_app, jsonify, render_template, request, send_from_directory

from constants import AREA_GROUPS, AREAS, PROVINCES
from db import get_db
from security import current_user

bp = Blueprint("directory", __name__)

PAGE = 24
# Só aparecem adultos que escolheram aparecer, com a conta ativa e o perfil completo
LISTED = """u.role = 'jovem' AND u.status = 'ativa' AND u.profile_done = 1 AND u.in_directory = 1
            AND COALESCE(u.area, '') != '' AND u.birth_date IS NOT NULL AND u.birth_date <= date('now', '-18 years')"""


def _filters(args):
    where, params = [LISTED], []
    prov = args.get("provincia", "")
    if prov in PROVINCES:
        where.append("u.province = ?"); params.append(prov)
    else:
        prov = ""
    muni = (args.get("municipio") or "").strip()[:80]
    if muni and prov:
        where.append("u.municipality = ? COLLATE NOCASE"); params.append(muni)
    else:
        muni = ""
    cat = args.get("categoria", "")
    if cat.startswith("g:") and cat[2:] in AREA_GROUPS:
        items = AREA_GROUPS[cat[2:]]
        where.append(f"u.area IN ({','.join('?' * len(items))})"); params += items
    elif cat == "outras":
        where.append(f"u.area NOT IN ({','.join('?' * len(AREAS))})"); params += AREAS
    elif cat in AREAS:
        where.append("u.area = ?"); params.append(cat)
    else:
        cat = ""
    q = " ".join((args.get("q") or "").split())[:60]
    if q:
        like = f"%{q}%"
        where.append("(u.full_name LIKE ? OR u.area LIKE ? OR u.service LIKE ? OR u.municipality LIKE ?)")
        params += [like, like, like, like]
    return " AND ".join(where), params, {"provincia": prov, "municipio": muni, "categoria": cat, "q": q}


def _municipalities(province, listed_only=True):
    if province not in PROVINCES:
        return []
    cond = LISTED if listed_only else "u.status = 'ativa'"
    rows = get_db().execute(
        f"""SELECT u.municipality AS m, COUNT(*) AS n FROM users u WHERE {cond} AND u.province = ?
            AND COALESCE(u.municipality, '') != '' GROUP BY u.municipality COLLATE NOCASE ORDER BY u.municipality""",
        (province,)).fetchall()
    return [{"name": r["m"], "n": r["n"]} for r in rows]


@bp.route("/profissionais")
def index():
    where, params, sel = _filters(request.args)
    offset = max(0, request.args.get("mais", 0, type=int))
    db = get_db()
    total = db.execute(f"SELECT COUNT(*) FROM users u WHERE {where}", params).fetchone()[0]
    rows = [dict(r) for r in db.execute(
        f"""SELECT u.id, u.full_name, u.avatar, u.badge AS verified, u.area, u.province, u.municipality, u.service, u.service_photos
            FROM users u WHERE {where}
            ORDER BY (COALESCE(u.service_photos, '') != '') + (COALESCE(u.service, '') != '') DESC,
                     u.last_seen_at DESC, u.id DESC LIMIT ? OFFSET ?""", (*params, PAGE + 1, offset)).fetchall()]
    more = len(rows) > PAGE
    rows = rows[:PAGE]
    for r in rows:
        r["photos"] = [p for p in (r["service_photos"] or "").split(",") if p]
    me = current_user()
    tpl = "directory/_cards.html" if request.headers.get("X-Requested-With") == "fetch" else "directory/index.html"
    return render_template(tpl, rows=rows, total=total, sel=sel, more=more, next_offset=offset + PAGE,
                           provinces=PROVINCES, groups=AREA_GROUPS, me=me,
                           municipalities=_municipalities(sel["provincia"]))


@bp.route("/profissionais/municipios")
def municipalities():
    """Municípios já usados numa província (para sugerir ao escrever e para o filtro da pesquisa)."""
    listed = request.args.get("todos") != "1"
    return jsonify(municipios=_municipalities(request.args.get("provincia", ""), listed_only=listed))


@bp.route("/profissionais/foto/<name>")
def photo(name):
    """Fotos do serviço: só de contas ativas."""
    name = Path(name).name
    if not re.fullmatch(r"[0-9a-f]{32}\.(?:jpe?g|png|webp)", name):
        abort(404)
    row = get_db().execute(
        "SELECT status FROM users WHERE ',' || COALESCE(service_photos, '') || ',' LIKE ?", (f"%,{name},%",)).fetchone()
    if not row or row["status"] in ("eliminada", "suspensa"):
        abort(404)
    resp = send_from_directory(current_app.config["UPLOAD_FOLDER"], name, max_age=86400)
    resp.headers["Content-Disposition"] = "inline"
    return resp
