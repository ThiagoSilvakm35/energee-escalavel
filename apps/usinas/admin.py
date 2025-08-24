from django.contrib import admin
from .models import Usinas
from import_export import resources
from import_export.admin import ImportExportModelAdmin


class UsinasResource(resources.ModelResource):
    class Meta:
        model = Usinas

@admin.register(Usinas)
class UsinasAdmin(ImportExportModelAdmin, admin.ModelAdmin):
    resource_class = UsinasResource
    search_fields = ['nome', 'uc']  # Adicionar esta linha

