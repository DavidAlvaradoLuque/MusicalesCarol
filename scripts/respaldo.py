"""Copia de seguridad programable de la base SQLite (mismo método que el botón del Administrador).
Uso:  python scripts/respaldo.py [carpeta_destino] [cuantas_copias_conservar]
Programarlo a diario: cron (Linux/Mac)  0 2 * * * cd /ruta/taller && python scripts/respaldo.py respaldos 14   |   Programador de tareas (Windows)."""
import sqlite3, sys, os, glob
from datetime import datetime
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
uri = os.environ.get("TALLER_DB", "sqlite:///" + os.path.join(BASE, "taller.db"))
if not uri.startswith("sqlite:///"): sys.exit("Este script es para SQLite. Con PostgreSQL use pg_dump.")
origen = uri.replace("sqlite:///", "", 1)
destino = sys.argv[1] if len(sys.argv) > 1 else os.path.join(BASE, "respaldos"); guardar = int(sys.argv[2]) if len(sys.argv) > 2 else 14
os.makedirs(destino, exist_ok=True)
base_n = os.path.join(destino, f"taller_{datetime.now():%Y%m%d_%H%M%S}")
arch = base_n + ".db"; n = 1
while os.path.exists(arch): n += 1; arch = f"{base_n}_{n:02d}.db"      # H-05: dos copias en el mismo segundo no se sobrescriben
s = sqlite3.connect(origen); d = sqlite3.connect(arch); s.backup(d); d.close(); s.close()
ok = sqlite3.connect(arch).execute("PRAGMA integrity_check").fetchone()[0]       # verifica que la copia no esté dañada
print("Copia creada:", arch, "· verificación:", ok)
for viejo in sorted(glob.glob(os.path.join(destino, "taller_*.db")))[:-guardar]: os.remove(viejo); print("Eliminada copia antigua:", viejo)
if ok != "ok": sys.exit(1)
