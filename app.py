"""KuliahTrack v2 - sistem manajemen akademik dengan 3 role (admin, dosen, mahasiswa)."""
import logging
import os
import secrets
from pathlib import Path

import mysql.connector
from flask import Flask, g, jsonify, render_template
from werkzeug.exceptions import Forbidden

from blueprints import admin, auth, dosen, mahasiswa, umum
from cli import register_cli
from dotenv import load_dotenv
from security import init_security, wants_json
from utils import fmt_datetime, fmt_lama, fmt_time, input_datetime

load_dotenv()


def create_app(test_config=None):
    app = Flask(__name__)

    secret = os.environ.get("FLASK_SECRET_KEY")
    if not secret:
        if os.environ.get("KT_ENV", "").lower() == "production" and not test_config:
            raise RuntimeError("FLASK_SECRET_KEY wajib diatur pada lingkungan production.")
        # Tanpa kunci tetap, sesi akan hilang setiap server dimulai ulang.
        secret = secrets.token_hex(32)
        logging.warning("FLASK_SECRET_KEY belum diatur. Memakai kunci acak sementara.")

    app.config.update(
        SECRET_KEY=secret,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("FLASK_COOKIE_SECURE", "False").lower() == "true",
        MAX_CONTENT_LENGTH=12 * 1024 * 1024,  # batas seluruh permintaan (berkas dibatasi 10 MB di uploads.py)
        UPLOAD_DIR=os.environ.get("KT_UPLOAD_DIR", str(Path(__file__).resolve().parent / "uploads")),
    )
    if test_config:
        app.config.update(test_config)

    init_security(app)
    app.jinja_env.filters["jam"] = fmt_time
    app.jinja_env.filters["lama"] = fmt_lama
    app.jinja_env.filters["waktu"] = fmt_datetime
    app.jinja_env.filters["input_waktu"] = input_datetime
    for module in (auth, admin, dosen, mahasiswa, umum):
        app.register_blueprint(module.bp)
    register_error_handlers(app)
    register_cli(app)

    @app.after_request
    def header_keamanan(resp):
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Referrer-Policy", "same-origin")
        resp.headers.setdefault("Content-Security-Policy",
                                "default-src 'self'; "
                                "frame-ancestors 'none'; object-src 'none'; base-uri 'self'; form-action 'self'; "
                                "img-src 'self' data:; "
                                "font-src 'self' https://cdn.jsdelivr.net; "
                                "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
                                "connect-src 'self'; "
                                "script-src 'self' "
                                "https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/js/bootstrap.bundle.min.js "
                                "https://cdn.jsdelivr.net/npm/chart.js@4.4.7/dist/chart.umd.js")
        if g.get("user"):
            resp.headers.setdefault("Cache-Control", "no-store")
        return resp

    return app


def _error_page(code, title, message, detail=None):
    if wants_json():
        return jsonify({"success": False, "message": message}), code
    return render_template("error.html", code=code, title=title, message=message, detail=detail), code


def register_error_handlers(app):
    @app.errorhandler(403)
    def forbidden(err):
        pesan = err.description if err.description != Forbidden.description else "Anda tidak memiliki izin untuk membuka halaman ini."
        return _error_page(403, "Akses Ditolak", pesan)

    @app.errorhandler(404)
    def not_found(_):
        return _error_page(404, "Halaman Tidak Ditemukan", "Tautan atau halaman yang Anda tuju tidak tersedia di KuliahTrack.")

    @app.errorhandler(405)
    def not_allowed(_):
        return _error_page(405, "Metode Tidak Diizinkan", "Aksi ini tidak dapat dilakukan lewat tautan langsung.")

    @app.errorhandler(413)
    def too_large(_):
        return _error_page(413, "Berkas Terlalu Besar", "Ukuran berkas melebihi batas 10 MB. Kecilkan berkas lalu coba lagi.")

    @app.errorhandler(mysql.connector.Error)
    def db_error(err):
        app.logger.error("Database error: %s", err)
        # Kode galat selalu ditampilkan agar mudah dilacak. Pesan lengkap hanya saat FLASK_DEBUG=True.
        detail = f"Kode galat MySQL: {getattr(err, 'errno', '?')}"
        if app.debug:
            detail += f" | {err}"
        return _error_page(500, "Gangguan Basis Data", "Sistem tidak dapat memproses permintaan ke database. Pastikan MySQL aktif dan skema sudah diperbarui (flask --app app upgrade-db).", detail)

    @app.errorhandler(500)
    def internal_error(_):
        return _error_page(500, "Terjadi Kesalahan Sistem", "Terjadi kesalahan internal pada server. Silakan kembali ke halaman utama dan coba lagi.")


app = create_app()

if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG", "False").lower() == "true")
