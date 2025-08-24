import os
from django.core.asgi import get_asgi_application
from channels.routing import ProtocolTypeRouter, URLRouter
from channels.auth import AuthMiddlewareStack
import apps.extracao.routing
import apps.notificacoes.routing  # Reativando importação

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'core.settings')

application = ProtocolTypeRouter({
    "http": get_asgi_application(),
    "websocket": AuthMiddlewareStack(
        URLRouter(
            apps.extracao.routing.websocket_urlpatterns +
            apps.notificacoes.routing.websocket_urlpatterns  # Adicionando notificações (lista vazia)
        )
    ),
})