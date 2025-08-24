from ninja import NinjaAPI, Router
from .models import Usinas
from typing import Optional, Dict, Any
from pydantic import Field
from usinas.schema import UsinaResponse,UsinasCreateSchema,UsinasSchemaResponse,UsinasUpdateSchema,UsinaDetailSchemaResponse, UsinaListFilters
from usuarios.schema import JWTAuth
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q, Prefetch
from usuarios.api import user_roles_required
from usuarios.models import Cliente, Administrador,Gerador, Organizacao
from usinas.models import Usinas
from distribuidoras.models import Distribuidora,Cliente_Distribuidora
from django.shortcuts import get_object_or_404
from ninja.errors import HttpError
from django.http import HttpResponseForbidden
from faturas.models import Fatura
from datetime import datetime
from django.core.cache import cache
from ninja.params import Query

router = Router() 

# Funções auxiliares para otimização de consultas de usinas
def _get_base_usina_query(organizacao_id=None, cliente_id=None, gerador_id=None):
    """Query base otimizada para usinas."""
    query = Usinas.objects.select_related(
        'cliente__user',
        'gerador__user', 
        'distribuidora',
        'organizacao'
    )
    
    if organizacao_id:
        query = query.filter(organizacao_id=organizacao_id)
    elif cliente_id:
        query = query.filter(cliente_id=cliente_id)
    elif gerador_id:
        query = query.filter(gerador_id=gerador_id)
    
    return query

def _validate_pagination_params_usinas(page, page_size):
    """Valida parâmetros de paginação para usinas."""
    if page < 1 or page_size < 1:
        raise HttpError(400, "Parâmetros page e page_size devem ser maiores que 0")
    
    if page_size > 100:
        raise HttpError(400, "page_size não pode ser maior que 100")

def _apply_usina_text_filters(queryset, **filters):
    """Aplica filtros de texto de forma otimizada para usinas."""
    # Filtro de nome (busca parcial)
    if filters.get('nome'):
        if isinstance(filters['nome'], str):
            queryset = queryset.filter(nome__icontains=filters['nome'].strip())
    
    # Filtro de UC (busca parcial)
    if filters.get('uc'):
        if isinstance(filters['uc'], str):
            queryset = queryset.filter(uc__icontains=filters['uc'].strip())
    
    # Filtro de distribuidora (busca parcial por nome)
    if filters.get('distribuidora'):
        if isinstance(filters['distribuidora'], str):
            queryset = queryset.filter(distribuidora__nome__icontains=filters['distribuidora'].strip())
    
    # Filtro de gerador (busca parcial por nome)
    if filters.get('gerador'):
        # Verificar se é string ou objeto Gerador
        if isinstance(filters['gerador'], str):
            gerador_nome = filters['gerador'].strip()
        elif hasattr(filters['gerador'], 'user'):
            # Se for um objeto Gerador, usar o nome do usuário
            gerador_nome = filters['gerador'].user.first_name
        else:
            # Se for um ID (int), converter para string
            gerador_nome = str(filters['gerador'])
        
        if gerador_nome:
            queryset = queryset.filter(
                Q(gerador__user__first_name__icontains=gerador_nome) |
                Q(gerador__user__last_name__icontains=gerador_nome)
            )
    
    return queryset

def _apply_usina_choice_filters(queryset, **filters):
    """Aplica filtros de campos de escolha para usinas."""
    # Filtro de fonte
    if filters.get('fonte') and isinstance(filters['fonte'], str):
        fonte_mapping = {v.lower(): k for k, v in Usinas.choices_fonte}
        fonte_db_value = fonte_mapping.get(filters['fonte'].lower().strip())
        if fonte_db_value:
            queryset = queryset.filter(fonte=fonte_db_value)
    
    return queryset

def _apply_usina_boolean_filters(queryset, **filters):
    """Aplica filtros booleanos para usinas."""
    # Filtro de status
    if filters.get('status') and isinstance(filters['status'], str):
        status_lower = filters['status'].lower().strip()
        if status_lower in ['true', '1', 't', 'y', 'yes', 'ativo']:
            queryset = queryset.filter(status=True)
        elif status_lower in ['false', '0', 'f', 'n', 'no', 'inativo']:
            queryset = queryset.filter(status=False)
    
    # Filtro de ponta
    if filters.get('ponta') and isinstance(filters['ponta'], str):
        ponta_lower = filters['ponta'].lower().strip()
        if ponta_lower in ['true', '1', 't', 'y', 'yes']:
            queryset = queryset.filter(ponta=True)
        elif ponta_lower in ['false', '0', 'f', 'n', 'no']:
            queryset = queryset.filter(ponta=False)
    
    # Filtro de consumidores exclusivos
    if filters.get('consumidores_exclusivos') and isinstance(filters['consumidores_exclusivos'], str):
        exclusivos_lower = filters['consumidores_exclusivos'].lower().strip()
        if exclusivos_lower in ['true', '1', 't', 'y', 'yes']:
            queryset = queryset.filter(consumidores_exclusivos=True)
        elif exclusivos_lower in ['false', '0', 'f', 'n', 'no']:
            queryset = queryset.filter(consumidores_exclusivos=False)
    
    return queryset

def _apply_usina_date_filters(queryset, **filters):
    """Aplica filtros de data para usinas."""
    # Filtros de data de contrato
    if filters.get('data_contrato_inicio'):
        try:
            data_inicio = datetime.strptime(filters['data_contrato_inicio'], '%Y-%m-%d').date()
            queryset = queryset.filter(data_contrato__gte=data_inicio)
        except ValueError:
            raise HttpError(400, "Formato de data_contrato_inicio inválido. Use YYYY-MM-DD")
    
    if filters.get('data_contrato_fim'):
        try:
            data_fim = datetime.strptime(filters['data_contrato_fim'], '%Y-%m-%d').date()
            queryset = queryset.filter(data_contrato__lte=data_fim)
        except ValueError:
            raise HttpError(400, "Formato de data_contrato_fim inválido. Use YYYY-MM-DD")
    
    # Filtros de vencimento de contrato
    if filters.get('vencimento_contrato_inicio'):
        try:
            venc_inicio = datetime.strptime(filters['vencimento_contrato_inicio'], '%Y-%m-%d').date()
            queryset = queryset.filter(vencimento_contrato__gte=venc_inicio)
        except ValueError:
            raise HttpError(400, "Formato de vencimento_contrato_inicio inválido. Use YYYY-MM-DD")
    
    if filters.get('vencimento_contrato_fim'):
        try:
            venc_fim = datetime.strptime(filters['vencimento_contrato_fim'], '%Y-%m-%d').date()
            queryset = queryset.filter(vencimento_contrato__lte=venc_fim)
        except ValueError:
            raise HttpError(400, "Formato de vencimento_contrato_fim inválido. Use YYYY-MM-DD")
    
    return queryset

def _apply_usina_numeric_filters(queryset, **filters):
    """Aplica filtros numéricos para usinas."""
    # Filtros de potência
    if filters.get('potencia_min') is not None:
        # Convertendo para string para comparação (potencia é CharField)
        queryset = queryset.filter(potencia__gte=str(filters['potencia_min']))
    
    if filters.get('potencia_max') is not None:
        queryset = queryset.filter(potencia__lte=str(filters['potencia_max']))
    
    # Filtros de geração média
    if filters.get('geracao_media_min') is not None:
        queryset = queryset.filter(geracao_media__gte=filters['geracao_media_min'])
    
    if filters.get('geracao_media_max') is not None:
        queryset = queryset.filter(geracao_media__lte=filters['geracao_media_max'])
    
    return queryset

def _apply_usina_ordering(queryset, ordenar_por=None, ordem='asc'):
    """Aplica ordenação otimizada para usinas."""
    campos_ordenacao = {
        'nome': 'nome',
        'uc': 'uc', 
        'status': 'status',
        'fonte': 'fonte',
        'data_contrato': 'data_contrato',
        'vencimento_contrato': 'vencimento_contrato',
        'potencia': 'potencia',
        'geracao_media': 'geracao_media',
        'cliente': 'cliente__user__first_name',
        'gerador': 'gerador__user__first_name',
        'distribuidora': 'distribuidora__nome'
    }
    
    campo_ordenacao = 'nome'  # padrão
    if ordenar_por and ordenar_por in campos_ordenacao:
        campo_ordenacao = campos_ordenacao[ordenar_por]
    
    if ordem.lower() == 'desc':
        campo_ordenacao = f'-{campo_ordenacao}'
    
    return queryset.order_by(campo_ordenacao, 'id')  # id como critério secundário

def _validate_cliente_exists(cliente_id):
    """Valida se o cliente existe."""
    if cliente_id:
        try:
            cliente_id_int = int(cliente_id)
            if not Cliente.objects.filter(user_id=cliente_id_int).exists():
                return None
            return cliente_id_int
        except ValueError:
            return None
    return None

@router.get("/", response=UsinaResponse, auth=JWTAuth(), tags=["Usinas"], description="Endpoint otimizado para listar usinas com filtros profissionais.")
@user_roles_required('AD','GE')
def listar_usinas(
    request,
    filters: UsinaListFilters = Query(...),
    page: int = 1,
    page_size: int = 10,
    # Ordenação
    ordenar_por: Optional[str] = None,
    ordem: str = 'asc'
):
    """
    Lista usinas com filtros profissionais otimizados.
    Suporta filtros por nome, UC, cliente, distribuidora, gerador, status, fonte,
    datas de contrato, potência, geração média e campos booleanos.
    """
    
    # Validação básica de paginação
    _validate_pagination_params_usinas(page, page_size)

    # Query base otimizada com select_related
    if request.auth.tipos == 'AD':
        administrador = get_object_or_404(Administrador, user_id=request.auth.id)
        organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
        usinas = _get_base_usina_query(organizacao_id=organizacao.id)
    elif request.auth.tipos == 'GE':
        gerador = get_object_or_404(Gerador, user_id=request.auth.id)
        usinas = _get_base_usina_query(gerador_id=gerador.user_id)
    else:
        raise HttpError(403, "Tipo de usuário não autorizado")

   
    # Filtros de texto
    usinas = _apply_usina_text_filters(
        usinas,
        nome=filters.nome,
        uc=filters.uc,
        distribuidora=filters.distribuidora,
        gerador=filters.gerador
    )
    
    # Filtro por nome do cliente (novo)
    if filters.cliente_nome:
        usinas = usinas.filter(
            Q(cliente__user__first_name__icontains=filters.cliente_nome.strip()) |
            Q(cliente__user__last_name__icontains=filters.cliente_nome.strip())
        )
    
    # Filtro por cliente ID
    cliente_id_valid = _validate_cliente_exists(filters.cliente)
    if filters.cliente:  
        if cliente_id_valid:
            usinas = usinas.filter(cliente__user__id=cliente_id_valid)
        else:
            usinas = usinas.none()
    
    # Filtros de campos de escolha
    usinas = _apply_usina_choice_filters(usinas, fonte=filters.fonte)
    
    # Filtros booleanos
    usinas = _apply_usina_boolean_filters(
        usinas,
        status=filters.status,
        ponta=filters.ponta,
        consumidores_exclusivos=filters.consumidores_exclusivos
    )
    
    # Filtros de data
    usinas = _apply_usina_date_filters(
        usinas,
        data_contrato_inicio=filters.data_contrato_inicio,
        data_contrato_fim=filters.data_contrato_fim,
        vencimento_contrato_inicio=filters.vencimento_contrato_inicio,
        vencimento_contrato_fim=filters.vencimento_contrato_fim
    )
    
    # Filtros numéricos
    usinas = _apply_usina_numeric_filters(
        usinas,
        potencia_min=filters.potencia_min,
        potencia_max=filters.potencia_max,
        geracao_media_min=filters.geracao_media_min,
        geracao_media_max=filters.geracao_media_max
    )
    
    # ORDENAÇÃO OTIMIZADA
    usinas = _apply_usina_ordering(usinas, ordenar_por=ordenar_por, ordem=ordem)

    # PAGINAÇÃO OTIMIZADA
    paginator = Paginator(usinas, page_size)
    
    # Validação de página
    if page > paginator.num_pages and paginator.num_pages > 0:
        raise HttpError(400, f"Página {page} não encontrada. Total de páginas: {paginator.num_pages}")
    
    usinas_pagina = paginator.get_page(page)
    
    # RESPOSTA OTIMIZADA
    response = {
        "total_items": paginator.count,
        "total_pages": paginator.num_pages,
        "current_page": page,
        "page_size": page_size,
        "has_previous": usinas_pagina.has_previous(),
        "has_next": usinas_pagina.has_next(),
        "items": [
            {
                "id": usina.id,
                "uc": usina.uc,
                "nome": usina.nome,
                "potencia": str(int(float(usina.potencia) * 100)) if usina.potencia and float(usina.potencia) > 0 else "0",
                "geracao_media": str(int(usina.geracao_media * 100)) if usina.geracao_media and usina.geracao_media > 0 else "0",
                "fonte": usina.get_fonte_display(),
                "data_contrato": usina.data_contrato.isoformat(),
                "vencimento_contrato": usina.vencimento_contrato.isoformat(),
                "imposto": usina.imposto,
                "desconto_gestao": usina.desconto_gestao,
                "ponta": usina.ponta,
                "status": usina.status,
                "consumidores_exclusivos": usina.consumidores_exclusivos,
                "gerador": {
                    "id": usina.gerador.user.id,
                    "nome": f"{usina.gerador.user.first_name} {usina.gerador.user.last_name}".strip()
                } if usina.gerador else None,
                "cliente": {
                    "id": usina.cliente.user.id,
                    "nome": f"{usina.cliente.user.first_name} {usina.cliente.user.last_name}".strip()
                } if usina.cliente else None,  
                "distribuidora": {
                    "id": usina.distribuidora.id,
                    "nome": usina.distribuidora.nome
                },
                "created_at": usina.created_at.strftime('%Y-%m-%d %H:%M:%S') if usina.created_at else None,
                "updated_at": usina.updated_at.strftime('%Y-%m-%d %H:%M:%S') if usina.updated_at else None
            }
            for usina in usinas_pagina
        ],
    }
    return response
 
@router.post("/", auth=JWTAuth(), tags=["Usinas"], response=UsinasSchemaResponse)
@user_roles_required('AD')
def criar_usinas(request, payload: UsinasCreateSchema):

    try:
        with transaction.atomic():
            # Otimizar consultas usando select_related
            cli_distribuidora = get_object_or_404(
                Cliente_Distribuidora.objects.select_related('distribuidora__distribuidora'),
                id=payload.distribuidora_id
            )
            cliente = get_object_or_404(Cliente.objects.select_related('user'), user_id=payload.cliente_id)
            gerador = None
            if payload.gerador_id:
                gerador = get_object_or_404(Gerador.objects.select_related('user'), user_id=payload.gerador_id)

            administrador = get_object_or_404(Administrador, user_id=request.auth.id)
            organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
            usina = Usinas.objects.create(
                nome=payload.nome,
                uc=payload.uc,
                potencia=str(float(payload.potencia) / 100) if payload.potencia else "0",
                geracao_media=float(payload.geracao_media) / 100 if payload.geracao_media else 0,
                fonte=payload.fonte,
                data_contrato=payload.data_contrato,
                vencimento_contrato=payload.vencimento_contrato,
                imposto=payload.imposto,
                desconto_gestao=payload.desconto_gestao,
                ponta=payload.ponta,
                status=True,
                consumidores_exclusivos=payload.consumidores_exclusivos,
                distribuidora=cli_distribuidora.distribuidora.distribuidora,
                organizacao=organizacao,
                cliente=cliente,
                gerador=gerador
            )

            # Limpar cache relacionado
            cache_key = f"usinas_ids_{cliente.user_id}_{cli_distribuidora.distribuidora.distribuidora.id}"
            cache.delete(cache_key)

            response = {                                                
                "msg": "Usina criada com sucesso", 
                "id": usina.id,
                "uc": usina.uc,
                "nome": usina.nome,
                "potencia": str(int(float(usina.potencia) * 100)) if usina.potencia and float(usina.potencia) > 0 else "0",
                "geracao_media": str(int(usina.geracao_media * 100)) if usina.geracao_media and usina.geracao_media > 0 else "0",
                "fonte": usina.fonte,
                "data_contrato": usina.data_contrato,
                "vencimento_contrato": usina.vencimento_contrato,
                "imposto": usina.imposto,
                "desconto_gestao": usina.desconto_gestao,
                "ponta": usina.ponta,
                "status": usina.status,
                "consumidores_exclusivos": usina.consumidores_exclusivos,
                "distribuidora_id": usina.distribuidora_id,
                "organizacao_id": usina.organizacao_id,
                "cliente_id": usina.cliente_id,
                "gerador_id": usina.gerador_id,
                "created_at": usina.created_at.strftime('%Y-%m-%d %H:%M:%S') if usina.created_at else None,
                "updated_at": usina.updated_at.strftime('%Y-%m-%d %H:%M:%S') if usina.updated_at else None
            }
            return response

    except Distribuidora.DoesNotExist:
        raise HttpError(404, "Distribuidora não encontrada")
    except Cliente.DoesNotExist:
        raise HttpError(404, "Cliente não encontrado")
    except Administrador.DoesNotExist:
        raise HttpError(404, "Administrador não encontrado")
    except Gerador.DoesNotExist:
        raise HttpError(404, "Gerador não encontrado")
    except Exception as e:
        raise HttpError(400, f"Erro ao criar Usina: {e}")

@router.patch("/{id}", auth=JWTAuth(), tags=["Usinas"], response=UsinasSchemaResponse)
@user_roles_required('AD')
def editar_usinas(request, id: int, payload: UsinasUpdateSchema):
    # Otimizar consulta inicial
    usina = get_object_or_404(
        Usinas.objects.select_related('organizacao', 'cliente', 'distribuidora'),
        id=id
    )

    # Verifica se a usina pertence ao usuário
    administrador = get_object_or_404(Administrador, user_id=request.auth.id)
    organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)

    if usina.organizacao != organizacao:
        return HttpResponseForbidden("Você não tem permissão para editar esta usina")
    
    if payload.uc:
        if Usinas.objects.filter(uc=payload.uc).exclude(id=id).exists():
            raise HttpError(400, 'Esta UC já está registrada')
    
    try:
        with transaction.atomic():
            # Otimizar consultas usando select_related
            cli_distribuidora = get_object_or_404(
                Cliente_Distribuidora.objects.select_related('distribuidora__distribuidora'),
                id=payload.distribuidora_id
            )
            cliente = get_object_or_404(Cliente.objects.select_related('user'), user_id=payload.cliente_id)
            gerador = None
            if payload.gerador_id:
                gerador = get_object_or_404(Gerador.objects.select_related('user'), user_id=payload.gerador_id)
 
            # Campos opcionais - só atualiza se fornecido
            if payload.uc is not None:
                usina.uc = payload.uc
            if payload.nome is not None:
                usina.nome = payload.nome
            if payload.potencia is not None:
                usina.potencia = str(float(payload.potencia) / 100) if payload.potencia else "0"
            if payload.geracao_media is not None:
                usina.geracao_media = float(payload.geracao_media) / 100 if payload.geracao_media else 0
            if payload.fonte is not None:
                usina.fonte = payload.fonte
            if payload.data_contrato is not None:
                usina.data_contrato = payload.data_contrato
            if payload.vencimento_contrato is not None:
                usina.vencimento_contrato = payload.vencimento_contrato
            if payload.imposto is not None:
                usina.imposto = payload.imposto
            if payload.desconto_gestao is not None:
                usina.desconto_gestao = payload.desconto_gestao
            if payload.ponta is not None:
                usina.ponta = payload.ponta
            if payload.status is not None:
                usina.status = payload.status
            if payload.consumidores_exclusivos is not None:
                usina.consumidores_exclusivos = payload.consumidores_exclusivos
            if payload.distribuidora_id is not None:
                usina.distribuidora = cli_distribuidora.distribuidora.distribuidora
            if payload.cliente_id is not None:
                usina.cliente = cliente
            if payload.gerador_id is not None:
                usina.gerador = gerador

            usina.save()

            # Limpar cache relacionado
            cache_patterns = [
                f"usinas_ids_{cliente.user_id}_{usina.distribuidora_id}",
                f"usina_imposto_{usina.id}",
                f"usina_desconto_{usina.uc}"
            ]
            for pattern in cache_patterns:
                cache.delete(pattern)

            response = {                                                
                "msg": "Usina editada com sucesso", 
                "id": usina.id,
                "uc": usina.uc,
                "nome": usina.nome,
                "potencia": str(int(float(usina.potencia) * 100)) if usina.potencia and float(usina.potencia) > 0 else "0",
                "geracao_media": str(int(usina.geracao_media * 100)) if usina.geracao_media and usina.geracao_media > 0 else "0",
                "fonte": usina.fonte,
                "data_contrato": usina.data_contrato,
                "vencimento_contrato": usina.vencimento_contrato,
                "imposto": usina.imposto,
                "desconto_gestao": usina.desconto_gestao,
                "ponta": usina.ponta,
                "status": usina.status,
                "consumidores_exclusivos": usina.consumidores_exclusivos,
                "distribuidora_id": usina.distribuidora_id,
                "organizacao_id": usina.organizacao_id,
                "cliente_id": usina.cliente_id,
                "gerador_id": usina.gerador_id,
                "created_at": usina.created_at.strftime('%Y-%m-%d %H:%M:%S') if usina.created_at else None,
                "updated_at": usina.updated_at.strftime('%Y-%m-%d %H:%M:%S') if usina.updated_at else None
            }
            return response

    except Distribuidora.DoesNotExist:
        raise HttpError(404, "Distribuidora não encontrada")
    except Cliente.DoesNotExist:
        raise HttpError(404, "Cliente não encontrado")
    except Administrador.DoesNotExist:  
        raise HttpError(404, "Administrador não encontrado")
    except Exception as e:
        raise HttpError(400, f"Erro ao editar a usina: {e}")
    
@router.delete("/{id}", auth=JWTAuth(), tags=["Usinas"])
@user_roles_required('AD')
def excluir_usinas(request, id: int):
    # Otimizar consulta inicial
    usina = get_object_or_404(
        Usinas.objects.select_related('organizacao').only(
            'id', 'organizacao_id', 'uc', 'cliente_id', 'distribuidora_id'
        ), 
        id=id
    )
    
    # Verifica se a usina pertence ao usuário
    administrador = get_object_or_404(Administrador, user_id=request.auth.id)
    organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
    if usina.organizacao != organizacao:
        return HttpResponseForbidden("Você não tem permissão para excluir esta usina")
    
    # Verificar dependências
    if Fatura.objects.filter(uc=usina.uc).exists():
        raise HttpError(403, 'Permissão negada, Você não pode excluir esta Usina pois alguns relatórios dependem dela')
    
    try:
        with transaction.atomic():
            # Limpar cache antes de excluir
            cache_patterns = [
                f"usinas_ids_{usina.cliente_id}_{usina.distribuidora_id}",
                f"usina_imposto_{usina.id}",
                f"usina_desconto_{usina.uc}"
            ]
            for pattern in cache_patterns:
                cache.delete(pattern)
                
            usina.delete()

        return {"message": "Usina excluída com sucesso"}
        
    except Exception as e:
        raise HttpError(400, f"Erro ao excluir usina: {e}")

@router.get("/{id}", auth=JWTAuth(), response=UsinaDetailSchemaResponse, tags=["Usinas"])
@user_roles_required('GE', 'AD', 'CL')
def detail_usina(request, id: int):
    try:
        # Query base otimizada
        base_query = Usinas.objects.select_related(
            'cliente__user',
            'gerador__user', 
            'distribuidora',
            'organizacao'
        )
        
        # Verificar permissão baseada no tipo de usuário
        if request.auth.tipos == 'GE':
            usina = get_object_or_404(base_query, id=id, gerador_id=request.auth.id)
        elif request.auth.tipos == 'AD':
            administrador = get_object_or_404(Administrador, user_id=request.auth.id)
            organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
            usina = get_object_or_404(base_query, id=id, organizacao=organizacao)
        elif request.auth.tipos == 'CL':
            usina = get_object_or_404(base_query, id=id, cliente_id=request.auth.id)
        else:
            raise HttpError(403, "Usuário sem permissão para visualizar esta usina")
        
        # Preparar dados do cliente
        cliente_dict = {"id": usina.cliente.user_id, "nome": usina.cliente.user.first_name}
        
        # Preparar dados da distribuidora
        # Buscar o ID correto da relação Cliente_Distribuidora
        try:
            cliente_distribuidora = Cliente_Distribuidora.objects.select_related(
                'distribuidora__distribuidora'
            ).get(
                cliente=usina.cliente,
                distribuidora__distribuidora=usina.distribuidora
            )
            distribuidora_dict = {"id": cliente_distribuidora.id, "nome": usina.distribuidora.nome}
        except Cliente_Distribuidora.DoesNotExist:
            distribuidora_dict = {"id": usina.distribuidora_id, "nome": usina.distribuidora.nome}
        
        # Preparar dados do gerador (quando existir)
        gerador_dict = None
        if usina.gerador:
            gerador_dict = {"id": usina.gerador.user_id, "nome": usina.gerador.user.first_name}
        
        # Montar resposta convertendo explicitamente geracao_media para string
        response = {
            "id": usina.id,
            "nome": usina.nome,
            "uc": usina.uc,
            "cliente": cliente_dict,
            "gerador": gerador_dict,
            "distribuidora": distribuidora_dict,
            "potencia": str(int(float(usina.potencia) * 100)) if usina.potencia and float(usina.potencia) > 0 else "0",
            "geracao_media": str(int(usina.geracao_media * 100)) if usina.geracao_media is not None and usina.geracao_media > 0 else "0",
            "data_contrato": usina.data_contrato.strftime('%Y-%m-%d'),
            "vencimento_contrato": usina.vencimento_contrato.strftime('%Y-%m-%d'),
            "fonte": usina.fonte,
            "desconto_gestao": str(usina.desconto_gestao),
            "imposto": str(usina.imposto),
            "ponta": usina.ponta,
            "consumidores_exclusivos": usina.consumidores_exclusivos,
            "status": usina.status,
            "created_at": usina.created_at.strftime('%Y-%m-%d %H:%M:%S') if usina.created_at else None,
            "updated_at": usina.updated_at.strftime('%Y-%m-%d %H:%M:%S') if usina.updated_at else None
        }
        
        return response
        
    except Usinas.DoesNotExist:
        raise HttpError(404, "Usina não encontrada")
    except Exception as e:
        raise HttpError(500, f"Erro ao buscar detalhes da usina: {str(e)}")
