"""Levar os dados reais para o servidor: página /restaurar (só existe com RESTORE_TOKEN definido)."""
import hmac
import time

from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, session, url_for

from security import verify_csrf

bp = Blueprint("restore", __name__)

MIN_TOKEN = 24


def _enabled():
    return len(current_app.config.get("RESTORE_TOKEN") or "") >= MIN_TOKEN


@bp.route("/restaurar", methods=["GET", "POST"])
def restore():
    if not _enabled():
        abort(404)
    error = None
    if request.method == "POST":
        verify_csrf()
        token = request.form.get("token") or ""
        if not hmac.compare_digest(token.encode(), current_app.config["RESTORE_TOKEN"].encode()):
            time.sleep(1.5)  # trava tentativas em série
            error = "A chave de restauro não está certa."
        elif not request.files.get("backup") or not request.files["backup"].filename:
            error = "Escolhe o ficheiro expo_jovem_dados.zip."
        else:
            from db import restore_backup
            try:
                users, posts, files = restore_backup(request.files["backup"].stream)
            except ValueError as exc:
                error = str(exc)
            else:
                session.clear()
                from security import log_action
                log_action(None, "BACKUP_RESTORED", f"{users} contas, {posts} publicações, {files} ficheiros")
                flash(f"Dados restaurados: {users} contas, {posts} publicações e {files} fotos e vídeos. "
                      "Já podes entrar com a tua conta. Apaga agora a variável RESTORE_TOKEN no Railway.", "success")
                return redirect(url_for("auth.login"))
    return render_template("restore.html", error=error)
