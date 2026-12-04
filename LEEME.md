# Sistema de Gestión – Taller de Lutería Musicales Carol

Aplicación web (Python + Flask + SQLite). **Todos los datos son sintéticos (ficticios).**
Aplicación de operación + asistente que trabaja **solo con el modelo de aprendizaje automático** (Fases 3–4), entrenado con las órdenes del propio taller. No hay motor de reglas de respaldo.

## Ejecutar en Visual Studio Code
1. Instale Python 3.10+ (marque "Add to PATH") y abra esta carpeta en VS Code (`Archivo > Abrir carpeta`).
2. Abra la terminal (`Ctrl+ñ`) y ejecute:
   ```
   python -m venv .venv
   .venv\Scripts\activate          (Windows)   |   source .venv/bin/activate   (Mac/Linux)
   pip install -r requirements.txt
   python seed.py                   # crea taller.db con los datos ficticios y entrena el modelo del asistente (~20 s)
   python run.py
   ```
3. Abra http://127.0.0.1:5000
4. Pruebas: `pip install pytest` y `python -m pytest tests -q` (34 pruebas).

## Usuarios de demostración (clave `Taller2026!`)
| Rol | Correo |
|---|---|
| Administrador | admin@taller.test |
| Encargado de taller | encargado@taller.test |
| Luthier | l1@taller.test · l2@taller.test · l3@taller.test |

El sistema usa como «hoy» el 30/09/2026 (fin de los datos). Para usar la fecha real: variable de entorno `TALLER_FECHA_DEMO=""`.

## Qué incluye
- Login con roles, bloqueo tras 5 intentos fallidos, protección CSRF, mensajes genéricos, bitácora de auditoría.
- Clientes (alta, edición, baja lógica, identificación única) e instrumentos.
- Órdenes: nueva (fecha prometida obligatoria), lista con filtros, tablero por estado, detalle, máquina de estados (no se salta el control de calidad; cancelar, poner en espera y reabrir exigen motivo), asignación de luthier, historial.
- Presupuestos (mano de obra + materiales; el cliente aprueba o rechaza; sin presupuesto aprobado la orden no pasa a «En proceso») y tareas por orden (controles, pruebas) con vista de pendientes y vencidas.
- Reportes mensuales (Encargado/Administrador): recibidas, entregadas, % a tiempo, ingresos, retrabajo, aprobación de presupuestos, por tipo y por luthier; descarga CSV y Excel (.xlsx).
- Notificaciones al cliente (presupuesto creado, instrumento listo) y bandeja «Notificaciones». Sin servidor de correo quedan como «Simulado» (modo demostración); para enviar de verdad defina `TALLER_SMTP_HOST` (y opcionalmente `TALLER_SMTP_PORT`, `TALLER_SMTP_USER`, `TALLER_SMTP_PASS`, `TALLER_SMTP_FROM`).
- Recuperación de contraseña por enlace de un solo uso (vence en 1 hora; en demostración el enlace se ve en «Notificaciones» como administrador) y cambio de contraseña propio.
- Comprobante de recepción imprimible (o PDF desde el navegador) y copia de seguridad de la base descargable por el Administrador.
- Presupuesto en PDF real, bloqueo de «Lista para entrega» con control de calidad pendiente, riesgo de retraso en el tablero (con filtro) y en cada orden, aviso de serie de instrumento duplicada, y exportación a CSV/Excel de clientes, órdenes e inventario.
- Historial de intervenciones por instrumento (ficha editable; se completa solo al entregar una orden), presupuestos con ítems (borrador → confirmar → aprobar o rechazar), alta de materiales, cambio de rol de usuarios, panel y reportes por rango de fechas, y alertas en pantalla por usuario con interruptor e historial de las ocultas.
- Inventario: stock, consumo por orden (nunca negativo), entradas y ajustes con motivo.
- Panel para Encargado/Administrador: abiertas, vencidas, entregas a tiempo, ingresos del mes, carga por luthier.
- Asistente (modelo entrenado): plazo sugerido con rango y nº de casos similares; semáforo de riesgo con las razones; materiales a reponer. «Usar fecha sugerida» / «Mantener la mía»; el Administrador puede **pausar** cada función y ve el uso registrado.

## El modelo del asistente (único motor)
- **Entrenamiento:** `python seed.py` lo entrena al cargar los datos; después, el Administrador puede **volver a entrenarlo** en Administración > Asistente (con datos reales conviene hacerlo cada trimestre; la pantalla avisa si pasaron más de 90 días). Bosque aleatorio para plazo y riesgo, K vecinos para consumo; exige ≥ 12 meses y ≥ 300 órdenes entregadas. Las librerías están en `requirements.txt`.
- **Sin interruptor de motor:** el modelo siempre es el que responde. No existe «volver a las reglas».
- **Si el modelo no está entrenado o falla:** la función aparece como «no disponible» con una explicación (y el Administrador ve un aviso en su asistente virtual); el resto de la app sigue funcionando. Nunca se sustituye en silencio por otro método, para que todas las sugerencias salgan de un mismo modelo evaluado.
- **Interruptor de seguridad:** el Administrador puede pausar una función (plazo, riesgo, pronóstico) sin apagar las demás; útil porque la del riesgo fue la de menor acierto.
- **Compuerta de calidad:** un modelo nuevo solo reemplaza al vigente si supera a la referencia simple (mediana por tipo de orden) y su AUC de riesgo es mayor que 0,5; si no, se conserva el anterior y se explica por qué.
- **Evaluación:** con datos posteriores al 01/10/2025. Cifras con los datos ficticios: error medio del plazo 4,6 días contra 5,6 de la mediana simple (mejora de ~18 %), y AUC del riesgo 0,69. Es una demostración con datos sintéticos: con datos reales hay que volver a entrenar y evaluar.

## Qué NO incluye / diferencias con el SRS
- La baja de un cliente con órdenes abiertas se **bloquea** (el SRS solo pedía advertir).
- El cliente no entra al sistema: la aprobación del presupuesto la registra el personal.
- Envío de correos: probado solo contra un servidor SMTP de pruebas local (aiosmtpd); no con un proveedor real. Las citas de mantenimiento (CU-21) sí están implementadas.
- Pruebas de usabilidad con usuarios reales, Docker/HTTPS en un servidor real y auditoría formal de accesibilidad: no realizadas (Dockerfile no construido aquí).

## Estructura
`app/` (models, domain = reglas de negocio, asistente + asistente_ml = modelo, security, routes, templates) · `data/` CSV ficticios · `seed.py` · `run.py` · `tests/`

## ¿Dónde está la base de datos?
En un único archivo local, `taller.db` (SQLite), en la carpeta del proyecto: se crea con `python seed.py` y no necesita instalar ningún servidor. Es ideal para desarrollo y demostración.
Para uso real con varios equipos a la vez, se cambia a PostgreSQL o MySQL definiendo la variable `TALLER_DB` (por ejemplo `postgresql+psycopg2://usuario:clave@servidor/taller`) e instalando el controlador; el código no cambia. El Administrador puede descargar una copia desde «Respaldo».

## Seguridad y operación
- La clave de sesión se genera sola y se guarda en `.secret_key` (o use `TALLER_SECRET`). Cookies HttpOnly + SameSite; sesión de 8 h; cabeceras anti-clickjacking; CSRF en todos los formularios; contraseñas con hash; bloqueo tras 5 intentos.
- `run.py` escucha solo en 127.0.0.1 y sin modo depuración (`TALLER_DEBUG=1` lo activa mientras programa). Para publicarla en internet use un servidor de producción (gunicorn/waitress) detrás de HTTPS y defina `TALLER_HTTPS=1`.
- SQLite con llaves foráneas activas y modo WAL; índices en las consultas más usadas.

## Despliegue y operación
- `wsgi.py`, `gunicorn.conf.py`, `Dockerfile`, `docker-compose.yml`, `.env.example`; ruta `/salud`.
- Primer administrador: `python scripts/crear_admin.py` (NO usar `seed.py` en producción; se niega si hay datos salvo `--forzar`).
- Respaldo: `python scripts/respaldo.py respaldos 14` (programar a diario).
- Detalles y plan de piloto: informe de Fases 5 y 6.

## Diseño y asistente virtual
- Tipografía Inter, íconos Lucide y gráficos Chart.js **incluidos en `app/static/vendor/`** (ver `LICENCIAS.txt`): la app no necesita internet para verse bien.
- El **asistente virtual** aparece en todas las pantallas (botón flotante «Asistente virtual») y en el inicio (tarjeta azul). Su resumen sale de `/asistente/resumen` (`app/asistente_resumen.py`): solo lee datos y reutiliza las funciones del asistente (que usan únicamente el modelo entrenado); no guarda nada. No es un chat con inteligencia artificial generativa: son sugerencias del modelo y avisos calculados con los datos del taller.

## Problemas frecuentes en Windows
- **«La ejecución de scripts está deshabilitada» al activar `.venv`** (PowerShell). Elija una:
  1. Solo esa ventana: `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` y luego `.venv\Scripts\activate`.
  2. Su usuario: `Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned`.
  3. Sin activar: `.venv\Scripts\python.exe -m pip install -r requirements.txt`, `.venv\Scripts\python.exe seed.py`, `.venv\Scripts\python.exe run.py`. O use una terminal «Command Prompt» con `.venv\Scripts\activate.bat`.
- **Carpeta en OneDrive:** la base `taller.db` puede bloquearse o duplicarse si OneDrive la sincroniza mientras la app corre. Use una carpeta local fuera de la sincronización.
- **Antes de un uso real:** `seed.py` solo sirve para la demostración (borra la base y pone la clave de demostración a todos). No existe aún un importador de datos reales.

## Plan de mejora y cambio de metas (v1.2, 29/11/2026)

La carpeta `plan_mejora/` contiene los scripts y resultados del plan ejecutado para OM-01 (plazo) y OM-02 (riesgo). Requiere haber ejecutado antes `python seed.py`. Orden: `01_tabla.py`, `02_plazo_variables.py`, `03a_riesgo_historicas.py`, `03b_riesgo_modelos.py`, `04_plazo_afinado.py`; los `resultados_*.txt` son la salida documentada.

**Metas originales:** OM-01 error 20 % menor que la referencia (4,47 días); OM-02 exactitud mayor que 75 %. El plan no las alcanzó (plazo −17,5 %, exactitud máxima 71,2 %).

**Metas revisadas con control de cambios (29/11/2026):** OM-01 reducción de 10 % o más con el intervalo del 95 % sobre 0; OM-02 AUC de 0,65 o más y nivel alto al menos 2 veces más tardío que el bajo. Con ellas: OM-01 −17,5 % (12,9 % a 22,2 %) y OM-02 AUC 0,694 y 3,4 veces: cumplen. OM-03 y el SRS también cumplen.

**Advertencia:** la revisión se hizo después de ver los resultados y no equivale a alcanzar las metas originales; requiere la aprobación escrita del profesor. Los modelos de la aplicación no se modificaron. Todos los datos son sintéticos.

## Tecnologías (versiones probadas el 29/11/2026)

Python 3.13 (la imagen Docker usa 3.12), Flask 3.1.3, Flask-SQLAlchemy 3.1.1, SQLite, Jinja2 3.1.6, Werkzeug 3.1.9, openpyxl 3.1.5, reportlab 5.0.1, scikit-learn 1.9.1, pandas 3.0.5, numpy 2.5.3, joblib 1.6.0, Chart.js 4.6.1 (incluido), gunicorn 27.0.1 (Linux/macOS), waitress (Windows). Pruebas: pytest 9.1.1, pytest-cov 7.1.0, aiosmtpd 1.4.6.

**No verificado:** waitress (Windows), la imagen de Docker (nunca se construyó), las gráficas en navegador y el correo contra un proveedor real. Detalle en los informes de desarrollo y de despliegue.

## Cambios del 29/11/2026 (v1.4)

- **Interfaz:** indicador de avance de seis pasos en cada orden; menú más corto («Tablero», «Órdenes»); botón «Cerrar sesión» diferenciado; menú horizontal desplazable en móvil; ícono de pestaña (favicon); sin textos «· ·» cuando una orden no tiene intervención.
- **H-02:** el riesgo y el pronóstico también registran su uso (junto con el plazo); se ve en Administrador > Asistente.
- **H-05:** las copias de respaldo del mismo segundo ya no se sobrescriben.
- **Pruebas:** 37 aprobadas (3 nuevas), cobertura 94 %. Probado también en Chrome real: panel del asistente, gráfico del inicio y sugerencia en vivo de nueva orden sin errores de JavaScript.
- **Sigue pendiente:** importador de datos reales (H-01), imagen Docker sin construir, waitress (Windows) sin probar, pruebas de usabilidad con personas.
