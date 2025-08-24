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
        blank=True,
        help_text="Configurações específicas da organização em formato JSON"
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
        ]
        verbose_name = "Organização"
        verbose_name_plural = "Organizações"

    def __str__(self):
        return self.nome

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


class Users(AbstractUser):
    """
    Modelo de usuário customizado que estende AbstractUser.
    
    Este é o modelo base para todos os tipos de usuários no sistema.
    """
    
    username = models.CharField('uc', unique=True, max_length=150, db_index=True)
    choices_tipos = (
        ('AD', 'Administrador'), 
        ('GE', 'Gerador'),
        ('CL', 'Cliente'), 
        ('CO', 'Unidade Consumidora'),
        ('PA', 'Parceiro'),
        ('API', 'api')
    )
    tipos = models.CharField(
        max_length=3, 
        choices=choices_tipos, 
        db_index=True,
        help_text="Tipo do usuário no sistema"
    )
    telefone = models.CharField(
        max_length=15, 
        blank=True, 
        null=True,
        help_text="Telefone de contato"
    )
    endereco = models.CharField(
        max_length=255, 
        blank=True, 
        null=True,
        help_text="Endereço completo"
    )
    distribuidoras = models.ManyToManyField(
        Distribuidora,
        blank=True,
        help_text="Distribuidoras associadas ao usuário"
    )
    last_password_reset_token = models.CharField(
        max_length=255, 
        blank=True, 
        null=True,
        help_text="Token para reset de senha"
    )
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
        verbose_name = "Usuário"
        verbose_name_plural = "Usuários"
    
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


class UserSession(models.Model):
    """
    Modelo para rastrear sessões ativas dos usuários.
    """
    
    user = models.ForeignKey(
        Users, 
        on_delete=models.CASCADE,
        db_index=True,
        help_text="Usuário da sessão"
    )
    session_key = models.CharField(
        max_length=40,
        unique=True,
        db_index=True,
        help_text="Chave única da sessão"
    )
    ip_address = models.GenericIPAddressField(
        help_text="Endereço IP da sessão"
    )
    user_agent = models.TextField(
        help_text="User agent do navegador"
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        help_text="Data de criação da sessão"
    )
    last_activity = models.DateTimeField(
        auto_now=True,
        help_text="Data da última atividade"
    )
    is_active = models.BooleanField(
        default=True,
        db_index=True,
        help_text="Indica se a sessão está ativa"
    )

    class Meta:
        indexes = [
            models.Index(fields=['user']),
            models.Index(fields=['session_key']),
            models.Index(fields=['is_active']),
            models.Index(fields=['created_at']),
            models.Index(fields=['last_activity']),
        ]
        verbose_name = "Sessão do Usuário"
        verbose_name_plural = "Sessões dos Usuários"

    def __str__(self):
        return f"{self.user.username} - {self.ip_address} - {self.created_at}"


class MFAConfig(models.Model):
    """
    Modelo para configuração de autenticação de dois fatores (MFA).
    """
    
    user = models.OneToOneField(
        Users,
        on_delete=models.CASCADE,
        primary_key=True,
        help_text="Usuário da configuração MFA"
    )
    is_enabled = models.BooleanField(
        default=False,
        help_text="Indica se MFA está habilitado"
    )
    secret_key = models.CharField(
        max_length=32,
        help_text="Chave secreta para TOTP"
    )
    backup_codes = models.JSONField(
        default=list,
        help_text="Códigos de backup em formato JSON"
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        help_text="Data de criação da configuração"
    )
    last_used = models.DateTimeField(
        null=True,
        blank=True,
        help_text="Data do último uso do MFA"
    )

    class Meta:
        verbose_name = "Configuração MFA"
        verbose_name_plural = "Configurações MFA"

    def __str__(self):
        status = "Habilitado" if self.is_enabled else "Desabilitado"
        return f"MFA {self.user.username} - {status}"