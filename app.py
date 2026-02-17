import os

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

from config.wsgi import application  # noqa: E402

# Compatibility alias for platforms configured with: gunicorn app:app
app = application
