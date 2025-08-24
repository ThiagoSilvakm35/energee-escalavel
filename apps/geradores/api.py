import logging
from typing import List, Dict, Any
from ninja import Router
from ninja.errors import HttpError
from django.shortcuts import get_object_or_404
from django.http import HttpRequest
from django.db.models import Q, Count, Sum

from usuarios_api.models import Users
from .models import Gerador
from .schema import (
    GeradorPerfilResponse,
    GeradorPerfilUpdateSchema,
    GeradorPerfilUpdateResponse,
    GeradorDashboardResponse
)

# Logger específico para geradores
logger = logging.getLogger(__name__)

# Router para geradores
gerador_router = Router()


@gerador_router.get("/perfil/", response=GeradorPerfilResponse, tags=["Geradores"])
def obter_perfil_gerador(request: HttpRequest):
    """
    Obtém o perfil completo do gerador logado.
    """
    try:
        user = request.user
        if user.tipos != 'GE':
            raise HttpError(403, "Acesso permitido apenas para geradores")
            
        gerador = get_object_or_404(Gerador, user=user)
        
        # Obter estatísticas
        estatisticas = gerador.get_estatisticas()
        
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
            "gerador": {
                "cpf_cnpj": gerador.cpf_cnpj,
                "distribuidora": gerador.distribuidora.nome,
                "distribuidora_id": gerador.distribuidora.id,
                "cliente": gerador.cliente.user.first_name if gerador.cliente else None,
                "cliente_id": gerador.cliente.id if gerador.cliente else None,
                "created_at": gerador.created_at,
                "updated_at": gerador.updated_at,
            },
            "estatisticas": estatisticas
        }
        
    except Exception as e:
        logger.error(f"Erro ao obter perfil do gerador {request.user.id}: {e}")
        raise HttpError(500, "Erro interno do servidor")


@gerador_router.put("/perfil/", response=GeradorPerfilUpdateResponse, tags=["Geradores"])
def atualizar_perfil_gerador(request: HttpRequest, data: GeradorPerfilUpdateSchema):
    """
    Atualiza o perfil do gerador logado.
    """
    try:
        user = request.user
        if user.tipos != 'GE':
            raise HttpError(403, "Acesso permitido apenas para geradores")
            
        gerador = get_object_or_404(Gerador, user=user)
        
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
        
        # Atualizar dados específicos do gerador
        campos_gerador_atualizados = []
        if data.cpf_cnpj is not None:
            gerador.cpf_cnpj = data.cpf_cnpj
            campos_gerador_atualizados.append('cpf_cnpj')
        
        if campos_gerador_atualizados:
            gerador.save(update_fields=campos_gerador_atualizados)
        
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
                "cpf_cnpj": gerador.cpf_cnpj,
            }
        }
        
    except HttpError:
        raise
    except Exception as e:
        logger.error(f"Erro ao atualizar perfil do gerador {request.user.id}: {e}")
        raise HttpError(500, "Erro interno do servidor")


@gerador_router.get("/dashboard/", response=GeradorDashboardResponse, tags=["Geradores"])
def dashboard_gerador(request: HttpRequest):
    """
    Retorna dados do dashboard para o gerador.
    """
    try:
        user = request.user
        if user.tipos != 'GE':
            raise HttpError(403, "Acesso permitido apenas para geradores")
            
        gerador = get_object_or_404(Gerador, user=user)
        
        # Obter usinas do gerador
        usinas = gerador.get_usinas()
        
        # Calcular produção total
        producao_total = gerador.get_producao_total()
        
        dashboard_data = {
            "gerador": {
                "nome": user.first_name,
                "distribuidora": gerador.distribuidora.nome,
                "cliente": gerador.cliente.user.first_name if gerador.cliente else None,
            },
            "resumo": {
                "total_usinas": usinas.count(),
                "producao_total": float(producao_total),
                "distribuidora": gerador.distribuidora.nome,
                "status": "Ativo" if user.is_active else "Inativo",
            },
            "usinas": [
                {
                    "id": usina.id,
                    "nome": usina.nome,
                    "potencia_instalada": float(usina.potencia_instalada) if hasattr(usina, 'potencia_instalada') else 0,
                    "status": "Ativa" if usina.ativo else "Inativa",
                }
                for usina in usinas[:5]  # Últimas 5 usinas
            ]
        }
        
        return dashboard_data
        
    except Exception as e:
        logger.error(f"Erro ao obter dashboard do gerador {request.user.id}: {e}")
        raise HttpError(500, "Erro interno do servidor")


@gerador_router.get("/usinas/", tags=["Geradores"])
def listar_usinas_gerador(request: HttpRequest):
    """
    Lista as usinas do gerador logado.
    """
    try:
        user = request.user
        if user.tipos != 'GE':
            raise HttpError(403, "Acesso permitido apenas para geradores")
            
        gerador = get_object_or_404(Gerador, user=user)
        
        # Obter usinas do gerador
        usinas = gerador.get_usinas()
        
        usinas_data = []
        for usina in usinas:
            usinas_data.append({
                "id": usina.id,
                "nome": usina.nome,
                "potencia_instalada": float(usina.potencia_instalada) if hasattr(usina, 'potencia_instalada') else 0,
                "status": "Ativa" if usina.ativo else "Inativa",
                "data_criacao": usina.data_criacao if hasattr(usina, 'data_criacao') else None,
            })
        
        return {
            "total_usinas": len(usinas_data),
            "usinas": usinas_data
        }
        
    except Exception as e:
        logger.error(f"Erro ao listar usinas do gerador {request.user.id}: {e}")
        raise HttpError(500, "Erro interno do servidor")