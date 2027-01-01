"""WSGI config for GeoBuild."""
import os
from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "geobuild.settings")
application = get_wsgi_application()
