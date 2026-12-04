"""Configuración de la aplicación (se puede cambiar con variables de entorno)."""
import os
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

class Config:
    @staticmethod
    def _clave():
        """Clave de sesión: la del entorno, o una aleatoria que se guarda una vez en .secret_key (no queda escrita en el código)."""
        if os.environ.get("TALLER_SECRET"): return os.environ["TALLER_SECRET"]
        f = os.path.join(BASE, ".secret_key")
        if not os.path.exists(f):
            import secrets; open(f, "w").write(secrets.token_hex(32))
        return open(f).read().strip()
    SECRET_KEY = None   # se asigna abajo
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.environ.get("TALLER_HTTPS") == "1"   # ponga TALLER_HTTPS=1 cuando se sirva por HTTPS
    PERMANENT_SESSION_LIFETIME = 60 * 60 * 8                        # la sesión caduca a las 8 horas
    SQLALCHEMY_DATABASE_URI = os.environ.get("TALLER_DB", "sqlite:///" + os.path.join(BASE, "taller.db"))
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    # Los datos son SINTÉTICOS y llegan hasta el 30/09/2026. Con FECHA_DEMO el sistema usa esa fecha como "hoy"
    # para que el tablero, las alertas y el dashboard tengan sentido. Ponga TALLER_FECHA_DEMO="" para usar la fecha real.
    FECHA_DEMO = os.environ.get("TALLER_FECHA_DEMO", "2026-09-30")
    MAX_INTENTOS = 5          # intentos fallidos antes de bloquear (N-04)
    MINUTOS_BLOQUEO = 15
    MIN_SIMILARES = 30        # D-04: con menos casos similares el asistente muestra la mediana general
    PASSWORD_DEMO = os.environ.get("TALLER_CLAVE_DEMO", "Taller2026!")   # SOLO para los usuarios de demostración; en un sitio público cámbiela con TALLER_CLAVE_DEMO

Config.SECRET_KEY = Config._clave()
