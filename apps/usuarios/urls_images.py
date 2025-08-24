"""
URLs para endpoints de upload de imagens
"""

from django.urls import path, include
from ninja import NinjaAPI
from .api_images import image_router

# Criar API específica para upload de imagens
images_api = NinjaAPI(
    title="Energee Images API",
    version="1.0.0",
    description="API para upload e gerenciamento de imagens de perfil e logos de organização"
)

# Adicionar os endpoints de imagem
images_api.add_router("/usuarios", image_router)

urlpatterns = [
    path("api/v1/", images_api.urls),
] 