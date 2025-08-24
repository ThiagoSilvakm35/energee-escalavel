from __future__ import absolute_import, unicode_literals
import os
from celery import Celery
from django.conf import settings

# Define as configurações padrão do Django para o Celery
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'core.settings')

app = Celery('core')

# Carrega as configurações do Celery do arquivo settings.py
app.config_from_object('django.conf:settings', namespace='CELERY')

# Configurar tarefas periódicas
app.conf.beat_schedule = {
    'processar-faturas-diariamente': {
        'task': 'faturas.tasks.processar_faturas',
        'schedule': 86400.0,  # 24 horas
    },
}

# Descobre automaticamente as tasks de todos os apps instalados
app.autodiscover_tasks(lambda: settings.INSTALLED_APPS)

@app.task(bind=True)
def debug_task(self):
    print(f'Request: {self.request!r}')
