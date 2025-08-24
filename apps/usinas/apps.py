from django.apps import AppConfig


class UsinasConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'usinas'
    
    def ready(self):
        import usinas.signals
