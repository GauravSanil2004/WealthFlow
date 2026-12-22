"""Gunicorn configuration for production hosting.

Flask-SocketIO keeps long-lived polling/WebSocket connections open. A single
sync worker would block the whole site while a client is connected, and
multiple workers without a message queue break realtime delivery, so use one
threaded worker instead.
"""

import os

bind = f"0.0.0.0:{os.getenv('PORT', '8000')}"
workers = 1
threads = 100
worker_class = "gthread"
timeout = 120
