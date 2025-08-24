import logging
from typing import List, Dict, Any
from ninja import Router
from ninja.errors import HttpError
from django.shortcuts import get_object_or_404
from django.http import HttpRequest
from django.db.models import Q, Count, Sum
from django.core.paginator import Paginator

from usuarios_api.models import Users
from .models import Cliente
from .schema import (
    ClientePerfilResponse,
    ClientePerfilUpdateSchema,
    ClientePerfilUpdateResponse,
    ClienteListResponse,
    ClienteCreateSchema,
    ClienteDetailResponse,
    ClienteDashboardResponse
)

# Logger específico para clientes
logger = logging.getLogger(__name__)

# Router para clientes
cliente_router = Router()


@cliente_router.get("/perfil/", response=ClientePerfilResponse, tags=["Clientes"])
def obter_perfil_cliente(request: HttpRequest):
    """
    Obtém o perfil completo do cliente logado.
    """
    try:
        user = request.user
        if user.tipos != 'CL':
            raise HttpError(403, "Acesso permitido apenas para clientes")
            
        cliente = get_object_or_404(Cliente, user=user)
        
        # Obter estatísticas
        estatisticas = cliente.get_estatisticas()
        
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
            "cliente": {
                "organizacao_id": cliente.organizacao.id,
                "organizacao_nome": cliente.organizacao.nome,
                "tipo": cliente.tipo,
                "tipo_display": cliente.get_tipo_display(),
            },
            "estatisticas": estatisticas
        }
        
    except Exception as e:
        logger.error(f"Erro ao obter perfil do cliente {request.user.id}: {e}")
        raise HttpError(500, "Erro interno do servidor")


@cliente_router.put("/perfil/", response=ClientePerfilUpdateResponse, tags=["Clientes"])
def atualizar_perfil_cliente(request: HttpRequest, data: ClientePerfilUpdateSchema):
    """
    Atualiza o perfil do cliente logado.
    """
    try:
        user = request.user
        if user.tipos != 'CL':
            raise HttpError(403, "Acesso permitido apenas para clientes")
            
        cliente = get_object_or_404(Cliente, user=user)
        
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
        
        # Atualizar dados específicos do cliente
        if data.tipo is not None:
            cliente.tipo = data.tipo
            cliente.save(update_fields=['tipo'])
        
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
                "tipo": cliente.tipo,
                "tipo_display": cliente.get_tipo_display(),
            }
        }
        
    except HttpError:
        raise
    except Exception as e:
        logger.error(f"Erro ao atualizar perfil do cliente {request.user.id}: {e}")
        raise HttpError(500, "Erro interno do servidor")


@cliente_router.get("/dashboard/", response=ClienteDashboardResponse, tags=["Clientes"])
def dashboard_cliente(request: HttpRequest):
    """
    Retorna dados do dashboard para o cliente.
    """
    try:
        user = request.user
        if user.tipos != 'CL':
            raise HttpError(403, "Acesso permitido apenas para clientes")
            
        cliente = get_object_or_404(Cliente, user=user)
        
        # Obter estatísticas do cliente
        estatisticas = cliente.get_estatisticas()
        
        # Obter unidades consumidoras ativas
        unidades_ativas = cliente.get_unidades_consumidoras_ativas()
        
        # Obter total de consumo
        total_consumo = cliente.get_total_consumo()
        
        # Calcular economia total de todas as unidades
        economia_total = 0
        economia_mensal = 0
        
        for unidade in unidades_ativas:
            economia_dados = unidade.get_economia_total()
            economia_total += economia_dados['economia_total']
            
            # Pegar economia da última fatura
            fatura_atual = unidade.get_fatura_atual()
            if fatura_atual:
                economia_mensal += (fatura_atual.valor_original - fatura_atual.valor_final)
        
        dashboard_data = {
            "cliente": {
                "nome": user.first_name,
                "tipo": cliente.get_tipo_display(),
                "organizacao": cliente.organizacao.nome,
            },
            "resumo": {
                "total_unidades_consumidoras": estatisticas['total_unidades_consumidoras'],
                "total_geradores": estatisticas['total_geradores'],
                "total_parceiros": estatisticas['total_parceiros'],
                "total_consumo_medio": float(total_consumo),
                "economia_total": float(economia_total),
                "economia_mensal": float(economia_mensal),
            },
            "unidades_recentes": [
                {
                    "id": uc.user.id,
                    "username": uc.user.username,
                    "nome": uc.user.first_name,
                    "distribuidora": uc.distribuidora.nome,
                    "consumo_medio": float(uc.consumo_medio),
                    "status": "Ativo" if uc.user.is_active else "Inativo",
                }
                for uc in unidades_ativas[:5]  # Últimas 5 unidades
            ]
        }
        
        return dashboard_data
        
    except Exception as e:
        logger.error(f"Erro ao obter dashboard do cliente {request.user.id}: {e}")
        raise HttpError(500, "Erro interno do servidor")


@cliente_router.get("/unidades-consumidoras/", tags=["Clientes"])
def listar_unidades_consumidoras_cliente(request: HttpRequest, page: int = 1, limit: int = 20):
    """
    Lista as unidades consumidoras do cliente logado.
    """
    try:
        user = request.user
        if user.tipos != 'CL':
            raise HttpError(403, "Acesso permitido apenas para clientes")
            
        cliente = get_object_or_404(Cliente, user=user)
        
        # Obter unidades consumidoras do cliente
        unidades = cliente.get_unidades_consumidoras_ativas().select_related(
            'user', 'distribuidora', 'usina', 'parceiro__user'
        ).order_by('-created_at')
        
        # Paginação
        paginator = Paginator(unidades, limit)
        page_obj = paginator.get_page(page)
        
        unidades_data = []
        for uc in page_obj:
            # Calcular economia da unidade
            economia = uc.get_economia_total()
            
            unidades_data.append({
                "id": uc.user.id,
                "username": uc.user.username,
                "nome": uc.user.first_name,
                "email": uc.user.email,
                "telefone": uc.user.telefone,
                "distribuidora": uc.distribuidora.nome,
                "consumo_medio": float(uc.consumo_medio),
                "percentual_desconto": float(uc.percentual_desconto) if uc.percentual_desconto else 0,
                "usina": uc.usina.nome if uc.usina else None,
                "parceiro": uc.parceiro.user.first_name if uc.parceiro else None,
                "economia_total": float(economia['economia_total']),
                "percentual_economia": economia['percentual_economia'],
                "status": "Ativo" if uc.user.is_active else "Inativo",
                "data_criacao": uc.created_at,
            })
        
        return {
            "total_items": paginator.count,
            "total_pages": paginator.num_pages,
            "current_page": page,
            "items_per_page": limit,
            "unidades_consumidoras": unidades_data
        }
        
    except Exception as e:
        logger.error(f"Erro ao listar unidades do cliente {request.user.id}: {e}")
        raise HttpError(500, "Erro interno do servidor")


@cliente_router.get("/estatisticas/detalhadas/", tags=["Clientes"])
def obter_estatisticas_detalhadas_cliente(request: HttpRequest):
    """
    Obtém estatísticas detalhadas do cliente.
    """
    try:
        user = request.user
        if user.tipos != 'CL':
            raise HttpError(403, "Acesso permitido apenas para clientes")
            
        cliente = get_object_or_404(Cliente, user=user)
        
        # Obter unidades ativas
        unidades = cliente.get_unidades_consumidoras_ativas()
        
        # Estatísticas por distribuidora
        distribuidoras_stats = {}
        economia_por_mes = []
        
        for unidade in unidades:
            dist_nome = unidade.distribuidora.nome
            if dist_nome not in distribuidoras_stats:
                distribuidoras_stats[dist_nome] = {
                    "total_unidades": 0,
                    "consumo_total": 0,
                    "economia_total": 0
                }
            
            distribuidoras_stats[dist_nome]["total_unidades"] += 1
            distribuidoras_stats[dist_nome]["consumo_total"] += float(unidade.consumo_medio)
            
            economia = unidade.get_economia_total()
            distribuidoras_stats[dist_nome]["economia_total"] += float(economia['economia_total'])
        
        # Converter para lista
        distribuidoras_list = [
            {
                "distribuidora": nome,
                **stats
            }
            for nome, stats in distribuidoras_stats.items()
        ]
        
        estatisticas_detalhadas = {
            "cliente": {
                "nome": user.first_name,
                "tipo": cliente.get_tipo_display(),
                "organizacao": cliente.organizacao.nome,
            },
            "resumo_geral": cliente.get_estatisticas(),
            "por_distribuidora": distribuidoras_list,
            "total_consumo": float(cliente.get_total_consumo()),
            "total_economia": sum(stats["economia_total"] for stats in distribuidoras_stats.values()),
        }
        
        return estatisticas_detalhadas
        
    except Exception as e:
        logger.error(f"Erro ao obter estatísticas detalhadas do cliente {request.user.id}: {e}")
        raise HttpError(500, "Erro interno do servidor")