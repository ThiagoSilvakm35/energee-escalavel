from typing import List, Optional, Dict, Any
from ninja import Router
from ninja.errors import HttpError
from django.core.paginator import Paginator
from django.db import transaction
from django.http import JsonResponse, HttpRequest, HttpResponseForbidden
from django.shortcuts import get_object_or_404
from django.db.models import Q, Count, Prefetch
from datetime import datetime

from distribuidoras.models import (
    Distribuidora,
    Organizacao_Distribuidora,
    Cliente_Distribuidora
)
from usuarios.models import (
    Organizacao,
    Administrador,
    Cliente
)
from usuarios.schema import JWTAuth
from distribuidoras.schema import (
    DistribuidorasCreateSchema,
    DistribuidorasSchemaResponse,
    DistribuidorasUpdateSchema,
    DistribuidoraClienteResponse,
    DistribuidorasClienteUpdateSchema,
    DistribuidorasClienteSchemaResponse,
    DistribuidoraDetailSchemaResponse,
    DistribuidoraClienteDetailSchemaResponse,
    DistribuidorasDisponiveisResponse
)
from usuarios.api import user_roles_required

router = Router()

# ==============================|| FUNÇÕES AUXILIARES ||============================== //

def validate_pagination(page: int, page_size: int) -> Optional[Dict[str, Any]]:
    """Valida parâmetros de paginação e retorna erro se inválido."""
    if page < 1 or page_size < 1:
        return {"detail": "Parâmetros page e page_size devem ser maiores que 0.", "status": 400}
    
    if page_size > 100:
        return {"detail": "page_size não pode ser maior que 100.", "status": 400}
    
    return None

def parse_boolean_filter(value: Optional[str]) -> Optional[bool]:
    """Converte string em boolean para filtros."""
    if not value:
        return None
    
    value_lower = value.lower().strip()
    if value_lower in ['true', '1', 't', 'y', 'yes', 'ativo']:
        return True
    elif value_lower in ['false', '0', 'f', 'n', 'no', 'inativo']:
        return False
    
    return None

def apply_ordering(query, ordenar_por: Optional[str], ordem: str, campos_ordenacao: dict, campo_padrao: str):
    """Aplica ordenação otimizada à query."""
    campo_ordenacao = campo_padrao
    if ordenar_por and ordenar_por in campos_ordenacao:
        campo_ordenacao = campos_ordenacao[ordenar_por]
    
    if ordem.lower() == 'desc':
        campo_ordenacao = f'-{campo_ordenacao}'
    
    return query.order_by(campo_ordenacao, 'id')

def create_paginated_response(paginator, page: int, page_size: int, items_data: List[Dict]) -> Dict[str, Any]:
    """Cria resposta paginada padronizada."""
    page_obj = paginator.get_page(page)
    
    return {
        "total_items": paginator.count,
        "total_pages": paginator.num_pages,
        "current_page": page,
        "page_size": page_size,
        "has_previous": page_obj.has_previous(),
        "has_next": page_obj.has_next(),
        "items": items_data
    }

def validate_page_number(page: int, paginator) -> Optional[Dict[str, Any]]:
    """Valida se o número da página existe."""
    if page > paginator.num_pages and paginator.num_pages > 0:
        return {
            "detail": f"Página {page} não encontrada. Total de páginas: {paginator.num_pages}",
            "status": 400
        }
    return None

# ==============================|| ENDPOINTS OTIMIZADOS ||============================== //

@router.get(
    "/",
    response=Dict[str, Any],
    auth=JWTAuth(),
    tags=["Listar todas Distribuidoras (sistema)"],
    description="Endpoint otimizado para listar todas as distribuidoras do sistema"
)
@user_roles_required('AD')
def listar_distribuidoras(
    request: HttpRequest,
    page: int = 1,
    page_size: int = 10,
    nome: Optional[str] = None,
    status: Optional[str] = None,
    ordenar_por: Optional[str] = None,
    ordem: str = 'asc'
) -> JsonResponse:
    """Lista as distribuidoras da tabela principal 'Distribuidora'."""
    try:
        # Validação de paginação
        validation_error = validate_pagination(page, page_size)
        if validation_error:
            return JsonResponse(validation_error, status=validation_error["status"])

        # Consulta base
        query = Distribuidora.objects.all()

        # Filtros otimizados
        if nome:
            query = query.filter(nome__icontains=nome.strip())

        status_bool = parse_boolean_filter(status)
        if status_bool is not None:
            query = query.filter(status=status_bool)

        # Ordenação otimizada
        campos_ordenacao = {
            'nome': 'nome',
            'status': 'status',
            'id': 'id'
        }
        
        query = apply_ordering(query, ordenar_por, ordem, campos_ordenacao, 'nome')

        # Paginação otimizada
        paginator = Paginator(query, page_size)
        
        # Validação de página
        page_error = validate_page_number(page, paginator)
        if page_error:
            return JsonResponse(page_error, status=page_error["status"])
        
        page_obj = paginator.get_page(page)

        items_data = [
            {
                "id": dist.id,
                "nome": dist.nome,
                "status": dist.status
            }
            for dist in page_obj
        ]

        response = create_paginated_response(paginator, page, page_size, items_data)
        return JsonResponse(response, status=200)
        
    except Exception as e:
        return JsonResponse({"detail": f"Erro interno: {str(e)}"}, status=500)

@router.get(
    "/listar-disponiveis",
    response=DistribuidorasDisponiveisResponse,
    auth=JWTAuth(),
    tags=["Listar Distribuidoras Disponíveis"],
    description="Endpoint otimizado para listar distribuidoras disponíveis com filtros profissionais"
)
@user_roles_required('AD')
def listar_distribuidoras_disponiveis(
    request,
    page: int = 1,
    page_size: int = 10,
    nome: Optional[str] = None,
    status: Optional[str] = None,
    ordenar_por: Optional[str] = None,
    ordem: str = 'asc'
):
    """
    Lista as distribuidoras que ainda não foram associadas a organização do administrador logado.
    
    Args:
        request: Requisição HTTP com dados de autenticação
        page: Número da página para paginação (padrão: 1)
        page_size: Tamanho da página para paginação (padrão: 10)
        nome: Filtro opcional por nome da distribuidora
        status: Filtro opcional por status (true/false)
        ordenar_por: Campo para ordenação (nome, status, id)
        ordem: Ordem da ordenação (asc/desc, padrão: asc)
        
    Returns:
        DistribuidorasDisponiveisResponse: Lista paginada de distribuidoras disponíveis
        
    Raises:
        HttpError: Em caso de erro de validação ou interno
    """
    try:
        validation_error = validate_pagination(page, page_size)
        if validation_error:
            return JsonResponse(validation_error, status=validation_error["status"])
            
        administrador = get_object_or_404(Administrador, user_id=request.auth.id)
        organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
        
        distribuidoras_associadas_ids = list(
            Organizacao_Distribuidora.objects.filter(organizacao=organizacao)
            .values_list('distribuidora_id', flat=True)
        )
        
        query = Distribuidora.objects.exclude(id__in=distribuidoras_associadas_ids)
        
        if nome:
            query = query.filter(nome__icontains=nome.strip())
            
        status_bool = parse_boolean_filter(status)
        if status_bool is not None:
            query = query.filter(status=status_bool)
        
        campos_ordenacao = {
            'nome': 'nome',
            'status': 'status',
            'id': 'id'
        }
        
        query = apply_ordering(query, ordenar_por, ordem, campos_ordenacao, 'nome')
        
        paginator = Paginator(query, page_size)
        
        page_error = validate_page_number(page, paginator)
        if page_error:
            return JsonResponse(page_error, status=page_error["status"])
        
        page_obj = paginator.get_page(page)
        
        items_data = [
            {
                "id": dist.id,
                "nome": dist.nome,
                "status": dist.status
            }
            for dist in page_obj
        ]
        
        response = create_paginated_response(paginator, page, page_size, items_data)
        return response
        
    except Exception as e:
        return JsonResponse({"detail": f"Erro interno: {str(e)}"}, status=500)

# ------------------------------------------------------------------------------
# 2) POST /api/v1/distribuidoras/
#    Criar uma nova Distribuidora e associá-la ao Administrador que chamou (ou outro ID).
#    Exemplo de schema: DistribuidorasCreateSchema com { "nome": "..." } etc.
# ------------------------------------------------------------------------------
@router.post("/", auth=JWTAuth(), tags=["Distribuidoras Associar"], response=DistribuidorasSchemaResponse)
@user_roles_required('AD')
def criar_distribuidoras(request, payload: DistribuidorasCreateSchema):
    
    try:
        administrador = get_object_or_404(Administrador, user_id=request.auth.id)
        organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)   
        distribuidora = Distribuidora.objects.get(id=payload.distribuidora_id)
        distribuidoras = Organizacao_Distribuidora.objects.filter(organizacao=organizacao)

        with transaction.atomic():
            if distribuidoras.filter(distribuidora=distribuidora).exists():
                raise HttpError(403, f"Distribuidora já associada a organização")

            distribuidora_associada = Organizacao_Distribuidora.objects.create(organizacao=organizacao, distribuidora=distribuidora)
    
        response = {                                                
            "msg": "Distribuidora associada com sucesso", 
            "id": distribuidora_associada.id,
            "nome": distribuidora_associada.distribuidora.nome,
            "status": distribuidora_associada.status
        }
        return response

    except Distribuidora.DoesNotExist:
        raise HttpError(404, "Distribuidora não encontrada")
    except Exception as e:
        raise HttpError(400, f"Erro ao criar Distribuidora: {e}")

# ------------------------------------------------------------------------------
# 3) GET /api/v1/distribuidoras/distribuidoras_administrador
#    Listar Distribuidoras ASSOCIADAS a um administrador (pivot 'Organizacao_Distribuidora').
# ------------------------------------------------------------------------------
@router.get(
    "/distribuidoras_administrador",
    response=Dict[str, Any],
    auth=JWTAuth(),
    tags=["Listar Distribuidoras Administrador"],
    description="Endpoint otimizado para listar distribuidoras associadas ao administrador com filtros profissionais"
)
@user_roles_required('AD')
def listar_distribuidoras_administrador(
    request,
    page: int = 1,
    page_size: int = 10,
    nome: Optional[str] = None,
    status: Optional[str] = None,
    distribuidora_status: Optional[str] = None,
    ordenar_por: Optional[str] = None,
    ordem: str = 'asc'
) -> JsonResponse:
    """Lista somente as distribuidoras associadas ao administrador logado (pivot) com filtros otimizados."""
    try:
        # Validação de paginação
        validation_error = validate_pagination(page, page_size)
        if validation_error:
            return JsonResponse(validation_error, status=validation_error["status"])

        # Obtém o administrador autenticado
        administrador = get_object_or_404(Administrador, user_id=request.auth.id)
        organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)

        # Query base otimizada com select_related e annotation para contagem de clientes
        query = Organizacao_Distribuidora.objects.select_related(
            'organizacao', 'distribuidora'
        ).filter(organizacao=organizacao).annotate(
            total_clientes=Count('cliente_distribuidora', distinct=True)
        )

        # Filtros otimizados
        if nome:
            query = query.filter(distribuidora__nome__icontains=nome.strip())

        # Filtro por status da associação (pivot)
        status_bool = parse_boolean_filter(status)
        if status_bool is not None:
            query = query.filter(status=status_bool)

        # Filtro por status da distribuidora principal
        distribuidora_status_bool = parse_boolean_filter(distribuidora_status)
        if distribuidora_status_bool is not None:
            query = query.filter(distribuidora__status=distribuidora_status_bool)

        # Ordenação otimizada
        campos_ordenacao = {
            'nome': 'distribuidora__nome',
            'status': 'status',
            'distribuidora_status': 'distribuidora__status',
            'id': 'id',
            'data_associacao': 'id',  # usando ID como proxy para data de associação
            'total_clientes': 'total_clientes'
        }
        
        query = apply_ordering(query, ordenar_por, ordem, campos_ordenacao, 'distribuidora__nome')

        # Paginação otimizada
        paginator = Paginator(query, page_size)
        
        # Validação de página
        page_error = validate_page_number(page, paginator)
        if page_error:
            return JsonResponse(page_error, status=page_error["status"])
        
        page_obj = paginator.get_page(page)

        items_data = [
            {
                "pivot_id": item.id,  # ID do pivot
                "distribuidora_id": item.distribuidora.id,  # ID real da distribuidora
                "nome": item.distribuidora.nome,
                "status": item.status,  # Status da associação
                "distribuidora_status": item.distribuidora.status,  # Status da distribuidora principal
                "total_clientes": item.total_clientes,  # Contagem otimizada com annotations
                "desconto": "0"  # Valor padrão, será atualizado se houver clientes associados
            }
            for item in page_obj
        ]

        # Buscar dados de desconto para cada distribuidora
        for item_data in items_data:
            pivot_id = item_data["pivot_id"]
            cliente_distribuidora = Cliente_Distribuidora.objects.filter(
                distribuidora_id=pivot_id
            ).first()
            
            if cliente_distribuidora:
                item_data["desconto"] = cliente_distribuidora.desconto

        response = create_paginated_response(paginator, page, page_size, items_data)
        return JsonResponse(response, status=200)

    except Exception as e:
        return JsonResponse({"detail": f"Erro interno: {str(e)}"}, status=500)

# ------------------------------------------------------------------------------
# 4) PATCH /api/v1/distribuidoras/{id}
#    Editar Distribuidora do administrador, onde {id} é o ID do pivot (Organizacao_Distribuidora).
# ------------------------------------------------------------------------------
@router.patch("/{id}", auth=JWTAuth(), tags=["Distribuidoras editar"], response=DistribuidorasSchemaResponse)
@user_roles_required('AD')
def editar_distribuidoras(request, id: int, payload: DistribuidorasUpdateSchema):
    """
    Recebe o ID do pivot Organizacao_Distribuidora e atualiza o status ou outros campos.
    """
    try:
        with transaction.atomic():
            administrador = get_object_or_404(Administrador, user_id=request.auth.id)
            organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
            pivot = get_object_or_404(Organizacao_Distribuidora, id=id, organizacao=organizacao)

            # Atualiza o status da associação
            pivot.status = payload.status
            pivot.save()

            # Atualiza os dados dos clientes associados a esta distribuidora
            Cliente_Distribuidora.objects.filter(distribuidora=pivot).update(
                status=pivot.status,
                desconto=payload.desconto,
                login=payload.login,
                password=payload.password
            )

        response = {
            "msg": "Distribuidora (pivot) editada com sucesso",
            "id": pivot.id,  # ID do pivot
            "nome": pivot.distribuidora.nome,
            "status": pivot.status
        }
        return response
    except Organizacao_Distribuidora.DoesNotExist:
        raise HttpError(404, "Distribuidora do administrador não encontrada")

# ------------------------------------------------------------------------------
# 5) DELETE /api/v1/distribuidoras/{id}
#    Excluir Distribuidora do administrador, onde {id} é o ID do pivot (Organizacao_Distribuidora).
# ------------------------------------------------------------------------------
@router.delete("/{id}", auth=JWTAuth(), tags=["Distribuidoras Excluir"])
@user_roles_required('AD')
def excluir_distribuidoras(request, id: int):
    """
    Recebe o ID do pivot Organizacao_Distribuidora e exclui a associação.
    (Não apaga a tabela principal 'Distribuidora'.)
    """
    try:
        administrador = get_object_or_404(Administrador, user_id=request.auth.id)
        organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
        pivot = get_object_or_404(Organizacao_Distribuidora, id=id, organizacao=organizacao)

        # Verifica se há clientes associados nesta pivot
        if Cliente_Distribuidora.objects.filter(distribuidora=pivot).exists():
            raise HttpError(403, "Não é possível excluir: existem clientes associados.")

        with transaction.atomic():  
            pivot.delete()

        return {"message": "Distribuidora (pivot) excluída com sucesso"}
    except Organizacao_Distribuidora.DoesNotExist:
        raise HttpError(404, "Distribuidora da organização não encontrada")

# ------------------------------------------------------------------------------
# 6) GET /api/v1/distribuidoras/{id}
#    Detail Distribuidora do administrador, onde {id} é o ID do pivot (Organizacao_Distribuidora).
# ------------------------------------------------------------------------------
@router.get("/{id}", auth=JWTAuth(), response=DistribuidoraDetailSchemaResponse, tags=["Distribuidora detalhes"])
@user_roles_required('AD')
def detail_distribuidora(request, id: int):
    """
    Recebe o ID do pivot Organizacao_Distribuidora e retorna detalhes.
    """
    administrador = get_object_or_404(Administrador, user_id=request.auth.id)
    organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
    pivot = get_object_or_404(
        Organizacao_Distribuidora,
        id=id,
        organizacao=organizacao
    )

    # Busca os dados do primeiro cliente associado para obter os valores padrão
    cliente_distribuidora = Cliente_Distribuidora.objects.filter(distribuidora=pivot).first()

    response = {
        "id": pivot.id,
        "status": pivot.status,
        "distribuidora": pivot.distribuidora.nome,
        "desconto": cliente_distribuidora.desconto if cliente_distribuidora else "0",
        "login": cliente_distribuidora.login if cliente_distribuidora else "",
        "password": cliente_distribuidora.password if cliente_distribuidora else ""
    }
    return response

# ------------------------------------------------------------------------------
# 7) GET /api/v1/distribuidoras/distribuidoras_cliente/{id}
#    Listar Distribuidoras de um cliente, onde {id} é o user_id do Cliente.
#    Aqui acessamos o pivot 'Cliente_Distribuidora'.
# ------------------------------------------------------------------------------
@router.get(
    "/distribuidoras_cliente/{id}",
    response=DistribuidoraClienteResponse,
    auth=JWTAuth(),
    tags=["Distribuidoras Cliente listar"],
    description="Endpoint otimizado para listar distribuidoras associadas a um cliente com filtros profissionais"
)
@user_roles_required('AD', 'CL')
def listar_distribuidoras_cliente(
    request,
    id: int,  # user_id do cliente
    page: int = 1,
    page_size: int = 10,
    nome: Optional[str] = None,
    status: Optional[str] = None,
    distribuidora_status: Optional[str] = None,
    desconto_min: Optional[float] = None,
    desconto_max: Optional[float] = None,
    login: Optional[str] = None,
    ordenar_por: Optional[str] = None,
    ordem: str = 'asc'
):
    """Lista as Distribuidoras associadas a um cliente (pivot 'Cliente_Distribuidora') com filtros otimizados."""
    try:
        # Validação de paginação
        validation_error = validate_pagination(page, page_size)
        if validation_error:
            raise HttpError(validation_error["status"], validation_error["detail"])

        # Obtém o cliente
        cliente = get_object_or_404(Cliente, user_id=id)
        
        # Verificação de permissão: Admin pode ver qualquer cliente, Cliente só pode ver a si mesmo
        if request.auth.tipos == 'CL' and request.auth.id != id:
            raise HttpError(403, "Você só pode acessar suas próprias distribuidoras")

        # Query base otimizada com select_related para evitar consultas N+1
        query = Cliente_Distribuidora.objects.select_related(
            'cliente__user',
            'distribuidora__organizacao',
            'distribuidora__distribuidora'
        ).filter(cliente=cliente)

        # Filtros otimizados
        if nome:
            query = query.filter(distribuidora__distribuidora__nome__icontains=nome.strip())
        
        # Filtro por status da associação cliente-distribuidora
        status_bool = parse_boolean_filter(status)
        if status_bool is not None:
            query = query.filter(status=status_bool)

        # Filtro por status da distribuidora principal
        distribuidora_status_bool = parse_boolean_filter(distribuidora_status)
        if distribuidora_status_bool is not None:
            query = query.filter(distribuidora__distribuidora__status=distribuidora_status_bool)

        # Filtros de desconto
        if desconto_min is not None:
            # Convertendo para string para comparação (desconto é CharField)
            query = query.filter(desconto__gte=str(desconto_min))
        
        if desconto_max is not None:
            query = query.filter(desconto__lte=str(desconto_max))

        # Filtro por login (busca parcial)
        if login:
            query = query.filter(login__icontains=login.strip())

        # Ordenação otimizada
        campos_ordenacao = {
            'nome': 'distribuidora__distribuidora__nome',
            'status': 'status',
            'distribuidora_status': 'distribuidora__distribuidora__status',
            'desconto': 'desconto',
            'login': 'login',
            'id': 'id'
        }
        
        query = apply_ordering(query, ordenar_por, ordem, campos_ordenacao, 'distribuidora__distribuidora__nome')

        # Paginação otimizada
        paginator = Paginator(query, page_size)
        
        # Validação de página
        page_error = validate_page_number(page, paginator)
        if page_error:
            raise HttpError(page_error["status"], page_error["detail"])
        
        page_obj = paginator.get_page(page)

        items_data = [
            {
                "id": dist.id,  # ID do pivot Cliente_Distribuidora
                "distribuidora_id": dist.distribuidora.id,  # ID do Organizacao_Distribuidora
                "distribuidora_principal_id": dist.distribuidora.distribuidora.id,  # ID da Distribuidora principal
                "nome": dist.distribuidora.distribuidora.nome,
                "status": dist.status,  # Status da associação cliente-distribuidora
                "distribuidora_status": dist.distribuidora.distribuidora.status,  # Status da distribuidora principal
                "desconto": dist.desconto,
                "login": dist.login,
                # Informações do administrador responsável
                "administrador": {
                    "id": dist.distribuidora.organizacao.id,
                    "nome": f"{dist.distribuidora.organizacao.nome}"
                }
            }
            for dist in page_obj
        ]

        response = create_paginated_response(paginator, page, page_size, items_data)
        return response

    except Exception as e:
        raise HttpError(500, f"Erro interno: {str(e)}")

# ------------------------------------------------------------------------------
# 8) PATCH /api/v1/distribuidoras/distribuidoras_clientes/{cliente_id}/{distribuidora_id}
#    Editar Distribuidora do cliente, onde {distribuidora_id} = ID do pivot Cliente_Distribuidora
#    e {cliente_id} é o user_id do Cliente (ou PK se preferir).
# ------------------------------------------------------------------------------
@router.patch(
    "/distribuidoras_clientes/{cliente_id}/{distribuidora_id}",
    auth=JWTAuth(),
    tags=["Distribuidoras Cliente editar"],
    response=DistribuidorasClienteSchemaResponse
)
@user_roles_required('AD')
def editar_distribuidoras_cliente(
    request,
    cliente_id: int,          # user_id do Cliente
    distribuidora_id: int,    # ID do pivot Cliente_Distribuidora
    payload: DistribuidorasClienteUpdateSchema
):
    """
    Atualiza status/desconto/etc. na pivot 'Cliente_Distribuidora'.
    """
    try:
        with transaction.atomic():
            administrador = get_object_or_404(Administrador, user_id=request.auth.id)
            organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
            cliente = get_object_or_404(Cliente, user_id=cliente_id)

            # Buscamos no pivot do cliente
            pivot = get_object_or_404(Cliente_Distribuidora, id=distribuidora_id, cliente=cliente)

            # Garante que o pivot superior (pivot.distribuidora) pertence ao admin:
            if pivot.distribuidora.organizacao != organizacao:
                raise HttpError(403, "Você não tem permissão para editar esta distribuidora do cliente")

            # Se a distribuidora (pivot superior) estiver inativa, não pode ativar? (Exemplo)
            if pivot.distribuidora.status is False and payload.status is True:
                raise HttpError(403, "Não é possível ativar uma distribuidora que está inativa no pivot do administrador.")

            # Salva alterações
            pivot.desconto = payload.desconto
            pivot.status = payload.status
            pivot.save()

        response = {
            "msg": "Distribuidora do cliente editada com sucesso",
            "id": pivot.id,
            "cliente": pivot.cliente.user.first_name,
            "distribuidora": pivot.distribuidora.distribuidora.nome,
            "status": pivot.status,
            "desconto": pivot.desconto
        }
        return response
    except Cliente_Distribuidora.DoesNotExist:
        raise HttpError(404, "Distribuidora do cliente não encontrada")

# ------------------------------------------------------------------------------
# 9) GET /api/v1/distribuidoras/distribuidora_cliente/{cliente_id}/{distribuidora_id}
#    Detail Distribuidora Cliente, onde {distribuidora_id} = ID do pivot Cliente_Distribuidora,
#    e {cliente_id} é o user_id do Cliente.
# ------------------------------------------------------------------------------
@router.get(
    "/distribuidora_cliente/{cliente_id}/{distribuidora_id}",
    auth=JWTAuth(),
    response=DistribuidoraClienteDetailSchemaResponse,
    tags=["Distribuidora Clientes detalhes"]
)
@user_roles_required('AD')
def detail_distribuidora_cliente(request, cliente_id: int, distribuidora_id: int):
    """
    Retorna detalhes da pivot 'Cliente_Distribuidora' para um determinado cliente.
    """
    pivot = get_object_or_404(
        Cliente_Distribuidora,
        id=distribuidora_id,
        cliente__user_id=cliente_id
    )
    administrador = get_object_or_404(Administrador, user_id=request.auth.id)
    organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
    # Verifica permissão
    if pivot.distribuidora.organizacao != organizacao:
        raise HttpError(403, "Você não tem permissão para ver os detalhes desta distribuidora")

    response = {
        "id": pivot.id,
        "desconto": pivot.desconto,
        "status": pivot.status, 
        "cliente": {
            "id": pivot.cliente.user_id,
            "nome": pivot.cliente.user.first_name
        },
        "distribuidora": {
            "id": pivot.distribuidora.distribuidora.id,
            "nome": pivot.distribuidora.distribuidora.nome
        }
    }
    return response
