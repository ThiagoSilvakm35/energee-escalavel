from django.contrib import admin
from django import forms
from .models import (
    ValoresTotais,
    RelatorioMensal,
    ValoresTotaisAudit,
    RelatorioMensalAudit,
    ListaBeneficiarias,
    ConsumidoresListaBeneficiarias,
    UsinasListaBeneficiarias,
    ValidacaoDistribuicao,
    VerificacaoInconsistencias
)

# Filtro personalizado para referência
class ReferenciaFilter(admin.SimpleListFilter):
    title = 'Referência'
    parameter_name = 'referencia'

    def lookups(self, request, model_admin):
        # Busca todas as referências únicas ordenadas por data (mais recente primeiro)
        referencias = RelatorioMensal.objects.values_list('referencia', flat=True).distinct().order_by('-referencia')
        return [(ref.strftime('%m/%Y'), ref.strftime('%m/%Y')) for ref in referencias]

    def queryset(self, request, queryset):
        if self.value():
            # Converte a string MM/YYYY de volta para date
            from datetime import datetime
            try:
                data = datetime.strptime(self.value(), '%m/%Y').date()
                return queryset.filter(referencia=data)
            except ValueError:
                return queryset
        return queryset

# Filtro genérico para referência que pode ser usado em diferentes modelos
class ReferenciaGenericaFilter(admin.SimpleListFilter):
    title = 'Referência'
    parameter_name = 'referencia'

    def lookups(self, request, model_admin):
        # Busca todas as referências únicas do modelo atual
        model = model_admin.model
        referencias = model.objects.values_list('referencia', flat=True).distinct().order_by('-referencia')
        return [(ref.strftime('%m/%Y'), ref.strftime('%m/%Y')) for ref in referencias]

    def queryset(self, request, queryset):
        if self.value():
            # Converte a string MM/YYYY de volta para date
            from datetime import datetime
            try:
                data = datetime.strptime(self.value(), '%m/%Y').date()
                return queryset.filter(referencia=data)
            except ValueError:
                return queryset
        return queryset

# Inlines
class ConsumidoresListaBeneficiariasInline(admin.TabularInline):
    model = ConsumidoresListaBeneficiarias
    extra = 0
    fields = ('consumidor', 'energia_destinada', 'percentual', 'fator_ajuste', 'consumo_corrigido', 'consumo_medio')
    readonly_fields = ('percentual',)
    autocomplete_fields = ['consumidor']

class UsinasListaBeneficiariasInline(admin.TabularInline):
    model = UsinasListaBeneficiarias
    extra = 0
    fields = ('usina', 'energia_gerada')
    readonly_fields = ('energia_gerada',)
    autocomplete_fields = ['usina']

class RelatorioMensalInline(admin.TabularInline):
    model = RelatorioMensal
    extra = 0
    fields = ('referencia', 'valor_fatura', 'geracao', 'consumo', 'preco_final', 'status')
    readonly_fields = ('referencia', 'valor_fatura', 'geracao', 'consumo', 'preco_final')
    can_delete = False

# Admin Classes
@admin.register(ValoresTotais)
class ValoresTotaisAdmin(admin.ModelAdmin):
    list_display = ('id', 'credito_compensado_total', 'credito_bruto_total', 'injecao_total', 'acumulado_total')
    list_filter = ('credito_compensado_total', 'credito_bruto_total')
    search_fields = ('id',)
    readonly_fields = ('id',)
    
    fieldsets = (
        ('Valores Totais', {
            'fields': ('credito_compensado_total', 'credito_bruto_total', 'injecao_total', 'acumulado_total')
        }),
    )

@admin.register(RelatorioMensal)
class RelatorioMensalAdmin(admin.ModelAdmin):
    list_display = ('referencia', 'cliente', 'distribuidora', 'usina', 'valor_fatura', 'geracao', 'consumo', 'preco_final', 'status')
    list_filter = (ReferenciaFilter, 'status', 'distribuidora', 'usina', 'consumidores_exclusivos')
    search_fields = ('cliente__user__first_name', 'cliente__user__username', 'distribuidora__nome', 'usina__nome', 'valor_fatura')
    readonly_fields = ('referencia', 'valor_fatura', 'geracao', 'consumo', 'preco_final')
    autocomplete_fields = ['cliente', 'distribuidora', 'usina', 'valores_totais']
    
    fieldsets = (
        ('Informações Básicas', {
            'fields': ('referencia', 'valor_fatura', 'cliente', 'distribuidora', 'usina', 'status')
        }),
        ('Geração e Consumo', {
            'fields': ('geracao', 'geracao_fp', 'consumo', 'consumo_fp', 'acumulado_usina', 'injetada')
        }),
        ('Armazenamento', {
            'fields': ('armazenamento_mensal', 'armazenamento_total')
        }),
        ('Créditos e Valores', {
            'fields': ('creditos_compensado_usina', 'valor_bruto_usina', 'preco_bruto')
        }),
        ('Descontos e Preços', {
            'fields': ('desconto_fatura', 'preco_fatura', 'desconto_cliente', 'preco_cliente', 
                      'desconto_gestao', 'preco_gestao', 'desconto_final', 'preco_final')
        }),
        ('Configurações', {
            'fields': ('consumidores_exclusivos', 'valores_totais', 'desconto')
        }),
    )

@admin.register(ValoresTotaisAudit)
class ValoresTotaisAuditAdmin(admin.ModelAdmin):
    list_display = ('id', 'valores_totais_original', 'tipo_acao', 'usuario_responsavel', 'data_modificacao')
    list_filter = ('tipo_acao', 'data_modificacao', 'usuario_responsavel')
    search_fields = ('valores_totais_original__id', 'usuario_responsavel__username', 'usuario_responsavel__first_name')
    readonly_fields = ('data_modificacao',)
    autocomplete_fields = ['valores_totais_original', 'usuario_responsavel']
    
    fieldsets = (
        ('Informações de Auditoria', {
            'fields': ('valores_totais_original', 'tipo_acao', 'usuario_responsavel', 'data_modificacao')
        }),
        ('Valores', {
            'fields': ('credito_compensado_total', 'credito_bruto_total', 'injecao_total', 'acumulado_total')
        }),
    )

@admin.register(RelatorioMensalAudit)
class RelatorioMensalAuditAdmin(admin.ModelAdmin):
    list_display = ('id', 'relatorio_original', 'referencia', 'cliente', 'distribuidora', 'tipo_acao', 'usuario_responsavel', 'data_modificacao')
    list_filter = (ReferenciaFilter, 'tipo_acao', 'data_modificacao', 'distribuidora', 'usuario_responsavel')
    search_fields = ('relatorio_original__id', 'cliente__user__first_name', 'distribuidora__nome', 'usuario_responsavel__username')
    readonly_fields = ('data_modificacao',)
    autocomplete_fields = ['relatorio_original', 'cliente', 'distribuidora', 'usina', 'valores_totais', 'usuario_responsavel']
    
    fieldsets = (
        ('Informações de Auditoria', {
            'fields': ('relatorio_original', 'tipo_acao', 'usuario_responsavel', 'data_modificacao')
        }),
        ('Informações Básicas', {
            'fields': ('referencia', 'valor_fatura', 'cliente', 'distribuidora', 'usina', 'status')
        }),
        ('Geração e Consumo', {
            'fields': ('geracao', 'geracao_fp', 'consumo', 'consumo_fp', 'acumulado_usina', 'injetada')
        }),
        ('Armazenamento', {
            'fields': ('armazenamento_mensal', 'armazenamento_total')
        }),
        ('Créditos e Valores', {
            'fields': ('creditos_compensado_usina', 'valor_bruto_usina', 'preco_bruto')
        }),
        ('Descontos e Preços', {
            'fields': ('desconto_fatura', 'preco_fatura', 'desconto_cliente', 'preco_cliente', 
                      'desconto_gestao', 'preco_gestao')
        }),
        ('Configurações', {
            'fields': ('consumidores_exclusivos', 'valores_totais', 'desconto')
        }),
    )

@admin.register(ListaBeneficiarias)
class ListaBeneficiariasAdmin(admin.ModelAdmin):
    list_display = ('nome', 'cliente', 'distribuidora', 'referencia', 'consumo_total', 'geracao_total', 'ativo', 'data_criacao')
    list_filter = (ReferenciaGenericaFilter, 'ativo', 'distribuidora', 'cliente')
    search_fields = ('nome', 'cliente__user__first_name', 'distribuidora__nome')
    readonly_fields = ('data_criacao', 'data_atualizacao')
    inlines = [ConsumidoresListaBeneficiariasInline, UsinasListaBeneficiariasInline]
    autocomplete_fields = ['cliente', 'distribuidora']
    
    fieldsets = (
        ('Informações Básicas', {
            'fields': ('nome', 'cliente', 'distribuidora', 'referencia', 'ativo')
        }),
        ('Totais', {
            'fields': ('consumo_total', 'consumo_total_corrigido', 'geracao_total')
        }),
        ('Informações do Sistema', {
            'fields': ('data_criacao', 'data_atualizacao'),
            'classes': ('collapse',)
        }),
    )

@admin.register(ConsumidoresListaBeneficiarias)
class ConsumidoresListaBeneficiariasAdmin(admin.ModelAdmin):
    list_display = ('consumidor', 'lista', 'energia_destinada', 'percentual', 'fator_ajuste', 'consumo_corrigido')
    list_filter = ('lista__ativo', 'lista__distribuidora')
    search_fields = ('consumidor__user__username', 'consumidor__user__first_name', 'lista__nome')
    readonly_fields = ('percentual',)
    autocomplete_fields = ['consumidor', 'lista']

@admin.register(UsinasListaBeneficiarias)
class UsinasListaBeneficiariasAdmin(admin.ModelAdmin):
    list_display = ('usina', 'lista', 'energia_gerada')
    list_filter = ('lista__ativo', 'lista__distribuidora')
    search_fields = ('usina__nome', 'usina__uc', 'lista__nome')
    readonly_fields = ('energia_gerada',)
    autocomplete_fields = ['usina', 'lista']

@admin.register(ValidacaoDistribuicao)
class ValidacaoDistribuicaoAdmin(admin.ModelAdmin):
    list_display = ('lista', 'referencia', 'data_validacao', 'margem_permitida', 'total_unidades', 'percentual_acerto')
    list_filter = (ReferenciaGenericaFilter, 'data_validacao', 'lista__distribuidora', 'lista__cliente')
    search_fields = ('lista__nome', 'lista__cliente__user__first_name', 'lista__distribuidora__nome')
    readonly_fields = ('data_validacao', 'total_unidades', 'unidades_ok', 'unidades_nok', 'percentual_acerto')
    autocomplete_fields = ['lista']
    
    fieldsets = (
        ('Informações Básicas', {
            'fields': ('lista', 'referencia', 'margem_permitida')
        }),
        ('Resultados', {
            'fields': ('resultado', 'snapshot_lista')
        }),
        ('Estatísticas', {
            'fields': ('total_unidades', 'unidades_ok', 'unidades_nok', 'percentual_acerto'),
            'classes': ('collapse',)
        }),
        ('Informações do Sistema', {
            'fields': ('data_validacao',),
            'classes': ('collapse',)
        }),
    )

@admin.register(VerificacaoInconsistencias)
class VerificacaoInconsistenciasAdmin(admin.ModelAdmin):
    list_display = ('nome', 'cliente', 'distribuidora', 'referencia', 'data_verificacao', 'total_listas_verificadas')
    list_filter = (ReferenciaGenericaFilter, 'data_verificacao', 'distribuidora', 'cliente')
    search_fields = ('nome', 'cliente__user__first_name', 'distribuidora__nome')
    readonly_fields = ('data_verificacao', 'total_listas_verificadas', 'ucs_em_listas_sem_faturas', 
                      'ucs_com_faturas_nao_em_listas', 'usinas_em_listas_sem_faturas', 'usinas_com_faturas_nao_em_listas')
    autocomplete_fields = ['cliente', 'distribuidora']
    
    fieldsets = (
        ('Informações Básicas', {
            'fields': ('nome', 'cliente', 'distribuidora', 'referencia')
        }),
        ('Resultados', {
            'fields': ('resultado',)
        }),
        ('Estatísticas', {
            'fields': ('total_listas_verificadas', 'ucs_em_listas_sem_faturas', 'ucs_com_faturas_nao_em_listas',
                      'usinas_em_listas_sem_faturas', 'usinas_com_faturas_nao_em_listas'),
            'classes': ('collapse',)
        }),
        ('Informações do Sistema', {
            'fields': ('data_verificacao',),
            'classes': ('collapse',)
        }),
    )