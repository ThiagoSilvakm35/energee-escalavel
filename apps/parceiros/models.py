from django.db import models
from django.db.models import Sum, Count
from django.utils import timezone
from usuarios.models import Users, Organizacao
from distribuidoras.models import Distribuidora


class Parceiro(models.Model):
    """
    Modelo que representa um parceiro/afiliado no sistema.
    
    Um parceiro é um usuário que pode cadastrar unidades consumidoras
    e receber comissões mensais baseadas no valor das faturas dessas unidades.
    
    Attributes:
        user (Users): Referência ao usuário base
        organizacao (Organizacao): Organização à qual o parceiro pertence
        cliente (Cliente): Cliente vinculado ao parceiro
        distribuidora (Distribuidora): Distribuidora vinculada ao parceiro
        percentual_comissao (Decimal): Percentual de comissão (ex: 5.00 = 5%)
        ativo (bool): Indica se o parceiro está ativo no sistema
        data_inicio (Date): Data de início do parceiro no sistema
        observacoes (str): Observações adicionais sobre o parceiro
        cpf (str): CPF do parceiro para identificação fiscal
        cnpj (str): CNPJ do parceiro (caso seja pessoa jurídica)
        pix (str): Chave PIX para recebimento das comissões
        conta_bancaria (str): Dados da conta bancária para recebimento
    """
    
    user = models.OneToOneField(Users, on_delete=models.CASCADE, primary_key=True)
    organizacao = models.ForeignKey(
        Organizacao, 
        on_delete=models.CASCADE, 
        db_index=True,
        help_text="Organização à qual o parceiro pertence"
    )
    cliente = models.ForeignKey(
        'clientes.Cliente',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_index=True,
        help_text="Cliente vinculado ao parceiro"
    )
    distribuidora = models.ForeignKey(
        Distribuidora,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_index=True,
        help_text="Distribuidora vinculada ao parceiro"
    )
    percentual_comissao = models.DecimalField(
        max_digits=5, 
        decimal_places=2, 
        default=5.00,
        help_text="Percentual de comissão (ex: 5.00 = 5%)"
    )
    ativo = models.BooleanField(
        default=True,
        db_index=True,
        help_text="Indica se o parceiro está ativo"
    )
    data_inicio = models.DateField(
        auto_now_add=True,
        help_text="Data de início do parceiro no sistema"
    )
    observacoes = models.TextField(
        blank=True, 
        null=True,
        help_text="Observações adicionais sobre o parceiro"
    )
    
    # Campos financeiros para recebimento de comissões
    cpf = models.CharField(
        max_length=14, 
        blank=True, 
        null=True, 
        db_index=True,
        help_text="CPF do parceiro no formato 000.000.000-00"
    )
    cnpj = models.CharField(
        max_length=18, 
        blank=True, 
        null=True, 
        db_index=True,
        help_text="CNPJ do parceiro no formato 00.000.000/0000-00"
    )
    pix = models.CharField(
        max_length=255, 
        blank=True, 
        null=True,
        help_text="Chave PIX para recebimento das comissões (CPF, CNPJ, telefone, email ou chave aleatória)"
    )
    conta_bancaria = models.TextField(
        blank=True, 
        null=True,
        help_text="Dados completos da conta bancária para recebimento (banco, agência, conta, titular)"
    )
    id_contrato = models.CharField(
        max_length=50, 
        blank=True, 
        null=True, 
        db_index=True,
        help_text="Código alfanumérico do contrato do parceiro"
    )
    link_parceiro = models.CharField(
        max_length=500, 
        blank=True, 
        null=True,
        help_text="Link personalizado do parceiro (pode ser qualquer texto ou URL)"
    )
    
    # Campos do Zapsign
    zapsign_status = models.CharField(
        max_length=20,
        choices=(
            ('pending', 'Pendente'),
            ('created', 'Criado'),
            ('error', 'Erro'),
        ),
        default='pending',
        db_index=True,
        help_text="Status da criação do template no Zapsign"
    )
    zapsign_error_message = models.TextField(
        blank=True,
        null=True,
        help_text="Mensagem de erro caso a criação falhe"
    )

    class Meta:
        indexes = [
            models.Index(fields=['ativo']),
            models.Index(fields=['data_inicio']),
            models.Index(fields=['id_contrato']),
            models.Index(fields=['zapsign_status']),
            models.Index(fields=['organizacao']),
        ]
        verbose_name = 'Parceiro'
        verbose_name_plural = 'Parceiros'

    def __str__(self):
        cliente_nome = self.cliente.user.first_name if self.cliente else 'N/A'
        distribuidora_nome = self.distribuidora.nome if self.distribuidora else 'N/A'
        return f"{self.user.first_name} - {self.percentual_comissao}% - Cliente: {cliente_nome} - Distribuidora: {distribuidora_nome}"

    def get_unidades_consumidoras(self):
        """
        Retorna todas as unidades consumidoras associadas ao parceiro.
        
        Returns:
            QuerySet: Unidades consumidoras do parceiro
        """
        from unidades_consumidoras.models import UnidadeConsumidora
        return UnidadeConsumidora.objects.filter(parceiro=self)

    def get_comissoes(self):
        """
        Retorna todas as comissões do parceiro.
        
        Returns:
            QuerySet: Comissões do parceiro
        """
        return self.comissaoparceiro_set.all()

    def get_total_comissoes_pendentes(self):
        """
        Retorna o total de comissões pendentes.
        
        Returns:
            Decimal: Valor total das comissões pendentes
        """
        resultado = self.comissaoparceiro_set.filter(
            status='pendente'
        ).aggregate(total=Sum('valor_comissao'))
        return resultado['total'] or 0

    def get_total_comissoes_pagas(self):
        """
        Retorna o total de comissões já pagas.
        
        Returns:
            Decimal: Valor total das comissões pagas
        """
        resultado = self.comissaoparceiro_set.filter(
            status='pago'
        ).aggregate(total=Sum('valor_comissao'))
        return resultado['total'] or 0

    def get_estatisticas(self):
        """
        Retorna estatísticas do parceiro.
        
        Returns:
            dict: Estatísticas do parceiro
        """
        return {
            'ativo': self.ativo,
            'percentual_comissao': self.percentual_comissao,
            'total_unidades': self.get_unidades_consumidoras().count(),
            'total_comissoes_pendentes': self.get_total_comissoes_pendentes(),
            'total_comissoes_pagas': self.get_total_comissoes_pagas(),
            'data_inicio': self.data_inicio,
            'cliente': self.cliente.user.first_name if self.cliente else None,
            'distribuidora': self.distribuidora.nome if self.distribuidora else None,
        }


class ComissaoParceiro(models.Model):
    """
    Modelo que representa as comissões de um parceiro.
    
    Armazena o histórico de comissões calculadas baseadas nas faturas
    das unidades consumidoras associadas ao parceiro.
    """
    
    STATUS_CHOICES = (
        ('pendente', 'Pendente'),
        ('pago', 'Pago'),
        ('cancelado', 'Cancelado'),
    )
    
    parceiro = models.ForeignKey(
        Parceiro, 
        on_delete=models.CASCADE,
        db_index=True,
        help_text="Parceiro que receberá a comissão"
    )
    unidade_consumidora = models.ForeignKey(
        'unidades_consumidoras.UnidadeConsumidora', 
        on_delete=models.CASCADE,
        db_index=True,
        help_text="Unidade consumidora que gerou a comissão"
    )
    # Referência para o modelo Fatura (será importado depois)
    fatura_id = models.IntegerField(
        db_index=True,
        help_text="ID da fatura base para o cálculo"
    )
    valor_fatura = models.DecimalField(
        max_digits=12, 
        decimal_places=2,
        help_text="Valor total da fatura"
    )
    percentual_comissao = models.DecimalField(
        max_digits=5, 
        decimal_places=2,
        help_text="Percentual aplicado para esta comissão"
    )
    valor_comissao = models.DecimalField(
        max_digits=12, 
        decimal_places=2,
        help_text="Valor calculado da comissão"
    )
    mes_referencia = models.DateField(
        db_index=True,
        help_text="Mês de referência da fatura"
    )
    status = models.CharField(
        max_length=10,
        choices=STATUS_CHOICES,
        default='pendente',
        db_index=True,
        help_text="Status da comissão"
    )
    data_calculo = models.DateTimeField(
        auto_now_add=True,
        help_text="Data em que a comissão foi calculada"
    )
    data_pagamento = models.DateTimeField(
        null=True,
        blank=True,
        help_text="Data em que a comissão foi marcada como paga"
    )
    observacoes = models.TextField(
        blank=True,
        null=True,
        help_text="Observações sobre a comissão"
    )

    class Meta:
        indexes = [
            models.Index(fields=['parceiro']),
            models.Index(fields=['unidade_consumidora']),
            models.Index(fields=['fatura_id']),
            models.Index(fields=['mes_referencia']),
            models.Index(fields=['status']),
            models.Index(fields=['data_calculo']),
            models.Index(fields=['parceiro', 'mes_referencia']),
            models.Index(fields=['parceiro', 'status']),
            models.Index(fields=['mes_referencia', 'status']),
        ]
        verbose_name = 'Comissão do Parceiro'
        verbose_name_plural = 'Comissões dos Parceiros'
        # Evita duplicação de comissão para mesma fatura
        unique_together = ['parceiro', 'fatura_id']

    def __str__(self):
        return (f"Comissão {self.parceiro.user.first_name} - "
                f"UC: {self.unidade_consumidora.user.username} - "
                f"R$ {self.valor_comissao}")

    @property
    def fatura(self):
        """
        Property para acessar a fatura relacionada.
        Implementação lazy para evitar problemas de importação circular.
        """
        from faturas.models import Fatura
        try:
            return Fatura.objects.get(id=self.fatura_id)
        except Fatura.DoesNotExist:
            return None

    def marcar_como_pago(self, observacao=None):
        """
        Marca a comissão como paga e registra a data de pagamento.
        
        Args:
            observacao (str): Observação sobre o pagamento
        """
        self.status = 'pago'
        self.data_pagamento = timezone.now()
        if observacao:
            self.observacoes = observacao
        self.save(update_fields=['status', 'data_pagamento', 'observacoes'])


class DocumentoParceiro(models.Model):
    """
    Modelo para documentos do parceiro (contratos, propostas, etc.).
    """
    
    TIPO_CHOICES = (
        ('proposta', 'Proposta'),
        ('termo', 'Termo'),
        ('contrato', 'Contrato'),
        ('simulacao', 'Simulação'),
        ('cadastro', 'Cadastro'),
        ('outro', 'Outro'),
    )
    
    STATUS_CHOICES = (
        ('criado', 'Criado'),
        ('enviado', 'Enviado'),
        ('visualizado', 'Visualizado'),
        ('assinado', 'Assinado'),
        ('cancelado', 'Cancelado'),
    )
    
    parceiro = models.ForeignKey(
        Parceiro,
        on_delete=models.CASCADE,
        db_index=True,
        help_text="Parceiro proprietário do documento"
    )
    tipo_documento = models.CharField(
        max_length=20,
        choices=TIPO_CHOICES,
        help_text="Tipo do documento"
    )
    nome_documento = models.CharField(
        max_length=255,
        help_text="Nome do documento"
    )
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='criado',
        db_index=True,
        help_text="Status atual do documento"
    )
    url_documento = models.URLField(
        blank=True,
        null=True,
        help_text="URL do documento (se aplicável)"
    )
    data_criacao = models.DateTimeField(
        auto_now_add=True,
        help_text="Data de criação do documento"
    )
    data_assinatura = models.DateTimeField(
        null=True,
        blank=True,
        help_text="Data de assinatura do documento"
    )
    observacoes = models.TextField(
        blank=True,
        null=True,
        help_text="Observações sobre o documento"
    )

    class Meta:
        indexes = [
            models.Index(fields=['parceiro']),
            models.Index(fields=['tipo_documento']),
            models.Index(fields=['status']),
            models.Index(fields=['data_criacao']),
        ]
        verbose_name = 'Documento do Parceiro'
        verbose_name_plural = 'Documentos dos Parceiros'

    def __str__(self):
        return f"{self.nome_documento} - {self.parceiro.user.first_name}"


class HistoricoDocumentoParceiro(models.Model):
    """
    Modelo para histórico de eventos dos documentos dos parceiros.
    """
    
    TIPO_EVENTO_CHOICES = (
        ('criado', 'Criado'),
        ('visualizado', 'Visualizado'),
        ('lido', 'Lido'),
        ('codigo_enviado', 'Código Enviado'),
        ('dados_aceitos', 'Dados Aceitos'),
        ('assinado', 'Assinado'),
        ('concluido', 'Concluído'),
        ('removido', 'Removido'),
        ('erro', 'Erro'),
        ('outro', 'Outro'),
    )
    
    documento = models.ForeignKey(
        DocumentoParceiro,
        on_delete=models.CASCADE,
        db_index=True,
        help_text="Documento relacionado ao evento"
    )
    tipo_evento = models.CharField(
        max_length=20,
        choices=TIPO_EVENTO_CHOICES,
        help_text="Tipo do evento"
    )
    descricao = models.TextField(
        help_text="Descrição detalhada do evento"
    )
    data_evento = models.DateTimeField(
        auto_now_add=True,
        help_text="Data e hora do evento"
    )
    usuario_responsavel = models.ForeignKey(
        Users,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        help_text="Usuário responsável pelo evento (se aplicável)"
    )

    class Meta:
        indexes = [
            models.Index(fields=['documento']),
            models.Index(fields=['tipo_evento']),
            models.Index(fields=['data_evento']),
        ]
        verbose_name = 'Histórico do Documento'
        verbose_name_plural = 'Históricos dos Documentos'

    def __str__(self):
        return f"{self.documento.nome_documento} - {self.tipo_evento} - {self.data_evento}"