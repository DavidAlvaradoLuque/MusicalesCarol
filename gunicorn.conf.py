import os
bind = f"0.0.0.0:{os.environ.get('PORT', '8000')}"
workers = int(os.environ.get("WEB_CONCURRENCY", "3"))     # con SQLite basta con 2-3; con PostgreSQL se puede subir
timeout = 60; accesslog = "-"; errorlog = "-"
