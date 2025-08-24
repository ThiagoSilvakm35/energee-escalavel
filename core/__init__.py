from __future__ import absolute_import, unicode_literals

# Importa o Celery quando o Django é iniciado
from .celery import app as celery_app

__all__ = ('celery_app',) 