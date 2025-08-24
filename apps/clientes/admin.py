from django.contrib import admin
from django.db.models import Count
from .models import Cliente


@admin.register(Cliente)
class ClienteAdmin(admin.ModelAdmin):
    list_display = (
        'user', 'organizacao', 'tipo', 'get_nome_completo', 
        'get_email', 'get_total_unidades', 'get_is_active'
    )
    list_filter = ('organizacao', 'tipo', 'user__is_active', 'user__date_joined')
    search_fields = ('user__first_name', 'user__last_name', 'user__email', 'user__username')
    readonly_fields = ('user',)
    
    def get_queryset(self, request):
        return super().get_queryset(request).select_related('user', 'organizacao').annotate(
            total_unidades=Count('unidadeconsumidora')
        )
    
    def get_nome_completo(self, obj):
        return f"{obj.user.first_name} {obj.user.last_name}"
    get_nome_completo.short_description = 'Nome Completo'
    
    def get_email(self, obj):
        return obj.user.email
    get_email.short_description = 'Email'
    
    def get_is_active(self, obj):
        return obj.user.is_active
    get_is_active.boolean = True
    get_is_active.short_description = 'Ativo'
    
    def get_total_unidades(self, obj):
        return getattr(obj, 'total_unidades', 0)
    get_total_unidades.short_description = 'Total Unidades'