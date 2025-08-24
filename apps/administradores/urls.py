from ninja import NinjaAPI
from .api import administrador_router

# API específica para administradores
administradores_api = NinjaAPI(
    title="Energee Administradores API",
    version="1.0.0",
    description="API para gestão de administradores do sistema Energee"
)

# Adicionar router de administradores
administradores_api.add_router("/", administrador_router)