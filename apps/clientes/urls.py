from ninja import NinjaAPI
from .api import cliente_router

# API específica para clientes
clientes_api = NinjaAPI(
    title="Energee Clientes API",
    version="1.0.0",
    description="API para gestão de clientes do sistema Energee"
)

# Adicionar router de clientes
clientes_api.add_router("/", cliente_router)