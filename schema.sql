PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS institutions (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    type        TEXT NOT NULL,
    nif         TEXT,
    province    TEXT,
    user_id     INTEGER UNIQUE,
    status      TEXT NOT NULL DEFAULT 'pendente',
    created_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS users (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name       TEXT NOT NULL,
    email           TEXT NOT NULL UNIQUE,
    phone           TEXT,
    password_hash   TEXT NOT NULL,
    role            TEXT NOT NULL CHECK (role IN ('jovem','instituicao','investidor','admin')),
    status          TEXT NOT NULL DEFAULT 'pendente_email'
                    CHECK (status IN ('pendente_email','pendente_encarregado','pendente_aprovacao','ativa','suspensa','eliminada')),
    province        TEXT,
    birth_date      TEXT,
    occupation      TEXT,
    interest_area   TEXT,
    bio             TEXT,
    institution_id  INTEGER REFERENCES institutions(id) ON DELETE SET NULL,
    is_jury         INTEGER NOT NULL DEFAULT 0,
    verified        INTEGER NOT NULL DEFAULT 0,       -- organização verificada pela equipa (não bloqueia a conta)
    email_confirmed INTEGER NOT NULL DEFAULT 0,       -- a pessoa confirmou o email (opcional: não bloqueia a conta)
    email_token     TEXT,
    email_code_hash TEXT,
    email_code_expires TEXT,
    email_code_attempts INTEGER NOT NULL DEFAULT 0,
    email_code_sent_at TEXT,
    password_set    INTEGER NOT NULL DEFAULT 1,
    reset_token     TEXT,
    reset_expires   TEXT,
    reset_code_hash TEXT,                             -- código de 6 dígitos para mudar a palavra-passe
    reset_attempts  INTEGER NOT NULL DEFAULT 0,
    reset_sent_at   TEXT,
    reset_code_plain TEXT,                            -- o mesmo código, visível só à equipa (até ser usado ou expirar)
    session_version INTEGER NOT NULL DEFAULT 1,
    notify_contacts INTEGER NOT NULL DEFAULT 1,
    notify_answers  INTEGER NOT NULL DEFAULT 1,
    notif_seen_at   TEXT,
    notif_seen_msg  INTEGER NOT NULL DEFAULT 0,       -- última mensagem já vista no sino
    avatar          TEXT,
    created_at      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    deleted_at      TEXT,
    cover       TEXT,
    last_seen_at TEXT,
    area            TEXT,                             -- curso ou profissão (escolhido no registo)
    municipality    TEXT,
    service         TEXT,                             -- o serviço que oferece (pesquisa de profissionais)
    service_photos  TEXT,                             -- fotos do serviço, separadas por vírgulas (até 6)
    in_directory    INTEGER NOT NULL DEFAULT 1,       -- aparece na pesquisa de profissionais e fornecedores
    profile_done    INTEGER NOT NULL DEFAULT 1,       -- 0 = criou conta em 3 passos e ainda falta o nome e a idade
    badge           INTEGER NOT NULL DEFAULT 0,       -- selo azul ao lado do nome (dado só pela equipa)
    official        INTEGER NOT NULL DEFAULT 0        -- 1 = conta oficial «Expo Empodera+» (só envia comunicados; ninguém entra nela)
);

CREATE TABLE IF NOT EXISTS guardians (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id         INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    name            TEXT NOT NULL,
    contact         TEXT NOT NULL,
    token           TEXT NOT NULL,
    approved_at     TEXT
);

CREATE TABLE IF NOT EXISTS investor_profiles (
    user_id     INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    company     TEXT NOT NULL,
    nif         TEXT,
    position    TEXT,
    sectors     TEXT,
    contact_name TEXT                                 -- nome do responsável pela conta
);

CREATE TABLE IF NOT EXISTS projects (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    author_id           INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    institution_id      INTEGER REFERENCES institutions(id) ON DELETE SET NULL,
    title               TEXT NOT NULL,
    summary             TEXT NOT NULL,
    description         TEXT NOT NULL,
    category            TEXT NOT NULL,
    subtype             TEXT,
    phase               TEXT NOT NULL,
    deadline            TEXT,
    apply_url           TEXT,
    province            TEXT,
    looking_for         TEXT,
    video_url           TEXT,
    pdf_original        TEXT,
    pdf_stored          TEXT,
    pdf_visibility      TEXT NOT NULL DEFAULT 'pedido' CHECK (pdf_visibility IN ('investidores','pedido')),
    status              TEXT NOT NULL DEFAULT 'rascunho'
                        CHECK (status IN ('rascunho','em_revisao','aprovado','rejeitado','arquivado')),
    reject_reason       TEXT,
    stand_number        TEXT,
    award               TEXT,
    views               INTEGER NOT NULL DEFAULT 0,
    created_at          TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at          TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    approved_at         TEXT
);

CREATE TABLE IF NOT EXISTS project_members (
    project_id  INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    PRIMARY KEY (project_id, user_id)
);

CREATE TABLE IF NOT EXISTS project_images (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id      INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    stored_name     TEXT NOT NULL,
    original_name   TEXT NOT NULL,
    position        INTEGER NOT NULL DEFAULT 0,
    kind            TEXT NOT NULL DEFAULT 'image',  -- image | video
    width           INTEGER,                         -- tamanho real (para mostrar a foto inteira no Início)
    height          INTEGER
);

CREATE TABLE IF NOT EXISTS contact_requests (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    sender_id   INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    project_id  INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    message     TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'pendente' CHECK (status IN ('pendente','aceite','recusado')),
    created_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    answered_at TEXT,
    UNIQUE (sender_id, project_id)
);

CREATE TABLE IF NOT EXISTS likes (
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    project_id  INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    created_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (user_id, project_id)
);

CREATE TABLE IF NOT EXISTS comments (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id  INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    body        TEXT NOT NULL,
    reported    INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    parent_id   INTEGER REFERENCES comments(id) ON DELETE CASCADE,  -- resposta a outro comentário
    image       TEXT,                                               -- foto junta ao comentário
    edited_at   TEXT
);

-- R4.3: um voto por categoria, garantido pela própria base de dados
CREATE TABLE IF NOT EXISTS votes (
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    project_id  INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    category    TEXT NOT NULL,
    created_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (user_id, category)
);

CREATE TABLE IF NOT EXISTS saved_posts (
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    project_id  INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    created_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (user_id, project_id)
);

CREATE TABLE IF NOT EXISTS settings (
    key     TEXT PRIMARY KEY,
    value   TEXT
);

CREATE TABLE IF NOT EXISTS login_attempts (
    email       TEXT NOT NULL,
    attempted_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS audit_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER,
    action      TEXT NOT NULL,
    details     TEXT,
    ip          TEXT,
    created_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_projects_status ON projects(status, category);
CREATE INDEX IF NOT EXISTS idx_comments_project ON comments(project_id);
CREATE INDEX IF NOT EXISTS idx_login_attempts ON login_attempts(email, attempted_at);

-- Contas Google / Apple ligadas a uma conta Expo Empodera+
CREATE TABLE IF NOT EXISTS oauth_accounts (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    provider    TEXT NOT NULL CHECK (provider IN ('google', 'apple')),
    subject     TEXT NOT NULL,
    email       TEXT,
    created_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (provider, subject)
);
CREATE INDEX IF NOT EXISTS idx_oauth_user ON oauth_accounts(user_id);

-- Rede: gostar de comentários, seguir pessoas e partilhar publicações com quem se segue
CREATE TABLE IF NOT EXISTS comment_likes (
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    comment_id  INTEGER NOT NULL REFERENCES comments(id) ON DELETE CASCADE,
    created_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (user_id, comment_id)
);
CREATE TABLE IF NOT EXISTS follows (
    follower_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    followed_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (follower_id, followed_id),
    CHECK (follower_id != followed_id)
);
CREATE INDEX IF NOT EXISTS idx_follows_followed ON follows(followed_id);
CREATE TABLE IF NOT EXISTS shares (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    sender_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    recipient_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    project_id   INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    note         TEXT,
    created_at   TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_shares_recipient ON shares(recipient_id, created_at);

-- Denúncias de publicações: a equipa decide se mantém, arquiva ou suspende a conta
CREATE TABLE IF NOT EXISTS post_reports (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id   INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    reporter_id  INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    reason       TEXT NOT NULL,
    note         TEXT,
    status       TEXT NOT NULL DEFAULT 'aberta',   -- aberta | mantida | arquivada | suspensa
    created_at   TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    resolved_at  TEXT,
    resolved_by  INTEGER REFERENCES users(id)
);
CREATE INDEX IF NOT EXISTS idx_post_reports_open ON post_reports(status, project_id);

-- Conversas privadas e grupos
CREATE TABLE IF NOT EXISTS conversations (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    kind        TEXT NOT NULL DEFAULT 'direct',     -- direct | group
    title       TEXT,                               -- só nos grupos
    direct_key  TEXT UNIQUE,                        -- "menor_id:maior_id" nas conversas a dois
    created_by  INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_msg_at TEXT,
    photo       TEXT,                               -- foto do grupo
    send_admins INTEGER NOT NULL DEFAULT 0,         -- 1 = só os administradores enviam mensagens
    edit_admins INTEGER NOT NULL DEFAULT 1          -- 1 = só os administradores mudam o nome e a foto
);
CREATE TABLE IF NOT EXISTS conversation_members (
    conversation_id   INTEGER NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    user_id           INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role              TEXT NOT NULL DEFAULT 'membro',   -- admin | membro (nos grupos)
    accepted          INTEGER NOT NULL DEFAULT 1,       -- 0 = pedido de mensagem por aceitar
    last_read_id      INTEGER NOT NULL DEFAULT 0,
    last_delivered_id INTEGER NOT NULL DEFAULT 0,
    typing_at         TEXT,                             -- a escrever / a gravar áudio (vale uns segundos)
    typing_kind       TEXT,                             -- text | audio
    joined_at         TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (conversation_id, user_id)
);
CREATE INDEX IF NOT EXISTS idx_conv_members_user ON conversation_members(user_id);
CREATE TABLE IF NOT EXISTS messages (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id INTEGER NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    sender_id       INTEGER REFERENCES users(id) ON DELETE SET NULL,
    kind            TEXT NOT NULL DEFAULT 'text',     -- text | system | post
    project_id      INTEGER,                          -- publicação partilhada (kind = post)
    body            TEXT NOT NULL DEFAULT '',
    file_stored     TEXT,
    file_original   TEXT,
    file_kind       TEXT,                             -- image | pdf
    deleted         INTEGER NOT NULL DEFAULT 0,
    created_at      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    poll_multi      INTEGER NOT NULL DEFAULT 0,       -- sondagem: 1 = várias respostas
    reply_to        INTEGER,                          -- resposta a outra mensagem (arrastar para responder)
    audio_secs      INTEGER,                          -- mensagem de voz: duração em segundos
    audio_wave      TEXT,                             -- mensagem de voz: forma da onda (até 64 valores 0-100)
    announcement_id INTEGER                           -- comunicado da conta oficial (com avaliação)
);
CREATE INDEX IF NOT EXISTS idx_messages_conv ON messages(conversation_id, id);
CREATE TABLE IF NOT EXISTS poll_options (           -- opções de uma sondagem (mensagem kind = poll)
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    message_id  INTEGER NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
    position    INTEGER NOT NULL DEFAULT 0,
    text        TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_poll_options_msg ON poll_options(message_id);
CREATE TABLE IF NOT EXISTS poll_votes (
    option_id   INTEGER NOT NULL REFERENCES poll_options(id) ON DELETE CASCADE,
    message_id  INTEGER NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (option_id, user_id)
);
CREATE INDEX IF NOT EXISTS idx_poll_votes_msg ON poll_votes(message_id);
CREATE TABLE IF NOT EXISTS audio_listens (          -- quem já ouviu cada mensagem de voz
    message_id  INTEGER NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (message_id, user_id)
);
CREATE TABLE IF NOT EXISTS message_reactions (
    message_id  INTEGER NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    emoji       TEXT NOT NULL,
    created_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (message_id, user_id)
);

CREATE TABLE IF NOT EXISTS announcements (           -- comunicados enviados pela conta oficial a todas as contas
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    title         TEXT NOT NULL,
    body          TEXT NOT NULL,
    feedback_id   INTEGER REFERENCES users(id) ON DELETE SET NULL,
    survey        INTEGER NOT NULL DEFAULT 1,         -- 1 = pede avaliação (estrelas + comentário opcional)
    recipients    INTEGER NOT NULL DEFAULT 0,
    emailed       INTEGER NOT NULL DEFAULT 0,
    author_id     INTEGER REFERENCES users(id) ON DELETE SET NULL,
    key           TEXT,                               -- comunicado automático: sai uma só vez
    for_new       INTEGER NOT NULL DEFAULT 0,         -- 1 = também chega a quem criar conta depois
    created_at    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS announcement_feedback (   -- avaliações dos comunicados: uma por pessoa, sem alterar depois
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    announcement_id INTEGER NOT NULL REFERENCES announcements(id) ON DELETE CASCADE,
    user_id         INTEGER REFERENCES users(id) ON DELETE SET NULL,
    stars           INTEGER NOT NULL CHECK (stars BETWEEN 1 AND 5),
    comment         TEXT,
    created_at      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (announcement_id, user_id)
);

CREATE TABLE IF NOT EXISTS announcement_deliveries ( -- a quem já chegou cada comunicado (evita duplicados)
    announcement_id INTEGER NOT NULL REFERENCES announcements(id) ON DELETE CASCADE,
    user_id         INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (announcement_id, user_id)
);
