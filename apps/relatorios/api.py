from datetime import datetime,date
from typing import List, Dict,Any, Optional, Union

from django.db import transaction
from django.http import JsonResponse,HttpRequest
from django.core.exceptions import ObjectDoesNotExist

from ninja import Router

from usuarios.models import Administrador,Cliente,Gerador,UnidadeConsumidora,Organizacao
from django.contrib.auth import get_user_model
from usuarios.schema import JWTAuth
from usuarios.api import user_roles_required
from django.shortcuts import get_object_or_404
from django.db.models import Q, Min
import os

from distribuidoras.models import Distribuidora,Cliente_Distribuidora,Organizacao_Distribuidora
from usinas.models import Usinas
from relatorios.models import (
    RelatorioMensal,
    ListaBeneficiarias,
    ConsumidoresListaBeneficiarias,
    UsinasListaBeneficiarias,
    ValidacaoDistribuicao,
    VerificacaoInconsistencias,
    ValoresTotais
)

from relatorios.schema import (
    ReferenciaClienteSchema,
    ReferenciaUsinaSchema,
    StatusLiberarAcessoSchema,
    RelatorioGeracaoSchema,
    RelatorioFinanceirochema,
    RelatorioCreditoSchema,
    RelatorioDowloadSchema,
    LiberarAcessoSchema,
    ConsumidoresListaBeneficiariasSchema,
    UsinasListaBeneficiariasSchema,
    ListaBeneficiariasSchema,
    EditarListaBeneficiariasSchema,
    ValidarDistribuicaoSchema,
    SalvarValidacaoSchema,
    ReferenciasSemValidacaoSchema,
    ReferenciasSemValidacaoMultiplasSchema,
    ValidacaoListaResponse,
    ReferenciasFaturasResponse,
    ListaBeneficiariasResponse,
    ListarValidacoesFiltroSchema,
    ConsumidorStatusSchema,
    ProblemaUnidadeSchema,
    ListaComProblemasResponse,
    ListasComProblemasResponse,
    HistoricoPagamentoUsinaResponse,
    ValidarMultiplasListasSchema,
    SalvarVerificacaoInconsistenciasSchema,
    ComparacaoListaBeneficiariasSchema,
    UsinaComparacaoSchema,
    UCComparacaoSchema,
    ResultadoComparacaoSchema,
    ComparacaoResponseSchema
)

from relatorios.services import Relatorios_Services,DistribuicaoService
from relatorios.armazenamento import ArmazenamentoService
from faturas.models import Fatura, EnergiaCompensada, RelatorioAzul, ConsumoFaturado,SaldoGeracao,BandeiraTarifaria,Tributo,Encargos
from ninja.errors import HttpError
from decimal import Decimal

from datetime import datetime
from decimal import Decimal
from io import BytesIO
from typing import List, Dict

import pandas as pd
from django.db import transaction
from django.db.models import Case, When, F, Value, Sum
from django.http import JsonResponse, HttpResponse
from django.shortcuts import get_object_or_404
from ninja import Router
from ninja.errors import HttpError
from django.core.paginator import Paginator
from django.core.paginator import EmptyPage

from ninja import Schema
from typing import List, Optional
from decimal import Decimal
from typing import Dict, List, Any, Optional, Union
from ninja import Schema, Field
import csv
from pathlib import Path
from django.shortcuts import render

class ConsumidorSchema(Schema):
    id: int
    uc: str
    nome: str
    consumo_medio: Decimal

class RelatorioAzulFiltrosSchema(Schema):
    """Schema para filtros do relatório azul"""
    nome: Optional[str] = None
    lista_beneficiaria: Optional[str] = None
    energia_injetada_fp_min: Optional[float] = None
    energia_injetada_fp_max: Optional[float] = None
    energia_injetada_p_min: Optional[float] = None
    energia_injetada_p_max: Optional[float] = None
    consumo_fp_min: Optional[float] = None
    consumo_fp_max: Optional[float] = None
    consumo_p_min: Optional[float] = None
    consumo_p_max: Optional[float] = None
    saldo_final_min: Optional[float] = None
    saldo_final_max: Optional[float] = None
    credito_utilizado_min: Optional[float] = None
    credito_utilizado_max: Optional[float] = None

class UsinaSchema(Schema):
    id: int
    uc: str
    nome: str
    geracao_media: Decimal

class DistribuicaoSchema(Schema):
    consumidores: List[ConsumidorSchema]
    usinas: List[UsinaSchema]
    cliente_id: int
    distribuidora_id: int

class ResultadoDistribuicaoSchema(Schema):
    uc: str
    nome: str
    fator_ajuste: Decimal
    energia_acumulada: Decimal
    fator_ajuste_acumulo: Decimal
    consumo_corrigido: Decimal
    consumo_medio: Decimal
    percentual_alocacao: Decimal

class DistribuicaoResponseSchema(Schema):
    geracao_total: Decimal
    soma_consumo_medio: Decimal
    soma_consumo_corrigido: Decimal
    resultado: List[ResultadoDistribuicaoSchema]
    avisos: List[str]

router = Router()

@router.post("/referencia_cliente", auth=JWTAuth(), tags=["Referências Clientes"])
@user_roles_required('AD', 'CL')
def referencia_cliente(request: HttpRequest, payload: ReferenciaClienteSchema) -> JsonResponse:
    """
    Obtém as referências disponíveis para um cliente e distribuidora específicos.

    Args:
        request (HttpRequest): Requisição autenticada pelo usuário.
        payload (ReferenciaClienteSchema): Dados contendo o ID do cliente e da distribuidora.

    Returns:
        JsonResponse: Lista de referências ordenadas ou erro se a distribuidora não for suportada.
    """
    try:

        cliente = Cliente.objects.get(user_id=payload.cliente)
        #distribuidora_admin = get_object_or_404(Organizacao_Distribuidora,id=payload.distribuidora)
        distribuidora = get_object_or_404(Cliente_Distribuidora,cliente=cliente, distribuidora=payload.distribuidora)
        referencias = Fatura.referencias_por_distribuidora(
            cliente_id=cliente.user_id, distribuidora_id=distribuidora.distribuidora.distribuidora.id
        )
        return JsonResponse({"referencias": referencias}, status=200)

    except ObjectDoesNotExist as e:
        return JsonResponse({"erro": f"Objeto não encontrado: {str(e)}"}, status=404)

    except Exception as e:
        return JsonResponse({"erro": f"Erro inesperado: {str(e)}"}, status=500)

@router.post("/referencia_usina", auth=JWTAuth(), tags=["Referências Geradores"])
@user_roles_required('GE', 'AD')
def referencia_usina(request: HttpRequest, payload: ReferenciaUsinaSchema) -> JsonResponse:
    """
    Obtém as referências disponíveis para uma usina específica.

    Args:
        request (HttpRequest): Requisição autenticada pelo usuário.
        payload (ReferenciaUsinaSchema): Dados contendo o ID da usina.

    Returns:
        JsonResponse: Lista de referências únicas em ordem decrescente ou erro.
    """
    try:
        usina = Usinas.objects.get(id=payload.usina)
        referencias = RelatorioMensal.get_referencias_unicas(usina.id)
        return JsonResponse({"referencias": list(referencias)}, status=200)

    except ObjectDoesNotExist:
        return JsonResponse({"erro": "Usina não encontrada."}, status=404)

    except Exception as e:
        return JsonResponse({"erro": f"Erro inesperado: {str(e)}"}, status=500)
    
@router.post("/gerar_relatorio", auth=JWTAuth(), tags=["Gerar Relatório"])
@user_roles_required('AD')
def gerar_relatorio(request, payload: StatusLiberarAcessoSchema) -> Dict[str, List[Dict]]:
    """
    Gera os valores do relatório mensal, mas não salva no banco.
    
    Args:
        request: Requisição HTTP autenticada.
        payload (StatusLiberarAcessoSchema): Dados do cliente e distribuidora.

    Returns:
        Dict[str, List[Dict]]: Lista de relatórios gerados para confirmação do usuário.
    """
    
    if request.auth.tipos != 'AD':
        return JsonResponse({"error": "Acesso negado"}, status=403)

    referencia = datetime.strptime(payload.referencia, "%Y-%m-%d")
    cliente = payload.cliente
    distribuidora = payload.distribuidora

    # Inicializa os serviços necessários
    service = Relatorios_Services(cliente, distribuidora)
    armazenamentos = ArmazenamentoService(cliente, distribuidora)
    # Gera os dados necessários para o relatório
    armazenamento_total, armazenamento_mensal = armazenamentos.calcular_armazenamentos() 


    if distribuidora == int(os.getenv('COPEL_ID')) or distribuidora == int(os.getenv('CELESC_ID')): 
        creditos_usinas = service._credito_por_usina_copel(referencia)
        valor_bruto_usinas = service._valor_bruto_usinas_copel(referencia)
    else:
        creditos_usinas = service._credito_por_usina(referencia, armazenamento_total)
        valor_bruto_usinas = service._valor_bruto_usinas(creditos_usinas, referencia)
   
    preco_bruto = service._calcular_preco_energia(creditos_usinas, valor_bruto_usinas)

    desconto_consumidor = service._calcular_descontos_consumidor(valor_bruto_usinas) 
    preco_consumidor = service._calcular_preco_energia(creditos_usinas, desconto_consumidor)


    desconto_gestao = service._calcular_desconto_gestao(valor_bruto_usinas,desconto_consumidor)
    preco_gestao = service._calcular_preco_energia(creditos_usinas, desconto_gestao)

    
    desconto_fatura = service._calcular_descontos_faturas(desconto_gestao, referencia)
    preco_fatura = service._calcular_preco_energia(creditos_usinas, desconto_fatura)
   

    valores_totais = service._valores_totais_relatorio(referencia)

    #raise Exception('teste')
    # Criar os relatórios sem salvar no banco
    relatorios_mensais = service._criar_relatorio(

        armazenamento_total,
        armazenamento_mensal,
        creditos_usinas,
        valor_bruto_usinas,
        preco_bruto,
        desconto_consumidor,
        preco_consumidor,
        desconto_gestao,
        preco_gestao,
        desconto_fatura,
        preco_fatura,
        referencia,
        valores_totais
    )


    try:
        with transaction.atomic():
            RelatorioMensal.objects.bulk_create(relatorios_mensais)

        return JsonResponse({"message": "Relatórios gerados e salvos com sucesso"}, status=201)

    except Exception as e:
        return JsonResponse({"error": f"Erro ao salvar os relatórios: {str(e)}"}, status=400)

@router.get("/referencias_gerar_relatorio", auth=JWTAuth(), tags=["Referências para Gerar Relatórios"])
@user_roles_required('AD')
def referencias_gerar_relatorio(request: HttpRequest, distribuidora: int, cliente: int) -> JsonResponse:

    """
    Obtém as referências disponíveis para geração de relatórios, verificando se há Fatura, 
    Energia Compensada e Relatório Azul.

    Args:
        request (HttpRequest): Requisição autenticada do usuário.
        distribuidora (int): ID da distribuidora.
        cliente (int): ID do cliente.

    Returns:
        JsonResponse: Lista de referências disponíveis ou mensagem de erro.
    """

    # Obtém referências das Faturas associadas às Usinas do Cliente
    referencias_fatura = set(
        Fatura.objects.filter(
            usina__cliente_id=cliente, distribuidora_id=distribuidora
        ).values_list("referencia", flat=True)
    )

    #Obtém referências das Energias Compensadas associadas às Faturas das Usinas do Cliente
    referencias_energia_compensada = set(
        SaldoGeracao.objects.filter(
            fatura__usina__cliente__user_id=cliente,
            fatura__distribuidora_id=distribuidora
        ).values_list("fatura__referencia", flat=True)
    )

    referencias_relatorio_azul = set(
        RelatorioAzul.objects.filter(
            cliente__user_id=cliente,               
            distribuidora_id=distribuidora
        ).values_list("referencia", flat=True)
    )

    try:
        cliente_obj = Cliente.objects.get(user_id=cliente)
    except Cliente.DoesNotExist:
        return JsonResponse({"detail": "Cliente não encontrado"}, status=404)

    referencias_existentes = set(
        RelatorioMensal.objects.filter(
            cliente=cliente_obj,
            distribuidora_id=distribuidora
        ).values_list("referencia", flat=True)
    )


    #Interseção das referências comuns e remoção das já existentes
    referencias_finais = (referencias_fatura & referencias_energia_compensada & referencias_relatorio_azul) - referencias_existentes

    #Formatar saída no formato "YYYY-MM-DD"
    resultado = [ref.strftime("%Y-%m-%d") for ref in referencias_finais]

    #Retorno final
    return JsonResponse(
        {"referencias_disponiveis": resultado} if resultado else {"detail": "Nenhuma referência disponível."},
        status=200 if resultado else 404
    )

@router.post("/relatorio_geracao", auth=JWTAuth(), tags=["Relatório de Geração"])
@user_roles_required('AD', 'GE')
def relatorio_geracao(request, payload: RelatorioGeracaoSchema) -> Dict[str, Any]:
    """
    Retorna o relatório de geração para uma usina com base no payload recebido.
    
    Para administradores ('AD'), o relatório é buscado usando o cliente informado.
    Para geradores ('GE'), é verificado se a usina pertence ao gerador autenticado.
    
    Args:
        request: Objeto da requisição.
        payload (RelatorioGeracaoSchema): Dados para filtragem do relatório.
    
    Returns:
        Dict[str, Any]: Dicionário contendo os dados do relatório.
    
    Raises:
        HttpError: Se o payload for inválido, cliente ou usina não forem encontrados,
                   se a usina não pertencer ao gerador ou se o relatório não for encontrado.
    """
    user_tipo: str = request.auth.tipos

    try:
        payload = RelatorioGeracaoSchema.model_validate(
            payload.dict(),
            context={"user_tipo": user_tipo}
        )
    except Exception as e:
        raise HttpError(400, "Erro ao validar os dados do payload") from e

    usina = Usinas.objects.filter(id=payload.usina).first()
    if not usina:
        raise HttpError(404, "Usina não encontrada")
    referencia: date = payload.referencia

    # Busca o relatório de acordo com o tipo de usuário.
    if user_tipo == 'AD':

        # Busca o cliente e a usina; caso não existam, retorna 404.
        cliente = Cliente.objects.filter(user_id=payload.cliente).first()
        if not cliente:
            raise HttpError(404, "Cliente não encontrado")
        
        relatorio_qs = RelatorioMensal.objects.filter(
            usina=usina,
            distribuidora=usina.distribuidora,
            cliente=cliente,
            referencia=referencia
        )
    elif user_tipo == 'GE':
        # Verifica se a usina pertence ao gerador autenticado.
        usinas = Usinas.objects.filter(gerador_id=request.auth.id)
        if usina not in usinas:
            raise HttpError(403, "Usina não pertence ao gerador logado")
        relatorio_qs = RelatorioMensal.objects.filter(
            usina=usina,
            distribuidora=usina.distribuidora,
            cliente=usina.cliente,
            referencia=referencia
        )
    else:
        raise HttpError(403, "Tipo de usuário não suportado")

    if not relatorio_qs.exists():
        raise HttpError(404, "Relatório não encontrado")

    relatorio = relatorio_qs.first()

    try:
        response: Dict[str, Any] = {
            "uc": usina.uc,
            "nome": usina.nome,
            "referencia": relatorio.referencia,
            "valor": relatorio.valor_fatura,
            "geracao_ponta": Decimal(relatorio.geracao),
            "geracao_fora_ponta": Decimal(relatorio.geracao_fp),
            "consumo_ponta": Decimal(relatorio.consumo),
            "consumo_fora_ponta": Decimal(relatorio.consumo_fp),
            "injetado": relatorio.injetada,
            "acumulado": relatorio.acumulado_usina,
            "multiplos_consumidores": relatorio.consumidores_exclusivos,
            "armazenamento_mensal": relatorio.armazenamento_mensal,
            "armazenamento_total": relatorio.armazenamento_total,
            "compensado": relatorio.creditos_compensado_usina,
            "valor_bruto": relatorio.valor_bruto_usina,
            "split_bruto": relatorio.preco_bruto,
            "desconto_cliente": relatorio.desconto_cliente,
            "split_cliente": relatorio.preco_cliente,
            "desconto_gestao": relatorio.desconto_gestao,
            "split_gestao": relatorio.preco_gestao,
            "desconto_fatura": relatorio.desconto_fatura,
            "split_fatura": relatorio.preco_fatura,
            "desconto_final": relatorio.desconto_final,
            "split_final": relatorio.preco_final,
            # Outras chaves comentadas podem ser adicionadas conforme necessário.
        }
    except Exception as e:
        raise HttpError(500, "Erro ao processar os dados do relatório") from e

    return response

@router.post("/relatorio_financeiro", auth=JWTAuth(), tags=["Relatório Financeiro"])
@user_roles_required('AD')
def relatorio_financeiro(request, payload: RelatorioFinanceirochema):

    from decimal import Decimal, InvalidOperation

    cliente = payload.cliente
    
    distribuidora = get_object_or_404(Cliente_Distribuidora, cliente_id=cliente, distribuidora=payload.distribuidora)
    distribuidora = distribuidora.distribuidora.distribuidora.id

    service = Relatorios_Services(cliente, distribuidora)

    referencia = datetime.strptime(payload.referencia, "%Y-%m-%d")
    mes_referencia = referencia.month
    ano_referencia = referencia.year

    usinas_por_gerador = []
    geradores = Gerador.objects.filter(cliente_id=cliente, distribuidora_id=distribuidora)

    for gerador in geradores:
        gerador_dict = {}
        gerador_dict['nome'] = gerador.user.first_name
        usinas = Usinas.objects.filter(
            cliente_id=cliente,
            distribuidora_id=distribuidora,
            gerador=gerador,
        ).filter(
            pk__in=RelatorioMensal.objects.filter(
                referencia__month=mes_referencia,
                referencia__year=ano_referencia,
                cliente_id=cliente,
                distribuidora_id=distribuidora
            ).values_list('usina', flat=True)
        )

        usina_dict = {}
        subtotal_dict = {}

        for usina in usinas:
            valor_usina = service.relatorios_gerador(referencia, usina)

            # Inicializa o dicionário da usina se ainda não existe
            usina_dict.setdefault(usina.nome, {})
            
            # Garantir que os valores são Decimal
            try:
                liquidacao = Decimal(valor_usina.get('desconto_fatura', 0) or 0)
            except (InvalidOperation, TypeError, ValueError):
                liquidacao = Decimal(0)
            try:
                valor_fatura = Decimal(valor_usina.get('fatura', 0) or 0)
            except (InvalidOperation, TypeError, ValueError):
                valor_fatura = Decimal(0)
            try:
                recebido = Decimal(valor_usina.get('desconto_cliente', 0) or 0)
            except (InvalidOperation, TypeError, ValueError):
                recebido = Decimal(0)
            try:
                bruto = Decimal(valor_usina.get('valor_bruto', 0) or 0)
            except (InvalidOperation, TypeError, ValueError):
                bruto = Decimal(0)

            usina_dict[usina.nome]['uc'] = usina.uc
            usina_dict[usina.nome]['bruto'] = bruto
            usina_dict[usina.nome]['recebido'] = recebido
            usina_dict[usina.nome]['valor_fatura'] = valor_fatura
            usina_dict[usina.nome]['liquidacao'] = liquidacao
            usina_dict[usina.nome]['margem'] = recebido - liquidacao

        # Garantir que todos os valores somados são Decimal
        def safe_decimal(val):
            try:
                return Decimal(val or 0)
            except (InvalidOperation, TypeError, ValueError):
                return Decimal(0)

        total_bruto_usina = sum(
            safe_decimal(service.relatorios_gerador(referencia, usina).get('valor_bruto', 0))
            for usina in usinas
        )

        total_recebido_usina = sum(
            safe_decimal(service.relatorios_gerador(referencia, usina).get('desconto_cliente', 0))
            for usina in usinas
        )

        total_valor_fatura_usina = sum(
            safe_decimal(service.relatorios_gerador(referencia, usina).get('fatura', 0))
            for usina in usinas
        )
            
        total_liquidacao_usina = sum(
            safe_decimal(service.relatorios_gerador(referencia, usina).get('desconto_fatura', 0))
            for usina in usinas
        )
        
        total_margem_usina = sum(
            safe_decimal(service.relatorios_gerador(referencia, usina).get('desconto_cliente', 0))
            - safe_decimal(service.relatorios_gerador(referencia, usina).get('desconto_fatura', 0))
            for usina in usinas
        )

        subtotal_dict['subtotal_bruto'] = total_bruto_usina
        subtotal_dict['subtotal_recebido'] = total_recebido_usina
        subtotal_dict['subtotal_valor_fatura'] = total_valor_fatura_usina
        subtotal_dict['subtotal_liquidacao'] = total_liquidacao_usina
        subtotal_dict['subtotal_margem'] = total_margem_usina
        
        gerador_dict['usinas'] = usina_dict
        gerador_dict.update(subtotal_dict)

        usinas_por_gerador.append(gerador_dict)

    # Soma os valores convertidos em Decimal para cada subtotal
    def safe_decimal_sum(val):
        try:
            return Decimal(val)
        except (InvalidOperation, TypeError, ValueError):
            return Decimal(0)

    total_recebido = sum(safe_decimal_sum(gerador.get('subtotal_recebido', 0)) for gerador in usinas_por_gerador)
    total_liquidacao = sum(safe_decimal_sum(gerador.get('subtotal_liquidacao', 0)) for gerador in usinas_por_gerador)
    total_margem = sum(safe_decimal_sum(gerador.get('subtotal_margem', 0)) for gerador in usinas_por_gerador)
    total_valor_fatura = sum(safe_decimal_sum(gerador.get('subtotal_valor_fatura', 0)) for gerador in usinas_por_gerador)
    total_bruto = sum(safe_decimal_sum(gerador.get('subtotal_bruto', 0)) for gerador    in usinas_por_gerador)
    total_valores = {}
    total_valores['total_bruto'] = total_bruto
    total_valores['total_liquidacao'] = total_liquidacao
    total_valores['total_recebido'] = total_recebido
    total_valores['total_margem'] = total_margem
    total_valores['total_valor_fatura'] = total_valor_fatura
    return usinas_por_gerador

@router.post("/valores_mensais", auth=JWTAuth(), tags=["Valores Mensais"])
@user_roles_required('AD')
def valores_mensais(request, payload: RelatorioFinanceirochema):
    """ Retorna os valores mensais de um cliente e distribuidora específica. """
    try:
        referencia = datetime.strptime(payload.referencia, "%Y-%m-%d")
    except ValueError:
        return {"error": "O campo 'referencia' deve estar no formato 'YYYY-MM-DD'."}

    cliente_id = payload.cliente
    distribuidora_id = payload.distribuidora

    #distribuidora = get_object_or_404(Distribuidora, id=distribuidora_id)
    distribuidora = get_object_or_404(Cliente_Distribuidora,cliente_id=cliente_id, distribuidora=payload.distribuidora)
    distribuidora_id=distribuidora.distribuidora.distribuidora.id
    if request.auth.tipos == 'AD':
        usinas_ativas = Fatura.objects.filter(
            referencia=referencia,
            tipo_fatura='GERACAO',
            usina__cliente_id=cliente_id
        ).values_list('usina_id', flat=True)

        relatorios = RelatorioMensal.objects.filter(
            usina_id__in=usinas_ativas,
            referencia=referencia,
            distribuidora_id=distribuidora_id
        )

        armazenamento_total = relatorios.aggregate(
            total_armazenamento=Sum('armazenamento_total')
        )['total_armazenamento'] or 0

        armazenamento_mensal = relatorios.aggregate(
            total_armazenamento_mensal=Sum('armazenamento_mensal')
        )['total_armazenamento_mensal'] or 0

        if not relatorios.exists():
            return {"error": "Nenhum relatório encontrado para os parâmetros fornecidos."}

        valores_totais = relatorios.first().valores_totais
        response = {
            "valores": {
                "cliente": cliente_id,
                "distribuidora": distribuidora.distribuidora.distribuidora.nome,
                "referencia": referencia.strftime("%Y-%m-%d"),
                "acumulado": valores_totais.acumulado_total,
                "compensado": valores_totais.credito_compensado_total,
                "injecao_total": valores_totais.injecao_total,
                "credito_bruto": valores_totais.credito_bruto_total,
                "armazenamento_total": armazenamento_total,
                "armazenamento_mensal": armazenamento_mensal,
            },
            "usinas": {
                relatorio.usina.nome: {
                    "uc": relatorio.usina.uc,
                    "valor": relatorio.valor_fatura,
                    "geracao": relatorio.geracao,
                    "consumo": relatorio.consumo,
                    "geracao_FP": relatorio.geracao_fp,
                    "consumo_FP": relatorio.consumo_fp,
                    "acumulado": relatorio.acumulado_usina,
                    "injetada": relatorio.injetada,
                    "compensado": relatorio.creditos_compensado_usina,
                    "armazenamento_total": relatorio.armazenamento_total,
                    "armazenamento_mensal": relatorio.armazenamento_mensal,
                }
                for relatorio in relatorios
            }
        }

        return response

@router.post("/valores_mensais_credito", auth=JWTAuth(), tags=["Valores Mensais Creditos"])
@user_roles_required('AD')
def valores_mensais_credito(request, payload: RelatorioCreditoSchema):
 
    if request.auth.tipos == 'AD':
        administrador = get_object_or_404(Administrador, user_id=request.auth.id)
        organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)

        cliente = payload.cliente
        referencia_inicial = datetime.strptime(payload.referencia_inicio, "%Y-%m-%d")
        referencia_final = datetime.strptime(payload.referencia_fim, "%Y-%m-%d")
        distribuidora = get_object_or_404(Cliente_Distribuidora,cliente_id=cliente, distribuidora=payload.distribuidora)
        distribuidora=distribuidora.distribuidora.distribuidora.id
        service = Relatorios_Services(cliente, distribuidora)

        relatorios = RelatorioMensal.objects.filter(
            usina__cliente__organizacao=organizacao,
            referencia__range=[referencia_inicial, referencia_final],
            distribuidora_id=distribuidora
        ).values(
            'referencia',
            'valores_totais__credito_compensado_total',
            'valores_totais__injecao_total',
            'valores_totais__acumulado_total'
        ).distinct()

        consumo = ConsumoFaturado.somar_consumo_por_referencia(distribuidora_id=distribuidora,cliente_id=cliente)

        table_data = []
        # Variáveis para calcular os totais
        total_consumo = Decimal('0')
        total_credito_compensado = Decimal('0')
        total_injecao = Decimal('0')
        
        for relatorio in relatorios:
            referencia_anterior = service._referencia_anterior(relatorio['referencia'])

            # Busca o acumulado anterior
            acumulado_anterior_dict = RelatorioMensal.objects.filter(
                usina__cliente__organizacao=organizacao,        
                referencia=referencia_anterior,
                distribuidora_id=distribuidora
            ).values('valores_totais__acumulado_total').first() or {}
            acumulado_anterior = acumulado_anterior_dict.get('valores_totais__acumulado_total', Decimal('0'))

            # Usa o acumulado atual do próprio relatório
            acumulado = relatorio.get('valores_totais__acumulado_total', Decimal('0'))
            compensado = relatorio.get('valores_totais__credito_compensado_total', Decimal('0'))
            injecao = relatorio.get('valores_totais__injecao_total', Decimal('0'))

            consumo_cliente = next(
                (item['soma_consumo'] for item in consumo if item['referencia'] == relatorio['referencia']),
                Decimal('0')
            )

            # Cálculo do Saldo
            saldo = acumulado_anterior - acumulado - compensado + injecao

            # Acumular totais
            total_consumo += consumo_cliente
            total_credito_compensado += compensado
            total_injecao += injecao

            # Adicionar os dados na tabela
            table_data.append({
                "Referencia": relatorio['referencia'].strftime('%Y-%m-%d'),
                "Credito_Compensado": compensado,
                "injecao_Total": injecao,
                "armazenamento_total": acumulado,
                "consumo": consumo_cliente,
                "Saldo": saldo
            })
        
        # Calcular médias (excluindo a linha de totais)
        num_periodos = len(relatorios)
        if num_periodos > 0:
            media_consumo = total_consumo / num_periodos
            media_credito_compensado = total_credito_compensado / num_periodos
            media_injecao = total_injecao / num_periodos
        else:
            media_consumo = Decimal('0')
            media_credito_compensado = Decimal('0')
            media_injecao = Decimal('0')
        
        # Adicionar linha de médias
        table_data.append({
            "Referencia": "MÉDIA",
            "Credito_Compensado": media_credito_compensado,
            "injecao_Total": media_injecao,
            "armazenamento_total": "",
            "consumo": media_consumo,
            "Saldo": ""
        })
        
        # Adicionar linha de totais
        table_data.append({
            "Referencia": "TOTAL",
            "Credito_Compensado": total_credito_compensado,
            "injecao_Total": total_injecao,
            "armazenamento_total": "",
            "consumo": total_consumo,
            "Saldo": ""
        })
        
        return table_data

@router.post("/relatorio_mensal", auth=JWTAuth(), tags=["Relatório Mensal"])
@user_roles_required('AD', 'CL')
def relatorio_mensal(request, payload: RelatorioDowloadSchema):

    referencia = payload.referencia
    distribuidora = payload.distribuidora
    
    if request.auth.tipos == 'AD':
        # Verifica se o campo cliente foi fornecido
        if not payload.cliente:
            raise ValueError("O campo 'cliente' é obrigatório para administradores.")
        cliente = payload.cliente
    elif request.auth.tipos == 'CL':
        cliente = request.auth.id  # Usuário logado
    else:
        return {"error": "Acesso Negado"}
    
    distribuidora = get_object_or_404(Cliente_Distribuidora,cliente_id=cliente, distribuidora=payload.distribuidora)
    distribuidora=distribuidora.distribuidora.distribuidora.id
    
    faturas = Fatura.objects.filter(
        distribuidora=distribuidora,
        referencia=referencia
    ).filter(
        Q(unidade_consumidora__cliente__user_id=cliente) | Q(usina__cliente__user_id=cliente)
    ).values(
        'referencia',
        'uc'
    ).annotate(
        tipo=F('tipo_fatura'),
        valor_fatura=F('valor_total'),
        numero_nota=F('numero_nota'),
        serie=F('serie'),
        leitura_anterior=F('data_leitura_anterior'),
        leitura_atual=F('data_leitura_atual'),
        dias_faturados=F('dias_faturados'),
        vencimento=F('vencimento')
    )
    faturas_df = pd.DataFrame(faturas)

    consumo_faturado = ConsumoFaturado.objects.filter(
        fatura__distribuidora=distribuidora,
        fatura__referencia=referencia
    ).filter(
        Q(fatura__unidade_consumidora__cliente__user_id=cliente) | Q(fatura__usina__cliente__user_id=cliente)
    ).values(
        'fatura__referencia',
        'fatura__uc'
    ).annotate(
        tipo=F('fatura__tipo_fatura'),
        tipo_consumo=F('tipo_consumo'),
        quantidade=F('quantidade_kwh'),
        consumo_ponta=F('tarifa_unitaria'),
        valor=F('valor_total'),  
    )
    consumo_faturado_df = pd.DataFrame(consumo_faturado)
    
    energia_compensada = EnergiaCompensada.objects.filter(
        fatura__distribuidora=distribuidora,
        fatura__referencia=referencia
    ).filter(
        Q(fatura__unidade_consumidora__cliente__user_id=cliente) | Q(fatura__usina__cliente__user_id=cliente)
    ).values(
        'fatura__referencia',
        'fatura__uc'
    ).annotate(
        tipo=F('fatura__tipo_fatura'),
        tipo_compensacao=F('tipo_compensacao'),
        quantidade=F('quantidade_kwh'),
        tarifa_unitaria=F('tarifa_unitaria'),
        valor=F('valor_total'),  
    )
    energia_compensada_df = pd.DataFrame(energia_compensada)

    bandeira_tarifaria = BandeiraTarifaria.objects.filter(
        fatura__distribuidora=distribuidora,
        fatura__referencia=referencia
    ).filter(
        Q(fatura__unidade_consumidora__cliente__user_id=cliente) | Q(fatura__usina__cliente__user_id=cliente)
    ).values(
        'fatura__referencia',
        'fatura__uc'
    ).annotate(
        tipo=F('fatura__tipo_fatura'),
        tipo_bandeira=F('tipo_bandeira'),
        periodo_inicio=F('periodo_inicio'),
        periodo_fim=F('periodo_fim'),
        quantidade=F('quantidade_kwh'),
        tarifa_unitaria=F('preco_unitario'),
        valor=F('valor_total'),  
    )
    bandeira_tarifaria_df = pd.DataFrame(bandeira_tarifaria)

    tributos = Tributo.objects.filter(
        fatura__distribuidora=distribuidora,
        fatura__referencia=referencia
    ).filter(
        Q(fatura__unidade_consumidora__cliente__user_id=cliente) | Q(fatura__usina__cliente__user_id=cliente)
    ).values(
        'fatura__referencia',
        'fatura__uc'
    ).annotate(
        tipo=F('fatura__tipo_fatura'),
        nome=F('nome'),
        base_calculo=F('base_calculo'),
        aliquota=F('aliquota'),
        valor=F('valor'),  
    )
    tributos_df = pd.DataFrame(tributos)

    encargos = Encargos.objects.filter(
        fatura__distribuidora=distribuidora,
        fatura__referencia=referencia
    ).filter(
        Q(fatura__unidade_consumidora__cliente__user_id=cliente) | Q(fatura__usina__cliente__user_id=cliente)
    ).values(
        'fatura__referencia',
        'fatura__uc'
    ).annotate(
        tipo=F('fatura__tipo_fatura'),
        tipo_encargo=F('tipo_encargo'),
        quantidade=F('quantidade'),
        tarifa_unitaria=F('preco_unitario'),
        valor=F('valor_total'),  
    )
    encargos_df = pd.DataFrame(encargos)

    saldo_geracao = SaldoGeracao.objects.filter(
        fatura__distribuidora=distribuidora,
        fatura__referencia=referencia
    ).filter(fatura__usina__cliente__user_id=cliente
    ).values(
        'fatura__referencia',
        'fatura__uc'
    ).annotate(
        tipo=F('fatura__tipo_fatura'),
        energia_injetada_ponta=F('energia_injetada_ponta'),
        energia_injetada_fora_ponta=F('energia_injetada_fora_ponta'),
        consumo_ponta=F('consumo_ponta'),
        consumo_fora_ponta=F('consumo_fora_ponta'),  
        credito_recebido=F('credito_recebido'),  
        saldo_mes=F('saldo_mes'),  
        saldo_transferido=F('saldo_transferido'),  
        credito_utilizado=F('credito_utilizado'),  
        saldo_final=F('saldo_final'),  
    )
    saldo_geracao_df = pd.DataFrame(saldo_geracao)

    # Cria um buffer para armazenar o arquivo Excel
    output = BytesIO()

    # Cria um ExcelWriter com o engine 'openpyxl'
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        # Cada DataFrame vai para uma aba diferente
        faturas_df.to_excel(writer, sheet_name='Faturas', index=False)
        consumo_faturado_df.to_excel(writer, sheet_name='Consumo Faturado', index=False)
        energia_compensada_df.to_excel(writer, sheet_name='Energia Compensada', index=False)
        bandeira_tarifaria_df.to_excel(writer, sheet_name='Bandeiras Tarifárias', index=False)
        tributos_df.to_excel(writer, sheet_name='Tributos', index=False)
        encargos_df.to_excel(writer, sheet_name='Encargos', index=False)
        saldo_geracao_df.to_excel(writer, sheet_name='Saldo Geração', index=False)

    # Prepara o conteúdo do arquivo para download
    output.seek(0)
    response = HttpResponse(output.read(), content_type='application/ms-excel')
    response['Content-Disposition'] = f'attachment; filename="relatorio_mensal.xlsx"'

    return response

@router.post("/relatorio_fechamento", auth=JWTAuth(), tags=["Relatório de Fechamento Mensal"])
@user_roles_required('AD', 'CL')
def relatorio_fechamento(request, payload: RelatorioDowloadSchema) -> HttpResponse:
    """
    Gera um relatório de fechamento mensal e retorna um arquivo Excel para download.
    """
    # Parâmetros iniciais
    referencia: date = payload.referencia
    distribuidora_id: int = payload.distribuidora
    

    # Define cliente conforme o tipo de usuário
    if request.auth.tipos == 'AD':
        if not payload.cliente:
            raise HttpError(400, "O campo 'cliente' é obrigatório para administradores.")
        cliente_id: int = payload.cliente
    elif request.auth.tipos == 'CL':
        cliente_id = request.auth.id
    else:
        raise HttpError(403, "Acesso Negado")
    

    distribuidora = get_object_or_404(Cliente_Distribuidora,cliente_id=cliente_id, distribuidora=payload.distribuidora)
    distribuidora_id=distribuidora.distribuidora.distribuidora.id

    # Obter objeto Distribuidora (para uso posterior na nomeação da planilha e no filtro)
    distribuidora_obj = Distribuidora.objects.filter(id=distribuidora_id).first()
    if not distribuidora_obj:
        raise HttpError(404, f"Distribuidora com ID {distribuidora_id} não encontrada.")

    # Obter DataFrame de faturas (unidades consumidoras)
    faturas_qs = Fatura.objects.filter(
        distribuidora=distribuidora_id,
        referencia=referencia,
        unidade_consumidora__cliente__user_id=cliente_id
    ).values('referencia', 'uc')
    faturas_df = pd.DataFrame(faturas_qs)

    # Soma das faturas das usinas
    try:
        soma_faturas_usinas: Decimal = Fatura.soma_valores_usinas(
            distribuidora_id=distribuidora_id,
            cliente_id=cliente_id,
            referencia=referencia
        )
    except Exception:
        soma_faturas_usinas = Decimal('0')

    # Obter DataFrame de faturas das usinas
    faturas_usinas_qs = Fatura.objects.filter(
        distribuidora=distribuidora_id,
        referencia=referencia,
        usina__cliente__user_id=cliente_id
    ).values('uc', 'valor_total')
    faturas_usinas_df = pd.DataFrame(faturas_usinas_qs)
    faturas_usinas_df.rename(columns={'uc': 'uc_usina', 'valor_total': 'valor_fatura'}, inplace=True)

    # DataFrame de consumo (unidades consumidoras)
    consumos = ConsumoFaturado.consumo_por_unidade(
        distribuidora_id=distribuidora_id,
        cliente_id=cliente_id,
        referencia=referencia
    )
    consumos_df = pd.DataFrame(consumos)
    if not consumos_df.empty:
        consumos_df = consumos_df[["unidade_consumidora", "soma_consumo"]]
    else:
        consumos_df = pd.DataFrame(columns=["unidade_consumidora", "soma_consumo"])

    # DataFrame de crédito bruto
    credito_bruto = EnergiaCompensada.get_credito_bruto_por_uc(
        cliente_id=cliente_id,
        distribuidora_id=distribuidora_id,
        referencia=referencia
    )
    credito_bruto_df = pd.DataFrame(credito_bruto)
    if not credito_bruto_df.empty:
        credito_bruto_df = credito_bruto_df[["unidade_consumidora", "credito_bruto"]]
    else:
        credito_bruto_df = pd.DataFrame(columns=["unidade_consumidora", "credito_bruto"])

    # DataFrame de crédito bruto concorrente
    credito_concorrente_bruto = EnergiaCompensada.get_credito_bruto_por_uc(
        cliente_id=cliente_id,
        distribuidora_id=distribuidora_id,
        referencia=referencia,
        concorrente=True
    )
    credito_concorrente_bruto_df = pd.DataFrame(credito_concorrente_bruto)
    if not credito_concorrente_bruto_df.empty:
        credito_concorrente_bruto_df = credito_concorrente_bruto_df[["unidade_consumidora", "credito_bruto"]]
    else:
        credito_concorrente_bruto_df = pd.DataFrame(columns=["unidade_consumidora", "credito_bruto"])

    # Obter UCs não concorrentes (minhas unidades)
    ucs_proprias = set(credito_bruto_df["unidade_consumidora"]) - set(credito_concorrente_bruto_df["unidade_consumidora"])
    ucs_proprias_list = list(ucs_proprias)

    # Criar DataFrame das UCs próprias com seus valores de crédito bruto
    if ucs_proprias_list and not credito_bruto_df.empty:
        ucs_proprias_com_credito = credito_bruto_df[
            credito_bruto_df["unidade_consumidora"].isin(ucs_proprias_list)
        ][["unidade_consumidora", "credito_bruto"]].copy()
        ucs_proprias_com_credito.rename(columns={
            "unidade_consumidora": "UC Própria", 
            "credito_bruto": "Crédito Bruto (kWh)"
        }, inplace=True)
    else:
        ucs_proprias_com_credito = pd.DataFrame({
            "UC Própria": ["Nenhuma UC própria encontrada"], 
            "Crédito Bruto (kWh)": [0]
        })

    # Distribuição de crédito
    total_credito = Decimal(str(credito_bruto_df['credito_bruto'].sum())) if not credito_bruto_df.empty else Decimal('0')
    total_credito_concorrente = Decimal(str(credito_concorrente_bruto_df['credito_bruto'].sum())) if not credito_concorrente_bruto_df.empty else Decimal('0')

    distribuicao_credito = [
        {'unidade geradora': 'concorrente', 'credito': total_credito_concorrente},
        {'unidade geradora': 'minha unidade', 'credito': total_credito - total_credito_concorrente}
    ]
    distribuicao_credito_df = pd.DataFrame(distribuicao_credito)

    # DataFrame de crédito compensado
    credito_compensado = EnergiaCompensada.get_credito_compensado_por_uc(
        cliente_id=cliente_id,
        distribuidora_id=distribuidora_id,
        referencia=referencia
    )
    credito_compensado_df = pd.DataFrame(credito_compensado)
    if not credito_compensado_df.empty:
        credito_compensado_df = credito_compensado_df[["unidade_consumidora", "credito_compensado"]]
    else:
        credito_compensado_df = pd.DataFrame(columns=["unidade_consumidora", "credito_compensado"])

    # Unir os DataFrames (merge)
    try:
        relatorio_df = faturas_df.merge(consumos_df, left_on="uc", right_on="unidade_consumidora")\
                                  .merge(credito_bruto_df, on="unidade_consumidora")\
                                  .merge(credito_compensado_df, on="unidade_consumidora")\
                                  .drop(columns=["unidade_consumidora"])
    except Exception as e:
        raise HttpError(500, "Erro ao unir os dados dos relatórios") from e

    # Obter taxa de desconto do cliente
    taxa_obj = Cliente_Distribuidora.objects.filter(
        cliente_id=cliente_id,
        distribuidora__distribuidora_id=distribuidora_id
    ).first()
    taxa_desconto: Decimal = taxa_obj.desconto if taxa_obj else Decimal('0')

    # Concatenar DataFrame de faturas_usinas com os demais dados
    relatorio_df = pd.concat(
        [relatorio_df.reset_index(drop=True), faturas_usinas_df.reset_index(drop=True)],
        axis=1
    )

    # Adicionar colunas de totais (valor único para todo o DataFrame)
    relatorio_df["Soma das faturas das Usinas (R$)"] = soma_faturas_usinas
    relatorio_df["Qtd total de Crédito (kwh)"] = credito_compensado_df['credito_compensado'].sum()
    relatorio_df["Quantidade Total do Consumo (kwh)"] = consumos_df['soma_consumo'].sum()
    relatorio_df["Valor Total do Crédito (R$)"] = credito_bruto_df['credito_bruto'].sum()
    relatorio_df["taxa de desconto (%)"] = taxa_desconto
    relatorio_df["unidade geradora"] = distribuicao_credito_df[['unidade geradora']]
    relatorio_df["crédito"] = distribuicao_credito_df[['credito']]

    # Gerar arquivo Excel
    output = BytesIO()
    try:
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            relatorio_df.to_excel(writer, sheet_name=f'fechamento {distribuidora_obj.nome}', index=False)
            ucs_proprias_com_credito.to_excel(writer, sheet_name='UCs próprias', index=False)
    except Exception as e:
        raise HttpError(500, "Erro ao gerar o arquivo Excel") from e

    output.seek(0)
    response = HttpResponse(output.read(), content_type='application/ms-excel')
    response['Content-Disposition'] = f'attachment; filename=fechamento_mensal_{distribuidora_obj.nome}_{referencia}.xlsx'
    
    return response

@router.post("/liberar_acesso", auth=JWTAuth(), tags=["Relatório de Fechamento Mensal"])
@user_roles_required('AD')
def liberar_acesso(request, payload: LiberarAcessoSchema):
    referencia = payload.referencia
    cliente = payload.cliente
    distribuidora = payload.distribuidora
    status = payload.status
  
    # Filtra o relatório
    relatorio = RelatorioMensal.objects.filter(
        referencia=referencia,
        cliente_id=cliente,
        distribuidora_id=distribuidora,
    )
        
    # Verifica se o relatório existe
    if not relatorio.exists():
        return {"success": False, "message": "Relatório não encontrado para os parâmetros fornecidos."}
    
    # Atualiza o status
    relatorio.update(status=status)
    
    return {
        "success": True,
        "message": "Status do relatório atualizado com sucesso.",
        "data": {
            "referencia": referencia,
            "cliente": cliente,
            "distribuidora": distribuidora,
            "status": status
        }
    }
    
@router.post("/status_liberar_acesso", auth=JWTAuth(), tags=["Satus Relatório de Fechamento Mensal"])
@user_roles_required('AD')
def status_liberar_acesso(request, payload: StatusLiberarAcessoSchema):
    referencia = payload.referencia
    cliente = payload.cliente
    distribuidora = payload.distribuidora
  
    # Filtra o relatório
    relatorio = RelatorioMensal.objects.filter(
        referencia=referencia,
        cliente_id=cliente,
        distribuidora_id=distribuidora,
    ).first()
        
    # Verifica se o relatório existe
    if not relatorio:
        return {"success": False, "message": "Relatório não encontrado para os parâmetros fornecidos."}

    status = relatorio.status
    return {
        "data": {
            "status": status
        }
    }

@router.post(
    "/consumidores_lista_beneficiarias/",
    auth=JWTAuth(),
    tags=["Consumidores Lista de Beneficiárias"],
    response={200: dict, 400: dict}
)
@user_roles_required('AD')
def consumidores_lista_beneficiarias(request, payload: ConsumidoresListaBeneficiariasSchema):
    try:
        cliente_id = payload.cliente

        # Verifica se o cliente está associado à distribuidora
        relacao = get_object_or_404(
            Cliente_Distribuidora,
            cliente_id=cliente_id,
            distribuidora_id=payload.distribuidora
        )

        distribuidora_id = relacao.distribuidora.distribuidora.id

        # Inicia serviço de relatórios
        service = Relatorios_Services(cliente_id, distribuidora_id)

        # Busca unidades consumidoras que já estão em outras listas ativas
        unidades_em_uso = ConsumidoresListaBeneficiarias.objects.filter(
            lista__ativo=True,
            lista__cliente_id=cliente_id,
            lista__distribuidora_id=distribuidora_id
        ).values_list('consumidor_id', flat=True)

        # Query base otimizada com select_related
        unidades_query = UnidadeConsumidora.objects.filter(
            cliente_id=cliente_id,
            distribuidora_id=distribuidora_id,
            user__is_active=True,
        ).exclude(
            user_id__in=unidades_em_uso
        ).select_related('cliente', 'distribuidora', 'user')
        

        # Aplicar filtro de busca se fornecido
        if payload.search.strip():
            search_term = payload.search.strip()
            unidades_query = unidades_query.filter(
                Q(user__first_name__icontains=search_term) |
                Q(user__username__icontains=search_term)
            )

        # Aplicar paginação
        paginator = Paginator(unidades_query, payload.page_size)
        
        try:
            page_obj = paginator.get_page(payload.page)
        except EmptyPage:
            # Se a página não existe, retorna página vazia
            page_obj = paginator.get_page(paginator.num_pages)

        # Otimização: Processa apenas os itens da página atual
        unidades_pagina = list(page_obj.object_list)
        
        # Atualiza consumo médio apenas das unidades da página atual
        if unidades_pagina:
            try:
                unidades_atualizadas = service.set_consumo_medio(unidades_pagina)
            except Exception as e:
                print(f"Erro ao calcular consumo médio: {str(e)}")
                # Em caso de erro, usa as unidades sem o consumo médio calculado
                unidades_atualizadas = unidades_pagina
        else:
            unidades_atualizadas = []

        # Monta a resposta com informações de paginação
        resposta = {
            "status": "success",
            "pagination": {
                "current_page": page_obj.number,
                "total_pages": paginator.num_pages,
                "total_items": paginator.count,
                "page_size": payload.page_size,
                "has_next": page_obj.has_next(),
                "has_previous": page_obj.has_previous()
            },
            "unidades": [
                {
                    "id": uc.user_id,
                    "uc": uc.user.username if uc.user else "N/A",
                    "nome": uc.user.first_name if uc.user else "N/A",
                    "consumo_medio": float(uc.consumo_medio or 0)
                }
                for uc in unidades_atualizadas
            ]
        }

        return JsonResponse(resposta, status=200)

    except Cliente_Distribuidora.DoesNotExist:
        return JsonResponse({"error": "Cliente não associado à distribuidora informada."}, status=400)
    except Exception as e:
        return JsonResponse({"error": str(e)}, status=400)

@router.post(
    "/usinas_lista_beneficiarias/",
    auth=JWTAuth(),
    tags=["Usinas Lista de Beneficiárias"],
    response={200: dict, 400: dict}
)
@user_roles_required('AD')
def usinas_lista_beneficiarias(request, payload: UsinasListaBeneficiariasSchema):
    try:
        cliente_id = payload.cliente

        # Verifica vínculo do cliente com a distribuidora
        relacao = get_object_or_404(
            Cliente_Distribuidora,
            cliente_id=cliente_id,
            distribuidora_id=payload.distribuidora
        )

        distribuidora_id = relacao.distribuidora.distribuidora.id

        # Busca usinas que já estão em outras listas ativas
        usinas_em_uso = UsinasListaBeneficiarias.objects.filter(
            lista__ativo=True,
            lista__cliente_id=cliente_id,
            lista__distribuidora_id=distribuidora_id
        ).values_list('usina_id', flat=True)

        # Busca as usinas do cliente excluindo as que já estão em uso
        Usinas.objects.filter(
            cliente_id=cliente_id,
            distribuidora_id=distribuidora_id
        ).exclude(
            id__in=usinas_em_uso
        )

        print('indo para setar usinas ')

        # Atualiza e obtém a geração média das usinas
        usinas_info = Usinas.set_geracao_media(cliente_id, distribuidora_id)

        
        # Filtra apenas as usinas que não estão em uso
        resultado = [
            {
                "id": info["id"],
                "nome": info["nome"],
                "uc": info["uc"],
                "geracao_media": info["injecao_media"]
            }
            for info in usinas_info
            if info["id"] not in usinas_em_uso
        ]

        
        return JsonResponse({
            "status": "success",
            "usinas": resultado
        }, status=200)

    except Cliente_Distribuidora.DoesNotExist:
        return JsonResponse({"error": "Cliente não associado à distribuidora informada."}, status=400)
    except Exception as e:
        return JsonResponse({"error": str(e)}, status=400)
    
@router.post("/nova_lista_beneficiarias/", auth=JWTAuth(), tags=["Criar de Beneficiárias"], response={201: dict, 400: dict})
@user_roles_required('AD')
def nova_lista_beneficiarias(request, payload: ListaBeneficiariasSchema):
    try:
        with transaction.atomic():
            # Busca cliente e distribuidora
            cliente = get_object_or_404(Cliente, user_id=payload.cliente)
            distribuidora_cliente = get_object_or_404(
                Cliente_Distribuidora,
                cliente=cliente,
                distribuidora_id=payload.distribuidora
            )
            distribuidora = get_object_or_404(
                Distribuidora, 
                id=distribuidora_cliente.distribuidora.distribuidora.id
            )

            # Cria a lista
            lista = ListaBeneficiarias.objects.create(
                nome=payload.nome_lista,
                consumo_total=payload.consumo_total,
                consumo_total_corrigido=payload.consumo_total_corrigido,
                geracao_total=payload.geracao_total,
                referencia=payload.referencia,
                cliente=cliente,
                distribuidora=distribuidora
            )

            # Prepara consumidores
            consumidores_objs = []
            for consumidor in payload.consumidores:
                # Verifica se a unidade consumidora existe
                unidade_consumidora = get_object_or_404(
                    UnidadeConsumidora,
                    user_id=consumidor.id
                )
                
                # Verifica se já está em outra lista ativa
                if lista.unidade_consumidora_em_uso(unidade_consumidora.user_id):
                    raise ValueError(f"A unidade consumidora {unidade_consumidora.user.username} já está em outra lista ativa.")

                consumidores_objs.append(
                    ConsumidoresListaBeneficiarias(
                        lista=lista,
                        consumidor=unidade_consumidora,
                        energia_destinada=consumidor.consumo_corrigido,
                        percentual=consumidor.percentual_alocacao,
                        fator_ajuste=consumidor.fator_ajuste,
                        energia_acumulada=consumidor.energia_acumulada,
                        fator_ajuste_acumulo=consumidor.fator_ajuste_acumulo,
                        consumo_corrigido=consumidor.consumo_corrigido,
                        consumo_medio=consumidor.consumo_medio
                    )
                )

            ConsumidoresListaBeneficiarias.objects.bulk_create(consumidores_objs)

            # Prepara usinas
            usinas_objs = []
            for usina_id in payload.usinas:
                # Verifica se a usina existe
                usina = get_object_or_404(
                    Usinas,
                    id=usina_id
                )
                
                # Verifica se já está em outra lista ativa
                if lista.usina_em_uso(usina.id):
                    raise ValueError(f"A usina {usina.nome} já está em outra lista ativa.")

                usinas_objs.append(
                    UsinasListaBeneficiarias(
                        lista=lista,
                        usina=usina
                    )
                )

            UsinasListaBeneficiarias.objects.bulk_create(usinas_objs)

        return JsonResponse({
            "message": "Lista criada com sucesso",
            "lista_id": lista.id
        }, status=201)

    except Cliente.DoesNotExist:
        return JsonResponse({"error": "Cliente não encontrado."}, status=400)
    except Distribuidora.DoesNotExist:
        return JsonResponse({"error": "Distribuidora não encontrada."}, status=400)
    except UnidadeConsumidora.DoesNotExist:
        return JsonResponse({"error": "Unidade consumidora não encontrada."}, status=400)
    except Usinas.DoesNotExist:
        return JsonResponse({"error": "Usina não encontrada."}, status=400)
    except ValueError as e:
        return JsonResponse({"error": str(e)}, status=400)
    except Exception as e:
        return JsonResponse({"error": f"Erro ao criar lista: {str(e)}"}, status=400)

@router.get("/lista_beneficiarias/", auth=JWTAuth(), tags=["Lista de Beneficiárias"])
@user_roles_required('AD')
def lista_beneficiarias(request,id: int):

    """
    Retorna detalhes de uma lista de beneficiárias específica.
    
    Args:
        request: Requisição HTTP
        id: ID da lista de beneficiárias
        
    Returns:
        Detalhes da lista, incluindo consumidores e usinas associados
    """
    try:
        # Obtém o administrador autenticado
        administrador = get_object_or_404(Administrador, user_id=request.auth.id)
        organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
        
        print('administrador', administrador)
        print('organizacao', organizacao)
        # Busca a lista de beneficiárias com seus relacionamentos
        lista = get_object_or_404(
            ListaBeneficiarias.objects.select_related('cliente', 'distribuidora'),
            id=id,
            cliente__organizacao=organizacao
        )
        print('lista', lista)
        # Obtém os consumidores associados à lista
        consumidores = ConsumidoresListaBeneficiarias.objects.filter(
            lista=lista
        ).select_related('consumidor', 'consumidor__user')
        print('consumidores', consumidores)
        # Obtém as usinas associadas à lista
        usinas = UsinasListaBeneficiarias.objects.filter(
            lista=lista
        ).select_related('usina')
        print('usinas', usinas)
        print('entrou no lista_beneficiarias')
        # Busca o ID de Cliente_Distribuidora
        cliente_distribuidora = get_object_or_404(
            Cliente_Distribuidora,
            cliente=lista.cliente,
            distribuidora__distribuidora=lista.distribuidora
        )
        print('cliente_distribuidora', cliente_distribuidora)
        print('passou no cliente_distribuidora')
        
        # Obtém informações de problemas
        problemas = lista.get_unidades_com_problema()
        print('problemas', problemas)
        consumidores_status = lista.get_status_consumidores()
        print('consumidores_status', consumidores_status)
        # Monta a resposta
        response = {
            "id": lista.id,
            "nome": lista.nome,
            "cliente": {
                "id": lista.cliente.user_id,
                "nome": lista.cliente.user.first_name
            },
            "distribuidora": {
                "id": cliente_distribuidora.distribuidora.distribuidora.id,  # ID da Cliente_Distribuidora
                "nome": lista.distribuidora.nome
            },
            "data_criacao": lista.data_criacao.strftime('%Y-%m-%d %H:%M:%S'),
            "data_atualizacao": lista.data_atualizacao.isoformat() if lista.data_atualizacao else None,
            "referencia": lista.referencia.strftime('%Y-%m-%d'),
            "consumo_total": str(lista.consumo_total),
            "consumo_total_corrigido": str(lista.consumo_total_corrigido),
            "geracao_total": str(lista.geracao_total),
            "ativo": lista.ativo,
            "tem_problemas": lista.tem_problemas(),
            "total_problemas": len(problemas),
            "problemas": problemas,
            "consumidores": [
                {
                    "id": status["id"],
                    "uc_id": status["uc_id"],
                    "uc": status["uc"],
                    "nome": status["nome"],
                    "tem_problema": status["tem_problema"],
                    "tipo_problema": status["tipo_problema"],
                    "motivo_problema": status["motivo_problema"],
                    "energia_destinada": str(status["energia_destinada"]),
                    "percentual": str(status["percentual"]),
                    "fator_ajuste": str(status["fator_ajuste"]),
                    "energia_acumulada": str(status["energia_acumulada"]),
                    "fator_ajuste_acumulo": str(status["fator_ajuste_acumulo"]),
                    "consumo_corrigido": str(status["consumo_corrigido"]),
                    "consumo_medio": str(status["consumo_medio"])
                }
                for status in consumidores_status
            ],
            "usinas": [
                {
                    "id": usina.usina_id,
                    "uc": usina.usina.uc,
                    "nome": usina.usina.nome if usina.usina and hasattr(usina.usina, 'nome') else "N/A",
                    "energia_gerada": str(usina.energia_gerada),
                    "geracao_media": str(usina.usina.geracao_media) if usina.usina and hasattr(usina.usina, 'geracao_media') else "0"
                }
                for usina in usinas
            ]
        }
        print('response', response)
        return response
        
    except ListaBeneficiarias.DoesNotExist:
        return JsonResponse({"error": "Lista de beneficiárias não encontrada"}, status=404)
    except Cliente_Distribuidora.DoesNotExist:
        return JsonResponse({"error": "Relação cliente-distribuidora não encontrada"}, status=404)
    except Exception as e:
        return JsonResponse({"error": f"Erro ao buscar lista de beneficiárias: {str(e)}"}, status=500)

@router.post("/calcular_distribuicao", response=DistribuicaoResponseSchema, auth=JWTAuth(), tags=["Lista de Beneficiárias"])
def calcular_distribuicao(request, data: DistribuicaoSchema):
    """
    Calcula a distribuição de energia entre consumidores e usinas.
    
    Args:
        request: Requisição HTTP
        data: Dados para cálculo da distribuição contendo:
            - consumidores: Lista de consumidores com dados de distribuição
            - usinas: Lista de usinas com geração média
            - cliente_id: ID do cliente
            - distribuidora_id: ID da distribuidora
    
    Returns:
        DistribuicaoResponseSchema: Resultado do cálculo contendo:
            - geracao_total: Total de geração das usinas
            - resultado: Lista de resultados por consumidor
            - avisos: Lista de avisos gerados durante o processamento
    """
    id_distribuidora = data.distribuidora_id
    id_distribuidora_cliente = Cliente_Distribuidora.objects.get(
        cliente_id=data.cliente_id, id=id_distribuidora).distribuidora.distribuidora.id

    service = DistribuicaoService(
        consumidores=data.consumidores, 
        usinas=data.usinas, 
        cliente_id=data.cliente_id, 
        distribuidora_id=id_distribuidora_cliente
    )
    print(data.consumidores)
    print(data.usinas)
    print(data.cliente_id)
    print(data.distribuidora_id)
    return service.processar()

# Função auxiliar para gerar mensagem de resumo da validação
def _gerar_mensagem_resumo(resultado):
    """
    Gera uma mensagem descritiva do resultado da validação.
    
    Args:
        resultado: Resultado da validação
        
    Returns:
        str: Mensagem resumida do resultado
    """
    resumo = resultado.get("resumo", {})
    total_unidades = resumo.get("total_unidades", 0)
    unidades_ok = resumo.get("unidades_ok", 0)
    unidades_sem_fatura = resumo.get("unidades_sem_fatura", 0)
    usinas_sem_fatura = resumo.get("usinas_sem_fatura", 0)
    
    # Novos campos para usinas
    total_usinas = resumo.get("total_usinas", 0)
    usinas_ok = resumo.get("usinas_ok", 0)
    
    if total_unidades == 0:
        return "Não há unidades consumidoras na lista para validar."
        
    # Percentual de unidades que estão corretas
    percentual_ok = (unidades_ok / total_unidades) * 100 if total_unidades > 0 else 0
    
    # Percentual de usinas que estão corretas
    percentual_usinas_ok = (usinas_ok / total_usinas) * 100 if total_usinas > 0 else 0
    
    # Determina o status geral da validação
    if percentual_ok == 100 and percentual_usinas_ok == 100 and unidades_sem_fatura == 0 and usinas_sem_fatura == 0:
        mensagem = "Validação concluída com sucesso. Todas as unidades receberam a energia prevista, todas as usinas geraram conforme esperado, e todas as UCs e usinas possuem faturas."
    elif percentual_ok >= 90 and percentual_usinas_ok >= 90:
        mensagem = f"Validação apresenta boa distribuição de energia ({percentual_ok:.1f}% das UCs receberam energia conforme previsto e {percentual_usinas_ok:.1f}% das usinas geraram conforme esperado)"
        if unidades_sem_fatura > 0 or usinas_sem_fatura > 0:
            mensagem += f", porém existem {unidades_sem_fatura} UCs e {usinas_sem_fatura} usinas sem faturas."
    elif percentual_ok >= 70 and percentual_usinas_ok >= 70:
        mensagem = f"Validação apresenta distribuição razoável ({percentual_ok:.1f}% das UCs receberam energia conforme previsto e {percentual_usinas_ok:.1f}% das usinas geraram conforme esperado)"
        if unidades_sem_fatura > 0 or usinas_sem_fatura > 0:
            mensagem += f". Atenção: {unidades_sem_fatura} UCs e {usinas_sem_fatura} usinas sem faturas."
    else:
        if percentual_ok < 70 and percentual_usinas_ok < 70:
            mensagem = f"Validação apresenta problemas significativos. Apenas {percentual_ok:.1f}% das UCs receberam energia conforme previsto e apenas {percentual_usinas_ok:.1f}% das usinas geraram conforme esperado"
        elif percentual_ok < 70:
            mensagem = f"Validação apresenta problemas na distribuição de energia. Apenas {percentual_ok:.1f}% das UCs receberam energia conforme previsto, embora {percentual_usinas_ok:.1f}% das usinas tenham gerado conforme esperado"
        else:
            mensagem = f"Validação apresenta problemas na geração de energia. Apenas {percentual_usinas_ok:.1f}% das usinas geraram conforme esperado, embora {percentual_ok:.1f}% das UCs tenham recebido energia conforme previsto"
            
        if unidades_sem_fatura > 0 or usinas_sem_fatura > 0:
            mensagem += f" e existem {unidades_sem_fatura} UCs e {usinas_sem_fatura} usinas sem faturas."
            
    return mensagem

@router.post("/validar_distribuicao/", auth=JWTAuth(), tags=["Validação de Beneficiárias"])
@user_roles_required("AD")
def validar_distribuicao(request, payload: ValidarDistribuicaoSchema):
    """
    Valida a distribuição de energia para uma lista de beneficiárias específica.
    Verifica:
    1. Se as unidades consumidoras na lista receberam a energia prevista
    2. Se todas as unidades consumidoras na lista têm faturas
    3. Se todas as usinas na lista têm faturas
    4. Se as usinas geraram energia conforme o esperado
    
    Args:
        request: Requisição HTTP
        payload: Dados para validação
        
    Returns:
        JsonResponse com o resultado da validação
    """
    
    resultado = Relatorios_Services.validar_distribuicao(
        lista_id=payload.lista_id,
        referencia=payload.referencia,
        cliente_id=payload.cliente,
        distribuidora_id=payload.distribuidora,
        margem_permitida=payload.margem_permitida if payload.margem_permitida is not None else 0.10
    )
    
    # Adiciona informações sobre a lista
    try:
        lista = get_object_or_404(ListaBeneficiarias, id=payload.lista_id)
        
        # Adiciona informações da lista ao resultado
        resultado["lista_info"] = {
            "id": lista.id,
            "nome": lista.nome,
            "total_consumidores": lista.consumidores.count(),
            "total_usinas": lista.geradores.count(),
            "consumo_total": float(lista.consumo_total),
            "geracao_total": float(lista.geracao_total),
            "referencia_lista": lista.referencia.strftime('%Y-%m-%d')
        }
        
    except ListaBeneficiarias.DoesNotExist:
        resultado["lista_info"] = {"erro": "Lista não encontrada"}
    
    return {
        "status": "success", 
        "resultado": resultado,
        "resumo_validacao": {
            "total_unidades": resultado["resumo"]["total_unidades"],
            "unidades_ok": resultado["resumo"]["unidades_ok"],
            "percentual_ok": round((resultado["resumo"]["unidades_ok"] / max(resultado["resumo"]["total_unidades"], 1)) * 100, 2),
            "unidades_sem_fatura": resultado["resumo"]["unidades_sem_fatura"],
            "total_usinas": resultado["resumo"]["total_usinas"],
            "usinas_ok": resultado["resumo"]["usinas_ok"],
            "percentual_usinas_ok": round((resultado["resumo"]["usinas_ok"] / max(resultado["resumo"]["total_usinas"], 1)) * 100, 2),
            "usinas_sem_fatura": resultado["resumo"]["usinas_sem_fatura"],
            "total_esperado_kwh": resultado["resumo"]["total_esperado_kwh"],
            "total_compensado_kwh": resultado["resumo"]["total_compensado_kwh"],
            "total_gerado_esperado_kwh": resultado["resumo"]["total_gerado_esperado_kwh"],
            "total_gerado_efetivo_kwh": resultado["resumo"]["total_gerado_efetivo_kwh"],
            "mensagem": _gerar_mensagem_resumo(resultado)
        }
    }

@router.post("/salvar_validacao/", auth=JWTAuth(), tags=["Validação de Beneficiárias"], response={201: dict, 400: dict})
@user_roles_required("AD")
def salvar_validacao(request, payload: SalvarValidacaoSchema):
    """
    Salva o resultado da validação de distribuição de energia para consulta futura.
    
    Args:
        request: Requisição HTTP
        payload: Dados para validação
        
    Returns:
        JsonResponse com mensagem de sucesso ou erro
    """
    try:
        # Obtém o administrador autenticado
        administrador = get_object_or_404(Administrador, user_id=request.auth.id)
        organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
        
        # Busca a lista de beneficiárias
        lista = get_object_or_404(
            ListaBeneficiarias,
            id=payload.lista_id,
            cliente__organizacao=organizacao
        )
        
        # Busca o cliente e verifica se está associado ao administrador
        cliente = get_object_or_404(Cliente, user_id=payload.cliente)
        if cliente.organizacao_id != organizacao.id:
            return JsonResponse({
                "error": "O cliente fornecido não está associado ao administrador atual"
            }, status=403)
            
        # Busca a distribuidora (usando Cliente_Distribuidora como intermediário)
        cliente_distribuidora = get_object_or_404(
            Cliente_Distribuidora, 
            id=payload.distribuidora,
            cliente=cliente
        )
        distribuidora_id = cliente_distribuidora.distribuidora.distribuidora.id
        
        # Cria um snapshot dos dados da lista no momento da validação
        snapshot = {
            "nome": lista.nome,
            "cliente": lista.cliente.user_id,
            "distribuidora": distribuidora_id,
            "consumo_total": str(lista.consumo_total),
            "geracao_total": str(lista.geracao_total),
            "referencia": lista.referencia.strftime('%Y-%m-%d'),
            "consumidores": [
                {
                    "id": c.consumidor.user_id,
                    "nome": c.consumidor.user.first_name,
                    "username": c.consumidor.user.username,
                    "energia_destinada": str(c.energia_destinada),
                    "percentual": str(c.percentual)
                }
                for c in lista.consumidores.select_related('consumidor__user').all()
            ],
            "geradores": [
                {
                    "id": g.usina.id,
                    "nome": g.usina.nome,
                    "energia_gerada": str(g.energia_gerada)
                }
                for g in lista.geradores.select_related('usina').all()
            ]
        }
        
        # Define a margem de erro
        margem_permitida = payload.margem_permitida if hasattr(payload, 'margem_permitida') else 0.10
        
        # Executa validação da distribuição
        resultado = Relatorios_Services.validar_distribuicao(
            lista_id=payload.lista_id,
            referencia=payload.referencia,
            cliente_id=payload.cliente,
            distribuidora_id=payload.distribuidora,
            margem_permitida=margem_permitida
        )
        
        # Salva o resultado da validação
        validacao, created = ValidacaoDistribuicao.objects.update_or_create(
            lista=lista,
            referencia=payload.referencia,
            defaults={
                'resultado': resultado,
                'snapshot_lista': snapshot,
                'margem_permitida': margem_permitida
            }
        )
        
        return JsonResponse({
            "message": "Validação salva com sucesso",
            "id": validacao.id,
            "created": created
        }, status=201)
        
    except ListaBeneficiarias.DoesNotExist:
        return JsonResponse({"error": "Lista de beneficiárias não encontrada"}, status=404)
    except Cliente.DoesNotExist:
        return JsonResponse({"error": "Cliente não encontrado"}, status=404)
    except Cliente_Distribuidora.DoesNotExist:
        return JsonResponse({"error": "Relação cliente-distribuidora não encontrada"}, status=404)
    except Exception as e:
        return JsonResponse({"error": f"Erro ao salvar validação: {str(e)}"}, status=500)

@router.post(
    "/referencias_sem_validacao/", 
    auth=JWTAuth(), 
    tags=["Validação de Beneficiárias"],
    response=ReferenciasFaturasResponse
)
@user_roles_required("AD")
def referencias_sem_validacao(request, payload: ReferenciasSemValidacaoSchema):
    """
    Lista as referências de faturas disponíveis para um cliente e distribuidora específicos
    que ainda não possuem validações salvas para a lista de beneficiárias informada.
    
    Args:
        request: Requisição HTTP
        payload: Dados para busca de referências
        
    Returns:
        Lista de referências disponíveis para validação
    """
    try:
        # Obtém o administrador autenticado
        administrador = get_object_or_404(Administrador, user_id=request.auth.id)
        organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
        
        # Busca a lista de beneficiárias
        lista = get_object_or_404(
            ListaBeneficiarias,
            id=payload.lista_id,
            cliente__organizacao=organizacao
        )
        
        # Busca o cliente e verifica se está associado ao administrador
        cliente = get_object_or_404(Cliente, user_id=payload.cliente)
        if cliente.organizacao_id != organizacao.id:
            return JsonResponse({
                "error": "O cliente fornecido não está associado ao administrador atual"
            }, status=403)
            
        # Busca a distribuidora (usando Cliente_Distribuidora como intermediário)
        cliente_distribuidora = get_object_or_404(
            Cliente_Distribuidora, 
            id=payload.distribuidora
        )
        distribuidora_id = cliente_distribuidora.distribuidora.distribuidora.id
        
        # Obtém todas as referências de faturas disponíveis para este cliente/distribuidora
        referencias_faturas = Fatura.referencias_por_distribuidora(
            cliente_id=payload.cliente,
            distribuidora_id=distribuidora_id
        )
        
        # Obtém as referências que já possuem validações salvas para esta lista
        referencias_validadas = ValidacaoDistribuicao.objects.filter(
            lista=lista
        ).values_list('referencia', flat=True)
        
        # Converte as datas para strings no formato YYYY-MM-DD para facilitar a comparação
        referencias_validadas_str = [ref.strftime('%Y-%m-%d') for ref in referencias_validadas]
        
        # Filtra apenas as referências que não possuem validações
        referencias_sem_validacao = [
            ref if isinstance(ref, str) else ref.strftime('%Y-%m-%d')
            for ref in referencias_faturas 
            if (ref if isinstance(ref, str) else ref.strftime('%Y-%m-%d')) not in referencias_validadas_str
        ]
        
        return {"referencias": referencias_sem_validacao}
        
    except ListaBeneficiarias.DoesNotExist:
        return JsonResponse({"error": "Lista de beneficiárias não encontrada"}, status=404)
    except Cliente.DoesNotExist:
        return JsonResponse({"error": "Cliente não encontrado"}, status=404)
    except Cliente_Distribuidora.DoesNotExist:
        return JsonResponse({"error": "Relação cliente-distribuidora não encontrada"}, status=404)
    except Exception as e:
        return JsonResponse({"error": f"Erro ao buscar referências: {str(e)}"}, status=500)

@router.post(
    "/referencias_sem_validacao_multiplas/", 
    auth=JWTAuth(), 
    tags=["Validação de Beneficiárias"],
    response=ReferenciasFaturasResponse
)
@user_roles_required("AD")
def referencias_sem_validacao_multiplas(request, payload: ReferenciasSemValidacaoMultiplasSchema):
    """
    Lista as referências de faturas disponíveis para um cliente e distribuidora específicos
    para validação múltipla de listas de beneficiárias.
    
    Args:
        request: Requisição HTTP
        payload: Dados para busca de referências
        
    Returns:
        Lista de referências disponíveis para validação
    """
    try:
        # Obtém o administrador autenticado
        administrador = get_object_or_404(Administrador, user_id=request.auth.id)
        organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
        
        # Busca o cliente e verifica se está associado ao administrador
        cliente = get_object_or_404(Cliente, user_id=payload.cliente)
        if cliente.organizacao_id != organizacao.id:
            return JsonResponse({
                "error": "O cliente fornecido não está associado ao administrador atual"
            }, status=403)
            
        # Busca a distribuidora (usando Cliente_Distribuidora como intermediário)
        cliente_distribuidora = get_object_or_404(
            Cliente_Distribuidora, 
            id=payload.distribuidora
        )
        distribuidora_id = cliente_distribuidora.distribuidora.distribuidora.id
        
        # Obtém todas as referências de faturas disponíveis para este cliente/distribuidora
        referencias_faturas = Fatura.referencias_por_distribuidora(
            cliente_id=payload.cliente,
            distribuidora_id=distribuidora_id
        )
        
        # Busca todas as listas ativas para este cliente/distribuidora
        listas_ativas = ListaBeneficiarias.objects.filter(
            cliente=cliente,
            distribuidora_id=distribuidora_id,
            ativo=True
        )
        
        # Obtém as referências que já possuem validações salvas para qualquer lista ativa
        referencias_validadas = ValidacaoDistribuicao.objects.filter(
            lista__in=listas_ativas
        ).values_list('referencia', flat=True)
        
        # Converte as datas para strings no formato YYYY-MM-DD para facilitar a comparação
        referencias_validadas_str = [ref.strftime('%Y-%m-%d') for ref in referencias_validadas]
        
        # Filtra apenas as referências que não possuem validações para nenhuma lista ativa
        referencias_sem_validacao = [
            ref if isinstance(ref, str) else ref.strftime('%Y-%m-%d')
            for ref in referencias_faturas 
            if (ref if isinstance(ref, str) else ref.strftime('%Y-%m-%d')) not in referencias_validadas_str
        ]
        
        return {"referencias": referencias_sem_validacao}
        
    except Cliente.DoesNotExist:
        return JsonResponse({"error": "Cliente não encontrado"}, status=404)
    except Cliente_Distribuidora.DoesNotExist:
        return JsonResponse({"error": "Relação cliente-distribuidora não encontrada"}, status=404)
    except Exception as e:
        return JsonResponse({"error": f"Erro ao buscar referências: {str(e)}"}, status=500)

@router.get(
    "/listar_validacoes/{lista_id}/",
    response=ValidacaoListaResponse,
    auth=JWTAuth(),
    tags=["Validação de Beneficiárias"]
)
@user_roles_required('AD')
def listar_validacoes(
    request,
    lista_id: int,
    page: int = 1,
    page_size: int = 10
):
    """
    Lista todas as validações salvas para uma lista de beneficiárias específica.
    
    Args:
        request: Requisição HTTP
        lista_id: ID da lista de beneficiárias
        page: Número da página para paginação
        page_size: Tamanho da página
        
    Returns:
        Lista paginada de validações salvas
    """
    try:
        # Obtém o administrador autenticado
        administrador = get_object_or_404(Administrador, user_id=request.auth.id)
        organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
        
        # Busca a lista de beneficiárias
        lista = get_object_or_404(
            ListaBeneficiarias,
            id=lista_id,
            cliente__organizacao=organizacao
        )
        
        # Filtra as validações desta lista
        query = ValidacaoDistribuicao.objects.filter(
            lista=lista
        ).select_related('lista')
        
        # Paginação
        paginator = Paginator(query, page_size)
        page_obj = paginator.get_page(page)
        
        # Monta a resposta
        response = {
            "total_items": paginator.count,
            "total_pages": paginator.num_pages,
            "current_page": page,
            "page_size": page_size,
            "items": [
                {
                    "id": validacao.id,
                    "lista_id": validacao.lista.id,
                    "lista_nome": validacao.lista.nome,
                    "referencia": validacao.referencia.strftime('%Y-%m-%d'),
                    "data_validacao": validacao.data_validacao.strftime('%Y-%m-%d %H:%M:%S'),
                    "margem_permitida": float(validacao.margem_permitida),
                    "total_unidades": validacao.total_unidades,
                    "unidades_ok": validacao.unidades_ok,
                    "unidades_nok": validacao.unidades_nok,
                    "percentual_acerto": str(validacao.percentual_acerto),
                    "total_unidades_fatura_nao_lista": validacao.total_unidades_fatura_nao_lista,
                    "total_unidades_lista_nao_fatura": validacao.total_unidades_lista_nao_fatura,
                    "total_usinas_lista_sem_fatura": validacao.total_usinas_lista_sem_fatura,
                    "total_usinas_fatura_nao_lista": validacao.total_usinas_fatura_nao_lista
                }
                for validacao in page_obj
            ]
        }
        
        return response
        
    except ListaBeneficiarias.DoesNotExist:
        return JsonResponse({"error": "Lista de beneficiárias não encontrada"}, status=404)
    except Exception as e:
        return JsonResponse({"error": f"Erro ao listar validações: {str(e)}"}, status=500)

@router.get(
    "/detalhe_validacao/{validacao_id}/",
    auth=JWTAuth(),
    tags=["Validação de Beneficiárias"]
)
@user_roles_required('AD')
def detalhe_validacao(request, validacao_id: int):
    """
    Retorna os detalhes de uma validação específica.
    
    Args:
        request: Requisição HTTP
        validacao_id: ID da validação
        
    Returns:
        Detalhes da validação, incluindo o resultado completo
    """
    try:
        # Obtém o administrador autenticado
        administrador = get_object_or_404(Administrador, user_id=request.auth.id)
        organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
        # Busca a validação
        validacao = get_object_or_404(
            ValidacaoDistribuicao.objects.select_related('lista__cliente'),
            id=validacao_id,
            lista__cliente__organizacao=organizacao
        )
        
        # Monta a resposta
        response = {
            "id": validacao.id,
            "lista": {
                "id": validacao.lista.id,
                "nome": validacao.lista.nome
            },
            "referencia": validacao.referencia.strftime('%Y-%m-%d'),
            "data_validacao": validacao.data_validacao.strftime('%Y-%m-%d %H:%M:%S'),
            "margem_permitida": float(validacao.margem_permitida),
            "total_unidades": validacao.total_unidades,
            "unidades_ok": validacao.unidades_ok,
            "unidades_nok": validacao.unidades_nok,
            "percentual_acerto": str(validacao.percentual_acerto),
            # Novas estatísticas
            "total_unidades_fatura_nao_lista": validacao.total_unidades_fatura_nao_lista,
            "total_unidades_lista_nao_fatura": validacao.total_unidades_lista_nao_fatura,
            "total_usinas_lista_sem_fatura": validacao.total_usinas_lista_sem_fatura,
            "total_usinas_fatura_nao_lista": validacao.total_usinas_fatura_nao_lista,
            "resultado": validacao.resultado,
            "snapshot_lista": validacao.snapshot_lista
        }
        
        return response
        
    except ValidacaoDistribuicao.DoesNotExist:
        return JsonResponse({"error": "Validação não encontrada"}, status=404)
    except Exception as e:
        return JsonResponse({"error": f"Erro ao buscar detalhes da validação: {str(e)}"}, status=500)

@router.delete(
    "/excluir_lista_beneficiarias/{lista_id}",
    auth=JWTAuth(),
    tags=["Lista de Beneficiárias"]
)
@user_roles_required('AD')
def excluir_lista_beneficiarias(request, lista_id: int):
    """
    Exclui uma lista de beneficiárias específica.
    
    Args:
        request: Requisição HTTP
        lista_id: ID da lista a ser excluída
        
    Returns:
        JsonResponse com mensagem de sucesso ou erro
    """
    try:
        # Obtém o administrador autenticado
        administrador = get_object_or_404(Administrador, user_id=request.auth.id)
        organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
        
        # Busca a lista de beneficiárias
        lista = get_object_or_404(
            ListaBeneficiarias,
            id=lista_id,
            cliente__organizacao=organizacao
        )
        
        # Exclui a lista
        lista.delete()
        
        return JsonResponse(
            {"message": "Lista de beneficiárias excluída com sucesso"},
            status=200
        )
        
    except ListaBeneficiarias.DoesNotExist:
        return JsonResponse(
            {"error": "Lista de beneficiárias não encontrada"},
            status=404
        )
    except Exception as e:
        return JsonResponse(
            {"error": f"Erro ao excluir lista de beneficiárias: {str(e)}"},
            status=500
        )

@router.patch("/editar_lista_beneficiarias/{lista_id}", auth=JWTAuth(), tags=["Lista de Beneficiárias"], response={200: dict, 400: dict, 404: dict})
@user_roles_required('AD')
def editar_lista_beneficiarias(request, lista_id: int, payload: EditarListaBeneficiariasSchema):
    try:
        with transaction.atomic():
            administrador = get_object_or_404(Administrador, user_id=request.auth.id)
            organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
            
            # Busca a lista de beneficiárias
            lista = get_object_or_404(
                ListaBeneficiarias,
                id=lista_id,
                cliente__organizacao=organizacao
            )

            print('lista', lista)
            
            # Busca cliente e distribuidora
            cliente = get_object_or_404(Cliente, user_id=payload.cliente)
            print('cliente', cliente)
            # Verifica se o cliente está associado a organização
            if cliente.organizacao_id != organizacao.id:   
                return JsonResponse({
                    "error": "O cliente fornecido não está associado ao administrador atual"
                }, status=403)
                
            # Busca a distribuidora (usando Cliente_Distribuidora como intermediário)
            relacao_distribuidora = get_object_or_404(
                Cliente_Distribuidora,
                cliente=cliente,
                distribuidora_id=payload.distribuidora
            )
            print('relacao_distribuidora', relacao_distribuidora)
            distribuidora = get_object_or_404(
                Distribuidora,
                id=relacao_distribuidora.distribuidora.distribuidora.id
            )
            print('distribuidora', distribuidora)
            # Atualiza os dados básicos da lista
            lista.nome = payload.nome_lista
            lista.cliente = cliente
            lista.distribuidora = distribuidora
            lista.consumo_total = payload.consumo_total
            lista.consumo_total_corrigido = payload.consumo_total_corrigido
            lista.geracao_total = payload.geracao_total
            lista.referencia = payload.referencia
            if payload.ativo is not None:
                lista.ativo = payload.ativo
            lista.save()
            
            # Remove os consumidores e usinas existentes
            ConsumidoresListaBeneficiarias.objects.filter(lista=lista).delete()
            UsinasListaBeneficiarias.objects.filter(lista=lista).delete()
            
            # Adiciona os novos consumidores
            consumidores_objs = []
            for consumidor in payload.consumidores:
                try:
                    unidade_consumidora = get_object_or_404(
                        UnidadeConsumidora,
                        user__username=consumidor.uc
                    )
                except Exception as e:
                    raise
                if lista.unidade_consumidora_em_uso(unidade_consumidora.user_id):
                    raise ValueError(f"A unidade consumidora {unidade_consumidora.user.username} já está em outra lista ativa.")
                consumidores_objs.append(
                    ConsumidoresListaBeneficiarias(
                        lista=lista,
                        consumidor=unidade_consumidora,
                        energia_destinada=consumidor.consumo_corrigido,
                        percentual=consumidor.percentual_alocacao,
                        fator_ajuste=consumidor.fator_ajuste,
                        energia_acumulada=consumidor.energia_acumulada,
                        fator_ajuste_acumulo=consumidor.fator_ajuste_acumulo,
                        consumo_corrigido=consumidor.consumo_corrigido,
                        consumo_medio=consumidor.consumo_medio
                    )
                )

            ConsumidoresListaBeneficiarias.objects.bulk_create(consumidores_objs)
            
            # Adiciona as novas usinas
            usinas_objs = []
            for usina_data in payload.usinas:
                usina_id = usina_data.id  # Não precisa mais converter para int
                
                # Verifica se a usina existe
                usina = get_object_or_404(
                    Usinas,
                    id=usina_id
                )
                
                # Verifica se já está em outra lista ativa
                if lista.usina_em_uso(usina.id):
                    raise ValueError(f"A usina {usina.nome} já está em outra lista ativa.")

                usinas_objs.append(
                    UsinasListaBeneficiarias(
                        lista=lista,
                        usina=usina
                    )
                )

            UsinasListaBeneficiarias.objects.bulk_create(usinas_objs)
            
            return JsonResponse({
                "message": "Lista de beneficiárias atualizada com sucesso",
                "lista_id": lista.id
            }, status=200)
            
    except ListaBeneficiarias.DoesNotExist:
        return JsonResponse({"error": "Lista de beneficiárias não encontrada"}, status=404)
    except Cliente.DoesNotExist:
        return JsonResponse({"error": "Cliente não encontrado"}, status=404)
    except Cliente_Distribuidora.DoesNotExist:
        return JsonResponse({"error": "Relação cliente-distribuidora não encontrada"}, status=404)
    except Distribuidora.DoesNotExist:
        return JsonResponse({"error": "Distribuidora não encontrada"}, status=404)
    except ValueError as e:
        return JsonResponse({"error": str(e)}, status=400)
    except Exception as e:
        return JsonResponse({"error": f"Erro ao atualizar lista de beneficiárias: {str(e)}"}, status=500)

@router.get(
    "/listar_listas_beneficiarias/",
    auth=JWTAuth(),
    tags=["Lista de Beneficiárias"],
    response=ListaBeneficiariasResponse
)
@user_roles_required('AD')
def listar_listas_beneficiarias(
    request, 
    page: int = 1, 
    page_size: int = 10,
    nome: str = None,
    cliente: int = None,
    distribuidora: int = None,
    referencia_inicio: date = None,
    referencia_fim: date = None
):
    """
    Lista todas as listas de beneficiárias do administrador com filtros opcionais.
    """
    try:
        # Obtém o administrador autenticado
        administrador = get_object_or_404(Administrador, user_id=request.auth.id)
        organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
        
        # Query base com select_related para evitar consultas N+1
        query = ListaBeneficiarias.objects.select_related(
            'cliente', 'cliente__user', 'distribuidora'
        ).filter(cliente__organizacao=organizacao)
        
        # Aplicar filtros
        if nome:
            query = query.filter(nome__icontains=nome)
            
        if cliente:
            # Buscar o objeto Cliente pelo user_id
            cliente_obj = get_object_or_404(Cliente, user_id=cliente)
            query = query.filter(cliente=cliente_obj)
            
        if distribuidora:
            query = query.filter(distribuidora_id=distribuidora)
            
        if referencia_inicio:
            query = query.filter(referencia__gte=referencia_inicio)
            
        if referencia_fim:
            query = query.filter(referencia__lte=referencia_fim)
        
        # Ordenação corrigida - usar data_criacao em vez de created_at
        query = query.order_by('-data_criacao')
        
        # Paginação
        paginator = Paginator(query, page_size)
        page_obj = paginator.get_page(page)
        
        # Monta a resposta corrigida - usar dados da ListaBeneficiarias
        response = {
            "total_items": paginator.count,
            "total_pages": paginator.num_pages,
            "current_page": page,
            "page_size": page_size,
            "items": [
                {
                    "id": lista.id,
                    "nome": lista.nome or f"Lista {lista.id}",
                    "cliente": {
                        "id": lista.cliente.user.id,
                        "nome": f"{lista.cliente.user.first_name} {lista.cliente.user.last_name}".strip()
                    },
                    "distribuidora": {
                        "id": lista.distribuidora.id,
                        "nome": lista.distribuidora.nome
                    },
                    "data_criacao": lista.data_criacao.strftime('%Y-%m-%d %H:%M:%S'),
                    "data_atualizacao": lista.data_atualizacao.isoformat() if lista.data_atualizacao else None,
                    "referencia": lista.referencia.strftime('%Y-%m-%d'),
                    "consumo_total": str(lista.consumo_total),
                    "geracao_total": str(lista.geracao_total),
                    "ativo": lista.ativo,
                    "tem_problemas": lista.tem_problemas(),
                    "total_problemas": len(lista.get_unidades_com_problema())
                }
                for lista in page_obj
            ]
        }
        
        return response
        
    except Administrador.DoesNotExist:
        return JsonResponse({"error": "Administrador não encontrado"}, status=404)
    except Cliente.DoesNotExist:
        return JsonResponse({"error": "Cliente não encontrado"}, status=404)
    except Exception as e:
        return JsonResponse({"error": f"Erro ao listar listas de beneficiárias: {str(e)}"}, status=500)

@router.post("/verificar_inconsistencias_listas/", auth=JWTAuth(), tags=["Validação de Beneficiárias"])
@user_roles_required("AD")
def verificar_inconsistencias_listas(request, payload: ReferenciaClienteSchema):
    """
    Verifica inconsistências em todas as listas de beneficiárias ativas para um cliente e uma distribuidora.
    Identifica:
    - Unidades consumidoras que estão nas listas mas não têm faturas
    - Unidades consumidoras que têm faturas mas não estão em nenhuma lista
    - Usinas que estão nas listas mas não têm faturas
    - Usinas que têm faturas mas não estão em nenhuma lista
    
    Args:
        request: Requisição HTTP
        payload: Dados contendo cliente_id e distribuidora_id
        
    Returns:
        JsonResponse com as inconsistências encontradas
    """
    try:
        cliente_id = payload.cliente
        cliente = get_object_or_404(Cliente, user_id=cliente_id)
        
        # Busca a distribuidora (usando Cliente_Distribuidora)
        cliente_distribuidora = get_object_or_404(
            Cliente_Distribuidora,
            cliente=cliente,
            distribuidora=payload.distribuidora
        )
        distribuidora_id = cliente_distribuidora.distribuidora.distribuidora.id
        
        # Busca referências disponíveis
        referencias = Fatura.referencias_por_distribuidora(
            cliente_id=cliente_id,
            distribuidora_id=distribuidora_id
        )
        
        if not referencias:
            return JsonResponse({"error": "Nenhuma referência encontrada para este cliente e distribuidora"}, status=404)
        
        # Pega a referência mais recente
        referencia_atual = referencias[0] if isinstance(referencias[0], date) else datetime.strptime(referencias[0], "%Y-%m-%d").date()
        
        # 1. Busca todas as listas ativas para este cliente
        listas_ativas = ListaBeneficiarias.objects.filter(
            cliente=cliente,
            distribuidora_id=distribuidora_id,
            ativo=True
        )
        
        if not listas_ativas.exists():
            return JsonResponse({"message": "Nenhuma lista de beneficiárias ativa encontrada"}, status=404)
        
        # 2. Coleta todas as unidades consumidoras das listas
        ucs_em_listas = set()
        for lista in listas_ativas:
            consumidores = ConsumidoresListaBeneficiarias.objects.filter(
                lista=lista
            ).select_related('consumidor__user')
            
            for consumidor in consumidores:
                ucs_em_listas.add(consumidor.consumidor.user.username)
        
        # 3. Coleta todas as usinas das listas
        usinas_em_listas = set()
        for lista in listas_ativas:
            usinas = UsinasListaBeneficiarias.objects.filter(
                lista=lista
            ).select_related('usina')
            
            for usina in usinas:
                usinas_em_listas.add(usina.usina.uc)
        
        # 4. Busca todas as unidades consumidoras com faturas para a referência
        faturas_ucs = Fatura.objects.filter(
            referencia=referencia_atual,
            distribuidora_id=distribuidora_id,
            unidade_consumidora__cliente_id=cliente_id,
            tipo_fatura='CONSUMO'
        ).values_list('uc', flat=True)
        
        ucs_com_faturas = set(faturas_ucs)
        
        # 5. Busca todas as usinas com faturas para a referência
        faturas_usinas = Fatura.objects.filter(
            referencia=referencia_atual,
            distribuidora_id=distribuidora_id,
            usina__cliente_id=cliente_id,
            tipo_fatura='GERACAO'
        ).values_list('uc', flat=True)
        
        usinas_com_faturas = set(faturas_usinas)
        
        # 6. Identifica as inconsistências
        ucs_em_listas_sem_faturas = ucs_em_listas.difference(ucs_com_faturas)
        ucs_com_faturas_nao_em_listas = ucs_com_faturas.difference(ucs_em_listas)
        usinas_em_listas_sem_faturas = usinas_em_listas.difference(usinas_com_faturas)
        usinas_com_faturas_nao_em_listas = usinas_com_faturas.difference(usinas_em_listas)
        
        # Obter detalhes para as UCs e usinas inconsistentes
        ucs_em_listas_sem_faturas_detalhes = []
        for uc in ucs_em_listas_sem_faturas:
            try:
                unidade = UnidadeConsumidora.objects.get(user__username=uc)
                # Encontrar em quais listas esta UC está
                listas_da_uc = []
                for lista in listas_ativas:
                    if lista.consumidores.filter(consumidor=unidade).exists():
                        listas_da_uc.append({"id": lista.id, "nome": lista.nome})
                
                ucs_em_listas_sem_faturas_detalhes.append({
                    "uc": uc,
                    "nome": unidade.user.first_name,
                    "listas": listas_da_uc
                })
            except UnidadeConsumidora.DoesNotExist:
                pass  # Ignora UCs que não existem mais
        
        usinas_em_listas_sem_faturas_detalhes = []
        for uc in usinas_em_listas_sem_faturas:
            try:
                usina = Usinas.objects.get(uc=uc)
                # Encontrar em quais listas esta usina está
                listas_da_usina = []
                for lista in listas_ativas:
                    if lista.geradores.filter(usina=usina).exists():
                        listas_da_usina.append({"id": lista.id, "nome": lista.nome})
                
                usinas_em_listas_sem_faturas_detalhes.append({
                    "uc": uc,
                    "nome": usina.nome,
                    "listas": listas_da_usina
                })
            except Usinas.DoesNotExist:
                pass  # Ignora usinas que não existem mais
                    
        # Obter detalhes das UCs com faturas não em listas
        ucs_com_faturas_nao_em_listas_detalhes = []
        for uc in ucs_com_faturas_nao_em_listas:
            try:
                unidade = UnidadeConsumidora.objects.get(user__username=uc)
                ucs_com_faturas_nao_em_listas_detalhes.append({
                    "uc": uc,
                    "nome": unidade.user.first_name
                })
            except UnidadeConsumidora.DoesNotExist:
                pass  # Ignora UCs que não existem mais
                    
        # Obter detalhes das usinas com faturas não em listas
        usinas_com_faturas_nao_em_listas_detalhes = []
        for uc in usinas_com_faturas_nao_em_listas:
            try:
                usina = Usinas.objects.get(uc=uc)
                usinas_com_faturas_nao_em_listas_detalhes.append({
                    "uc": uc,
                    "nome": usina.nome
                })
            except Usinas.DoesNotExist:
                pass  # Ignora usinas que não existem mais
        
        # 8. Montar resposta
        result = {
            "cliente_id": cliente_id,
            "distribuidora_id": distribuidora_id,
            "referencia": referencia_atual.strftime('%Y-%m-%d') if isinstance(referencia_atual, date) else referencia_atual,
            "listas_analisadas": listas_ativas.count(),
            "inconsistencias": {
                "unidades_consumidoras": {
                    "em_listas_sem_faturas": {
                        "total": len(ucs_em_listas_sem_faturas),
                        "items": ucs_em_listas_sem_faturas_detalhes
                    },
                    "com_faturas_fora_listas": {
                        "total": len(ucs_com_faturas_nao_em_listas),
                        "items": ucs_com_faturas_nao_em_listas_detalhes
                    }
                },
                "usinas": {
                    "em_listas_sem_faturas": {
                        "total": len(usinas_em_listas_sem_faturas),
                        "items": usinas_em_listas_sem_faturas_detalhes
                    },
                    "com_faturas_fora_listas": {
                        "total": len(usinas_com_faturas_nao_em_listas),
                        "items": usinas_com_faturas_nao_em_listas_detalhes
                    }
                }
            }
        }
        
        return JsonResponse(result)
        
    except Cliente.DoesNotExist:
        return JsonResponse({"error": "Cliente não encontrado"}, status=404)
    except Cliente_Distribuidora.DoesNotExist:
        return JsonResponse({"error": "Relação cliente-distribuidora não encontrada"}, status=404)
    except Exception as e:
        return JsonResponse({"error": f"Erro ao verificar inconsistências: {str(e)}"}, status=500)

@router.post("/verificar_inconsistencias_por_referencia/", auth=JWTAuth(), tags=["Validação de Beneficiárias"])
@user_roles_required("AD")
def verificar_inconsistencias_por_referencia(request, payload: RelatorioDowloadSchema):
    """
    Verifica inconsistências em todas as listas de beneficiárias ativas para um cliente, 
    distribuidora e referência específica.
    
    Args:
        request: Requisição HTTP
        payload: Dados contendo cliente_id, distribuidora_id e referência específica
        
    Returns:
        JsonResponse com as inconsistências encontradas
    """
    try:
        cliente_id = payload.cliente
        cliente = get_object_or_404(Cliente, user_id=cliente_id)
        
        # Busca a distribuidora (usando Cliente_Distribuidora)
        cliente_distribuidora = get_object_or_404(
            Cliente_Distribuidora,
            cliente=cliente,
            distribuidora=payload.distribuidora
        )
        distribuidora_id = cliente_distribuidora.distribuidora.distribuidora.id
        
        # Usa a referência específica fornecida
        referencia_atual = payload.referencia
        
        # 1. Busca todas as listas ativas para este cliente
        listas_ativas = ListaBeneficiarias.objects.filter(
            cliente=cliente,
            distribuidora_id=distribuidora_id,
            ativo=True
        )
        
        if not listas_ativas.exists():
            return JsonResponse({"message": "Nenhuma lista de beneficiárias ativa encontrada"}, status=404)
        
        # 2. Coleta todas as unidades consumidoras das listas
        ucs_em_listas = set()
        listas_por_uc = {}
        for lista in listas_ativas:
            consumidores = ConsumidoresListaBeneficiarias.objects.filter(
                lista=lista
            ).select_related('consumidor__user')
            
            for consumidor in consumidores:
                uc = consumidor.consumidor.user.username
                ucs_em_listas.add(uc)
                # Adiciona a UC ao dicionário de listas por UC
                if uc not in listas_por_uc:
                    listas_por_uc[uc] = []
                listas_por_uc[uc].append(lista.nome)
        
        # 3. Coleta todas as usinas das listas
        usinas_em_listas = set()
        listas_por_usina = {}
        for lista in listas_ativas:
            usinas = UsinasListaBeneficiarias.objects.filter(
                lista=lista
            ).select_related('usina')
            
            for usina in usinas:
                uc = usina.usina.uc
                usinas_em_listas.add(uc)
                # Adiciona a usina ao dicionário de listas por usina
                if uc not in listas_por_usina:
                    listas_por_usina[uc] = []
                listas_por_usina[uc].append(lista.nome)
        
        # 4. Busca todas as unidades consumidoras com faturas para a referência
        faturas_ucs = Fatura.objects.filter(
            referencia=referencia_atual,
            distribuidora_id=distribuidora_id,
            unidade_consumidora__cliente_id=cliente_id,
            tipo_fatura='CONSUMO'
        ).values_list('uc', flat=True)
        
        ucs_com_faturas = set(faturas_ucs)
        
        # 5. Busca todas as usinas com faturas para a referência
        faturas_usinas = Fatura.objects.filter(
            referencia=referencia_atual,
            distribuidora_id=distribuidora_id,
            usina__cliente_id=cliente_id,
            tipo_fatura='GERACAO'
        ).values_list('uc', flat=True)
        
        usinas_com_faturas = set(faturas_usinas)
        
        # 6. Identifica as inconsistências
        ucs_em_listas_sem_faturas = ucs_em_listas - ucs_com_faturas
        ucs_com_faturas_fora_listas = ucs_com_faturas - ucs_em_listas
        
        usinas_em_listas_sem_faturas = usinas_em_listas - usinas_com_faturas
        usinas_com_faturas_fora_listas = usinas_com_faturas - usinas_em_listas
        
        # 7. Busca nomes para exibição mais amigável
        ucs_em_listas_sem_faturas_info = []
        for uc in ucs_em_listas_sem_faturas:
            try:
                unidade = UnidadeConsumidora.objects.get(
                    user__username=uc, 
                    cliente_id=cliente_id
                )
                ucs_em_listas_sem_faturas_info.append({
                    "uc": uc,
                    "nome": unidade.user.first_name,
                    "listas": listas_por_uc.get(uc, [])
                })
            except UnidadeConsumidora.DoesNotExist:
                ucs_em_listas_sem_faturas_info.append({
                    "uc": uc,
                    "nome": "Nome não encontrado",
                    "listas": listas_por_uc.get(uc, [])
                })
        
        ucs_com_faturas_fora_listas_info = []
        for uc in ucs_com_faturas_fora_listas:
            try:
                unidade = UnidadeConsumidora.objects.get(
                    user__username=uc, 
                    cliente_id=cliente_id
                )
                ucs_com_faturas_fora_listas_info.append({
                    "uc": uc,
                    "nome": unidade.user.first_name
                })
            except UnidadeConsumidora.DoesNotExist:
                ucs_com_faturas_fora_listas_info.append({
                    "uc": uc,
                    "nome": "Nome não encontrado"
                })
        
        usinas_em_listas_sem_faturas_info = []
        for uc in usinas_em_listas_sem_faturas:
            try:
                usina = Usinas.objects.get(
                    uc=uc, 
                    cliente_id=cliente_id
                )
                usinas_em_listas_sem_faturas_info.append({
                    "uc": uc,
                    "nome": usina.nome,
                    "listas": listas_por_usina.get(uc, [])
                })
            except Usinas.DoesNotExist:
                usinas_em_listas_sem_faturas_info.append({
                    "uc": uc,
                    "nome": "Nome não encontrado",
                    "listas": listas_por_usina.get(uc, [])
                })
        
        usinas_com_faturas_fora_listas_info = []
        for uc in usinas_com_faturas_fora_listas:
            try:
                usina = Usinas.objects.get(
                    uc=uc, 
                    cliente_id=cliente_id
                )
                usinas_com_faturas_fora_listas_info.append({
                    "uc": uc,
                    "nome": usina.nome
                })
            except Usinas.DoesNotExist:
                usinas_com_faturas_fora_listas_info.append({
                    "uc": uc,
                    "nome": "Nome não encontrado"
                })
        
        # 8. Montar resposta
        result = {
            "cliente_id": cliente_id,
            "distribuidora_id": distribuidora_id,
            "referencia": referencia_atual.strftime('%Y-%m-%d') if isinstance(referencia_atual, date) else referencia_atual,
            "listas_analisadas": listas_ativas.count(),
            "inconsistencias": {
                "unidades_consumidoras": {
                    "em_listas_sem_faturas": {
                        "total": len(ucs_em_listas_sem_faturas),
                        "items": ucs_em_listas_sem_faturas_info
                    },
                    "com_faturas_fora_listas": {
                        "total": len(ucs_com_faturas_fora_listas),
                        "items": ucs_com_faturas_fora_listas_info
                    }
                },
                "usinas": {
                    "em_listas_sem_faturas": {
                        "total": len(usinas_em_listas_sem_faturas),
                        "items": usinas_em_listas_sem_faturas_info
                    },
                    "com_faturas_fora_listas": {
                        "total": len(usinas_com_faturas_fora_listas),
                        "items": usinas_com_faturas_fora_listas_info
                    }
                }
            }
        }
        
        return JsonResponse(result)
        
    except Cliente.DoesNotExist:
        return JsonResponse({"error": "Cliente não encontrado"}, status=404)
    except Cliente_Distribuidora.DoesNotExist:
        return JsonResponse({"error": "Relação cliente-distribuidora não encontrada"}, status=404)
    except Exception as e:
        return JsonResponse({"error": f"Erro ao verificar inconsistências: {str(e)}"}, status=500)

@router.post("/verificar_inconsistencias_completa/", auth=JWTAuth(), tags=["Verificação de Inconsistências"])
@user_roles_required("AD")
def verificar_inconsistencias_completa(request, payload: StatusLiberarAcessoSchema, salvar: bool = False):
    """
    Verifica todas as inconsistências em listas de beneficiárias para um cliente e distribuidora,
    avaliando as três referências mais recentes.
    
    Args:
        request: Requisição HTTP
        payload: Dados para verificação (cliente_id, distribuidora_id)
        salvar: Se True, salva o resultado da verificação
        
    Returns:
        JsonResponse com as inconsistências encontradas
    """
    try:
        # Obtém o administrador autenticado
        administrador = get_object_or_404(Administrador, user_id=request.auth.id)
        organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
        
        # Busca o cliente e verifica se está associado ao administrador
        cliente = get_object_or_404(Cliente, user_id=payload.cliente)
        if cliente.organizacao_id != organizacao.id:
            return JsonResponse({"error": "O cliente fornecido não está associado ao administrador atual"}, status=403)
            
        # Busca a distribuidora (usando Cliente_Distribuidora como intermediário)
        cliente_distribuidora = get_object_or_404(
            Cliente_Distribuidora, 
            id=payload.distribuidora,
            cliente=cliente
        )
        distribuidora = cliente_distribuidora.distribuidora.distribuidora
        
        # Buscar as três referências mais recentes
        referencias = Fatura.referencias_por_distribuidora(
            cliente_id=payload.cliente,
            distribuidora_id=distribuidora.id
        )[:3]  # Pega as 3 mais recentes
        
        if not referencias:
            return JsonResponse({"error": "Nenhuma referência encontrada para este cliente e distribuidora"}, status=404)
        
        # Buscar todas as listas ativas de beneficiárias para este cliente
        listas_beneficiarias = ListaBeneficiarias.objects.filter(
            cliente_id=cliente.id,
            distribuidora_id=distribuidora.id,
            ativo=True
        )
        
        # Coletar UCs e usinas de todas as listas
        ucs_em_listas = set()
        usinas_em_listas = set()
        
        for lista in listas_beneficiarias:
            for consumidor in lista.consumidores.all():
                ucs_em_listas.add(consumidor.consumidor.user.username)
            
            for usina in lista.geradores.all():
                usinas_em_listas.add(usina.usina.uc)
        
        # Para cada referência, verificar UCs e usinas com faturas
        resultados_por_referencia = {}
        
        for referencia in referencias:
            # Unidades consumidoras com faturas para esta referência
            ucs_com_faturas = set(Fatura.objects.filter(
                referencia=referencia,
                distribuidora_id=distribuidora.id,
                unidade_consumidora__cliente_id=cliente.id,
                tipo_fatura='CONSUMO'
            ).values_list('uc', flat=True))
            
            # Usinas com faturas para esta referência
            usinas_com_faturas = set(Fatura.objects.filter(
                referencia=referencia,
                distribuidora_id=distribuidora.id,
                usina__cliente_id=cliente.id,
                tipo_fatura='GERACAO'
            ).values_list('uc', flat=True))
            
            # Identificar discrepâncias
            ucs_em_listas_sem_faturas = ucs_em_listas.difference(ucs_com_faturas)
            ucs_com_faturas_nao_em_listas = ucs_com_faturas.difference(ucs_em_listas)
            usinas_em_listas_sem_faturas = usinas_em_listas.difference(usinas_com_faturas)
            usinas_com_faturas_nao_em_listas = usinas_com_faturas.difference(usinas_em_listas)
            
            # Obter detalhes para as UCs e usinas inconsistentes
            ucs_em_listas_sem_faturas_detalhes = []
            for uc in ucs_em_listas_sem_faturas:
                try:
                    unidade = UnidadeConsumidora.objects.get(user__username=uc)
                    # Encontrar em quais listas esta UC está
                    listas_da_uc = []
                    for lista in listas_beneficiarias:
                        if lista.consumidores.filter(consumidor=unidade).exists():
                            listas_da_uc.append({"id": lista.id, "nome": lista.nome})
                    
                    ucs_em_listas_sem_faturas_detalhes.append({
                        "uc": uc,
                        "nome": unidade.user.first_name,
                        "listas": listas_da_uc
                    })
                except UnidadeConsumidora.DoesNotExist:
                    pass  # Ignora UCs que não existem mais
            
            usinas_em_listas_sem_faturas_detalhes = []
            for uc in usinas_em_listas_sem_faturas:
                try:
                    usina = Usinas.objects.get(uc=uc)
                    # Encontrar em quais listas esta usina está
                    listas_da_usina = []
                    for lista in listas_beneficiarias:
                        if lista.geradores.filter(usina=usina).exists():
                            listas_da_usina.append({"id": lista.id, "nome": lista.nome})
                    
                    usinas_em_listas_sem_faturas_detalhes.append({
                        "uc": uc,
                        "nome": usina.nome,
                        "listas": listas_da_usina
                    })
                except Usinas.DoesNotExist:
                    pass  # Ignora usinas que não existem mais
                    
            # Obter detalhes das UCs com faturas não em listas
            ucs_com_faturas_nao_em_listas_detalhes = []
            for uc in ucs_com_faturas_nao_em_listas:
                try:
                    unidade = UnidadeConsumidora.objects.get(user__username=uc)
                    ucs_com_faturas_nao_em_listas_detalhes.append({
                        "uc": uc,
                        "nome": unidade.user.first_name
                    })
                except UnidadeConsumidora.DoesNotExist:
                    pass  # Ignora UCs que não existem mais
                    
            # Obter detalhes das usinas com faturas não em listas
            usinas_com_faturas_nao_em_listas_detalhes = []
            for uc in usinas_com_faturas_nao_em_listas:
                try:
                    usina = Usinas.objects.get(uc=uc)
                    usinas_com_faturas_nao_em_listas_detalhes.append({
                        "uc": uc,
                        "nome": usina.nome
                    })
                except Usinas.DoesNotExist:
                    pass  # Ignora usinas que não existem mais
            
            # Armazenar resultados para esta referência
            resultados_por_referencia[referencia.strftime("%Y-%m-%d")] = {
                "ucs_em_listas_sem_faturas": ucs_em_listas_sem_faturas_detalhes,
                "ucs_com_faturas_nao_em_listas": ucs_com_faturas_nao_em_listas_detalhes,
                "usinas_em_listas_sem_faturas": usinas_em_listas_sem_faturas_detalhes,
                "usinas_com_faturas_nao_em_listas": usinas_com_faturas_nao_em_listas_detalhes
            }
        
        # Montar o resultado final
        resultado = {
            "cliente_id": cliente.user_id,
            "cliente_nome": cliente.user.first_name,
            "distribuidora_id": cliente_distribuidora.id,
            "distribuidora_nome": distribuidora.nome,
            "referencias": list(map(lambda r: r.strftime("%Y-%m-%d") if isinstance(r, date) else r, referencias)),
            "total_listas": listas_beneficiarias.count(),
            "resultados_por_referencia": resultados_por_referencia
        }
        
        # Se solicitado, salva a verificação
        if salvar:
            nome_verificacao = f"Verificação Completa - {datetime.now().strftime('%Y-%m-%d %H:%M')}"
            
            verificacao = VerificacaoInconsistencias.objects.create(
                cliente=cliente,
                distribuidora=distribuidora,
                nome=nome_verificacao,
                resultado=resultado
            )
            
            resultado["verificacao_salva"] = {
                "id": verificacao.id,
                "nome": verificacao.nome,
                "data_verificacao": verificacao.data_verificacao.isoformat()
            }
        
        return JsonResponse(resultado)
        
    except Exception as e:
        return JsonResponse({"error": f"Erro ao verificar inconsistências: {str(e)}"}, status=500)

# Endpoint para salvar verificações de inconsistências
@router.post("/salvar_verificacao_inconsistencias/", auth=JWTAuth(), tags=["Verificação de Inconsistências"], response={201: dict, 400: dict})
@user_roles_required("AD")
def salvar_verificacao_inconsistencias(request, payload: SalvarVerificacaoInconsistenciasSchema):
    """
    Salva o resultado de uma verificação de inconsistências entre listas de beneficiárias e faturas.
    
    Args:
        request: Requisição HTTP
        payload: Dados da verificação a ser salva
        
    Returns:
        JsonResponse com mensagem de sucesso ou erro
    """
    try:
        # Obtém o administrador autenticado
        administrador = get_object_or_404(Administrador, user_id=request.auth.id)
        organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
        # Busca o cliente e verifica se está associado ao administrador
        cliente = get_object_or_404(Cliente, user_id=payload.cliente)
        if cliente.organizacao_id != organizacao.id:
            return JsonResponse({
                "error": "O cliente fornecido não está associado ao administrador atual"
            }, status=403)
            
        # Busca a distribuidora (usando Cliente_Distribuidora como intermediário)
        cliente_distribuidora = get_object_or_404(
            Cliente_Distribuidora, 
            id=payload.distribuidora,
            cliente=cliente
        )
        distribuidora = cliente_distribuidora.distribuidora.distribuidora
        
        # Criar a verificação
        verificacao = VerificacaoInconsistencias.objects.create(
            cliente=cliente,
            distribuidora=distribuidora,
            referencia=payload.referencia,
            nome=payload.nome,
            resultado=payload.resultado
        )
        
        return JsonResponse({
            "message": "Verificação salva com sucesso",
            "id": verificacao.id,
            "data_verificacao": verificacao.data_verificacao.isoformat()
        }, status=201)
        
    except Cliente.DoesNotExist:
        return JsonResponse({"error": "Cliente não encontrado"}, status=404)
    except Cliente_Distribuidora.DoesNotExist:
        return JsonResponse({"error": "Relação cliente-distribuidora não encontrada"}, status=404)
    except Exception as e:
        return JsonResponse({"error": f"Erro ao salvar verificação: {str(e)}"}, status=500)

# Endpoint para listar verificações de inconsistências
@router.get("/listar_verificacoes_inconsistencias/", auth=JWTAuth(), tags=["Verificação de Inconsistências"])
@user_roles_required("AD")
def listar_verificacoes_inconsistencias(request, cliente_id: int, distribuidora_id: int):
    """
    Lista todas as verificações de inconsistências para um cliente e distribuidora específicos.
    
    Args:
        request: Requisição HTTP
        cliente_id: ID do cliente
        distribuidora_id: ID da relação Cliente-Distribuidora
        
    Returns:
        JsonResponse com a lista de verificações
    """
    try:
        # Obtém o administrador autenticado
        administrador = get_object_or_404(Administrador, user_id=request.auth.id)
        organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
        
        # Busca o cliente e verifica se está associado ao administrador
        cliente = get_object_or_404(Cliente, user_id=cliente_id)
        if cliente.organizacao_id != organizacao.id:
            return JsonResponse({
                "error": "O cliente fornecido não está associado ao administrador atual"
            }, status=403)
            
        # Busca a distribuidora (usando Cliente_Distribuidora como intermediário)
        cliente_distribuidora = get_object_or_404(
            Cliente_Distribuidora, 
            id=distribuidora_id,
            cliente=cliente
        )
        distribuidora = cliente_distribuidora.distribuidora.distribuidora
        
        # Busca todas as verificações para este cliente e distribuidora
        verificacoes = VerificacaoInconsistencias.objects.filter(
            cliente=cliente,
            distribuidora=distribuidora
        ).order_by('-data_verificacao')
        
        # Prepara a resposta
        verificacoes_json = [{
            "id": v.id,
            "nome": v.nome,
            "referencia": v.referencia.isoformat() if v.referencia else None,
            "data_verificacao": v.data_verificacao.isoformat(),
            "ucs_em_listas_sem_faturas": v.ucs_em_listas_sem_faturas,
            "ucs_com_faturas_nao_em_listas": v.ucs_com_faturas_nao_em_listas,
            "usinas_em_listas_sem_faturas": v.usinas_em_listas_sem_faturas,
            "usinas_com_faturas_nao_em_listas": v.usinas_com_faturas_nao_em_listas,
            "total_listas_verificadas": v.total_listas_verificadas
        } for v in verificacoes]
        
        return JsonResponse({
            "verificacoes": verificacoes_json
        })
        
    except Cliente.DoesNotExist:
        return JsonResponse({"error": "Cliente não encontrado"}, status=404)
    except Cliente_Distribuidora.DoesNotExist:
        return JsonResponse({"error": "Relação cliente-distribuidora não encontrada"}, status=404)
    except Exception as e:
        return JsonResponse({"error": f"Erro ao listar verificações: {str(e)}"}, status=500)

@router.delete(
    "/excluir_validacao/{validacao_id}/",
    auth=JWTAuth(),
    tags=["Validação de Beneficiárias"],
    response={200: dict, 404: dict, 403: dict}
)
@user_roles_required('AD')
def excluir_validacao(request, validacao_id: int):
    """
    Exclui uma validação de distribuição salva.
    
    Args:
        request: Requisição HTTP
        validacao_id: ID da validação a ser excluída
        
    Returns:
        JsonResponse com mensagem de sucesso ou erro
    """
    try:
        # Obtém o administrador autenticado
        administrador = get_object_or_404(Administrador, user_id=request.auth.id)
        organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
        # Busca a validação e verifica se ela está associada a uma lista do administrador
        validacao = get_object_or_404(
            ValidacaoDistribuicao.objects.select_related('lista__cliente'),
            id=validacao_id
        )
        
        # Verifica se o administrador tem permissão para excluir esta validação
        if validacao.lista.cliente.organizacao_id != organizacao.id:
            return JsonResponse({
                "error": "Você não tem permissão para excluir esta validação"
            }, status=403)
        
        # Salva algumas informações para a resposta antes de excluir
        info_validacao = {
            "id": validacao.id,
            "lista_id": validacao.lista.id,
            "lista_nome": validacao.lista.nome,
            "referencia": validacao.referencia.strftime('%Y-%m-%d')
        }
        
        # Exclui a validação
        validacao.delete()
        
        # Retorna mensagem de sucesso
        return JsonResponse({
            "message": "Validação excluída com sucesso",
            "validacao": info_validacao
        }, status=200)
        
    except ValidacaoDistribuicao.DoesNotExist:
        return JsonResponse({
            "error": "Validação não encontrada"
        }, status=404)
    except Exception as e:
        return JsonResponse({
            "error": f"Erro ao excluir validação: {str(e)}"
        }, status=500)

@router.get("/listas_com_problemas/", auth=JWTAuth(), tags=["Lista de Beneficiárias"], response=ListasComProblemasResponse)
@user_roles_required('AD')
def listas_com_problemas(request, page: int = 1, page_size: int = 10):
    """
    Lista todas as listas de beneficiárias que possuem problemas com unidades consumidoras 
    inativas ou excluídas.
    
    Args:
        request: Requisição HTTP
        page: Número da página (padrão: 1)
        page_size: Itens por página (padrão: 10)
        
    Returns:
        Lista paginada das listas com problemas, incluindo detalhes dos problemas
    """
    try:
        # Obtém o administrador autenticado
        administrador = get_object_or_404(Administrador, user_id=request.auth.id)
        organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
        # Query base
        query = ListaBeneficiarias.objects.select_related(
            'cliente', 'cliente__user', 'distribuidora'
        ).filter(cliente__organizacao=organizacao, ativo=True)
        
        # Filtra apenas listas que têm problemas
        listas_com_problemas = []
        for lista in query:
            if lista.tem_problemas():
                listas_com_problemas.append(lista)
        
        # Paginação manual
        start = (page - 1) * page_size
        end = start + page_size
        listas_pagina = listas_com_problemas[start:end]
        total_pages = (len(listas_com_problemas) + page_size - 1) // page_size
        
        # Monta a resposta com detalhes dos problemas
        response = {
            "total_items": len(listas_com_problemas),
            "total_pages": total_pages,
            "current_page": page,
            "page_size": page_size,
            "items": [
                {
                    "id": lista.id,
                    "nome": lista.nome or f"Lista {lista.id}",
                    "cliente": {
                        "id": lista.cliente.user.id,
                        "nome": f"{lista.cliente.user.first_name} {lista.cliente.user.last_name}".strip()
                    },
                    "distribuidora": {
                        "id": lista.distribuidora.id,
                        "nome": lista.distribuidora.nome
                    },
                    "data_criacao": lista.data_criacao.strftime('%Y-%m-%d %H:%M:%S'),
                    "data_atualizacao": lista.data_atualizacao.isoformat() if lista.data_atualizacao else None,
                    "referencia": lista.referencia.strftime('%Y-%m-%d'),
                    "consumo_total": str(lista.consumo_total),
                    "geracao_total": str(lista.geracao_total),
                    "ativo": lista.ativo,
                    "tem_problemas": True,
                    "total_problemas": len(lista.get_unidades_com_problema()),
                    "problemas": lista.get_unidades_com_problema()
                }
                for lista in listas_pagina
            ]
        }
        
        return response
        
    except Administrador.DoesNotExist:
        return JsonResponse({"error": "Administrador não encontrado"}, status=404)
    except Exception as e:
        return JsonResponse({"error": f"Erro ao listar listas com problemas: {str(e)}"}, status=500)

@router.get("/historico_pagamento_usina/", auth=JWTAuth(), tags=["Histórico de Pagamento Usina"], response=HistoricoPagamentoUsinaResponse)
@user_roles_required('AD', 'GE')
def historico_pagamento_usina(request, usina_id: int, page: int = 1, page_size: int = 20, referencia_inicio: str = None, referencia_fim: str = None):
    """
    Retorna o histórico de pagamento de uma usina específica, com paginação e filtro por período.
    """
    usina = get_object_or_404(Usinas, id=usina_id)
    relatorios_qs = RelatorioMensal.objects.filter(usina=usina)
    # Filtro por período
    if referencia_inicio:
        try:
            data_inicio = datetime.strptime(referencia_inicio, '%Y-%m-%d').date()
            relatorios_qs = relatorios_qs.filter(referencia__gte=data_inicio)
        except Exception:
            return JsonResponse({"error": "referencia_inicio inválida. Use o formato YYYY-MM-DD."}, status=400)
    if referencia_fim:
        try:
            data_fim = datetime.strptime(referencia_fim, '%Y-%m-%d').date()
            relatorios_qs = relatorios_qs.filter(referencia__lte=data_fim)
        except Exception:
            return JsonResponse({"error": "referencia_fim inválida. Use o formato YYYY-MM-DD."}, status=400)
    relatorios_qs = relatorios_qs.order_by('-referencia')
    # Paginação
    total_items = relatorios_qs.count()
    total_pages = (total_items + page_size - 1) // page_size
    start = (page - 1) * page_size
    end = start + page_size
    relatorios = relatorios_qs[start:end]
    pagamentos = []
    for relatorio in relatorios:
        pagamentos.append({
            "referencia": relatorio.referencia.strftime('%Y-%m-%d'),
            "valor_fatura": relatorio.valor_fatura,
            "geracao": relatorio.geracao,
            "geracao_fp": relatorio.geracao_fp,
            "consumo": relatorio.consumo,
            "consumo_fp": relatorio.consumo_fp,
            "acumulado_usina": relatorio.acumulado_usina,
            "injetada": relatorio.injetada,
            "armazenamento_mensal": relatorio.armazenamento_mensal,
            "armazenamento_total": relatorio.armazenamento_total,
            "creditos_compensado_usina": relatorio.creditos_compensado_usina,
            "valor_bruto_usina": relatorio.valor_bruto_usina,
            "preco_bruto": relatorio.preco_bruto,
            "desconto_fatura": relatorio.desconto_fatura,
            "preco_fatura": relatorio.preco_fatura,
            "desconto_cliente": relatorio.desconto_cliente,
            "preco_cliente": relatorio.preco_cliente,
            "desconto_gestao": relatorio.desconto_gestao,
            "preco_gestao": relatorio.preco_gestao,
            "desconto_final": relatorio.desconto_final,
            "preco_final": relatorio.preco_final,
            "consumidores_exclusivos": relatorio.consumidores_exclusivos,
            "status": relatorio.status,
        })
    return {
        "usina_id": usina.id,
        "usina_nome": usina.nome,
        "usina_uc": usina.uc,
        "pagamentos": pagamentos,
        "total_items": total_items,
        "total_pages": total_pages,
        "current_page": page,
        "page_size": page_size
    }

@router.post("/validar_multiplas_listas/", auth=JWTAuth(), tags=["Validação de Beneficiárias"])
@user_roles_required("AD")
def validar_multiplas_listas(request, payload: ValidarMultiplasListasSchema):
    """
    Valida múltiplas listas de beneficiárias de uma vez.
    Verifica todas as listas ativas do cliente/distribuidora ou listas específicas.
    
    Args:
        request: Requisição HTTP
        payload: Dados para validação
        
    Returns:
        JsonResponse com o resultado da validação de múltiplas listas
    """
    
    try:
        # Obtém o administrador autenticado
        administrador = get_object_or_404(Administrador, user_id=request.auth.id)
        organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
        
        # Verifica se o cliente está associado ao administrador
        cliente = get_object_or_404(Cliente, user_id=payload.cliente)
        if cliente.organizacao_id != organizacao.id:
            return JsonResponse({
                "error": "O cliente fornecido não está associado ao administrador atual"
            }, status=403)
        
        # Executa a validação de múltiplas listas
        resultado = Relatorios_Services.validar_multiplas_listas(
            cliente_id=payload.cliente,
            distribuidora_id=payload.distribuidora,
            referencia=payload.referencia.strftime('%Y-%m-%d'),
            margem_permitida=payload.margem_permitida if payload.margem_permitida is not None else 0.10,
            lista_ids=payload.lista_ids,
            salvar_validacoes=payload.salvar_validacoes if payload.salvar_validacoes is not None else False,
            administrador_id=administrador.user_id if payload.salvar_validacoes else None
        )
        
        if resultado["status"] == "error":
            return JsonResponse({
                "error": resultado["mensagem"]
            }, status=400)
        
        # Criar resumo de validação similar ao individual
        resumo_geral = resultado["resumo_geral"]
        resumo_validacao = {
            "total_unidades": resumo_geral["total_unidades"],
            "unidades_ok": resumo_geral["unidades_ok"],
            "percentual_ok": resumo_geral["percentual_ok"],
            "unidades_sem_fatura": 0,  # Não temos essa informação no resumo geral
            "total_usinas": resumo_geral["total_usinas"],
            "usinas_ok": resumo_geral["usinas_ok"],
            "percentual_usinas_ok": resumo_geral["percentual_usinas_ok"],
            "usinas_sem_fatura": 0,  # Não temos essa informação no resumo geral
            "total_esperado_kwh": resumo_geral["total_esperado_kwh"],
            "total_compensado_kwh": resumo_geral["total_compensado_kwh"],
            "total_gerado_esperado_kwh": resumo_geral["total_gerado_esperado_kwh"],
            "total_gerado_efetivo_kwh": resumo_geral["total_gerado_efetivo_kwh"],
            "mensagem": f"Validação múltipla concluída: {resultado['listas_validadas']} listas validadas com sucesso"
        }
        
        return JsonResponse({
            "status": "success",
            "resultado": resultado,
            "resumo_validacao": resumo_validacao
        })
        
    except Exception as e:
        return JsonResponse({
            "error": f"Erro ao validar múltiplas listas: {str(e)}"
        }, status=500)

@router.post("/comparar_listas_beneficiarias_relatorios_azuis", auth=JWTAuth(), tags=["Comparação de Listas"])
@user_roles_required('AD')
def comparar_listas_beneficiarias_relatorios_azuis(request: HttpRequest, payload: ComparacaoListaBeneficiariasSchema) -> JsonResponse:
    """
    Compara as listas de beneficiárias com os respectivos relatórios azuis.
    Verifica se as UCs das listas correspondem às UCs dos relatórios azuis.
    
    Args:
        request (HttpRequest): Requisição autenticada pelo usuário.
        payload (ComparacaoListaBeneficiariasSchema): Dados contendo cliente, distribuidora e referência.

    Returns:
        JsonResponse: Resultado da comparação entre listas e relatórios azuis.
    """
    try:
       
        # Obtém o cliente
        cliente = get_object_or_404(Cliente, user_id=payload.cliente)
        
        # Obtém a distribuidora
        distribuidora = get_object_or_404(Distribuidora, id=payload.distribuidora)
        
        # Busca todas as listas ativas do cliente/distribuidora com otimização
        # Limita a 50 listas para evitar timeout
        listas_ativas = ListaBeneficiarias.objects.filter(
            cliente=cliente,
            distribuidora=distribuidora,
            ativo=True
        ).select_related('cliente', 'distribuidora').prefetch_related(
            'consumidores__consumidor__user',
            'geradores__usina'
        )[:50]
        
        if not listas_ativas.exists():
            return JsonResponse({
                "erro": "Nenhuma lista ativa encontrada para o cliente e distribuidora especificados"
            }, status=404)
        
        resultados_comparacao = []
        resumo_geral = {
            'total_listas': 0,
            'total_consumidores_lista': 0,
            'total_consumidores_relatorio': 0,
            'consumidores_presentes_em_ambos': 0,
            'consumidores_apenas_na_lista': 0,
            'consumidores_apenas_no_relatorio': 0
        }

        for lista in listas_ativas:
            # Busca a usina da lista
            usina_lista = lista.geradores.first()
            if not usina_lista:
                continue
            
            usina = usina_lista.usina
            
            # Cria lista com UCs da lista de beneficiárias
            ucs_lista = set()
            for consumidor_lista in lista.consumidores.all():
                try:
                    uc = consumidor_lista.consumidor
                    if uc and uc.user:
                        ucs_lista.add(uc.user.username)
                except Exception:
                    continue
            
            # Cria lista com UCs do relatório azul da mesma usina
            ucs_relatorio = set()
            relatorios_usina = RelatorioAzul.objects.filter(
                cliente=cliente,
                distribuidora=distribuidora,
                usina=usina,
                referencia=payload.referencia,
                unidade_consumidora__isnull=False
            ).values_list('unidade_consumidora__user__username', flat=True)
            
            ucs_relatorio.update(relatorios_usina)
            
            # Compara usando operações de conjunto
            ucs_presentes_em_ambos = ucs_lista & ucs_relatorio
            ucs_apenas_na_lista = ucs_lista - ucs_relatorio
            ucs_apenas_no_relatorio = ucs_relatorio - ucs_lista
            
            # Debug: verifica se as UCs estão sendo encontradas
            print(f"DEBUG - Lista {lista.id} ({lista.nome}):")
            print(f"  UCs da lista: {ucs_lista}")
            print(f"  UCs do relatório: {ucs_relatorio}")
            print(f"  UCs em ambos: {ucs_presentes_em_ambos}")
            print(f"  UCs apenas na lista: {ucs_apenas_na_lista}")
            print(f"  UCs apenas no relatório: {ucs_apenas_no_relatorio}")
            print("---")
            
            # Busca os nomes reais dos usuários para as UCs
            User = get_user_model()
            
            ucs_presentes_em_ambos_obj = []
            for uc in ucs_presentes_em_ambos:
                try:
                    usuario = User.objects.filter(username=uc).first()
                    nome_real = usuario.first_name if usuario and usuario.first_name else uc
                except:
                    nome_real = uc
                
                ucs_presentes_em_ambos_obj.append(UCComparacaoSchema(
                    uc=uc,
                    nome=nome_real,
                    status='presente'
                ))
            
            ucs_apenas_na_lista_obj = []
            for uc in ucs_apenas_na_lista:
                try:
                    usuario = User.objects.filter(username=uc).first()
                    nome_real = usuario.first_name if usuario and usuario.first_name else uc
                except:
                    nome_real = uc
                
                ucs_apenas_na_lista_obj.append(UCComparacaoSchema(
                    uc=uc,
                    nome=nome_real,
                    status='ausente'
                ))
            
            ucs_apenas_no_relatorio_obj = []
            for uc in ucs_apenas_no_relatorio:
                try:
                    usuario = User.objects.filter(username=uc).first()
                    nome_real = usuario.first_name if usuario and usuario.first_name else uc
                except:
                    nome_real = uc
                
                ucs_apenas_no_relatorio_obj.append(UCComparacaoSchema(
                    uc=uc,
                    nome=nome_real,
                    status='ausente'
                ))
            
            # Não calcula totais - foco apenas na presença/ausência das UCs
            
            # Prepara dados da usina para comparação (simplificado)
            usina_comparacao = UsinaComparacaoSchema(
                uc=usina.uc,
                nome=usina.nome
            )
            
            # Cria resultado da comparação (ultra-simplificado - apenas UCs)
            resultado = ResultadoComparacaoSchema(
                lista_id=lista.id,
                lista_nome=lista.nome or f"Lista {lista.id}",
                usina=usina_comparacao,
                consumidores_presentes_em_ambos=ucs_presentes_em_ambos_obj,
                consumidores_apenas_na_lista=ucs_apenas_na_lista_obj,
                consumidores_apenas_no_relatorio=ucs_apenas_no_relatorio_obj
            )
            
            resultados_comparacao.append(resultado)
            
            # Atualiza resumo geral (ultra-simplificado - apenas UCs)
            resumo_geral['total_listas'] += 1
            resumo_geral['total_consumidores_lista'] += len(ucs_lista)
            resumo_geral['total_consumidores_relatorio'] += len(ucs_relatorio)
            resumo_geral['consumidores_presentes_em_ambos'] += len(ucs_presentes_em_ambos)
            resumo_geral['consumidores_apenas_na_lista'] += len(ucs_apenas_na_lista)
            resumo_geral['consumidores_apenas_no_relatorio'] += len(ucs_apenas_no_relatorio)
        
        if not resultados_comparacao:
            return JsonResponse({
                "erro": "Nenhuma lista com relatório azul correspondente encontrada para a referência especificada"
            }, status=404)
        
        # Cria resposta final
        resposta = ComparacaoResponseSchema(
            cliente_id=cliente.user_id,
            cliente_nome=cliente.user.first_name or cliente.user.username,
            distribuidora_id=distribuidora.id,
            distribuidora_nome=distribuidora.nome,
            referencia=payload.referencia,
            total_listas=len(resultados_comparacao),
            listas_comparadas=resultados_comparacao,
            resumo_geral=resumo_geral
        )
        
        return JsonResponse({
            "status": "success",
            "resultado": resposta.dict()
        }, status=200)
        
    except Exception as e:
        return JsonResponse({
            "erro": f"Erro ao comparar listas com relatórios azuis: {str(e)}"
        }, status=500)

# Schema único com filtros opcionais
class RelatorioAzulComFiltrosSchema(Schema):
    # Parâmetros obrigatórios
    cliente: int
    distribuidora: int
    referencia: str
    # Filtros opcionais
    nome: Optional[str] = None
    lista_beneficiaria: Optional[str] = None
    energia_injetada_fp_min: Optional[float] = None
    energia_injetada_fp_max: Optional[float] = None
    energia_injetada_p_min: Optional[float] = None
    energia_injetada_p_max: Optional[float] = None
    consumo_fp_min: Optional[float] = None
    consumo_fp_max: Optional[float] = None
    consumo_p_min: Optional[float] = None
    consumo_p_max: Optional[float] = None
    saldo_final_min: Optional[float] = None
    saldo_final_max: Optional[float] = None
    credito_utilizado_min: Optional[float] = None
    credito_utilizado_max: Optional[float] = None

@router.post("/relatorio_azul", auth=JWTAuth(), tags=["Relatório Azul"])
@user_roles_required('AD')
def relatorio_azul(request, payload: RelatorioAzulComFiltrosSchema):
    print("=" * 50)
    print("🔍 BACKEND: Função relatorio_azul CHAMADA!")
    print(f"DEBUG: Cliente: {payload.cliente}, Distribuidora: {payload.distribuidora}, Referencia: {payload.referencia}")
    print(f"DEBUG: Filtros recebidos:")
    print(f"  - nome: {payload.nome}")
    print(f"  - lista_beneficiaria: {payload.lista_beneficiaria}")
    print(f"  - energia_injetada_fp_min: {payload.energia_injetada_fp_min}")
    print(f"  - energia_injetada_fp_max: {payload.energia_injetada_fp_max}")
    print(f"  - credito_utilizado_min: {payload.credito_utilizado_min}")
    print(f"  - credito_utilizado_max: {payload.credito_utilizado_max}")
    print("=" * 50)
    """
    Obtém os valores do relatório azul para um cliente, distribuidora e referência específicos.
    Com filtros avançados seguindo o padrão da rota listar_geradores.
    
    Args:
        request: Requisição HTTP autenticada.
        cliente: ID do cliente
        distribuidora: ID da distribuidora
        referencia: Data de referência no formato YYYY-MM-DD
        **filtros: Filtros opcionais para nome, lista beneficiária e valores numéricos

    Returns:
        Dict: Dados do relatório azul organizados por unidade consumidora e usina.
    """
    from decimal import Decimal, InvalidOperation
    
    distribuidora_obj = get_object_or_404(
        Cliente_Distribuidora, 
        cliente_id=payload.cliente, 
        distribuidora=payload.distribuidora
    )
    distribuidora_id = distribuidora_obj.distribuidora.distribuidora.id
    
    referencia_date = datetime.strptime(payload.referencia, "%Y-%m-%d")
    mes_referencia = referencia_date.month
    ano_referencia = referencia_date.year
    
    # Buscar relatórios azuis para o período com filtros aplicados
    relatorios_azuis = RelatorioAzul.objects.filter(
        cliente_id=payload.cliente,
        distribuidora_id=distribuidora_id,
        referencia__month=mes_referencia,
        referencia__year=ano_referencia
    ).select_related(
        'unidade_consumidora',
        'usina',
        'cliente',
        'distribuidora'
    )
    
    # === APLICAÇÃO DOS FILTROS ===
    
    # Filtro por nome (unidade consumidora ou usina)
    if payload.nome:
        from django.db.models import Q
        relatorios_azuis = relatorios_azuis.filter(
            Q(unidade_consumidora__user__first_name__icontains=payload.nome.strip()) |
            Q(usina__nome__icontains=payload.nome.strip())
        )
    
    # Filtro por lista de beneficiária
    if payload.lista_beneficiaria:
        from .models import ConsumidoresListaBeneficiarias, UsinasListaBeneficiarias
        # Buscar UCs que estão na lista beneficiária
        ucs_na_lista = ConsumidoresListaBeneficiarias.objects.filter(
            lista__nome__icontains=payload.lista_beneficiaria.strip(),
            lista__ativo=True
        ).values_list('consumidor_id', flat=True)
        
        # Buscar usinas que estão na lista beneficiária
        usinas_na_lista = UsinasListaBeneficiarias.objects.filter(
            lista__nome__icontains=payload.lista_beneficiaria.strip(),
            lista__ativo=True
        ).values_list('usina_id', flat=True)
        
        relatorios_azuis = relatorios_azuis.filter(
            Q(unidade_consumidora__user_id__in=ucs_na_lista) |
            Q(usina_id__in=usinas_na_lista)
        )
    
    # Filtros numéricos por energia injetada fora ponta
    if payload.energia_injetada_fp_min is not None:
        relatorios_azuis = relatorios_azuis.filter(energia_injetada_fora_ponta__gte=payload.energia_injetada_fp_min)
    if payload.energia_injetada_fp_max is not None:
        relatorios_azuis = relatorios_azuis.filter(energia_injetada_fora_ponta__lte=payload.energia_injetada_fp_max)
    
    # Filtros numéricos por energia injetada ponta
    if payload.energia_injetada_p_min is not None:
        relatorios_azuis = relatorios_azuis.filter(energia_injetada_ponta__gte=payload.energia_injetada_p_min)
    if payload.energia_injetada_p_max is not None:
        relatorios_azuis = relatorios_azuis.filter(energia_injetada_ponta__lte=payload.energia_injetada_p_max)
    
    # Filtros numéricos por consumo fora ponta
    if payload.consumo_fp_min is not None:
        relatorios_azuis = relatorios_azuis.filter(consumo_fora_ponta__gte=payload.consumo_fp_min)
    if payload.consumo_fp_max is not None:
        relatorios_azuis = relatorios_azuis.filter(consumo_fora_ponta__lte=payload.consumo_fp_max)
    
    # Filtros numéricos por consumo ponta
    if payload.consumo_p_min is not None:
        relatorios_azuis = relatorios_azuis.filter(consumo_ponta__gte=payload.consumo_p_min)
    if payload.consumo_p_max is not None:
        relatorios_azuis = relatorios_azuis.filter(consumo_ponta__lte=payload.consumo_p_max)
    
    # Filtros numéricos por saldo final
    if payload.saldo_final_min is not None:
        relatorios_azuis = relatorios_azuis.filter(saldo_final__gte=payload.saldo_final_min)
    if payload.saldo_final_max is not None:
        relatorios_azuis = relatorios_azuis.filter(saldo_final__lte=payload.saldo_final_max)
    
    # Filtros numéricos por crédito utilizado
    if payload.credito_utilizado_min is not None:
        relatorios_azuis = relatorios_azuis.filter(credito_utilizado__gte=payload.credito_utilizado_min)
    if payload.credito_utilizado_max is not None:
        relatorios_azuis = relatorios_azuis.filter(credito_utilizado__lte=payload.credito_utilizado_max)
    
    print(f"DEBUG: Query com filtros aplicados. Total de registros: {relatorios_azuis.count()}")
    
    # Organizar dados por unidade consumidora
    unidades_consumidoras = {}
    usinas = {}
    
    for relatorio in relatorios_azuis:
        if relatorio.unidade_consumidora:
            uc_key = f"uc_{relatorio.unidade_consumidora.user.id}"
            if uc_key not in unidades_consumidoras:
                # Buscar informações sobre listas de beneficiárias
                listas_beneficiarias = []
                try:
                    from .models import ConsumidoresListaBeneficiarias
                    consumidores_listas = ConsumidoresListaBeneficiarias.objects.filter(
                        consumidor=relatorio.unidade_consumidora,
                        lista__ativo=True
                    ).select_related('lista')
                    
                    for consumidor_lista in consumidores_listas:
                        listas_beneficiarias.append({
                            'id': consumidor_lista.lista.id,
                            'nome': consumidor_lista.lista.nome,
                            'energia_destinada': float(consumidor_lista.energia_destinada),
                            'percentual': float(consumidor_lista.percentual),
                            'fator_ajuste': float(consumidor_lista.fator_ajuste)
                        })
                except Exception as e:
                    # Se houver erro ao buscar listas, continuar sem elas
                    print(f"Erro ao buscar listas de beneficiárias: {e}")
                
                unidades_consumidoras[uc_key] = {
                    'id': relatorio.unidade_consumidora.user.id,
                    'uc': relatorio.uc,
                    'nome': relatorio.unidade_consumidora.user.first_name,
                    'listas_beneficiarias': listas_beneficiarias,
                    'dados': []
                }
            
            unidades_consumidoras[uc_key]['dados'].append({
                'referencia': relatorio.referencia.strftime("%d/%m/%Y") if relatorio.referencia else None,
                'saldo_anterior': float(relatorio.saldo_anterior),
                'credito_recebido': float(relatorio.credito_recebido),
                'energia_injetada_fora_ponta': float(relatorio.energia_injetada_fora_ponta),
                'energia_injetada_ponta': float(relatorio.energia_injetada_ponta),
                'consumo_fora_ponta': float(relatorio.consumo_fora_ponta),
                'consumo_ponta': float(relatorio.consumo_ponta),
                'credito_utilizado': float(relatorio.credito_utilizado),
                'saldo_mes': float(relatorio.saldo_mes),
                'saldo_transferido': float(relatorio.saldo_transferido),
                'saldo_final': float(relatorio.saldo_final)
            })
        
        if relatorio.usina and not relatorio.unidade_consumidora:
            usina_key = f"usina_{relatorio.usina.id}"
            if usina_key not in usinas:
                # Buscar informações sobre listas de beneficiárias
                listas_beneficiarias = []
                try:
                    from .models import UsinasListaBeneficiarias
                    usinas_listas = UsinasListaBeneficiarias.objects.filter(
                        usina=relatorio.usina,
                        lista__ativo=True
                    ).select_related('lista')
                    
                    for usina_lista in usinas_listas:
                        listas_beneficiarias.append({
                            'id': usina_lista.lista.id,
                            'nome': usina_lista.lista.nome
                        })
                except Exception as e:
                    # Se houver erro ao buscar listas, continuar sem elas
                    print(f"Erro ao buscar listas de beneficiárias para usina: {e}")
                
                usinas[usina_key] = {
                    'id': relatorio.usina.id,
                    'uc': relatorio.uc,
                    'nome': relatorio.usina.nome,
                    'listas_beneficiarias': listas_beneficiarias,
                    'dados': []
                }
            
            usinas[usina_key]['dados'].append({
                'referencia': relatorio.referencia.strftime("%d/%m/%Y") if relatorio.referencia else None,
                'saldo_anterior': float(relatorio.saldo_anterior),
                'credito_recebido': float(relatorio.credito_recebido),
                'energia_injetada_fora_ponta': float(relatorio.energia_injetada_fora_ponta),
                'energia_injetada_ponta': float(relatorio.energia_injetada_ponta),
                'consumo_fora_ponta': float(relatorio.consumo_fora_ponta),
                'consumo_ponta': float(relatorio.consumo_ponta),
                'credito_utilizado': float(relatorio.credito_utilizado),
                'saldo_mes': float(relatorio.saldo_mes),
                'saldo_transferido': float(relatorio.saldo_transferido),
                'saldo_final': float(relatorio.saldo_final)
            })
    
    # Calcular totais
    def calcular_totais(dados_list, tipo='geral'):
        """
        Calcula os totais para uma lista de dados.
        
        Args:
            dados_list: Lista de dados para calcular totais
            tipo: Tipo de entidade ('uc' para unidades consumidoras, 'usina' para usinas, 'geral' para totais gerais)
        """
        if not dados_list:
            return {}
        
        totais = {
            'total_saldo_anterior': 0.0,
            'total_credito_recebido': 0.0,
            'total_energia_injetada_fora_ponta': 0.0,
            'total_energia_injetada_ponta': 0.0,
            'total_consumo_fora_ponta': 0.0,
            'total_consumo_ponta': 0.0,
            'total_credito_utilizado': 0.0,
            'total_saldo_mes': 0.0,
            'total_saldo_transferido': 0.0,
            'total_saldo_final': 0.0
        }
        
        for dados in dados_list:
            totais['total_saldo_anterior'] += dados['saldo_anterior']
            totais['total_credito_recebido'] += dados['credito_recebido']
            totais['total_energia_injetada_fora_ponta'] += dados['energia_injetada_fora_ponta']
            totais['total_energia_injetada_ponta'] += dados['energia_injetada_ponta']
            
            # Para unidades consumidoras, não somar consumo (ponta e fora ponta)
            if tipo != 'uc':
                totais['total_consumo_fora_ponta'] += dados['consumo_fora_ponta']
                totais['total_consumo_ponta'] += dados['consumo_ponta']
            
            totais['total_credito_utilizado'] += dados['credito_utilizado']
            totais['total_saldo_mes'] += dados['saldo_mes']
            totais['total_saldo_transferido'] += dados['saldo_transferido']
            totais['total_saldo_final'] += dados['saldo_final']
        
        # Para unidades consumidoras, usar o valor da última linha para consumo
        if tipo == 'uc' and dados_list:
            ultimo_dado = dados_list[-1]  # Última linha
            totais['total_consumo_fora_ponta'] = ultimo_dado['consumo_fora_ponta']
            totais['total_consumo_ponta'] = ultimo_dado['consumo_ponta']
        
        return totais
    
    # Adicionar totais para cada grupo
    for uc_data in unidades_consumidoras.values():
        uc_data['totais'] = calcular_totais(uc_data['dados'], 'uc')
    
    for usina_data in usinas.values():
        usina_data['totais'] = calcular_totais(usina_data['dados'], 'usina')
    
    # Calcular totais gerais
    todos_dados = []
    for uc_data in unidades_consumidoras.values():
        todos_dados.extend(uc_data['dados'])
    for usina_data in usinas.values():
        todos_dados.extend(usina_data['dados'])
    
    totais_gerais = calcular_totais(todos_dados, 'geral')
    
    # Filtros já foram aplicados na query do banco de dados
    # Não precisa de filtros adicionais aqui
    
    # Adicionar informações dos filtros aplicados ao retorno
    filtros_aplicados = {
        'nome': payload.nome,
        'lista_beneficiaria': payload.lista_beneficiaria,
        'energia_injetada_fp_min': payload.energia_injetada_fp_min,
        'energia_injetada_fp_max': payload.energia_injetada_fp_max,
        'energia_injetada_p_min': payload.energia_injetada_p_min,
        'energia_injetada_p_max': payload.energia_injetada_p_max,
        'consumo_fp_min': payload.consumo_fp_min,
        'consumo_fp_max': payload.consumo_fp_max,
        'consumo_p_min': payload.consumo_p_min,
        'consumo_p_max': payload.consumo_p_max,
        'saldo_final_min': payload.saldo_final_min,
        'saldo_final_max': payload.saldo_final_max,
        'credito_utilizado_min': payload.credito_utilizado_min,
        'credito_utilizado_max': payload.credito_utilizado_max
    }
    
    # Retorno com filtros aplicados na query
    return {
        'cliente_id': payload.cliente,
        'distribuidora_id': distribuidora_id,
        'referencia': payload.referencia,
        'filtros_aplicados': filtros_aplicados,
        'unidades_consumidoras': list(unidades_consumidoras.values()),
        'usinas': list(usinas.values()),
        'totais_gerais': totais_gerais,
        'total_registros': len(unidades_consumidoras) + len(usinas)
    }

