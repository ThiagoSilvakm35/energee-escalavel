from ninja import NinjaAPI
from usinas.api import router as usinas_router
from usuarios.api import router as usuarios_router
from usuarios.api_cliente import router as cliente_router
from usuarios.api_consumidores import router as consumidores_router
from usuarios.api_images import image_router
from distribuidoras.api import router as distribuidoras_router
from relatorios.api import router as relatorios_router
from extracao.api import router as extracao_router
from dashboard.api import router as dashboard_router
from pagamentos.api import router as pagamentos_router
from faturas.api import router as faturas_router
# from notificacoes.api import router as notificacoes_router  # Comentado temporariamente


api = NinjaAPI(
    title="Energee", 
    version="1.0.0",
)

api.add_router("/usinas/", usinas_router)
api.add_router("/distribuidoras/", distribuidoras_router)
api.add_router("/usuarios/", usuarios_router)
api.add_router("/usuarios/", image_router)  # Endpoints de upload de imagens
api.add_router("/usuarios/cliente/", cliente_router)
api.add_router("/usuarios/consumidor/", consumidores_router)
api.add_router("/relatorios/", relatorios_router) 
api.add_router("/extracao/", extracao_router)   
api.add_router("/dashboard/", dashboard_router)   
api.add_router("/pagamentos/", pagamentos_router)
api.add_router("/faturas/", faturas_router)
# api.add_router("/notificacoes/", notificacoes_router)  # Comentado temporariamente
  