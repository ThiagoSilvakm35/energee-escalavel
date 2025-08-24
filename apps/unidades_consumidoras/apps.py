from django.apps import AppConfig


class UnidadesConsumidorasConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'unidades_consumidoras'
    verbose_name = 'Unidades Consumidoras'
    
    def ready(self):
        try:
            import unidades_consumidoras.signals
        except ImportError:
            pass