"""Area mahasiswa: dashboard, KRS (ambil/batal kelas), dan jadwal kuliah resmi."""
from flask import Blueprint

bp = Blueprint("mahasiswa", __name__, url_prefix="/mahasiswa")

from . import dashboard, krs  # noqa: E402,F401
