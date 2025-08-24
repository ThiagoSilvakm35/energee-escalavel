from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from .api import api
from .views import (
    websocket_exemplo, redefinir_senha, dashboard_metrics_api, 
    dashboard_charts_api, dashboard_activities_api, export_dashboard_data
)
from .admin_2fa_middleware import (
    Admin2FAVerificationView, Admin2FASetupView, Admin2FAManageView, admin_2fa_logout
)
# from apps.core.admin import admin_site


urlpatterns = [
    path('admin/', admin.site.urls),
    
    # URLs do 2FA para o admin (com prefixo diferente)
    path('admin-2fa/verify/', Admin2FAVerificationView.as_view(), name='admin_2fa_verify'),
    path('admin-2fa/setup/', Admin2FASetupView.as_view(), name='admin_2fa_setup'),
    path('admin-2fa/manage/', Admin2FAManageView.as_view(), name='admin_2fa_manage'),
    path('admin-2fa/logout/', admin_2fa_logout, name='admin_2fa_logout'),
    
    path("api/v1/", api.urls),
    path('auth/', include('djoser.urls')),
    path('auth/', include('djoser.urls.jwt')),
    
    # MCP - Model Context Protocol (acesso restrito a administradores)
    path('mcp/', include('mcp.urls')),
    path('websocket-exemplo/', websocket_exemplo, name='websocket_exemplo'),
    path('redefinir-senha/<str:uid>/<str:token>/', redefinir_senha, name='redefinir_senha'),
    
    # APIs do Dashboard Admin
    path('admin/api/metrics/', dashboard_metrics_api, name='admin_metrics_api'),
    path('admin/api/charts/', dashboard_charts_api, name='admin_charts_api'),
    path('admin/api/activities/', dashboard_activities_api, name='admin_activities_api'),
    path('admin/api/export/', export_dashboard_data, name='admin_export_data'),
]

urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

# Redirecionar para o React (apenas após os arquivos estáticos)
""" urlpatterns += [
    re_path(r'^.*$', TemplateView.as_view(template_name="index.html"), name="react-frontend"),
] """