from django.contrib import admin
from django.contrib.admin import SimpleListFilter
import datetime
from .models import (
    Fatura,
    ConsumoFaturado,
    EnergiaCompensada,
    BandeiraTarifaria,
    Tributo,
    Encargos,
    SaldoGeracao,
    RelatorioAzul
)


class TipoRelatorioFilter(SimpleListFilter):
    title = 'Tipo de Relatório'
    parameter_name = 'tipo'

    def lookups(self, request, model_admin):
        return (
            ('consumo', 'Consumo'),
            ('geracao', 'Geração'),
        )

    def queryset(self, request, queryset):
        # O queryset pode ser para RelatorioAzul ou EnergiaCompensada, então testamos
        if self.value() == 'consumo':
            if 'unidade_consumidora' in [f.name for f in queryset.model._meta.get_fields()]:
                return queryset.filter(unidade_consumidora__isnull=False)
            else:
                return queryset.filter(fatura__unidade_consumidora__isnull=False)
        elif self.value() == 'geracao':
            if 'usina' in [f.name for f in queryset.model._meta.get_fields()]:
                return queryset.filter(usina__isnull=False)
            else:
                return queryset.filter(fatura__usina__isnull=False)
        return queryset

    

class ReferenciaFormatoFilter(SimpleListFilter):
    title = 'Por referencia'
    parameter_name = 'referencia_formato'

    def lookups(self, request, model_admin):
        # Obtém todas as referências distintas
        referencias = model_admin.model.objects.values_list('fatura__referencia', flat=True).distinct().order_by('-fatura__referencia')
        
        # Cria as opções de filtro no formato MMAAAA
        opcoes = []
        for ref in referencias:
            if ref:
                # Formata a referência como MMAAAA
                formato = ref.strftime('%m%Y')
                opcoes.append((formato, formato))
        
        return opcoes

    def queryset(self, request, queryset):
        if not self.value():
            return queryset
        
        # Extrai mês e ano do valor selecionado (formato MMAAAA)
        try:
            mes = int(self.value()[:2])
            ano = int(self.value()[2:])
            return queryset.filter(fatura__referencia__month=mes, fatura__referencia__year=ano)
        except (ValueError, IndexError):
            return queryset

class ReferenciaFaturaFilter(SimpleListFilter):
    title = 'Por referencia'
    parameter_name = 'referencia_formato'

    def lookups(self, request, model_admin):
        # Obtém todas as referências distintas
        referencias = model_admin.model.objects.values_list('referencia', flat=True).distinct().order_by('-referencia')
        
        # Cria as opções de filtro no formato MMAAAA
        opcoes = []
        for ref in referencias:
            if ref:
                # Formata a referência como MMAAAA
                formato = ref.strftime('%m%Y')
                opcoes.append((formato, formato))
        
        return opcoes

    def queryset(self, request, queryset):
        if not self.value():
            return queryset
        
        # Extrai mês e ano do valor selecionado (formato MMAAAA)
        try:
            mes = int(self.value()[:2])
            ano = int(self.value()[2:])
            return queryset.filter(referencia__month=mes, referencia__year=ano)
        except (ValueError, IndexError):
            return queryset


@admin.register(Fatura)
class FaturaAdmin(admin.ModelAdmin):
    list_display = ('tipo_fatura', 'uc', 'referencia', 'distribuidora', 'valor_total')
    list_filter = ('tipo_fatura', 'distribuidora', ReferenciaFaturaFilter, 'uc', 'unidade_consumidora__user__first_name')
    search_fields = ('numero_nota', 'uc', 'referencia', 'unidade_consumidora__user__first_name')
    date_hierarchy = 'vencimento'
    list_per_page = 1000


@admin.register(ConsumoFaturado)
class ConsumoFaturadoAdmin(admin.ModelAdmin):
    list_display = ('fatura', 'tipo_consumo', 'quantidade_kwh', 'tarifa_unitaria', 'valor_total')
    list_filter = ('tipo_consumo','fatura__distribuidora', ReferenciaFormatoFilter, 'fatura__uc', 'fatura__unidade_consumidora__user__first_name')
    search_fields = ('fatura__numero_nota', 'tipo_consumo','fatura__referencia', 'fatura__uc', 'fatura__unidade_consumidora__user__first_name')


@admin.register(EnergiaCompensada)
class EnergiaCompensadaAdmin(admin.ModelAdmin):
    list_display = ('fatura', 'tipo_compensacao', 'quantidade_kwh', 'tarifa_unitaria', 'valor_total')
    list_filter = ('tipo_compensacao','fatura__distribuidora', ReferenciaFormatoFilter,TipoRelatorioFilter, 'fatura__uc', 'fatura__unidade_consumidora__user__first_name')
    search_fields = ('fatura__numero_nota', 'tipo_compensacao','fatura__referencia', 'fatura__uc', 'fatura__unidade_consumidora__user__first_name')


@admin.register(BandeiraTarifaria)
class BandeiraTarifariaAdmin(admin.ModelAdmin):
    list_display = ('fatura', 'tipo_bandeira', 'periodo_inicio', 'periodo_fim', 'quantidade_kwh', 'preco_unitario', 'valor_total')
    list_filter = ('tipo_bandeira','fatura__distribuidora', ReferenciaFormatoFilter, 'fatura__uc', 'fatura__unidade_consumidora__user__first_name')
    search_fields = ('fatura__numero_nota', 'tipo_bandeira','fatura__referencia','fatura__distribuidora', 'fatura__uc', 'fatura__unidade_consumidora__user__first_name')


@admin.register(Tributo)
class TributoAdmin(admin.ModelAdmin):
    list_display = ('fatura', 'nome', 'base_calculo', 'aliquota', 'valor')
    list_filter = ('nome','fatura__distribuidora', ReferenciaFormatoFilter, 'fatura__uc', 'fatura__unidade_consumidora__user__first_name')
    search_fields = ('fatura__numero_nota', 'nome', 'fatura__uc', 'fatura__unidade_consumidora__user__first_name')


@admin.register(Encargos)
class EncargosAdmin(admin.ModelAdmin):
    list_display = ('fatura', 'tipo_encargo', 'quantidade', 'preco_unitario', 'valor_total')
    list_filter = ('tipo_encargo','fatura__distribuidora', ReferenciaFormatoFilter, 'fatura__uc', 'fatura__unidade_consumidora__user__first_name')
    search_fields = ('fatura__numero_nota', 'tipo_encargo', 'fatura__uc', 'fatura__unidade_consumidora__user__first_name')


@admin.register(SaldoGeracao)
class SaldoGeracaoAdmin(admin.ModelAdmin):
    list_display = ('fatura', 'get_uc', 'energia_injetada_ponta', 'energia_injetada_fora_ponta',
                    'consumo_ponta', 'consumo_fora_ponta', 'saldo_final')
    search_fields = ('fatura__numero_nota','fatura__referencia','fatura__distribuidora', 'fatura__uc', 'fatura__unidade_consumidora__user__first_name')
    list_filter = ('fatura__distribuidora', 'fatura__tipo_fatura', ReferenciaFormatoFilter, 'fatura__uc', 'fatura__unidade_consumidora__user__first_name')
    list_per_page = 1000

    def get_uc(self, obj):
        return obj.fatura.uc
    get_uc.short_description = 'UC'
    get_uc.admin_order_field = 'fatura__uc'

""" @admin.register(RelatorioAzul)
class RelatorioAzulAdmin(admin.ModelAdmin):
    list_display = ('referencia','energia_injetada_ponta', 'energia_injetada_fora_ponta',
                    'consumo_ponta', 'consumo_fora_ponta','saldo_final')
    list_filter = ('distribuidora','referencia')
    list_per_page = 1000 """





class MesAnoReferenciaFilter(SimpleListFilter):
    title = 'Mês/Ano de Referência'
    parameter_name = 'mes_ano'

    def lookups(self, request, model_admin):
        qs = model_admin.model.objects.all()
        # Obtém pares distintos de ano e mês a partir do campo 'referencia'
        distinct = qs.order_by().values_list('referencia__year', 'referencia__month').distinct()
        lookups = []
        for ano, mes in distinct:
            if ano and mes:
                # Converte o número do mês para o nome completo
                month_name = datetime.date(1900, mes, 1).strftime('%B')
                # A chave será uma string no formato "ano-mes"
                key = f"{ano}-{mes}"
                lookups.append((key, f"{month_name} {ano}"))
        # Ordena pelo ano e mês (pode ajustar conforme necessário)
        return sorted(lookups, key=lambda x: x[1])

    def queryset(self, request, queryset):
        if self.value():
            try:
                ano, mes = self.value().split('-')
                return queryset.filter(referencia__year=int(ano), referencia__month=int(mes))
            except Exception:
                return queryset
        return queryset



@admin.register(RelatorioAzul)
class RelatorioAzulAdmin(admin.ModelAdmin):
    list_display = (
        'referencia',
        'energia_injetada_ponta',
        'energia_injetada_fora_ponta',
        'consumo_ponta',
        'consumo_fora_ponta',
        'saldo_final'
    )
    list_filter = ('distribuidora', MesAnoReferenciaFilter,TipoRelatorioFilter, 'unidade_consumidora__user__username', 'unidade_consumidora__user__first_name')
    search_fields = ('unidade_consumidora__user__username', 'unidade_consumidora__user__first_name')
    list_per_page = 1000