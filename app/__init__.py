import os
from datetime import date, datetime
from flask import Flask, render_template, session
from .config import Config
from .models import db
from . import security, domain

def hoy(app=None):
    from flask import current_app
    f = (app or current_app).config.get("FECHA_DEMO")
    return datetime.strptime(f, "%Y-%m-%d").date() if f else date.today()

def crear_app(cfg=None):
    app = Flask(__name__); app.config.from_object(Config)
    if cfg: app.config.update(cfg)
    db.init_app(app)
    if os.environ.get("TALLER_PROXY") == "1":      # detrás de nginx/Caddy/balanceador: respetar el protocolo y la IP originales
        from werkzeug.middleware.proxy_fix import ProxyFix
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
    from sqlalchemy import event
    from sqlalchemy.engine import Engine
    @event.listens_for(Engine, "connect")
    def _pragmas(conn, _):          # SQLite: respetar llaves foráneas y permitir lecturas mientras se escribe
        if conn.__class__.__module__.startswith("sqlite3"):
            cur = conn.cursor(); cur.execute("PRAGMA foreign_keys=ON"); cur.execute("PRAGMA journal_mode=WAL"); cur.close()
    @app.after_request
    def cabeceras(r):
        r.headers.setdefault("X-Content-Type-Options", "nosniff"); r.headers.setdefault("X-Frame-Options", "DENY"); r.headers.setdefault("Referrer-Policy", "same-origin")
        if "uid" in session: r.headers["Cache-Control"] = "no-store"   # no dejar páginas con datos en la caché del navegador
        return r
    app.before_request(security.proteger_csrf)
    from flask import request, url_for
    def pagurl(p):
        a = request.args.to_dict(); a["p"] = p
        return url_for(request.endpoint, **(request.view_args or {}), **a)
    from . import alertas as _al
    app.jinja_env.globals.update(alertas_nuevas=lambda: _al.nuevas(security.usuario_actual()), pagurl=pagurl, csrf_token=security.csrf_token, usuario=security.usuario_actual, puede=domain.puede, hoy=hoy,
                                 fecha=domain.fmt_fecha, cop=domain.cop)
    from .routes import auth, core, ordenes, inventario, admin, reportes
    for m in (auth, core, ordenes, inventario, admin, reportes): app.register_blueprint(m.bp)
    @app.errorhandler(403)
    def e403(e): return render_template("error.html", codigo=403, texto="Su rol no tiene permiso para esta acción."), 403
    @app.errorhandler(404)
    def e404(e): return render_template("error.html", codigo=404, texto="No se encontró lo que busca."), 404
    @app.errorhandler(400)
    def e400(e): return render_template("error.html", codigo=400, texto=getattr(e, "description", "Solicitud inválida.")), 400
    return app
