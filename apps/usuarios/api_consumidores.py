import logging
from datetime import datetime, timedelta
from typing import Dict, Any, Optional, List
from decimal import Decimal

from django.db import transaction
from django.db.models import Sum, Q, Count
from django.http import HttpRequest, HttpResponse, FileResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.core.paginator import Paginator
from django.conf import settings
import os
import csv
import io

from ninja import Router
from ninja.errors import HttpError

from .models import UnidadeConsumidora, Users
from .schema import (
    JWTAuth,
    ConsumidorDashboardResponse,
    ConsumidorConsumoResponse,
    ConsumidorFaturaResponse,
    ConsumidorPagamentoResponse,
    ConsumidorPerfilResponse,
    ConsumidorPerfilUpdateSchema,
    ConsumidorPerfilUpdateResponse,
    ConsumidorSetupVerificacaoResponse,
    ConsumidorSetupCrawlerSchema,
    ConsumidorSetupCrawlerResponse
)
from .api import user_roles_required
from .services_consumidores import (
    ConsumidorDashboardService,
    ConsumidorConsumoService,
    ConsumidorFaturaService,
    ConsumidorPerfilService
)

from faturas.models import Fatura, EnergiaCompensada, Leitura
from distribuidoras.models import Distribuidora

logger = logging.getLogger(__name__)

router = Router()

# =============================================================================
# ENDPOINTS PARA ÁREA DOS CONSUMIDORES
# =============================================================================

@router.get("/dashboard/", response=ConsumidorDashboardResponse, auth=JWTAuth(), tags=["Área do Consumidor"])
@user_roles_required('CO')
def dashboard_consumidor(request: HttpRequest) -> Dict[str, Any]:
    """
    Retorna o dashboard principal do consumidor com resumo de consumo,
    faturas pendentes e informações relevantes, incluindo valores com desconto.
    """
    try:
        # Obter unidade consumidora do usuário logado
        unidade = get_object_or_404(UnidadeConsumidora, user=request.auth)
        
        # Usar serviço para obter dados do dashboard
        dashboard_service = ConsumidorDashboardService(unidade)
        return dashboard_service.obter_resumo_dashboard()
    
    except Exception as e:
        logger.error(f"Erro ao obter dashboard do consumidor: {str(e)}")
        raise HttpError(500, f"Erro interno do servidor: {str(e)}")


@router.get("/consumo/", response=ConsumidorConsumoResponse, auth=JWTAuth(), tags=["Área do Consumidor"])
@user_roles_required('CO')
def consumo_consumidor(
    request: HttpRequest,
    data_inicio: Optional[str] = None,
    data_fim: Optional[str] = None,
    tipo_grafico: str = "mensal",
    incluir_previsao: bool = False
) -> Dict[str, Any]:
    """
    Retorna dados detalhados do consumo do consumidor.
    """
    try:
        logger.info(f"consumo_consumidor: Iniciando para usuário {request.auth.username}")
        logger.info(f"consumo_consumidor: Parâmetros - data_inicio: {data_inicio}, data_fim: {data_fim}, tipo_grafico: {tipo_grafico}")
        
        unidade = get_object_or_404(UnidadeConsumidora, user=request.auth)
        logger.info(f"consumo_consumidor: Unidade encontrada - UC: {unidade.user.username}")
        
        # Usar serviço para obter dados de consumo
        consumo_service = ConsumidorConsumoService(unidade)
        resultado = consumo_service.obter_dados_consumo(data_inicio, data_fim, tipo_grafico)
        
        logger.info(f"consumo_consumidor: Dados obtidos com sucesso")
        return resultado
    
    except Exception as e:
        logger.error(f"Erro ao obter consumo do consumidor: {str(e)}")
        logger.error(f"Detalhes do erro: {type(e).__name__}: {str(e)}")
        raise HttpError(500, f"Erro interno do servidor: {str(e)}")


@router.get("/faturas/", response=ConsumidorFaturaResponse, auth=JWTAuth(), tags=["Área do Consumidor"])
@user_roles_required('CO')
def faturas_consumidor(
    request: HttpRequest,
    page: int = 1,
    page_size: int = 10,
    data_inicio: Optional[str] = None,
    data_fim: Optional[str] = None,
    status: Optional[str] = None
) -> Dict[str, Any]:
    """
    Retorna as faturas do consumidor com filtros e paginação.
    """
    try:
        unidade = get_object_or_404(UnidadeConsumidora, user=request.auth)
        
        # Usar serviço para obter faturas
        fatura_service = ConsumidorFaturaService(unidade)
        return fatura_service.obter_faturas(page, page_size, data_inicio, data_fim, status)
    
    except Exception as e:
        logger.error(f"Erro ao obter faturas do consumidor: {str(e)}")
        raise HttpError(500, f"Erro interno do servidor: {str(e)}")


@router.get("/pagamentos/", response=ConsumidorPagamentoResponse, auth=JWTAuth(), tags=["Área do Consumidor"])
@user_roles_required('CO')
def pagamentos_consumidor(
    request: HttpRequest,
    page: int = 1,
    page_size: int = 10,
    data_inicio: Optional[str] = None,
    data_fim: Optional[str] = None
) -> Dict[str, Any]:
    """
    Retorna histórico de pagamentos do consumidor.
    """
    try:
        unidade = get_object_or_404(UnidadeConsumidora, user=request.auth)
        
        # Por enquanto, vamos simular dados de pagamentos
        # Futuramente, isso deve ser integrado com um sistema de pagamentos
        
        # Obter faturas pagas (simulação)
        filtros = {'unidade_consumidora': unidade, 'tipo_fatura': Fatura.TipoFatura.CONSUMO}
        
        if data_inicio:
            filtros['referencia__gte'] = datetime.strptime(data_inicio, '%Y-%m-%d').date()
        if data_fim:
            filtros['referencia__lte'] = datetime.strptime(data_fim, '%Y-%m-%d').date()
        
        faturas = Fatura.objects.filter(**filtros).order_by('-referencia')
        
        # Simular pagamentos (faturas com vencimento passado = pagas)
        hoje = timezone.now().date()
        faturas_pagas = faturas.filter(vencimento__lt=hoje)
        
        pagamentos = []
        for fatura in faturas_pagas:
            pagamentos.append({
                "id": fatura.id,
                "referencia": fatura.referencia.strftime('%m/%Y'),
                "valor_pago": float(fatura.valor_total),
                "data_pagamento": fatura.vencimento.strftime('%d/%m/%Y') if fatura.vencimento else None,
                "forma_pagamento": "Débito Automático",  # Simulação
                "status": "Pago",
                "numero_nota": fatura.numero_nota
            })
        
        # Paginação
        paginator = Paginator(pagamentos, page_size)
        pagamentos_page = paginator.get_page(page)
        
        # Estatísticas
        total_pagamentos = len(pagamentos)
        valor_total_pago = sum(p['valor_pago'] for p in pagamentos)
        
        # Formas de pagamento disponíveis
        formas_pagamento = [
            {"id": 1, "nome": "Débito Automático", "disponivel": True},
            {"id": 2, "nome": "Boleto Bancário", "disponivel": True},
            {"id": 3, "nome": "PIX", "disponivel": True},
            {"id": 4, "nome": "Cartão de Crédito", "disponivel": False}
        ]
        
        return {
            "pagamentos": list(pagamentos_page),
            "total_pagamentos": total_pagamentos,
            "valor_total_pago": valor_total_pago,
            "formas_pagamento": formas_pagamento,
            "historico_pagamentos": pagamentos[:6]  # Últimos 6 pagamentos
        }
    
    except Exception as e:
        logger.error(f"Erro ao obter pagamentos do consumidor: {str(e)}")
        raise HttpError(500, f"Erro interno do servidor: {str(e)}")


@router.get("/perfil/", response=ConsumidorPerfilResponse, auth=JWTAuth(), tags=["Área do Consumidor"])
@user_roles_required('CO')
def perfil_consumidor(request: HttpRequest) -> Dict[str, Any]:
    """
    Retorna dados do perfil do consumidor.
    """
    try:
        unidade = get_object_or_404(UnidadeConsumidora, user=request.auth)
        
        # Usar serviço para obter dados do perfil
        perfil_service = ConsumidorPerfilService(unidade)
        return perfil_service.obter_dados_perfil()
    
    except Exception as e:
        logger.error(f"Erro ao obter perfil do consumidor: {str(e)}")
        raise HttpError(500, f"Erro interno do servidor: {str(e)}")


@router.patch("/perfil/", response=ConsumidorPerfilUpdateResponse, auth=JWTAuth(), tags=["Área do Consumidor"])
@user_roles_required('CO')
def atualizar_perfil_consumidor(
    request: HttpRequest, 
    payload: ConsumidorPerfilUpdateSchema
) -> Dict[str, Any]:
    """
    Atualiza dados do perfil do consumidor.
    """
    try:
        unidade = get_object_or_404(UnidadeConsumidora, user=request.auth)
        
        # Validações
        if payload.email and payload.email != unidade.user.email:
            if Users.objects.filter(email=payload.email).exclude(id=unidade.user.id).exists():
                raise HttpError(400, "Este email já está sendo usado por outro usuário")
        
        # Atualizar dados do usuário
        user_data = {}
        if payload.first_name:
            user_data['first_name'] = payload.first_name
        if payload.last_name:
            user_data['last_name'] = payload.last_name
        if payload.email:
            user_data['email'] = payload.email
        if payload.telefone:
            user_data['telefone'] = payload.telefone
        if payload.endereco:
            user_data['endereco'] = payload.endereco
        
        # Atualizar dados da unidade consumidora
        unidade_data = {}
        if payload.cpf:
            unidade_data['cpf'] = payload.cpf
        if payload.cnpj:
            unidade_data['cnpj'] = payload.cnpj
        if payload.pix:
            unidade_data['pix'] = payload.pix
        if payload.conta_bancaria:
            unidade_data['conta_bancaria'] = payload.conta_bancaria
        
        # Aplicar atualizações
        dados_atualizados = {}
        
        with transaction.atomic():
            if user_data:
                for campo, valor in user_data.items():
                    setattr(unidade.user, campo, valor)
                    dados_atualizados[campo] = valor
                unidade.user.save()
            
            if unidade_data:
                for campo, valor in unidade_data.items():
                    setattr(unidade, campo, valor)
                    dados_atualizados[campo] = valor
                unidade.save()
        
        return {
            "sucesso": True,
            "mensagem": "Perfil atualizado com sucesso!",
            "dados_atualizados": dados_atualizados
        }
    
    except Exception as e:
        logger.error(f"Erro ao atualizar perfil do consumidor: {str(e)}")
        return {
            "sucesso": False,
            "mensagem": f"Erro ao atualizar perfil: {str(e)}",
            "dados_atualizados": {}
        }


@router.get("/setup/verificacao/", response=ConsumidorSetupVerificacaoResponse, auth=JWTAuth(), tags=["Área do Consumidor"])
@user_roles_required('CO')
def verificar_setup_consumidor(request: HttpRequest) -> Dict[str, Any]:
    """
    Verifica se o setup inicial do consumidor está completo.
    """
    try:
        unidade = get_object_or_404(UnidadeConsumidora, user=request.auth)
        
        # Verificar se os dados de crawler foram configurados
        # Garantir que todos os valores sejam booleanos
        crawler_configurado = bool(unidade.crawler_configurado)
        tem_login = bool(unidade.login_crawler and unidade.login_crawler.strip())
        tem_senha = bool(unidade.senha_crawler and unidade.senha_crawler.strip())
        
        setup_completo = crawler_configurado and tem_login and tem_senha
        
        dados_necessarios = {
            "crawler_configurado": crawler_configurado,
            "tem_login": tem_login,
            "tem_senha": tem_senha,
            "distribuidora": unidade.distribuidora.nome if unidade.distribuidora else "N/A"
        }
        
        return {
            "setup_completo": bool(setup_completo),
            "dados_necessarios": dados_necessarios
        }
    
    except Exception as e:
        logger.error(f"Erro ao verificar setup do consumidor: {str(e)}")
        raise HttpError(500, f"Erro interno do servidor: {str(e)}")


@router.post("/setup/crawler/", response=ConsumidorSetupCrawlerResponse, auth=JWTAuth(), tags=["Área do Consumidor"])
@user_roles_required('CO')
def configurar_crawler_consumidor(
    request: HttpRequest, 
    payload: ConsumidorSetupCrawlerSchema
) -> Dict[str, Any]:
    """
    Configura os dados de crawler do consumidor no primeiro acesso.
    """
    try:
        unidade = get_object_or_404(UnidadeConsumidora, user=request.auth)
        
        # Validar se já foi configurado
        if unidade.crawler_configurado:
            return {
                "sucesso": False,
                "mensagem": "Os dados de crawler já foram configurados anteriormente.",
                "setup_completo": True
            }
        
        # Validar dados obrigatórios
        if not payload.login_crawler or not payload.senha_crawler:
            return {
                "sucesso": False,
                "mensagem": "Login e senha são obrigatórios para configurar o acesso à distribuidora.",
                "setup_completo": False
            }
        
        # Atualizar dados de crawler
        with transaction.atomic():
            unidade.login_crawler = payload.login_crawler
            unidade.senha_crawler = payload.senha_crawler
            unidade.crawler_configurado = True
            unidade.save()
        
        logger.info(f"Dados de crawler configurados para consumidor {unidade.user.username}")
        
        return {
            "sucesso": True,
            "mensagem": "Dados de acesso à distribuidora configurados com sucesso!",
            "setup_completo": True
        }
    
    except Exception as e:
        logger.error(f"Erro ao configurar crawler do consumidor: {str(e)}")
        return {
            "sucesso": False,
            "mensagem": f"Erro ao configurar dados de acesso: {str(e)}",
            "setup_completo": False
        }


# =============================================================================
# ENDPOINTS DE DOWNLOAD E EXPORTAÇÃO
# =============================================================================

@router.get("/faturas/{fatura_id}/download/", auth=JWTAuth(), tags=["Área do Consumidor"])
@user_roles_required('CO')
def download_fatura(request: HttpRequest, fatura_id: int):
    """
    Download do PDF da fatura.
    """
    try:
        unidade = get_object_or_404(UnidadeConsumidora, user=request.auth)
        
        # Verificar se a fatura pertence ao consumidor
        fatura = get_object_or_404(
            Fatura, 
            id=fatura_id, 
            unidade_consumidora=unidade,
            tipo_fatura=Fatura.TipoFatura.CONSUMO
        )
        
        # Verificar se existe arquivo PDF
        if fatura.arquivo_pdf and os.path.exists(fatura.arquivo_pdf.path):
            response = FileResponse(
                open(fatura.arquivo_pdf.path, 'rb'),
                content_type='application/pdf'
            )
            response['Content-Disposition'] = f'attachment; filename="fatura_{fatura.referencia.strftime("%m_%Y")}.pdf"'
            return response
        else:
            # Se não há arquivo PDF, retornar erro
            raise HttpError(404, "Arquivo PDF da fatura não encontrado")
    
    except Exception as e:
        logger.error(f"Erro ao baixar fatura {fatura_id}: {str(e)}")
        raise HttpError(500, f"Erro interno do servidor: {str(e)}")


@router.get("/pagamentos/{pagamento_id}/comprovante/", auth=JWTAuth(), tags=["Área do Consumidor"])
@user_roles_required('CO')
def download_comprovante_pagamento(request: HttpRequest, pagamento_id: int):
    """
    Download do comprovante de pagamento.
    """
    try:
        unidade = get_object_or_404(UnidadeConsumidora, user=request.auth)
        
        # Verificar se o pagamento pertence ao consumidor
        # Por enquanto, vamos simular um comprovante
        # Futuramente, isso deve buscar no sistema de pagamentos real
        
        fatura = get_object_or_404(
            Fatura, 
            id=pagamento_id, 
            unidade_consumidora=unidade,
            tipo_fatura=Fatura.TipoFatura.CONSUMO
        )
        
        # Gerar comprovante em PDF (simulação)
        # TODO: Implementar geração real de comprovante
        
        # Por enquanto, retornar um comprovante textual
        output = io.StringIO()
        output.write("=== COMPROVANTE DE PAGAMENTO ===\n\n")
        output.write(f"Unidade Consumidora: {unidade.user.username}\n")
        output.write(f"Consumidor: {unidade.user.first_name}\n")
        output.write(f"Referência: {fatura.referencia.strftime('%m/%Y')}\n")
        output.write(f"Valor Pago: R$ {float(fatura.valor_total):,.2f}\n")
        output.write(f"Data de Pagamento: {fatura.vencimento.strftime('%d/%m/%Y')}\n")
        output.write(f"Forma de Pagamento: Débito Automático\n")
        output.write(f"Status: Pago\n\n")
        output.write("Este comprovante é válido para fins de comprovação de pagamento.\n")
        
        content = output.getvalue()
        output.close()
        
        response = HttpResponse(content, content_type='text/plain')
        response['Content-Disposition'] = f'attachment; filename="comprovante_{fatura.referencia.strftime("%m_%Y")}.txt"'
        
        return response
    
    except Exception as e:
        logger.error(f"Erro ao baixar comprovante {pagamento_id}: {str(e)}")
        raise HttpError(500, f"Erro interno do servidor: {str(e)}")


@router.get("/export/{tipo}/", auth=JWTAuth(), tags=["Área do Consumidor"])
@user_roles_required('CO')
def exportar_dados_consumidor(
    request: HttpRequest, 
    tipo: str,
    data_inicio: Optional[str] = None,
    data_fim: Optional[str] = None,
    formato: str = "csv"
):
    """
    Exporta dados do consumidor em CSV ou Excel.
    Tipos disponíveis: consumo, faturas, pagamentos
    """
    try:
        unidade = get_object_or_404(UnidadeConsumidora, user=request.auth)
        
        # Validar tipo
        tipos_validos = ['consumo', 'faturas', 'pagamentos']
        if tipo not in tipos_validos:
            raise HttpError(400, f"Tipo inválido. Use: {', '.join(tipos_validos)}")
        
        # Preparar filtros de data
        filtros = {'unidade_consumidora': unidade}
        if data_inicio:
            filtros['referencia__gte'] = datetime.strptime(data_inicio, '%Y-%m-%d').date()
        if data_fim:
            filtros['referencia__lte'] = datetime.strptime(data_fim, '%Y-%m-%d').date()
        
        # Gerar dados baseado no tipo
        if tipo == 'consumo':
            return _exportar_consumo(unidade, filtros, formato)
        elif tipo == 'faturas':
            return _exportar_faturas(unidade, filtros, formato)
        elif tipo == 'pagamentos':
            return _exportar_pagamentos(unidade, filtros, formato)
    
    except Exception as e:
        logger.error(f"Erro ao exportar dados ({tipo}): {str(e)}")
        raise HttpError(500, f"Erro interno do servidor: {str(e)}")


def _exportar_consumo(unidade, filtros, formato):
    """Exporta dados de consumo"""
    faturas = Fatura.objects.filter(
        **filtros,
        tipo_fatura=Fatura.TipoFatura.CONSUMO
    ).order_by('-referencia')
    
    output = io.StringIO()
    writer = csv.writer(output)
    
    # Cabeçalhos
    writer.writerow([
        'Referência',
        'Consumo (kWh)',
        'Valor Total (R$)',
        'Dias Faturados',
        'Vencimento'
    ])
    
    # Dados
    for fatura in faturas:
        leitura = fatura.leituras.first()
        consumo_total = 0
        if leitura:
            consumo_total = float(leitura.consumo_fora_ponta_kwh + leitura.consumo_ponta_kwh)
        
        writer.writerow([
            fatura.referencia.strftime('%m/%Y'),
            f"{consumo_total:.2f}",
            f"{float(fatura.valor_total):.2f}",
            fatura.dias_faturados or 30,
            fatura.vencimento.strftime('%d/%m/%Y') if fatura.vencimento else 'N/A'
        ])
    
    content = output.getvalue()
    output.close()
    
    response = HttpResponse(content, content_type='text/csv')
    response['Content-Disposition'] = f'attachment; filename="consumo_{timezone.now().strftime("%Y%m%d")}.csv"'
    
    return response


def _exportar_faturas(unidade, filtros, formato):
    """Exporta dados de faturas"""
    faturas = Fatura.objects.filter(
        **filtros,
        tipo_fatura=Fatura.TipoFatura.CONSUMO
    ).order_by('-referencia')
    
    output = io.StringIO()
    writer = csv.writer(output)
    
    # Cabeçalhos
    writer.writerow([
        'Referência',
        'Número da Nota',
        'Valor Total (R$)',
        'Vencimento',
        'Status',
        'Dias Faturados'
    ])
    
    # Dados
    hoje = timezone.now().date()
    for fatura in faturas:
        # Determinar status da fatura
        if fatura.vencimento and fatura.vencimento < hoje:
            status = 'Vencida'
        else:
            status = 'Pendente'
        
        writer.writerow([
            fatura.referencia.strftime('%m/%Y'),
            fatura.numero_nota or 'N/A',
            f"{float(fatura.valor_total):.2f}",
            fatura.vencimento.strftime('%d/%m/%Y') if fatura.vencimento else 'N/A',
            status,
            fatura.dias_faturados or 30
        ])
    
    content = output.getvalue()
    output.close()
    
    response = HttpResponse(content, content_type='text/csv')
    response['Content-Disposition'] = f'attachment; filename="faturas_{timezone.now().strftime("%Y%m%d")}.csv"'
    
    return response


def _exportar_pagamentos(unidade, filtros, formato):
    """Exporta dados de pagamentos"""
    # Simular pagamentos baseado em faturas pagas
    faturas = Fatura.objects.filter(
        **filtros,
        tipo_fatura=Fatura.TipoFatura.CONSUMO
    ).order_by('-referencia')
    
    hoje = timezone.now().date()
    faturas_pagas = faturas.filter(vencimento__lt=hoje)
    
    output = io.StringIO()
    writer = csv.writer(output)
    
    # Cabeçalhos
    writer.writerow([
        'Referência',
        'Valor Pago (R$)',
        'Data Pagamento',
        'Forma Pagamento',
        'Status',
        'Número da Nota'
    ])
    
    # Dados
    for fatura in faturas_pagas:
        writer.writerow([
            fatura.referencia.strftime('%m/%Y'),
            f"{float(fatura.valor_total):.2f}",
            fatura.vencimento.strftime('%d/%m/%Y') if fatura.vencimento else 'N/A',
            'Débito Automático',
            'Pago',
            fatura.numero_nota or 'N/A'
        ])
    
    content = output.getvalue()
    output.close()
    
    response = HttpResponse(content, content_type='text/csv')
    response['Content-Disposition'] = f'attachment; filename="pagamentos_{timezone.now().strftime("%Y%m%d")}.csv"'
    
    return response 