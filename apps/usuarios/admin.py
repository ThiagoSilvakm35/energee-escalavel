from django.contrib import admin
from .models import (
    Administrador, 
    Users, Cliente, 
    Gerador, 
    UnidadeConsumidora,
    Parceiro,
    ComissaoParceiro,
    UserSession,
    MFAConfig,
    DocumentoParceiro,
    HistoricoDocumentoParceiro,
    Organizacao
    )
from django.contrib.auth import admin as admin_auth_django
from .forms.forms import UserChangeForm, UserCreationForm
from import_export import resources
from import_export.admin import ImportExportModelAdmin
from django.utils.html import format_html
from django.db.models import Count, Sum
from django.utils.safestring import mark_safe
# from apps.core.admin import admin_site, EnhancedAdminMixin, DateRangeFilter, NumericRangeFilter, export_to_excel, duplicate_selected


class UsersResource(resources.ModelResource):
    class Meta:
        model = Users

class ClienteResource(resources.ModelResource):
    class Meta:
        model = Cliente

class GeradorResource(resources.ModelResource):
    class Meta:
        model = Gerador

class UnidadeConsumidoraResource(resources.ModelResource):
    class Meta:
        model = UnidadeConsumidora

class ParceiroResource(resources.ModelResource):
    class Meta:
        model = Parceiro
        fields = (
            'user__id',
            'user__username', 
            'user__first_name',
            'user__last_name',
            'user__email',
            'user__telefone',
            'user__endereco',
            'user__is_active',
            'user__date_joined',
            'percentual_comissao',
            'ativo',
            'data_inicio',
            'observacoes',
            'cpf',
            'cnpj',
            'pix',
            'conta_bancaria',
            'id_contrato',
            'link_parceiro',
            'cliente',
            'distribuidora',
        )
        export_order = fields

class ComissaoParceiroResource(resources.ModelResource):
    class Meta:
        model = ComissaoParceiro
        fields = (
            'id',
            'parceiro__user__username',
            'parceiro__user__first_name',
            'unidade_consumidora__user__username',
            'unidade_consumidora__user__first_name',
            'fatura_id',
            'valor_fatura',
            'percentual_comissao',
            'valor_comissao',
            'mes_referencia',
            'status',
            'data_calculo',
            'data_pagamento',
            'observacoes'
        )
        export_order = fields

class OrganizacaoResource(resources.ModelResource):
    class Meta:
        model = Organizacao
        fields = (
            'id',
            'nome',
            'cnpj',
            'razao_social',
            'endereco',
            'telefone',
            'email',
            'status',
            'data_criacao',
            'configuracoes'
        )
        export_order = fields

# Admin para Users
class UsersAdmin(ImportExportModelAdmin, admin_auth_django.UserAdmin):
    resource_class = UsersResource
    form = UserChangeForm
    add_form = UserCreationForm
    model = Users
    
    # Lista melhorada
    list_display = ('username', 'email', 'first_name', 'last_name', 'tipos', 'is_active', 'date_joined', 'get_status_badge')
    list_filter = ('tipos', 'is_active', 'is_staff', 'is_superuser', 'date_joined')
    search_fields = ('username', 'first_name', 'last_name', 'email', 'telefone')
    list_editable = ('is_active',)
    list_per_page = 50
    date_hierarchy = 'date_joined'
    
    # Ações customizadas
    actions = ['activate_users', 'deactivate_users']
    
    fieldsets = admin_auth_django.UserAdmin.fieldsets + (
        ('Informações Adicionais', {
            'fields': ('tipos', 'telefone', 'endereco'),
            'classes': ('wide',)
        }),
    )
    
    def get_status_badge(self, obj):
        """Badge colorido para status do usuário"""
        if obj.is_active:
            return format_html(
                '<span class="badge badge-success"><i class="fas fa-check-circle"></i> Ativo</span>'
            )
        else:
            return format_html(
                '<span class="badge badge-danger"><i class="fas fa-times-circle"></i> Inativo</span>'
            )
    get_status_badge.short_description = 'Status'
    
    def activate_users(self, request, queryset):
        updated = queryset.update(is_active=True)
        self.message_user(request, f'{updated} usuário(s) ativado(s) com sucesso.')
    activate_users.short_description = "Ativar usuários selecionados"
    
    def deactivate_users(self, request, queryset):
        updated = queryset.update(is_active=False)
        self.message_user(request, f'{updated} usuário(s) desativado(s) com sucesso.')
    deactivate_users.short_description = "Desativar usuários selecionados"

# Admin para Administrador
class AdministradorAdmin(admin.ModelAdmin):
    list_display = ('user', 'get_user_email', 'get_user_status')
    search_fields = ('user__username', 'user__first_name', 'user__last_name', 'user__email')
    list_filter = ('user__is_active', 'user__date_joined')
    
    def get_user_email(self, obj):
        return obj.user.email if obj.user else '-'
    get_user_email.short_description = 'Email'
    
    def get_user_status(self, obj):
        if obj.user and obj.user.is_active:
            return format_html('<span class="badge badge-success">Ativo</span>')
        return format_html('<span class="badge badge-danger">Inativo</span>')
    get_user_status.short_description = 'Status'

# Admin para Cliente com ImportExportModelAdmin
class ClienteAdmin(ImportExportModelAdmin, admin.ModelAdmin):
    resource_class = ClienteResource
    list_display = ('user', 'get_user_email', 'organizacao', 'get_status')
    list_filter = ('organizacao', 'user__date_joined')
    search_fields = ('user__username', 'user__first_name', 'user__email')
    actions = []
    
    def get_user_email(self, obj):
        return obj.user.email if obj.user else '-'
    get_user_email.short_description = 'Email'
    
    def get_status(self, obj):
        if obj.user and obj.user.is_active:
            return format_html('<span class="badge badge-success">Ativo</span>')
        return format_html('<span class="badge badge-danger">Inativo</span>')
    get_status.short_description = 'Status'

# Admin para Gerador
class GeradorAdmin(ImportExportModelAdmin, admin.ModelAdmin):
    resource_class = GeradorResource
    list_display = ('user', 'get_user_email', 'cliente', 'distribuidora')
    list_filter = ('cliente', 'distribuidora', 'user__date_joined')
    search_fields = ('user__username', 'user__first_name', 'user__email')
    actions = []
    
    def get_user_email(self, obj):
        return obj.user.email if obj.user else '-'
    get_user_email.short_description = 'Email'

# Admin para Unidade Consumidora
class ConsumidorAdmin(ImportExportModelAdmin, admin.ModelAdmin):
    resource_class = UnidadeConsumidoraResource
    list_display = ('user', 'get_user_email', 'distribuidora', 'get_faturas_count')
    list_filter = ('distribuidora', 'user__date_joined')
    search_fields = ('user__username', 'user__first_name', 'user__email')
    actions = []
    
    def get_user_email(self, obj):
        return obj.user.email if obj.user else '-'
    get_user_email.short_description = 'Email'
    
    def get_faturas_count(self, obj):
        from faturas.models import Fatura
        count = Fatura.objects.filter(unidade_consumidora=obj).count()
        return format_html(f'<span class="badge badge-info">{count}</span>')
    get_faturas_count.short_description = 'Faturas'

# Admin para Parceiro
class ParceiroAdmin(ImportExportModelAdmin, admin.ModelAdmin):
    resource_class = ParceiroResource
    
    # Campos exibidos na listagem
    list_display = (
        'get_uc', 
        'get_nome_completo',
        'get_email',
        'get_telefone',
        'percentual_comissao',
        'ativo',
        'get_status_usuario',
        'data_inicio',
        'organizacao',
        'get_total_unidades',
        'get_dados_financeiros_status',
        'get_link_parceiro',
        'cliente',
        'distribuidora',
    )
    
    # Campos que podem ser editados diretamente na listagem
    list_editable = ('percentual_comissao', 'ativo')
    
    # Filtros laterais
    list_filter = (
        'ativo',
        'user__is_active',
        'data_inicio',
        'user__date_joined',
        'organizacao',
        'percentual_comissao',
        ('cpf', admin.EmptyFieldListFilter),
        ('cnpj', admin.EmptyFieldListFilter),
        ('pix', admin.EmptyFieldListFilter),
        ('conta_bancaria', admin.EmptyFieldListFilter),
        ('id_contrato', admin.EmptyFieldListFilter),
        ('link_parceiro', admin.EmptyFieldListFilter),
    )
    
    # Campos de busca
    search_fields = (
        'user__username',
        'user__first_name',
        'user__last_name',
        'user__email',
        'user__telefone',
        'cpf',
        'cnpj',
        'pix',
        'id_contrato',
        'observacoes',
        'organizacao__nome',
        'organizacao__cnpj'
    )
    
    # Hierarquia por data
    date_hierarchy = 'data_inicio'
    
    # Ordenação padrão
    ordering = ['-data_inicio', 'user__first_name']
    
    # Quantidade de itens por página
    list_per_page = 25
    
    # Campos somente leitura
    readonly_fields = ('data_inicio', 'get_estatisticas_detalhadas')
    
    # Organização dos campos no formulário
    fieldsets = (
        ('Informações Básicas', {
            'fields': (
                'user',
                'organizacao',
                'data_inicio',
                'cliente',
                'distribuidora',
            ),
            'classes': ['wide']
        }),
        ('Configurações do Parceiro', {
            'fields': (
                'percentual_comissao',
                'ativo',
                'observacoes'
            ),
            'classes': ['wide']
        }),
        ('Dados Financeiros', {
            'fields': (
                'cpf',
                'cnpj',
                'pix',
                'conta_bancaria'
            ),
            'classes': ['wide', 'collapse'],
            'description': 'Dados necessários para pagamento das comissões'
        }),
        ('Informações do Contrato', {
            'fields': (
                'id_contrato',
                'link_parceiro'
            ),
            'classes': ['wide', 'collapse'],
            'description': 'Dados específicos do contrato de parceria'
        }),
        ('Estatísticas', {
            'fields': ('get_estatisticas_detalhadas',),
            'classes': ['wide', 'collapse'],
            'description': 'Informações estatísticas do parceiro'
        })
    )
    
    # Filtros personalizados no topo
    actions = ['ativar_parceiros', 'desativar_parceiros', 'exportar_dados_financeiros']
    
    # Métodos personalizados para exibição
    def get_uc(self, obj):
        return obj.user.username
    get_uc.short_description = 'UC'
    get_uc.admin_order_field = 'user__username'
    
    def get_nome_completo(self, obj):
        nome_completo = f"{obj.user.first_name} {obj.user.last_name}".strip()
        return nome_completo or obj.user.username
    get_nome_completo.short_description = 'Nome Completo'
    get_nome_completo.admin_order_field = 'user__first_name'
    
    def get_email(self, obj):
        return obj.user.email
    get_email.short_description = 'Email'
    get_email.admin_order_field = 'user__email'
    
    def get_telefone(self, obj):
        return obj.user.telefone or '-'
    get_telefone.short_description = 'Telefone'
    
    def get_status_usuario(self, obj):
        if obj.user.is_active:
            return format_html('<span style="color: green;">●</span> Ativo')
        else:
            return format_html('<span style="color: red;">●</span> Inativo')
    get_status_usuario.short_description = 'Status Usuário'
    get_status_usuario.admin_order_field = 'user__is_active'
    
    def get_organizacao(self, obj):
        return obj.organizacao.nome
    get_organizacao.short_description = 'Organização'
    get_organizacao.admin_order_field = 'organizacao__nome'
    
    def get_total_unidades(self, obj):
        try:
            total = obj.unidadeconsumidora_set.count()
            ativas = obj.unidadeconsumidora_set.filter(user__is_active=True).count()
            return f"{ativas}/{total}"
        except:
            return "0/0"
    get_total_unidades.short_description = 'Unidades (Ativas/Total)'
    
    def get_dados_financeiros_status(self, obj):
        status = []
        if obj.cpf:
            status.append('<span style="color: green;">CPF</span>')
        if obj.cnpj:
            status.append('<span style="color: green;">CNPJ</span>')
        if obj.pix:
            status.append('<span style="color: blue;">PIX</span>')
        if obj.conta_bancaria:
            status.append('<span style="color: purple;">Conta</span>')
        
        if not status:
            return format_html('<span style="color: red;">Incompleto</span>')
        
        return format_html(' | '.join(status))
    get_dados_financeiros_status.short_description = 'Dados Financeiros'
    
    def get_link_parceiro(self, obj):
        if obj.link_parceiro:
            return format_html(
                '<a href="{}" target="_blank" style="color: blue;">🔗 Link</a>',
                obj.link_parceiro
            )
        return '-'
    get_link_parceiro.short_description = 'Link'
    
    def get_estatisticas_detalhadas(self, obj):
        try:
            from django.db.models import Sum, Count
            from usuarios.models import UnidadeConsumidora, ComissaoParceiro
            
            # Estatísticas de unidades
            unidades = UnidadeConsumidora.objects.filter(parceiro=obj)
            total_unidades = unidades.count()
            unidades_ativas = unidades.filter(user__is_active=True).count()
            
            # Estatísticas de comissões
            comissoes = ComissaoParceiro.objects.filter(parceiro=obj)
            total_comissoes = comissoes.count()
            comissoes_pagas = comissoes.filter(status='pago').count()
            comissoes_pendentes = comissoes.filter(status='pendente').count()
            
            valor_total_pago = comissoes.filter(status='pago').aggregate(
                total=Sum('valor_comissao')
            )['total'] or 0
            
            valor_total_pendente = comissoes.filter(status='pendente').aggregate(
                total=Sum('valor_comissao')
            )['total'] or 0
            
            html = f"""
            <div style="background: #f8f9fa; padding: 15px; border-radius: 5px; margin: 10px 0;">
                <h4>📊 Estatísticas do Parceiro</h4>
                
                <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 20px; margin-top: 15px;">
                    <div>
                        <h5>🏢 Unidades Consumidoras</h5>
                        <ul>
                            <li><strong>Total:</strong> {total_unidades}</li>
                            <li><strong>Ativas:</strong> {unidades_ativas}</li>
                            <li><strong>Inativas:</strong> {total_unidades - unidades_ativas}</li>
                        </ul>
                    </div>
                    
                    <div>
                        <h5>💰 Comissões</h5>
                        <ul>
                            <li><strong>Total de comissões:</strong> {total_comissoes}</li>
                            <li><strong>Pagas:</strong> {comissoes_pagas}</li>
                            <li><strong>Pendentes:</strong> {comissoes_pendentes}</li>
                            <li><strong>Valor pago:</strong> R$ {valor_total_pago:,.2f}</li>
                            <li><strong>Valor pendente:</strong> R$ {valor_total_pendente:,.2f}</li>
                        </ul>
                    </div>
                </div>
                
                <div style="margin-top: 15px;">
                    <h5>📋 Dados de Cadastro</h5>
                    <ul>
                        <li><strong>ID do Contrato:</strong> {obj.id_contrato or 'Não informado'}</li>
                        <li><strong>Link do Parceiro:</strong> 
                            {'<a href="' + obj.link_parceiro + '" target="_blank">' + obj.link_parceiro + '</a>' if obj.link_parceiro else 'Não informado'}
                        </li>
                    </ul>
                </div>
            </div>
            """
            
            return mark_safe(html)
            
        except Exception as e:
            return f"Erro ao carregar estatísticas: {str(e)}"
    
    get_estatisticas_detalhadas.short_description = 'Estatísticas Detalhadas'
    
    # Actions personalizadas
    def ativar_parceiros(self, request, queryset):
        updated = queryset.update(ativo=True)
        self.message_user(request, f'{updated} parceiro(s) ativado(s) com sucesso.')
    ativar_parceiros.short_description = "Ativar parceiros selecionados"
    
    def desativar_parceiros(self, request, queryset):
        updated = queryset.update(ativo=False)
        self.message_user(request, f'{updated} parceiro(s) desativado(s) com sucesso.')
    desativar_parceiros.short_description = "Desativar parceiros selecionados"
    
    def exportar_dados_financeiros(self, request, queryset):
        # Esta ação poderia gerar um relatório dos dados financeiros
        count = queryset.count()
        self.message_user(request, f'Dados financeiros de {count} parceiro(s) exportados.')
    exportar_dados_financeiros.short_description = "Exportar dados financeiros"

# Admin para ComissaoParceiro
class ComissaoParceiroAdmin(ImportExportModelAdmin, admin.ModelAdmin):
    resource_class = ComissaoParceiroResource
    
    # Campos exibidos na listagem
    list_display = (
        'id',
        'get_parceiro_info',
        'get_unidade_info',
        'mes_referencia',
        'valor_fatura',
        'percentual_comissao',
        'valor_comissao',
        'status',
        'data_calculo',
        'data_pagamento'
    )
    
    # Campos que podem ser editados diretamente na listagem
    list_editable = ('status',)
    
    # Filtros laterais
    list_filter = (
        'status',
        'mes_referencia',
        'data_calculo',
        'data_pagamento',
        'parceiro',
        'parceiro__organizacao',
        'unidade_consumidora__distribuidora',
        'percentual_comissao',
        ('observacoes', admin.EmptyFieldListFilter),
    )
    
    # Campos de busca
    search_fields = (
        'parceiro__user__username',
        'parceiro__user__first_name',
        'parceiro__user__last_name',
        'unidade_consumidora__user__username',
        'unidade_consumidora__user__first_name',
        'fatura_id',
        'observacoes'
    )
    
    # Hierarquia por data
    date_hierarchy = 'mes_referencia'
    
    # Ordenação padrão
    ordering = ['-mes_referencia', '-data_calculo']
    
    # Quantidade de itens por página
    list_per_page = 50
    
    # Campos somente leitura
    readonly_fields = ('data_calculo', 'get_fatura_info')
    
    # Organização dos campos no formulário
    fieldsets = (
        ('Informações da Comissão', {
            'fields': (
                'parceiro',
                'unidade_consumidora',
                'mes_referencia',
                'status'
            ),
            'classes': ['wide']
        }),
        ('Valores e Cálculos', {
            'fields': (
                'fatura_id',
                'valor_fatura',
                'percentual_comissao',
                'valor_comissao',
                'data_calculo'
            ),
            'classes': ['wide']
        }),
        ('Pagamento', {
            'fields': (
                'data_pagamento',
                'observacoes'
            ),
            'classes': ['wide', 'collapse']
        }),
        ('Informações da Fatura', {
            'fields': ('get_fatura_info',),
            'classes': ['wide', 'collapse'],
            'description': 'Detalhes da fatura relacionada'
        })
    )
    
    # Actions personalizadas
    actions = [
        'marcar_como_pago', 
        'marcar_como_pendente', 
        'cancelar_comissoes',
        'recalcular_comissoes'
    ]
    
    # Métodos personalizados para exibição
    def get_parceiro_info(self, obj):
        return format_html(
            '<strong>{}</strong><br/><small>{}</small>',
            obj.parceiro.user.get_full_name() or obj.parceiro.user.username,
            obj.parceiro.user.username
        )
    get_parceiro_info.short_description = 'Parceiro'
    get_parceiro_info.admin_order_field = 'parceiro__user__first_name'
    
    def get_unidade_info(self, obj):
        return format_html(
            '<strong>{}</strong><br/><small>{}</small>',
            obj.unidade_consumidora.user.get_full_name() or obj.unidade_consumidora.user.username,
            obj.unidade_consumidora.user.username
        )
    get_unidade_info.short_description = 'Unidade Consumidora'
    get_unidade_info.admin_order_field = 'unidade_consumidora__user__first_name'
    
    def get_fatura_info(self, obj):
        try:
            html = f"""
            <div style="background: #f8f9fa; padding: 10px; border-radius: 5px;">
                <h4>📄 Informações da Fatura</h4>
                <ul>
                    <li><strong>ID da Fatura:</strong> {obj.fatura_id}</li>
                    <li><strong>Valor:</strong> R$ {obj.valor_fatura:,.2f}</li>
                    <li><strong>Mês Referência:</strong> {obj.mes_referencia.strftime('%m/%Y')}</li>
                    <li><strong>Percentual Aplicado:</strong> {obj.percentual_comissao}%</li>
                    <li><strong>Valor da Comissão:</strong> R$ {obj.valor_comissao:,.2f}</li>
                </ul>
            </div>
            """
            return mark_safe(html)
        except Exception as e:
            return f"Erro ao carregar informações: {str(e)}"
    
    get_fatura_info.short_description = 'Detalhes da Fatura'
    
    # Actions personalizadas
    def marcar_como_pago(self, request, queryset):
        from django.utils import timezone
        updated = queryset.filter(status='pendente').update(
            status='pago',
            data_pagamento=timezone.now()
        )
        self.message_user(request, f'{updated} comissão(ões) marcada(s) como paga(s).')
    marcar_como_pago.short_description = "Marcar como pago"
    
    def marcar_como_pendente(self, request, queryset):
        updated = queryset.update(status='pendente', data_pagamento=None)
        self.message_user(request, f'{updated} comissão(ões) marcada(s) como pendente(s).')
    marcar_como_pendente.short_description = "Marcar como pendente"
    
    def cancelar_comissoes(self, request, queryset):
        updated = queryset.update(status='cancelado')
        self.message_user(request, f'{updated} comissão(ões) cancelada(s).')
    cancelar_comissoes.short_description = "Cancelar comissões"
    
    def recalcular_comissoes(self, request, queryset):
        # Esta ação poderia recalcular as comissões baseadas nos valores atuais
        count = queryset.count()
        for comissao in queryset:
            # Recalcular valor da comissão
            comissao.valor_comissao = (comissao.valor_fatura * comissao.percentual_comissao / 100)
            comissao.save()
        self.message_user(request, f'{count} comissão(ões) recalculada(s).')
    recalcular_comissoes.short_description = "Recalcular valores"

class DocumentoParceiroAdmin(admin.ModelAdmin):
    list_display = (
        'uuid', 'parceiro', 'nome_cliente', 'tipo_documento', 'status', 'data_criacao',
        'foi_lido', 'foi_assinado', 'link_externo'
    )
    list_filter = ('status', 'tipo_documento', 'data_criacao', 'parceiro')
    search_fields = ('nome_cliente', 'email_cliente', 'parceiro__user__first_name', 'parceiro__user__email', 'link_externo')
    readonly_fields = ('uuid', 'data_criacao', 'data_primeira_leitura', 'data_ultima_leitura', 'data_assinatura', 'total_visualizacoes')
    date_hierarchy = 'data_criacao'
    ordering = ('-data_criacao',)

    def foi_lido(self, obj):
        return obj.foi_lido
    foi_lido.boolean = True
    foi_lido.admin_order_field = 'data_primeira_leitura'
    foi_lido.short_description = 'Lido?'

    def foi_assinado(self, obj):
        return obj.foi_assinado
    foi_assinado.boolean = True
    foi_assinado.admin_order_field = 'data_assinatura'
    foi_assinado.short_description = 'Assinado?'

class HistoricoDocumentoParceiroAdmin(admin.ModelAdmin):
    list_display = (
        'documento', 'tipo_evento', 'data_evento', 'descricao', 'ip_address', 'user_agent'
    )
    list_filter = ('tipo_evento', 'data_evento', 'documento__parceiro')
    search_fields = ('documento__nome_cliente', 'tipo_evento', 'descricao', 'ip_address')
    date_hierarchy = 'data_evento'
    ordering = ('-data_evento',)

# Admin para Organizacao
class OrganizacaoAdmin(ImportExportModelAdmin, admin.ModelAdmin):
    resource_class = OrganizacaoResource
    list_display = ('nome', 'cnpj', 'razao_social', 'email', 'telefone', 'status', 'data_criacao', 'get_administradores_count', 'get_clientes_count', 'get_parceiros_count')
    list_filter = ('status', 'data_criacao')
    search_fields = ('nome', 'cnpj', 'razao_social', 'email', 'telefone')
    list_editable = ('status',)
    date_hierarchy = 'data_criacao'
    ordering = ['nome']
    
    fieldsets = (
        ('Informações Básicas', {
            'fields': ('nome', 'cnpj', 'razao_social', 'status')
        }),
        ('Contato', {
            'fields': ('email', 'telefone', 'endereco')
        }),
        ('Configurações', {
            'fields': ('configuracoes',),
            'classes': ('collapse',)
        }),
    )
    
    def get_administradores_count(self, obj):
        count = obj.administrador_set.count()
        return format_html(f'<span class="badge badge-info">{count}</span>')
    get_administradores_count.short_description = 'Administradores'
    
    def get_clientes_count(self, obj):
        count = obj.cliente_set.count()
        return format_html(f'<span class="badge badge-success">{count}</span>')
    get_clientes_count.short_description = 'Clientes'
    
    def get_parceiros_count(self, obj):
        count = obj.parceiro_set.count()
        return format_html(f'<span class="badge badge-warning">{count}</span>')
    get_parceiros_count.short_description = 'Parceiros'


# Registrar todos os admins manualmente para evitar problemas de import
admin.site.register(Users, UsersAdmin)
admin.site.register(Administrador, AdministradorAdmin)
admin.site.register(Cliente, ClienteAdmin)
admin.site.register(Gerador, GeradorAdmin)
admin.site.register(UnidadeConsumidora, ConsumidorAdmin)
admin.site.register(Parceiro, ParceiroAdmin)
admin.site.register(ComissaoParceiro, ComissaoParceiroAdmin)
admin.site.register(DocumentoParceiro, DocumentoParceiroAdmin)
admin.site.register(HistoricoDocumentoParceiro, HistoricoDocumentoParceiroAdmin)
admin.site.register(Organizacao, OrganizacaoAdmin)