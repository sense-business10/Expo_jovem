"""Configuração da aplicação Expo Empodera+.

Os valores sensíveis vêm de variáveis de ambiente (ficheiro .env).
Nunca escrevas a SECRET_KEY diretamente no código.
"""
import os
import secrets
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


# Onde ficam a base de dados e os ficheiros enviados:
# - DATA_DIR (ou o volume do Railway, que o Railway indica em RAILWAY_VOLUME_MOUNT_PATH): servidor com disco, dados reais
# - Vercel: só a pasta /tmp aceita escrita e é apagada de vez em quando -> versão de demonstração
# - no computador: a pasta instance/
ON_VERCEL = bool(os.getenv("VERCEL"))
ON_RAILWAY = any(k.startswith("RAILWAY_") for k in os.environ)
_DATA_ENV = os.getenv("DATA_DIR") or os.getenv("RAILWAY_VOLUME_MOUNT_PATH")
if _DATA_ENV:
    DATA_DIR = Path(_DATA_ENV)
elif ON_VERCEL:
    DATA_DIR = Path("/tmp/expo_jovem")
else:
    DATA_DIR = BASE_DIR / "instance"


def _bool(name, default=False):
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "sim"}


class Config:
    # --- Segurança (S10) ---
    SECRET_KEY = os.getenv("SECRET_KEY") or secrets.token_hex(32)
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = _bool("SESSION_COOKIE_SECURE", False)  # True em produção (HTTPS)
    PERMANENT_SESSION_LIFETIME = timedelta(minutes=int(os.getenv("SESSION_MINUTES", "30")))

    # --- Base de dados e ficheiros ---
    DATABASE = os.getenv("DATABASE", str(DATA_DIR / "expo_jovem.sqlite"))
    UPLOAD_FOLDER = os.getenv("UPLOAD_FOLDER", str(DATA_DIR / "uploads"))
    # Demonstração: com a base de dados vazia, cria contas e publicações de exemplo (ligado por omissão na Vercel)
    DEMO_MODE = _bool("DEMO_MODE", ON_VERCEL)
    # Atrás do proxy HTTPS do Railway/Vercel: confiar em X-Forwarded-Proto/For (endereço e esquema corretos)
    BEHIND_PROXY = _bool("BEHIND_PROXY", ON_RAILWAY or ON_VERCEL)
    # Restaurar uma cópia de segurança no servidor (página /restaurar). Só existe enquanto esta chave estiver definida.
    RESTORE_TOKEN = os.getenv("RESTORE_TOKEN", "")
    MAX_CONTENT_LENGTH = 150 * 1024 * 1024  # pedido inteiro: fotos + 2 vídeos + PDF
    MAX_VIDEO_BYTES = 50 * 1024 * 1024
    MAX_IMAGE_BYTES = 4 * 1024 * 1024  # sem Pillow: o telemóvel reduz as fotos antes de enviar
    MAX_IMAGE_UPLOAD_BYTES = 30 * 1024 * 1024  # com Pillow: o servidor aceita a foto original e reduz ele próprio
    MAX_PDF_BYTES = 5 * 1024 * 1024
    MAX_AUDIO_BYTES = 12 * 1024 * 1024  # mensagens de voz (até 5 minutos)

    # --- Negócio ---
    APP_NAME = "Expo Empodera+"
    BASE_URL = os.getenv("BASE_URL", "http://127.0.0.1:5050")
    EVENT_START = "2027-03-26T09:00:00"
    EVENT_CITY = "Dundo, Lunda-Norte"
    MIN_AGE = 14
    MAX_AGE = 35
    LOGIN_MAX_ATTEMPTS = 5
    LOGIN_LOCK_MINUTES = 15
    CONTACTS_PER_DAY = 20
    PROJECTS_PER_PAGE = 12

    # Em desenvolvimento não há servidor de email: os links de confirmação
    # aparecem no terminal e numa mensagem no ecrã.
    DEV_SHOW_EMAIL_LINKS = _bool("DEV_SHOW_EMAIL_LINKS", True)
    # Email real (SMTP). Vazio = modo desenvolvimento (links no terminal).
    MAIL_SERVER = os.getenv("MAIL_SERVER", "")
    MAIL_PORT = int(os.getenv("MAIL_PORT", "587"))
    MAIL_SECURITY = os.getenv("MAIL_SECURITY", "starttls")  # starttls | ssl | none
    MAIL_USERNAME = os.getenv("MAIL_USERNAME", "")
    MAIL_PASSWORD = os.getenv("MAIL_PASSWORD", "")
    MAIL_FROM = os.getenv("MAIL_FROM", "sensebusiness10@gmail.com")  # remetente validado na Brevo
    BREVO_API_KEY = os.getenv("BREVO_API_KEY", "")  # no Railway: os emails vão pela API da Brevo (HTTPS)
    APPS_SCRIPT_URL = os.getenv("APPS_SCRIPT_URL", "")  # ou pelo Gmail, com o Google Apps Script (tools/apps_script_email.gs)
    APPS_SCRIPT_SECRET = os.getenv("APPS_SCRIPT_SECRET", "")
    # Entrar com Google / Apple (vazio = botão mostra que ainda não está ativo)
    # Entrar com Google pelo Firebase Authentication (como no Império Muambumba e na Townly).
    # Estes valores são a «firebaseConfig» da app Web no Firebase: são públicos (vão para o navegador), não são segredos.
    # O projeto Firebase da Expo Empodera+ já vem aqui; no Railway basta pôr FIREBASE_API_KEY.
    FIREBASE_API_KEY = os.getenv("FIREBASE_API_KEY", "")
    FIREBASE_AUTH_DOMAIN = os.getenv("FIREBASE_AUTH_DOMAIN", "expo-jovem.firebaseapp.com")
    FIREBASE_PROJECT_ID = os.getenv("FIREBASE_PROJECT_ID", "expo-jovem")
    # Assistente virtual: com esta chave (console.anthropic.com) o assistente também responde com IA.
    # Sem ela, responde só com a base de conhecimento da app (grátis).
    ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
    ASSISTANT_MODEL = os.getenv("ASSISTANT_MODEL", "claude-haiku-5-5")
    # Alternativas com plano gratuito: Google Gemini (aistudio.google.com) ou Groq (console.groq.com)
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
    GEMINI_MODEL = os.getenv("GEMINI_MODEL", "")
    GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
    GROQ_MODEL = os.getenv("GROQ_MODEL", "")
    FIREBASE_APP_ID = os.getenv("FIREBASE_APP_ID", "1:663018518065:web:a9b382c15099aa05258710")
    GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "")
    GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET", "")
    APPLE_CLIENT_ID = os.getenv("APPLE_CLIENT_ID", "")      # o "Services ID", ex.: ao.expojovem.web
    APPLE_TEAM_ID = os.getenv("APPLE_TEAM_ID", "")
    APPLE_KEY_ID = os.getenv("APPLE_KEY_ID", "")
    APPLE_PRIVATE_KEY_FILE = os.getenv("APPLE_PRIVATE_KEY_FILE", "")  # caminho do ficheiro .p8
    # ou o conteúdo do .p8 colado diretamente (útil no Railway). "\n" escritos à mão também funcionam.
    APPLE_PRIVATE_KEY = os.getenv("APPLE_PRIVATE_KEY", "").replace("\\n", "\n").strip()
    # Em desenvolvimento, as páginas mudam logo que um template é alterado (em produção: false)
    TEMPLATES_AUTO_RELOAD = _bool("TEMPLATES_AUTO_RELOAD", True)
