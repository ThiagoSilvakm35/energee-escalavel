from django.apps import AppConfig


class ParceirosConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'parceiros'
    verbose_name = 'Parceiros'
    
    def ready(self):
        try:
            import parceiros.signals
        except ImportError:
            pass