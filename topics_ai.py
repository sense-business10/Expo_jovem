"""A IA vê a imagem de capa (e lê o título e o texto) de cada publicação e diz de que tema é.

Usa o modelo de visão da Groq com a mesma chave do assistente (GROQ_API_KEY). Corre em segundo plano:
  - logo a seguir a publicar ou editar uma publicação;
  - ao arrancar o servidor, para as publicações que ainda não foram vistas (umas dezenas de cada vez).
Guarda em projects.topics_ai as chaves dos temas (topics.TOPICS) e em topics_ai_note uma frase sobre a imagem.
Sem chave, sem rede ou se a IA falhar, fica tudo como estava e o Início usa só as palavras do texto.
"""
import base64
import io
import json
import logging
import os
import re
import threading
import time
import urllib.error
import urllib.request

from topics import TOPICS

log = logging.getLogger(__name__)
URL = "https://api.groq.com/openai/v1/chat/completions"
MODELS = ("qwen/qwen3.6-27b", "qwen/qwen3.8-27b", "meta-llama/llama-4-scout-17b-16e-instruct",
          "meta-llama/llama-4-maverick-17b-128e-instruct")
BACKFILL = 60     # publicações vistas por arranque
PAUSE = 2.5       # segundos entre pedidos, para não esgotar a quota grátis
_lock = threading.Lock()


def enabled(app):
    if not (app.config.get("GROQ_API_KEY") or "").strip():
        return False
    on_server = app.config.get("ON_RAILWAY") or any(k.startswith("RAILWAY_") for k in os.environ)
    return os.getenv("AUTO_TOPICS", "1" if on_server else "0") == "1"


def _image_data_url(path):
    """A foto reduzida (até 768 px, JPEG), em data URL; None se não houver ou não abrir."""
    try:
        from PIL import Image, ImageOps
        try:
            import pillow_heif
            pillow_heif.register_heif_opener()
        except Exception:  # noqa: BLE001
            pass
        with Image.open(path) as im:
            im = ImageOps.exif_transpose(im).convert("RGB")
            im.thumbnail((768, 768))
            buf = io.BytesIO()
            im.save(buf, "JPEG", quality=80)
        return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
    except Exception:  # noqa: BLE001
        return None


def _prompt(p):
    temas = "\n".join(f"- {k}: {v[0]}" for k, v in TOPICS.items())
    text = "\n".join(x for x in (f"Título: {p['title'] or ''}", f"Resumo: {p['summary'] or ''}",
                                 f"Texto: {(p['description'] or '')[:1500]}") if x.split(': ', 1)[1].strip())
    return ("Classifica esta publicação de uma plataforma angolana onde jovens mostram projetos, serviços e oportunidades.\n"
            "Olha para a imagem (se houver) e para o texto, e diz de que área profissional é.\n\n"
            f"Temas possíveis (usa só estas chaves):\n{temas}\n\n{text}\n\n"
            "Responde SÓ com JSON, assim: {\"temas\": [\"chave\"], \"imagem\": \"o que a imagem mostra, em 8 a 15 palavras\"}\n"
            "Põe 1 a 3 temas, o mais importante primeiro. Se nenhum servir, \"temas\": [].")


def _ask(key, content):
    last = None
    model_env = os.getenv("GROQ_VISION_MODEL", "").strip()
    for model in dict.fromkeys([m for m in (model_env, *MODELS) if m]):
        body = {"model": model, "temperature": 0.1, "max_tokens": 700,
                "messages": [{"role": "user", "content": content}]}
        req = urllib.request.Request(URL, data=json.dumps(body).encode(), method="POST", headers={
            "content-type": "application/json", "accept": "application/json", "user-agent": "ExpoEmpodera/1.4",
            "authorization": "Bearer " + key})
        try:
            with urllib.request.urlopen(req, timeout=40) as r:
                data = json.loads(r.read().decode("utf-8", "replace"))
            return ((data.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
        except urllib.error.HTTPError as exc:
            last = exc
            if exc.code == 429:
                raise
            if exc.code in (400, 404, 413, 422):  # este modelo não existe ou não aceita: tenta o seguinte
                continue
            raise
    raise last or RuntimeError("sem modelo")


def _parse(text):
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S)
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return [], ""
    try:
        data = json.loads(m.group(0))
    except ValueError:
        return [], ""
    keys = [str(k).strip().lower() for k in (data.get("temas") or []) if isinstance(k, str)]
    keys = [k for k in dict.fromkeys(keys) if k in TOPICS][:3]
    return keys, str(data.get("imagem") or "")[:200]


def tag(app, pid):
    """Vê uma publicação e guarda os temas. Devolve as chaves, ou None se não foi possível."""
    from db import get_db
    db = get_db()
    p = db.execute("SELECT id, title, summary, description FROM projects WHERE id = ?", (pid,)).fetchone()
    if not p:
        return None
    img = db.execute("""SELECT stored_name FROM project_images WHERE project_id = ? AND COALESCE(kind, 'image') = 'image'
                        ORDER BY position, id LIMIT 1""", (pid,)).fetchone()
    content = [{"type": "text", "text": _prompt(p)}]
    if img:
        url = _image_data_url(os.path.join(app.config["UPLOAD_FOLDER"], os.path.basename(img["stored_name"])))
        if url:
            content.append({"type": "image_url", "image_url": {"url": url}})
    keys, note = _parse(_ask(app.config["GROQ_API_KEY"].strip(), content))
    db.execute("UPDATE projects SET topics_ai = ?, topics_ai_note = ?, topics_ai_at = CURRENT_TIMESTAMP WHERE id = ?",
               (",".join(keys), note, pid))
    db.commit()
    return keys


def _run(app, ids):
    with _lock, app.app_context():
        for n, pid in enumerate(ids):
            try:
                keys = tag(app, pid)
                log.info("Temas da publicação %s: %s", pid, keys)
            except urllib.error.HTTPError as exc:
                log.warning("Temas por IA: a Groq respondeu %s; paro por agora", exc.code)
                return
            except Exception as exc:  # noqa: BLE001 - rede ou resposta inválida: fica para a próxima
                log.warning("Temas por IA indisponíveis (%s)", exc.__class__.__name__)
                return
            if n + 1 < len(ids):
                time.sleep(PAUSE)


def tag_later(app, pid):
    """Depois de publicar ou editar: vê a publicação em segundo plano (não atrasa a página)."""
    if enabled(app):
        threading.Thread(target=_run, args=(app, [pid]), daemon=True).start()


def backfill_later(app):
    """Ao arrancar: vê as publicações publicadas que ainda não têm temas da IA."""
    if not enabled(app):
        return
    from db import get_db
    with app.app_context():
        ids = [r[0] for r in get_db().execute(
            """SELECT id FROM projects WHERE status = 'aprovado' AND topics_ai_at IS NULL
               ORDER BY COALESCE(approved_at, created_at) DESC LIMIT ?""", (BACKFILL,))]
    if ids:
        threading.Thread(target=lambda: (time.sleep(8), _run(app, ids)), daemon=True).start()
