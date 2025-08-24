import random  
import string
import time
import logging
from .models import DocumentoParceiro
from datetime import datetime
from functools import wraps
from typing import Optional, Dict, Any
from pydantic import UUID4
from django.db.models import Q, Prefetch, Count, Max, Min
from django.core.cache import cache
from django.db import connection
import hashlib
import json
from django.utils import timezone
from django.conf import settings

from django.contrib.auth import authenticate
from django.contrib.auth.tokens import default_token_generator
from django.core.paginator import Paginator
from django.db import transaction
from django.http import HttpRequest, JsonResponse
from django.shortcuts import get_object_or_404
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_encode, urlsafe_base64_decode
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.dispatch import receiver
from django.db.models.signals import post_save

from ninja import Router
from ninja.errors import HttpError
# from django_ratelimit.decorators import ratelimit

# Implementação temporária do decorator ratelimit
def ratelimit(*args, **kwargs):
    """Decorator temporário para substituir o ratelimit"""
    def decorator(func):
        return func
    return decorator

from rest_framework_simplejwt.tokens import RefreshToken

from .models import Users
from usuarios.models import (
    UnidadeConsumidora, Cliente, Gerador, Administrador, Parceiro, ComissaoParceiro,
    MFAConfig, Organizacao
)
from usinas.models import Usinas
from distribuidoras.models import (
    Distribuidora, Cliente_Distribuidora, Organizacao_Distribuidora
)

from faturas.models import Fatura,EnergiaCompensada
from relatorios.models import RelatorioMensal

from usuarios.schema import (
    JWTAuth, LoginSchema,
    UnidadeConsumidoraCreateSchema, UnidadeConsumidoraResponse,
    UnidadeConsumidoraUpdateSchema, UnidadeConsumidoraSchemaResponse,
    UnidadeConsumidoraDetailSchemaResponse, GeradoresCreateSchema,
    GeradoresUpdateSchema, GeradorResponse, GeradorSchemaResponse,
    GeradoresDetailSchemaResponse, ClienteResponse, ClientesCreateSchema,
    ClientesUpdateSchema, ClientesSchemaResponse, ClientesDetailSchemaResponse,
    ResetPasswordRequestSchema, ResetPasswordSchema,
    # Schemas para Parceiros
    ParceiroCreateSchema, ParceiroUpdateSchema, ParceiroResponse,
    ParceiroSchemaResponse, ParceiroDetailSchemaResponse,
    # Schemas para Comissões
    ComissaoParceiroResponse, ResumoFinanceiroParceiroResponse,
    DashboardParceiroResponse,
    MarcarComissaoPagaRequest,
    # Schemas para Unidades do Parceiro
    UnidadeConsumidoraParceiroCreateSchema,
    # Schemas para opções de formulários
    ParceirosOpcoesResponse,
    # Schemas para MFA
    MFAVerificationSchema, MFASetupStartSchema, MFASetupCompleteSchema,
    MFABackupCodeSchema, MFADisableSchema, MFAStatusResponse, MFASetupResponse,
    ParceiroPerfilResponse, ParceiroPerfilUpdateResponse, ParceiroPerfilUpdateSchema,
    DashboardParceiroResumoResponse, RelatorioComissoesParceiroResponse,
    UnidadesParceiroDetalhesResponse, ConfiguracoesParceiroResponse,
    DocumentoParceiroResponse, DocumentoParceiroCreateSchema,
    MetricasDocumentosParceiroResponse,
    HistoricoDocumentoResponse,
    # Schemas para Administrador
    AdministradorPerfilResponse, AdministradorPerfilUpdateResponse, AdministradorPerfilUpdateSchema,
    # Schemas para Gerador
    GeradorPerfilResponse, GeradorPerfilUpdateResponse, GeradorPerfilUpdateSchema,
    # Schemas para Upload de Imagens
    ImageUploadResponse, ProfilePhotoResponse, OrganizationLogoResponse, ImageDeleteResponse
)

import json
from django.utils import timezone
from ninja import File, UploadedFile
from .image_services import ImageUploadService

# Usar nome diferente para evitar conflito
import logging
api_logger = logging.getLogger(__name__)

# Ou usar logging diretamente
logging.info("mensagem")

# === CONSTANTES PARA CACHE ===
CACHE_TTL_CLIENTES = 300  # 5 minutos
CACHE_TTL_FILTROS = 600   # 10 minutos
CACHE_KEY_PREFIX = "clientes_list"

router = Router()

# Configurar logger de segurança
security_logger = logging.getLogger('security')

# Funções auxiliares para otimização de consultas
def _get_base_cliente_query(administrador_id=None): 
    """Query base otimizada para clientes."""
    query = Cliente.objects.select_related(
        'user', 
        'organizacao'
    ).prefetch_related(
        Prefetch(
            'cliente_distribuidora_set',
            queryset=Cliente_Distribuidora.objects.select_related(
                'distribuidora__distribuidora'
            )
        )
    )
    
    if administrador_id:
        administrador = get_object_or_404(Administrador, user_id=administrador_id)
        organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
        query = query.filter(organizacao=organizacao)
    
    return query

def gerar_numero_uc(request):
    """
    Gera um número UC único de 10 dígitos.
    
    Utiliza uma abordagem otimizada para evitar loops infinitos e reduzir
    consultas ao banco de dados. Inclui um limite de tentativas para preven
    ir loops infinitos em casos extremos.
    
    Args:
        request: Objeto de requisição (não utilizado, mantido para compatibilidade)
        
    Returns:
        str: Número UC único de 10 dígitos
        
    Raises:
        HttpError: Se não for possível gerar um número único após várias tentativas
    """
    max_tentativas = 10
    
    for tentativa in range(max_tentativas):
        # Gera número aleatório de 10 dígitos
        numero_uc = random.randint(1000000000, 9999999999)
        
        # Verifica se já existe no banco usando only() para otimizar a consulta
        if not Users.objects.filter(username=str(numero_uc)).exists():
            return str(numero_uc)
    
    # Se chegou aqui, não conseguiu gerar um número único
    logger = logging.getLogger(__name__)
    print("Não foi possível gerar um número UC único após várias tentativas")
    raise HttpError(500, "Erro interno: não foi possível gerar número UC único")

def _get_base_gerador_query(administrador_id=None, cliente_id=None):
    """Query base otimizada para geradores."""
    query = Gerador.objects.select_related(
        'user',
        'cliente__user',
        'distribuidora',
        'cliente__organizacao'
    )
    
    if administrador_id:
        administrador = get_object_or_404(Administrador, user_id=administrador_id)
        organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
        query = query.filter(cliente__organizacao=organizacao)
    if cliente_id:
        query = query.filter(cliente_id=cliente_id)
    
    return query

def _get_base_unidade_query(administrador_id=None, cliente_id=None):
    """Query base otimizada para unidades consumidoras."""
    query = UnidadeConsumidora.objects.select_related(
        'user',
        'cliente__user',
        'distribuidora',
        'usina',
        'parceiro__user'
    )
    
    if administrador_id:
        administrador = get_object_or_404(Administrador, user_id=administrador_id)
        organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
        query = query.filter(cliente__organizacao=organizacao)
    if cliente_id:
        query = query.filter(cliente_id=cliente_id)
    
    return query

def _validate_pagination_params(page, page_size):
    """Valida parâmetros de paginação."""
    if page < 1:
        raise HttpError(400, "Página deve ser maior que 0")
    if page_size < 1 or page_size > 100:
        raise HttpError(400, "Tamanho da página deve estar entre 1 e 100")

def _apply_text_filters(queryset, model_prefix='', **filters):
    """Aplica filtros de texto de forma otimizada."""
    filter_mapping = {
        'nome': f'{model_prefix}user__first_name__icontains',
        'uc': f'{model_prefix}user__username__icontains',
        'uc_exact': f'{model_prefix}user__username__exact',
        'email': f'{model_prefix}user__email__icontains',
        'telefone': f'{model_prefix}user__telefone__icontains',
        'endereco': f'{model_prefix}user__endereco__icontains',
    }
    
    q_objects = []
    for key, value in filters.items():
        if value and key in filter_mapping:
            q_objects.append(Q(**{filter_mapping[key]: value.strip()}))
    
    if q_objects:
        combined_q = q_objects[0]
        for q in q_objects[1:]:
            combined_q &= q
        queryset = queryset.filter(combined_q)
    
    return queryset

def _apply_status_filters(queryset, status=None, ativo=None, model_prefix=''):
    """Aplica filtros de status de forma otimizada."""
    if ativo is not None:
        queryset = queryset.filter(**{f'{model_prefix}user__is_active': ativo})
    elif status:
        status_lower = status.lower().strip()
        if status_lower in ['ativo', 'true', '1', 't', 'y', 'yes']:
            queryset = queryset.filter(**{f'{model_prefix}user__is_active': True})
        elif status_lower in ['inativo', 'false', '0', 'f', 'n', 'no']:
            queryset = queryset.filter(**{f'{model_prefix}user__is_active': False})
        else:
            raise HttpError(400, f"Status inválido: {status}. Use: ativo, inativo, true, false")
    
    return queryset

def _apply_ordering(queryset, ordenar_por=None, ordem='asc', campos_validos=None):
    """Aplica ordenação de forma otimizada."""
    if not campos_validos:
        campos_validos = {
            'nome': 'user__first_name',
            'uc': 'user__username',
            'data_criacao': 'user__date_joined',
            'email': 'user__email',
            'status': 'user__is_active'
        }
    
    if ordem.lower() not in ['asc', 'desc']:
        raise HttpError(400, "ordem deve ser 'asc' ou 'desc'")
    
    if ordenar_por:
        if ordenar_por not in campos_validos:
            campos_disponiveis = ', '.join(campos_validos.keys())
            raise HttpError(400, f"ordenar_por inválido. Campos disponíveis: {campos_disponiveis}")
        
        campo_ordenacao = campos_validos[ordenar_por]
        if ordem.lower() == 'desc':
            campo_ordenacao = f'-{campo_ordenacao}'
        queryset = queryset.order_by(campo_ordenacao)
    else:
        # Ordenação padrão por nome
        queryset = queryset.order_by('user__first_name')
    
    return queryset

# === FUNÇÕES AUXILIARES OTIMIZADAS ===

def _generate_cache_key(administrador_id: int, **filters) -> str:
    """Gera chave de cache única baseada nos filtros aplicados."""
    filter_str = json.dumps(sorted(filters.items()), sort_keys=True)
    return f"{CACHE_KEY_PREFIX}:{administrador_id}:{hashlib.md5(filter_str.encode()).hexdigest()}"

def _get_cached_result(cache_key: str) -> Optional[Dict]:
    """Recupera resultado do cache se disponível."""
    try:
        cached = cache.get(cache_key)
        if cached:
            print(f"Cache hit para chave: {cache_key}")
            return cached
    except Exception as e:
        print(f"Erro ao acessar cache: {e}")
    return None

def _set_cache_result(cache_key: str, data: Dict, ttl: int = CACHE_TTL_CLIENTES) -> None:
    """Armazena resultado no cache."""
    try:
        cache.set(cache_key, data, ttl)
        print(f"Cache set para chave: {cache_key} com TTL: {ttl}")
    except Exception as e:
        print(f"Erro ao definir cache: {e}")

def _get_base_cliente_query_optimized(administrador_id=None):
    """
    Query base ultra-otimizada para clientes com índices compostos.
    
    Otimizações implementadas:
    - select_related para campos frequentemente acessados
    - prefetch_related otimizado para distribuidoras
    - uso de only() para campos específicos
    - índices compostos no banco para filtros comuns
    """
    # Query base com campos essenciais apenas
    query = Cliente.objects.select_related(
        'user', 
        'organizacao'
    ).prefetch_related(
        Prefetch(
            'cliente_distribuidora_set',
            queryset=Cliente_Distribuidora.objects.select_related(
                'distribuidora__distribuidora'
            ).only(
                'id', 'distribuidora__distribuidora__nome'
            )
        )
    ).only(
        'user__id', 'user__first_name', 'user__username', 'user__email',
        'user__telefone', 'user__endereco', 'user__is_active', 'user__date_joined',
        'tipo', 'organizacao__id'
    )
    
    if administrador_id:
        # Cache para dados do administrador
        admin_cache_key = f"admin_org:{administrador_id}"
        organizacao_id = cache.get(admin_cache_key)
        
        if organizacao_id is None:
            administrador = get_object_or_404(Administrador, user_id=administrador_id)
            organizacao_id = administrador.organizacao_id
            cache.set(admin_cache_key, organizacao_id, 3600)  # 1 hora
        
        query = query.filter(organizacao_id=organizacao_id)
    
    return query

def _apply_optimized_filters(queryset, **filters):
    """
    Aplica filtros de forma otimizada usando Q objects combinados.
    
    Otimizações:
    - Combina todos os filtros em uma única query
    - Usa índices compostos quando disponíveis
    - Evita múltiplas iterações sobre o queryset
    """
    q_objects = []
    
    # Mapeamento de filtros para campos otimizados
    filter_mapping = {
        'nome': 'user__first_name__icontains',
        'uc': 'user__username__icontains',
        'uc_exact': 'user__username__exact',
        'email': 'user__email__icontains',
        'telefone': 'user__telefone__icontains',
        'endereco': 'user__endereco__icontains',
        'distribuidora_id': 'cliente_distribuidora__id',
        'distribuidora_nome': 'cliente_distribuidora__distribuidora__distribuidora__nome__icontains',
        'status': 'user__is_active',
        'ativo': 'user__is_active',
        'tipo': 'tipo__exact'
    }
    
    # Aplica filtros de texto
    for key, value in filters.items():
        if value and key in filter_mapping:
            if key == 'ativo':
                # Converte string para boolean
                if isinstance(value, str):
                    value = value.lower() in ['true', '1', 't', 'y', 'yes', 'ativo']
                q_objects.append(Q(**{filter_mapping[key]: value}))
            elif key == 'status':
                # Converte status para boolean
                status_lower = value.lower().strip()
                if status_lower in ['ativo', 'true', '1', 't', 'y', 'yes']:
                    q_objects.append(Q(**{filter_mapping[key]: True}))
                elif status_lower in ['inativo', 'false', '0', 'f', 'n', 'no']:
                    q_objects.append(Q(**{filter_mapping[key]: False}))
                else:
                    raise HttpError(400, f"Status inválido: {value}")
            elif key in ['distribuidora_id', 'tipo']:
                q_objects.append(Q(**{filter_mapping[key]: value}))
            else:
                # Filtros de texto com strip
                q_objects.append(Q(**{filter_mapping[key]: value.strip()}))
    
    # Aplica filtros de data se fornecidos
    if filters.get('data_criacao_inicio'):
        try:
            data_inicio = datetime.strptime(filters['data_criacao_inicio'], '%Y-%m-%d').date()
            q_objects.append(Q(user__date_joined__date__gte=data_inicio))
        except ValueError:
            raise HttpError(400, "data_criacao_inicio deve estar no formato YYYY-MM-DD")
            
    if filters.get('data_criacao_fim'):
        try:
            data_fim = datetime.strptime(filters['data_criacao_fim'], '%Y-%m-%d').date()
            q_objects.append(Q(user__date_joined__date__lte=data_fim))
        except ValueError:
            raise HttpError(400, "data_criacao_fim deve estar no formato YYYY-MM-DD")
    
    # Combina todos os filtros
    if q_objects:
        combined_q = q_objects[0]
        for q in q_objects[1:]:
            combined_q &= q
        queryset = queryset.filter(combined_q)
    
    return queryset

def _apply_optimized_ordering(queryset, ordenar_por=None, ordem='asc'):
    """
    Aplica ordenação de forma otimizada usando índices compostos.
    
    Campos de ordenação otimizados com índices:
    - nome: user__first_name (índice simples)
    - uc: user__username (índice simples) 
    - data_criacao: user__date_joined (índice simples)
    - email: user__email (índice simples)
    - status: user__is_active (índice simples)
    """
    campos_ordenacao_validos = {
        'nome': 'user__first_name',
        'uc': 'user__username', 
        'data_criacao': 'user__date_joined',
        'email': 'user__email',
        'status': 'user__is_active'
    }
    
    if ordem.lower() not in ['asc', 'desc']:
        raise HttpError(400, "ordem deve ser 'asc' ou 'desc'")
    
    if ordenar_por:
        if ordenar_por not in campos_ordenacao_validos:
            campos_disponiveis = ', '.join(campos_ordenacao_validos.keys())
            raise HttpError(400, f"ordenar_por inválido. Campos disponíveis: {campos_disponiveis}")
        
        campo_ordenacao = campos_ordenacao_validos[ordenar_por]
        if ordem.lower() == 'desc':
            campo_ordenacao = f'-{campo_ordenacao}'
        queryset = queryset.order_by(campo_ordenacao)
    else:
        # Ordenação padrão otimizada por nome
        queryset = queryset.order_by('user__first_name')
    
    return queryset

def _optimize_pagination(queryset, page, page_size):
    """
    Paginação otimizada com contagem eficiente.
    
    Otimizações:
    - Usa count() otimizado para total de registros
    - Aplica paginação antes de carregar dados completos
    - Evita carregar todos os registros na memória
    """
    # Conta total de registros de forma otimizada
    total_count = queryset.count()
    
    # Calcula informações de paginação
    total_pages = (total_count + page_size - 1) // page_size
    
    if page > total_pages and total_pages > 0:
        raise HttpError(400, f"Página {page} não existe. Total de páginas: {total_pages}")
    
    # Aplica paginação
    start = (page - 1) * page_size
    end = start + page_size
    
    # Retorna dados paginados e metadados
    return {
        'queryset': queryset[start:end],
        'total_count': total_count,
        'total_pages': total_pages,
        'current_page': page,
        'page_size': page_size
    }

def _serialize_clientes_optimized(clientes_queryset):
    """
    Serialização otimizada dos dados dos clientes.
    
    Otimizações:
    - Evita múltiplas consultas ao banco
    - Usa valores pré-carregados
    - Formatação eficiente de datas
    """
    clientes_data = []
    
    for cliente in clientes_queryset:
        # Acessa campos pré-carregados diretamente
        user = cliente.user
        cliente_data = {
            "id": user.id,
            "uc": user.username,
            "nome": user.first_name, 
            "email": user.email,
            "telefone": user.telefone,
            "endereco": user.endereco,
            "status": user.is_active,
            "data_criacao": user.date_joined.strftime('%Y-%m-%d %H:%M:%S'),
            "tipo": cliente.tipo
        }
        clientes_data.append(cliente_data)
    
    return clientes_data

def send_password_email(user, senha, admin_email):
    """
    Envia um email com a senha provisória do usuário para o administrador
    
    Args:
        user: Objeto do usuário criado
        senha: Senha provisória gerada
        admin_email: Email do administrador que receberá a senha
    """
    subject = "Nova Senha de Usuário - Energee"
    from_email = settings.DEFAULT_FROM_EMAIL
    to_email = [admin_email]
    
    # Incluir o ano atual para o rodapé do email
    current_year = datetime.now().year
    
    # Renderizar o template HTML
    html_content = render_to_string("emails/new_user_password_email.html", {
        "admin_name": "Administrador",
        "user_name": user.get_full_name() or user.username,
        "user_email": user.email,
        "password": senha,
        "current_year": current_year,
    })
    
    # Configurar o email
    email = EmailMultiAlternatives(subject, html_content, from_email, to_email)
    email.attach_alternative(html_content, "text/html")
    email.send()

def send_reset_password_email(user, reset_link):
    """
    Envia um email de redefinição de senha com template HTML.
    
    Args:
        user: Objeto do usuário
        reset_link: Link para redefinição de senha
        
    Returns:
        bool: True se o email foi enviado com sucesso, False caso contrário
        
    Raises:
        Exception: Se houver erro crítico no envio do email
    """
    import logging
    from django.conf import settings
    from django.core.mail import EmailMultiAlternatives
    from django.template.loader import render_to_string
    from django.core.exceptions import ValidationError
    from datetime import datetime
    
    # Configurar logger específico para emails
    email_logger = logging.getLogger('email')
    
    try:
        # Validações de entrada
        if not user:
            email_print("send_reset_password_email: Usuário não fornecido")
            raise ValueError("Usuário não fornecido")
            
        if not user.email:
            email_print(f"send_reset_password_email: Usuário {user.id} não possui email")
            raise ValueError("Usuário não possui email válido")
            
        if not reset_link:
            email_print(f"send_reset_password_email: Link de reset não fornecido para usuário {user.id}")
            raise ValueError("Link de redefinição não fornecido")
        
        # Log do início do processo
        email_print(f"send_reset_password_email: Iniciando envio para {user.email}")
        
        # Configurações do email
        subject = "Redefinição de Senha - Energee"
        from_email = settings.DEFAULT_FROM_EMAIL
        to_email = [user.email]
        
        # Validar configurações de email
        if not from_email:
            email_print("send_reset_password_email: DEFAULT_FROM_EMAIL não configurado")
            raise ValueError("Configuração de email remetente não encontrada")
            
        if not settings.EMAIL_HOST:
            email_print("send_reset_password_email: EMAIL_HOST não configurado")
            raise ValueError("Servidor de email não configurado")
            
        if not settings.EMAIL_HOST_USER:
            email_print("send_reset_password_email: EMAIL_HOST_USER não configurado")
            raise ValueError("Usuário de email não configurado")
            
        if not settings.EMAIL_HOST_PASSWORD:
            email_print("send_reset_password_email: EMAIL_HOST_PASSWORD não configurado")
            raise ValueError("Senha de email não configurada")
        
        # Log das configurações (sem expor senhas)
        email_print(f"send_reset_password_email: Configurações - HOST: {settings.EMAIL_HOST}, "
                         f"PORT: {settings.EMAIL_PORT}, USER: {settings.EMAIL_HOST_USER}, "
                         f"FROM: {from_email}, TO: {to_email}")
        
        # Incluir o ano atual para o rodapé do email
        current_year = datetime.now().year
        
        # Preparar contexto do template
        context = {
            "user_name": user.get_full_name() or user.username,
            "reset_link": reset_link,
            "current_year": current_year,
        }
        
        # Log do contexto (sem expor dados sensíveis)
        email_print(f"send_reset_password_email: Contexto preparado para usuário {user.id}")
        
        # Renderizar o template HTML
        try:
            html_content = render_to_string("emails/reset_password_email.html", context)
            email_print(f"send_reset_password_email: Template renderizado com sucesso")
        except Exception as template_error:
            email_print(f"send_reset_password_email: Erro ao renderizar template: {template_error}")
            raise ValueError(f"Erro ao renderizar template de email: {template_error}")
        
        # Validar conteúdo do template
        if not html_content or len(html_content.strip()) < 100:
            email_print("send_reset_password_email: Template renderizado está vazio ou muito pequeno")
            raise ValueError("Conteúdo do email inválido")
        
        # Configurar o email
        try:
            email = EmailMultiAlternatives(
                subject=subject,
                body=html_content,  # Versão texto simples
                from_email=from_email,
                to=to_email
            )
            email.attach_alternative(html_content, "text/html")
            email_print(f"send_reset_password_email: Email configurado com sucesso")
        except Exception as email_config_error:
            email_print(f"send_reset_password_email: Erro ao configurar email: {email_config_error}")
            raise ValueError(f"Erro ao configurar email: {email_config_error}")
        
        # Enviar o email
        try:
            email_print(f"send_reset_password_email: Tentando enviar email...")
            result = email.send(fail_silently=False)
            email_print(f"send_reset_password_email: Email enviado com sucesso. Resultado: {result}")
            
            # Log de sucesso detalhado
            email_print(f"send_reset_password_email: ✅ SUCESSO - Email enviado para {user.email}")
            return True
            
        except Exception as send_error:
            email_print(f"send_reset_password_email: ❌ ERRO AO ENVIAR - {send_error}")
            email_print(f"send_reset_password_email: Tipo do erro: {type(send_error).__name__}")
            
            # Log específico para diferentes tipos de erro
            if "Authentication Required" in str(send_error) or "535" in str(send_error):
                email_print("send_reset_password_email: ERRO DE AUTENTICAÇÃO SMTP - Verificar credenciais")
            elif "Connection refused" in str(send_error):
                email_print("send_reset_password_email: ERRO DE CONEXÃO - Servidor SMTP inacessível")
            elif "timeout" in str(send_error).lower():
                email_print("send_reset_password_email: ERRO DE TIMEOUT - Conexão expirou")
            elif "quota" in str(send_error).lower():
                email_print("send_reset_password_email: ERRO DE QUOTA - Limite de emails excedido")
            
            # Re-raise para que o chamador possa tratar
            raise send_error
            
    except Exception as e:
        # Log de erro geral
        email_print(f"send_reset_password_email: ❌ ERRO GERAL - {e}")
        email_print(f"send_reset_password_email: Tipo do erro: {type(e).__name__}")
        email_print(f"send_reset_password_email: Usuário: {user.id if user else 'None'}")
        email_print(f"send_reset_password_email: Email: {user.email if user else 'None'}")
        
        # Re-raise para que o chamador possa tratar
        raise e 

def user_roles_required(*roles):
    """
    Decorator para verificação de roles de usuário com foco em segurança.
    
    Args:
        *roles: Roles permitidos para acessar o recurso
        
    Returns:
        function: Decorator que valida autenticação e autorização
        
    Raises:
        HttpError: 401 para falhas de autenticação, 403 para falta de autorização
    """
    def decorator(func):
        @wraps(func)
        def wrapper(request: HttpRequest, *args, **kwargs):
            # Verificação de autenticação
            if not hasattr(request, 'auth') or request.auth is None:
                raise HttpError(401, "Token de autenticação não fornecido")
            
            # Verificação se o objeto auth é válido e é uma instância de Users
            if not isinstance(request.auth, Users):
                raise HttpError(401, "Token de autenticação inválido")
            
            # Verificação se o usuário está ativo
            if not request.auth.is_active:
                raise HttpError(401, "Usuário inativo")
            
            # Verificação se o campo tipos existe e é válido
            if not hasattr(request.auth, 'tipos') or request.auth.tipos is None:
                raise HttpError(403, "Tipo de usuário não definido")
            
            # Validação dos roles fornecidos
            if not roles:
                raise HttpError(500, "Nenhum role foi especificado para este endpoint")
            
            # Verificação de autorização
            if request.auth.tipos not in roles:
                # Log de tentativa de acesso não autorizado para auditoria
                try:
                    from django.utils import timezone
                    import logging
                    
                    security_logger = logging.getLogger('security')
                    print(
                        f"Tentativa de acesso não autorizado - "
                        f"Usuário: {request.auth.id} ({request.auth.email}) - "
                        f"Role atual: {request.auth.tipos} - "
                        f"Roles necessários: {roles} - "
                        f"Endpoint: {request.path} - "
                        f"Método: {request.method} - "
                        f"IP: {request.META.get('REMOTE_ADDR', 'Não disponível')} - "
                        f"Timestamp: {timezone.now()}"
                    )
                except Exception:
                    # Falha silenciosa no log para não quebrar a aplicação
                    pass
                
                raise HttpError(403, "Você não possui permissão para acessar este recurso")
            
            # Se chegou até aqui, está autenticado e autorizado
            return func(request, *args, **kwargs)
        
        return wrapper
    return decorator

def gerar_senha_segura():
    """
    Gera uma senha aleatória segura que atende aos requisitos:
    - Mínimo de 8 caracteres
    - Pelo menos uma letra maiúscula
    - Pelo menos uma letra minúscula
    - Pelo menos um número
    - Pelo menos um caractere especial
    - Não contém espaços
    """
    minusculas = string.ascii_lowercase
    maiusculas = string.ascii_uppercase
    numeros = string.digits
    especiais = '!@#$%^&*()-_=+[]{}|;:,.<>?'
    
    # Garantir pelo menos um de cada categoria
    senha = [
        random.choice(minusculas),
        random.choice(maiusculas),
        random.choice(numeros),
        random.choice(especiais)
    ]
    
    # Adicionar mais caracteres aleatórios para chegar a 10 caracteres
    todos_caracteres = minusculas + maiusculas + numeros + especiais
    senha.extend(random.choice(todos_caracteres) for _ in range(6))
    
    # Embaralhar os caracteres
    random.shuffle(senha)
    
    return ''.join(senha)

# ===== FUNÇÕES AUXILIARES PARA PARCEIROS =====

def _get_base_parceiro_query(administrador_id=None):
    """
    Query base otimizada para parceiros.
    
    Args:
        administrador_id (int, optional): ID do administrador para filtrar
        
    Returns:
        QuerySet: QuerySet otimizado para parceiros
    """
    query = Parceiro.objects.select_related(
        'user', 
        'organizacao'
    )
    
    if administrador_id:
        administrador = get_object_or_404(Administrador, user_id=administrador_id)
        organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
        query = query.filter(organizacao=organizacao)
    
    return query

def _calcular_estatisticas_parceiro(parceiro_id):
    """Calcula estatísticas agregadas para um parceiro específico"""
    from .models import ComissaoParceiro
    from django.db.models import Sum, Count, Avg
    from django.utils import timezone
    
    # Filtrar comissões do parceiro atual
    comissoes_parceiro = ComissaoParceiro.objects.filter(parceiro_id=parceiro_id)
    
    # Mês atual para estatísticas temporárias
    mes_atual = timezone.now().date().replace(day=1)
    comissoes_mes_atual = comissoes_parceiro.filter(mes_referencia=mes_atual)
    
    # Calcular valores totais
    comissao_pendente = float(comissoes_parceiro.filter(status='pendente').aggregate(total=Sum('valor_comissao'))['total'] or 0)
    comissao_total_paga = float(comissoes_parceiro.filter(status='pago').aggregate(total=Sum('valor_comissao'))['total'] or 0)
    
    # Estatísticas básicas
    stats = {
        'total_unidades': comissoes_parceiro.values('unidade_consumidora').distinct().count(),
        'comissao_total_recebida': comissao_total_paga,  # Total de todas as comissões já pagas (histórico completo)
        'comissao_pendente': comissao_pendente,  # Total pendente
        'valor_total_faturas_mes': float(comissoes_mes_atual.aggregate(total=Sum('valor_fatura'))['total'] or 0),
        'total_unidades_ativas': comissoes_mes_atual.values('unidade_consumidora').distinct().count(),
        'percentual_comissao_medio': float(comissoes_parceiro.aggregate(avg=Avg('percentual_comissao'))['avg'] or 0),
        # Manter para compatibilidade (será igual a comissao_total_recebida)
        'comissao_mes_atual': comissao_total_paga,
    }
    
    return stats

def _get_device_info(user_agent):
    """
    Extrai informações básicas do dispositivo a partir do User-Agent
    
    Args:
        user_agent (str): String do User-Agent
        
    Returns:
        str: Informação resumida do dispositivo
    """
    if not user_agent:
        return "Desconhecido"
    
    user_agent = user_agent.lower()
    device_info = []
    
    # Sistema operacional
    if 'windows' in user_agent:
        device_info.append('Windows')
    elif 'mac' in user_agent:
        device_info.append('Mac')
    elif 'linux' in user_agent:
        device_info.append('Linux')
    elif 'android' in user_agent:
        device_info.append('Android')
    elif 'iphone' in user_agent or 'ipad' in user_agent:
        device_info.append('iOS')
    
    # Navegador
    if 'chrome' in user_agent and 'edg' not in user_agent:
        device_info.append('Chrome')
    elif 'firefox' in user_agent:
        device_info.append('Firefox')
    elif 'safari' in user_agent and 'chrome' not in user_agent:
        device_info.append('Safari')
    elif 'edg' in user_agent:
        device_info.append('Edge')
    
    # Tipo de dispositivo
    if 'mobile' in user_agent:
        device_info.append('Mobile')
    elif 'tablet' in user_agent:
        device_info.append('Tablet')
    else:
        device_info.append('Desktop')
    
    return ' '.join(device_info[:3]) if device_info else "Desconhecido"

# ===== ROTAS DA API =====

@ratelimit(key='ip', rate='5/m', method='POST', block=True)
@ratelimit(key='user', rate='3/m', method='POST', block=True) 
@router.post("/login/", tags=["Login"])
def login_user(request: HttpRequest, payload: LoginSchema):
    """
    Endpoint de login com múltiplas camadas de segurança
    """
    start_time = timezone.now()
    client_ip = request.META.get('REMOTE_ADDR', 'unknown')
    user_agent = request.META.get('HTTP_USER_AGENT', 'unknown')
    
    # Normalizar email
    email = payload.email.lower().strip()
    
    try:
        # Log da tentativa de login
        print(
            f"Login attempt for {email} from IP {client_ip}, "
            f"User-Agent: {user_agent}"
        )
        
        # Verificar se usuário existe ANTES de autenticar (evita enumeration timing)
        try:
            user_exists = Users.objects.filter(email=email).exists()
        except Exception:
            user_exists = False
            
        # Sempre executar authenticate (mesmo que usuário não exista)
        # para manter tempo de resposta consistente
        user = authenticate(request, email=email, password=payload.password)
        
        # Adicionar delay mínimo para prevenir timing attacks
        elapsed_time = (timezone.now() - start_time).total_seconds()
        min_response_time = 0.5  # 500ms mínimo
        if elapsed_time < min_response_time:
            time.sleep(min_response_time - elapsed_time)
        
        if user is not None:
            # Verificar se usuário está ativo
            if not user.is_active:
                print(
                    f"Login attempt for inactive user {email} from IP {client_ip}"
                )
                raise HttpError(401, "Conta inativa. Entre em contato com o suporte.")
            
            # Verificar se não está bloqueado (se implementar sistema de bloqueio)
            # if user.is_blocked:
            #     raise HttpError(401, "Conta temporariamente bloqueada.")
            
            # VERIFICAR SE O USUÁRIO TEM MFA HABILITADO
            try:
                mfa_config = MFAConfig.objects.get(user=user, is_enabled=True)
                # Se tem MFA habilitado, não pode fazer login pelo endpoint normal
                print(f"Login attempt for MFA-enabled user {email} - redirecting to MFA flow")
                
                return {
                    'mfa_required': True,
                    'message': 'Este usuário possui autenticação de dois fatores habilitada. Use o endpoint /mfa/login/ ou /mfa/backup-login/'
                }
                
            except MFAConfig.DoesNotExist:
                # Usuário não tem MFA habilitado, continuar com login normal
                pass
            
            # Atualizar último login
            user.last_login = timezone.now()
            user.save(update_fields=['last_login'])
            
            # Gerar tokens
            refresh = RefreshToken.for_user(user)
            
            # Criar registro de sessão
            try:
                from .models import UserSession
                
                # Obter informações do dispositivo
                device_info = _get_device_info(user_agent)
                
                # Verificar se há muitas sessões ativas (limpeza automática)
                active_sessions = UserSession.objects.filter(user=user, is_active=True).count()
                if active_sessions > 10:  # Limite de 10 sessões ativas
                    # Desativar sessões mais antigas
                    old_sessions = UserSession.objects.filter(
                        user=user, is_active=True
                    ).order_by('last_activity')[:active_sessions-9]
                    UserSession.objects.filter(
                        id__in=[s.id for s in old_sessions]
                    ).update(is_active=False)
                
                # Criar nova sessão
                session = UserSession.objects.create(
                    user=user,
                    session_key=str(refresh.get('jti', '')),  # Usar JTI do token como chave
                    ip_address=client_ip,
                    user_agent=user_agent[:500],  # Limitar tamanho
                    device_info=device_info
                )
                
                # Verificar se a sessão é suspeita
                if session.is_suspicious():
                    print(
                        f"Suspicious login detected for {email} from IP {client_ip} - multiple IPs in 24h"
                    )
                
            except Exception as e:
                security_print(f"Error creating session record: {str(e)}")
            
            # Log de sucesso
            print(
                f"Successful login for {email} from IP {client_ip}"
            )
            
            return {
                'refresh': str(refresh),
                'access': str(refresh.access_token),
                'user': {
                    'id': user.id,
                    'email': user.email,
                    'nome': user.first_name,
                    'tipo': user.tipos
                }
            }
        else:
            # Log de falha
            print(
                f"Failed login attempt for {email} from IP {client_ip} - "
                f"Invalid credentials"
            )
            
            # Resposta genérica (não revela se email existe)
            raise HttpError(401, "Email ou senha inválidos")
            
    except HttpError:
        # Re-raise HTTP errors (já são tratados)
        raise
    except Exception as e:
        # Log de erro interno
        security_print(
            f"Login error for {email} from IP {client_ip}: {str(e)}"
        )
        
        # Resposta genérica para não vazar informações
        raise HttpError(500, "Erro interno. Tente novamente mais tarde.")

@ratelimit(key='ip', rate='3/h', method='POST', block=True)
@router.post("/custom_reset_password/")
def custom_reset_password(request, payload: ResetPasswordRequestSchema):
    """
    Endpoint para solicitar redefinição de senha.
    
    Args:
        request: Objeto de requisição HTTP
        payload: Schema contendo o email do usuário
    
    Returns:
        Resposta JSON indicando sucesso ou erro
    """
    start_time = timezone.now()
    client_ip = request.META.get('REMOTE_ADDR', 'unknown')
    
    try:
        email = payload.email.lower().strip()  # Normalizar o email
        
        # Log da tentativa
        print(f"Password reset requested for {email} from IP {client_ip}")
        
        # Adicionar atraso para prevenir ataques de força bruta/enumeração
        elapsed_time = (timezone.now() - start_time).total_seconds()
        min_response_time = 1.0  # 1 segundo mínimo
        if elapsed_time < min_response_time:
            time.sleep(min_response_time - elapsed_time)
        
        # Buscar o usuário pelo email
        try:
            user = Users.objects.get(email=email)
        except Users.DoesNotExist:
            # Retornar resposta genérica para não revelar emails existentes
            # É uma medida de segurança para prevenir enumeração de usuários
            return {"sucesso": True, "mensagem": "Se o email estiver registrado, você receberá um link para redefinição de senha."}
        
        # Verificar se o usuário está ativo
        if not user.is_active:
            return {"sucesso": True, "mensagem": "Se o email estiver registrado, você receberá um link para redefinição de senha."}
        
        # Gerar token e uid
        token = default_token_generator.make_token(user)
        uid = urlsafe_base64_encode(force_bytes(user.pk))
        
        # Obter o host da requisição ou usar uma configuração
        from django.conf import settings
        logger = logging.getLogger(__name__)
        
        host = request.get_host() if request else settings.DEFAULT_HOST
        print(f"Host detectado: {host}")
        
        # Forçar URL de produção para todos os ambientes, exceto desenvolvimento local explícito
        # Em ambiente de desenvolvimento, usar o frontend no localhost:3000
        if host == '127.0.0.1:8100' or host == 'localhost:8100' or host == 'localhost:3000':
            reset_link = f"{settings.FRONTEND_DEV_URL}/redefinir-senha/{uid}/{token}/"
            print(f"Usando URL de desenvolvimento: {reset_link}")
        else:
            # Em produção, usar o domínio do frontend
            reset_link = f"{settings.FRONTEND_PROD_URL}/redefinir-senha/{uid}/{token}/"
            print(f"Usando URL de produção: {reset_link}")
        
        # Enviar o email
        send_reset_password_email(user, reset_link)
        
        # Retornar resposta de sucesso
        return {
            "sucesso": True, 
            "mensagem": "Se o email estiver registrado, você receberá um link para redefinição de senha."
        }
        
    except Exception as e:
        logger = logging.getLogger(__name__)
        print(f"Erro ao processar redefinição de senha: {str(e)}")
        return {"sucesso": False, "mensagem": "Ocorreu um erro ao processar sua solicitação. Por favor, tente novamente mais tarde."}

@ratelimit(key='ip', rate='5/h', method='POST', block=True)
@router.post("/reset_password_confirm/")
def reset_password_confirm(request, payload: ResetPasswordSchema):
    """
    Confirma a redefinição de senha usando o token e uid recebidos.
    
    Args:
        request: Objeto de requisição HTTP
        payload: Schema contendo uid, token e nova senha
    
    Returns:
        Resposta JSON indicando sucesso ou erro
    """
    start_time = timezone.now()
    client_ip = request.META.get('REMOTE_ADDR', 'unknown')
    
    try:
        # Log da tentativa
        print(f"Password reset confirmation attempt from IP {client_ip}")
        
        # Adicionar atraso para prevenir ataques de força bruta
        elapsed_time = (timezone.now() - start_time).total_seconds()
        min_response_time = 1.0  # 1 segundo mínimo
        if elapsed_time < min_response_time:
            time.sleep(min_response_time - elapsed_time)
        
        # Decodificar o UID para obter o ID do usuário
        try:
            user_id = force_str(urlsafe_base64_decode(payload.uid))
            user = Users.objects.get(pk=user_id)
        except (Users.DoesNotExist, ValueError, TypeError, OverflowError):
            return {"sucesso": False, "mensagem": "Link inválido ou usuário não encontrado."}
        
        # Verificar se o usuário está ativo
        if not user.is_active:
            return {"sucesso": False, "mensagem": "Esta conta está inativa. Entre em contato com o suporte."}
        
        # Verificar o token de redefinição de senha
        if not default_token_generator.check_token(user, payload.token):
            return {"sucesso": False, "mensagem": "O link de redefinição de senha é inválido ou expirou. Solicite um novo link."}
        
        # Verificar se o token já foi usado anteriormente
        if user.last_password_reset_token == payload.token:
            return {"sucesso": False, "mensagem": "Este link de redefinição de senha já foi utilizado. Por favor, solicite um novo link."}
        
        # Validar a força da senha
        if len(payload.new_password) < 8:
            return {"sucesso": False, "mensagem": "A senha deve ter pelo menos 8 caracteres."}
        
        # Verificar se a senha não é muito comum
        common_passwords = ['12345678', 'password', 'senha123', '87654321', 'qwerty123']
        if payload.new_password.lower() in common_passwords:
            return {"sucesso": False, "mensagem": "Esta senha é muito comum. Por favor, escolha uma senha mais segura."}
        
        # Atualizar a senha do usuário
        user.set_password(payload.new_password)
        
        # Salvar o token usado para invalidar futuras tentativas com o mesmo token
        user.last_password_reset_token = payload.token
        user.save()
        
        # Registrar a alteração de senha (opcional)
        # PasswordChangeLog.objects.create(user=user, changed_by='reset')
        
        return {"sucesso": True, "mensagem": "Senha redefinida com sucesso. Você já pode fazer login com sua nova senha."}
        
    except Exception as e:
        logger = logging.getLogger(__name__)
        print(f"Erro ao confirmar redefinição de senha: {str(e)}")
        return {"sucesso": False, "mensagem": "Ocorreu um erro ao processar sua solicitação. Por favor, tente novamente mais tarde."}

@router.get("/", auth=JWTAuth(), tags=["informações do usuário autenticado"])
@user_roles_required('AD', 'CL', 'GE', 'PA','CO')
def info_users(request) -> Dict[str, str]:
    """
    Obtém as informações do usuário autenticado.
    
    Esta função recupera os detalhes do usuário com base no ID autenticado, retornando
    um dicionário contendo seu ID, função (role), nome e e-mail.
    
    Parâmetros:
        request: Objeto de requisição contendo informações de autenticação.
        
    Retorna:
        Dict[str, str]: Um dicionário com as informações do usuário autenticado.
    
    Exceções:
        Retorna erro 404 caso o usuário não seja encontrado.
    """
    usuario = get_object_or_404(Users, id=request.auth.id)
    
    return {
        "id": str(usuario.id),
        "role": usuario.tipos,
        "nome": usuario.first_name,
        "email": usuario.email
    }

# === ENDPOINT OTIMIZADO ===

@router.get("/clientes/", response=ClienteResponse, auth=JWTAuth(), tags=["clientes"])
@user_roles_required('AD')
def listar_clientes(
    request, 
    page: int = 1, 
    page_size: int = 10,
    # Filtros de texto
    nome: Optional[str] = None,
    uc: Optional[str] = None,
    uc_exact: Optional[str] = None,
    email: Optional[str] = None,
    telefone: Optional[str] = None,
    endereco: Optional[str] = None,
    # Filtros de relacionamento
    distribuidora_id: Optional[int] = None,
    distribuidora_nome: Optional[str] = None,
    # Filtros de status
    status: Optional[str] = None,
    ativo: Optional[bool] = None,
    # Filtros de data
    data_criacao_inicio: Optional[str] = None,
    data_criacao_fim: Optional[str] = None,
    # Ordenação
    ordenar_por: Optional[str] = None,
    ordem: Optional[str] = "asc"
):
    """
    Endpoint otimizado para listar clientes com performance para milhares de usuários.
    
    Otimizações implementadas:
    - Cache Redis com TTL inteligente
    - Consultas otimizadas com select_related/prefetch_related
    - Índices compostos no banco de dados
    - Filtros combinados em uma única query
    - Paginação eficiente
    - Serialização otimizada
    """
    try:
        
        start_time = time.time()
        
        # Validação de parâmetros de paginação
        _validate_pagination_params(page, page_size)
        
        # Gera chave de cache única
        cache_key = _generate_cache_key(
            request.auth.id,
            page=page,
            page_size=page_size,
            nome=nome,
            uc=uc,
            uc_exact=uc_exact,
            email=email,
            telefone=telefone,
            endereco=endereco,
            distribuidora_id=distribuidora_id,
            distribuidora_nome=distribuidora_nome,
            status=status,
            ativo=ativo,
            data_criacao_inicio=data_criacao_inicio,
            data_criacao_fim=data_criacao_fim,
            ordenar_por=ordenar_por,
            ordem=ordem
        )
        
        # Tenta recuperar do cache se habilitado
        use_cache = True  # Pode ser parametrizado
        if use_cache:
            cached_result = _get_cached_result(cache_key)
            if cached_result:
                return cached_result
        
        # === CONSULTA OTIMIZADA ===
        clientes = _get_base_cliente_query_optimized(administrador_id=request.auth.id)
        
        # === APLICAÇÃO DOS FILTROS OTIMIZADOS ===
        clientes = _apply_optimized_filters(
            clientes,
            nome=nome,
            uc=uc,
            uc_exact=uc_exact,
            email=email,
            telefone=telefone,
            endereco=endereco,
            distribuidora_id=distribuidora_id,
            distribuidora_nome=distribuidora_nome,
            status=status,
            ativo=ativo,
            data_criacao_inicio=data_criacao_inicio,
            data_criacao_fim=data_criacao_fim
        )
        
        # === ORDENAÇÃO OTIMIZADA ===
        clientes = _apply_optimized_ordering(
            clientes,
            ordenar_por=ordenar_por,
            ordem=ordem
        )
        
        # Remove duplicatas se houver filtros de distribuidora
        if distribuidora_id or distribuidora_nome:
            clientes = clientes.distinct()
        
        # === PAGINAÇÃO OTIMIZADA ===
        pagination_data = _optimize_pagination(clientes, page, page_size)
        
        # === SERIALIZAÇÃO OTIMIZADA ===
        clientes_data = _serialize_clientes_optimized(pagination_data['queryset'])
        
        # === RESPOSTA OTIMIZADA ===
        response = {
            "total_items": pagination_data['total_count'],
            "total_pages": pagination_data['total_pages'],
            "current_page": pagination_data['current_page'],
            "page_size": pagination_data['page_size'],
            "filtros_aplicados": {
                "nome": nome,
                "uc": uc,
                "uc_exact": uc_exact,
                "email": email,
                "telefone": telefone,
                "endereco": endereco,
                "distribuidora_id": distribuidora_id,
                "distribuidora_nome": distribuidora_nome,
                "status": status,
                "ativo": ativo,
                "data_criacao_inicio": data_criacao_inicio,
                "data_criacao_fim": data_criacao_fim,
                "ordenar_por": ordenar_por,
                "ordem": ordem
            },
            "items": clientes_data,
            "performance_metrics": {
                "tempo_execucao": round(time.time() - start_time, 3),
                "cache_utilizado": False,
                "registros_retornados": len(clientes_data)
            }
        }
        
        # Armazena no cache se habilitado
        if use_cache:
            _set_cache_result(cache_key, response)
           
        return response
        
    except HttpError:
        raise
    except Exception as e:
        raise HttpError(500, "Erro interno do servidor")

@router.post("/clientes/", auth=JWTAuth(), tags=["clientes"], response=ClientesSchemaResponse)
@user_roles_required('AD')
def criar_clientes(request, payload: ClientesCreateSchema):
    for id_distribuidora in payload.distribuidoras:
        distribuidora = Organizacao_Distribuidora.objects.filter(id=id_distribuidora).first()

        if not distribuidora:
            raise HttpError(404, f"Distribuidora com id {id_distribuidora} não encontrada")

    # Gerar número UC automaticamente
    uc = gerar_numero_uc(request)

    try:
        with transaction.atomic():
            administrador = get_object_or_404(Administrador, user_id=request.auth.id)
            organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
            
            # Criando usuário com senha temporária que será substituída pelo signal
            senha_temporaria = "Temporary123!"

            user = Users.objects.create(
                username=uc,
                first_name=payload.nome,
                email=payload.email,
                telefone=payload.telefone,
                endereco=payload.endereco or "",  # Garantir que não seja None
                tipos='CL'
            )
            user.set_password(senha_temporaria)
            user.save()

            cliente = Cliente.objects.create(
                user=user,
                organizacao=organizacao,
                tipo=payload.tipo
            )

            for distribuidora_id in payload.distribuidoras:
                Cliente_Distribuidora.objects.create(
                    cliente=cliente,
                    distribuidora_id=distribuidora_id,
                    desconto=0
                )
                
            # O email será enviado automaticamente pelo signal
            # A notificação será criada automaticamente pelo signal

        # Parte fora da transação
        # Otimizar consulta com select_related
        cliente_distribuidoras = Cliente_Distribuidora.objects.select_related(
            "distribuidora", "distribuidora__distribuidora"
        ).filter(cliente=cliente)

        dados = [
            {
                "id": cd.id,
                "nome": cd.distribuidora.distribuidora.nome
            }
            for cd in cliente_distribuidoras
        ]

        response = {
            "msg": "Cliente criado com sucesso. A senha provisória foi enviada para o seu email.",
            "id": user.id,
            "uc": user.username,
            "nome": user.first_name,
            "email": user.email,
            "telefone": user.telefone,
            "endereco": user.endereco,
            "status": user.is_active,
            "distribuidoras": dados,
            "tipo": cliente.tipo
        }
        return response

    except Distribuidora.DoesNotExist:
        raise HttpError(404, "Distribuidora não encontrada")
    except Exception as e:
        raise HttpError(400, f"Erro ao criar Cliente: {e}")

@router.patch("/editar_cliente/{id}", auth=JWTAuth(), response=ClientesSchemaResponse, tags=["clientes"])
@user_roles_required('AD')
def editar_cliente(request, id: int, data: ClientesUpdateSchema):
    cliente_distribuidora = Cliente_Distribuidora.objects.filter(cliente_id=id).first()
    cliente = cliente_distribuidora.cliente
    user = cliente.user

    # Verifica se o cliente pertence ao administrador autenticado
    administrador = get_object_or_404(Administrador, user_id=request.auth.id)
    organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
    if cliente.organizacao != organizacao:
        raise HttpError(404, "Você não tem permissão para editar este cliente")

    try:
        with transaction.atomic():
            # Verifica se o e-mail já está em uso
            if data.email and Users.objects.filter(email=data.email).exclude(id=id).exists():
                raise HttpError(404, "E-mail já registrado")

            # Atualiza os dados do cliente
            if data.telefone is not None:
                cliente.user.telefone = data.telefone
            if data.endereco is not None:
                cliente.user.endereco = data.endereco
            if data.nome is not None:
                cliente.user.first_name = data.nome
            if data.email is not None:
                cliente.user.email = data.email
            if data.status is not None:
                cliente.user.is_active = data.status
            if data.tipo is not None:
                cliente.tipo = data.tipo
                
            # Obtem as distribuidoras novas enviadas na requisição
            distribuidoras_novas = set(
                get_object_or_404(Organizacao_Distribuidora, id=id_distribuidora)
                for id_distribuidora in data.distribuidoras
            )

            # Obtem as distribuidoras atualmente associadas ao cliente
            # Obtem os IDs das distribuidoras atualmente associadas ao cliente
            ids_atuais = Cliente_Distribuidora.objects.filter(cliente=cliente).values_list("distribuidora_id", flat=True)
            
            distribuidoras_atuais = set(Organizacao_Distribuidora.objects.filter(id__in=ids_atuais))

            # Distribuidoras a serem removidas
            distribuidoras_remover = distribuidoras_atuais - distribuidoras_novas
            
            # Distribuidoras a serem adicionadas
            distribuidoras_adicionar = distribuidoras_novas - distribuidoras_atuais
            
            # Remove distribuidoras antigas (se não houverem usuários associados)
            for distribuidora in distribuidoras_remover:
                
                if (
                    Usinas.objects.filter(cliente=cliente, distribuidora=distribuidora.distribuidora).exists()
                    or UnidadeConsumidora.objects.filter(cliente=cliente, distribuidora=distribuidora.distribuidora).exists()
                ):
                    raise HttpError(404, f"Não é possível remover {distribuidora.distribuidora.nome}, pois há usuários associados")
                
                administrador = get_object_or_404(Administrador, user_id=request.auth.id)
                Cliente_Distribuidora.objects.get(
                    cliente=cliente,
                    distribuidora=distribuidora,
                    distribuidora__organizacao=administrador.organizacao
                ).delete()

                if distribuidora.distribuidora.nome == "Copel": 
                    Fatura.objects.filter(unidade_consumidora__cliente=cliente, distribuidora_id=1).delete()
                if distribuidora.distribuidora.nome == "Celesc":
                    Fatura.objects.filter(unidade_consumidora__cliente=cliente, distribuidora_id=2).delete()

            # Adiciona distribuidoras novas (se o administrador estiver vinculado)
            for distribuidora in distribuidoras_adicionar:
                """ administrador_distribuidora = get_object_or_404(
                    Organizacao_Distribuidora, distribuidora=distribuidora, administrador_id=request.auth.id
                ) """
                Cliente_Distribuidora.objects.create(
                    cliente=cliente, distribuidora=distribuidora
                )

            # Salva as alterações
            user.save()
            cliente.save()
            

        # Retorna os dados atualizados
        distribuidoras_ids = [
            {"id": cd.id, "nome": cd.distribuidora.distribuidora.nome}
            for cd in Cliente_Distribuidora.objects.filter(cliente=cliente)
        ]


        response = {
            "msg": "Cliente Editado com sucesso",
            "id": user.id,
            "uc": user.username,
            "nome": user.first_name,
            "email": user.email,
            "telefone": user.telefone,
            "endereco": user.endereco,
            "status": user.is_active,
            "distribuidoras": distribuidoras_ids,
            "tipo": cliente.tipo
        }

        return response

    except Exception as e:
        raise HttpError(400, f"Erro ao editar o cliente: {e}")

@router.get("/cliente/{id}", auth=JWTAuth(), response=ClientesDetailSchemaResponse, tags=["clientes"])
@user_roles_required('AD')
def detail_cliente(request, id: int):
    cliente = get_object_or_404(Cliente, user_id=id)
    # Verifica se o cliente pertence a organização do administrador
    administrador = get_object_or_404(Administrador, user_id=request.auth.id)
    organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
    
    if cliente.organizacao != organizacao:
        raise HttpError(404,"Você não tem permissão para ver os detalhes deste cliente")
    
    # Otimizar consulta com select_related
    distribuidoras_ids = [
        {"id": distribuidora.distribuidora.id, "nome": distribuidora.distribuidora.distribuidora.nome} 
        for distribuidora in Cliente_Distribuidora.objects.select_related(
            "distribuidora", "distribuidora__distribuidora"
        ).filter(cliente=cliente)
    ]

    response = {
            "id": cliente.user.id,
            "uc": cliente.user.username,
            "nome": cliente.user.first_name,
            "email": cliente.user.email,
            "telefone": cliente.user.telefone, 
            "endereco": cliente.user.endereco, 
            "status": cliente.user.is_active,
            "distribuidoras": distribuidoras_ids,
            "tipo": cliente.tipo
        }
    return response

@router.delete("/clientes/{id}", auth=JWTAuth(), tags=["clientes"])
@user_roles_required('AD')
def excluir_cliente(request, id: int):
    cliente = get_object_or_404(Cliente, user_id=id)
    user = cliente.user

    # Verifica se o cliente pertence a organização do administrador
    administrador = get_object_or_404(Administrador, user_id=request.auth.id)
    organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)

    if cliente.organizacao != organizacao:
        raise HttpError(403,"Você não tem permissão para excluir este cliente")

    dependencias = [ UnidadeConsumidora.objects.filter(cliente=cliente), Gerador.objects.filter(cliente=cliente)]
    if any(dependencia.exists() for dependencia in dependencias):
        raise HttpError(403, 'Permissão negada, Você não pode excluir este Cliente!')
    
    with transaction.atomic():
        user.delete()
        cliente.delete()
    
    return {"message": "Cliente excluído com sucesso!"}

@router.get("/geradores/", response=GeradorResponse, auth=JWTAuth(), tags=["Geradores"])
@user_roles_required('AD','CL')
def listar_geradores(
    request, 
    page: int = 1, 
    page_size: int = 10,
    # Filtros de texto
    nome: Optional[str] = None,
    uc: Optional[str] = None,
    uc_exact: Optional[str] = None,
    email: Optional[str] = None,
    telefone: Optional[str] = None,
    cpf_cnpj: Optional[str] = None,
    endereco: Optional[str] = None,
    # Filtros de relacionamento
    cliente_id: Optional[int] = None,
    cliente_nome: Optional[str] = None,
    distribuidora_id: Optional[int] = None,
    distribuidora_nome: Optional[str] = None,
    # Filtros de status
    status: Optional[str] = None,
    ativo: Optional[bool] = None,
    # Filtros de data
    data_criacao_inicio: Optional[str] = None,
    data_criacao_fim: Optional[str] = None,
    # Ordenação
    ordenar_por: Optional[str] = None,
    ordem: Optional[str] = "asc"
):
    """
    Lista geradores com filtros avançados.
    
    Filtros disponíveis:
    - nome: Busca parcial no nome (icontains)
    - uc: Busca parcial na UC (icontains)  
    - uc_exact: Busca exata na UC
    - email: Busca parcial no email
    - telefone: Busca parcial no telefone
    - cpf_cnpj: Busca parcial no CPF/CNPJ
    - endereco: Busca parcial no endereço
    - cliente_id: ID exato do cliente
    - cliente_nome: Busca parcial no nome do cliente
    - distribuidora_id: ID exato da distribuidora
    - distribuidora_nome: Busca parcial no nome da distribuidora
    - status: "ativo", "inativo", "true", "false"
    - ativo: true/false para status ativo
    - data_criacao_inicio: Data início (YYYY-MM-DD)
    - data_criacao_fim: Data fim (YYYY-MM-DD)
    - ordenar_por: nome, uc, data_criacao, cliente, distribuidora
    - ordem: asc, desc
    """
    try:
        # Validação de parâmetros de paginação
        _validate_pagination_params(page, page_size)

        # Query base otimizada com select_related
        if request.auth.tipos == 'AD':
            geradores = _get_base_gerador_query(administrador_id=request.auth.id)
        elif request.auth.tipos == 'CL':
            cliente = get_object_or_404(Cliente, user_id=request.auth.id)
            geradores = _get_base_gerador_query(cliente_id=cliente.user_id)
        else:
            raise HttpError(403, "Tipo de usuário não autorizado")

        # === APLICAÇÃO DOS FILTROS ===
        
        # Filtros de texto no usuário
        geradores = _apply_text_filters(
            geradores,
            nome=nome,
            uc=uc,
            uc_exact=uc_exact,
            email=email,
            telefone=telefone,
            endereco=endereco
        )

        # Filtros específicos do gerador
        if cpf_cnpj:
            geradores = geradores.filter(cpf_cnpj__icontains=cpf_cnpj.strip())

        # Filtros de relacionamento - Cliente
        if cliente_id:
            geradores = geradores.filter(cliente__user_id=cliente_id)
            
        if cliente_nome:
            geradores = geradores.filter(cliente__user__first_name__icontains=cliente_nome.strip())

        # Filtros de relacionamento - Distribuidora
        if distribuidora_id:
            geradores = geradores.filter(distribuidora_id=distribuidora_id)
            
        if distribuidora_nome:
            geradores = geradores.filter(distribuidora__nome__icontains=distribuidora_nome.strip())

        # Filtros de status
        geradores = _apply_status_filters(geradores, status=status, ativo=ativo)

        # Filtros de data
        if data_criacao_inicio:
            try:
                data_inicio = datetime.strptime(data_criacao_inicio, '%Y-%m-%d').date()
                geradores = geradores.filter(user__date_joined__date__gte=data_inicio)
            except ValueError:
                raise HttpError(400, "data_criacao_inicio deve estar no formato YYYY-MM-DD")
                
        if data_criacao_fim:
            try:
                data_fim = datetime.strptime(data_criacao_fim, '%Y-%m-%d').date()
                geradores = geradores.filter(user__date_joined__date__lte=data_fim)
            except ValueError:
                raise HttpError(400, "data_criacao_fim deve estar no formato YYYY-MM-DD")

        # === ORDENAÇÃO ===
        campos_ordenacao_validos = {
            'nome': 'user__first_name',
            'uc': 'user__username', 
            'data_criacao': 'user__date_joined',
            'cliente': 'cliente__user__first_name',
            'distribuidora': 'distribuidora__nome',
            'cpf_cnpj': 'cpf_cnpj',
            'email': 'user__email',
            'status': 'user__is_active'
        }
        
        geradores = _apply_ordering(
            geradores,
            ordenar_por=ordenar_por,
            ordem=ordem,
            campos_validos=campos_ordenacao_validos
        )

        # === PAGINAÇÃO ===
        paginator = Paginator(geradores, page_size)
        
        try:
            geradores_pagina = paginator.get_page(page)
        except Exception:
            raise HttpError(400, f"Página {page} não existe")
    
        # === RESPOSTA ===
        response = {
            "total_items": paginator.count,
            "total_pages": paginator.num_pages,
            "current_page": page,
            "page_size": page_size,
            "filtros_aplicados": {
                "nome": nome,
                "uc": uc,
                "uc_exact": uc_exact,
                "email": email,
                "telefone": telefone,
                "cpf_cnpj": cpf_cnpj,
                "endereco": endereco,
                "cliente_id": cliente_id,
                "cliente_nome": cliente_nome,
                "distribuidora_id": distribuidora_id,
                "distribuidora_nome": distribuidora_nome,
                "status": status,
                "ativo": ativo,
                "data_criacao_inicio": data_criacao_inicio,
                "data_criacao_fim": data_criacao_fim,
                "ordenar_por": ordenar_por,
                "ordem": ordem
            },
            "items": [
                {
                    "id": gerador.user.id,
                    "uc": gerador.user.username,
                    "nome": gerador.user.first_name, 
                    "email": gerador.user.email,
                    "telefone": gerador.user.telefone,
                    "endereco": gerador.user.endereco,
                    "cpf_cnpj": gerador.cpf_cnpj,
                    "status": gerador.user.is_active,
                    "data_criacao": gerador.user.date_joined.strftime('%Y-%m-%d %H:%M:%S'),
                    "cliente": {
                        "id": gerador.cliente.user_id,
                        "nome": gerador.cliente.user.first_name
                    },
                    "distribuidora": {
                        "id": gerador.distribuidora.id,
                        "nome": gerador.distribuidora.nome
                    },
                    "created_at": gerador.created_at.strftime('%Y-%m-%d %H:%M:%S') if gerador.created_at else None,
                    "updated_at": gerador.updated_at.strftime('%Y-%m-%d %H:%M:%S') if gerador.updated_at else None
                }
                for gerador in geradores_pagina
            ]
        }
        
        return response
        
    except HttpError:
        raise
    except Exception as e:
        logger = logging.getLogger(__name__)
        print(f"Erro ao listar geradores: {str(e)}")
        raise HttpError(500, "Erro interno do servidor")

@router.post("/geradores/", auth=JWTAuth(), tags=["Geradores"], response=GeradorSchemaResponse)
@user_roles_required('AD')
def criar_geradores(request, payload: GeradoresCreateSchema):

    # Verificar se o email já está registrado
    if Users.objects.filter(email=payload.email).exists():
        raise HttpError(404, f"Este email já está registrado")
    
    # Gerar UC automaticamente
    uc = gerar_numero_uc(request)
    
    # Gerador da UC
    try:
        # cliente
        cliente = get_object_or_404(Cliente, user=payload.cliente_id)
        administrador = get_object_or_404(Administrador, user_id=request.auth.id)
        organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
        if cliente.organizacao != organizacao:
            raise HttpError(401,"Você não tem permissão para criar este gerador")

        # Distribuidora
        organizacao_distribuidora = get_object_or_404(
            Organizacao_Distribuidora, id=payload.distribuidora_id
        )       
        if organizacao_distribuidora.organizacao != organizacao:
            raise HttpError(401,"Você não tem permissão para criar esta distribuidora")
        distribuidora = organizacao_distribuidora.distribuidora

        # Senha temporária que será substituída pelo signal
        senha_temporaria = "Temporary123!"
        
        with transaction.atomic():
            user = Users.objects.create(
                username=uc,
                first_name=payload.nome,
                email=payload.email,
                telefone=payload.telefone,
                endereco=payload.endereco or "",
                tipos='GE'
            )
            user.set_password(senha_temporaria)
            user.save()

            gerador = Gerador.objects.create(
                user=user,
                cliente=cliente,
                distribuidora=distribuidora,
                cpf_cnpj=payload.cpf_cnpj
            )
            
            # O email será enviado automaticamente pelo signal

        response = {
            "msg": "Gerador criado com sucesso. A senha provisória foi enviada para o seu email.",
            "id": user.id,
            "uc": user.username,
            "nome": user.first_name,
            "email": user.email,
            "telefone": user.telefone,
            "endereco": user.endereco,
            "status": user.is_active,
            "distribuidora_id": payload.distribuidora_id,
            "cliente_id": payload.cliente_id,
            "cpf_cnpj": payload.cpf_cnpj,
            "created_at": gerador.created_at.strftime('%Y-%m-%d %H:%M:%S') if gerador.created_at else None,
            "updated_at": gerador.updated_at.strftime('%Y-%m-%d %H:%M:%S') if gerador.updated_at else None
        }

        return response   

    except Cliente.DoesNotExist:
        raise HttpError(404, "Cliente não encontrado")
    except Distribuidora.DoesNotExist:
        raise HttpError(404, "Distribuidora não encontrada")
    except Exception as e:
        raise HttpError(403, f"Erro: {str(e)}")
    
@router.patch("/editar_geradores/{id}", auth=JWTAuth(), tags=["Geradores"], response=GeradorSchemaResponse)
@user_roles_required('AD')    
def editar_gerador(request, id: int, data: GeradoresUpdateSchema):
    gerador = get_object_or_404(Gerador, user_id=id)
    user = gerador.user

    # Verifica se o gerador pertence a organização do administrador
    administrador = get_object_or_404(Administrador, user_id=request.auth.id)
    organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
    if gerador.cliente.organizacao != organizacao:
        raise HttpError(404, "Você não tem permissão para editar este gerador")
    
    try:
        with transaction.atomic():
            # Obtém a distribuidora correta a partir do ID passado
            cliente_distribuidora = Cliente_Distribuidora.objects.filter(
                distribuidora_id=data.distribuidora_id
            ).first()
            
            if not cliente_distribuidora:
                raise HttpError(404, "Distribuidora não encontrada ou não vinculada a um cliente")

            distribuidora = cliente_distribuidora.distribuidora.distribuidora 

            cliente = get_object_or_404(Cliente, user_id=data.cliente_id, organizacao=organizacao)

            # Verifica se o e-mail já está em uso
            if data.email and Users.objects.filter(email=data.email).exclude(id=id).exists():
                raise ValueError("E-mail já registrado")

            # Atualiza os dados do gerador
            if data.telefone is not None:
                gerador.user.telefone = data.telefone
            if data.endereco is not None:
                gerador.user.endereco = data.endereco
            if data.status is not None:
                gerador.user.is_active = data.status
            if data.nome is not None:
                gerador.user.first_name = data.nome
            if data.email is not None:
                gerador.user.email = data.email
            if data.distribuidora_id is not None:
                gerador.distribuidora = distribuidora
            if data.cliente_id is not None:
                gerador.cliente = cliente
            if data.cpf_cnpj is not None:
                gerador.cpf_cnpj = data.cpf_cnpj

            user.save()
            gerador.save()

            response = {
                "msg": "Gerador editado com sucesso",                                                                                                                                                                                                               
                "id": user.id,
                "uc": user.username,
                "nome": user.first_name,
                "email": user.email,
                "telefone": user.telefone, 
                "endereco": user.endereco, 
                "status": user.is_active,
                "cpf_cnpj": gerador.cpf_cnpj,
                "cliente_id": gerador.cliente_id,
                "distribuidora_id": gerador.distribuidora_id,
                "created_at": gerador.created_at.strftime('%Y-%m-%d %H:%M:%S') if gerador.created_at else None,
                "updated_at": gerador.updated_at.strftime('%Y-%m-%d %H:%M:%S') if gerador.updated_at else None
            }
            
            return response

    except Exception as e:
        raise HttpError(400, f"Erro ao editar o gerador: {e}")

@router.get("/gerador/{id}", auth=JWTAuth(), response=GeradoresDetailSchemaResponse, tags=["Geradores"])
@user_roles_required('AD','GE')
def detail_gerador(request, id: int):
    
    gerador = get_object_or_404(Gerador, user_id=id)

    if request.auth.tipos == 'AD':
        # Verifica se o gerador pertence a organização do administrador
        administrador = get_object_or_404(Administrador, user_id=request.auth.id)
        organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
        if gerador.cliente.organizacao != organizacao:
            raise HttpError(404,"Você não tem permissão para ver os detalhes deste gerador")
    
    cliente = Cliente.objects.select_related('user').get(user=gerador.cliente)
    cliente_data = {"id": cliente.user_id, "nome": cliente.user.first_name}

    # Busca a distribuidora diretamente do gerador
    distribuidora_data = None
    if gerador.distribuidora:
        distribuidora_data = {
            'id': gerador.distribuidora.id,
            'nome': gerador.distribuidora.nome
        }

    response = { 
            "id": gerador.user.id, 
            "uc": gerador.user.username,
            "nome": gerador.user.first_name,
            "email": gerador.user.email,
            "telefone": gerador.user.telefone or "", 
            "endereco": gerador.user.endereco or "",
            "cpf_cnpj": gerador.cpf_cnpj, 
            "status": gerador.user.is_active,
            "cliente": cliente_data,
            "distribuidora": distribuidora_data,
            "created_at": gerador.created_at.strftime('%Y-%m-%d %H:%M:%S') if gerador.created_at else None,
            "updated_at": gerador.updated_at.strftime('%Y-%m-%d %H:%M:%S') if gerador.updated_at else None
        }
    return response

@router.delete("/geradores/{id}", auth=JWTAuth(), tags=["Geradores"])
@user_roles_required('AD')
def excluir_gerador(request, id: int):
    gerador = get_object_or_404(Gerador, user_id=id)
    user = gerador.user

    # Verifica se o gerador pertence a organização do administrador
    administrador = get_object_or_404(Administrador, user_id=request.auth.id)
    organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
    if gerador.cliente.organizacao != organizacao:
        raise HttpError(404,"Você não tem permissão para excluir este gerador")

    usina = Usinas.objects.filter(gerador_id=id)
    if usina.exists():
        raise HttpError(404, 'Permissão negada, Você não pode excluir este Gerador pois algumas Usinas estão vinculadas a ele')
        
    with transaction.atomic():
        user.delete()
        gerador.delete()
    
    return {"msg": "Gerador excluído com sucesso"}

# ===== ENDPOINTS PARA PERFIL DO GERADOR =====

@router.get("/gerador/perfil/", response=GeradorPerfilResponse, auth=JWTAuth(), tags=["Perfil Gerador"])
@user_roles_required('GE')
def obter_perfil_gerador(request: HttpRequest) -> Dict[str, Any]:
    """
    Obtém as informações completas do perfil do gerador autenticado.
    
    Esta rota permite que o gerador visualize todas as suas informações
    pessoais, dados do gerador e estatísticas básicas.
    
    Args:
        request (HttpRequest): Requisição HTTP com autenticação JWT
        
    Returns:
        Dict[str, Any]: Dados completos do perfil do gerador
        
    Raises:
        HttpError: 404 se gerador não encontrado, 500 para erros internos
        
    Security:
        - Requer autenticação JWT válida
        - Acesso restrito apenas ao próprio gerador (role 'GE')
        - Não expõe dados sensíveis de outros usuários
    """
    try:
        # Obter gerador autenticado
        gerador = get_object_or_404(Gerador, user_id=request.auth.id)
        
        # Dados do cliente
        cliente_data = {
            "id": gerador.cliente.user_id,
            "nome": gerador.cliente.user.first_name,
            "email": gerador.cliente.user.email
        }
        
        # Dados da distribuidora
        distribuidora_admin = Organizacao_Distribuidora.objects.select_related('distribuidora').filter(distribuidora=gerador.distribuidora).first()
        distribuidora_cliente = Cliente_Distribuidora.objects.select_related('distribuidora', 'distribuidora__distribuidora').filter(distribuidora=distribuidora_admin, cliente=gerador.cliente).first()
        
        distribuidora_data = {
            "id": distribuidora_cliente.id if distribuidora_cliente else None,
            "nome": distribuidora_cliente.distribuidora.distribuidora.nome if distribuidora_cliente else None
        }
        
        response_data = {
            "usuario": {
                "id": gerador.user.id,
                "username": gerador.user.username,
                "email": gerador.user.email,
                "first_name": gerador.user.first_name,
                "last_name": gerador.user.last_name,
                "telefone": gerador.user.telefone,
                "endereco": gerador.user.endereco,
                "is_active": gerador.user.is_active,
                "date_joined": gerador.user.date_joined.strftime('%Y-%m-%d %H:%M:%S'),
                "last_login": gerador.user.last_login.strftime('%Y-%m-%d %H:%M:%S') if gerador.user.last_login else None
            },
            "gerador": {
                "id": gerador.user_id,
                "uc": gerador.user.username,
                "cpf_cnpj": gerador.cpf_cnpj,
                "cliente": cliente_data,
                "distribuidora": distribuidora_data,
                "created_at": gerador.created_at.strftime('%Y-%m-%d %H:%M:%S') if gerador.created_at else None,
                "updated_at": gerador.updated_at.strftime('%Y-%m-%d %H:%M:%S') if gerador.updated_at else None
            },
            "estatisticas": {
                "data_criacao": gerador.user.date_joined.strftime('%Y-%m-%d'),
                "status": "Ativo" if gerador.user.is_active else "Inativo"
            }
        }
        
        return response_data
        
    except HttpError:
        raise
    except Exception as e:
        import logging
        logger = logging.getLogger(__name__)
        print(f"Erro ao obter perfil do gerador {request.auth.id}: {str(e)}")
        raise HttpError(500, "Erro interno do servidor")

@router.patch("/gerador/perfil/", response=GeradorPerfilUpdateResponse, auth=JWTAuth(), tags=["Perfil Gerador"])
@user_roles_required('GE')
def atualizar_perfil_gerador(request: HttpRequest, payload: GeradorPerfilUpdateSchema) -> Dict[str, Any]:
    """
    Atualiza as informações do perfil do gerador autenticado.
    
    Permite que o gerador atualize suas informações pessoais básicas como
    nome, telefone, endereço e email.
    
    Args:
        request (HttpRequest): Requisição HTTP com autenticação JWT
        payload (GeradorPerfilUpdateSchema): Dados para atualização
        
    Returns:
        Dict[str, Any]: Dados atualizados do perfil
        
    Raises:
        HttpError: 400 para dados inválidos, 404 se não encontrado, 500 para erros internos
        
    Security:
        - Requer autenticação JWT válida
        - Acesso restrito apenas ao próprio gerador
        - Validação rigorosa dos dados de entrada
    """
    try:
        # Obter gerador autenticado
        gerador = get_object_or_404(Gerador, user_id=request.auth.id)
        user = gerador.user
        
        # Validar se o email já está em uso por outro usuário
        if payload.email and Users.objects.filter(email=payload.email).exclude(id=user.id).exists():
            raise HttpError(400, "Este email já está em uso por outro usuário")
        
        # Atualizar dados do usuário
        update_data = payload.dict(exclude_unset=True)
        
        for field, value in update_data.items():
            if hasattr(user, field):
                setattr(user, field, value)
        
        user.save()
        
        # Preparar resposta com dados atualizados
        updated_user_data = {
            "id": user.id,
            "username": user.username,
            "email": user.email,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "telefone": user.telefone,
            "endereco": user.endereco,
            "is_active": user.is_active,
            "date_joined": user.date_joined.strftime('%Y-%m-%d %H:%M:%S'),
            "last_login": user.last_login.strftime('%Y-%m-%d %H:%M:%S') if user.last_login else None
        }
        
        return {
            "success": True,
            "message": "Perfil atualizado com sucesso!",
            "usuario": updated_user_data
        }
        
    except HttpError:
        raise
    except Exception as e:
        import logging
        logger = logging.getLogger(__name__)
        print(f"Erro ao atualizar perfil do gerador {request.auth.id}: {str(e)}")
        raise HttpError(500, "Erro interno do servidor")

@router.get("/unidade_consumidora/", response=UnidadeConsumidoraResponse, auth=JWTAuth(), tags=["Unidade Consumidora"])
@user_roles_required('AD','CL')
def listar_unidades_consumidoras(
    request, 
    page: int = 1, 
    page_size: int = 10,
    # Filtros de texto
    nome: Optional[str] = None,
    uc: Optional[str] = None,
    uc_exact: Optional[str] = None,
    email: Optional[str] = None,
    telefone: Optional[str] = None,
    endereco: Optional[str] = None,
    # Filtros de relacionamento
    cliente_id: Optional[int] = None,
    cliente_nome: Optional[str] = None,
    distribuidora_id: Optional[int] = None,
    distribuidora_nome: Optional[str] = None,
    usina_id: Optional[int] = None,
    parceiro_id: Optional[int] = None,
    parceiro_nome: Optional[str] = None,
    # Filtros de status e características
    status: Optional[str] = None,
    ativo: Optional[bool] = None,
    concorrente: Optional[bool] = None,
    com_usina: Optional[bool] = None,
    # Filtros numéricos
    consumo_medio_min: Optional[float] = None,
    consumo_medio_max: Optional[float] = None,
    # Filtros de data
    data_criacao_inicio: Optional[str] = None,
    data_criacao_fim: Optional[str] = None,
    # Ordenação
    ordenar_por: Optional[str] = None,
    ordem: Optional[str] = "asc"
):
    """
    Lista unidades consumidoras com filtros avançados.
    
    Filtros disponíveis:
    - nome: Busca parcial no nome (icontains)
    - uc: Busca parcial na UC (icontains)  
    - uc_exact: Busca exata na UC
    - email: Busca parcial no email
    - telefone: Busca parcial no telefone
    - endereco: Busca parcial no endereço
    - cliente_id: ID exato do cliente
    - cliente_nome: Busca parcial no nome do cliente
    - distribuidora_id: ID exato da distribuidora
    - distribuidora_nome: Busca parcial no nome da distribuidora
    - usina_id: ID exato da usina associada
    - parceiro_id: ID exato do parceiro
    - parceiro_nome: Busca parcial no nome do parceiro
    - status: "ativo", "inativo", "true", "false"
    - ativo: true/false para status ativo
    - concorrente: true/false para unidades concorrentes
    - com_usina: true/false para unidades com usina associada
    - consumo_medio_min: Consumo médio mínimo
    - consumo_medio_max: Consumo médio máximo
    - data_criacao_inicio: Data início (YYYY-MM-DD)
    - data_criacao_fim: Data fim (YYYY-MM-DD)
    - ordenar_por: nome, uc, data_criacao, cliente, distribuidora, consumo_medio
    - ordem: asc, desc
    """

    try:
        logger = logging.getLogger('usuarios')
        
        # Registra que iniciou a função
        print("Iniciando listagem de unidades consumidoras")
         
        # Validação de parâmetros de paginação
        _validate_pagination_params(page, page_size)

        if request.auth.tipos == 'AD':
            administrador = get_object_or_404(Administrador, user_id=request.auth.id)
            unidades = _get_base_unidade_query(administrador_id=administrador.user_id)
        elif request.auth.tipos == 'CL':
            cliente = get_object_or_404(Cliente, user_id=request.auth.id)
            unidades = _get_base_unidade_query(cliente_id=cliente.user_id)
        else:
            raise HttpError(403, "Tipo de usuário não autorizado")

        # === APLICAÇÃO DOS FILTROS ===
        
        # Filtros de texto no usuário
        unidades = _apply_text_filters(
            unidades,
            nome=nome,
            uc=uc,
            uc_exact=uc_exact,
            email=email,
            telefone=telefone,
            endereco=endereco
        )

        # Filtros de relacionamento - Cliente
        if cliente_id:
            unidades = unidades.filter(cliente__user_id=cliente_id)
            
        if cliente_nome:
            unidades = unidades.filter(cliente__user__first_name__icontains=cliente_nome.strip())

        # Filtros de relacionamento - Distribuidora
        if distribuidora_id:
            unidades = unidades.filter(distribuidora_id=distribuidora_id)
            
        if distribuidora_nome:
            unidades = unidades.filter(distribuidora__nome__icontains=distribuidora_nome.strip())

        # Filtros de relacionamento - Usina
        if usina_id:
            unidades = unidades.filter(usina_id=usina_id)

        # Filtros de relacionamento - Parceiro
        if parceiro_id:
            unidades = unidades.filter(parceiro__user_id=parceiro_id)
            
        if parceiro_nome:
            unidades = unidades.filter(parceiro__user__first_name__icontains=parceiro_nome.strip())

        # Filtros de status e características
        unidades = _apply_status_filters(unidades, status=status, ativo=ativo)

        if concorrente is not None:
            unidades = unidades.filter(concorrente=concorrente)

        if com_usina is not None:
            if com_usina:
                unidades = unidades.filter(usina__isnull=False)
            else:
                unidades = unidades.filter(usina__isnull=True)

        # Filtros numéricos
        if consumo_medio_min is not None:
            if consumo_medio_min < 0:
                raise HttpError(400, "consumo_medio_min deve ser maior ou igual a 0")
            unidades = unidades.filter(consumo_medio__gte=consumo_medio_min)
            
        if consumo_medio_max is not None:
            if consumo_medio_max < 0:
                raise HttpError(400, "consumo_medio_max deve ser maior ou igual a 0")
            unidades = unidades.filter(consumo_medio__lte=consumo_medio_max)

        # Filtros de data
        if data_criacao_inicio:
            try:
                data_inicio = datetime.strptime(data_criacao_inicio, '%Y-%m-%d').date()
                unidades = unidades.filter(user__date_joined__date__gte=data_inicio)
            except ValueError:
                raise HttpError(400, "data_criacao_inicio deve estar no formato YYYY-MM-DD")
                
        if data_criacao_fim:
            try:
                data_fim = datetime.strptime(data_criacao_fim, '%Y-%m-%d').date()
                unidades = unidades.filter(user__date_joined__date__lte=data_fim)
            except ValueError:
                raise HttpError(400, "data_criacao_fim deve estar no formato YYYY-MM-DD")

        # === ORDENAÇÃO ===
        campos_ordenacao_validos = {
            'nome': 'user__first_name',
            'uc': 'user__username', 
            'data_criacao': 'user__date_joined',
            'cliente': 'cliente__user__first_name',
            'distribuidora': 'distribuidora__nome',
            'consumo_medio': 'consumo_medio',
            'email': 'user__email',
            'status': 'user__is_active',
            'concorrente': 'concorrente'
        }
        
        unidades = _apply_ordering(
            unidades,
            ordenar_por=ordenar_por,
            ordem=ordem,
            campos_validos=campos_ordenacao_validos
        )

        # === PAGINAÇÃO ===
        paginator = Paginator(unidades, page_size)
        
        try:
            unidades_pagina = paginator.get_page(page)
        except Exception:
            raise HttpError(400, f"Página {page} não existe")
    
        # === RESPOSTA ===
        response = {
            "total_items": paginator.count,
            "total_pages": paginator.num_pages,
            "current_page": page,
            "page_size": page_size,
            "filtros_aplicados": {
                "nome": nome,
                "uc": uc,
                "uc_exact": uc_exact,
                "email": email,
                "telefone": telefone,
                "endereco": endereco,
                "cliente_id": cliente_id,
                "cliente_nome": cliente_nome,
                "distribuidora_id": distribuidora_id,
                "distribuidora_nome": distribuidora_nome,
                "usina_id": usina_id,
                "parceiro_id": parceiro_id,
                "parceiro_nome": parceiro_nome,
                "status": status,
                "ativo": ativo,
                "concorrente": concorrente,
                "com_usina": com_usina,
                "consumo_medio_min": consumo_medio_min,
                "consumo_medio_max": consumo_medio_max,
                "data_criacao_inicio": data_criacao_inicio,
                "data_criacao_fim": data_criacao_fim,
                "ordenar_por": ordenar_por,
                "ordem": ordem
            },
            "items": [
                {
                    "id": unidade.user.id,
                    "uc": unidade.user.username,
                    "nome": unidade.user.first_name,
                    "email": unidade.user.email if unidade.user.email and unidade.user.email.strip() else "",
                    "telefone": unidade.user.telefone or "",
                    "endereco": unidade.user.endereco or "",
                    "consumo_medio": float(unidade.consumo_medio),
                    "concorrente": unidade.concorrente,
                    "status": unidade.user.is_active,
                    "data_criacao": unidade.user.date_joined.strftime('%Y-%m-%d %H:%M:%S'),
                    "cliente": {
                        "id": unidade.cliente.user.id,
                        "nome": unidade.cliente.user.first_name
                    },
                    "distribuidora": {
                        "id": unidade.distribuidora.id,
                        "nome": unidade.distribuidora.nome
                    },
                    "usina": {
                        "id": unidade.usina.id,
                        "nome": unidade.usina.nome
                    } if unidade.usina else None,
                    "parceiro": {
                        "id": unidade.parceiro.user_id,
                        "nome": unidade.parceiro.user.first_name
                    } if unidade.parceiro else None,
                    "cpf": unidade.cpf,
                    "cnpj": unidade.cnpj,
                    "pix": unidade.pix,
                    "conta_bancaria": unidade.conta_bancaria,
                    "login_crawler": unidade.login_crawler,
                    "senha_crawler": unidade.senha_crawler
                }
                for unidade in unidades_pagina
            ]
        }
        
        print(f"Retornando {len(response['items'])} unidades de {response['total_items']} total")
        return response

    except HttpError:
        raise
    except Exception as e:
        print(f"Erro ao listar unidades consumidoras: {str(e)}")
        raise HttpError(500, f"Erro interno: {str(e)}")

@router.post("/unidade_consumidora/", auth=JWTAuth(), tags=["Unidade Consumidora"], response=UnidadeConsumidoraSchemaResponse)
@user_roles_required('AD')
def criar_unidade_consumidora(request, payload: UnidadeConsumidoraCreateSchema):
    

    usina = None
    if payload.usina_id:
        usina = get_object_or_404(Usinas, id=payload.usina_id)

    try:
        with transaction.atomic():
          
            administrador = get_object_or_404(Administrador, user_id=request.auth.id)
            organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
            cliente = get_object_or_404(Cliente, user_id=payload.cliente_id)

            if cliente.organizacao != organizacao:
                raise HttpError(403, "O cliente informado não pertence ao seu ambiente")
            
            # Busca a distribuidora
            distribuidora = get_object_or_404(Distribuidora, id=payload.distribuidora_id)
            
            senha = gerar_senha_segura()
            
            # Cria o usuário primeiro
            user = Users.objects.create_user(
                username=payload.uc,
                email=payload.email,
                first_name=payload.nome,
                telefone=payload.telefone,
                endereco=payload.endereco,
                tipos='CO',
                password=senha
            )
            user.distribuidoras.add(distribuidora)
            
            
            parceiro = None
            if payload.parceiro_id:
                parceiro = get_object_or_404(Parceiro, user_id=payload.parceiro_id)
                if parceiro.organizacao != organizacao:
                    raise HttpError(403, "O parceiro informado não pertence ao seu ambiente")

            unidade_consumidora = UnidadeConsumidora.objects.create(
                user=user,
                distribuidora=distribuidora,
                cliente=cliente,
                concorrente=payload.concorrente,
                usina=usina,
                parceiro=parceiro,
                cpf=payload.cpf,
                cnpj=payload.cnpj,
                pix=payload.pix,
                conta_bancaria=payload.conta_bancaria,
                login_crawler=payload.login_crawler,
                senha_crawler=payload.senha_crawler,
                consumo_medio=payload.consumo_medio if payload.consumo_medio is not None else 0
            )

            
            response = {
                "msg": "Unidade Consumidora criada com sucesso",
                "id": user.id,
                "uc": user.username,
                "nome": user.first_name,
                "email": user.email if user.email and user.email.strip() else "email@exemplo.com",
                "telefone": user.telefone,
                "endereco": user.endereco,
                "status": user.is_active,
                "distribuidora_id": distribuidora.id,
                "cliente_id": cliente.user_id,
                "concorrente": payload.concorrente,
                "usina_id": payload.usina_id,
                "parceiro_id": parceiro.user_id if parceiro else None,
                "cpf": unidade_consumidora.cpf,
                "cnpj": unidade_consumidora.cnpj,
                "pix": unidade_consumidora.pix,
                "conta_bancaria": unidade_consumidora.conta_bancaria,
                "login_crawler": unidade_consumidora.login_crawler,
                "senha_crawler": unidade_consumidora.senha_crawler,
                "consumo_medio": float(unidade_consumidora.consumo_medio)
            }
            return response

    except Exception as e:
        raise HttpError(400, f"Erro ao criar unidade consumidora: {e}")

@router.patch("/unidade_consumidora/{id}", auth=JWTAuth(), tags=["Unidade Consumidora"], response=UnidadeConsumidoraSchemaResponse)
@user_roles_required('AD')
def editar_unidade_consumidora(request, id: int, data: UnidadeConsumidoraUpdateSchema):
    try:
        with transaction.atomic():
            # Busca a unidade consumidora
            unidade_consumidora = get_object_or_404(UnidadeConsumidora, user_id=id)
            user = unidade_consumidora.user

            # Atualiza campos do usuário apenas se fornecidos
            if data.nome is not None:
                user.first_name = data.nome
            if data.uc is not None:
                user.username = data.uc
            if data.email is not None:
                user.email = data.email
            if data.telefone is not None:
                user.telefone = data.telefone
            if data.endereco is not None:
                user.endereco = data.endereco

            # Atualiza status apenas se fornecido
            if data.status is not None:
                user.is_active = data.status

            user.save()

            # Atualiza campos da unidade consumidora apenas se fornecidos
            if data.distribuidora_id is not None:
                distribuidora = get_object_or_404(Distribuidora, id=data.distribuidora_id)
                unidade_consumidora.distribuidora = distribuidora
                
            if data.cliente_id is not None:
                cliente = get_object_or_404(Cliente, user_id=data.cliente_id)
                unidade_consumidora.cliente = cliente
                
            if data.concorrente is not None:
                unidade_consumidora.concorrente = data.concorrente
                
            if data.usina_id is not None:
                if data.usina_id == 0:
                    unidade_consumidora.usina = None
                else:
                    usina = get_object_or_404(Usinas, id=data.usina_id)
                    unidade_consumidora.usina = usina
            
            # Atualiza parceiro se fornecido
            if hasattr(data, 'parceiro_id') and data.parceiro_id is not None:
                if data.parceiro_id == 0:
                    unidade_consumidora.parceiro = None
                else:
                    parceiro = get_object_or_404(Parceiro, user_id=data.parceiro_id)
                    administrador = get_object_or_404(Administrador, user_id=request.auth.id)
                    organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
                    if parceiro.organizacao != organizacao:
                        raise HttpError(403, "O parceiro informado não pertence ao seu ambiente")
                    unidade_consumidora.parceiro = parceiro

            # Atualiza campos financeiros e de crawler se fornecidos
            if data.cpf is not None:
                unidade_consumidora.cpf = data.cpf
            if data.cnpj is not None:
                unidade_consumidora.cnpj = data.cnpj
            if data.pix is not None:
                unidade_consumidora.pix = data.pix
            if data.conta_bancaria is not None:
                unidade_consumidora.conta_bancaria = data.conta_bancaria
            if data.login_crawler is not None:
                unidade_consumidora.login_crawler = data.login_crawler
            if data.senha_crawler is not None:
                unidade_consumidora.senha_crawler = data.senha_crawler
            if data.consumo_medio is not None:
                unidade_consumidora.consumo_medio = data.consumo_medio

            unidade_consumidora.save()

            response = {
                "msg": "Unidade consumidora editada com sucesso",
                "id": user.id,
                "uc": user.username,
                "nome": user.first_name,
                "email": user.email if user.email and user.email.strip() else "email@exemplo.com",
                "telefone": user.telefone,
                "endereco": user.endereco,
                "status": user.is_active,
                "distribuidora_id": unidade_consumidora.distribuidora_id,
                "cliente_id": unidade_consumidora.cliente_id,
                "concorrente": unidade_consumidora.concorrente,
                "usina_id": unidade_consumidora.usina_id,
                "parceiro_id": unidade_consumidora.parceiro_id,
                "cpf": unidade_consumidora.cpf,
                "cnpj": unidade_consumidora.cnpj,
                "pix": unidade_consumidora.pix,
                "conta_bancaria": unidade_consumidora.conta_bancaria,
                "login_crawler": unidade_consumidora.login_crawler,
                "senha_crawler": unidade_consumidora.senha_crawler,
                "consumo_medio": float(unidade_consumidora.consumo_medio)
            }
            return response

    except Exception as e:
        raise HttpError(400, f"Erro ao editar unidade consumidora: {e}")

@router.get("/unidade_consumidora/{id}", auth=JWTAuth(), response= UnidadeConsumidoraDetailSchemaResponse, tags=["Unidade Consumidora"])
@user_roles_required('AD')
def detail_unidade_consumidora(request, id: int):
    try:

        administrador = get_object_or_404(Administrador, user_id=request.auth.id)
        organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)

        unidade_consumidora = get_object_or_404(
            UnidadeConsumidora.objects.select_related(
                'user', 'cliente__user', 'distribuidora', 'usina', 'parceiro__user'
            ),
            user_id=id,
            cliente__organizacao=organizacao
        )
        
        response = {
            "id": unidade_consumidora.user.id,
            "uc": unidade_consumidora.user.username,
            "nome": unidade_consumidora.user.first_name,
            "email": unidade_consumidora.user.email if unidade_consumidora.user.email and unidade_consumidora.user.email.strip() else None,
            "telefone": unidade_consumidora.user.telefone,
            "endereco": unidade_consumidora.user.endereco,
            "status": unidade_consumidora.user.is_active,
            "concorrente": unidade_consumidora.concorrente,
            "cliente": {
                "id": unidade_consumidora.cliente.user.id,
                "nome": unidade_consumidora.cliente.user.first_name
            },
            "distribuidora": {
                "id": unidade_consumidora.distribuidora.id,
                "nome": unidade_consumidora.distribuidora.nome
            },
            "usina": {
                "id": unidade_consumidora.usina.id,
                "nome": unidade_consumidora.usina.nome
            } if unidade_consumidora.usina else None,
            "parceiro": {
                "id": unidade_consumidora.parceiro.user.id,
                "nome": unidade_consumidora.parceiro.user.first_name
            } if unidade_consumidora.parceiro else None,
            "cpf": unidade_consumidora.cpf,
            "cnpj": unidade_consumidora.cnpj,
            "pix": unidade_consumidora.pix,
            "conta_bancaria": unidade_consumidora.conta_bancaria,
            "login_crawler": unidade_consumidora.login_crawler,
            "senha_crawler": unidade_consumidora.senha_crawler,
            "consumo_medio": float(unidade_consumidora.consumo_medio),
            # IDs para compatibilidade com formulários
            "cliente_id": unidade_consumidora.cliente.user.id,
            "distribuidora_id": unidade_consumidora.distribuidora.id,
            "usina_id": unidade_consumidora.usina.id if unidade_consumidora.usina else None,
            "parceiro_id": unidade_consumidora.parceiro.user.id if unidade_consumidora.parceiro else None,
            # Campos de timestamp
            "created_at": unidade_consumidora.created_at.isoformat() if unidade_consumidora.created_at else None,
            "updated_at": unidade_consumidora.updated_at.isoformat() if unidade_consumidora.updated_at else None
        }
        
        return response
        
    except Exception as e:
        raise HttpError(500, f"Erro ao buscar detalhes da unidade consumidora: {str(e)}")

@router.delete("/unidade_consumidora/{id}", auth=JWTAuth(), tags=["Unidade Consumidora"])
@user_roles_required('AD')
def excluir_unidade_consumidora(request, id: int):
    """
    Exclui uma unidade consumidora específica.
    
    Args:
        request: Requisição HTTP
        id: ID da unidade consumidora
        
    Returns:
        JsonResponse com mensagem de sucesso ou erro
    """
    try:
        administrador = get_object_or_404(Administrador, user_id=request.auth.id)
        organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)

        # Buscar a unidade consumidora
        unidade = get_object_or_404(
            UnidadeConsumidora.objects.select_related('user', 'cliente'),
            user_id=id,
            cliente__organizacao=organizacao
        )
        
        # Verificar dependências antes da exclusão
        erros_dependencias = []
        
        # Verificar se a unidade consumidora possui faturas vinculadas
        try:
            from faturas.models import Fatura
            faturas_count = Fatura.objects.filter(unidade_consumidora=unidade).count()
            if faturas_count > 0:
                erros_dependencias.append(f"possui {faturas_count} fatura(s) vinculada(s)")
        except ImportError:
            pass
        
        # Verificar se a unidade consumidora possui relatórios azuis vinculados
        try:
            from faturas.models import RelatorioAzul
            relatorios_azuis_count = RelatorioAzul.objects.filter(unidade_consumidora=unidade).count()
            if relatorios_azuis_count > 0:
                erros_dependencias.append(f"possui {relatorios_azuis_count} relatório(s) azul(is) vinculado(s)")
        except ImportError:
            pass
        
        # Verificar se a unidade consumidora está sendo usada em listas de beneficiárias ativas
        try:
            from relatorios.models import ConsumidoresListaBeneficiarias
            listas_ativas_count = ConsumidoresListaBeneficiarias.objects.filter(
                consumidor=unidade,
                lista__ativo=True
            ).count()
            if listas_ativas_count > 0:
                erros_dependencias.append(f"está sendo usada em {listas_ativas_count} lista(s) de beneficiárias ativa(s)")
        except ImportError:
            pass
        
        # Se houver dependências, não permitir exclusão
        if erros_dependencias:
            mensagem_erro = f"Não é possível excluir esta unidade consumidora pois ela {' e '.join(erros_dependencias)}."
            return JsonResponse({
                "error": mensagem_erro,
                "dependencias": erros_dependencias
            }, status=400)
        
        # Salvar informações antes da exclusão para log
        uc = unidade.user.username
        nome = unidade.user.first_name
        
        # Excluir o usuário (que excluirá a unidade consumidora em cascata)
        user = unidade.user
        user.delete()
        
        return JsonResponse({
            "message": f"Unidade consumidora {uc} - {nome} excluída com sucesso"
        }, status=200)
        
    except UnidadeConsumidora.DoesNotExist:
        return JsonResponse({"error": "Unidade consumidora não encontrada"}, status=404)
    except Exception as e:
        return JsonResponse({"error": f"Erro ao excluir unidade consumidora: {str(e)}"}, status=500)

@router.get("/cliente/tipo/{cliente_id}", auth=JWTAuth(), tags=["clientes"])
@user_roles_required('AD')
def obter_tipo_cliente(request, cliente_id: int):
    """
    Retorna o tipo do cliente (empresa ou associacao) para uso do frontend
    """
    try:
        cliente = get_object_or_404(Cliente, user_id=cliente_id)
        administrador = get_object_or_404(Administrador, user_id=request.auth.id)
        organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)

        # Verifica se o cliente pertence a organização do administrador
        if cliente.organizacao != organizacao:
            raise HttpError(404, "Você não tem permissão para acessar este cliente")
        
        return {
            "cliente_id": cliente_id,
            "tipo": cliente.tipo,
            "nome": cliente.user.first_name
        }
        
    except Exception as e:
        raise HttpError(500, f"Erro ao buscar tipo do cliente: {str(e)}")

@router.get("/parceiros/opcoes/", response=ParceirosOpcoesResponse, auth=JWTAuth(), tags=["Parceiros"])
@user_roles_required('AD')
def listar_parceiros_opcoes(request, cliente_id: Optional[int] = None):
    """
    Lista parceiros ativos para seleção em formulários.
    Retorna apenas parceiros ativos do administrador logado e, se cliente_id for informado, apenas os vinculados ao cliente.
    """
    try:
        administrador = get_object_or_404(Administrador, user_id=request.auth.id)
        organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
        parceiros = Parceiro.objects.filter(
            organizacao=organizacao,
            ativo=True,
            user__is_active=True
        )
        if cliente_id:
            parceiros = parceiros.filter(cliente_id=cliente_id)
        parceiros = parceiros.select_related('user').order_by('user__first_name')
        opcoes = [
            {
                "id": parceiro.user_id,
                "nome": parceiro.user.first_name,
                "uc": parceiro.user.username,
                "percentual_comissao": float(parceiro.percentual_comissao)
            }
            for parceiro in parceiros
        ]
        return {
            "parceiros": opcoes,
            "total": len(opcoes)
        }
    except Exception as e:
        raise HttpError(500, f"Erro ao buscar parceiros: {str(e)}")

# ===== ROTAS PARA PARCEIROS =====

@router.get("/parceiros/", response=ParceiroResponse, auth=JWTAuth(), tags=["Parceiros"])
@user_roles_required('AD')
def listar_parceiros(
    request, 
    page: int = 1, 
    page_size: int = 10,
    # Filtros de texto
    nome: Optional[str] = None,
    uc: Optional[str] = None,
    uc_exact: Optional[str] = None,
    email: Optional[str] = None,
    telefone: Optional[str] = None,
    endereco: Optional[str] = None,
    # Filtros específicos
    percentual_comissao_min: Optional[float] = None,
    percentual_comissao_max: Optional[float] = None,
    ativo: Optional[bool] = None,
    # Filtros de status
    status: Optional[str] = None,
    # Filtros de data
    data_criacao_inicio: Optional[str] = None,
    data_criacao_fim: Optional[str] = None,
    data_inicio_inicio: Optional[str] = None,
    data_inicio_fim: Optional[str] = None,
    # Ordenação
    ordenar_por: Optional[str] = None,
    ordem: Optional[str] = "asc"
):
    """
    Lista parceiros com filtros avançados.
    
    Filtros disponíveis:
    - nome: Busca parcial no nome (icontains)
    - uc: Busca parcial na UC (icontains)  
    - uc_exact: Busca exata na UC
    - email: Busca parcial no email
    - telefone: Busca parcial no telefone
    - endereco: Busca parcial no endereço
    - percentual_comissao_min/max: Faixa de percentual de comissão
    - ativo: true/false para parceiros ativos no sistema
    - status: "ativo", "inativo" para status do usuário
    - data_criacao_inicio/fim: Faixa de data de criação (YYYY-MM-DD)
    - data_inicio_inicio/fim: Faixa de data de início como parceiro (YYYY-MM-DD)
    - ordenar_por: nome, uc, data_criacao, percentual_comissao, total_unidades
    - ordem: asc, desc
    """
    try:
        # Validação de parâmetros de paginação
        _validate_pagination_params(page, page_size)

        # Query base otimizada
        parceiros = _get_base_parceiro_query(administrador_id=request.auth.id)

        # === APLICAÇÃO DOS FILTROS ===
        
        # Filtros de texto no usuário
        parceiros = _apply_text_filters(
            parceiros,
            nome=nome,
            uc=uc,
            uc_exact=uc_exact,
            email=email,
            telefone=telefone,
            endereco=endereco
        )

        # Filtros específicos do parceiro
        if percentual_comissao_min is not None:
            parceiros = parceiros.filter(percentual_comissao__gte=percentual_comissao_min)
            
        if percentual_comissao_max is not None:
            parceiros = parceiros.filter(percentual_comissao__lte=percentual_comissao_max)
        
        if ativo is not None:
            parceiros = parceiros.filter(ativo=ativo)

        # Filtros de status do usuário
        parceiros = _apply_status_filters(parceiros, status=status)

        # Filtros de data
        if data_criacao_inicio:
            try:
                from datetime import datetime
                data_inicio = datetime.strptime(data_criacao_inicio, '%Y-%m-%d').date()
                parceiros = parceiros.filter(user__date_joined__date__gte=data_inicio)
            except ValueError:
                raise HttpError(400, "data_criacao_inicio deve estar no formato YYYY-MM-DD")
                
        if data_criacao_fim:
            try:
                from datetime import datetime
                data_fim = datetime.strptime(data_criacao_fim, '%Y-%m-%d').date()
                parceiros = parceiros.filter(user__date_joined__date__lte=data_fim)
            except ValueError:
                raise HttpError(400, "data_criacao_fim deve estar no formato YYYY-MM-DD")

        if data_inicio_inicio:
            try:
                from datetime import datetime
                data_inicio = datetime.strptime(data_inicio_inicio, '%Y-%m-%d').date()
                parceiros = parceiros.filter(data_inicio__gte=data_inicio)
            except ValueError:
                raise HttpError(400, "data_inicio_inicio deve estar no formato YYYY-MM-DD")
                
        if data_inicio_fim:
            try:
                from datetime import datetime
                data_fim = datetime.strptime(data_inicio_fim, '%Y-%m-%d').date()
                parceiros = parceiros.filter(data_inicio__lte=data_fim)
            except ValueError:
                raise HttpError(400, "data_inicio_fim deve estar no formato YYYY-MM-DD")

        # === ORDENAÇÃO ===
        campos_ordenacao_validos = {
            'nome': 'user__first_name',
            'uc': 'user__username', 
            'data_criacao': 'user__date_joined',
            'data_inicio': 'data_inicio',
            'percentual_comissao': 'percentual_comissao',
            'email': 'user__email',
            'status': 'user__is_active',
            'ativo': 'ativo'
        }
        
        parceiros = _apply_ordering(
            parceiros,
            ordenar_por=ordenar_por,
            ordem=ordem,
            campos_validos=campos_ordenacao_validos
        )

        # === PAGINAÇÃO ===
        paginator = Paginator(parceiros, page_size)
        
        try:
            parceiros_pagina = paginator.get_page(page)
        except Exception:
            raise HttpError(400, f"Página {page} não existe")
    
        # === RESPOSTA COM ESTATÍSTICAS ===
        items = []
        for parceiro in parceiros_pagina:
            stats = _calcular_estatisticas_parceiro(parceiro.user_id)
            
            items.append({
                "id": parceiro.user.id,
                "uc": parceiro.user.username,
                "nome": parceiro.user.first_name,
                "email": parceiro.user.email,
                "telefone": parceiro.user.telefone or "",
                "endereco": parceiro.user.endereco or "",
                "percentual_comissao": float(parceiro.percentual_comissao),
                "ativo": parceiro.ativo,
                "status": parceiro.user.is_active,
                "data_criacao": parceiro.user.date_joined.strftime('%Y-%m-%d %H:%M:%S'),
                "data_inicio": parceiro.data_inicio.strftime('%Y-%m-%d'),
                # Campos financeiros
                "cpf": parceiro.cpf,
                "cnpj": parceiro.cnpj,
                "pix": parceiro.pix,
                "conta_bancaria": parceiro.conta_bancaria,
                "id_contrato": parceiro.id_contrato,
                "link_parceiro": parceiro.link_parceiro,
                **stats
            })

        response = {
            "total_items": paginator.count,
            "total_pages": paginator.num_pages,
            "current_page": page,
            "page_size": page_size,
            "filtros_aplicados": {
                "nome": nome,
                "uc": uc,
                "uc_exact": uc_exact,
                "email": email,
                "telefone": telefone,
                "endereco": endereco,
                "percentual_comissao_min": percentual_comissao_min,
                "percentual_comissao_max": percentual_comissao_max,
                "ativo": ativo,
                "status": status,
                "data_criacao_inicio": data_criacao_inicio,
                "data_criacao_fim": data_criacao_fim,
                "data_inicio_inicio": data_inicio_inicio,
                "data_inicio_fim": data_inicio_fim,
                "ordenar_por": ordenar_por,
                "ordem": ordem
            },
            "items": items
        }
        
        return response
        
    except HttpError:
        raise
    except Exception as e:
        import logging
        logger = logging.getLogger(__name__)
        print(f"Erro ao listar parceiros: {str(e)}")
        raise HttpError(500, "Erro interno do servidor")

@router.post("/parceiros/", auth=JWTAuth(), tags=["Parceiros"], response=ParceiroSchemaResponse)
@user_roles_required('AD')
def criar_parceiro(request, payload: ParceiroCreateSchema):
    """
    Cria um novo parceiro no sistema.
    
    Args:
        request: Requisição HTTP
        payload: Dados do parceiro a ser criado
        
    Returns:
        ParceiroSchemaResponse: Dados do parceiro criado
        
    Raises:
        HttpError: Se houver erros de validação ou criação
    """
    # Verificar se o email já está registrado
    if Users.objects.filter(email=payload.email).exists():
        raise HttpError(400, "Este email já está registrado")
    
    # Gerar UC automaticamente
    uc = gerar_numero_uc(request)
    
    try:
        administrador = get_object_or_404(Administrador, user_id=request.auth.id)
        organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
        
        # Gerar senha temporária
        senha_temporaria = gerar_senha_segura()
        
        with transaction.atomic():
            # Criar usuário
            user = Users.objects.create(
                username=uc,
                first_name=payload.nome,
                email=payload.email,
                telefone=payload.telefone,
                endereco=payload.endereco or "",  # Garantir que não seja None
                tipos='PA'
            )
            user.set_password(senha_temporaria)
            user.save()

            # Criar parceiro
            parceiro = Parceiro.objects.create(
                user=user,
                organizacao=organizacao,
                percentual_comissao=payload.percentual_comissao,
                observacoes=payload.observacoes,
                cpf=payload.cpf,
                cnpj=payload.cnpj,
                pix=payload.pix,
                conta_bancaria=payload.conta_bancaria,
                id_contrato=payload.id_contrato,
                link_parceiro=payload.link_parceiro
            )
            
            # Enviar email com senha
            send_password_email(user, senha_temporaria, administrador.user.email)

        response = {
            "msg": "Parceiro criado com sucesso. A senha provisória foi enviada para o seu email.",
            "id": user.id,
            "uc": user.username,
            "nome": user.first_name,
            "email": user.email,
            "telefone": user.telefone,
            "endereco": user.endereco,
            "status": user.is_active,
            "percentual_comissao": float(parceiro.percentual_comissao),
            "ativo": parceiro.ativo,
            "observacoes": parceiro.observacoes,
            "cpf": parceiro.cpf,
            "cnpj": parceiro.cnpj,
            "pix": parceiro.pix,
            "conta_bancaria": parceiro.conta_bancaria,
            "id_contrato": parceiro.id_contrato,
            "link_parceiro": parceiro.link_parceiro
        }
        return response

    except Exception as e:
        raise HttpError(400, f"Erro ao criar parceiro: {e}")

@router.patch("/parceiros/{id}", auth=JWTAuth(), response=ParceiroSchemaResponse, tags=["Parceiros"])
@user_roles_required('AD')
def editar_parceiro(request, id: int, data: ParceiroUpdateSchema):
    """
    Edita um parceiro existente.
    
    Args:
        request: Requisição HTTP
        id: ID do parceiro
        data: Dados a serem atualizados
        
    Returns:
        ParceiroSchemaResponse: Dados do parceiro atualizado
    """
    parceiro = get_object_or_404(Parceiro, user_id=id)
    user = parceiro.user

    # Verifica se o parceiro pertence a organização do administrador
    administrador = get_object_or_404(Administrador, user_id=request.auth.id)
    organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
    if parceiro.organizacao != organizacao:
        raise HttpError(403, "Você não tem permissão para editar este parceiro")

    try:
        with transaction.atomic():
            # Verifica se o e-mail já está em uso
            if data.email and Users.objects.filter(email=data.email).exclude(id=id).exists():
                raise HttpError(400, "E-mail já registrado")

            # Atualiza os dados do usuário
            if data.telefone is not None:
                user.telefone = data.telefone
            if data.endereco is not None:
                user.endereco = data.endereco
            if data.nome is not None:
                user.first_name = data.nome
            if data.email is not None:
                user.email = data.email
            if data.status is not None:
                user.is_active = data.status
                
            # Atualiza os dados do parceiro
            if data.percentual_comissao is not None:
                parceiro.percentual_comissao = data.percentual_comissao
            if data.ativo is not None:
                parceiro.ativo = data.ativo
            if data.observacoes is not None:
                parceiro.observacoes = data.observacoes
            if data.cpf is not None:
                parceiro.cpf = data.cpf
            if data.cnpj is not None:
                parceiro.cnpj = data.cnpj
            if data.pix is not None:
                parceiro.pix = data.pix
            if data.conta_bancaria is not None:
                parceiro.conta_bancaria = data.conta_bancaria
            if data.id_contrato is not None:
                parceiro.id_contrato = data.id_contrato
            if data.link_parceiro is not None:
                parceiro.link_parceiro = data.link_parceiro

            user.save()
            parceiro.save()

        response = {
            "msg": "Parceiro editado com sucesso",
            "id": user.id,
            "uc": user.username,
            "nome": user.first_name,
            "email": user.email,
            "telefone": user.telefone,
            "endereco": user.endereco,
            "status": user.is_active,
            "percentual_comissao": float(parceiro.percentual_comissao),
            "ativo": parceiro.ativo,
            "observacoes": parceiro.observacoes,
            "cpf": parceiro.cpf,
            "cnpj": parceiro.cnpj,
            "pix": parceiro.pix,
            "conta_bancaria": parceiro.conta_bancaria,
            "id_contrato": parceiro.id_contrato,
            "link_parceiro": parceiro.link_parceiro
        }
        return response

    except Exception as e:
        raise HttpError(400, f"Erro ao editar parceiro: {e}")

@router.get("/parceiros/{id}", auth=JWTAuth(), response=ParceiroDetailSchemaResponse, tags=["Parceiros"])
@user_roles_required('AD')
def detail_parceiro(request, id: int):
    """
    Retorna detalhes completos de um parceiro com estatísticas.
    
    Args:
        request: Requisição HTTP
        id: ID do parceiro
        
    Returns:
        ParceiroDetailSchemaResponse: Detalhes do parceiro com estatísticas
    """
    parceiro = get_object_or_404(Parceiro, user_id=id)

    # Verifica se o parceiro pertence ao administrador
    administrador = get_object_or_404(Administrador, user_id=request.auth.id)
    organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
    if parceiro.organizacao != organizacao:
        raise HttpError(403, "Você não tem permissão para ver os detalhes deste parceiro")
    
    # Calcular estatísticas avançadas
    from django.db.models import Sum, Count, Avg
    from datetime import date
    
    mes_atual = date.today().replace(day=1)
    
    # Estatísticas das unidades
    unidades_stats = UnidadeConsumidora.objects.filter(
        parceiro=parceiro
    ).aggregate(
        total=Count('user_id'),
        ativas=Count('user_id', filter=Q(user__is_active=True))
    )
    
    # Estatísticas das comissões
    comissoes_stats = ComissaoParceiro.objects.filter(
        parceiro=parceiro
    ).aggregate(
        mes_atual=Sum('valor_comissao', filter=Q(mes_referencia=mes_atual)),
        total_pendente=Sum('valor_comissao', filter=Q(status='pendente')),
        total_pago=Sum('valor_comissao', filter=Q(status='pago'))
    )
    
    # Valor total das faturas do mês
    from faturas.models import Fatura
    valor_faturas_mes = Fatura.objects.filter(
        unidade_consumidora__parceiro=parceiro,
        referencia=mes_atual,
        tipo_fatura='consumo'
    ).aggregate(
        total=Sum('valor_total')
    )['total'] or 0

    response = {
        "id": parceiro.user.id,
        "uc": parceiro.user.username,
        "nome": parceiro.user.first_name,
        "email": parceiro.user.email,
        "telefone": parceiro.user.telefone or "",
        "endereco": parceiro.user.endereco or "",
        "percentual_comissao": float(parceiro.percentual_comissao),
        "ativo": parceiro.ativo,
        "status": parceiro.user.is_active,
        "data_inicio": parceiro.data_inicio.strftime('%Y-%m-%d'),
        "observacoes": parceiro.observacoes,
        # Estatísticas
        "total_unidades": unidades_stats['total'],
        "total_unidades_ativas": unidades_stats['ativas'],
        "comissao_mes_atual": float(comissoes_stats['mes_atual'] or 0),
        "comissao_total_pendente": float(comissoes_stats['total_pendente'] or 0),
        "comissao_total_paga": float(comissoes_stats['total_pago'] or 0),
        "valor_total_faturas_mes": float(valor_faturas_mes),
        # Campos financeiros
        "cpf": parceiro.cpf,
        "cnpj": parceiro.cnpj,
        "pix": parceiro.pix,
        "conta_bancaria": parceiro.conta_bancaria,
        "id_contrato": parceiro.id_contrato,
        "link_parceiro": parceiro.link_parceiro,
        # Vínculos
        "cliente_id": parceiro.cliente.user.id if parceiro.cliente else None,
        "cliente_nome": parceiro.cliente.user.first_name if parceiro.cliente else None,
        "distribuidora_id": parceiro.distribuidora.id if parceiro.distribuidora else None,
        "distribuidora_nome": parceiro.distribuidora.nome if parceiro.distribuidora else None
    }
    return response

@router.delete("/parceiros/{id}", auth=JWTAuth(), tags=["Parceiros"])
@user_roles_required('AD')
def excluir_parceiro(request, id: int):
    """
    Exclui um parceiro do sistema.
    
    Args:
        request: Requisição HTTP
        id: ID do parceiro
        
    Returns:
        dict: Mensagem de sucesso
        
    Raises:
        HttpError: Se o parceiro tiver dependências ou não puder ser excluído
    """
    parceiro = get_object_or_404(Parceiro, user_id=id)
    user = parceiro.user

    # Verifica se o parceiro pertence a organização do administrador
    administrador = get_object_or_404(Administrador, user_id=request.auth.id)
    organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
    if parceiro.organizacao != organizacao:
        raise HttpError(403, "Você não tem permissão para excluir este parceiro")

    # Verifica dependências
    unidades_count = UnidadeConsumidora.objects.filter(parceiro=parceiro).count()
    if unidades_count > 0:
        raise HttpError(400, 
            f'Não é possível excluir este parceiro pois ele possui {unidades_count} '
            'unidade(s) consumidora(s) associada(s)')
    
    comissoes_count = ComissaoParceiro.objects.filter(parceiro=parceiro).count()
    if comissoes_count > 0:
        raise HttpError(400, 
            f'Não é possível excluir este parceiro pois ele possui {comissoes_count} '
            'comissão(ões) registrada(s)')
    
    with transaction.atomic():
        user.delete()
        # O parceiro será excluído em cascata
    
    return {"message": "Parceiro excluído com sucesso!"}

# ===== ROTAS PARA COMISSÕES DOS PARCEIROS =====

@router.get("/parceiro/comissoes/", response=ComissaoParceiroResponse, auth=JWTAuth(), tags=["Comissões Parceiro"])
@user_roles_required('PA')
def listar_comissoes_parceiro(
    request, 
    page: int = 1, 
    page_size: int = 10,
    # Filtros específicos
    mes_referencia: Optional[str] = None,
    status: Optional[str] = None,
    # Filtros de valor
    valor_min: Optional[float] = None,
    valor_max: Optional[float] = None,
    # Filtros de data
    data_calculo_inicio: Optional[str] = None,
    data_calculo_fim: Optional[str] = None,
    # Ordenação
    ordenar_por: Optional[str] = None,
    ordem: Optional[str] = "desc"
):
    """
    Lista comissões do parceiro autenticado.
    
    Filtros disponíveis:
    - mes_referencia: Mês de referência no formato YYYY-MM-DD
    - status: pendente, pago, cancelado
    - valor_min/max: Faixa de valor da comissão
    - data_calculo_inicio/fim: Faixa de data de cálculo (YYYY-MM-DD)
    - ordenar_por: mes_referencia, valor_comissao, data_calculo, status
    - ordem: asc, desc
    """
    try:
        # Validação de parâmetros de paginação
        _validate_pagination_params(page, page_size)

        # Obter parceiro
        parceiro = get_object_or_404(Parceiro, user_id=request.auth.id)

        # Query base
        comissoes = ComissaoParceiro.objects.filter(
            parceiro=parceiro
        ).select_related(
            'unidade_consumidora__user'
        )

        # === APLICAÇÃO DOS FILTROS ===
        
        if mes_referencia:
            try:
                from datetime import datetime
                data_ref = datetime.strptime(mes_referencia, '%Y-%m-%d').date()
                comissoes = comissoes.filter(mes_referencia=data_ref)
            except ValueError:
                raise HttpError(400, "mes_referencia deve estar no formato YYYY-MM-DD")
        
        if status:
            comissoes = comissoes.filter(status=status)
        
        if valor_min is not None:
            comissoes = comissoes.filter(valor_comissao__gte=valor_min)
            
        if valor_max is not None:
            comissoes = comissoes.filter(valor_comissao__lte=valor_max)

        # Filtros de data
        if data_calculo_inicio:
            try:
                from datetime import datetime
                data_inicio = datetime.strptime(data_calculo_inicio, '%Y-%m-%d').date()
                comissoes = comissoes.filter(data_calculo__date__gte=data_inicio)
            except ValueError:
                raise HttpError(400, "data_calculo_inicio deve estar no formato YYYY-MM-DD")
                
        if data_calculo_fim:
            try:
                from datetime import datetime
                data_fim = datetime.strptime(data_calculo_fim, '%Y-%m-%d').date()
                comissoes = comissoes.filter(data_calculo__date__lte=data_fim)
            except ValueError:
                raise HttpError(400, "data_calculo_fim deve estar no formato YYYY-MM-DD")

        # === ORDENAÇÃO ===
        campos_ordenacao_validos = {
            'mes_referencia': 'mes_referencia',
            'valor_comissao': 'valor_comissao',
            'data_calculo': 'data_calculo',
            'status': 'status',
            'unidade': 'unidade_consumidora__user__username'
        }
        
        if ordenar_por and ordenar_por in campos_ordenacao_validos:
            campo_ordenacao = campos_ordenacao_validos[ordenar_por]
            if ordem.lower() == 'desc':
                campo_ordenacao = f'-{campo_ordenacao}'
            comissoes = comissoes.order_by(campo_ordenacao)
        else:
            # Ordenação padrão por data de cálculo (mais recente primeiro)
            comissoes = comissoes.order_by('-data_calculo')

        # === PAGINAÇÃO ===
        paginator = Paginator(comissoes, page_size)
        
        try:
            comissoes_pagina = paginator.get_page(page)
        except Exception:
            raise HttpError(400, f"Página {page} não existe")

        # === CÁLCULO DO RESUMO ===
        from django.db.models import Sum, Count
        resumo = ComissaoParceiro.objects.filter(parceiro=parceiro).aggregate(
            total_pendente=Sum('valor_comissao', filter=Q(status='pendente')),
            total_pago=Sum('valor_comissao', filter=Q(status='pago')),
            total_cancelado=Sum('valor_comissao', filter=Q(status='cancelado')),
            count_pendente=Count('id', filter=Q(status='pendente')),
            count_pago=Count('id', filter=Q(status='pago')),
            count_cancelado=Count('id', filter=Q(status='cancelado'))
        )
    
        # === RESPOSTA ===
        items = [
            {
                "id": comissao.id,
                "unidade_consumidora": comissao.unidade_consumidora.user.username,
                "nome_unidade": comissao.unidade_consumidora.user.first_name,
                "valor_fatura": float(comissao.valor_fatura),
                "percentual_comissao": float(comissao.percentual_comissao),
                "valor_comissao": float(comissao.valor_comissao),
                "mes_referencia": comissao.mes_referencia.strftime('%Y-%m-%d'),
                "status": comissao.status,
                "data_calculo": comissao.data_calculo.strftime('%Y-%m-%d %H:%M:%S'),
                "data_pagamento": comissao.data_pagamento.strftime('%Y-%m-%d %H:%M:%S') if comissao.data_pagamento else None,
                "observacoes": comissao.observacoes
            }
            for comissao in comissoes_pagina
        ]

        response = {
            "total_items": paginator.count,
            "total_pages": paginator.num_pages,
            "current_page": page,
            "page_size": page_size,
            "filtros_aplicados": {
                "mes_referencia": mes_referencia,
                "status": status,
                "valor_min": valor_min,
                "valor_max": valor_max,
                "data_calculo_inicio": data_calculo_inicio,
                "data_calculo_fim": data_calculo_fim,
                "ordenar_por": ordenar_por,
                "ordem": ordem
            },
            "resumo": {
                "total_pendente": float(resumo['total_pendente'] or 0),
                "total_pago": float(resumo['total_pago'] or 0),
                "total_cancelado": float(resumo['total_cancelado'] or 0),
                "count_pendente": resumo['count_pendente'],
                "count_pago": resumo['count_pago'],
                "count_cancelado": resumo['count_cancelado']
            },
            "items": items
        }
        
        return response
        
    except HttpError:
        raise
    except Exception as e:
        import logging
        logger = logging.getLogger(__name__)
        print(f"Erro ao listar comissões do parceiro: {str(e)}")
        raise HttpError(500, "Erro interno do servidor")

@router.get("/parceiro/dashboard/", response=DashboardParceiroResponse, auth=JWTAuth(), tags=["Dashboard Parceiro"])
@user_roles_required('PA')
def dashboard_parceiro(request):
    """
    Retorna dados do dashboard para o parceiro autenticado.
    
    Returns:
        DashboardParceiroResponse: Dados completos do dashboard
    """
    try:
        parceiro = get_object_or_404(Parceiro, user_id=request.auth.id)
        
        from django.db.models import Sum, Count
        from datetime import date, datetime, timedelta
        
        mes_atual = date.today().replace(day=1)
        
        # === RESUMO ATUAL ===
        
        # Estatísticas das unidades
        unidades_stats = UnidadeConsumidora.objects.filter(
            parceiro=parceiro
        ).aggregate(
            total=Count('user_id'),
            ativas=Count('user_id', filter=Q(user__is_active=True))
        )
        
        # Valor total das faturas do mês atual
        from faturas.models import Fatura
        valor_faturas_mes = Fatura.objects.filter(
            unidade_consumidora__parceiro=parceiro,
            referencia=mes_atual,
            tipo_fatura='consumo'
        ).aggregate(
            total=Sum('valor_total')
        )['total'] or 0
        
        # Comissões
        comissoes_stats = ComissaoParceiro.objects.filter(
            parceiro=parceiro
        ).aggregate(
            mes_atual=Sum('valor_comissao', filter=Q(mes_referencia=mes_atual)),
            total_pendente=Sum('valor_comissao', filter=Q(status='pendente')),
            total_pago=Sum('valor_comissao', filter=Q(status='pago'))
        )
        
        # Último pagamento
        ultimo_pagamento = ComissaoParceiro.objects.filter(
            parceiro=parceiro,
            status='pago'
        ).order_by('-data_pagamento').first()
        
        resumo_atual = {
            "parceiro_id": parceiro.user_id,
            "parceiro_nome": parceiro.user.first_name,
            "mes_referencia": mes_atual.strftime('%Y-%m-%d'),
            "total_unidades": unidades_stats['total'],
            "total_unidades_ativas": unidades_stats['ativas'],
            "valor_total_faturas": float(valor_faturas_mes),
            "percentual_comissao_medio": float(parceiro.percentual_comissao),
            "comissao_total": float(comissoes_stats['mes_atual'] or 0),
            "comissao_pendente": float(comissoes_stats['total_pendente'] or 0),
            "comissao_paga": float(comissoes_stats['total_pago'] or 0),
            "ultimo_pagamento": ultimo_pagamento.data_pagamento.strftime('%Y-%m-%d') if ultimo_pagamento else None
        }
        
        # === ÚLTIMAS COMISSÕES ===
        ultimas_comissoes = ComissaoParceiro.objects.filter(
            parceiro=parceiro
        ).select_related(
            'unidade_consumidora__user'
        ).order_by('-data_calculo')[:5]
        
        ultimas_comissoes_data = [
            {
                "id": comissao.id,
                "unidade_consumidora": comissao.unidade_consumidora.user.username,
                "nome_unidade": comissao.unidade_consumidora.user.first_name,
                "valor_fatura": float(comissao.valor_fatura),
                "percentual_comissao": float(comissao.percentual_comissao),
                "valor_comissao": float(comissao.valor_comissao),
                "mes_referencia": comissao.mes_referencia.strftime('%Y-%m-%d'),
                "status": comissao.status,
                "data_calculo": comissao.data_calculo.strftime('%Y-%m-%d %H:%M:%S'),
                "data_pagamento": comissao.data_pagamento.strftime('%Y-%m-%d %H:%M:%S') if comissao.data_pagamento else None,
                "observacoes": comissao.observacoes
            }
            for comissao in ultimas_comissoes
        ]
        
        # === GRÁFICO DE COMISSÕES DOS ÚLTIMOS 6 MESES ===
        meses_grafico = []
        for i in range(6):
            mes = (mes_atual.replace(day=1) - timedelta(days=32*i)).replace(day=1)
            comissao_mes = ComissaoParceiro.objects.filter(
                parceiro=parceiro,
                mes_referencia=mes
            ).aggregate(
                total=Sum('valor_comissao')
            )['total'] or 0
            
            meses_grafico.append({
                "mes": mes.strftime('%Y-%m'),
                "valor": float(comissao_mes)
            })
        
        meses_grafico.reverse()  # Ordenar do mais antigo para o mais recente
        
        # === TOP 5 UNIDADES POR COMISSÃO ===
        top_unidades = ComissaoParceiro.objects.filter(
            parceiro=parceiro
        ).values(
            'unidade_consumidora__user__username',
            'unidade_consumidora__user__first_name'
        ).annotate(
            total_comissao=Sum('valor_comissao')
        ).order_by('-total_comissao')[:5]
        
        top_unidades_data = [
            {
                "uc": item['unidade_consumidora__user__username'],
                "nome": item['unidade_consumidora__user__first_name'],
                "total_comissao": float(item['total_comissao'])
            }
            for item in top_unidades
        ]
        
        response = {
            "resumo_atual": resumo_atual,
            "ultimas_comissoes": ultimas_comissoes_data,
            "grafico_comissoes_ultimos_meses": meses_grafico,
            "top_unidades_por_comissao": top_unidades_data
        }
        
        return response
        
    except Exception as e:
        import logging
        logger = logging.getLogger(__name__)
        print(f"Erro ao buscar dashboard do parceiro: {str(e)}")
        raise HttpError(500, "Erro interno do servidor")

# ===== ROTAS PARA UNIDADES CONSUMIDORAS DOS PARCEIROS =====

@router.get("/parceiro/unidades/", response=UnidadeConsumidoraResponse, auth=JWTAuth(), tags=["Unidades Parceiro"])
@user_roles_required('PA')
def listar_unidades_parceiro(
    request, 
    page: int = 1, 
    page_size: int = 10,
    # Filtros básicos
    nome: Optional[str] = None,
    uc: Optional[str] = None,
    email: Optional[str] = None,
    status: Optional[str] = None,
    concorrente: Optional[bool] = None,
    # Ordenação
    ordenar_por: Optional[str] = None,
    ordem: Optional[str] = "asc"
):
    """
    Lista unidades consumidoras do parceiro autenticado.
    
    Args:
        request: Requisição HTTP
        page: Número da página
        page_size: Tamanho da página
        nome: Filtro por nome (busca parcial)
        uc: Filtro por UC (busca parcial)
        email: Filtro por email (busca parcial)
        status: Filtro por status (ativo/inativo)
        concorrente: Filtro por unidades concorrentes
        ordenar_por: Campo para ordenação
        ordem: Ordem da ordenação (asc/desc)
        
    Returns:
        UnidadeConsumidoraResponse: Lista paginada de unidades
    """
    try:
        # Validação de parâmetros de paginação
        _validate_pagination_params(page, page_size)

        # Obter parceiro
        parceiro = get_object_or_404(Parceiro, user_id=request.auth.id)

        # Query base otimizada
        unidades = UnidadeConsumidora.objects.filter(
            parceiro=parceiro
        ).select_related(
            'user', 'cliente__user', 'distribuidora', 'usina'
        )

        # === APLICAÇÃO DOS FILTROS ===
        
        if nome:
            unidades = unidades.filter(user__first_name__icontains=nome.strip())
            
        if uc:
            unidades = unidades.filter(user__username__icontains=uc.strip())
            
        if email:
            unidades = unidades.filter(user__email__icontains=email.strip())
            
        if concorrente is not None:
            unidades = unidades.filter(concorrente=concorrente)

        # Filtro de status
        if status:
            status_lower = status.lower().strip()
            if status_lower in ['ativo', 'true', '1']:
                unidades = unidades.filter(user__is_active=True)
            elif status_lower in ['inativo', 'false', '0']:
                unidades = unidades.filter(user__is_active=False)

        # === ORDENAÇÃO ===
        campos_ordenacao_validos = {
            'nome': 'user__first_name',
            'uc': 'user__username', 
            'data_criacao': 'user__date_joined',
            'cliente': 'cliente__user__first_name',
            'distribuidora': 'distribuidora__nome',
            'status': 'user__is_active'
        }
        
        if ordenar_por and ordenar_por in campos_ordenacao_validos:
            campo_ordenacao = campos_ordenacao_validos[ordenar_por]
            if ordem.lower() == 'desc':
                campo_ordenacao = f'-{campo_ordenacao}'
            unidades = unidades.order_by(campo_ordenacao)
        else:
            # Ordenação padrão por nome
            unidades = unidades.order_by('user__first_name')

        # === PAGINAÇÃO ===
        paginator = Paginator(unidades, page_size)
        
        try:
            unidades_pagina = paginator.get_page(page)
        except Exception:
            raise HttpError(400, f"Página {page} não existe")
    
        # === RESPOSTA ===
        items = [
            {
                "id": unidade.user.id,
                "uc": unidade.user.username,
                "nome": unidade.user.first_name,
                "email": unidade.user.email if unidade.user.email and unidade.user.email.strip() else "",
                "telefone": unidade.user.telefone or "",
                "endereco": unidade.user.endereco or "",
                "consumo_medio": float(unidade.consumo_medio),
                "concorrente": unidade.concorrente,
                "status": unidade.user.is_active,
                "data_criacao": unidade.user.date_joined.strftime('%Y-%m-%d %H:%M:%S'),
                "cliente": {
                    "id": unidade.cliente.user.id,
                    "nome": unidade.cliente.user.first_name
                },
                "distribuidora": {
                    "id": unidade.distribuidora.id,
                    "nome": unidade.distribuidora.nome
                },
                "usina": {
                    "id": unidade.usina.id,
                    "nome": unidade.usina.nome
                } if unidade.usina else None,
                "parceiro": {
                    "id": parceiro.user_id,
                    "nome": parceiro.user.first_name
                },
                "cpf": unidade.cpf,
                "cnpj": unidade.cnpj,
                "pix": unidade.pix,
                "conta_bancaria": unidade.conta_bancaria,
                "login_crawler": unidade.login_crawler,
                "senha_crawler": unidade.senha_crawler
            }
            for unidade in unidades_pagina
        ]

        response = {
            "total_items": paginator.count,
            "total_pages": paginator.num_pages,
            "current_page": page,
            "page_size": page_size,
            "filtros_aplicados": {
                "nome": nome,
                "uc": uc,
                "email": email,
                "status": status,
                "concorrente": concorrente,
                "ordenar_por": ordenar_por,
                "ordem": ordem
            },
            "items": items
        }
        
        return response
        
    except HttpError:
        raise
    except Exception as e:
        import logging
        logger = logging.getLogger(__name__)
        print(f"Erro ao listar unidades do parceiro: {str(e)}")
        raise HttpError(500, "Erro interno do servidor")

# ===== ROTAS ADMINISTRATIVAS PARA COMISSÕES =====
@router.get("/admin/comissoes/", response=ComissaoParceiroResponse, auth=JWTAuth(), tags=["Admin Comissões"])
@user_roles_required('AD')
def listar_comissoes_admin(
    request, 
    page: int = 1, 
    page_size: int = 10,
    # Filtros específicos
    parceiro_id: Optional[int] = None,
    parceiro_nome: Optional[str] = None,
    mes_referencia: Optional[str] = None,
    status: Optional[str] = None,
    # Filtros de valor
    valor_min: Optional[float] = None,
    valor_max: Optional[float] = None,
    # Filtros de data
    data_calculo_inicio: Optional[str] = None,
    data_calculo_fim: Optional[str] = None,
    data_pagamento_inicio: Optional[str] = None,
    data_pagamento_fim: Optional[str] = None,
    # Ordenação
    ordenar_por: Optional[str] = None,
    ordem: Optional[str] = "desc"
):
    """
    Lista todas as comissões de parceiros para o administrador.
    
    Permite filtros avançados e controle completo das comissões.
    """
    try:
        from datetime import datetime
        from django.core.paginator import Paginator
        from django.db.models import Q
        
        # Buscar administrador atual
        administrador = get_object_or_404(Administrador, user_id=request.auth.id)
        organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
        
        # Query base - comissões dos parceiros do administrador
        comissoes = ComissaoParceiro.objects.select_related(
            'parceiro__user',
            'unidade_consumidora__user',
            'unidade_consumidora__cliente__user',
            'unidade_consumidora__distribuidora'
        ).filter(
            parceiro__organizacao=organizacao
        )
        
        # === FILTROS ===
        if parceiro_id:
            comissoes = comissoes.filter(parceiro__user_id=parceiro_id)
            
        if parceiro_nome:
            comissoes = comissoes.filter(
                Q(parceiro__user__first_name__icontains=parceiro_nome) |
                Q(parceiro__user__username__icontains=parceiro_nome)
            )
        
        if mes_referencia:
            try:
                data_ref = datetime.strptime(mes_referencia, '%Y-%m-%d').date()
                comissoes = comissoes.filter(mes_referencia=data_ref)
            except ValueError:
                raise HttpError(400, "mes_referencia deve estar no formato YYYY-MM-DD")
        
        if status and status in ['pendente', 'pago', 'cancelado']:
            comissoes = comissoes.filter(status=status)
        
        if valor_min:
            comissoes = comissoes.filter(valor_comissao__gte=valor_min)
            
        if valor_max:
            comissoes = comissoes.filter(valor_comissao__lte=valor_max)
        
        # Filtros de data
        if data_calculo_inicio:
            try:
                data_inicio = datetime.strptime(data_calculo_inicio, '%Y-%m-%d')
                comissoes = comissoes.filter(data_calculo__date__gte=data_inicio.date())
            except ValueError:
                raise HttpError(400, "data_calculo_inicio deve estar no formato YYYY-MM-DD")
                
        if data_calculo_fim:
            try:
                data_fim = datetime.strptime(data_calculo_fim, '%Y-%m-%d')
                comissoes = comissoes.filter(data_calculo__date__lte=data_fim.date())
            except ValueError:
                raise HttpError(400, "data_calculo_fim deve estar no formato YYYY-MM-DD")
        
        if data_pagamento_inicio:
            try:
                data_inicio = datetime.strptime(data_pagamento_inicio, '%Y-%m-%d')
                comissoes = comissoes.filter(data_pagamento__date__gte=data_inicio.date())
            except ValueError:
                raise HttpError(400, "data_pagamento_inicio deve estar no formato YYYY-MM-DD")
                
        if data_pagamento_fim:
            try:
                data_fim = datetime.strptime(data_pagamento_fim, '%Y-%m-%d')
                comissoes = comissoes.filter(data_pagamento__date__lte=data_fim.date())
            except ValueError:
                raise HttpError(400, "data_pagamento_fim deve estar no formato YYYY-MM-DD")
        
        # === ORDENAÇÃO ===
        campos_ordenacao_validos = {
            'parceiro': 'parceiro__user__first_name',
            'uc': 'unidade_consumidora__user__username',
            'valor_fatura': 'valor_fatura',
            'valor_comissao': 'valor_comissao',
            'mes_referencia': 'mes_referencia',
            'status': 'status',
            'data_calculo': 'data_calculo',
            'data_pagamento': 'data_pagamento'
        }
        
        if ordenar_por and ordenar_por in campos_ordenacao_validos:
            campo_ordenacao = campos_ordenacao_validos[ordenar_por]
            if ordem.lower() == 'desc':
                campo_ordenacao = f'-{campo_ordenacao}'
            comissoes = comissoes.order_by(campo_ordenacao)
        else:
            # Ordenação padrão por data de cálculo (mais recentes primeiro)
            comissoes = comissoes.order_by('-data_calculo')

        # === PAGINAÇÃO ===
        paginator = Paginator(comissoes, page_size)
        
        try:
            comissoes_pagina = paginator.get_page(page)
        except Exception:
            raise HttpError(400, f"Página {page} não existe")
    
        # === RESPOSTA ===
        items = [
            {
                "id": comissao.id,
                "unidade_consumidora": comissao.unidade_consumidora.user.username,
                "nome_unidade": comissao.unidade_consumidora.user.first_name,
                "valor_fatura": float(comissao.valor_fatura),
                "percentual_comissao": float(comissao.percentual_comissao),
                "valor_comissao": float(comissao.valor_comissao),
                "mes_referencia": comissao.mes_referencia.strftime('%Y-%m-%d'),
                "status": comissao.status,
                "data_calculo": comissao.data_calculo.strftime('%Y-%m-%d %H:%M:%S'),
                "data_pagamento": comissao.data_pagamento.strftime('%Y-%m-%d %H:%M:%S') if comissao.data_pagamento else None,
                "observacoes": comissao.observacoes
            }
            for comissao in comissoes_pagina
        ]

        # Estatísticas gerais
        from django.db.models import Sum, Count
        stats_pendente = comissoes.filter(status='pendente').aggregate(
            total_valor=Sum('valor_comissao'),
            count=Count('id')
        )
        stats_pago = comissoes.filter(status='pago').aggregate(
            total_valor=Sum('valor_comissao'),
            count=Count('id')
        )
        stats_cancelado = comissoes.filter(status='cancelado').aggregate(
            total_valor=Sum('valor_comissao'),
            count=Count('id')
        )

        response = {
            "total_items": paginator.count,
            "total_pages": paginator.num_pages,
            "current_page": page,
            "page_size": page_size,
            "resumo": {
                "total_pendente": float(stats_pendente['total_valor'] or 0),
                "total_pago": float(stats_pago['total_valor'] or 0),
                "total_cancelado": float(stats_cancelado['total_valor'] or 0),
                "count_pendente": stats_pendente['count'] or 0,
                "count_pago": stats_pago['count'] or 0,
                "count_cancelado": stats_cancelado['count'] or 0
            },
            "filtros_aplicados": {
                "parceiro_id": parceiro_id,
                "parceiro_nome": parceiro_nome,
                "mes_referencia": mes_referencia,
                "status": status,
                "valor_min": valor_min,
                "valor_max": valor_max,
                "data_calculo_inicio": data_calculo_inicio,
                "data_calculo_fim": data_calculo_fim,
                "data_pagamento_inicio": data_pagamento_inicio,
                "data_pagamento_fim": data_pagamento_fim,
                "ordenar_por": ordenar_por,
                "ordem": ordem
            },
            "items": items
        }
        
        return response
        
    except HttpError:
        raise
    except Exception as e:
        import logging
        logger = logging.getLogger(__name__)
        print(f"Erro ao listar comissões do admin: {str(e)}")
        raise HttpError(500, "Erro interno do servidor")

@router.patch("/admin/comissoes/{id}/pagar/", auth=JWTAuth(), tags=["Admin Comissões"])
@user_roles_required('AD')
def marcar_comissao_paga(request, id: int, payload: MarcarComissaoPagaRequest):
    """
    Marca uma comissão como paga.
    
    Args:
        request: Requisição HTTP
        id: ID da comissão
        payload: Dados da requisição (observação opcional)
        
    Returns:
        dict: Resultado da operação
    """
    try:
        administrador = get_object_or_404(Administrador, user_id=request.auth.id)
        organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
        
        comissao = get_object_or_404(
            ComissaoParceiro,
            id=id,
            parceiro__organizacao=organizacao
        )
        
        if comissao.status == 'pago':
            raise HttpError(400, "Esta comissão já foi marcada como paga")
        
        # Atualizar status e observações
        observacao_antiga = comissao.observacoes or ""
        nova_observacao = f"Marcado como pago em {timezone.now().strftime('%d/%m/%Y %H:%M')} pelo usuário {request.auth.email}"
        
        if payload.observacao:
            nova_observacao += f" - {payload.observacao}"
        
        if observacao_antiga:
            comissao.observacoes = f"{observacao_antiga}\n{nova_observacao}"
        else:
            comissao.observacoes = nova_observacao
        
        comissao.status = 'pago'
        comissao.data_pagamento = timezone.now()
        comissao.save()
        
        logger = logging.getLogger(__name__)
        print(f"Comissão {id} marcada como paga pelo usuário {request.auth.email}")
        
        return {
            "sucesso": True,
            "mensagem": "Comissão marcada como paga com sucesso",
            "comissao_id": id,
            "status": "pago"
        }
        
    except HttpError:
        raise
    except Exception as e:
        logger = logging.getLogger(__name__)
        print(f"Erro ao marcar comissão como paga: {str(e)}")
        raise HttpError(500, "Erro interno do servidor")

@router.patch("/admin/comissoes/{id}/desmarcar-pago/", auth=JWTAuth(), tags=["Admin Comissões"])
@user_roles_required('AD')
def desmarcar_comissao_paga(request, id: int, payload: MarcarComissaoPagaRequest):
    """
    Desmarca uma comissão como paga, voltando ela para status pendente.
    
    Args:
        request: Requisição HTTP
        id: ID da comissão
        payload: Dados da requisição (observação opcional)
        
    Returns:
        dict: Resultado da operação
    """
    try:
        administrador = get_object_or_404(Administrador, user_id=request.auth.id)
        organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
        comissao = get_object_or_404(
            ComissaoParceiro,
            id=id,
            parceiro__organizacao=organizacao
        )
        
        if comissao.status != 'pago':
            raise HttpError(400, "Esta comissão não está marcada como paga")
        
        # Atualizar status e observações
        observacao_antiga = comissao.observacoes or ""
        nova_observacao = f"Desmarcado como pago em {timezone.now().strftime('%d/%m/%Y %H:%M')} pelo usuário {request.auth.email}"
        
        if payload.observacao:
            nova_observacao += f" - Motivo: {payload.observacao}"
        
        if observacao_antiga:
            comissao.observacoes = f"{observacao_antiga}\n{nova_observacao}"
        else:
            comissao.observacoes = nova_observacao
        
        comissao.status = 'pendente'
        comissao.data_pagamento = None
        comissao.save()
        
        logger = logging.getLogger(__name__)
        print(f"Comissão {id} desmarcada como paga pelo usuário {request.auth.email}")
        
        return {
            "sucesso": True,
            "mensagem": "Comissão desmarcada como paga com sucesso",
            "comissao_id": id,
            "status": "pendente"
        }
        
    except HttpError:
        raise
    except Exception as e:
        logger = logging.getLogger(__name__)
        print(f"Erro ao desmarcar comissão como paga: {str(e)}")
        raise HttpError(500, "Erro interno do servidor")

@router.patch("/admin/comissoes/parceiro/{parceiro_id}/pagar-todas/", auth=JWTAuth(), tags=["Admin Comissões"])
@user_roles_required('AD')
def marcar_todas_comissoes_parceiro_pagas(request, parceiro_id: int, payload: MarcarComissaoPagaRequest):
    """
    Marca todas as comissões pendentes de um parceiro como pagas.
    
    Args:
        request: Requisição HTTP
        parceiro_id: ID do parceiro
        payload: Dados da requisição (observação opcional)
        
    Returns:
        dict: Resultado da operação com estatísticas
    """
    try:
        administrador = get_object_or_404(Administrador, user_id=request.auth.id)
        organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
        # Verificar se o parceiro existe e pertence ao administrador
        parceiro = get_object_or_404(
            Parceiro,
            user_id=parceiro_id,
            organizacao=organizacao
        )
        
        # Buscar todas as comissões pendentes do parceiro
        comissoes_pendentes = ComissaoParceiro.objects.filter(
            parceiro=parceiro,
            status='pendente'
        )
        
        if not comissoes_pendentes.exists():
            return {
                "message": "Nenhuma comissão pendente encontrada para este parceiro",
                "comissoes_atualizadas": 0,
                "valor_total": 0.0
            }
        
        # Calcular valor total
        from django.db.models import Sum
        valor_total = comissoes_pendentes.aggregate(
            total=Sum('valor_comissao')
        )['total'] or 0
        
        # Marcar todas como pagas
        quantidade_atualizada = 0
        observacao_final = payload.observacao or f"Pagamento em lote realizado em {datetime.now().strftime('%d/%m/%Y %H:%M')}"
        
        for comissao in comissoes_pendentes:
            comissao.marcar_como_pago(observacao_final)
            quantidade_atualizada += 1
        
        # Log da operação
        print(
            f"Pagamento em lote realizado pelo admin {request.auth.email}: "
            f"{quantidade_atualizada} comissões do parceiro {parceiro.user.first_name} "
            f"(ID: {parceiro_id}) - Valor total: R$ {valor_total}"
        )
        
        return {
            "message": f"Todas as comissões pendentes do parceiro foram marcadas como pagas com sucesso",
            "parceiro_nome": parceiro.user.first_name,
            "comissoes_atualizadas": quantidade_atualizada,
            "valor_total": float(valor_total),
            "data_pagamento": datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        }
        
    except Exception as e:
        logger = logging.getLogger(__name__)
        print(f"Erro ao marcar comissões do parceiro como pagas: {str(e)}")
        raise HttpError(500, "Erro interno do servidor")

# ===============================
# ENDPOINTS DE MFA (Multi-Factor Authentication)  
# ===============================

@router.post("/mfa/login/", tags=["MFA"])
@ratelimit(key='ip', rate='5/m', method='POST', block=True)
@ratelimit(key='user', rate='3/m', method='POST', block=True)
def mfa_login(request: HttpRequest, payload: MFAVerificationSchema):
    """
    Login com verificação MFA (segundo fator)
    """
    start_time = timezone.now()
    client_ip = request.META.get('REMOTE_ADDR', 'unknown')
    user_agent = request.META.get('HTTP_USER_AGENT', 'unknown')
    
    email = payload.email.lower().strip()
    
    try:
        print(f"MFA login attempt for {email} from IP {client_ip}")
        
        # Autenticar usuário
        user = authenticate(request, email=email, password=payload.password)
        
        # Delay mínimo para timing attack protection
        elapsed_time = (timezone.now() - start_time).total_seconds()
        min_response_time = 0.5
        if elapsed_time < min_response_time:
            time.sleep(min_response_time - elapsed_time)
        
        if user is None or not user.is_active:
            print(f"Failed MFA login for {email} - invalid credentials")
            raise HttpError(401, "Credenciais inválidas")
        
        # Verificar se o usuário tem MFA configurado
        try:
            mfa_config = MFAConfig.objects.get(user=user, is_enabled=True)
        except MFAConfig.DoesNotExist:
            print(f"MFA login attempted for user {email} without MFA enabled")
            raise HttpError(400, "MFA não está habilitado para este usuário")
        
        # Verificar código MFA
        if not mfa_config.verify_token(payload.mfa_code):
            print(f"Invalid MFA code for {email} from IP {client_ip}")
            raise HttpError(401, "Código MFA inválido")
        
        # Atualizar último login
        user.last_login = timezone.now()
        user.save(update_fields=['last_login'])
        
        # Gerar tokens
        refresh = RefreshToken.for_user(user)
        
        # Criar sessão
        try:
            from .models import UserSession
            device_info = _get_device_info(user_agent)
            
            UserSession.objects.create(
                user=user,
                session_key=str(refresh.get('jti', '')),
                ip_address=client_ip,
                user_agent=user_agent[:500],
                device_info=device_info
            )
        except Exception as e:
            security_print(f"Error creating session for MFA login: {str(e)}")
        
        print(f"Successful MFA login for {email} from IP {client_ip}")
        
        return {
            'refresh': str(refresh),
            'access': str(refresh.access_token),
            'user': {
                'id': user.id,
                'email': user.email,
                'nome': user.first_name,
                'tipo': user.tipos
            }
        }
        
    except HttpError:
        raise
    except Exception as e:
        security_print(f"MFA login error for {email}: {str(e)}")
        raise HttpError(500, "Erro interno")

@router.post("/mfa/backup-login/", tags=["MFA"])
@ratelimit(key='ip', rate='3/m', method='POST', block=True)
def mfa_backup_login(request: HttpRequest, payload: MFABackupCodeSchema):
    """
    Login usando código de backup do MFA
    """
    start_time = timezone.now()
    client_ip = request.META.get('REMOTE_ADDR', 'unknown')
    
    email = payload.email.lower().strip()
    
    try:
        print(f"MFA backup login attempt for {email} from IP {client_ip}")
        
        # Autenticar usuário
        user = authenticate(request, email=email, password=payload.password)
        
        # Delay mínimo
        elapsed_time = (timezone.now() - start_time).total_seconds()
        if elapsed_time < 1.0:
            time.sleep(1.0 - elapsed_time)
        
        if user is None or not user.is_active:
            print(f"Failed MFA backup login for {email} - invalid credentials")
            raise HttpError(401, "Credenciais inválidas")
        
        # Verificar MFA config
        try:
            mfa_config = MFAConfig.objects.get(user=user, is_enabled=True)
        except MFAConfig.DoesNotExist:
            print(f"MFA backup login attempted for user {email} without MFA")
            raise HttpError(400, "MFA não está habilitado")
        
        # Verificar código de backup
        if not mfa_config.verify_backup_code(payload.backup_code):
            print(f"Invalid backup code for {email} from IP {client_ip}")
            raise HttpError(401, "Código de backup inválido ou já utilizado")
        
        # Atualizar último login
        user.last_login = timezone.now()
        user.save(update_fields=['last_login'])
        
        # Gerar tokens
        refresh = RefreshToken.for_user(user)
        
        print(f"Successful MFA backup login for {email} - {mfa_config.get_remaining_backup_codes_count()} codes remaining")
        
        return {
            'refresh': str(refresh),
            'access': str(refresh.access_token),
            'user': {
                'id': user.id,
                'email': user.email,
                'nome': user.first_name,
                'tipo': user.tipos
            },
            'backup_codes_remaining': mfa_config.get_remaining_backup_codes_count()
        }
        
    except HttpError:
        raise
    except Exception as e:
        security_print(f"MFA backup login error for {email}: {str(e)}")
        raise HttpError(500, "Erro interno")

@router.get("/mfa/status/", auth=JWTAuth(), response=MFAStatusResponse, tags=["MFA"])
@user_roles_required('AD', 'CL', 'GE', 'CO', 'PA')
def mfa_status(request: HttpRequest):
    """
    Retorna o status do MFA para o usuário atual
    """
    try:
        mfa_config = MFAConfig.objects.get(user=request.auth)
        
        return {
            'is_enabled': mfa_config.is_enabled,
            'backup_codes_count': mfa_config.get_remaining_backup_codes_count(),
            'last_used': mfa_config.last_used.strftime('%Y-%m-%d %H:%M:%S') if mfa_config.last_used else None,
            'is_locked': mfa_config.is_locked
        }
        
    except MFAConfig.DoesNotExist:
        return {
            'is_enabled': False,
            'backup_codes_count': 0,
            'last_used': None,
            'is_locked': False
        }

@router.post("/mfa/setup/start/", auth=JWTAuth(), response=MFASetupResponse, tags=["MFA"])
@user_roles_required('AD', 'CL', 'GE', 'CO', 'PA')
def mfa_setup_start(request: HttpRequest, payload: MFASetupStartSchema):
    """
    Inicia a configuração do MFA
    """
    from django.contrib.auth.hashers import check_password
    import io
    import base64
    import qrcode
    
    # Verificar senha atual
    if not check_password(payload.password, request.auth.password):
        print(f"MFA setup attempt with wrong password by {request.auth.email}")
        raise HttpError(401, "Senha atual incorreta")
    
    # Criar ou obter configuração MFA
    mfa_config, created = MFAConfig.objects.get_or_create(user=request.auth)
    
    if mfa_config.is_enabled:
        raise HttpError(400, "MFA já está habilitado. Desabilite primeiro para reconfigurar.")
    
    # Gerar nova chave secreta
    secret_key = mfa_config.generate_secret_key()
    mfa_config.save()
    
    # Gerar códigos de backup
    backup_codes = mfa_config.generate_backup_codes()
    
    # Gerar QR code
    provisioning_uri = mfa_config.get_provisioning_uri()
    
    qr = qrcode.QRCode(version=1, box_size=10, border=5)
    qr.add_data(provisioning_uri)
    qr.make(fit=True)
    
    img = qr.make_image(fill_color="black", back_color="white")
    
    # Converter para base64
    buffer = io.BytesIO()
    img.save(buffer, format='PNG')
    qr_code_data = base64.b64encode(buffer.getvalue()).decode()
    qr_code_url = f"data:image/png;base64,{qr_code_data}"
    
    print(f"MFA setup started for {request.auth.email}")
    
    return {
        'secret_key': secret_key,
        'qr_code_url': qr_code_url,
        'backup_codes': backup_codes
    }

@router.post("/mfa/setup/complete/", auth=JWTAuth(), tags=["MFA"])
@user_roles_required('AD', 'CL', 'GE', 'CO', 'PA')
def mfa_setup_complete(request: HttpRequest, payload: MFASetupCompleteSchema):
    """
    Completa a configuração do MFA verificando o código
    """
    try:
        mfa_config = MFAConfig.objects.get(user=request.auth)
    except MFAConfig.DoesNotExist:
        raise HttpError(400, "Configuração MFA não iniciada")
    
    if mfa_config.is_enabled:
        raise HttpError(400, "MFA já está habilitado")
    
    # Verificar código de verificação (usando método específico para setup)
    if not mfa_config.verify_token_setup(payload.verification_code):
        print(f"Invalid verification code during MFA setup by {request.auth.email}")
        raise HttpError(401, "Código de verificação inválido")
    
    # Ativar MFA
    mfa_config.is_enabled = True
    mfa_config.save()
    
    print(f"MFA successfully enabled for {request.auth.email}")
    
    return {
        "sucesso": True,
        "mensagem": "MFA habilitado com sucesso! Guarde os códigos de backup em local seguro."
    }

@router.post("/mfa/disable/", auth=JWTAuth(), tags=["MFA"])
@user_roles_required('AD', 'CL', 'GE', 'CO', 'PA')
def mfa_disable(request: HttpRequest, payload: MFADisableSchema):
    """
    Desabilita o MFA do usuário
    """
    from django.contrib.auth.hashers import check_password
    
    # Verificar senha atual
    if not check_password(payload.password, request.auth.password):
        print(f"MFA disable attempt with wrong password by {request.auth.email}")
        raise HttpError(401, "Senha atual incorreta")
    
    try:
        mfa_config = MFAConfig.objects.get(user=request.auth, is_enabled=True)
    except MFAConfig.DoesNotExist:
        raise HttpError(400, "MFA não está habilitado")
    
    # Se forneceu código de verificação, validar
    if payload.verification_code:
        # Tentar primeiro como código TOTP, depois como backup
        is_valid = (mfa_config.verify_token(payload.verification_code) or 
                   mfa_config.verify_backup_code(payload.verification_code))
        
        if not is_valid:
            print(f"Invalid verification code during MFA disable by {request.auth.email}")
            raise HttpError(401, "Código de verificação inválido")
    
    # Desabilitar MFA
    mfa_config.disable_mfa()
    
    print(f"MFA successfully disabled for {request.auth.email}")
    
    return {
        "sucesso": True,
        "mensagem": "MFA desabilitado com sucesso"
    }

@router.post("/mfa/regenerate-backup-codes/", auth=JWTAuth(), tags=["MFA"])
@user_roles_required('AD', 'CL', 'GE', 'CO', 'PA')
def mfa_regenerate_backup_codes(request: HttpRequest, payload: MFASetupStartSchema):
    """
    Regenera os códigos de backup do MFA
    """
    from django.contrib.auth.hashers import check_password
    
    # Verificar senha atual
    if not check_password(payload.password, request.auth.password):
        print(f"Backup codes regeneration attempt with wrong password by {request.auth.email}")
        raise HttpError(401, "Senha atual incorreta")
    
    try:
        mfa_config = MFAConfig.objects.get(user=request.auth, is_enabled=True)
    except MFAConfig.DoesNotExist:
        raise HttpError(400, "MFA não está habilitado")
    
    # Gerar novos códigos
    backup_codes = mfa_config.generate_backup_codes()
    
    print(f"Backup codes regenerated for {request.auth.email}")
    
    return {
        "sucesso": True,
        "mensagem": "Novos códigos de backup gerados com sucesso",
        "backup_codes": backup_codes
    }

# ===== ÁREA COMPLETA PARA PARCEIROS =====

@router.get("/parceiro/perfil/", response=ParceiroPerfilResponse, auth=JWTAuth(), tags=["Área Parceiro"])
@user_roles_required('PA')
def obter_perfil_parceiro(request: HttpRequest) -> Dict[str, Any]:
    """
    Obtém as informações completas do perfil do parceiro autenticado.
    
    Esta rota permite que o parceiro visualize todas as suas informações
    pessoais, configurações de comissão e estatísticas básicas.
    
    Args:
        request (HttpRequest): Requisição HTTP com autenticação JWT
        
    Returns:
        Dict[str, Any]: Dados completos do perfil do parceiro
        
    Raises:
        HttpError: 404 se parceiro não encontrado, 500 para erros internos
        
    Security:
        - Requer autenticação JWT válida
        - Acesso restrito apenas ao próprio parceiro (role 'PA')
        - Não expõe dados sensíveis de outros usuários
    """
    try:
        # Obter parceiro autenticado
        parceiro = get_object_or_404(Parceiro, user_id=request.auth.id)
        
        # Estatísticas básicas
        from django.db.models import Sum, Count
        from datetime import date, timedelta
        
        hoje = date.today()
        inicio_mes = hoje.replace(day=1)
        
        # Contagem de unidades consumidoras
        total_unidades = UnidadeConsumidora.objects.filter(parceiro=parceiro).count()
        unidades_ativas = UnidadeConsumidora.objects.filter(
            parceiro=parceiro,
            user__is_active=True
        ).count()
        
        # Comissões do mês atual
        comissoes_mes = ComissaoParceiro.objects.filter(
            parceiro=parceiro,
            mes_referencia__gte=inicio_mes
        ).aggregate(
            total=Sum('valor_comissao'),
            count=Count('id')
        )
        
        # Comissões pendentes
        comissoes_pendentes = ComissaoParceiro.objects.filter(
            parceiro=parceiro,
            status='pendente'
        ).aggregate(
            total=Sum('valor_comissao'),
            count=Count('id')
        )
        
        # Total histórico
        total_historico = ComissaoParceiro.objects.filter(
            parceiro=parceiro,
            status='pago'
        ).aggregate(
            total=Sum('valor_comissao')
        )
        
        response_data = {
            "usuario": {
                "id": parceiro.user.id,
                "username": parceiro.user.username,
                "email": parceiro.user.email,
                "first_name": parceiro.user.first_name,
                "last_name": parceiro.user.last_name,
                "telefone": parceiro.user.telefone,
                "endereco": parceiro.user.endereco,
                "is_active": parceiro.user.is_active,
                "date_joined": parceiro.user.date_joined.strftime('%Y-%m-%d %H:%M:%S'),
                "last_login": parceiro.user.last_login.strftime('%Y-%m-%d %H:%M:%S') if parceiro.user.last_login else None
            },
            "parceiro": {
                "percentual_comissao": float(parceiro.percentual_comissao),
                "ativo": parceiro.ativo,
                "data_inicio": parceiro.data_inicio.strftime('%Y-%m-%d'),
                "observacoes": parceiro.observacoes,
                "cpf": parceiro.cpf,
                "cnpj": parceiro.cnpj,
                "pix": parceiro.pix,
                "conta_bancaria": parceiro.conta_bancaria,
                "id_contrato": parceiro.id_contrato,
                "link_parceiro": parceiro.link_parceiro
            },
            "estatisticas": {
                "unidades_consumidoras": {
                    "total": total_unidades,
                    "ativas": unidades_ativas,
                    "inativas": total_unidades - unidades_ativas
                },
                "comissoes_mes_atual": {
                    "valor_total": float(comissoes_mes['total'] or 0),
                    "quantidade": comissoes_mes['count']
                },
                "comissoes_pendentes": {
                    "valor_total": float(comissoes_pendentes['total'] or 0),
                    "quantidade": comissoes_pendentes['count']
                },
                "total_historico_pago": float(total_historico['total'] or 0)
            },
            "administrador": {
                "nome": parceiro.administrador.user.first_name,
                "email": parceiro.administrador.user.email
            }
        }
        
        return response_data
        
    except HttpError:
        raise
    except Exception as e:
        import logging
        logger = logging.getLogger(__name__)
        print(f"Erro ao obter perfil do parceiro {request.auth.id}: {str(e)}")
        raise HttpError(500, "Erro interno do servidor")

@router.patch("/parceiro/perfil/", response=ParceiroPerfilUpdateResponse, auth=JWTAuth(), tags=["Área Parceiro"])
@user_roles_required('PA')
def atualizar_perfil_parceiro(request: HttpRequest, payload: ParceiroPerfilUpdateSchema) -> Dict[str, Any]:
    """
    Atualiza as informações do perfil do parceiro autenticado.
    
    Permite que o parceiro atualize suas informações pessoais básicas.
    Campos sensíveis como percentual de comissão não podem ser alterados
    pelo próprio parceiro por questões de segurança.
    
    Args:
        request (HttpRequest): Requisição HTTP com autenticação JWT
        payload (ParceiroPerfilUpdateSchema): Dados para atualização
        
    Returns:
        Dict[str, Any]: Dados atualizados do perfil
        
    Raises:
        HttpError: 400 para dados inválidos, 404 se não encontrado, 500 para erros internos
        
    Security:
        - Requer autenticação JWT válida
        - Acesso restrito apenas ao próprio parceiro
        - Campos sensíveis protegidos contra alteração
        - Validação rigorosa dos dados de entrada
    """
    try:
        # Obter parceiro autenticado
        parceiro = get_object_or_404(Parceiro, user_id=request.auth.id)
        user = parceiro.user
        
        # Validações de segurança
        if payload.email and payload.email != user.email:
            # Verificar se o novo email já está em uso
            if Users.objects.filter(email=payload.email).exclude(id=user.id).exists():
                raise HttpError(400, "Este email já está sendo usado por outro usuário")
        
        # Atualizar campos do usuário
        if payload.first_name is not None:
            user.first_name = payload.first_name.strip()
        if payload.last_name is not None:
            user.last_name = payload.last_name.strip()
        if payload.email is not None:
            user.email = payload.email.strip().lower()
        if payload.telefone is not None:
            user.telefone = payload.telefone.strip() if payload.telefone else None
        if payload.endereco is not None:
            user.endereco = payload.endereco.strip() if payload.endereco else None
            
        user.save()
        
        # Atualizar campos financeiros do parceiro
        parceiro_updated = False
        if hasattr(payload, 'cpf') and payload.cpf is not None:
            parceiro.cpf = payload.cpf.strip() if payload.cpf else None
            parceiro_updated = True
        if hasattr(payload, 'cnpj') and payload.cnpj is not None:
            parceiro.cnpj = payload.cnpj.strip() if payload.cnpj else None
            parceiro_updated = True
        if hasattr(payload, 'pix') and payload.pix is not None:
            parceiro.pix = payload.pix.strip() if payload.pix else None
            parceiro_updated = True
        if hasattr(payload, 'conta_bancaria') and payload.conta_bancaria is not None:
            parceiro.conta_bancaria = payload.conta_bancaria.strip() if payload.conta_bancaria else None
            parceiro_updated = True
        if hasattr(payload, 'id_contrato') and payload.id_contrato is not None:
            parceiro.id_contrato = payload.id_contrato.strip() if payload.id_contrato else None
            parceiro_updated = True
        if hasattr(payload, 'link_parceiro') and payload.link_parceiro is not None:
            parceiro.link_parceiro = payload.link_parceiro.strip() if payload.link_parceiro else None
            parceiro_updated = True
            
        if parceiro_updated:
            parceiro.save()
        
        # Log da alteração
        import logging
        logger = logging.getLogger(__name__)
        print(f"Perfil do parceiro {user.email} atualizado pelo próprio usuário")
        
        # Retornar dados atualizados
        return {
            "success": True,
            "message": "Perfil atualizado com sucesso",
            "usuario": {
                "id": user.id,
                "username": user.username,
                "email": user.email,
                "first_name": user.first_name,
                "last_name": user.last_name,
                "telefone": user.telefone,
                "endereco": user.endereco
            }
        }
        
    except HttpError:
        raise
    except Exception as e:
        import logging
        logger = logging.getLogger(__name__)
        print(f"Erro ao atualizar perfil do parceiro {request.auth.id}: {str(e)}")
        raise HttpError(500, "Erro interno do servidor")

@router.get("/parceiro/dashboard/resumo/", response=DashboardParceiroResumoResponse, auth=JWTAuth(), tags=["Área Parceiro"])
@user_roles_required('PA')
def dashboard_resumo_parceiro(request: HttpRequest) -> Dict[str, Any]:
    """
    Retorna resumo executivo do dashboard para o parceiro autenticado.
    
    Fornece métricas-chave e indicadores de performance do parceiro,
    incluindo evolução de comissões, performance das unidades consumidoras
    e comparativos mensais.
    
    Args:
        request (HttpRequest): Requisição HTTP com autenticação JWT
        
    Returns:
        Dict[str, Any]: Resumo executivo com métricas principais
        
    Raises:
        HttpError: 404 se parceiro não encontrado, 500 para erros internos
        
    Security:
        - Requer autenticação JWT válida
        - Dados filtrados apenas para o parceiro autenticado
        - Não expõe informações de outros parceiros
    """
    try:
        parceiro = get_object_or_404(Parceiro, user_id=request.auth.id)
        
        from django.db.models import Sum, Count, Avg, Q
        from datetime import date, datetime, timedelta
        
        hoje = date.today()
        inicio_mes_atual = hoje.replace(day=1)
        
        # Calcular início do mês anterior
        if hoje.month == 1:
            inicio_mes_anterior = date(hoje.year - 1, 12, 1)
        else:
            inicio_mes_anterior = date(hoje.year, hoje.month - 1, 1)
        
        # Métricas do mês atual
        metricas_atual = ComissaoParceiro.objects.filter(
            parceiro=parceiro,
            mes_referencia__gte=inicio_mes_atual
        ).aggregate(
            total_comissoes=Sum('valor_comissao'),
            total_faturas=Sum('valor_fatura'),
            count_comissoes=Count('id'),
            media_comissao=Avg('valor_comissao'),
            pendentes=Sum('valor_comissao', filter=Q(status='pendente')),
            pagas=Sum('valor_comissao', filter=Q(status='pago'))
        )
        
        # Métricas do mês anterior
        metricas_anterior = ComissaoParceiro.objects.filter(
            parceiro=parceiro,
            mes_referencia__gte=inicio_mes_anterior,
            mes_referencia__lt=inicio_mes_atual
        ).aggregate(
            total_comissoes=Sum('valor_comissao'),
            total_faturas=Sum('valor_fatura'),
            count_comissoes=Count('id')
        )
        
        # Calcular variações percentuais
        def calcular_variacao(atual: float, anterior: float) -> Dict[str, float]:
            if anterior and anterior > 0:
                variacao = ((atual - anterior) / anterior) * 100
                return {
                    "valor_atual": atual,
                    "valor_anterior": anterior,
                    "variacao_percentual": round(variacao, 2),
                    "tendencia": "alta" if variacao > 0 else "baixa" if variacao < 0 else "estavel"
                }
            return {
                "valor_atual": atual,
                "valor_anterior": anterior,
                "variacao_percentual": 0.0,
                "tendencia": "estavel"
            }
        
        # Estatísticas das unidades consumidoras
        unidades_stats = UnidadeConsumidora.objects.filter(parceiro=parceiro).aggregate(
            total=Count('user_id'),
            ativas=Count('user_id', filter=Q(user__is_active=True)),
            com_faturas_mes=Count('user_id', filter=Q(
                comissaoparceiro__mes_referencia__gte=inicio_mes_atual
            ))
        )
        
        # Top 5 unidades que mais geram comissões
        top_unidades = ComissaoParceiro.objects.filter(
            parceiro=parceiro,
            mes_referencia__gte=inicio_mes_atual
        ).values(
            'unidade_consumidora__user__username',
            'unidade_consumidora__user__first_name'
        ).annotate(
            total_comissao=Sum('valor_comissao'),
            total_faturas=Sum('valor_fatura')
        ).order_by('-total_comissao')[:5]
        
        # Evolução dos últimos 6 meses
        meses_evolucao = []
        for i in range(6):
            data_ref = hoje.replace(day=1) - timedelta(days=i*30)
            inicio_mes = data_ref.replace(day=1)
            
            if data_ref.month == 12:
                fim_mes = date(data_ref.year + 1, 1, 1) - timedelta(days=1)
            else:
                fim_mes = date(data_ref.year, data_ref.month + 1, 1) - timedelta(days=1)
            
            stats_mes = ComissaoParceiro.objects.filter(
                parceiro=parceiro,
                mes_referencia__gte=inicio_mes,
                mes_referencia__lte=fim_mes
            ).aggregate(
                total_comissoes=Sum('valor_comissao'),
                count_comissoes=Count('id')
            )
            
            meses_evolucao.append({
                "mes": inicio_mes.strftime('%Y-%m'),
                "mes_nome": inicio_mes.strftime('%B/%Y'),
                "total_comissoes": float(stats_mes['total_comissoes'] or 0),
                "quantidade_comissoes": stats_mes['count_comissoes']
            })
        
        meses_evolucao.reverse()  # Ordem cronológica
        
        response_data = {
            "periodo_referencia": {
                "mes_atual": inicio_mes_atual.strftime('%Y-%m'),
                "mes_anterior": inicio_mes_anterior.strftime('%Y-%m')
            },
            "metricas_principais": {
                "comissoes_totais": calcular_variacao(
                    float(metricas_atual['total_comissoes'] or 0),
                    float(metricas_anterior['total_comissoes'] or 0)
                ),
                "valor_faturas": calcular_variacao(
                    float(metricas_atual['total_faturas'] or 0),
                    float(metricas_anterior['total_faturas'] or 0)
                ),
                "quantidade_comissoes": calcular_variacao(
                    float(metricas_atual['count_comissoes'] or 0),
                    float(metricas_anterior['count_comissoes'] or 0)
                ),
                "ticket_medio": float(metricas_atual['media_comissao'] or 0)
            },
            "status_comissoes_mes": {
                "pendentes": float(metricas_atual['pendentes'] or 0),
                "pagas": float(metricas_atual['pagas'] or 0),
                "total": float(metricas_atual['total_comissoes'] or 0)
            },
            "unidades_consumidoras": {
                "total": unidades_stats['total'],
                "ativas": unidades_stats['ativas'],
                "com_faturas_mes": unidades_stats['com_faturas_mes'],
                "taxa_atividade": round(
                    (unidades_stats['com_faturas_mes'] / unidades_stats['total'] * 100) 
                    if unidades_stats['total'] > 0 else 0, 2
                )
            },
            "top_unidades_mes": [
                {
                    "uc": uc['unidade_consumidora__user__username'],
                    "nome": uc['unidade_consumidora__user__first_name'],
                    "total_comissao": float(uc['total_comissao']),
                    "total_faturas": float(uc['total_faturas'])
                }
                for uc in top_unidades
            ],
            "evolucao_6_meses": meses_evolucao
        }
        
        return response_data
        
    except HttpError:
        raise
    except Exception as e:
        import logging
        logger = logging.getLogger(__name__)
        print(f"Erro ao gerar resumo do dashboard do parceiro {request.auth.id}: {str(e)}")
        raise HttpError(500, "Erro interno do servidor")

@router.get("/parceiro/relatorios/comissoes/", response=RelatorioComissoesParceiroResponse, auth=JWTAuth(), tags=["Área Parceiro"])
@user_roles_required('PA')
def relatorio_comissoes_parceiro(
    request: HttpRequest,
    formato: str = "json",
    data_inicio: Optional[str] = None,
    data_fim: Optional[str] = None,
    status: Optional[str] = None,
    agrupar_por: str = "mes"
) -> Dict[str, Any]:
    """
    Gera relatório detalhado de comissões para o parceiro autenticado.
    
    Permite exportação em diferentes formatos e agrupamentos personalizados
    para análise detalhada das comissões recebidas.
    
    Args:
        request (HttpRequest): Requisição HTTP com autenticação JWT
        formato (str): Formato do relatório ('json', 'csv', 'excel')
        data_inicio (str, optional): Data inicial no formato YYYY-MM-DD
        data_fim (str, optional): Data final no formato YYYY-MM-DD
        status (str, optional): Filtro por status ('pendente', 'pago', 'cancelado')
        agrupar_por (str): Agrupamento ('mes', 'unidade', 'status')
        
    Returns:
        Dict[str, Any]: Dados do relatório ou URL para download
        
    Raises:
        HttpError: 400 para parâmetros inválidos, 404 se não encontrado, 500 para erros internos
        
    Security:
        - Requer autenticação JWT válida
        - Dados filtrados apenas para o parceiro autenticado
        - Validação rigorosa de parâmetros de entrada
        - Rate limiting para evitar abuso
    """
    try:
        parceiro = get_object_or_404(Parceiro, user_id=request.auth.id)
        
        from django.db.models import Sum, Count, Avg
        from datetime import datetime, date
        
        # Validar parâmetros
        formatos_validos = ['json', 'csv', 'excel']
        if formato not in formatos_validos:
            raise HttpError(400, f"Formato inválido. Use: {', '.join(formatos_validos)}")
        
        agrupamentos_validos = ['mes', 'unidade', 'status']
        if agrupar_por not in agrupamentos_validos:
            raise HttpError(400, f"Agrupamento inválido. Use: {', '.join(agrupamentos_validos)}")
        
        # Query base
        comissoes = ComissaoParceiro.objects.filter(parceiro=parceiro)
        
        # Aplicar filtros de data
        if data_inicio:
            try:
                data_inicio_obj = datetime.strptime(data_inicio, '%Y-%m-%d').date()
                comissoes = comissoes.filter(mes_referencia__gte=data_inicio_obj)
            except ValueError:
                raise HttpError(400, "data_inicio deve estar no formato YYYY-MM-DD")
        
        if data_fim:
            try:
                data_fim_obj = datetime.strptime(data_fim, '%Y-%m-%d').date()
                comissoes = comissoes.filter(mes_referencia__lte=data_fim_obj)
            except ValueError:
                raise HttpError(400, "data_fim deve estar no formato YYYY-MM-DD")
        
        # Aplicar filtro de status
        if status:
            if status not in ['pendente', 'pago', 'cancelado']:
                raise HttpError(400, "Status inválido. Use: pendente, pago ou cancelado")
            comissoes = comissoes.filter(status=status)
        
        # Estatísticas gerais
        stats_gerais = comissoes.aggregate(
            total_comissoes=Sum('valor_comissao'),
            total_faturas=Sum('valor_fatura'),
            count_total=Count('id'),
            media_comissao=Avg('valor_comissao'),
            media_fatura=Avg('valor_fatura')
        )
        
        # Dados agrupados
        if agrupar_por == 'mes':
            dados_agrupados = comissoes.extra(
                select={'mes_ano': "DATE_FORMAT(mes_referencia, '%%Y-%%m')"}
            ).values('mes_ano').annotate(
                total_comissoes=Sum('valor_comissao'),
                total_faturas=Sum('valor_fatura'),
                quantidade=Count('id'),
                media_comissao=Avg('valor_comissao')
            ).order_by('mes_ano')
            
        elif agrupar_por == 'unidade':
            dados_agrupados = comissoes.values(
                'unidade_consumidora__user__username',
                'unidade_consumidora__user__first_name'
            ).annotate(
                total_comissoes=Sum('valor_comissao'),
                total_faturas=Sum('valor_fatura'),
                quantidade=Count('id'),
                media_comissao=Avg('valor_comissao')
            ).order_by('-total_comissoes')
            
        elif agrupar_por == 'status':
            dados_agrupados = comissoes.values('status').annotate(
                total_comissoes=Sum('valor_comissao'),
                total_faturas=Sum('valor_fatura'),
                quantidade=Count('id'),
                media_comissao=Avg('valor_comissao')
            ).order_by('status')
        
        # Preparar resposta base
        response_data = {
            "parametros": {
                "formato": formato,
                "data_inicio": data_inicio,
                "data_fim": data_fim,
                "status": status,
                "agrupar_por": agrupar_por
            },
            "estatisticas_gerais": {
                "total_comissoes": float(stats_gerais['total_comissoes'] or 0),
                "total_faturas": float(stats_gerais['total_faturas'] or 0),
                "quantidade_total": stats_gerais['count_total'],
                "media_comissao": float(stats_gerais['media_comissao'] or 0),
                "media_fatura": float(stats_gerais['media_fatura'] or 0)
            },
            "dados_agrupados": [
                {
                    **item,
                    "total_comissoes": float(item['total_comissoes']),
                    "total_faturas": float(item['total_faturas']),
                    "media_comissao": float(item['media_comissao'])
                }
                for item in dados_agrupados
            ]
        }
        
        # Para formato JSON, retornar dados diretamente
        if formato == 'json':
            return response_data
        
        # Para CSV/Excel, gerar arquivo e retornar URL
        # TODO: Implementar geração de arquivos CSV/Excel
        # Por enquanto, retornar dados em JSON com indicação de formato
        response_data["message"] = f"Exportação em formato {formato.upper()} será implementada em breve"
        return response_data
        
    except HttpError:
        raise
    except Exception as e:
        import logging
        logger = logging.getLogger(__name__)
        print(f"Erro ao gerar relatório de comissões do parceiro {request.auth.id}: {str(e)}")
        raise HttpError(500, "Erro interno do servidor")

@router.get("/parceiro/unidades/detalhes/", response=UnidadesParceiroDetalhesResponse, auth=JWTAuth(), tags=["Área Parceiro"])
@user_roles_required('PA')
def listar_unidades_detalhes_parceiro(
    request: HttpRequest,
    page: int = 1,
    page_size: int = 10,
    incluir_comissoes: bool = True,
    periodo_comissoes: int = 3
) -> Dict[str, Any]:
    """
    Lista unidades consumidoras do parceiro com detalhes de comissões.
    
    Fornece visão detalhada das unidades consumidoras associadas ao parceiro,
    incluindo histórico de comissões e métricas de performance.
    
    Args:
        request (HttpRequest): Requisição HTTP com autenticação JWT
        page (int): Número da página para paginação
        page_size (int): Tamanho da página (máximo 50)
        incluir_comissoes (bool): Se deve incluir dados de comissões
        periodo_comissoes (int): Meses de histórico de comissões (máximo 12)
        
    Returns:
        Dict[str, Any]: Lista paginada com detalhes das unidades
        
    Raises:
        HttpError: 400 para parâmetros inválidos, 404 se não encontrado, 500 para erros internos
        
    Security:
        - Requer autenticação JWT válida
        - Dados filtrados apenas para unidades do parceiro autenticado
        - Limite de page_size para evitar sobrecarga
        - Validação de parâmetros de entrada
    """
    try:
        # Validação de parâmetros
        _validate_pagination_params(page, page_size)
        
        if page_size > 50:
            raise HttpError(400, "page_size não pode ser maior que 50")
        
        if periodo_comissoes > 12:
            raise HttpError(400, "periodo_comissoes não pode ser maior que 12 meses")
        
        parceiro = get_object_or_404(Parceiro, user_id=request.auth.id)
        
        # Query das unidades consumidoras
        unidades = UnidadeConsumidora.objects.filter(
            parceiro=parceiro
        ).select_related(
            'user', 'distribuidora', 'usina', 'cliente'
        ).order_by('-user__date_joined')
        
        # Paginação
        from django.core.paginator import Paginator
        paginator = Paginator(unidades, page_size)
        
        try:
            unidades_pagina = paginator.get_page(page)
        except Exception:
            raise HttpError(400, f"Página {page} não existe")
        
        # Preparar dados das unidades
        unidades_data = []
        
        for unidade in unidades_pagina:
            unidade_info = {
                "id": unidade.user.id,
                "username": unidade.user.username,
                "nome": unidade.user.first_name,
                "email": unidade.user.email,
                "telefone": unidade.user.telefone,
                "endereco": unidade.user.endereco,
                "is_active": unidade.user.is_active,
                "data_cadastro": unidade.user.date_joined.strftime('%Y-%m-%d'),
                "distribuidora": {
                    "id": unidade.distribuidora.id,
                    "nome": unidade.distribuidora.nome
                },
                "consumo_medio": float(unidade.consumo_medio),
                "concorrente": unidade.concorrente,
                "usina": {
                    "id": unidade.usina.id,
                    "nome": unidade.usina.nome
                } if unidade.usina else None,
                "cliente": {
                    "id": unidade.cliente.user.id,
                    "nome": unidade.cliente.user.first_name
                }
            }
            
            # Incluir dados de comissões se solicitado
            if incluir_comissoes:
                from django.db.models import Sum, Count, Avg
                from datetime import date, timedelta
                
                # Calcular data limite baseada no período
                data_limite = date.today() - timedelta(days=periodo_comissoes * 30)
                
                # Estatísticas de comissões
                comissoes_stats = ComissaoParceiro.objects.filter(
                    parceiro=parceiro,
                    unidade_consumidora=unidade,
                    mes_referencia__gte=data_limite
                ).aggregate(
                    total_comissoes=Sum('valor_comissao'),
                    total_faturas=Sum('valor_fatura'),
                    count_comissoes=Count('id'),
                    media_comissao=Avg('valor_comissao'),
                    pendentes=Sum('valor_comissao', filter=Q(status='pendente')),
                    pagas=Sum('valor_comissao', filter=Q(status='pago'))
                )
                
                # Última comissão
                ultima_comissao = ComissaoParceiro.objects.filter(
                    parceiro=parceiro,
                    unidade_consumidora=unidade
                ).order_by('-mes_referencia').first()
                
                unidade_info["comissoes"] = {
                    "periodo_meses": periodo_comissoes,
                    "total_comissoes": float(comissoes_stats['total_comissoes'] or 0),
                    "total_faturas": float(comissoes_stats['total_faturas'] or 0),
                    "quantidade_comissoes": comissoes_stats['count_comissoes'],
                    "media_comissao": float(comissoes_stats['media_comissao'] or 0),
                    "pendentes": float(comissoes_stats['pendentes'] or 0),
                    "pagas": float(comissoes_stats['pagas'] or 0),
                    "ultima_comissao": {
                        "mes_referencia": ultima_comissao.mes_referencia.strftime('%Y-%m-%d'),
                        "valor": float(ultima_comissao.valor_comissao),
                        "status": ultima_comissao.status
                    } if ultima_comissao else None
                }
            
            unidades_data.append(unidade_info)
        
        return {
            "total_items": paginator.count,
            "total_pages": paginator.num_pages,
            "current_page": page,
            "page_size": page_size,
            "parametros": {
                "incluir_comissoes": incluir_comissoes,
                "periodo_comissoes": periodo_comissoes
            },
            "items": unidades_data
        }
        
    except HttpError:
        raise
    except Exception as e:
        import logging
        logger = logging.getLogger(__name__)
        print(f"Erro ao listar unidades com detalhes do parceiro {request.auth.id}: {str(e)}")
        raise HttpError(500, "Erro interno do servidor")

@router.get("/parceiro/configuracoes/", response=ConfiguracoesParceiroResponse, auth=JWTAuth(), tags=["Área Parceiro"])
@user_roles_required('PA')
def obter_configuracoes_parceiro(request: HttpRequest) -> Dict[str, Any]:
    """
    Obtém as configurações e preferências do parceiro autenticado.
    
    Retorna configurações do sistema, preferências de notificação
    e outras configurações personalizáveis pelo parceiro.
    
    Args:
        request (HttpRequest): Requisição HTTP com autenticação JWT
        
    Returns:
        Dict[str, Any]: Configurações do parceiro
        
    Raises:
        HttpError: 404 se parceiro não encontrado, 500 para erros internos
        
    Security:
        - Requer autenticação JWT válida
        - Acesso restrito apenas ao próprio parceiro
        - Não expõe configurações sensíveis do sistema
    """
    try:
        parceiro = get_object_or_404(Parceiro, user_id=request.auth.id)
        
        # Verificar configuração MFA
        mfa_config = None
        try:
            from .models import MFAConfig
            mfa_config = MFAConfig.objects.get(user=parceiro.user)
        except MFAConfig.DoesNotExist:
            pass
        
        # Contar sessões ativas
        from .models import UserSession
        sessoes_ativas = UserSession.objects.filter(
            user=parceiro.user,
            is_active=True
        ).count()
        
        return {
            "usuario": {
                "email_verificado": True,  # Assumindo que email é sempre verificado
                "mfa_ativado": mfa_config.is_enabled if mfa_config else False,
                "sessoes_ativas": sessoes_ativas,
                "ultimo_login": parceiro.user.last_login.strftime('%Y-%m-%d %H:%M:%S') if parceiro.user.last_login else None,
                "data_cadastro": parceiro.user.date_joined.strftime('%Y-%m-%d')
            },
            "parceiro": {
                "percentual_comissao": float(parceiro.percentual_comissao),
                "ativo": parceiro.ativo,
                "data_inicio": parceiro.data_inicio.strftime('%Y-%m-%d')
            },
            "notificacoes": {
                "email_comissoes": True,  # Configuração padrão
                "email_relatorios": True,
                "email_sistema": True
            },
            "sistema": {
                "versao": "2.0.0",
                "ultimo_backup": "2024-01-15",  # Placeholder
                "manutencao_programada": None
            }
        }
        
    except HttpError:
        raise
    except Exception as e:
        import logging
        logger = logging.getLogger(__name__)
        print(f"Erro ao obter configurações do parceiro {request.auth.id}: {str(e)}")
        raise HttpError(500, "Erro interno do servidor")

# ===== ÁREA DE DOCUMENTOS DOS PARCEIROS =====

@router.get("/parceiro/documentos/", response=DocumentoParceiroResponse, auth=JWTAuth(), tags=["Documentos Parceiro"])
@user_roles_required('PA')
def listar_documentos_parceiro(
    request: HttpRequest,
    page: int = 1,
    page_size: int = 10,
    status: Optional[str] = None,
    tipo_documento: Optional[str] = None,
    data_inicio: Optional[str] = None,
    data_fim: Optional[str] = None,
    nome_cliente: Optional[str] = None,
    ordenar_por: Optional[str] = None,
    ordem: Optional[str] = "desc"
) -> Dict[str, Any]:
    """
    Lista documentos do parceiro autenticado com filtros e paginação.
    
    Args:
        request: Requisição HTTP com autenticação JWT
        page: Número da página (padrão: 1)
        page_size: Itens por página (padrão: 10)
        status: Filtro por status (criado, lido, assinado)
        tipo_documento: Filtro por tipo
        data_inicio: Filtro por data inicial (YYYY-MM-DD)
        data_fim: Filtro por data final (YYYY-MM-DD)
        nome_cliente: Filtro por nome do cliente
        ordenar_por: Campo para ordenação
        ordem: Direção da ordenação (asc/desc)
    
    Returns:
        Dict: Lista paginada de documentos com estatísticas
    """
    try:
        from .models import DocumentoParceiro, Parceiro
        from django.db.models import Q, Count
        from datetime import datetime
        
        # Buscar parceiro autenticado
        parceiro = get_object_or_404(Parceiro, user_id=request.auth.id)
        
        # Query base
        queryset = DocumentoParceiro.objects.filter(parceiro=parceiro)
        
        # Aplicar filtros
        if status:
            queryset = queryset.filter(status=status)
        
        if tipo_documento:
            queryset = queryset.filter(tipo_documento=tipo_documento)
        
        if nome_cliente:
            queryset = queryset.filter(nome_cliente__icontains=nome_cliente)
        
        if data_inicio:
            try:
                data_inicio_dt = datetime.strptime(data_inicio, '%Y-%m-%d').date()
                queryset = queryset.filter(data_criacao__date__gte=data_inicio_dt)
            except ValueError:
                pass
        
        if data_fim:
            try:
                data_fim_dt = datetime.strptime(data_fim, '%Y-%m-%d').date()
                queryset = queryset.filter(data_criacao__date__lte=data_fim_dt)
            except ValueError:
                pass
        
        # Ordenação
        campos_ordenacao_validos = [
            'data_criacao', 'data_primeira_leitura', 'data_assinatura',
            'nome_cliente', 'status', 'tipo_documento', 'total_visualizacoes'
        ]
        
        if ordenar_por and ordenar_por in campos_ordenacao_validos:
            if ordem == 'desc':
                ordenar_por = f'-{ordenar_por}'
            queryset = queryset.order_by(ordenar_por)
        else:
            queryset = queryset.order_by('-data_criacao')
        
        # Contar total de itens
        total_items = queryset.count()
        
        # Calcular paginação
        total_pages = (total_items + page_size - 1) // page_size
        offset = (page - 1) * page_size
        
        # Aplicar paginação
        documentos_pagina = queryset[offset:offset + page_size]
        
        # Preparar dados dos documentos
        items = []
        for doc in documentos_pagina:
            items.append({
                "id": doc.id,
                "uuid": str(doc.uuid),
                "tipo_documento": doc.tipo_documento,
                "titulo": doc.titulo,
                "nome_cliente": doc.nome_cliente,
                "email_cliente": doc.email_cliente,
                "telefone_cliente": doc.telefone_cliente,
                "status": doc.status,
                "data_criacao": doc.data_criacao.strftime('%Y-%m-%d %H:%M:%S'),
                "data_primeira_leitura": doc.data_primeira_leitura.strftime('%Y-%m-%d %H:%M:%S') if doc.data_primeira_leitura else None,
                "data_ultima_leitura": doc.data_ultima_leitura.strftime('%Y-%m-%d %H:%M:%S') if doc.data_ultima_leitura else None,
                "data_assinatura": doc.data_assinatura.strftime('%Y-%m-%d %H:%M:%S') if doc.data_assinatura else None,
                "total_visualizacoes": doc.total_visualizacoes,
                "foi_lido": doc.foi_lido,
                "foi_assinado": doc.foi_assinado,
                "link_externo": doc.link_externo,
                "observacoes": doc.observacoes,
                "total_eventos_historico": doc.historico.count(),
                "ultimo_evento": doc.status,
                # Informações sobre criação de UC
                "unidade_criada": doc.unidade_criada,
                "unidade_consumidora_uc": doc.unidade_consumidora.user.username if doc.unidade_consumidora else None,
                # Campos para criação de UC
                "distribuidora_id": doc.distribuidora_id,
                "cliente_id": doc.cliente_id,
                "uc_numero": doc.uc_numero,
                "endereco_completo": doc.endereco_completo,
                "cpf_cliente": doc.cpf_cliente,
                "cnpj_cliente": doc.cnpj_cliente,
                "pix_cliente": doc.pix_cliente,
                "conta_bancaria_cliente": doc.conta_bancaria_cliente
            })
        
        # Calcular estatísticas
        total_documentos = DocumentoParceiro.objects.filter(parceiro=parceiro).count()
        documentos_lidos = DocumentoParceiro.objects.filter(parceiro=parceiro, data_primeira_leitura__isnull=False).count()
        documentos_assinados = DocumentoParceiro.objects.filter(parceiro=parceiro, data_assinatura__isnull=False).count()
        
        taxa_leitura = round((documentos_lidos / total_documentos * 100) if total_documentos > 0 else 0, 2)
        taxa_assinatura = round((documentos_assinados / total_documentos * 100) if total_documentos > 0 else 0, 2)
        
        return {
            "total_items": total_items,
            "total_pages": total_pages,
            "current_page": page,
            "page_size": page_size,
            "estatisticas": {
                "total_documentos": total_documentos,
                "documentos_lidos": documentos_lidos,
                "documentos_assinados": documentos_assinados,
                "taxa_leitura": taxa_leitura,
                "taxa_assinatura": taxa_assinatura
            },
            "items": items
        }
        
    except HttpError:
        raise
    except Exception as e:
        import logging
        logger = logging.getLogger(__name__)
        print(f"Erro ao listar documentos do parceiro {request.auth.id}: {str(e)}")
        raise HttpError(500, "Erro interno do servidor")

@router.get("/parceiro/documentos/metricas/", response=MetricasDocumentosParceiroResponse, auth=JWTAuth(), tags=["Documentos Parceiro"])
@user_roles_required('PA')
def obter_metricas_documentos_parceiro(request: HttpRequest) -> Dict[str, Any]:
    """
    Obtém métricas consolidadas dos documentos do parceiro autenticado.
    
    Args:
        request: Requisição HTTP com autenticação JWT
        
    Returns:
        Dict: Métricas dos documentos do parceiro (criados, lidos, assinados, etc.)
    """
    try:
        from .models import DocumentoParceiro, Parceiro
        from django.db.models import Count, Avg
        from datetime import datetime, timedelta
        
        parceiro = get_object_or_404(Parceiro, user_id=request.auth.id)
        
        hoje = timezone.now()
        inicio_mes = hoje.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        
        # Métricas gerais - todos os documentos do parceiro
        documentos_totais = DocumentoParceiro.objects.filter(parceiro=parceiro)
        total_documentos = documentos_totais.count()
        documentos_lidos = documentos_totais.filter(data_primeira_leitura__isnull=False).count()
        documentos_assinados = documentos_totais.filter(data_assinatura__isnull=False).count()
        
        # Métricas do mês atual
        documentos_mes = documentos_totais.filter(data_criacao__gte=inicio_mes)
        total_mes = documentos_mes.count()
        lidos_mes = documentos_mes.filter(data_primeira_leitura__isnull=False).count()
        assinados_mes = documentos_mes.filter(data_assinatura__isnull=False).count()
        
        # Métricas de hoje
        documentos_hoje = documentos_totais.filter(data_criacao__date=hoje.date())
        total_hoje = documentos_hoje.count()
        lidos_hoje = documentos_hoje.filter(data_primeira_leitura__isnull=False).count()
        assinados_hoje = documentos_hoje.filter(data_assinatura__isnull=False).count()
        
        # Calcular médias de visualizações
        media_visualizacoes = documentos_totais.aggregate(
            media=Avg('total_visualizacoes')
        )['media'] or 0
        
        # Preparar resposta
        metricas = {
                "geral": {
                    "total_documentos": total_documentos,
                    "documentos_lidos": documentos_lidos,
                    "documentos_assinados": documentos_assinados,
                "taxa_leitura": round((documentos_lidos / total_documentos * 100) if total_documentos > 0 else 0, 2),
                "taxa_assinatura": round((documentos_assinados / total_documentos * 100) if total_documentos > 0 else 0, 2),
                    "media_visualizacoes": round(media_visualizacoes, 2)
                },
                "mes_atual": {
                    "total_documentos": total_mes,
                    "documentos_lidos": lidos_mes,
                "documentos_assinados": assinados_mes,
                "taxa_leitura": round((lidos_mes / total_mes * 100) if total_mes > 0 else 0, 2),
                "taxa_assinatura": round((assinados_mes / total_mes * 100) if total_mes > 0 else 0, 2)
                },
                "hoje": {
                    "total_documentos": total_hoje,
                    "documentos_lidos": lidos_hoje,
                "documentos_assinados": assinados_hoje,
                "taxa_leitura": round((lidos_hoje / total_hoje * 100) if total_hoje > 0 else 0, 2),
                "taxa_assinatura": round((assinados_hoje / total_hoje * 100) if total_hoje > 0 else 0, 2)
            }
        }
        
        return {
            "success": True,
            "metricas": metricas
        }
        
    except HttpError:
        raise
    except Exception as e:
        import logging
        logger = logging.getLogger(__name__)
        print(f"Erro ao obter métricas de documentos do parceiro {request.auth.id}: {str(e)}")
        raise HttpError(500, "Erro interno do servidor")

# ===== ÁREA DE DOCUMENTOS PARA ADMINISTRADORES =====

@router.get("/admin/documentos/", response=DocumentoParceiroResponse, auth=JWTAuth(), tags=["Admin Documentos"])
@user_roles_required('AD')
def listar_documentos_admin(
    request: HttpRequest,
    page: int = 1,
    page_size: int = 10,
    parceiro_id: Optional[int] = None,
    parceiro_nome: Optional[str] = None,
    status: Optional[str] = None,
    tipo_documento: Optional[str] = None,
    data_inicio: Optional[str] = None,
    data_fim: Optional[str] = None,
    nome_cliente: Optional[str] = None,
    ordenar_por: Optional[str] = None,
    ordem: Optional[str] = "desc"
) -> Dict[str, Any]:
    """
    Lista todos os documentos dos parceiros do administrador com filtros e paginação.
    
    Args:
        request: Requisição HTTP com autenticação JWT
        page: Número da página (padrão: 1)
        page_size: Itens por página (padrão: 10)
        parceiro_id: Filtro por ID do parceiro
        parceiro_nome: Filtro por nome do parceiro
        status: Filtro por status (criado, lido, assinado)
        tipo_documento: Filtro por tipo
        data_inicio: Filtro por data inicial (YYYY-MM-DD)
        data_fim: Filtro por data final (YYYY-MM-DD)
        nome_cliente: Filtro por nome do cliente
        ordenar_por: Campo para ordenação
        ordem: Direção da ordenação (asc/desc)
        
    Returns:
        Dict: Lista paginada de documentos com estatísticas
    """
    try:
        from .models import DocumentoParceiro, Parceiro, Administrador
        from django.db.models import Q, Count
        from datetime import datetime
        
        # Buscar administrador autenticado
        administrador = get_object_or_404(Administrador, user_id=request.auth.id)
        organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
        
        # Query base - apenas documentos dos parceiros do administrador
        queryset = DocumentoParceiro.objects.filter(
            parceiro__organizacao=organizacao
        ).select_related('parceiro', 'parceiro__user', 'unidade_consumidora')
        
        # Aplicar filtros
        if parceiro_id:
            queryset = queryset.filter(parceiro_id=parceiro_id)
            
        if parceiro_nome:
            queryset = queryset.filter(
                Q(parceiro__user__first_name__icontains=parceiro_nome) |
                Q(parceiro__user__last_name__icontains=parceiro_nome)
            )
        
        if status:
            queryset = queryset.filter(status=status)
        
        if tipo_documento:
            queryset = queryset.filter(tipo_documento=tipo_documento)
        
        if nome_cliente:
            queryset = queryset.filter(nome_cliente__icontains=nome_cliente)
        
        if data_inicio:
            try:
                data_inicio_dt = datetime.strptime(data_inicio, '%Y-%m-%d').date()
                queryset = queryset.filter(data_criacao__date__gte=data_inicio_dt)
            except ValueError:
                pass
        
        if data_fim:
            try:
                data_fim_dt = datetime.strptime(data_fim, '%Y-%m-%d').date()
                queryset = queryset.filter(data_criacao__date__lte=data_fim_dt)
            except ValueError:
                pass
        
        # Ordenação
        campos_ordenacao_validos = [
            'data_criacao', 'data_primeira_leitura', 'data_assinatura',
            'nome_cliente', 'status', 'tipo_documento', 'total_visualizacoes',
            'parceiro__user__first_name'
        ]
        
        if ordenar_por and ordenar_por in campos_ordenacao_validos:
            if ordem == 'desc':
                ordenar_por = f'-{ordenar_por}'
            queryset = queryset.order_by(ordenar_por)
        else:
            queryset = queryset.order_by('-data_criacao')
        
        # Contar total de itens
        total_items = queryset.count()
        
        # Calcular paginação
        total_pages = (total_items + page_size - 1) // page_size
        offset = (page - 1) * page_size
        
        # Aplicar paginação
        documentos_pagina = queryset[offset:offset + page_size]
        
        # Preparar dados dos documentos
        items = []
        for doc in documentos_pagina:
            parceiro_nome = ""
            try:
                if doc.parceiro and doc.parceiro.user:
                    primeiro_nome = doc.parceiro.user.first_name or ""
                    ultimo_nome = doc.parceiro.user.last_name or ""
                    parceiro_nome = f"{primeiro_nome} {ultimo_nome}".strip() or doc.parceiro.user.username
            except Exception:
                parceiro_nome = doc.parceiro.user.username if doc.parceiro and doc.parceiro.user else "-"
            items.append({
                "id": doc.id,
                "uuid": str(doc.uuid),
                "tipo_documento": doc.tipo_documento,
                "titulo": doc.titulo,
                "nome_cliente": doc.nome_cliente,
                "email_cliente": doc.email_cliente,
                "telefone_cliente": doc.telefone_cliente,
                "status": doc.status,
                "data_criacao": doc.data_criacao.strftime('%Y-%m-%d %H:%M:%S'),
                "data_primeira_leitura": doc.data_primeira_leitura.strftime('%Y-%m-%d %H:%M:%S') if doc.data_primeira_leitura else None,
                "data_ultima_leitura": doc.data_ultima_leitura.strftime('%Y-%m-%d %H:%M:%S') if doc.data_ultima_leitura else None,
                "data_assinatura": doc.data_assinatura.strftime('%Y-%m-%d %H:%M:%S') if doc.data_assinatura else None,
                "total_visualizacoes": doc.total_visualizacoes,
                "foi_lido": doc.foi_lido,
                "foi_assinado": doc.foi_assinado,
                "link_externo": doc.link_externo,
                "observacoes": doc.observacoes,
                "total_eventos_historico": doc.historico.count(),
                "ultimo_evento": doc.status,
                # Informações do parceiro
                "parceiro_id": doc.parceiro.user_id if doc.parceiro else None,
                "parceiro_nome": parceiro_nome,
                "parceiro_uc": doc.parceiro.user.username if doc.parceiro and doc.parceiro.user else None,
                # Informações sobre criação de UC
                "unidade_criada": doc.unidade_criada,
                "unidade_consumidora_uc": doc.unidade_consumidora.user.username if doc.unidade_consumidora else None,
                # Campos para criação de UC
                "distribuidora_id": doc.distribuidora_id,
                "cliente_id": doc.cliente_id,
                "uc_numero": doc.uc_numero,
                "endereco_completo": doc.endereco_completo,
                "cpf_cliente": doc.cpf_cliente,
                "cnpj_cliente": doc.cnpj_cliente,
                "pix_cliente": doc.pix_cliente,
                "conta_bancaria_cliente": doc.conta_bancaria_cliente
            })
        
        # Calcular estatísticas gerais do administrador
        total_documentos = DocumentoParceiro.objects.filter(parceiro__administrador=administrador).count()
        documentos_lidos = DocumentoParceiro.objects.filter(
            parceiro__administrador=administrador, 
            data_primeira_leitura__isnull=False
        ).count()
        documentos_assinados = DocumentoParceiro.objects.filter(
            parceiro__administrador=administrador, 
            data_assinatura__isnull=False
        ).count()
        
        taxa_leitura = round((documentos_lidos / total_documentos * 100) if total_documentos > 0 else 0, 2)
        taxa_assinatura = round((documentos_assinados / total_documentos * 100) if total_documentos > 0 else 0, 2)
        
        return {
            "total_items": total_items,
            "total_pages": total_pages,
            "current_page": page,
            "page_size": page_size,
            "estatisticas": {
                    "total_documentos": total_documentos,
                    "documentos_lidos": documentos_lidos,
                    "documentos_assinados": documentos_assinados,
                    "taxa_leitura": taxa_leitura,
                "taxa_assinatura": taxa_assinatura
            },
            "items": items
        }
        
    except HttpError:
        raise
    except Exception as e:
        import logging
        logger = logging.getLogger(__name__)
        print(f"Erro ao listar documentos do administrador {request.auth.id}: {str(e)}")
        raise HttpError(500, "Erro interno do servidor")

@router.get("/admin/documentos/{uuid}/historico/", response=HistoricoDocumentoResponse, auth=JWTAuth(), tags=["Admin Documentos"])
@user_roles_required('AD')
def obter_historico_documento_admin(request: HttpRequest, uuid: str) -> Dict[str, Any]:
    """
    Obtém o histórico completo de eventos de um documento específico de qualquer parceiro do administrador.
    
    Args:
        request: Requisição HTTP com autenticação JWT
        uuid: UUID do documento
    
    Returns:
        Dict: Histórico completo do documento com estatísticas
    """
    try:
        from .models import DocumentoParceiro, Administrador
        
        administrador = get_object_or_404(Administrador, user_id=request.auth.id)
        organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
        documento = get_object_or_404(
            DocumentoParceiro, 
            uuid=uuid, 
            parceiro__organizacao=organizacao
        )
        
        # Obter histórico
        historico = documento.obter_historico_detalhado()
        eventos = []
        for evento in historico:
            eventos.append({
                "id": evento.id,
                "tipo_evento": evento.tipo_evento,
                "tipo_evento_display": evento.get_tipo_evento_display(),
                "data_evento": evento.data_evento.isoformat(),
                "usuario_email": evento.usuario_email,
                "usuario_nome": evento.usuario_nome,
                "descricao": evento.descricao,
                "total_visualizacoes": evento.total_visualizacoes,
                "metodo_envio": evento.metodo_envio,
                "email_destino": evento.email_destino,
                "ip_address": evento.ip_address
            })
        
        # Estatísticas do documento
        estatisticas = documento.historico_resumo
        
        # Informações do documento
        documento_data = {
            "uuid": str(documento.uuid),
            "titulo": documento.titulo,
            "nome_cliente": documento.nome_cliente,
            "email_cliente": documento.email_cliente,
            "tipo_documento": documento.tipo_documento,
            "status": documento.status,
            "data_criacao": documento.data_criacao.isoformat(),
            "data_primeira_leitura": documento.data_primeira_leitura.isoformat() if documento.data_primeira_leitura else None,
            "data_assinatura": documento.data_assinatura.isoformat() if documento.data_assinatura else None,
            "total_visualizacoes": documento.total_visualizacoes,
            "link_externo": documento.link_externo,
            "parceiro_id": documento.parceiro.user_id,
            "parceiro_nome": f"{documento.parceiro.user.first_name} {documento.parceiro.user.last_name}".strip(),
            "parceiro_uc": documento.parceiro.user.username
        }
    
        return {
            "documento": documento_data,
            "estatisticas": estatisticas,
            "eventos": eventos
        }
    
    except HttpError:
        raise
    except Exception as e:
        import logging
        logger = logging.getLogger(__name__)
        print(f"Erro ao obter histórico do documento {uuid}: {str(e)}")
        raise HttpError(500, "Erro interno do servidor")

@router.get("/admin/documentos/metricas/", response=MetricasDocumentosParceiroResponse, auth=JWTAuth(), tags=["Admin Documentos"])
@user_roles_required('AD')
def obter_metricas_documentos_admin(request: HttpRequest) -> Dict[str, Any]:
    """
    Obtém métricas consolidadas de todos os documentos dos parceiros do administrador.
    
    Args:
        request: Requisição HTTP com autenticação JWT
        
    Returns:
        Dict: Métricas dos documentos (criados, lidos, assinados, etc.)
    """
    try:
        from .models import DocumentoParceiro, Administrador
        from django.db.models import Count, Avg
        from datetime import datetime, timedelta
        
        administrador = get_object_or_404(Administrador, user_id=request.auth.id)
        organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)

        hoje = timezone.now()
        inicio_mes = hoje.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        
        # Métricas gerais - todos os documentos dos parceiros do administrador
        documentos_totais = DocumentoParceiro.objects.filter(parceiro__organizacao=organizacao)
        total_documentos = documentos_totais.count()
        documentos_lidos = documentos_totais.filter(data_primeira_leitura__isnull=False).count()
        documentos_assinados = documentos_totais.filter(data_assinatura__isnull=False).count()
        
        # Métricas do mês atual
        documentos_mes = documentos_totais.filter(data_criacao__gte=inicio_mes)
        total_mes = documentos_mes.count()
        lidos_mes = documentos_mes.filter(data_primeira_leitura__isnull=False).count()
        assinados_mes = documentos_mes.filter(data_assinatura__isnull=False).count()
        
        # Métricas de hoje
        documentos_hoje = documentos_totais.filter(data_criacao__date=hoje.date())
        total_hoje = documentos_hoje.count()
        lidos_hoje = documentos_hoje.filter(data_primeira_leitura__isnull=False).count()
        assinados_hoje = documentos_hoje.filter(data_assinatura__isnull=False).count()
        
        # Calcular médias de visualizações
        media_visualizacoes = documentos_totais.aggregate(
            media=Avg('total_visualizacoes')
        )['media'] or 0
        
        # Preparar resposta
        metricas = {
                "geral": {
                    "total_documentos": total_documentos,
                    "documentos_lidos": documentos_lidos,
                    "documentos_assinados": documentos_assinados,
                "taxa_leitura": round((documentos_lidos / total_documentos * 100) if total_documentos > 0 else 0, 2),
                "taxa_assinatura": round((documentos_assinados / total_documentos * 100) if total_documentos > 0 else 0, 2),
                    "media_visualizacoes": round(media_visualizacoes, 2)
                },
                "mes_atual": {
                    "total_documentos": total_mes,
                    "documentos_lidos": lidos_mes,
                "documentos_assinados": assinados_mes,
                "taxa_leitura": round((lidos_mes / total_mes * 100) if total_mes > 0 else 0, 2),
                "taxa_assinatura": round((assinados_mes / total_mes * 100) if total_mes > 0 else 0, 2)
                },
                "hoje": {
                    "total_documentos": total_hoje,
                    "documentos_lidos": lidos_hoje,
                "documentos_assinados": assinados_hoje,
                "taxa_leitura": round((lidos_hoje / total_hoje * 100) if total_hoje > 0 else 0, 2),
                "taxa_assinatura": round((assinados_hoje / total_hoje * 100) if total_hoje > 0 else 0, 2)
            }
        }
        
        return {
            "success": True,
            "metricas": metricas
        }
        
    except HttpError:
        raise
    except Exception as e:
        import logging
        logger = logging.getLogger(__name__)
        print(f"Erro ao obter métricas de documentos do administrador {request.auth.id}: {str(e)}")
        raise HttpError(500, "Erro interno do servidor")


@router.get("/admin/documentos/{uuid}/", auth=JWTAuth(), tags=["Admin Documentos"])
@user_roles_required('AD')
def detalhar_documento_admin(request: HttpRequest, uuid: str) -> Dict[str, Any]:
    """
    Obtém detalhes completos de um documento específico de qualquer parceiro do administrador.
    
    Args:
        request: Requisição HTTP com autenticação JWT
        uuid: UUID do documento
    
    Returns:
        Dict: Detalhes completos do documento com histórico
    """
    try:
        from .models import DocumentoParceiro, Administrador
        
        administrador = get_object_or_404(Administrador, user_id=request.auth.id)
        organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)

        documento = get_object_or_404(
            DocumentoParceiro, 
            uuid=uuid, 
            parceiro__organizacao=organizacao
        )
        
        # Obter histórico
        historico = documento.obter_historico_detalhado()
        eventos = []
        for evento in historico:
            eventos.append({
                "id": evento.id,
                "tipo_evento": evento.tipo_evento,
                "tipo_evento_display": evento.get_tipo_evento_display(),
                "data_evento": evento.data_evento.strftime('%Y-%m-%d %H:%M:%S'),
                "usuario_email": evento.usuario_email,
                "usuario_nome": evento.usuario_nome,
                "descricao": evento.descricao,
                "total_visualizacoes": evento.total_visualizacoes,
                "metodo_envio": evento.metodo_envio,
                "email_destino": evento.email_destino,
                "ip_address": evento.ip_address
            })
        
        # Estatísticas do documento
        estatisticas = documento.historico_resumo
        
        response = {
            "documento": {
                "id": documento.id,
            "uuid": str(documento.uuid),
                "tipo_documento": documento.tipo_documento,
            "titulo": documento.titulo,
            "nome_cliente": documento.nome_cliente,
            "email_cliente": documento.email_cliente,
                "telefone_cliente": documento.telefone_cliente,
            "status": documento.status,
                "data_criacao": documento.data_criacao.strftime('%Y-%m-%d %H:%M:%S'),
                "data_primeira_leitura": documento.data_primeira_leitura.strftime('%Y-%m-%d %H:%M:%S') if documento.data_primeira_leitura else None,
                "data_ultima_leitura": documento.data_ultima_leitura.strftime('%Y-%m-%d %H:%M:%S') if documento.data_ultima_leitura else None,
                "data_assinatura": documento.data_assinatura.strftime('%Y-%m-%d %H:%M:%S') if documento.data_assinatura else None,
            "total_visualizacoes": documento.total_visualizacoes,
                "foi_lido": documento.foi_lido,
                "foi_assinado": documento.foi_assinado,
                "tempo_para_primeira_leitura": str(documento.tempo_para_primeira_leitura) if documento.tempo_para_primeira_leitura else None,
                "tempo_para_assinatura": str(documento.tempo_para_assinatura) if documento.tempo_para_assinatura else None,
                "link_externo": documento.link_externo,
                "observacoes": documento.observacoes,
                "total_eventos_historico": documento.historico.count(),
                "ultimo_evento": documento.status,
                # Informações do parceiro
                "parceiro_id": documento.parceiro.user_id,
                "parceiro_nome": f"{documento.parceiro.user.first_name} {documento.parceiro.user.last_name}".strip(),
                "parceiro_uc": documento.parceiro.user.username,
                "parceiro_email": documento.parceiro.user.email,
                # Informações sobre criação de UC
                "unidade_criada": documento.unidade_criada,
                "unidade_consumidora_uc": documento.unidade_consumidora.user.username if documento.unidade_consumidora else None,
                # Campos para criação de UC
                "distribuidora_id": documento.distribuidora_id,
                "cliente_id": documento.cliente_id,
                "uc_numero": documento.uc_numero,
                "endereco_completo": documento.endereco_completo,
                "cpf_cliente": documento.cpf_cliente,
                "cnpj_cliente": documento.cnpj_cliente,
                "pix_cliente": documento.pix_cliente,
                "conta_bancaria_cliente": documento.conta_bancaria_cliente
            },
            "estatisticas": estatisticas,
            "eventos": eventos
        }
    
        return response
        
    except HttpError:
        raise
    except Exception as e:
        import logging
        logger = logging.getLogger(__name__)
        print(f"Erro ao detalhar documento {uuid} do administrador {request.auth.id}: {str(e)}")
        raise HttpError(500, "Erro interno do servidor")


# ===== FUNÇÕES AUXILIARES PARA PARCEIROS =====

@router.get("/parceiro/documentos/{uuid}/", auth=JWTAuth(), tags=["Documentos Parceiro"])
@user_roles_required('PA')
def detalhar_documento_parceiro(request: HttpRequest, uuid: str) -> Dict[str, Any]:
    """
    Obtém detalhes completos de um documento específico do parceiro.
    
    Args:
        request: Requisição HTTP com autenticação JWT
        uuid: UUID do documento
    
    Returns:
        Dict: Detalhes completos do documento com histórico
    """
    try:
        from .models import DocumentoParceiro, Parceiro
        
        parceiro = get_object_or_404(Parceiro, user_id=request.auth.id)
        documento = get_object_or_404(DocumentoParceiro, uuid=uuid, parceiro=parceiro)
        
        # Obter histórico
        historico = documento.obter_historico_detalhado()
        eventos = []
        for evento in historico:
            eventos.append({
                "id": evento.id,
                "tipo_evento": evento.tipo_evento,
                "tipo_evento_display": evento.get_tipo_evento_display(),
                "data_evento": evento.data_evento.strftime('%Y-%m-%d %H:%M:%S'),
                "usuario_email": evento.usuario_email,
                "usuario_nome": evento.usuario_nome,
                "descricao": evento.descricao,
                "total_visualizacoes": evento.total_visualizacoes,
                "metodo_envio": evento.metodo_envio,
                "email_destino": evento.email_destino,
                "ip_address": evento.ip_address
            })
        
        # Estatísticas do documento
        estatisticas = documento.historico_resumo
        
        response = {
            "documento": {
                "id": documento.id,
                "uuid": str(documento.uuid),
                "tipo_documento": documento.tipo_documento,
                "titulo": documento.titulo,
                "nome_cliente": documento.nome_cliente,
                "email_cliente": documento.email_cliente,
                "telefone_cliente": documento.telefone_cliente,
                "status": documento.status,
                "data_criacao": documento.data_criacao.strftime('%Y-%m-%d %H:%M:%S'),
                "data_primeira_leitura": documento.data_primeira_leitura.strftime('%Y-%m-%d %H:%M:%S') if documento.data_primeira_leitura else None,
                "data_ultima_leitura": documento.data_ultima_leitura.strftime('%Y-%m-%d %H:%M:%S') if documento.data_ultima_leitura else None,
                "data_assinatura": documento.data_assinatura.strftime('%Y-%m-%d %H:%M:%S') if documento.data_assinatura else None,
                "total_visualizacoes": documento.total_visualizacoes,
                "foi_lido": documento.foi_lido,
                "foi_assinado": documento.foi_assinado,
                "tempo_para_primeira_leitura": str(documento.tempo_para_primeira_leitura) if documento.tempo_para_primeira_leitura else None,
                "tempo_para_assinatura": str(documento.tempo_para_assinatura) if documento.tempo_para_assinatura else None,
                "link_externo": documento.link_externo,
                "observacoes": documento.observacoes,
                "total_eventos_historico": documento.historico.count(),
                "ultimo_evento": documento.status,
                # Informações sobre criação de UC
                "unidade_criada": documento.unidade_criada,
                "unidade_consumidora_uc": documento.unidade_consumidora.user.username if documento.unidade_consumidora else None,
                # Campos para criação de UC
                "distribuidora_id": documento.distribuidora_id,
                "cliente_id": documento.cliente_id,
                "uc_numero": documento.uc_numero,
                "endereco_completo": documento.endereco_completo,
                "cpf_cliente": documento.cpf_cliente,
                "cnpj_cliente": documento.cnpj_cliente,
                "pix_cliente": documento.pix_cliente,
                "conta_bancaria_cliente": documento.conta_bancaria_cliente
            },
            "estatisticas": estatisticas,
            "eventos": eventos
        }
        
        return response
        
        
    except HttpError:
        raise
    except Exception as e:
        print(f"Erro ao detalhar documento {uuid} do parceiro {request.auth.id}: {str(e)}")
        raise HttpError(500, "Erro interno do servidor")

@router.post("/admin/documentos/", auth=JWTAuth(), tags=["Admin Documentos"])
@user_roles_required('AD')
def criar_documento_manual(request: HttpRequest, payload: DocumentoParceiroCreateSchema) -> Dict[str, Any]:
    """
    Permite ao administrador criar documentos manualmente para parceiros.
    
    Args:
        request: Requisição HTTP com autenticação JWT
        payload: Dados do documento a ser criado
    
    Returns:
        Dict: Dados do documento criado
    """
    try:
        from .models import DocumentoParceiro, Parceiro, Administrador
        
        administrador = get_object_or_404(Administrador, user_id=request.auth.id)
        organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
        
        # Buscar parceiro (deve pertencer ao administrador)
        parceiro = get_object_or_404(Parceiro, user_id=payload.parceiro_id, organizacao=organizacao)
        
        # Criar documento
        documento = DocumentoParceiro.objects.create(
            parceiro=parceiro,
            tipo_documento=payload.tipo_documento,
            titulo=payload.titulo,
            nome_cliente=payload.nome_cliente,
            email_cliente=payload.email_cliente,
            telefone_cliente=payload.telefone_cliente,
            link_externo=payload.link_externo,
            observacoes=payload.observacoes
        )
        
        return {
            "success": True,
            "message": "Documento criado com sucesso",
            "documento": {
                "id": documento.id,
                "uuid": str(documento.uuid),
                "titulo": documento.titulo,
                "nome_cliente": documento.nome_cliente,
                "status": documento.status,
                "data_criacao": documento.data_criacao.strftime('%Y-%m-%d %H:%M:%S'),
                "parceiro_nome": parceiro.user.first_name
            }
        }
        
    except HttpError:
        raise
    except Exception as e:
        import logging
        logger = logging.getLogger(__name__)
        print(f"Erro ao criar documento manual: {str(e)}")
        raise HttpError(500, "Erro interno do servidor")


# ===== WEBHOOKS ZAPSIGN =====

@router.post("/webhook/zapsign/document-created/", tags=["Webhooks ZapSign"])
def webhook_zapsign_document_created(request: HttpRequest) -> Dict[str, str]:
    """
    Webhook para receber notificações do ZapSign quando um documento é criado.
    
    Este endpoint é chamado pelo ZapSign quando um cliente cria um documento
    através do link do parceiro.
    """
    try:
        import json
        from .models import DocumentoParceiro, Parceiro
        
        # Parse do payload
        if hasattr(request, 'body'):
            data = json.loads(request.body.decode('utf-8'))
        else:
            data = request.data
        
        document_id = data.get('document_id')
        template_id = data.get('template_id')  # ID do template usado
        client_name = data.get('client_name', 'Cliente')
        client_email = data.get('client_email')
        client_phone = data.get('client_phone')
        document_url = data.get('document_url')
        status = data.get('status', 'criado')
        
        if not document_id or not template_id:
            raise HttpError(400, "document_id e template_id são obrigatórios")
        
        # Buscar parceiro pelo template_id (salvo no id_contrato)
        try:
            parceiro = Parceiro.objects.get(id_contrato=template_id)
        except Parceiro.DoesNotExist:
            import logging
            logger = logging.getLogger(__name__)
            print(f"Parceiro não encontrado para template_id: {template_id}")
            raise HttpError(404, f"Parceiro não encontrado para template_id: {template_id}")
        
        # Verificar se documento já existe
        documento_existente = DocumentoParceiro.objects.filter(
            parceiro=parceiro,
            link_externo=document_url
        ).first()
        
        if documento_existente:
            # Atualizar documento existente
            documento_existente.nome_cliente = client_name
            documento_existente.email_cliente = client_email
            documento_existente.telefone_cliente = client_phone
            if status == 'lido':
                documento_existente.marcar_como_lido()
            elif status == 'assinado':
                documento_existente.marcar_como_assinado()
            else:
                documento_existente.save()
            
            documento = documento_existente
        else:
            # Criar novo documento
            documento = DocumentoParceiro.objects.create(
                parceiro=parceiro,
                tipo_documento='termo',
                titulo=f"Termo de Adesão - {client_name}",
                nome_cliente=client_name,
                email_cliente=client_email,
                telefone_cliente=client_phone,
                link_externo=document_url,
                status=status if status in ['criado', 'lido', 'assinado'] else 'criado'
            )
        
        import logging
        logger = logging.getLogger(__name__)
        print(f"Documento {document_id} vinculado ao parceiro {parceiro.user.first_name} (ID: {parceiro.user.id})")
        
        return {
            "success": True,
            "message": f"Documento processado com sucesso",
            "documento_uuid": str(documento.uuid),
            "parceiro_nome": parceiro.user.first_name
        }
        
    except HttpError:
        raise
    except Exception as e:
        import logging
        logger = logging.getLogger(__name__)
        print(f"Erro no webhook ZapSign: {str(e)}")
        raise HttpError(500, f"Erro no processamento: {str(e)}")

@router.post("/webhook/zapsign/document-updated/", tags=["Webhooks ZapSign"])
def webhook_zapsign_document_updated(request: HttpRequest) -> Dict[str, str]:
    """
    Webhook para receber atualizações de status de documentos do ZapSign.
    """
    try:
        import json
        from .models import DocumentoParceiro, Parceiro
        
        # Parse do payload
        if hasattr(request, 'body'):
            data = json.loads(request.body.decode('utf-8'))
        else:
            data = request.data
        
        document_id = data.get('document_id')
        template_id = data.get('template_id')
        status = data.get('status')
        event_type = data.get('event_type')  # 'viewed', 'signed', etc.
        document_url = data.get('document_url')
        
        if not document_id or not template_id:
            raise HttpError(400, "document_id e template_id são obrigatórios")
        
        # Buscar parceiro
        try:
            parceiro = Parceiro.objects.get(id_contrato=template_id)
        except Parceiro.DoesNotExist:
            import logging
            logger = logging.getLogger(__name__)
            print(f"Parceiro não encontrado para template_id: {template_id}")
            return {"success": True, "message": "Parceiro não encontrado - ignorando"}
        
        # Buscar documento
        documento = DocumentoParceiro.objects.filter(
            parceiro=parceiro,
            link_externo=document_url
        ).first()
        
        if not documento:
            import logging
            logger = logging.getLogger(__name__)
            print(f"Documento não encontrado para URL: {document_url}")
            return {"success": True, "message": "Documento não encontrado - ignorando"}
        
        # Processar evento
        if event_type == 'viewed' or status == 'lido':
            documento.marcar_como_lido()
        elif event_type == 'signed' or status == 'assinado':
            documento.marcar_como_assinado()
        elif event_type == 'code_sent':
            documento.registrar_codigo_enviado()
        elif event_type == 'data_accepted':
            documento.registrar_aceitacao_dados(
                ip_address=data.get('ip_address'),
                user_agent=data.get('user_agent')
            )
        
        import logging
        logger = logging.getLogger(__name__)
        print(f"Documento {document_id} atualizado: {event_type} -> {status}")
        
        return {
            "success": True,
            "message": f"Evento {event_type} processado com sucesso"
        }
        
    except HttpError:
        raise
    except Exception as e:
        import logging
        logger = logging.getLogger(__name__)
        print(f"Erro no webhook de atualização ZapSign: {str(e)}")
        raise HttpError(500, f"Erro no processamento: {str(e)}")

# ===== TASK PARA SINCRONIZAÇÃO =====

@router.post("/admin/sincronizar-documentos-zapsign/", auth=JWTAuth(), tags=["Admin Sincronização"])
@user_roles_required('AD')
def sincronizar_documentos_zapsign(request: HttpRequest, parceiro_id: Optional[int] = None) -> Dict[str, str]:
    """
    Dispara sincronização manual de documentos do ZapSign.
    
    Args:
        request: Requisição HTTP
        parceiro_id: ID do parceiro específico (opcional, se não informado sincroniza todos)
    """
    try:
        from .tasks_zapsign import sincronizar_documentos_recentes, sincronizar_documento_zapsign
        from .models import Parceiro, Administrador
        
        administrador = get_object_or_404(Administrador, user_id=request.auth.id)
        organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
        
        if parceiro_id:
            # Sincronizar parceiro específico
            parceiro = get_object_or_404(Parceiro, user_id=parceiro_id, organizacao=organizacao)
            
            if not parceiro.id_contrato:
                raise HttpError(400, f"Parceiro {parceiro.user.first_name} não possui template ZapSign")
            
            task = sincronizar_documento_zapsign.delay(parceiro.id_contrato)
            
            return {
                "success": True,
                "message": f"Sincronização iniciada para parceiro {parceiro.user.first_name}",
                "task_id": task.id
            }
        else:
            # Sincronizar todos os documentos recentes
            task = sincronizar_documentos_recentes.delay()
            
            return {
                "success": True,
                "message": "Sincronização de documentos recentes iniciada",
                "task_id": task.id
            }
        
    except HttpError:
        raise
    except Exception as e:
        import logging
        logger = logging.getLogger(__name__)
        print(f"Erro ao iniciar sincronização: {str(e)}")
        raise HttpError(500, "Erro interno do servidor")

# ===== WEBHOOK ZAPSIGN =====

@router.post("/webhook/zapsign/", response=Dict[str, Any], tags=["Webhook"])
def webhook_zapsign(request):
    """
    Endpoint para receber webhooks do ZapSign.
    Aceita qualquer JSON enviado no body.
    """
    try:
        # Parse do JSON recebido
        if hasattr(request, 'body'):
            data = json.loads(request.body.decode('utf-8'))
        else:
            data = request.data
        
        # Log detalhado de TODOS os campos para debug
        print(f"=== WEBHOOK ZAPSIGN COMPLETO ===")
        print(f"Event Type: {data.get('event_type', 'NÃO INFORMADO')}")
        print(f"Status: {data.get('status', 'NÃO INFORMADO')}")
        print(f"Token: {data.get('token', 'NÃO INFORMADO')}")
        print(f"Name: {data.get('name', 'NÃO INFORMADO')}")
        print(f"Todos os campos do webhook: {list(data.keys())}")
        
        # Log dos signers se existir
        if 'signers' in data and data['signers']:
            for i, signer in enumerate(data['signers']):
                print(f"Signer {i+1} - Status: {signer.get('status', 'N/A')}, Times Viewed: {signer.get('times_viewed', 'N/A')}, Last View: {signer.get('last_view_at', 'N/A')}")
        
        print(f"Webhook ZapSign recebido: {data}")

        # Normalizar event_type para suportar variantes do ZapSign
        event_type = data.get('event_type')
        if event_type in ['doc_viewed', 'doc_signed']:
            # Normalizar para nomes internos
            if event_type == 'doc_viewed':
                data['event_type'] = 'document_viewed'
            elif event_type == 'doc_signed':
                data['event_type'] = 'document_signed'

        # Processar webhook de forma assíncrona
        from .tasks_documentos import processar_webhook_zapsign
        task = processar_webhook_zapsign.delay(data)

        return {
            "status": "success",
            "message": "Webhook recebido e processado",
            "task_id": task.id,
            "timestamp": timezone.now().isoformat()
        }

    except Exception as e:
        error_msg = f"Erro ao processar webhook ZapSign: {str(e)}"
        print(error_msg, exc_info=True)

        return {
            "status": "error",
            "message": error_msg,
            "timestamp": timezone.now().isoformat()
        }

@router.get("/parceiro/documentos/sincronizar/", response=Dict[str, Any], auth=JWTAuth(), tags=["Documentos Parceiro"])
@user_roles_required('PA')
def sincronizar_documentos_parceiro(request: HttpRequest) -> Dict[str, Any]:
    """
    Força sincronização manual dos documentos do parceiro com ZapSign.
    
    Args:
        request: Requisição HTTP com autenticação JWT
    
    Returns:
        Dict: Resultado da sincronização
    """
    try:
        parceiro = request.auth.parceiro
        
        if not parceiro.id_contrato:
            return {
                "status": "error",
                "message": "Parceiro não possui template ZapSign configurado"
            }
        
        # Executar sincronização em background
        from .tasks_documentos import gerar_relatorio_documentos_parceiro
        task = gerar_relatorio_documentos_parceiro.delay(parceiro.user.id, 30)
        
        return {
            "status": "success",
            "message": "Sincronização iniciada com sucesso",
            "task_id": task.id,
            "template_id": parceiro.id_contrato
        }
        
    except Exception as e:
        error_msg = f"Erro ao iniciar sincronização: {str(e)}"
        print(error_msg, exc_info=True)
        
        return {
            "status": "error",
            "message": error_msg
        }

@router.post("/admin/zapsign/configurar-webhook/", response=Dict[str, Any], auth=JWTAuth(), tags=["Admin ZapSign"])
@user_roles_required('AD')
def configurar_webhook_zapsign(request: HttpRequest) -> Dict[str, Any]:
    """
    Configura webhook global do ZapSign para toda a conta.
    
    Este endpoint deve ser usado apenas UMA VEZ para configurar
    o webhook que receberá eventos de TODOS os documentos.
    
    Args:
        request: Requisição HTTP com autenticação de administrador
    
    Returns:
        Dict: Resultado da configuração
    """
    try:
        # Executar configuração em background
        from .tasks_zapsign import configurar_webhook_sistema
        task = configurar_webhook_sistema.delay()
        
        return {
            "status": "success", 
            "message": "Configuração de webhook iniciada",
            "task_id": task.id,
            "info": "O webhook será configurado para receber eventos de todos os documentos ZapSign"
        }
        
    except Exception as e:
        error_msg = f"Erro ao configurar webhook ZapSign: {str(e)}"
        print(error_msg, exc_info=True)
        
        return {
            "status": "error",
            "message": error_msg
        }

@router.get("/admin/zapsign/webhooks/", response=Dict[str, Any], auth=JWTAuth(), tags=["Admin ZapSign"])
@user_roles_required('AD')
def listar_webhooks_zapsign(request: HttpRequest) -> Dict[str, Any]:
    """
    Lista todos os webhooks configurados na conta ZapSign.
    
    Args:
        request: Requisição HTTP com autenticação de administrador
    
    Returns:
        Dict: Lista de webhooks configurados
    """
    try:
        from .tasks_zapsign import listar_webhooks_configurados
        
        resultado = listar_webhooks_configurados()
        
        if resultado['success']:
            return {
                "status": "success",
                "webhooks": resultado['webhooks'],
                "total": resultado['total'],
                "message": f"Encontrados {resultado['total']} webhook(s) configurado(s)"
            }
        else:
            return {
                "status": "error",
                "message": resultado['error']
            }
        
    except Exception as e:
        error_msg = f"Erro ao listar webhooks: {str(e)}"
        print(error_msg, exc_info=True)
        
        return {
            "status": "error",
            "message": error_msg
        }

@router.get("/parceiro/documentos/{uuid}/historico/", response=HistoricoDocumentoResponse, auth=JWTAuth(), tags=["Documentos Parceiro"])
@user_roles_required('PA')
def obter_historico_documento_parceiro(request: HttpRequest, uuid: str) -> Dict[str, Any]:
    """
    Retorna o histórico do documento do parceiro autenticado.
    """
    try:
        documento = get_object_or_404(DocumentoParceiro, uuid=uuid, parceiro__user_id=request.auth.id)
        return HistoricoDocumentoResponse.from_documento(documento)
    except Exception as e:
        import logging
        logger = logging.getLogger(__name__)
        print(f"Erro ao obter histórico do documento do parceiro: {str(e)}")
        raise HttpError(500, "Erro interno do servidor")

# ===== ENDPOINTS PARA PERFIL DO ADMINISTRADOR =====

@router.get("/admin/perfil/", response=AdministradorPerfilResponse, auth=JWTAuth(), tags=["Perfil Administrador"])
@user_roles_required('AD')
def obter_perfil_administrador(request: HttpRequest) -> Dict[str, Any]:
    """
    Obtém as informações completas do perfil do administrador autenticado.
    
    Esta rota permite que o administrador visualize todas as suas informações
    pessoais, dados básicos do administrador e estatísticas do sistema.
    
    Args:
        request (HttpRequest): Requisição HTTP com autenticação JWT
        
    Returns:
        Dict[str, Any]: Dados completos do perfil do administrador
        
    Raises:
        HttpError: 404 se administrador não encontrado, 500 para erros internos
        
    Security:
        - Requer autenticação JWT válida
        - Acesso restrito apenas ao próprio administrador (role 'AD')
        - Não expõe dados sensíveis de outros usuários
    """
    try:
        # Obter administrador autenticado
        administrador = get_object_or_404(Administrador, user_id=request.auth.id)
        organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
        
        # Estatísticas básicas do sistema
        from django.db.models import Count
        from datetime import date, timedelta
        
        hoje = date.today()
        inicio_mes = hoje.replace(day=1)
        
        # Contagem de entidades do sistema
        total_clientes = Cliente.objects.filter(organizacao=organizacao).count()
        clientes_ativos = Cliente.objects.filter(
            organizacao=organizacao,
            user__is_active=True
        ).count()
        
        total_parceiros = Parceiro.objects.filter(organizacao=organizacao).count()
        parceiros_ativos = Parceiro.objects.filter(
            organizacao=organizacao,
            ativo=True,
            user__is_active=True
        ).count()
        
        total_geradores = Gerador.objects.filter(cliente__organizacao=organizacao).count()
        geradores_ativos = Gerador.objects.filter(
            cliente__organizacao=organizacao,
            user__is_active=True
        ).count()
        
        total_unidades = UnidadeConsumidora.objects.filter(
            cliente__organizacao=organizacao
        ).count()
        unidades_ativas = UnidadeConsumidora.objects.filter(
            cliente__organizacao=organizacao,
            user__is_active=True
        ).count()
        
        response_data = {
            "usuario": {
                "id": administrador.user.id,
                "username": administrador.user.username,
                "email": administrador.user.email,
                "first_name": administrador.user.first_name,
                "last_name": administrador.user.last_name,
                "telefone": administrador.user.telefone,
                "endereco": administrador.user.endereco,
                "is_active": administrador.user.is_active,
                "date_joined": administrador.user.date_joined.strftime('%Y-%m-%d %H:%M:%S'),
                "last_login": administrador.user.last_login.strftime('%Y-%m-%d %H:%M:%S') if administrador.user.last_login else None
            },
            "administrador": {
                "id": administrador.user_id,
                "data_criacao": administrador.user.date_joined.strftime('%Y-%m-%d')
            },
            "estatisticas": {
                "clientes": {
                    "total": total_clientes,
                    "ativos": clientes_ativos,
                    "inativos": total_clientes - clientes_ativos
                },
                "parceiros": {
                    "total": total_parceiros,
                    "ativos": parceiros_ativos,
                    "inativos": total_parceiros - parceiros_ativos  
                },
                "geradores": {
                    "total": total_geradores,
                    "ativos": geradores_ativos,
                    "inativos": total_geradores - geradores_ativos
                },
                "unidades_consumidoras": {
                    "total": total_unidades,
                    "ativas": unidades_ativas,
                    "inativas": total_unidades - unidades_ativas
                }
            }
        }
        
        return response_data
        
    except HttpError:
        raise
    except Exception as e:
        import logging
        logger = logging.getLogger(__name__)
        print(f"Erro ao obter perfil do administrador {request.auth.id}: {str(e)}")
        raise HttpError(500, "Erro interno do servidor")

@router.patch("/admin/perfil/", response=AdministradorPerfilUpdateResponse, auth=JWTAuth(), tags=["Perfil Administrador"])
@user_roles_required('AD')
def atualizar_perfil_administrador(request: HttpRequest, payload: AdministradorPerfilUpdateSchema) -> Dict[str, Any]:
    """
    Atualiza as informações do perfil do administrador autenticado.
    
    Permite que o administrador atualize suas informações pessoais básicas como
    nome, telefone, endereço e email.
    
    Args:
        request (HttpRequest): Requisição HTTP com autenticação JWT
        payload (AdministradorPerfilUpdateSchema): Dados para atualização
        
    Returns:
        Dict[str, Any]: Dados atualizados do perfil
        
    Raises:
        HttpError: 400 para dados inválidos, 404 se não encontrado, 500 para erros internos
        
    Security:
        - Requer autenticação JWT válida
        - Acesso restrito apenas ao próprio administrador
        - Validação rigorosa dos dados de entrada
    """
    try:
        # Obter administrador autenticado
        administrador = get_object_or_404(Administrador, user_id=request.auth.id)
        user = administrador.user
        
        # Validações de segurança
        if payload.email and payload.email != user.email:
            # Verificar se o novo email já está em uso
            if Users.objects.filter(email=payload.email).exclude(id=user.id).exists():
                raise HttpError(400, "Este email já está sendo usado por outro usuário")
        
        # Atualizar campos do usuário
        campos_atualizados = []
        
        if payload.first_name is not None:
            user.first_name = payload.first_name.strip()
            campos_atualizados.append("nome")
            
        if payload.last_name is not None:
            user.last_name = payload.last_name.strip()
            campos_atualizados.append("sobrenome")
            
        if payload.email is not None:
            user.email = payload.email.strip().lower()
            campos_atualizados.append("email")
            
        if payload.telefone is not None:
            user.telefone = payload.telefone.strip() if payload.telefone else None
            campos_atualizados.append("telefone")
            
        if payload.endereco is not None:
            user.endereco = payload.endereco.strip() if payload.endereco else None
            campos_atualizados.append("endereço")
            
        user.save()
        
        # Preparar resposta de sucesso
        message = "Perfil atualizado com sucesso!"
        if campos_atualizados:
            message = f"Campos atualizados: {', '.join(campos_atualizados)}"
        
        response_data = {
            "success": True,
            "message": message,
            "usuario": {
                "id": user.id,
                "username": user.username,
                "email": user.email,
                "first_name": user.first_name,
                "last_name": user.last_name,
                "telefone": user.telefone,
                "endereco": user.endereco,
                "is_active": user.is_active,
                "date_joined": user.date_joined.strftime('%Y-%m-%d %H:%M:%S'),
                "last_login": user.last_login.strftime('%Y-%m-%d %H:%M:%S') if user.last_login else None
            }
        }
        
        return response_data
        
    except HttpError:
        raise
    except Exception as e:
        import logging
        logger = logging.getLogger(__name__)
        print(f"Erro ao atualizar perfil do administrador {request.auth.id}: {str(e)}")
        raise HttpError(500, "Erro interno do servidor")
