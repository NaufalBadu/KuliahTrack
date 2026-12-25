"""Perintah CLI: membuat admin pertama dan data demo.

  flask --app app create-admin
  flask --app app seed-demo
"""
import os
from pathlib import Path

import click
import mysql.connector

from accounts import AccountError, create_user
from db import get_db_connection, get_db_cursor
from isi_data import AKUN_UTAMA, isi_data

MIGRATIONS = Path(__file__).resolve().parent / "migrations"


def jalankan_sql(cur, berkas, abaikan_duplikat_kolom=False):
    baris = [b for b in berkas.read_text(encoding="utf-8").splitlines() if not b.strip().startswith("--")]
    for perintah in "\n".join(baris).split(";"):
        if not perintah.strip():
            continue
        try:
            cur.execute(perintah.strip())
        except mysql.connector.Error as err:
            if not (abaikan_duplikat_kolom and err.errno == 1060):
                raise


def register_cli(app):
    @app.cli.command("init-db")
    @click.option("--yes", is_flag=True, help="Lewati pertanyaan konfirmasi.")
    def init_db(yes):
        """Membuat semua tabel dari folder migrations (MENGHAPUS data lama)."""
        if os.environ.get("KT_ENV", "").lower() == "production" and not yes:
            raise click.ClickException("Di production, tambahkan --yes secara sadar.")
        if not yes:
            click.confirm("Semua tabel KuliahTrack akan DIHAPUS lalu dibuat ulang. Lanjutkan?", abort=True)
        conn = get_db_connection()
        try:
            cur = conn.cursor()
            for berkas in sorted(MIGRATIONS.glob("*.sql")):
                jalankan_sql(cur, berkas)
            conn.commit()
            cur.execute("SHOW TABLES")
            jumlah = len(cur.fetchall())
        finally:
            conn.close()
        click.echo(f"Selesai: {jumlah} tabel dibuat.")

    @app.cli.command("upgrade-db")
    def upgrade_db():
        """Menambah tabel baru tanpa menghapus data."""
        conn = get_db_connection()
        try:
            cur = conn.cursor()
            for berkas in sorted(MIGRATIONS.glob("*.sql"))[1:]:  # 001 menghapus data, dilewati
                jalankan_sql(cur, berkas, abaikan_duplikat_kolom=True)
            conn.commit()
        finally:
            conn.close()
        click.echo("Selesai: tabel terbaru siap.")

    @app.cli.command("create-admin")
    @click.option("--nama", prompt="Nama lengkap")
    @click.option("--email", prompt="Email")
    @click.password_option(help="Password (minimal 8 karakter)")
    def create_admin(nama, email, password):
        """Membuat akun admin. Admin tidak bisa dibuat dari halaman registrasi."""
        try:
            with get_db_cursor() as (_, cur):
                create_user(cur, role="admin", nama_lengkap=nama, email=email, password=password)
        except AccountError as err:
            raise click.ClickException(str(err))
        click.echo(f"Admin {email} berhasil dibuat.")

    @app.cli.command("seed-demo")
    @click.option("--password", default="Demo12345", show_default=True)
    def seed_demo(password):
        """Membuat satu akun per role untuk uji coba (hanya untuk pengembangan)."""
        if os.environ.get("KT_ENV", "").lower() == "production":
            raise click.ClickException("seed-demo dinonaktifkan di production.")
        akun = [dict(d) for d in AKUN_UTAMA]
        for a in akun:
            try:
                with get_db_cursor() as (_, cur):
                    create_user(cur, password=password, **a)
                click.echo(f"dibuat : {a['email']} ({a['role']})")
            except AccountError as err:
                click.echo(f"dilewati: {a['email']} - {err}")
        click.echo(f"Password semua akun: {password}")

    @app.cli.command("isi-data")
    @click.option("--password", default="Demo12345", show_default=True, help="Hanya untuk akun yang baru dibuat.")
    def isi_data_cmd(password):
        """Mengisi 8 mata kuliah, kelas, tugas, materi, dan nilai contoh. Tidak menghapus data."""
        if os.environ.get("KT_ENV", "").lower() == "production":
            raise click.ClickException("isi-data dinonaktifkan di production.")
        try:
            with get_db_cursor() as (_, cur):
                jumlah = isi_data(cur, password)
        except AccountError as err:
            raise click.ClickException(str(err))
        click.echo(f"Selesai: {jumlah} mata kuliah terisi. Password akun baru: {password}")
