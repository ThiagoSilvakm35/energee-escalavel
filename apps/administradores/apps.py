from django.apps import AppConfig


class AdministradoresConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'administradores'
    verbose_name = 'Administradores'
    
    def ready(self):
        try:
            import administradores.signals
        except ImportError:
            pass