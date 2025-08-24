from django.apps import AppConfig


class UsuariosApiConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'usuarios_api'
    verbose_name = 'API de Usuários'
    
    def ready(self):
        try:
            import usuarios_api.signals
        except ImportError:
            pass