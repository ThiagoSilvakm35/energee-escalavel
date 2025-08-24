from typing import Dict, Any, List, Optional
from django.db.models import Q
from ninja import Router
from ninja.errors import HttpError
from django.http import HttpRequest
from django.core.paginator import Paginator

from .models import (
    ValidacaoCreditoFaturaCopel, 
    ValidacaoCreditoAzulCopel,
    EnergiaCompensada,
    RelatorioAzul,
    Fatura
)
from usuarios.models import Cliente, UnidadeConsumidora
from distribuidoras.models import Distribuidora
from usuarios.api import JWTAuth, user_roles_required

router = Router()

from .schemas import (
    StatusLiberarAcessoSchema,
    ListarValidacaoCreditosResponse,
    ResumoValidacaoCreditosResponse
)
from django.http import JsonResponse

@router.post("/validacao-creditos/", auth=JWTAuth(), tags=["Validação de Créditos"], response=ListarValidacaoCreditosResponse)
@user_roles_required('AD', 'CL')
def listar_validacao_creditos(
    request: HttpRequest,
    payload: StatusLiberarAcessoSchema,
    tipo_validacao: Optional[str] = None  # 'fatura' ou 'azul'
) -> ListarValidacaoCreditosResponse:
    """
    Lista os créditos não validados das faturas e do relatório azul.
    
    Args:
        request: Objeto da requisição
        payload: Dados contendo cliente, distribuidora e referência
        tipo_validacao: Tipo de validação ('fatura' ou 'azul')
    
    Returns:
        Dict contendo todos os créditos não validados
    """
    try:
        # Construir filtros base a partir do payload
        filtros = {}
        if payload.cliente:
            filtros['cliente_id'] = payload.cliente
        if payload.distribuidora:
            filtros['distribuidora_id'] = payload.distribuidora
        
        # Filtro de data de referência
        if payload.referencia:
            filtros['referencia'] = payload.referencia
        
        resultado = {
            'creditos_fatura': [],
            'creditos_azul': [],
            'total_creditos_fatura': 0,
            'total_creditos_azul': 0,
            'paginacao': {
                'pagina_atual': 1,
                'tamanho_pagina': 0,
                'total_paginas': 1
            }
        }
        
        # Buscar créditos de faturas não validados
        if not tipo_validacao or tipo_validacao == 'fatura':
            creditos_fatura = ValidacaoCreditoFaturaCopel.objects.filter(
                **filtros
            ).select_related(
                'cliente',
                'distribuidora',
                'credito__fatura__unidade_consumidora'
            ).order_by('-referencia', '-id')
            
            resultado['creditos_fatura'] = []
            for item in creditos_fatura:
                credito_data = {
                    'id': item.id,
                    'cliente': {
                        'id': item.cliente.user.id,
                        'nome': item.cliente.user.username,
                        'email': item.cliente.user.email
                    },
                    'distribuidora': {
                        'id': item.distribuidora.id,
                        'nome': item.distribuidora.nome
                    },
                    'referencia': item.referencia.strftime('%Y-%m-%d') if item.referencia else None,
                    'credito_id': item.credito.id if item.credito else None,
                    'uc': item.credito.fatura.uc if item.credito and item.credito.fatura else None,
                    'tipo_compensacao': item.credito.tipo_compensacao if item.credito else None,
                    'quantidade_kwh': float(item.credito.quantidade_kwh) if item.credito else None,
                    'tarifa_unitaria': float(item.credito.tarifa_unitaria) if item.credito else None,
                    'valor_total': float(item.credito.valor_total) if item.credito else None,
                    'fatura': {
                        'id': item.credito.fatura.id if item.credito and item.credito.fatura else None,
                        'uc': item.credito.fatura.unidade_consumidora.user.username if item.credito and item.credito.fatura else None,
                        'tipo_fatura': item.credito.fatura.tipo_fatura if item.credito and item.credito.fatura else None
                    } if item.credito and item.credito.fatura else None,
                    'unidade_consumidora': {
                        'id': item.credito.fatura.unidade_consumidora.user.id if item.credito and item.credito.fatura and item.credito.fatura.unidade_consumidora else None,
                        'nome': item.credito.fatura.unidade_consumidora.user.username if item.credito and item.credito.fatura and item.credito.fatura.unidade_consumidora else None
                    } if item.credito and item.credito.fatura and item.credito.fatura.unidade_consumidora else None
                }
                resultado['creditos_fatura'].append(credito_data)
            
            resultado['total_creditos_fatura'] = len(resultado['creditos_fatura'])
        
        # Buscar créditos do relatório azul não validados
        if not tipo_validacao or tipo_validacao == 'azul':
            creditos_azul = ValidacaoCreditoAzulCopel.objects.filter(
                **filtros
            ).select_related(
                'cliente',
                'distribuidora',
                'credito__unidade_consumidora',
                'credito__usina'
            ).order_by('-referencia', '-id')
            
            resultado['creditos_azul'] = []
            for item in creditos_azul:
                credito_data = {
                    'id': item.id,
                    'cliente': {
                        'id': item.cliente.user.id,
                        'nome': item.cliente.user.username,
                        'email': item.cliente.user.email
                    },
                    'distribuidora': {
                        'id': item.distribuidora.id,
                        'nome': item.distribuidora.nome
                    },
                    'referencia': item.referencia.strftime('%Y-%m-%d') if item.referencia else None,
                    'credito_id': item.credito.id if item.credito else None,
                    'uc': item.credito.unidade_consumidora.user.username if item.credito and item.credito.unidade_consumidora else None,
                    'saldo_anterior': float(item.credito.saldo_anterior) if item.credito else None,
                    'credito_recebido': float(item.credito.credito_recebido) if item.credito else None,
                    'energia_injetada_fora_ponta': float(item.credito.energia_injetada_fora_ponta) if item.credito else None,
                    'energia_injetada_ponta': float(item.credito.energia_injetada_ponta) if item.credito else None,
                    'consumo_fora_ponta': float(item.credito.consumo_fora_ponta) if item.credito else None,
                    'consumo_ponta': float(item.credito.consumo_ponta) if item.credito else None,
                    'credito_utilizado': float(item.credito.credito_utilizado) if item.credito else None,
                    'saldo_mes': float(item.credito.saldo_mes) if item.credito else None,
                    'saldo_transferido': float(item.credito.saldo_transferido) if item.credito else None,
                    'saldo_final': float(item.credito.saldo_final) if item.credito else None,
                    'unidade_consumidora': {
                        'id': item.credito.unidade_consumidora.user.id if item.credito and item.credito.unidade_consumidora else None,
                        'nome': item.credito.unidade_consumidora.user.username if item.credito and item.credito.unidade_consumidora else None
                    } if item.credito and item.credito.unidade_consumidora else None,
                    'usina': {
                        'id': item.credito.usina.id if item.credito and item.credito.usina else None,
                        'nome': item.credito.usina.nome if item.credito and item.credito.usina else None,
                        'uc': item.credito.usina.uc if item.credito and item.credito.usina else None
                    } if item.credito and item.credito.usina else None
                }
                resultado['creditos_azul'].append(credito_data)
            
            resultado['total_creditos_azul'] = len(resultado['creditos_azul'])
        
        # Atualizar paginação - como estamos retornando todos os dados, definir como página única
        total_items = resultado['total_creditos_fatura'] + resultado['total_creditos_azul']
        resultado['paginacao'] = {
            'pagina_atual': 1,
            'tamanho_pagina': total_items,
            'total_paginas': 1
        }
        
        return resultado
        
    except Exception as e:
        raise HttpError(500, f"Erro ao buscar créditos de validação: {str(e)}")

@router.post("/validacao-creditos/resumo/", auth=JWTAuth(), tags=["Validação de Créditos"], response=ResumoValidacaoCreditosResponse)
@user_roles_required('AD', 'CL')
def resumo_validacao_creditos(
    request: HttpRequest,
    payload: StatusLiberarAcessoSchema
) -> ResumoValidacaoCreditosResponse:
    """
    Retorna um resumo dos créditos não validados.
    
    Args:
        request: Objeto da requisição
        payload: Dados contendo cliente, distribuidora e referência
    
    Returns:
        Dict contendo o resumo dos créditos não validados
    """
    try:
        # Construir filtros base a partir do payload
        filtros = {}
        if payload.cliente:
            filtros['cliente_id'] = payload.cliente
        if payload.distribuidora:
            filtros['distribuidora_id'] = payload.distribuidora
        
        # Filtro de data de referência
        if payload.referencia:
            filtros['referencia'] = payload.referencia
        
        # Contar créditos de faturas
        total_creditos_fatura = ValidacaoCreditoFaturaCopel.objects.filter(**filtros).count()
        
        # Contar créditos do relatório azul
        total_creditos_azul = ValidacaoCreditoAzulCopel.objects.filter(**filtros).count()
        
        # Calcular valores totais
        creditos_fatura = ValidacaoCreditoFaturaCopel.objects.filter(**filtros).select_related('credito')
        valor_total_fatura = sum(
            float(item.credito.valor_total) if item.credito else 0 
            for item in creditos_fatura
        )
        
        creditos_azul = ValidacaoCreditoAzulCopel.objects.filter(**filtros).select_related('credito')
        valor_total_azul = sum(
            float(item.credito.credito_utilizado) if item.credito else 0 
            for item in creditos_azul
        )
        
        # Agrupar por cliente
        clientes_fatura = {}
        for item in creditos_fatura:
            cliente_nome = item.cliente.user.username
            if cliente_nome not in clientes_fatura:
                clientes_fatura[cliente_nome] = {
                    'total_creditos': 0,
                    'valor_total': 0.0
                }
            clientes_fatura[cliente_nome]['total_creditos'] += 1
            if item.credito:
                clientes_fatura[cliente_nome]['valor_total'] += float(item.credito.valor_total)
        
        clientes_azul = {}
        for item in creditos_azul:
            cliente_nome = item.cliente.user.username
            if cliente_nome not in clientes_azul:
                clientes_azul[cliente_nome] = {
                    'total_creditos': 0,
                    'valor_total': 0.0
                }
            clientes_azul[cliente_nome]['total_creditos'] += 1
            if item.credito:
                clientes_azul[cliente_nome]['valor_total'] += float(item.credito.credito_utilizado)
        
        return {
            'resumo_geral': {
                'total_creditos_fatura': total_creditos_fatura,
                'total_creditos_azul': total_creditos_azul,
                'total_geral': total_creditos_fatura + total_creditos_azul,
                'valor_total_fatura': round(valor_total_fatura, 2),
                'valor_total_azul': round(valor_total_azul, 2),
                'valor_total_geral': round(valor_total_fatura + valor_total_azul, 2)
            },
            'por_cliente_fatura': clientes_fatura,
            'por_cliente_azul': clientes_azul
        }
        
    except Exception as e:
        raise HttpError(500, f"Erro ao gerar resumo de validação: {str(e)}")
