"""Area admin. Setiap modul mendaftarkan route-nya pada blueprint yang sama."""
from flask import Blueprint

bp = Blueprint("admin", __name__, url_prefix="/admin")

from . import dashboard, users, akademik, kelas  # noqa: E402,F401
