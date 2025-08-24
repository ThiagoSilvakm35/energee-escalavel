from django.contrib import admin
from django.db.models import Count
from .models import Gerador


@admin.register(Gerador)
class GeradorAdmin(admin.ModelAdmin):
    list_display = (
        'user', 'cpf_cnpj', 'distribuidora', 'cliente', 
        'get_nome_completo', 'get_email', 'get_total_usinas', 'get_is_active'
    )
    list_filter = ('distribuidora', 'cliente', 'user__is_active', 'created_at')
    search_fields = (
        'user__first_name', 'user__last_name', 'user__email', 
        'user__username', 'cpf_cnpj'
    )
    readonly_fields = ('user', 'created_at', 'updated_at')
    date_hierarchy = 'created_at'
    
    def get_queryset(self, request):
        return super().get_queryset(request).select_related(
            'user', 'distribuidora', 'cliente__user'
        ).annotate(
            total_usinas=Count('usinas')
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
    
    def get_total_usinas(self, obj):
        return getattr(obj, 'total_usinas', 0)
    get_total_usinas.short_description = 'Total Usinas'