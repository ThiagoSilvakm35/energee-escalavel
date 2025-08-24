import logging
from typing import List, Dict, Any
from ninja import Router
from ninja.errors import HttpError
from django.shortcuts import get_object_or_404
from django.http import HttpRequest
from django.db.models import Q, Count
from django.core.paginator import Paginator

from usuarios_api.models import Users
from .models import Administrador
from .schema import (
    AdministradorPerfilResponse,
    AdministradorPerfilUpdateSchema,
    AdministradorPerfilUpdateResponse,
    AdministradorListResponse,
    AdministradorCreateSchema,
    AdministradorDetailResponse
)

# Logger específico para administradores
logger = logging.getLogger(__name__)

# Router para administradores
administrador_router = Router()


@administrador_router.get("/perfil/", response=AdministradorPerfilResponse, tags=["Administradores"])
def obter_perfil_administrador(request: HttpRequest):
    """
    Obtém o perfil completo do administrador logado.
    """
    try:
        user = request.user
        if user.tipos != 'AD':
            raise HttpError(403, "Acesso permitido apenas para administradores")
            
        administrador = get_object_or_404(Administrador, user=user)
        
        # Obter estatísticas
        estatisticas = administrador.get_estatisticas()
        
        return {
            "usuario": {
                "id": user.id,
                "username": user.username,
                "email": user.email,
                "first_name": user.first_name,
                "last_name": user.last_name,
                "telefone": user.telefone,
                "endereco": user.endereco,
                "foto_perfil_url": user.get_foto_perfil_url(),
                "date_joined": user.date_joined,
                "is_active": user.is_active,
            },
            "administrador": {
                "organizacao_id": administrador.organizacao.id,
                "organizacao_nome": administrador.organizacao.nome,
                "organizacao_cnpj": administrador.organizacao.cnpj,
                "organizacao_logo_url": administrador.organizacao.get_logo_url(),
            },
            "estatisticas": estatisticas
        }
        
    except Exception as e:
        logger.error(f"Erro ao obter perfil do administrador {request.user.id}: {e}")
        raise HttpError(500, "Erro interno do servidor")


@administrador_router.put("/perfil/", response=AdministradorPerfilUpdateResponse, tags=["Administradores"])
def atualizar_perfil_administrador(request: HttpRequest, data: AdministradorPerfilUpdateSchema):
    """
    Atualiza o perfil do administrador logado.
    """
    try:
        user = request.user
        if user.tipos != 'AD':
            raise HttpError(403, "Acesso permitido apenas para administradores")
            
        administrador = get_object_or_404(Administrador, user=user)
        
        # Atualizar dados do usuário
        campos_atualizados = []
        
        if data.first_name is not None:
            user.first_name = data.first_name
            campos_atualizados.append('first_name')
            
        if data.last_name is not None:
            user.last_name = data.last_name
            campos_atualizados.append('last_name')
            
        if data.email is not None:
            # Verificar se email já existe
            if Users.objects.filter(email=data.email).exclude(id=user.id).exists():
                raise HttpError(400, "Este email já está em uso")
            user.email = data.email
            campos_atualizados.append('email')
            
        if data.telefone is not None:
            user.telefone = data.telefone
            campos_atualizados.append('telefone')
            
        if data.endereco is not None:
            user.endereco = data.endereco
            campos_atualizados.append('endereco')
        
        if campos_atualizados:
            user.save(update_fields=campos_atualizados)
        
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
                "endereco": user.endereco,
                "foto_perfil_url": user.get_foto_perfil_url(),
            }
        }
        
    except HttpError:
        raise
    except Exception as e:
        logger.error(f"Erro ao atualizar perfil do administrador {request.user.id}: {e}")
        raise HttpError(500, "Erro interno do servidor")


@administrador_router.get("/organizacao/estatisticas/", tags=["Administradores"])
def obter_estatisticas_organizacao(request: HttpRequest):
    """
    Obtém estatísticas detalhadas da organização do administrador.
    """
    try:
        user = request.user
        if user.tipos != 'AD':
            raise HttpError(403, "Acesso permitido apenas para administradores")
            
        administrador = get_object_or_404(Administrador, user=user)
        organizacao = administrador.organizacao
        
        # Obter estatísticas detalhadas
        from clientes.models import Cliente
        from geradores.models import Gerador
        from parceiros.models import Parceiro
        from unidades_consumidoras.models import UnidadeConsumidora
        
        estatisticas = {
            "organizacao": {
                "id": organizacao.id,
                "nome": organizacao.nome,
                "cnpj": organizacao.cnpj,
                "status": organizacao.status,
                "data_criacao": organizacao.data_criacao,
            },
            "totais": {
                "administradores": Administrador.objects.filter(organizacao=organizacao).count(),
                "clientes": Cliente.objects.filter(organizacao=organizacao).count(),
                "geradores": Gerador.objects.filter(cliente__organizacao=organizacao).count(),
                "parceiros": Parceiro.objects.filter(organizacao=organizacao).count(),
                "unidades_consumidoras": UnidadeConsumidora.objects.filter(cliente__organizacao=organizacao).count(),
            },
            "usuarios_ativos": {
                "administradores": Administrador.objects.filter(
                    organizacao=organizacao, user__is_active=True
                ).count(),
                "clientes": Cliente.objects.filter(
                    organizacao=organizacao, user__is_active=True
                ).count(),
                "parceiros": Parceiro.objects.filter(
                    organizacao=organizacao, user__is_active=True, ativo=True
                ).count(),
                "unidades_consumidoras": UnidadeConsumidora.objects.filter(
                    cliente__organizacao=organizacao, user__is_active=True
                ).count(),
            }
        }
        
        return estatisticas
        
    except Exception as e:
        logger.error(f"Erro ao obter estatísticas da organização para admin {request.user.id}: {e}")
        raise HttpError(500, "Erro interno do servidor")


@administrador_router.get("/dashboard/", tags=["Administradores"])
def dashboard_administrador(request: HttpRequest):
    """
    Retorna dados do dashboard para o administrador.
    """
    try:
        user = request.user
        if user.tipos != 'AD':
            raise HttpError(403, "Acesso permitido apenas para administradores")
            
        administrador = get_object_or_404(Administrador, user=user)
        organizacao = administrador.organizacao
        
        # Obter dados do dashboard
        from django.utils import timezone
        from datetime import timedelta
        
        hoje = timezone.now().date()
        trinta_dias_atras = hoje - timedelta(days=30)
        
        # Contar novos usuários nos últimos 30 dias
        from clientes.models import Cliente
        from parceiros.models import Parceiro
        from unidades_consumidoras.models import UnidadeConsumidora
        
        novos_usuarios = {
            "clientes": Cliente.objects.filter(
                organizacao=organizacao,
                user__date_joined__gte=trinta_dias_atras
            ).count(),
            "parceiros": Parceiro.objects.filter(
                organizacao=organizacao,
                data_inicio__gte=trinta_dias_atras
            ).count(),
            "unidades_consumidoras": UnidadeConsumidora.objects.filter(
                cliente__organizacao=organizacao,
                created_at__gte=trinta_dias_atras
            ).count(),
        }
        
        dashboard_data = {
            "organizacao": organizacao.nome,
            "periodo": {
                "inicio": trinta_dias_atras,
                "fim": hoje
            },
            "novos_usuarios_30_dias": novos_usuarios,
            "total_usuarios": administrador.get_estatisticas(),
            "resumo": {
                "crescimento_clientes": novos_usuarios["clientes"],
                "crescimento_parceiros": novos_usuarios["parceiros"],
                "crescimento_unidades": novos_usuarios["unidades_consumidoras"],
            }
        }
        
        return dashboard_data
        
    except Exception as e:
        logger.error(f"Erro ao obter dashboard do administrador {request.user.id}: {e}")
        raise HttpError(500, "Erro interno do servidor")