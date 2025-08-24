from django.db import models
from django.contrib.auth.models import AbstractUser
from distribuidoras.models import Distribuidora
from usinas.models import Usinas
import uuid
from datetime import timedelta
import logging
from django.contrib.auth.hashers import make_password
import os
from django.core.files.storage import default_storage

# Logger global para este módulo
logger = logging.getLogger(__name__)

def upload_to_profile_photos(instance, filename):
    """
    Função para definir o caminho de upload das fotos de perfil no S3
    
    Args:
        instance: Instância do modelo Users
        filename: Nome original do arquivo
        
    Returns:
        str: Caminho para salvar no S3
    """
    # Obter extensão do arquivo
    ext = filename.split('.')[-1].lower()
    
    # Gerar nome único usando UUID
    new_filename = f"{uuid.uuid4().hex}.{ext}"
    
    # Retornar caminho organizado por tipo de usuário
    return f"profile_photos/{instance.tipos}/{instance.id}/{new_filename}"

def upload_to_organization_logos(instance, filename):
    """
    Função para definir o caminho de upload dos logos das organizações no S3
    
    Args:
        instance: Instância do modelo Organizacao
        filename: Nome original do arquivo
        
    Returns:
        str: Caminho para salvar no S3
    """
    # Obter extensão do arquivo
    ext = filename.split('.')[-1].lower()
    
    # Gerar nome único usando UUID
    new_filename = f"logo_{uuid.uuid4().hex}.{ext}"
    
    # Retornar caminho organizado por organização
    return f"organization_logos/{instance.id}/{new_filename}"

class Organizacao(models.Model):
    """
    Modelo que representa uma organização no sistema.
    
    Uma organização é a entidade superior que agrupa operações,
    administradores e todos os recursos relacionados.
    
    Attributes:
        nome (str): Nome da organização
        cnpj (str): CNPJ da organização (único)
        razao_social (str): Razão social da organização
        endereco (str): Endereço completo da organização
        telefone (str): Telefone de contato
        email (str): Email de contato
        status (bool): Indica se a organização está ativa
        data_criacao (DateTime): Data de criação da organização
        configuracoes (dict): Configurações específicas da organização
        logo (ImageField): Logo da organização
    """
    
    nome = models.CharField(
        max_length=255, 
        db_index=True,
        help_text="Nome da organização"
    )
    cnpj = models.CharField(
        max_length=18, 
        unique=True, 
        db_index=True,
        help_text="CNPJ da organização no formato 00.000.000/0000-00"
    )
    razao_social = models.CharField(
        max_length=255,
        help_text="Razão social da organização"
    )
    endereco = models.TextField(
        help_text="Endereço completo da organização"
    )
    telefone = models.CharField(
        max_length=20,
        help_text="Telefone de contato da organização"
    )
    email = models.EmailField(
        help_text="Email de contato da organização"
    )
    status = models.BooleanField(
        default=True,
        db_index=True,
        help_text="Indica se a organização está ativa"
    )
    data_criacao = models.DateTimeField(
        auto_now_add=True,
        help_text="Data de criação da organização"
    )
    configuracoes = models.JSONField(
        default=dict,
        help_text="Configurações específicas da organização"
    )
    logo = models.ImageField(
        upload_to=upload_to_organization_logos,
        blank=True,
        null=True,
        help_text="Logo da organização (PNG, JPG, JPEG, WebP - máx 5MB)"
    )

    class Meta:
        indexes = [
            models.Index(fields=['nome']),
            models.Index(fields=['cnpj']),
            models.Index(fields=['status']),
            models.Index(fields=['data_criacao']),
            models.Index(fields=['nome', 'status']),
        ]
        verbose_name = "Organização"
        verbose_name_plural = "Organizações"
        ordering = ['nome']

    def __str__(self):
        return f"{self.nome} - {self.cnpj}"

    def get_administradores_ativos(self):
        """
        Retorna todos os administradores ativos da organização.
        
        Returns:
            QuerySet: Administradores ativos da organização
        """
        return self.administrador_set.filter(user__is_active=True)

    def get_clientes_ativos(self):
        """
        Retorna todos os clientes ativos da organização.
        
        Returns:
            QuerySet: Clientes ativos da organização
        """
        return self.cliente_set.filter(user__is_active=True)

    def get_parceiros_ativos(self):
        """
        Retorna todos os parceiros ativos da organização.
        
        Returns:
            QuerySet: Parceiros ativos da organização
        """
        return self.parceiro_set.filter(ativo=True)

    def get_estatisticas(self):
        """
        Retorna estatísticas da organização.
        
        Returns:
            dict: Estatísticas da organização
        """
        from django.db.models import Count
        
        return {
            'total_administradores': self.administrador_set.count(),
            'total_clientes': self.cliente_set.count(),
            'total_parceiros': self.parceiro_set.count(),
            'total_geradores': self.gerador_set.count(),
            'total_unidades_consumidoras': self.unidadeconsumidora_set.count(),
        }
    
    def get_logo_url(self):
        """
        Retorna a URL completa do logo da organização.
        
        Returns:
            str: URL completa do logo ou None se não houver
        """
        if self.logo:
            try:
                from django.conf import settings
                domain = settings.AWS_S3_CUSTOM_DOMAIN
                # Garantir que a URL tenha protocolo HTTPS
                if not domain.startswith('http'):
                    domain = f"https://{domain}"
                return f"{domain}/{self.logo}"
            except:
                return self.logo.url if hasattr(self.logo, 'url') else str(self.logo)
        return None

    def delete_logo(self):
        """
        Remove o logo atual da organização, incluindo o arquivo do S3.
        """
        if self.logo:
            try:
                # Deletar arquivo do S3
                from django.core.files.storage import default_storage
                default_storage.delete(self.logo.name)
            except Exception as e:
                import logging
                logger = logging.getLogger(__name__)
                logger.warning(f"Erro ao deletar logo do S3: {e}")
            
            # Limpar o campo
            self.logo = None
            self.save(update_fields=['logo'])

    def __str__(self):
        return self.nome
    
class Users(AbstractUser):
    username = models.CharField('uc', unique=True, max_length=150, db_index=True)
    choices_tipos = (
        ('AD', 'Administrador'), 
        ('GE', 'Gerador'),
        ('CL', 'Cliente'), 
        ('CO', 'Unidade Consumidora'),
        ('PA', 'Parceiro'),
        ('API', 'api')
    )
    tipos = models.CharField(max_length=3, choices=choices_tipos, db_index=True)
    telefone = models.CharField(max_length=15, blank=True, null=True)
    endereco = models.CharField(max_length=255, blank=True, null=True)
    distribuidoras = models.ManyToManyField(Distribuidora)
    last_password_reset_token = models.CharField(max_length=255, blank=True, null=True)
    foto_perfil = models.ImageField(
        upload_to=upload_to_profile_photos,
        blank=True,
        null=True,
        help_text="Foto de perfil do usuário (PNG, JPG, JPEG, WebP - máx 5MB)"
    )
    
    class Meta:
        indexes = [
            models.Index(fields=['email']),
            models.Index(fields=['username']),
            models.Index(fields=['tipos']),
            models.Index(fields=['is_active']),
            models.Index(fields=['date_joined']),
            models.Index(fields=['tipos', 'is_active']),
        ]
    
    def __str__(self):
        return f"{self.first_name} ({self.username})"
    
    def get_foto_perfil_url(self):
        """
        Retorna a URL completa da foto de perfil do usuário.
        
        Returns:
            str: URL completa da foto de perfil ou None se não houver
        """
        if self.foto_perfil:
            try:
                from django.conf import settings
                domain = settings.AWS_S3_CUSTOM_DOMAIN
                # Garantir que a URL tenha protocolo HTTPS
                if not domain.startswith('http'):
                    domain = f"https://{domain}"
                return f"{domain}/{self.foto_perfil}"
            except:
                return self.foto_perfil.url if hasattr(self.foto_perfil, 'url') else str(self.foto_perfil)
        return None

    def delete_foto_perfil(self):
        """
        Remove a foto de perfil atual do usuário, incluindo o arquivo do S3.
        """
        if self.foto_perfil:
            try:
                # Deletar arquivo do S3
                from django.core.files.storage import default_storage
                default_storage.delete(self.foto_perfil.name)
            except Exception as e:
                import logging
                logger = logging.getLogger(__name__)
                logger.warning(f"Erro ao deletar foto de perfil do S3: {e}")
            
            # Limpar o campo
            self.foto_perfil = None
            self.save(update_fields=['foto_perfil'])

class Administrador(models.Model):
    user = models.OneToOneField(Users, on_delete=models.CASCADE, primary_key=True)
    organizacao = models.ForeignKey(
        Organizacao,
        on_delete=models.CASCADE,
        db_index=True,
        help_text="Organização à qual o administrador pertence"
    )

    class Meta:
        indexes = [
            models.Index(fields=['organizacao']),
            models.Index(fields=['user', 'organizacao']),
        ]
        verbose_name = "Administrador"
        verbose_name_plural = "Administradores"

    def __str__(self):
        return f"{self.user.first_name} - {self.organizacao.nome}"

class Cliente(models.Model):
    user = models.OneToOneField(Users, on_delete=models.CASCADE, primary_key=True)
    organizacao = models.ForeignKey(
        Organizacao, 
        on_delete=models.CASCADE, 
        db_index=True,
        help_text="Organização à qual o cliente pertence"
    )
    
    # Novo campo tipo com choices
    TIPO_CHOICES = (
        ('empresa', 'Empresa'),
        ('associacao', 'Associação')
    )
    tipo = models.CharField(
        max_length=10, 
        choices=TIPO_CHOICES, 
        default='empresa',
        db_index=True,
        help_text="Tipo do cliente: Empresa ou Associação"
    )

    class Meta:
        indexes = [
            models.Index(fields=['user']),
            models.Index(fields=['tipo']),
            models.Index(fields=['organizacao']),
        ]

    def __str__(self):
        return self.user.first_name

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
        'usuarios.Cliente',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_index=True,
        help_text="Cliente vinculado ao parceiro"
    )
    distribuidora = models.ForeignKey(
        'distribuidoras.Distribuidora',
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
        return f"{self.user.first_name} - {self.percentual_comissao}% - Cliente: {self.cliente.user.first_name if self.cliente else 'N/A'} - Distribuidora: {self.distribuidora.nome if self.distribuidora else 'N/A'}"

class Gerador(models.Model):
    user = models.OneToOneField(Users, on_delete=models.CASCADE, primary_key=True)
    cpf_cnpj = models.CharField(default=0, max_length=30, db_index=True)
    cliente = models.ForeignKey(Cliente, on_delete=models.SET_NULL, null=True, db_index=True)
    distribuidora = models.ForeignKey(Distribuidora, on_delete=models.CASCADE, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True, help_text="Data e hora de criação do gerador")
    updated_at = models.DateTimeField(auto_now=True, help_text="Data e hora da última atualização do gerador")
    
    class Meta:
        indexes = [
            models.Index(fields=['cliente']),
            models.Index(fields=['distribuidora']),
            models.Index(fields=['cpf_cnpj']),
            models.Index(fields=['created_at']),
            models.Index(fields=['updated_at']),
        ]
    
    def __str__(self):
        return self.user.first_name

class UnidadeConsumidora(models.Model):
    user = models.OneToOneField(Users, on_delete=models.CASCADE, primary_key=True)
    distribuidora = models.ForeignKey(Distribuidora, on_delete=models.CASCADE, db_index=True)
    consumo_medio = models.DecimalField(default=0, max_digits=10, decimal_places=3)
    cliente = models.ForeignKey(Cliente, on_delete=models.CASCADE, db_index=True)
    concorrente = models.BooleanField(default=False, db_index=True)
    usina = models.ForeignKey(Usinas, on_delete=models.SET_NULL, null=True, blank=True, db_index=True)
    
    # Campo para associar a um parceiro (opcional)
    parceiro = models.ForeignKey(
        Parceiro, 
        on_delete=models.SET_NULL, 
        null=True, 
        blank=True, 
        db_index=True,
        help_text="Parceiro responsável por esta unidade consumidora"
    )
    
    # Campos financeiros
    cpf = models.CharField(max_length=14, blank=True, null=True, db_index=True, help_text="CPF no formato 000.000.000-00")
    cnpj = models.CharField(max_length=18, blank=True, null=True, db_index=True, help_text="CNPJ no formato 00.000.000/0000-00")
    pix = models.CharField(max_length=255, blank=True, null=True, help_text="Chave PIX (CPF, CNPJ, telefone, email ou chave aleatória)")
    conta_bancaria = models.CharField(max_length=255, blank=True, null=True, help_text="Dados da conta bancária")
    
    # Novos campos para crawler
    login_crawler = models.CharField(max_length=255, blank=True, null=True, help_text="Login para acesso ao sistema da distribuidora")
    senha_crawler = models.CharField(max_length=255, blank=True, null=True, help_text="Senha para acesso ao sistema da distribuidora")
    
    # Campo para controlar se os dados de crawler foram configurados no primeiro acesso
    crawler_configurado = models.BooleanField(
        default=False, 
        db_index=True,
        help_text="Indica se os dados de login da distribuidora foram configurados no primeiro acesso"
    )

    percentual_desconto = models.DecimalField(
        max_digits=5, decimal_places=2, default=15, null=True,
        help_text="Percentual de desconto aplicado ao consumidor"
    )
    
    # Campos de timestamp
    created_at = models.DateTimeField(
        auto_now_add=True,
        help_text="Data e hora de criação da unidade consumidora"
    )
    updated_at = models.DateTimeField(
        auto_now=True,
        help_text="Data e hora da última atualização"
    )

    class Meta:
        indexes = [
            models.Index(fields=['distribuidora']),
            models.Index(fields=['cliente']),
            models.Index(fields=['usina']),
            models.Index(fields=['concorrente']),
            models.Index(fields=['consumo_medio']),
            models.Index(fields=['parceiro']),
            models.Index(fields=['cliente', 'distribuidora']),
            models.Index(fields=['cliente', 'concorrente']),
            models.Index(fields=['parceiro', 'cliente']),
            # Índices para os campos financeiros
            models.Index(fields=['cpf']),
            models.Index(fields=['cnpj']),
            # Índice para login_crawler (para buscas de automação)
            models.Index(fields=['login_crawler']),
            # Índice para crawler_configurado (para verificação de primeiro acesso)
            models.Index(fields=['crawler_configurado']),
            # Índices para timestamps
            models.Index(fields=['created_at']),
            models.Index(fields=['updated_at']),
        ]

    def __str__(self):
        return self.user.first_name

class ComissaoParceiro(models.Model):
    """
    Modelo que representa as comissões de um parceiro.
    
    Armazena o histórico de comissões calculadas baseadas nas faturas
    das unidades consumidoras associadas ao parceiro.
    
    Attributes:
        parceiro (Parceiro): Parceiro que receberá a comissão
        unidade_consumidora (UnidadeConsumidora): UC que gerou a comissão
        fatura (Fatura): Fatura base para o cálculo da comissão
        valor_fatura (Decimal): Valor total da fatura
        percentual_comissao (Decimal): Percentual aplicado para esta comissão
        valor_comissao (Decimal): Valor calculado da comissão
        mes_referencia (Date): Mês de referência da fatura
        status (str): Status da comissão (pendente/pago)
        data_calculo (DateTime): Data em que a comissão foi calculada
        data_pagamento (DateTime): Data em que a comissão foi marcada como paga
        observacoes (str): Observações sobre a comissão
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
        UnidadeConsumidora, 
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
            observacao (str, optional): Observação sobre o pagamento
        """
        from django.utils import timezone
        
        self.status = 'pago'
        self.data_pagamento = timezone.now()
        if observacao:
            self.observacoes = f"{self.observacoes or ''}\n{observacao}".strip()
        self.save()

class UserSession(models.Model):
    """
    Modelo para rastrear sessões ativas dos usuários.
    
    Permite controle de múltiplas sessões, detecção de logins suspeitos
    e logout forçado em casos de comprometimento.
    
    Attributes:
        user (Users): Usuário da sessão
        session_key (str): Chave única da sessão
        ip_address (str): Endereço IP da sessão
        user_agent (str): User-Agent do navegador
        created_at (DateTime): Data/hora de criação da sessão
        last_activity (DateTime): Última atividade registrada
        is_active (bool): Indica se a sessão está ativa
        login_location (str): Localização estimada do login (opcional)
        device_info (str): Informações do dispositivo (opcional)
    """
    
    user = models.ForeignKey(
        Users, 
        on_delete=models.CASCADE,
        db_index=True,
        help_text="Usuário da sessão"
    )
    session_key = models.CharField(
        max_length=255,
        unique=True,
        db_index=True,
        help_text="Chave única da sessão (JTI do JWT)"
    )
    ip_address = models.GenericIPAddressField(
        help_text="Endereço IP da sessão"
    )
    user_agent = models.TextField(
        max_length=500,
        blank=True,
        null=True,
        help_text="User-Agent do navegador"
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        help_text="Data/hora de criação da sessão"
    )
    last_activity = models.DateTimeField(
        auto_now=True,
        help_text="Última atividade registrada"
    )
    is_active = models.BooleanField(
        default=True,
        db_index=True,
        help_text="Indica se a sessão está ativa"
    )
    login_location = models.CharField(
        max_length=255,
        blank=True,
        null=True,
        help_text="Localização estimada do login"
    )
    device_info = models.CharField(
        max_length=255,
        blank=True,
        null=True,
        help_text="Informações do dispositivo"
    )

    class Meta:
        indexes = [
            models.Index(fields=['user']),
            models.Index(fields=['session_key']),
            models.Index(fields=['ip_address']),
            models.Index(fields=['created_at']),
            models.Index(fields=['last_activity']),
            models.Index(fields=['is_active']),
            models.Index(fields=['user', 'is_active']),
            models.Index(fields=['user', 'created_at']),
            models.Index(fields=['ip_address', 'created_at']),
        ]
        verbose_name = 'Sessão de Usuário'
        verbose_name_plural = 'Sessões de Usuário'
        ordering = ['-last_activity']

    def __str__(self):
        return f"{self.user.email} - {self.ip_address} - {self.created_at.strftime('%d/%m/%Y %H:%M')}"
    
    def deactivate(self):
        """Desativa a sessão"""
        self.is_active = False
        self.save()
    
    def is_suspicious(self):
        """
        Verifica se a sessão é suspeita baseada em critérios como:
        - Múltiplos IPs diferentes para o mesmo usuário
        - Localização incomum
        - Atividade fora do padrão normal
        """
        from django.utils import timezone
        from datetime import timedelta
        
        # Verificar se há outras sessões ativas do mesmo usuário em IPs diferentes
        recent_sessions = UserSession.objects.filter(
            user=self.user,
            is_active=True,
            created_at__gte=timezone.now() - timedelta(hours=24)
        ).exclude(id=self.id)
        
        different_ips = recent_sessions.values('ip_address').distinct().count()
        
        # Considerar suspeito se há mais de 2 IPs diferentes nas últimas 24h
        return different_ips > 2
    
    @classmethod
    def cleanup_old_sessions(cls, days=30):
        """
        Remove sessões antigas para manter a base de dados limpa
        
        Args:
            days (int): Número de dias para manter as sessões
        """
        from django.utils import timezone
        from datetime import timedelta
        
        cutoff_date = timezone.now() - timedelta(days=days)
        old_sessions = cls.objects.filter(last_activity__lt=cutoff_date)
        count = old_sessions.count()
        old_sessions.delete()
        
        return count
    
    @classmethod
    def force_logout_user(cls, user_id):
        """
        Força logout de todas as sessões de um usuário
        
        Args:
            user_id (int): ID do usuário
        """
        sessions = cls.objects.filter(user_id=user_id, is_active=True)
        count = sessions.count()
        sessions.update(is_active=False)
        
        if count > 0:
            security_logger.warning(f"Force logout applied to {count} sessions for user {user_id}")
        
        return count

class MFAConfig(models.Model):
    """
    Configuração de Multi-Factor Authentication (MFA) para usuários.
    
    Armazena as configurações de autenticação de dois fatores usando TOTP 
    (Time-based One-Time Password). O MFA é opcional e pode ser ativado/desativado
    pelo usuário.
    
    Attributes:
        user (Users): Usuário que possui a configuração MFA
        is_enabled (bool): Indica se o MFA está ativado
        secret_key (str): Chave secreta para geração dos códigos TOTP
        backup_codes (str): Códigos de backup para recuperação (JSON)
        created_at (DateTime): Data de criação da configuração
        last_used (DateTime): Última vez que o MFA foi usado
        failed_attempts (int): Número de tentativas falhadas consecutivas
        is_locked (bool): Indica se o MFA está temporariamente bloqueado
        locked_until (DateTime): Data até quando o MFA está bloqueado
    """
    
    user = models.OneToOneField(
        Users,
        on_delete=models.CASCADE,
        primary_key=True,
        help_text="Usuário que possui a configuração MFA"
    )
    is_enabled = models.BooleanField(
        default=False,
        db_index=True,
        help_text="Indica se o MFA está ativado para este usuário"
    )
    secret_key = models.CharField(
        max_length=32,
        blank=True,
        null=True,
        help_text="Chave secreta base32 para geração dos códigos TOTP"
    )
    backup_codes = models.TextField(
        blank=True,
        null=True,
        help_text="Códigos de backup para recuperação (armazenados como JSON)"
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        help_text="Data de criação da configuração MFA"
    )
    last_used = models.DateTimeField(
        null=True,
        blank=True,
        help_text="Última vez que o MFA foi usado com sucesso"
    )
    failed_attempts = models.IntegerField(
        default=0,
        help_text="Número de tentativas falhadas consecutivas"
    )
    is_locked = models.BooleanField(
        default=False,
        db_index=True,
        help_text="Indica se o MFA está temporariamente bloqueado"
    )
    locked_until = models.DateTimeField(
        null=True,
        blank=True,
        help_text="Data até quando o MFA está bloqueado"
    )

    class Meta:
        indexes = [
            models.Index(fields=['user']),
            models.Index(fields=['is_enabled']),
            models.Index(fields=['is_locked']),
            models.Index(fields=['last_used']),
        ]
        verbose_name = 'Configuração MFA'
        verbose_name_plural = 'Configurações MFA'

    def __str__(self):
        status = "Ativado" if self.is_enabled else "Desativado"
        return f"MFA {self.user.email} - {status}"

    def generate_secret_key(self):
        """
        Gera uma nova chave secreta para TOTP
        """
        import pyotp
        self.secret_key = pyotp.random_base32()
        return self.secret_key

    def get_provisioning_uri(self, issuer_name="Energee"):
        """
        Gera a URI para configuração no app autenticador
        
        Args:
            issuer_name (str): Nome do serviço/empresa
            
        Returns:
            str: URI para gerar QR code
        """
        if not self.secret_key:
            self.generate_secret_key()
            self.save()
        
        import pyotp
        totp = pyotp.TOTP(self.secret_key)
        return totp.provisioning_uri(
            name=self.user.email,
            issuer_name=issuer_name
        )

    def verify_token(self, token):
        """
        Verifica se o código TOTP fornecido é válido
        
        Args:
            token (str): Código de 6 dígitos fornecido pelo usuário
            
        Returns:
            bool: True se o código é válido, False caso contrário
        """
        from django.utils import timezone
        
        # Verificar se está bloqueado
        if self.is_locked:
            if self.locked_until and timezone.now() < self.locked_until:
                return False
            else:
                # Desbloquear se o tempo expirou
                self.is_locked = False
                self.locked_until = None
                self.failed_attempts = 0
                self.save()
        
        if not self.secret_key or not self.is_enabled:
            return False
        
        import pyotp
        totp = pyotp.TOTP(self.secret_key)
        
        # Verificar código com janela de tolerância de ±1 período (30s)
        is_valid = totp.verify(token, valid_window=1)
        
        if is_valid:
            # Reset contador de tentativas falhadas
            self.failed_attempts = 0
            self.last_used = timezone.now()
            self.save(update_fields=['failed_attempts', 'last_used'])
        else:
            # Incrementar tentativas falhadas
            self.failed_attempts += 1
            
            # Bloquear após 5 tentativas falhadas
            if self.failed_attempts >= 5:
                self.is_locked = True
                self.locked_until = timezone.now() + timezone.timedelta(minutes=15)
            
            self.save(update_fields=['failed_attempts', 'is_locked', 'locked_until'])
        
        return is_valid

    def verify_token_setup(self, token):
        """
        Verifica se o código TOTP fornecido é válido durante a configuração inicial.
        Este método não verifica se o MFA está habilitado, permitindo validação
        durante o processo de setup.
        
        Args:
            token (str): Código de 6 dígitos fornecido pelo usuário
            
        Returns:
            bool: True se o código é válido, False caso contrário
        """
        from django.utils import timezone
        
        # Verificar se está bloqueado
        if self.is_locked:
            if self.locked_until and timezone.now() < self.locked_until:
                return False
            else:
                # Desbloquear se o tempo expirou
                self.is_locked = False
                self.locked_until = None
                self.failed_attempts = 0
                self.save()
        
        # Durante o setup, só verificamos se tem secret_key
        if not self.secret_key:
            return False
        
        import pyotp
        totp = pyotp.TOTP(self.secret_key)
        
        # Verificar código com janela de tolerância de ±1 período (30s)
        is_valid = totp.verify(token, valid_window=1)
        
        if is_valid:
            # Reset contador de tentativas falhadas
            self.failed_attempts = 0
            self.save(update_fields=['failed_attempts'])
        else:
            # Incrementar tentativas falhadas
            self.failed_attempts += 1
            
            # Bloquear após 5 tentativas falhadas
            if self.failed_attempts >= 5:
                self.is_locked = True
                self.locked_until = timezone.now() + timezone.timedelta(minutes=15)
            
            self.save(update_fields=['failed_attempts', 'is_locked', 'locked_until'])
        
        return is_valid

    def verify_backup_code(self, code):
        """
        Verifica e consome um código de backup
        
        Args:
            code (str): Código de backup fornecido
            
        Returns:
            bool: True se o código é válido, False caso contrário
        """
        if not self.backup_codes:
            return False
        
        import json
        from django.utils import timezone
        
        try:
            codes = json.loads(self.backup_codes)
            
            if code in codes:
                # Remove o código usado
                codes.remove(code)
                self.backup_codes = json.dumps(codes)
                self.last_used = timezone.now()
                self.failed_attempts = 0  # Reset tentativas falhadas
                self.save(update_fields=['backup_codes', 'last_used', 'failed_attempts'])
                return True
                
        except (json.JSONDecodeError, ValueError):
            pass
        
        return False

    def generate_backup_codes(self, count=10):
        """
        Gera códigos de backup para recuperação
        
        Args:
            count (int): Número de códigos a gerar
            
        Returns:
            list: Lista com os códigos de backup
        """
        import json
        import secrets
        import string
        
        codes = []
        for _ in range(count):
            # Gerar código de 8 dígitos
            code = ''.join(secrets.choice(string.digits) for _ in range(8))
            codes.append(code)
        
        self.backup_codes = json.dumps(codes)
        self.save(update_fields=['backup_codes'])
        
        return codes

    def disable_mfa(self):
        """
        Desativa o MFA e limpa os dados sensíveis
        """
        self.is_enabled = False
        self.secret_key = None
        self.backup_codes = None
        self.failed_attempts = 0
        self.is_locked = False
        self.locked_until = None
        self.save()

    def get_remaining_backup_codes_count(self):
        """
        Retorna o número de códigos de backup restantes
        
        Returns:
            int: Número de códigos restantes
        """
        if not self.backup_codes:
            return 0
        
        try:
            import json
            codes = json.loads(self.backup_codes)
            return len(codes)
        except (json.JSONDecodeError, ValueError):
            return 0

class DocumentoParceiro(models.Model):
    """
    Modelo para representar um documento gerado através do link do parceiro.
    
    Cada documento tem um ciclo de vida: criado -> lido -> assinado (opcional)
    """
    
    TIPO_DOCUMENTO_CHOICES = (
        ('proposta', 'Proposta Comercial'),
        ('termo', 'Termo de Adesão'),
        ('contrato', 'Contrato'),
        ('simulacao', 'Simulação de Economia'),
        ('cadastro', 'Cadastro de Cliente'),
        ('outro', 'Outro'),
    )
    
    # Identificação única do documento
    uuid = models.UUIDField(
        default=uuid.uuid4,
        unique=True, 
        editable=False,
        db_index=True,
        help_text="Identificador único do documento"
    )
    
    # Relacionamentos
    parceiro = models.ForeignKey(
        Parceiro,
        on_delete=models.CASCADE,
        db_index=True,
        help_text="Parceiro que gerou o documento"
    )
    
    # Informações do documento
    tipo_documento = models.CharField(
        max_length=20,
        choices=TIPO_DOCUMENTO_CHOICES,
        default='termo',
        db_index=True,
        help_text="Tipo do documento gerado"
    )
    
    titulo = models.CharField(
        max_length=255,
        help_text="Título ou descrição do documento"
    )
    
    # Informações do lead/cliente
    nome_cliente = models.CharField(
        max_length=255,
        help_text="Nome do cliente/lead que acessou o documento"
    )
    
    email_cliente = models.EmailField(
        blank=True,
        null=True,
        help_text="Email do cliente/lead"
    )
    
    telefone_cliente = models.CharField(
        max_length=20,
        blank=True,
        null=True,
        help_text="Telefone do cliente/lead"
    )
    
    # Timestamps do ciclo de vida
    data_criacao = models.DateTimeField(
        auto_now_add=True,
        db_index=True,
        help_text="Data e hora de criação do documento"
    )
    
    data_primeira_leitura = models.DateTimeField(
        null=True,
        blank=True,
        db_index=True,
        help_text="Data e hora da primeira visualização"
    )
    
    data_ultima_leitura = models.DateTimeField(
        null=True,
        blank=True,
        help_text="Data e hora da última visualização"
    )
    
    data_assinatura = models.DateTimeField(
        null=True,
        blank=True,
        db_index=True,
        help_text="Data e hora da assinatura"
    )
    
    # Métricas de engajamento
    total_visualizacoes = models.PositiveIntegerField(
        default=0,
        help_text="Número total de visualizações do documento"
    )
    
    total_leitura = models.DurationField(
        null=True,
        blank=True,
        help_text="quantidade de leituras do documento"
    )
    
    # Status e controle
    status = models.CharField(
        max_length=20,
        choices=(
            ('criado', 'Criado'),
            ('lido', 'Lido'),
            ('assinado', 'Assinado'),
        ),
        default='criado',
        db_index=True,
        help_text="Status atual do documento"
    )
    
    link_externo = models.URLField(
        blank=True,
        null=True,
        help_text="Link externo para o documento"
    )
    
    observacoes = models.TextField(
        blank=True,
        null=True,
        help_text="Observações adicionais sobre o documento"
    )

    zapsign_token = models.CharField(
        max_length=100,
        unique=True,
        null=True,
        blank=True,
        db_index=True,
        help_text="Token único do documento no ZapSign"
    )
    
    # Campos para criação automática de unidade consumidora
    unidade_criada = models.BooleanField(
        default=False,
        help_text="Indica se a unidade consumidora já foi criada"
    )
    
    unidade_consumidora = models.ForeignKey(
        'UnidadeConsumidora',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        help_text="Unidade consumidora criada automaticamente"
    )
    
    # Campos adicionais do documento para criação da UC
    distribuidora_id = models.IntegerField(
        default=1,
        null=True,
        blank=True,
        help_text="ID da distribuidora para criação da UC"
    )
    
    cliente_id = models.IntegerField(
        null=True,
        blank=True,
        help_text="ID do cliente para criação da UC"
    )
    
    uc_numero = models.CharField(
        max_length=150,
        blank=True,
        null=True,
        help_text="Número da UC para criação automática"
    )
    
    endereco_completo = models.TextField(
        blank=True,
        null=True,
        help_text="Endereço completo do cliente"
    )
    
    cpf_cliente = models.CharField(
        max_length=14,
        blank=True,
        null=True,
        help_text="CPF do cliente no formato 000.000.000-00"
    )
    
    cnpj_cliente = models.CharField(
        max_length=18,
        blank=True,
        null=True,
        help_text="CNPJ do cliente no formato 00.000.000/0000-00"
    )
    
    pix_cliente = models.CharField(
        max_length=255,
        blank=True,
        null=True,
        help_text="Chave PIX do cliente"
    )
    
    conta_bancaria_cliente = models.TextField(
        blank=True,
        null=True,
        help_text="Dados bancários do cliente"
    )

    class Meta:
        indexes = [
            models.Index(fields=['parceiro', 'status']),
            models.Index(fields=['data_criacao']),
            models.Index(fields=['data_primeira_leitura']),
            models.Index(fields=['data_assinatura']),
            models.Index(fields=['tipo_documento', 'status']),
            models.Index(fields=['parceiro', 'data_criacao']),
        ]
        verbose_name = 'Documento do Parceiro'
        verbose_name_plural = 'Documentos dos Parceiros'
        ordering = ['-data_criacao']

    def __str__(self):
        return f"{self.titulo} - {self.parceiro.user.get_full_name()} ({self.status})"

    @property
    def foi_lido(self):
        """Verifica se o documento foi lido pelo menos uma vez."""
        return self.data_primeira_leitura is not None

    @property
    def foi_assinado(self):
        """Verifica se o documento foi assinado."""
        return self.data_assinatura is not None

    @property
    def tempo_para_primeira_leitura(self):
        """Calcula o tempo entre criação e primeira leitura."""
        if self.data_primeira_leitura:
            return self.data_primeira_leitura - self.data_criacao
        return None

    @property
    def tempo_para_assinatura(self):
        """Calcula o tempo entre criação e assinatura."""
        if self.data_assinatura:
            return self.data_assinatura - self.data_criacao
        return None

    def marcar_como_lido(self):
        """Marca o documento como lido e atualiza métricas."""
        from django.utils import timezone
        
        agora = timezone.now()
        primeira_leitura = not self.data_primeira_leitura
        
        if not self.data_primeira_leitura:
            self.data_primeira_leitura = agora
            
        self.data_ultima_leitura = agora
        self.total_visualizacoes += 1
        self.status = 'lido'
        
        self.save()
        
        # Registrar evento no histórico
        if primeira_leitura:
            HistoricoDocumentoParceiro.registrar_evento(
                documento=self,
                tipo_evento='lido',
                descricao=f"Confirmação de leitura de {self.nome_cliente}"
            )
        
        # Registrar visualização
        HistoricoDocumentoParceiro.registrar_evento(
            documento=self,
            tipo_evento='visualizado',
            descricao=f"Documento visualizado por {self.nome_cliente}",
            total_visualizacoes=self.total_visualizacoes
        )

    def marcar_como_assinado(self, observacao=None):
        """Marca o documento como assinado."""
        from django.utils import timezone
        
        self.data_assinatura = timezone.now()
        self.status = 'assinado'
        
        if observacao:
            self.observacoes = f"{self.observacoes or ''}\n{observacao}".strip()
            
        self.save()
        
        # Registrar evento no histórico
        HistoricoDocumentoParceiro.registrar_evento(
            documento=self,
            tipo_evento='assinado',
            descricao=f"Documento assinado por {self.nome_cliente}",
            dados_extras={'observacao': observacao} if observacao else None
        )
        
        # Registrar conclusão se aplicável
        HistoricoDocumentoParceiro.registrar_evento(
            documento=self,
            tipo_evento='concluido',
            descricao="Todos os signatários assinaram o documento"
        )

    def save(self, *args, **kwargs):
        """Override do save para registrar criação no histórico."""
        is_new = self.pk is None
        super().save(*args, **kwargs)
        
        # Registrar criação no histórico apenas para novos documentos
        if is_new:
            HistoricoDocumentoParceiro.registrar_evento(
                documento=self,
                tipo_evento='criado',
                usuario_email=getattr(self.parceiro.user, 'email', None),
                usuario_nome=self.parceiro.user.get_full_name(),
                usuario_primeiro_nome=getattr(self.parceiro.user, 'first_name', None),
                usuario_ultimo_nome=getattr(self.parceiro.user, 'last_name', None),
                descricao=f"Documento criado via sistema"
            )

    @property
    def historico_resumo(self):
        """
        Propriedade que retorna um resumo do histórico do documento.
        
        Returns:
            dict: Resumo das estatísticas do histórico
        """
        return HistoricoDocumentoParceiro.obter_estatisticas_documento(self)

    def obter_historico_detalhado(self):
        """
        Obtém o histórico detalhado do documento.
        
        Returns:
            QuerySet: Eventos do histórico ordenados por data
        """
        return HistoricoDocumentoParceiro.obter_historico_documento(self)

    def registrar_codigo_enviado(self, metodo='Email', email_destino=None):
        """
        Registra o envio de código de validação.
        
        Args:
            metodo: Método de envio (Email, SMS, etc.)
            email_destino: Email de destino (opcional)
        """
        HistoricoDocumentoParceiro.registrar_evento(
            documento=self,
            tipo_evento='codigo_enviado',
            descricao=f"Envio do código por meio de {metodo} para {email_destino or self.email_cliente}",
            metodo_envio=metodo,
            email_destino=email_destino or self.email_cliente
        )

    def registrar_aceitacao_dados(self, ip_address=None, user_agent=None):
        """
        Registra a aceitação do processamento de dados pessoais.
        
        Args:
            ip_address: IP do usuário (opcional)
            user_agent: User agent (opcional)
        """
        HistoricoDocumentoParceiro.registrar_evento(
            documento=self,
            tipo_evento='dados_aceitos',
            descricao=f"{self.nome_cliente} concordou com o processamento de dados pessoais de acordo com a Política de Privacidade",
            ip_address=ip_address,
            user_agent=user_agent
        )

    def marcar_como_removido(self, usuario_email=None, usuario_nome=None):
        """
        Marca o documento como removido e registra no histórico.
        
        Args:
            usuario_email: Email do usuário que removeu
            usuario_nome: Nome do usuário que removeu
        """
        HistoricoDocumentoParceiro.registrar_evento(
            documento=self,
            tipo_evento='removido',
            usuario_email=usuario_email,
            usuario_nome=usuario_nome,
            descricao="Documento removido do sistema"
        )

    def criar_unidade_consumidora_automatica(self, webhook_data=None):
        """
        Cria automaticamente unidades consumidoras baseadas nos dados do documento.
        Extrai UCs do array 'answers' do webhook do ZapSign (UC1, UC2, UC3, etc).
        Utiliza a distribuidora e cliente vinculados ao parceiro.
        
        Args:
            webhook_data: Dados do webhook do ZapSign contendo as UCs
        
        Returns:
            list: Lista de unidades criadas
        """
        import logging
        logger = logging.getLogger(__name__)
        
        unidades_criadas = []
        
        try:
            # Verificar se já foi criada
            if self.unidade_criada:
                if self.unidade_consumidora:
                    return [self.unidade_consumidora]
                return []
            
            # Verificar se tem dados suficientes (apenas parceiro é obrigatório)
            if not self.parceiro:
                logger.warning(f"Documento {self.uuid}: parceiro não informado para criar UC")
                return []
            
            # Usar cliente e distribuidora do parceiro
            cliente = self.parceiro.cliente
            distribuidora = self.parceiro.distribuidora
            
            # Validar se parceiro tem cliente e distribuidora
            if not cliente:
                logger.warning(f"Documento {self.uuid}: parceiro {self.parceiro.user.first_name} não tem cliente vinculado")
                return []
                
            if not distribuidora:
                logger.warning(f"Documento {self.uuid}: parceiro {self.parceiro.user.first_name} não tem distribuidora vinculada")
                return []
            
            # Extrair UCs do webhook_data se disponível
            ucs_para_criar = []
            
            if webhook_data and 'answers' in webhook_data:
                logger.info(f"Documento {self.uuid}: answers recebidos: {webhook_data.get('answers')}")
                for answer in webhook_data['answers']:
                    variable = answer.get('variable', '').strip().upper()
                    value = answer.get('value', '').strip()
                    if variable.startswith('UC') and value:
                        ucs_para_criar.append({
                            'numero': value,
                            'variable': variable
                        })
                        logger.info(f"Documento {self.uuid}: encontrada UC {variable} = {value}")
            
            # Se não encontrou UCs no webhook, usar uc_numero do documento ou gerar uma
            if not ucs_para_criar:
                uc_numero = self.uc_numero
                if not uc_numero:
                    uc_numero = f"UC{self.id:06d}"
                    logger.info(f"Documento {self.uuid}: gerando uc_numero automaticamente: {uc_numero}")
                
                ucs_para_criar.append({
                    'numero': uc_numero,
                    'variable': 'UC_AUTO'
                })
            
            logger.info(f"Documento {self.uuid}: criando {len(ucs_para_criar)} UCs com cliente {cliente.user.first_name} e distribuidora {distribuidora.nome}")
            
            # Criar cada UC encontrada
            for i, uc_data in enumerate(ucs_para_criar):
                uc_numero = uc_data['numero']
                variable_name = uc_data['variable']
                
                try:
                    # Verificar se UC já existe
                    if Users.objects.filter(username=uc_numero, tipos='CO').exists():
                        logger.warning(f"UC {uc_numero} já existe no sistema, pulando")
                        continue
                    
                    # Gerar senha segura
                    from .api import gerar_senha_segura
                    senha = gerar_senha_segura()
                    
                    # Criar usuário para a UC
                    nome_uc = f"{self.nome_cliente} - UC {uc_numero}" if self.nome_cliente else f"UC {uc_numero}"
                    email_uc = self.email_cliente if i == 0 and self.email_cliente else f"uc{uc_numero.lower().replace(' ', '')}@temp.com"
                    
                    user_uc = Users.objects.create(
                        username=uc_numero,  # O número da UC vai no username
                        first_name=nome_uc,
                        email=email_uc,
                        tipos='CO',  # Unidade Consumidora
                        password=make_password(senha),
                        is_active=True
                    )
                    
                    # Criar a unidade consumidora
                    unidade = UnidadeConsumidora.objects.create(
                        user=user_uc,
                        cliente=cliente,
                        distribuidora=distribuidora,
                        parceiro=self.parceiro,
                        consumo_medio=0,
                        concorrente=False,
                        cpf=self.cpf_cliente or "",
                        cnpj=self.cnpj_cliente or "",
                        pix=self.pix_cliente or "",
                        conta_bancaria=self.conta_bancaria_cliente or "",
                        percentual_desconto=self.percentual_desconto or 15
                    )
                    
                    unidades_criadas.append(unidade)
                    
                    # Registrar no histórico
                    HistoricoDocumentoParceiro.registrar_evento(
                        documento=self,
                        tipo_evento='outro',
                        usuario_email=self.parceiro.user.email,
                        usuario_nome=self.parceiro.user.get_full_name(),
                        usuario_primeiro_nome=self.parceiro.user.first_name,
                        usuario_ultimo_nome=self.parceiro.user.last_name,
                        descricao=f"UC criada automaticamente: {uc_numero} | Variable: {variable_name}, Cliente: {cliente.user.first_name}, Distribuidora: {distribuidora.nome}"
                    )
                    
                    # Enviar email apenas para a primeira UC ou se tiver email específico
                    if (i == 0 and self.email_cliente and '@' in self.email_cliente):
                        try:
                            self._enviar_email_credenciais_uc(user_uc, senha, cliente, distribuidora)
                            logger.info(f"Email de credenciais enviado para {self.email_cliente} (UC {uc_numero})")
                        except Exception as e:
                            logger.error(f"Erro ao enviar email de credenciais para UC {uc_numero}: {str(e)}")
                    
                    logger.info(f"UC {uc_numero} criada com sucesso (variável {variable_name})")
                    
                except Exception as e:
                    logger.error(f"Erro ao criar UC {uc_numero}: {str(e)}")
                    continue
            
            # Atualizar documento após criar todas as UCs
            if unidades_criadas:
                # Salvar a primeira UC como referência principal
                self.unidade_consumidora = unidades_criadas[0]
                self.unidade_criada = True
                # Salvar todos os números de UC criados
                numeros_ucs = [uc.user.username for uc in unidades_criadas]
                self.uc_numero = ', '.join(numeros_ucs)
                self.save(update_fields=['unidade_consumidora', 'unidade_criada', 'uc_numero'])
                
                logger.info(f"Documento {self.uuid}: {len(unidades_criadas)} UCs criadas com sucesso: {', '.join(numeros_ucs)}")
            else:
                logger.warning(f"Documento {self.uuid}: nenhuma UC foi criada")
            
            return unidades_criadas
            
        except Exception as e:
            logger.error(f"Erro ao criar UCs para documento {self.uuid}: {str(e)}")
            return []
    
    def _enviar_email_credenciais_uc(self, user, senha, cliente, distribuidora):
        """
        Envia email com as credenciais da UC criada.
        
        Args:
            user: Usuário da UC criada
            senha: Senha gerada para a UC
            cliente: Cliente associado
            distribuidora: Distribuidora associada
        """
        from django.core.mail import EmailMultiAlternatives
        from django.template.loader import render_to_string
        from django.conf import settings
        from datetime import datetime
        
        subject = "🎉 Credenciais de Acesso - Unidade Consumidora Energee"
        from_email = settings.DEFAULT_FROM_EMAIL
        to_email = [self.email_cliente]
        
        # Incluir o ano atual para o rodapé do email
        current_year = datetime.now().year
        
        # Preparar contexto do template
        context = {
            "nome_cliente": self.nome_cliente,
            "uc_numero": self.uc_numero,
            "usuario": user.username,
            "senha": senha,
            "email": user.email,
            "cliente_nome": cliente.user.first_name,
            "distribuidora_nome": distribuidora.nome,
            "parceiro_nome": self.parceiro.user.first_name,
            "current_year": current_year,
        }
        
        # Renderizar o template HTML específico para UC
        try:
            html_content = render_to_string("emails/uc_credentials_email.html", context)
        except Exception as template_error:
            # Fallback para o template genérico se houver erro
            html_content = render_to_string("emails/new_user_password_email.html", {
                "admin_name": self.nome_cliente,
                "user_name": f"UC {self.uc_numero}",
                "user_email": user.email,
                "password": senha,
                "current_year": current_year,
                "additional_info": f"Cliente: {cliente.user.first_name} | Distribuidora: {distribuidora.nome}"
            })
        
        # Configurar o email
        email = EmailMultiAlternatives(subject, html_content, from_email, to_email)
        email.attach_alternative(html_content, "text/html")
        email.send()

class HistoricoDocumentoParceiro(models.Model):
    """
    Modelo para registrar o histórico completo de eventos de um documento.
    
    Cada evento no ciclo de vida do documento é registrado aqui,
    permitindo análise detalhada do comportamento e engajamento.
    """
    
    TIPO_EVENTO_CHOICES = (
        ('criado', 'Documento criado'),
        ('visualizado', 'Documento visualizado'),
        ('lido', 'Confirmação de leitura'),
        ('codigo_enviado', 'Código de validação enviado'),
        ('dados_aceitos', 'Aceitação do processamento de dados pessoais'),
        ('assinado', 'Documento assinado'),
        ('concluido', 'Documento concluído'),
        ('removido', 'Documento removido'),
        ('erro', 'Erro no processamento'),
        ('outro', 'Outro evento'),
    )
    
    # Relacionamento com o documento
    documento = models.ForeignKey(
        DocumentoParceiro,
        on_delete=models.CASCADE,
        related_name='historico',
        db_index=True,
        help_text="Documento relacionado ao evento"
    )
    
    # Informações do evento
    tipo_evento = models.CharField(
        max_length=20,
        choices=TIPO_EVENTO_CHOICES,
        db_index=True,
        help_text="Tipo do evento registrado"
    )
    
    data_evento = models.DateTimeField(
        auto_now_add=True,
        db_index=True,
        help_text="Data e hora do evento"
    )
    
    # Informações do usuário que executou a ação
    usuario_email = models.EmailField(
        blank=True,
        null=True,
        help_text="Email do usuário que executou a ação"
    )
    
    usuario_nome = models.CharField(
        max_length=255,
        blank=True,
        null=True,
        help_text="Nome completo do usuário"
    )
    
    usuario_primeiro_nome = models.CharField(
        max_length=150,
        blank=True,
        null=True,
        help_text="Primeiro nome do usuário"
    )
    
    usuario_ultimo_nome = models.CharField(
        max_length=150,
        blank=True,
        null=True,
        help_text="Último nome do usuário"
    )
    
    # Detalhes específicos do evento
    descricao = models.TextField(
        blank=True,
        null=True,
        help_text="Descrição detalhada do evento"
    )
    
    # Campos específicos para diferentes tipos de eventos
    total_visualizacoes = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text="Total de visualizações (para evento 'visualizado')"
    )
    
    metodo_envio = models.CharField(
        max_length=50,
        blank=True,
        null=True,
        help_text="Método de envio (Email, SMS, etc.) para códigos de validação"
    )
    
    email_destino = models.EmailField(
        blank=True,
        null=True,
        help_text="Email de destino para envio de códigos"
    )
    
    # Informações técnicas
    ip_address = models.GenericIPAddressField(
        blank=True,
        null=True,
        help_text="IP de onde a ação foi executada"
    )
    
    user_agent = models.TextField(
        blank=True,
        null=True,
        help_text="User agent do navegador"
    )
    
    # Dados adicionais em formato JSON
    dados_extras = models.JSONField(
        blank=True,
        null=True,
        help_text="Dados adicionais do evento em formato JSON"
    )

    class Meta:
        indexes = [
            models.Index(fields=['documento', 'tipo_evento']),
            models.Index(fields=['documento', 'data_evento']),
            models.Index(fields=['tipo_evento', 'data_evento']),
            models.Index(fields=['usuario_email']),
            models.Index(fields=['data_evento']),
        ]
        verbose_name = 'Histórico do Documento'
        verbose_name_plural = 'Históricos dos Documentos'
        ordering = ['-data_evento']

    def __str__(self):
        return f"{self.get_tipo_evento_display()} - {self.documento.titulo} ({self.data_evento.strftime('%d/%m/%Y %H:%M')})"

    @classmethod
    def registrar_evento(cls, documento, tipo_evento, usuario_email=None, usuario_nome=None,
                        usuario_primeiro_nome=None, usuario_ultimo_nome=None, descricao=None,
                        total_visualizacoes=None, metodo_envio=None, email_destino=None,
                        ip_address=None, user_agent=None, dados_extras=None):
        """
        Registra um novo evento no histórico do documento.
        
        Args:
            documento: Instância do DocumentoParceiro
            tipo_evento: Tipo do evento (deve ser uma das opções válidas)
            usuario_email: Email do usuário (opcional)
            usuario_nome: Nome completo do usuário (opcional)
            usuario_primeiro_nome: Primeiro nome do usuário (opcional)
            usuario_ultimo_nome: Último nome do usuário (opcional)
            descricao: Descrição do evento (opcional)
            total_visualizacoes: Total de visualizações (opcional)
            metodo_envio: Método de envio para códigos (opcional)
            email_destino: Email de destino (opcional)
            ip_address: IP do usuário (opcional)
            user_agent: User agent (opcional)
            dados_extras: Dados extras em formato dict (opcional)
        
        Returns:
            HistoricoDocumentoParceiro: Instância do evento criado
        """
        return cls.objects.create(
            documento=documento,
            tipo_evento=tipo_evento,
            usuario_email=usuario_email,
            usuario_nome=usuario_nome,
            usuario_primeiro_nome=usuario_primeiro_nome,
            usuario_ultimo_nome=usuario_ultimo_nome,
            descricao=descricao,
            total_visualizacoes=total_visualizacoes,
            metodo_envio=metodo_envio,
            email_destino=email_destino,
            ip_address=ip_address,
            user_agent=user_agent,
            dados_extras=dados_extras
        )

    @classmethod
    def obter_historico_documento(cls, documento):
        """
        Obtém o histórico completo de um documento ordenado por data.
        
        Args:
            documento: Instância do DocumentoParceiro
            
        Returns:
            QuerySet: Eventos ordenados por data (mais recente primeiro)
        """
        return cls.objects.filter(documento=documento).order_by('-data_evento')

    @classmethod
    def obter_estatisticas_documento(cls, documento):
        """
        Obtém estatísticas resumidas do histórico de um documento.
        
        Args:
            documento: Instância do DocumentoParceiro
            
        Returns:
            dict: Estatísticas do documento
        """
        from django.db.models import Count
        
        eventos = cls.objects.filter(documento=documento)
        
        stats = eventos.values('tipo_evento').annotate(
            total=Count('id')
        ).order_by('tipo_evento')
        
        # Eventos específicos
        primeiro_evento = eventos.order_by('data_evento').first()
        ultimo_evento = eventos.order_by('-data_evento').first()
        
        # Total de visualizações (soma de todos os eventos de visualização)
        total_views = eventos.filter(
            tipo_evento='visualizado'
        ).aggregate(
            total=models.Sum('total_visualizacoes')
        )['total'] or 0
        
        return {
            'total_eventos': eventos.count(),
            'eventos_por_tipo': list(stats),
            'primeiro_evento': {
                'tipo': primeiro_evento.tipo_evento if primeiro_evento else None,
                'data': primeiro_evento.data_evento.isoformat() if primeiro_evento else None
            },
            'ultimo_evento': {
                'tipo': ultimo_evento.tipo_evento if ultimo_evento else None,
                'data': ultimo_evento.data_evento.isoformat() if ultimo_evento else None
            },
            'total_visualizacoes': total_views,
            'foi_assinado': eventos.filter(tipo_evento='assinado').exists(),
            'foi_concluido': eventos.filter(tipo_evento='concluido').exists()
        }

    def get_usuario_display(self):
        """
        Retorna uma representação amigável do usuário.
        
        Returns:
            str: Nome do usuário ou email se nome não disponível
        """
        if self.usuario_nome:
            return self.usuario_nome
        elif self.usuario_primeiro_nome or self.usuario_ultimo_nome:
            return f"{self.usuario_primeiro_nome or ''} {self.usuario_ultimo_nome or ''}".strip()
        elif self.usuario_email:
            return self.usuario_email
        else:
            return "Usuário não identificado"

    def get_descricao_completa(self):
        """
        Retorna uma descrição completa do evento.
        
        Returns:
            str: Descrição formatada do evento
        """
        base = f"{self.get_tipo_evento_display()}"
        
        if self.usuario_nome or self.usuario_email:
            base += f" | Usuário: {self.get_usuario_display()}"
        
        if self.descricao:
            base += f" | {self.descricao}"
            
        return base
