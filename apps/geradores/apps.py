from django.apps import AppConfig


class GeradoresConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'geradores'
    verbose_name = 'Geradores'
    
    def ready(self):
        try:
            import geradores.signals
        except ImportError:
            pass