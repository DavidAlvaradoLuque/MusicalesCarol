from datetime import datetime, date
from flask_sqlalchemy import SQLAlchemy
db = SQLAlchemy()

class Usuario(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    codigo = db.Column(db.String(10), unique=True)          # U01...
    nombre = db.Column(db.String(120), nullable=False)
    correo = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    rol = db.Column(db.String(30), nullable=False)
    activo = db.Column(db.Boolean, default=True)
    alertas_on = db.Column(db.Boolean, default=True)      # RF-19 CA3: interruptor de alertas
    intentos = db.Column(db.Integer, default=0)
    bloqueado_hasta = db.Column(db.DateTime)

class Cliente(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    codigo = db.Column(db.String(10), unique=True)
    nombre = db.Column(db.String(150), nullable=False)
    tipo_cliente = db.Column(db.String(30), nullable=False, default="particular")
    identificacion = db.Column(db.String(30), unique=True, nullable=False)   # CQ-10: única
    direccion = db.Column(db.String(200))
    telefono = db.Column(db.String(30))
    correo = db.Column(db.String(120))
    estado = db.Column(db.String(10), default="Activo")
    instrumentos = db.relationship("Instrumento", backref="cliente", lazy=True)
    ordenes = db.relationship("Orden", backref="cliente", lazy=True)

class Instrumento(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    codigo = db.Column(db.String(10), unique=True)
    cliente_id = db.Column(db.Integer, db.ForeignKey("cliente.id"), nullable=False)
    tipo = db.Column(db.String(30), nullable=False)
    marca = db.Column(db.String(60)); modelo = db.Column(db.String(60)); serie = db.Column(db.String(60))
    material = db.Column(db.String(60)); fecha_adquisicion = db.Column(db.Date)
    ordenes = db.relationship("Orden", backref="instrumento", lazy=True)

class Orden(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    codigo = db.Column(db.String(10), unique=True)
    cliente_id = db.Column(db.Integer, db.ForeignKey("cliente.id"), nullable=False, index=True)
    instrumento_id = db.Column(db.Integer, db.ForeignKey("instrumento.id"))
    tipo_orden = db.Column(db.String(20), nullable=False)
    intervencion = db.Column(db.String(60))
    luthier_id = db.Column(db.Integer, db.ForeignKey("usuario.id"), index=True)
    estado = db.Column(db.String(25), nullable=False, default="Recibida", index=True)
    fecha_recepcion = db.Column(db.Date, nullable=False, index=True)
    fecha_diagnostico = db.Column(db.Date); fecha_inicio_proceso = db.Column(db.Date); fecha_control_calidad = db.Column(db.Date)
    fecha_lista = db.Column(db.Date); fecha_entrega_real = db.Column(db.Date)
    fecha_prometida = db.Column(db.Date)        # obligatoria al crear (CS-01); en datos históricos puede faltar
    valor_total = db.Column(db.Float)
    observaciones = db.Column(db.Text)
    reaperturas = db.Column(db.Integer, default=0)
    luthier = db.relationship("Usuario", foreign_keys=[luthier_id])
    historial = db.relationship("HistorialEstado", backref="orden", lazy=True, order_by="HistorialEstado.id")

class HistorialEstado(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    orden_id = db.Column(db.Integer, db.ForeignKey("orden.id"), nullable=False)
    desde = db.Column(db.String(25)); hacia = db.Column(db.String(25), nullable=False)
    fecha = db.Column(db.DateTime, default=datetime.now); motivo = db.Column(db.String(300))
    usuario_id = db.Column(db.Integer, db.ForeignKey("usuario.id"))
    usuario = db.relationship("Usuario")

class Material(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    codigo = db.Column(db.String(10), unique=True)
    nombre = db.Column(db.String(100), nullable=False)
    categoria = db.Column(db.String(30), nullable=False)
    unidad = db.Column(db.String(20)); precio = db.Column(db.Float, default=0)
    stock = db.Column(db.Float, default=0)

class Movimiento(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    material_id = db.Column(db.Integer, db.ForeignKey("material.id"), nullable=False)
    tipo = db.Column(db.String(10), nullable=False)          # entrada | consumo | ajuste
    cantidad = db.Column(db.Float, nullable=False)           # positiva; el signo lo da el tipo (ajuste puede ser +/-)
    fecha = db.Column(db.Date, default=date.today)
    orden_id = db.Column(db.Integer, db.ForeignKey("orden.id"))
    motivo = db.Column(db.String(300))
    usuario_id = db.Column(db.Integer, db.ForeignKey("usuario.id"))
    material = db.relationship("Material"); orden = db.relationship("Orden")

class Auditoria(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    fecha = db.Column(db.DateTime, default=datetime.now, index=True)
    usuario = db.Column(db.String(120)); accion = db.Column(db.String(40)); entidad = db.Column(db.String(40))
    detalle = db.Column(db.String(400)); resultado = db.Column(db.String(20), default="Correcto")

class AsistenteConfig(db.Model):
    """Una fila por función del asistente (plazo, riesgo, pronostico). El Administrador las activa o desactiva."""
    clave = db.Column(db.String(20), primary_key=True)
    activa = db.Column(db.Boolean, default=True)

class UsoAsistente(db.Model):
    """Registro de uso (D-05): qué sugirió el asistente y qué eligió la persona."""
    id = db.Column(db.Integer, primary_key=True)
    fecha = db.Column(db.DateTime, default=datetime.now)
    funcion = db.Column(db.String(20)); orden_id = db.Column(db.Integer)
    sugerido = db.Column(db.String(40)); elegido = db.Column(db.String(40)); aceptada = db.Column(db.Boolean)

class Presupuesto(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    codigo = db.Column(db.String(10))
    orden_id = db.Column(db.Integer, db.ForeignKey("orden.id"), nullable=False)
    estado = db.Column(db.String(12), default="Pendiente")      # Borrador | Pendiente | Aprobado | Rechazado
    fecha_creacion = db.Column(db.Date); fecha_decision = db.Column(db.Date)
    mano_obra = db.Column(db.Float, default=0); materiales = db.Column(db.Float, default=0)
    total = db.Column(db.Float, default=0)
    orden = db.relationship("Orden", backref="presupuestos")

class Tarea(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    orden_id = db.Column(db.Integer, db.ForeignKey("orden.id"), nullable=False)
    tipo = db.Column(db.String(40), nullable=False)
    fecha_limite = db.Column(db.Date); fecha_fin = db.Column(db.Date)
    estado = db.Column(db.String(12), default="Pendiente")
    orden = db.relationship("Orden", backref="tareas")

class Notificacion(db.Model):
    """Bandeja de salida. Sin servidor de correo configurado el mensaje queda 'Simulado' (se ve aquí); con TALLER_SMTP_HOST se envía de verdad."""
    id = db.Column(db.Integer, primary_key=True)
    fecha = db.Column(db.DateTime, default=datetime.now, index=True)
    tipo = db.Column(db.String(30)); destinatario = db.Column(db.String(120)); asunto = db.Column(db.String(200)); cuerpo = db.Column(db.Text)
    estado = db.Column(db.String(12), default="Simulado"); orden_id = db.Column(db.Integer)

class Intervencion(db.Model):
    """RF-06: historial de intervenciones de cada instrumento (se completa solo al entregar una orden y también se puede registrar a mano)."""
    id = db.Column(db.Integer, primary_key=True)
    instrumento_id = db.Column(db.Integer, db.ForeignKey("instrumento.id"), nullable=False, index=True)
    orden_id = db.Column(db.Integer, db.ForeignKey("orden.id"))
    tipo = db.Column(db.String(60), nullable=False); fecha = db.Column(db.Date, nullable=False)
    descripcion = db.Column(db.String(300)); usuario_id = db.Column(db.Integer, db.ForeignKey("usuario.id"))
    instrumento = db.relationship("Instrumento", backref="intervenciones"); orden = db.relationship("Orden"); usuario = db.relationship("Usuario")

class PresupuestoItem(db.Model):
    """RF-10: ítems del presupuesto (mano de obra o material)."""
    id = db.Column(db.Integer, primary_key=True)
    presupuesto_id = db.Column(db.Integer, db.ForeignKey("presupuesto.id"), nullable=False)
    tipo = db.Column(db.String(15), nullable=False)          # Mano de obra | Material
    descripcion = db.Column(db.String(150), nullable=False)
    cantidad = db.Column(db.Float, default=1); valor_unitario = db.Column(db.Float, default=0)
    presupuesto = db.relationship("Presupuesto", backref="items")
    @property
    def subtotal(self): return (self.cantidad or 0) * (self.valor_unitario or 0)

class Alerta(db.Model):
    """RF-19: alertas en pantalla por usuario. Las ocultas se conservan en el historial."""
    id = db.Column(db.Integer, primary_key=True)
    usuario_id = db.Column(db.Integer, db.ForeignKey("usuario.id"), nullable=False, index=True)
    clave = db.Column(db.String(60), nullable=False)         # evita duplicar la misma alerta
    tipo = db.Column(db.String(20)); texto = db.Column(db.String(250)); orden_id = db.Column(db.Integer)
    fecha = db.Column(db.DateTime, default=datetime.now); estado = db.Column(db.String(10), default="Nueva")   # Nueva | Vista | Oculta
    __table_args__ = (db.UniqueConstraint("usuario_id", "clave"),)

class Cita(db.Model):
    """CU-21 (propuesto): cita de mantenimiento de un instrumento. Genera aviso al cliente y alerta antes de la fecha."""
    id = db.Column(db.Integer, primary_key=True)
    instrumento_id = db.Column(db.Integer, db.ForeignKey("instrumento.id"), nullable=False, index=True)
    fecha = db.Column(db.Date, nullable=False, index=True); hora = db.Column(db.String(5))
    motivo = db.Column(db.String(200)); estado = db.Column(db.String(12), default="Programada")      # Programada | Realizada | Cancelada
    usuario_id = db.Column(db.Integer, db.ForeignKey("usuario.id")); creada = db.Column(db.DateTime, default=datetime.now)
    instrumento = db.relationship("Instrumento", backref="citas"); usuario = db.relationship("Usuario")
