"""Voz do Assistente virtual: transforma as respostas em áudio MP3 no servidor.

O áudio é feito no servidor (voz neural em português) para soar igual em todos os telemóveis, em vez de
depender das vozes instaladas em cada aparelho. Se o serviço de voz falhar, o navegador usa a sua própria voz.

Só se gera áudio para textos que o próprio assistente escreveu: cada resposta deixa um ficheiro .txt com um
código, e o endereço da voz só funciona para esses códigos (ninguém usa o servidor para ler textos à sorte).
"""
import asyncio
import hashlib
import os
import re
import tempfile
import threading
import time
from pathlib import Path

try:
    import edge_tts  # voz neural gratuita (sem chave)
except Exception:  # pragma: no cover - a app funciona sem voz no servidor
    edge_tts = None

DIR = Path(os.getenv("TTS_DIR") or Path(tempfile.gettempdir()) / "ej_tts")
VOICE = os.getenv("TTS_VOICE", "pt-PT-DuarteNeural")
RATE = os.getenv("TTS_RATE", "+4%")
TOKEN = re.compile(r"^[0-9a-f]{32}$")
MAX_AGE = 2 * 24 * 3600

_locks, _guard = {}, threading.Lock()
_last_clean = [0.0]


def enabled():
    return edge_tts is not None and os.getenv("TTS_ENABLED", "1") != "0"


def _lock_for(token):
    with _guard:
        lk = _locks.get(token)
        if lk is None:
            if len(_locks) > 500:
                _locks.clear()
            lk = _locks[token] = threading.Lock()
        return lk


def _clean_old():
    now = time.time()
    if now - _last_clean[0] < 3600:
        return
    _last_clean[0] = now
    try:
        for f in DIR.iterdir():
            if now - f.stat().st_mtime > MAX_AGE:
                f.unlink(missing_ok=True)
    except OSError:
        pass


def prepare(text):
    """Guarda o texto a ler e devolve o código do áudio (ou None se a voz estiver desligada)."""
    text = (text or "").strip()[:1500]
    if not text or not enabled():
        return None
    token = hashlib.sha256(f"{VOICE}|{RATE}|{text}".encode()).hexdigest()[:32]
    try:
        DIR.mkdir(parents=True, exist_ok=True)
        txt = DIR / f"{token}.txt"
        if not txt.exists():
            tmp = DIR / f"{token}.{os.getpid()}.{threading.get_ident()}.tmp"
            tmp.write_text(text, encoding="utf-8")
            os.replace(tmp, txt)
        _clean_old()
    except OSError:
        return None
    return token


async def _save(text, path):
    com = edge_tts.Communicate(text, VOICE, rate=RATE)
    await com.save(str(path))


def synth(token, log=None):
    """Devolve o caminho do MP3 desse código, a gerá-lo se ainda não existir. None se não for possível."""
    if not TOKEN.match(token or "") or not enabled():
        return None
    mp3, txt = DIR / f"{token}.mp3", DIR / f"{token}.txt"
    if mp3.exists() and mp3.stat().st_size > 0:
        return mp3
    if not txt.exists():
        return None
    with _lock_for(token):
        if mp3.exists() and mp3.stat().st_size > 0:
            return mp3
        tmp = DIR / f"{token}.{os.getpid()}.{threading.get_ident()}.part"
        try:
            asyncio.run(_save(txt.read_text(encoding="utf-8"), tmp))
            if tmp.stat().st_size < 200:
                raise RuntimeError("áudio vazio")
            os.replace(tmp, mp3)
            return mp3
        except Exception as exc:  # noqa: BLE001 - qualquer falha da voz passa para a voz do navegador
            if log:
                log.warning("Voz do assistente indisponível: %s", str(exc)[:200])
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
            return None


def warm(token, log=None):
    """Começa a gerar o áudio em segundo plano, para estar pronto quando o telemóvel o pedir."""
    if token:
        threading.Thread(target=synth, args=(token, log), daemon=True).start()
