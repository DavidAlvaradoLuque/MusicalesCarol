"""Notificaciones por correo. Sin SMTP configurado se guardan como «Simulado» (demostración); con TALLER_SMTP_HOST se envían."""
import os, smtplib
from email.message import EmailMessage
from .models import db, Notificacion

def notificar(tipo, destinatario, asunto, cuerpo, orden_id=None):
    if not destinatario: return None
    n = Notificacion(tipo=tipo, destinatario=destinatario, asunto=asunto, cuerpo=cuerpo, orden_id=orden_id)
    host = os.environ.get("TALLER_SMTP_HOST")
    if host:
        try:
            m = EmailMessage(); m["From"] = os.environ.get("TALLER_SMTP_FROM", "taller@musicalescarol.test"); m["To"] = destinatario; m["Subject"] = asunto; m.set_content(cuerpo)
            with smtplib.SMTP(host, int(os.environ.get("TALLER_SMTP_PORT", 25)), timeout=8) as s:
                if os.environ.get("TALLER_SMTP_USER"): s.starttls(); s.login(os.environ["TALLER_SMTP_USER"], os.environ.get("TALLER_SMTP_PASS", ""))
                s.send_message(m)
            n.estado = "Enviado"
        except Exception: n.estado = "Falló"
    db.session.add(n); return n
