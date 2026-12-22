"""Area dosen: kelas yang diampu, tugas, pengumpulan, penilaian, dan rekap nilai."""
from flask import Blueprint

bp = Blueprint("dosen", __name__, url_prefix="/dosen")

from . import dashboard, kelas, tugas, nilai  # noqa: E402,F401
