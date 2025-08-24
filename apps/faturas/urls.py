from django.urls import path
from . import views
from . import api

urlpatterns = [
    path('salva_faturas', views.salva_faturas, name='salva_faturas'),
    path('api/', api.router.urls),
]
 