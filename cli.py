"""Perintah CLI: membuat admin pertama dan data demo.

  flask --app app create-admin
  flask --app app seed-demo
"""
import os

import click

from accounts import AccountError, create_user
from db import get_db_cursor


def register_cli(app):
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
        akun = [
            dict(role="admin", nama_lengkap="Admin Demo", email="admin@kampus.test"),
            dict(role="dosen", nama_lengkap="Dosen Demo", email="dosen@kampus.test", nidn="0012345678", prodi="Informatika"),
            dict(role="mahasiswa", nama_lengkap="Mahasiswa Demo", email="mahasiswa@kampus.test", nim="5240000001", prodi="Informatika", angkatan=2024),
        ]
        for a in akun:
            try:
                with get_db_cursor() as (_, cur):
                    create_user(cur, password=password, **a)
                click.echo(f"dibuat : {a['email']} ({a['role']})")
            except AccountError as err:
                click.echo(f"dilewati: {a['email']} - {err}")
        click.echo(f"Password semua akun demo: {password}")
