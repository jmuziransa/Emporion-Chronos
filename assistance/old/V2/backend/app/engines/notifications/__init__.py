"""Notifications engine package — channel CRUD, templated sends, outbox."""
from .service import NotificationEngine, TEMPLATES, render_template  # noqa: F401
