from django.contrib import admin
from .models import Administrador


@admin.register(Administrador)
class AdministradorAdmin(admin.ModelAdmin):
    list_display = ('user', 'organizacao', 'get_nome_completo', 'get_email', 'get_is_active')
    list_filter = ('organizacao', 'user__is_active', 'user__date_joined')
    search_fields = ('user__first_name', 'user__last_name', 'user__email', 'user__username')
    readonly_fields = ('user',)
    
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
    
    def has_add_permission(self, request):
        # Administradores devem ser criados através da API ou interface específica
        return request.user.is_superuser
    
    def has_delete_permission(self, request, obj=None):
        # Apenas superusuários podem deletar administradores
        return request.user.is_superuser