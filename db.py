"""Ligação à base de dados SQLite e comandos de linha de comandos."""
import secrets
import sqlite3
from pathlib import Path

import click
from flask import current_app, g
from werkzeug.security import generate_password_hash


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"], detect_types=sqlite3.PARSE_DECLTYPES)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(_exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = get_db()
    schema = Path(current_app.root_path, "schema.sql").read_text(encoding="utf-8")
    db.executescript(schema)
    _migrate(db)
    db.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('voting_open', '0')")
    # Áudios anteriores a esta função: não se sabe quem os ouviu, por isso não aparecem como «Por ouvir»
    db.execute("""INSERT OR IGNORE INTO settings (key, value)
                  SELECT 'audio_listens_from', COALESCE(MAX(id), 0) FROM messages""")
    db.commit()


def _fill_image_sizes(db):
    """Fotos publicadas antes de se guardar o tamanho: lê-o do ficheiro (0 = não deu para ler; não se tenta outra vez)."""
    from imagesize import image_size
    folder = Path(current_app.config["UPLOAD_FOLDER"])
    for r in db.execute("SELECT id, stored_name FROM project_images WHERE width IS NULL AND kind = 'image'").fetchall():
        size = image_size(folder / Path(r["stored_name"]).name) or (0, 0)
        db.execute("UPDATE project_images SET width = ?, height = ? WHERE id = ?", (size[0], size[1], r["id"]))


def _fill_areas(db):
    """Uma só vez: contas criadas antes de existir a área ficam com o curso ou profissão que escreveram no registo
    («Área de interesse») ou na apresentação. Não mexe em quem já tem área; cada pessoa pode mudar no perfil."""
    from areas import infer_area
    if db.execute("SELECT 1 FROM settings WHERE key = 'areas_v1'").fetchone():
        return
    rows = db.execute("""SELECT id, interest_area, bio FROM users WHERE role IN ('jovem', 'investidor')
                         AND status != 'eliminada' AND COALESCE(area, '') = ''""").fetchall()
    for r in rows:
        area = infer_area(r["interest_area"] or "", r["bio"] or "")
        if area:
            db.execute("UPDATE users SET area = ? WHERE id = ?", (area, r["id"]))
            db.execute("INSERT INTO audit_log (user_id, action, details) VALUES (?, 'AREA_AUTO', ?)",
                       (r["id"], f"Área preenchida a partir do registo: {area}"))
    db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('areas_v1', ?)", (str(len(rows)),))


def _migrate(db):
    """Atualiza bases de dados criadas pela primeira versão (sem perder dados)."""
    # A equipa já não aprova contas: as que ficaram à espera passam a ativas
    db.execute("UPDATE users SET status = 'ativa' WHERE status = 'pendente_aprovacao'")
    # Confirmar o email deixou de ser condição para entrar: fica guardado à parte (email_confirmed)
    ucols0 = {r[1] for r in db.execute("PRAGMA table_info(users)").fetchall()}
    if ucols0 and "email_confirmed" not in ucols0:
        db.execute("ALTER TABLE users ADD COLUMN email_confirmed INTEGER NOT NULL DEFAULT 0")
        db.execute("UPDATE users SET email_confirmed = 1 WHERE status != 'pendente_email'")
    if ucols0:
        db.execute("UPDATE users SET status = 'ativa' WHERE status = 'pendente_email'")
        # menores: a conta deixou de esperar pelo encarregado; o encarregado indicado passa a receber os contactos
        db.execute("UPDATE users SET status = 'ativa' WHERE status = 'pendente_encarregado'")
        db.execute("UPDATE guardians SET approved_at = CURRENT_TIMESTAMP WHERE approved_at IS NULL")
    from constants import LEGACY_CATEGORIES
    cols = {r[1] for r in db.execute("PRAGMA table_info(projects)").fetchall()}
    for col in ("subtype", "deadline", "apply_url", "topics_ai", "topics_ai_note", "topics_ai_at"):
        if col not in cols:
            db.execute(f"ALTER TABLE projects ADD COLUMN {col} TEXT")
    ucols = {r[1] for r in db.execute("PRAGMA table_info(users)").fetchall()}
    for col, ddl in (("reset_code_hash", "TEXT"), ("reset_attempts", "INTEGER NOT NULL DEFAULT 0"), ("reset_sent_at", "TEXT"), ("reset_code_plain", "TEXT"),
                     ("area", "TEXT"), ("municipality", "TEXT"), ("service", "TEXT"), ("service_photos", "TEXT"),
                     ("in_directory", "INTEGER NOT NULL DEFAULT 1"), ("profile_done", "INTEGER NOT NULL DEFAULT 1")):
        if ucols and col not in ucols:
            db.execute(f"ALTER TABLE users ADD COLUMN {col} {ddl}")  # registo simples e pesquisa de profissionais
    if ucols and "verified" not in ucols:
        # As organizações passaram a ativar a conta sozinhas; as que já estavam ativas tinham sido aprovadas pela equipa
        db.execute("ALTER TABLE users ADD COLUMN verified INTEGER NOT NULL DEFAULT 0")
        db.execute("UPDATE users SET verified = 1 WHERE role IN ('investidor', 'instituicao') AND status = 'ativa'")
    icols = {r[1] for r in db.execute("PRAGMA table_info(project_images)").fetchall()}
    if icols and "width" not in icols:
        db.execute("ALTER TABLE project_images ADD COLUMN width INTEGER")
        db.execute("ALTER TABLE project_images ADD COLUMN height INTEGER")
    if icols:
        _fill_image_sizes(db)
    if ucols:
        db.execute("CREATE INDEX IF NOT EXISTS idx_users_directory ON users(province, area)")
        _fill_areas(db)
    mcols = {r[1] for r in db.execute("PRAGMA table_info(messages)").fetchall()}
    if mcols and "project_id" not in mcols:
        db.execute("ALTER TABLE messages ADD COLUMN project_id INTEGER")  # publicação partilhada numa conversa
    if mcols and "poll_multi" not in mcols:
        db.execute("ALTER TABLE messages ADD COLUMN poll_multi INTEGER NOT NULL DEFAULT 0")  # sondagens
    if mcols and "reply_to" not in mcols:
        db.execute("ALTER TABLE messages ADD COLUMN reply_to INTEGER")  # responder a uma mensagem
    if mcols and "audio_secs" not in mcols:
        db.execute("ALTER TABLE messages ADD COLUMN audio_secs INTEGER")  # mensagens de voz
        db.execute("ALTER TABLE messages ADD COLUMN audio_wave TEXT")
    cmcols = {r[1] for r in db.execute("PRAGMA table_info(conversation_members)").fetchall()}
    if cmcols and "typing_at" not in cmcols:
        db.execute("ALTER TABLE conversation_members ADD COLUMN typing_at TEXT")  # a escrever…
        db.execute("ALTER TABLE conversation_members ADD COLUMN typing_kind TEXT")
    ccols = {r[1] for r in db.execute("PRAGMA table_info(conversations)").fetchall()}
    if ccols and "photo" not in ccols:
        db.execute("ALTER TABLE conversations ADD COLUMN photo TEXT")  # foto do grupo
    if ccols and "send_admins" not in ccols:
        db.execute("ALTER TABLE conversations ADD COLUMN send_admins INTEGER NOT NULL DEFAULT 0")
    if ccols and "edit_admins" not in ccols:
        db.execute("ALTER TABLE conversations ADD COLUMN edit_admins INTEGER NOT NULL DEFAULT 1")
    icols = {r[1] for r in db.execute("PRAGMA table_info(project_images)").fetchall()}
    if "kind" not in icols:
        db.execute("ALTER TABLE project_images ADD COLUMN kind TEXT NOT NULL DEFAULT 'image'")  # image | video
    ucols = {r[1] for r in db.execute("PRAGMA table_info(users)").fetchall()}
    for col in ("notify_contacts", "notify_answers"):
        if col not in ucols:
            db.execute(f"ALTER TABLE users ADD COLUMN {col} INTEGER NOT NULL DEFAULT 1")
    if "notif_seen_at" not in ucols:
        db.execute("ALTER TABLE users ADD COLUMN notif_seen_at TEXT")
    if "notif_seen_msg" not in ucols:
        db.execute("ALTER TABLE users ADD COLUMN notif_seen_msg INTEGER NOT NULL DEFAULT 0")  # mensagens no sino
    if "avatar" not in ucols:
        db.execute("ALTER TABLE users ADD COLUMN avatar TEXT")
    icols2 = {r[1] for r in db.execute("PRAGMA table_info(investor_profiles)").fetchall()}
    if icols2 and "contact_name" not in icols2:
        db.execute("ALTER TABLE investor_profiles ADD COLUMN contact_name TEXT")
    if "badge" not in ucols:
        db.execute("ALTER TABLE users ADD COLUMN badge INTEGER NOT NULL DEFAULT 0")
    if "official" not in ucols:
        db.execute("ALTER TABLE users ADD COLUMN official INTEGER NOT NULL DEFAULT 0")
    db.execute("""CREATE TABLE IF NOT EXISTS announcements (
        id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, body TEXT NOT NULL,
        feedback_id INTEGER REFERENCES users(id) ON DELETE SET NULL, recipients INTEGER NOT NULL DEFAULT 0,
        emailed INTEGER NOT NULL DEFAULT 0, author_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
    acols = {r[1] for r in db.execute("PRAGMA table_info(announcements)").fetchall()}
    if "survey" not in acols:
        db.execute("ALTER TABLE announcements ADD COLUMN survey INTEGER NOT NULL DEFAULT 1")
    if "key" not in acols:
        db.execute("ALTER TABLE announcements ADD COLUMN key TEXT")
    if "for_new" not in acols:
        db.execute("ALTER TABLE announcements ADD COLUMN for_new INTEGER NOT NULL DEFAULT 0")
    db.execute("""CREATE TABLE IF NOT EXISTS announcement_deliveries (
        announcement_id INTEGER NOT NULL REFERENCES announcements(id) ON DELETE CASCADE,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY (announcement_id, user_id))""")
    db.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_announcements_key ON announcements(key) WHERE key IS NOT NULL")
    db.execute("""CREATE TABLE IF NOT EXISTS announcement_feedback (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        announcement_id INTEGER NOT NULL REFERENCES announcements(id) ON DELETE CASCADE,
        user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
        stars INTEGER NOT NULL CHECK (stars BETWEEN 1 AND 5), comment TEXT,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, UNIQUE (announcement_id, user_id))""")
    for col in ("topics", "topics_near", "topics_src", "topics_ai_at"):  # temas do perfil (Início e pessoas da área)
        if ucols and col not in ucols:
            db.execute(f"ALTER TABLE users ADD COLUMN {col} TEXT")
    mcols2 = {r[1] for r in db.execute("PRAGMA table_info(messages)").fetchall()}
    if mcols2 and "announcement_id" not in mcols2:
        db.execute("ALTER TABLE messages ADD COLUMN announcement_id INTEGER")
    for col in ("email_code_hash", "email_code_expires", "email_code_sent_at"):
        if col not in ucols:
            db.execute(f"ALTER TABLE users ADD COLUMN {col} TEXT")
    if "password_set" not in ucols:
        db.execute("ALTER TABLE users ADD COLUMN password_set INTEGER NOT NULL DEFAULT 1")
    if "email_code_attempts" not in ucols:
        db.execute("ALTER TABLE users ADD COLUMN email_code_attempts INTEGER NOT NULL DEFAULT 0")
    ucols = {r[1] for r in db.execute("PRAGMA table_info(users)").fetchall()}
    if "cover" not in ucols:
        db.execute("ALTER TABLE users ADD COLUMN cover TEXT")  # foto de capa do perfil
    if "last_seen_at" not in ucols:
        db.execute("ALTER TABLE users ADD COLUMN last_seen_at TEXT")  # para mostrar quem está ativo nas conversas
    if "show_active" not in ucols:
        db.execute("ALTER TABLE users ADD COLUMN show_active INTEGER NOT NULL DEFAULT 1")  # mostrar «Ativo agora»
    ccols = {r[1] for r in db.execute("PRAGMA table_info(comments)").fetchall()}
    if "parent_id" not in ccols:
        db.execute("ALTER TABLE comments ADD COLUMN parent_id INTEGER REFERENCES comments(id) ON DELETE CASCADE")
    for col in ("image", "edited_at"):
        if col not in ccols:
            db.execute(f"ALTER TABLE comments ADD COLUMN {col} TEXT")
    db.execute("CREATE INDEX IF NOT EXISTS idx_comments_parent ON comments(parent_id)")
    for old, (expo, sub) in LEGACY_CATEGORIES.items():
        db.execute("UPDATE projects SET category = ?, subtype = COALESCE(subtype, ?) WHERE category = ?", (expo, sub, old))


def get_setting(key, default=None):
    row = get_db().execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


def set_setting(key, value):
    db = get_db()
    db.execute(
        "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )
    db.commit()


def create_admin(email, name, password):
    db = get_db()
    db.execute(
        "INSERT INTO users (full_name, email, password_hash, role, status, is_jury) VALUES (?, ?, ?, 'admin', 'ativa', 1)",
        (name, email.lower(), generate_password_hash(password)),
    )
    db.commit()


# --------------------------------------------------------------------------- CLI

@click.command("init-db")
def init_db_command():
    """Cria as tabelas (não apaga dados existentes)."""
    init_db()
    click.echo("Base de dados pronta.")


@click.command("create-admin")
@click.option("--email", prompt="Email do admin")
@click.option("--name", prompt="Nome do admin", default="Administração Expo Empodera+")
@click.option("--password", prompt="Palavra-passe", hide_input=True, confirmation_prompt=True)
def create_admin_command(email, name, password):
    """Cria uma conta de administração (nunca pelo registo público)."""
    from utils import password_problems
    problems = password_problems(password, None)
    if problems:
        raise click.BadParameter(" ".join(problems))
    init_db()
    if get_db().execute("SELECT 1 FROM users WHERE email = ?", (email.strip().lower(),)).fetchone():
        raise click.ClickException("Já existe uma conta com esse email.")
    create_admin(email.strip(), name, password)
    click.echo(f"Admin {email} criado.")


@click.command("export-data")
@click.option("--out", default="expo_jovem_dados.zip", show_default=True, help="Ficheiro .zip a criar")
def export_data_command(out):
    """Cria uma cópia de segurança (.zip) com a base de dados e as fotos/vídeos, para levar para o servidor."""
    import os
    n = export_backup(out)
    size = os.path.getsize(out) / (1024 * 1024)
    click.echo(f"Cópia criada: {out} ({size:.1f} MB, base de dados + {n} ficheiros).")
    click.echo("Guarda-a em sítio seguro: tem os dados das contas. Nunca a envies para o GitHub.")


@click.command("seed-demo")
def seed_demo_command():
    """Cria contas e projetos de demonstração (só para desenvolvimento)."""
    init_db()
    if not seed_demo():
        click.echo("Os dados de demonstração já existem.")
        return
    click.echo("Dados de demonstração criados. Palavra-passe de todas as contas: ExpoJovem2027!")
    click.echo("Contas: admin@expojovem.ao, jovem@expojovem.ao, investidor@expojovem.ao, uni@expojovem.ao")


def seed_demo():
    """Contas e publicações de exemplo. Devolve False se já existirem (não cria nada duas vezes)."""
    db = get_db()
    if db.execute("SELECT 1 FROM users WHERE email = 'admin@expojovem.ao'").fetchone():
        return False

    pw = "ExpoJovem2027!"
    h = generate_password_hash(pw)

    def add_user(name, email, role, province, **extra):
        cols = ["full_name", "email", "password_hash", "role", "status", "province", "email_confirmed"] + list(extra)
        vals = [name, email, h, role, "ativa", province, 1] + list(extra.values())
        cur = db.execute(
            f"INSERT INTO users ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})", vals
        )
        return cur.lastrowid

    add_user("Administração Expo Empodera+", "admin@expojovem.ao", "admin", "Lunda Norte", is_jury=1)

    inst_user = add_user("Universidade Lueji A'Nkonde", "uni@expojovem.ao", "instituicao", "Lunda Norte", verified=1)
    inst_id = db.execute(
        "INSERT INTO institutions (name, type, province, user_id, status) VALUES (?, 'universidade', 'Lunda Norte', ?, 'aprovada')",
        ("Universidade Lueji A'Nkonde", inst_user),
    ).lastrowid
    db.execute("UPDATE users SET institution_id = ? WHERE id = ?", (inst_id, inst_user))

    inv = add_user("Marta Kiala", "investidor@expojovem.ao", "investidor", "Luanda", phone="+244 923 000 111", verified=1)
    db.execute(
        "INSERT INTO investor_profiles (user_id, company, position, sectors) VALUES (?, 'Kwanza Ventures', 'Diretora de Investimento', 'Agro, Tecnologia, Energia')",
        (inv,),
    )

    jovens = [
        ("Adilson Camacho", "jovem@expojovem.ao", "Lunda Norte", "empreendedor"),
        ("Jucélia Gabriel", "jucelia@expojovem.ao", "Luanda", "estudante"),
        ("Euclides Francisco", "euclides@expojovem.ao", "Huambo", "investigador"),
    ]
    ids = [
        add_user(n, e, "jovem", p, occupation=o, birth_date="2001-05-10", phone="+244 912 000 000",
                 institution_id=inst_id if o == "estudante" else None)
        for n, e, p, o in jovens
    ]

    from datetime import date, timedelta
    hoje = date.today()
    D = lambda n: (hoje + timedelta(days=n)).isoformat()
    # (autor, título, resumo, expo, subtipo, fase, província, procura, prazo, link)
    projetos = [
        (ids[0], "AgroLink Dundo", "Plataforma que liga pequenos agricultores da Lunda Norte a restaurantes e mercados, com entregas semanais.",
         "empreendedorismo", "startup", "prototipo", "Lunda Norte", "investimento,parceiros", None, None),
        (ids[1], "Kitanda Online", "Loja digital para vendedoras de mercado receberem encomendas por WhatsApp e pagamentos por referência.",
         "empreendedorismo", "servico", "a_funcionar", "Luanda", "clientes,mentoria", None, None),
        (ids[1], "Gestão de resíduos no campus", "Trabalho de fim de curso sobre um sistema de triagem de resíduos para residências universitárias.",
         "academia", "tfc", "prototipo", "Luanda", "mentoria,parceiros", None, None),
        (ids[2], "Mapeamento de solos do Planalto", "Investigação sobre a fertilidade dos solos do Huambo, com recomendações práticas para milho e feijão.",
         "ciencia", "pesquisa", "ideia", "Huambo", "mentoria,parceiros", None, None),
        (ids[2], "Filtro de água com casca de mandioca", "Teste laboratorial de um filtro de baixo custo que reduz a turvação da água de poço.",
         "ciencia", "solucao_cientifica", "prototipo", "Huambo", "investimento,parceiros", None, None),
        (ids[1], "SolarKit Escolar", "Kits solares de baixo custo para iluminar salas de estudo em bairros sem rede eléctrica.",
         "tecnologia", "nova_tecnologia", "a_funcionar", "Luanda", "investimento,clientes", None, None),
        (ids[0], "Taxi Lunda", "Aplicação para chamar moto-táxis com preço combinado antes da viagem e partilha do trajecto.",
         "tecnologia", "aplicacao", "prototipo", "Lunda Norte", "investimento,parceiros", None, None),
        (ids[2], "Batuque Digital", "Arquivo online de ritmos tradicionais angolanos, com aulas em vídeo para escolas de música.",
         "talentos", "cultura", "ideia", "Huambo", "parceiros,mentoria", None, None),
        (ids[1], "Kuia Studio", "Estúdio de design e conteúdos em línguas nacionais para marcas locais nas redes sociais.",
         "talentos", "criatividade", "a_funcionar", "Luanda", "clientes,parceiros", None, None),
        (ids[0], "Recicla Mais", "Rede de pontos de recolha de plástico que paga por quilo entregue e transforma o material em tijolos.",
         "comunidades", "projeto_comunitario", "prototipo", "Lunda Norte", "investimento,stand", None, None),
        (ids[2], "Padaria do Bairro Comandante", "Padaria comunitária que forma jovens do bairro e quer abrir um segundo forno em Caála.",
         "comunidades", "negocio_expansao", "a_funcionar", "Huambo", "investimento", None, None),
        (inv, "Fundo Arranque Kwanza Ventures", "Financiamento até 5 milhões de kwanzas para startups com protótipo e primeiros clientes.",
         "oportunidades", "financiamento", "aberta", "Luanda", "", D(24), None),
        (inst_user, "Bolsa de mérito em Engenharia", "Bolsa de estudo integral para o 1.º ano de Engenharia Informática ou Civil, com mentoria.",
         "oportunidades", "bolsa", "aberta", "Lunda Norte", "", D(9), None),
        (inv, "Estágio em análise de investimento", "Estágio remunerado de 6 meses na equipa de investimento, para finalistas de Economia ou Gestão.",
         "oportunidades", "estagio", "aberta", "Luanda", "", D(16), None),
        (inst_user, "Concurso Ideias Lunda Norte 2027", "Concurso de ideias de negócio com prémios em equipamento e stand gratuito na feira de Março.",
         "oportunidades", "concurso", "aberta", "Lunda Norte", "", D(40), None),
    ]
    for author, title, summary, cat, sub, phase, prov, look, prazo, link in projetos:
        pid = db.execute(
            """INSERT INTO projects (author_id, title, summary, description, category, subtype, phase, deadline, apply_url,
               province, looking_for, status, approved_at, views) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'aprovado',
               CURRENT_TIMESTAMP, ?)""",
            (author, title, summary,
             summary + "\n\nConteúdo de demonstração criado automaticamente para mostrar como a plataforma funciona. "
             "Edita-o ou apaga-o no painel de administração.",
             cat, sub, phase, prazo, link, prov, look, secrets.randbelow(400) + 20),
        ).lastrowid
        db.execute("INSERT INTO project_members (project_id, user_id) VALUES (?, ?)", (pid, author))
    db.commit()
    return True


BACKUP_DB_NAME = "expo_jovem.sqlite"


def export_backup(out_path):
    """Junta a base de dados (cópia consistente) e os ficheiros enviados num só .zip."""
    import tempfile
    import zipfile
    from pathlib import Path
    db_path = Path(current_app.config["DATABASE"])
    up_path = Path(current_app.config["UPLOAD_FOLDER"])
    with tempfile.TemporaryDirectory() as tmp:
        snap = Path(tmp) / BACKUP_DB_NAME
        src = sqlite3.connect(str(db_path))
        dst = sqlite3.connect(str(snap))
        with dst:
            src.backup(dst)  # cópia segura mesmo com a app a correr
        src.close()
        dst.close()
        n = 0
        with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(snap, BACKUP_DB_NAME)
            if up_path.exists():
                for f in sorted(up_path.iterdir()):
                    if f.is_file() and not f.name.startswith("."):
                        z.write(f, f"uploads/{f.name}", compress_type=zipfile.ZIP_STORED)
                        n += 1
    return n


def restore_backup(zip_file):
    """Substitui a base de dados e os ficheiros por os de uma cópia (.zip de export-data).

    Valida tudo antes de mexer: só aceita a base de dados e ficheiros soltos em uploads/,
    sem caminhos estranhos, e confirma que a base de dados está íntegra. Os dados que lá
    estavam ficam guardados em copias/<data>. Devolve (contas, publicações, ficheiros).
    """
    import re
    import shutil
    import tempfile
    import zipfile
    from datetime import datetime
    from pathlib import Path
    max_total = 1024 * 1024 * 1024  # 1 GB descomprimido
    name_ok = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,150}$")
    try:
        z = zipfile.ZipFile(zip_file)
    except zipfile.BadZipFile:
        raise ValueError("O ficheiro não é um .zip válido.")
    with z:
        infos = [i for i in z.infolist() if not i.is_dir()]
        names = {i.filename for i in infos}
        if BACKUP_DB_NAME not in names:
            raise ValueError("O .zip não tem a base de dados da Expo Empodera+.")
        if sum(i.file_size for i in infos) > max_total:
            raise ValueError("A cópia é demasiado grande.")
        for i in infos:
            if i.filename == BACKUP_DB_NAME:
                continue
            parts = i.filename.split("/")
            if len(parts) != 2 or parts[0] != "uploads" or not name_ok.match(parts[1]):
                raise ValueError("O .zip tem ficheiros que não pertencem a uma cópia da Expo Empodera+.")
        with tempfile.TemporaryDirectory(dir=str(Path(current_app.config["DATABASE"]).parent)) as tmp:
            tmp = Path(tmp)
            new_db = tmp / BACKUP_DB_NAME
            new_up = tmp / "uploads"
            new_up.mkdir()
            with z.open(BACKUP_DB_NAME) as src, open(new_db, "wb") as dst:
                shutil.copyfileobj(src, dst)
            for i in infos:
                if i.filename != BACKUP_DB_NAME:
                    with z.open(i) as src, open(new_up / i.filename.split("/")[1], "wb") as dst:
                        shutil.copyfileobj(src, dst)
            try:
                chk = sqlite3.connect(str(new_db))
                ok = chk.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
                counts = (chk.execute("SELECT COUNT(*) FROM users").fetchone()[0],
                          chk.execute("SELECT COUNT(*) FROM projects").fetchone()[0])
                chk.close()
            except sqlite3.DatabaseError:
                ok = False
            if not ok:
                raise ValueError("A base de dados dentro do .zip está danificada.")
            # Troca: guarda o que existe e põe a cópia no lugar
            close_db()
            db_path = Path(current_app.config["DATABASE"])
            up_path = Path(current_app.config["UPLOAD_FOLDER"])
            old = db_path.parent / "copias" / datetime.now().strftime("antes-de-restaurar-%Y%m%d-%H%M%S")
            old.mkdir(parents=True, exist_ok=True)
            for extra in ("-wal", "-shm"):
                side = Path(str(db_path) + extra)
                if side.exists():
                    shutil.move(str(side), str(old / side.name))
            if db_path.exists():
                shutil.move(str(db_path), str(old / db_path.name))
            if up_path.exists():
                shutil.move(str(up_path), str(old / "uploads"))
            shutil.move(str(new_db), str(db_path))
            shutil.move(str(new_up), str(up_path))
    init_db()  # acrescenta tabelas/colunas novas, se a cópia for de uma versão anterior
    return counts[0], counts[1], len(infos) - 1


def _backup_and_reset():
    """Guarda a base de dados e as imagens atuais em instance/copias/<data> e começa vazio."""
    import shutil
    from datetime import datetime
    from pathlib import Path
    from flask import current_app
    close_db()
    db_path = Path(current_app.config["DATABASE"])
    up_path = Path(current_app.config["UPLOAD_FOLDER"])
    backup = db_path.parent / "copias" / datetime.now().strftime("%Y%m%d-%H%M%S")
    backup.mkdir(parents=True, exist_ok=True)
    for extra in ("-wal", "-shm"):
        side = Path(str(db_path) + extra)
        if side.exists():
            shutil.move(str(side), str(backup / side.name))
    if db_path.exists():
        shutil.move(str(db_path), str(backup / db_path.name))
    if up_path.exists():
        shutil.move(str(up_path), str(backup / "uploads"))
    up_path.mkdir(parents=True, exist_ok=True)
    init_db()
    return backup


@click.command("comecar")
@click.confirmation_option(prompt="Isto guarda uma cópia dos dados atuais e deixa a plataforma vazia, pronta para contas reais. Continuar?")
def start_real_command():
    """Passa a plataforma para dados reais: guarda uma cópia e remove as contas e publicações de demonstração."""
    backup = _backup_and_reset()
    click.echo("")
    click.echo("Pronto. A plataforma está vazia: as contas passam a ser criadas pelas pessoas, na app.")
    click.echo(f"Cópia dos dados antigos: {backup}")
    click.echo("Próximo passo: cria a tua conta na app (Criar conta) e depois corre:")
    click.echo("  flask --app app tornar-admin --email o.teu@email")


@click.command("tornar-admin")
@click.option("--email", prompt="Email da conta (criada na app)")
def make_admin_command(email):
    """Dá permissões de administração a uma conta que já foi criada na app."""
    db = get_db()
    user = db.execute("SELECT id, full_name, status FROM users WHERE email = ?", (email.strip().lower(),)).fetchone()
    if not user:
        raise click.ClickException("Não existe nenhuma conta com esse email. Cria-a primeiro na app.")
    db.execute("UPDATE users SET role = 'admin', status = 'ativa', is_jury = 1, session_version = session_version + 1 WHERE id = ?",
               (user["id"],))
    db.commit()
    click.echo(f"{user['full_name']} é agora administrador(a). Entra outra vez na app para ver o painel de administração.")


@click.command("testar-email")
@click.option("--para", prompt="Enviar email de teste para")
def test_email_command(para):
    """Envia um email de teste com as definições MAIL_ do .env."""
    from flask import current_app
    from mailer import build_message, deliver, mail_configured
    cfg = current_app.config
    if not mail_configured(cfg):
        raise click.ClickException("Falta configurar BREVO_API_KEY (ou MAIL_SERVER) e MAIL_FROM.")
    msg = build_message(cfg, para, "Email de teste — Expo Empodera+", cfg["BASE_URL"],
                        "Se estás a ler isto, o envio de emails da Expo Empodera+ está a funcionar.", "Abrir a Expo Empodera+")
    ok = deliver(cfg, msg, current_app.logger)
    click.echo("Enviado. Vê a caixa de entrada (e o spam)." if ok else "Não foi possível enviar. Vê a mensagem de erro acima.")


def init_app(app):
    app.teardown_appcontext(close_db)
    app.cli.add_command(start_real_command)
    app.cli.add_command(make_admin_command)
    app.cli.add_command(test_email_command)
    app.cli.add_command(init_db_command)
    app.cli.add_command(create_admin_command)
    app.cli.add_command(seed_demo_command)
    app.cli.add_command(export_data_command)
