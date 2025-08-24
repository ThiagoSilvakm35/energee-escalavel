from django.contrib import admin
from .models import Distribuidora
from .models import Cliente_Distribuidora,Organizacao_Distribuidora
from import_export import resources
from import_export.admin import ImportExportModelAdmin

class Cliente_Distribuidora_Resource(resources.ModelResource):
    class Meta:
        model = Cliente_Distribuidora

class Organizacao_Distribuidora_Resource(resources.ModelResource):
    class Meta:
        model = Organizacao_Distribuidora

class Distribuidora_Resource(resources.ModelResource):
    class Meta:
        model = Distribuidora

@admin.register(Distribuidora)
class DistribuidoraAdmin(ImportExportModelAdmin, admin.ModelAdmin):
    resource_class = Distribuidora_Resource
    search_fields = ['nome']  # Adicionar esta linha

@admin.register(Cliente_Distribuidora)
class Cliente_DistribuidoraAdmin(ImportExportModelAdmin,admin.ModelAdmin):
     resource_class = Cliente_Distribuidora_Resource

@admin.register(Organizacao_Distribuidora)
class Organizacao_DistribuidoraAdmin(ImportExportModelAdmin,admin.ModelAdmin):
    resource_class = Organizacao_Distribuidora_Resource

