from ninja import Router
from django.shortcuts import get_object_or_404
from django.http import HttpRequest, JsonResponse
from typing import Any, Dict

from usuarios.models import Users, Cliente, UnidadeConsumidora, Gerador
from distribuidoras.models import Cliente_Distribuidora
from usuarios.schema import (
    JWTAuth,
    ClientePerfilResponse,
    ClientePerfilUpdateSchema,
    ClientePerfilUpdateResponse,
)
from usuarios.api import user_roles_required

router = Router(tags=["Perfil Cliente"])

def _calcular_estatisticas_cliente(cliente_id: int) -> Dict[str, Any]:
    """Calcula e retorna as estatísticas de um cliente."""
    total_unidades = UnidadeConsumidora.objects.filter(cliente_id=cliente_id).count()
    unidades_ativas = UnidadeConsumidora.objects.filter(cliente_id=cliente_id, user__is_active=True).count()
    total_geradores = Gerador.objects.filter(cliente_id=cliente_id).count()
    geradores_ativos = Gerador.objects.filter(cliente_id=cliente_id, user__is_active=True).count()
    
    distribuidoras = Cliente_Distribuidora.objects.filter(cliente_id=cliente_id).select_related('distribuidora', 'distribuidora__distribuidora')
    distribuidoras_nomes = [d.distribuidora.distribuidora.nome for d in distribuidoras if d.distribuidora and d.distribuidora.distribuidora]

    return {
        "total_unidades_consumidoras": total_unidades,
        "unidades_consumidoras_ativas": unidades_ativas,
        "total_geradores": total_geradores,
        "geradores_ativos": geradores_ativos,
        "distribuidoras_associadas": len(distribuidoras_nomes),
        "nomes_distribuidoras": list(set(distribuidoras_nomes)),
    }

@router.get("/perfil/", auth=JWTAuth(), response=ClientePerfilResponse)
@user_roles_required('CL')
def obter_perfil_cliente(request: HttpRequest) -> Dict[str, Any]:
    """
    Retorna os detalhes do perfil do cliente autenticado.
    """
    cliente = get_object_or_404(Cliente, user_id=request.auth.id)
    user = cliente.user

    usuario_data = {
        "id": user.id,
        "username": user.username,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "email": user.email,
        "telefone": user.telefone,
        "endereco": user.endereco,
        "data_criacao": user.date_joined.strftime("%d/%m/%Y"),
        "ultimo_login": user.last_login.strftime("%d/%m/%Y %H:%M") if user.last_login else "Nunca",
    }

    cliente_data = {
        "id": cliente.user_id,
        "uc": user.username,
        "tipo": cliente.get_tipo_display(),
    }

    estatisticas = _calcular_estatisticas_cliente(cliente.user_id)

    return {
        "usuario": usuario_data,
        "cliente": cliente_data,
        "estatisticas": estatisticas,
    }

@router.patch("/perfil/", auth=JWTAuth(), response=ClientePerfilUpdateResponse)
@user_roles_required('CL')
def atualizar_perfil_cliente(request: HttpRequest, payload: ClientePerfilUpdateSchema) -> Dict[str, Any]:
    """
    Atualiza as informações do perfil do cliente autenticado.
    """
    user = get_object_or_404(Users, id=request.auth.id)
    update_data = payload.dict(exclude_unset=True)
    
    if not update_data:
        return JsonResponse({"success": False, "message": "Nenhum dado fornecido para atualização."}, status=400)

    if 'email' in update_data and Users.objects.filter(email=update_data['email']).exclude(id=user.id).exists():
        return JsonResponse({"success": False, "message": "Este email já está em uso por outro usuário."}, status=400)
    
    for key, value in update_data.items():
        setattr(user, key, value)
    
    user.save()

    updated_user_data = {
        "id": user.id,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "email": user.email,
        "telefone": user.telefone,
        "endereco": user.endereco,
    }

    return {
        "success": True,
        "message": "Perfil atualizado com sucesso!",
        "usuario": updated_user_data,
    } 