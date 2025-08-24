from ninja import Router
from usuarios.models import Gerador,Cliente,Administrador,Organizacao
from django.shortcuts import get_object_or_404
from distribuidoras.models import Distribuidora,Cliente_Distribuidora
from decimal import Decimal
from datetime import datetime,date
import locale
from usinas.models import Usinas
from usuarios.schema import JWTAuth
from usuarios.api import user_roles_required
from dashboard.schema import ValoresMensaisClienteResponse
from typing import Optional
from ninja.errors import HttpError
from django.http.response import JsonResponse
from faturas.models import Fatura,ConsumoFaturado,EnergiaCompensada
from django.db.models import Sum
from relatorios.models import RelatorioMensal,ValoresTotais
from dashboard.services import Dashboard_Services
from datetime import datetime
from typing import Any, Dict, Optional,List

locale.setlocale(locale.LC_ALL, 'pt_BR.utf-8')

services=Dashboard_Services()
router = Router()


@router.get("/",auth=JWTAuth(), tags=["Dashboard"])
@user_roles_required('AD', 'CL', 'GE')
def dashboard(request, cliente_filtro: Optional[str] = None, distribuidora_filtro: Optional[str] = None, usina_filtro: Optional[str] = None, referencia_filtro: Optional[str] = None):

    #try:
    if request.auth.tipos == 'AD':
        # Obtém administrador e configurações padrão
        administrador = get_object_or_404(Administrador, user=request.auth.id)
        cliente,referencia, distribuidora = services.obter_cliente_referencia_distribuidora_padrao(administrador)

        # Verifica filtros
        filtros_aplicados = all([cliente_filtro, distribuidora_filtro, referencia_filtro])
        if any([cliente_filtro, distribuidora_filtro, referencia_filtro]) and not filtros_aplicados:
            raise HttpError(400, "Todos os filtros devem ser fornecidos juntos.")

        if filtros_aplicados:
            cliente = Cliente.objects.filter(user_id=cliente_filtro).first()
            if not cliente:
                raise HttpError(404, f"Cliente com ID {cliente_filtro} não encontrado.")
            
            distribuidora_cliente = Cliente_Distribuidora.objects.filter(id=distribuidora_filtro).first()
            if not distribuidora_cliente:
                raise HttpError(404, f"Relação Cliente_Distribuidora com ID {distribuidora_filtro} não encontrada.")
                
            distribuidora = distribuidora_cliente.distribuidora.distribuidora

            if not distribuidora:
                raise HttpError(404, f"Distribuidora com ID {distribuidora_filtro} não encontrada.")
            
            try:
                referencia = datetime.strptime(referencia_filtro, '%Y-%m-%d').date()
            except ValueError:
                raise HttpError(400, "Formato de data inválido. Use YYYY-MM-DD.")

        # Obtém cliente e distribuidora
        cliente = services.get_cliente(cliente)
        distribuidora = services.get_distribuidora(distribuidora)

        # Obtém consumo do cliente
        try:
            consumo_cliente = ConsumoFaturado.somar_consumo_por_referencia(distribuidora_id=distribuidora['id'], cliente_id=cliente['id'],referencia=referencia)
            consumo_cliente = next(
                (item['soma_consumo'] for item in consumo_cliente if item['referencia'] == referencia),
                Decimal('0')
            )
        except KeyError:
            consumo_cliente = "0"

        # Calcula dados financeiros
        dados_financeiros = services.calcular_dados_financeiros(cliente['id'], distribuidora['id'], referencia)

        # Obtém quantidades de faturas
        geradores = Fatura.count_faturas_geracao(distribuidora['id'], cliente['id'], referencia)
        consumidores = Fatura.count_faturas_consumo(distribuidora['id'], cliente['id'],referencia)

        # Obtém relatório mensal
        relatorio = services.obter_relatorio(cliente['id'], distribuidora['id'], referencia)

        response = {
            "role": "admin",
            "referencia": referencia,
            "distribuidora": distribuidora,
            "cliente": cliente,
            "geradores_qtd": geradores,
            "consumidores_qtd": consumidores,
            "consumo_cliente": consumo_cliente,
            **dados_financeiros,
            **relatorio,
        }


        return JsonResponse(response)
    
    elif request.auth.tipos == 'CL':
        cliente = get_object_or_404(Cliente, user=request.auth.id)
        referencia, distribuidora = services.obter_referencia_distribuidora_padrao(cliente)
        referencia = datetime.strftime(referencia, "%Y-%m-%d")

        # Verifica filtros
        filtros_aplicados = all([distribuidora_filtro, referencia_filtro])
        if any([distribuidora_filtro, referencia_filtro]) and not filtros_aplicados:
            raise HttpError(400, "Todos os filtros devem ser fornecidos juntos.")

        if filtros_aplicados:
            distribuidora = distribuidora_filtro
            distribuidora = Cliente_Distribuidora.objects.filter(distribuidora_id=distribuidora).first()
            distribuidora = Distribuidora.objects.get(id=distribuidora.distribuidora.distribuidora.id)
            referencia = referencia_filtro
        
        # Obtém cliente e distribuidora
        cliente = services.get_cliente(cliente)
        distribuidora = services.get_distribuidora(distribuidora)

        # Obtém consumo do cliente
        try:
            consumo_cliente = services.consumo_total(distribuidora['id'], cliente['id'])[datetime.strptime(referencia, '%Y-%m-%d')]
        except KeyError:
            consumo_cliente = "0"
        
        # Calcula dados financeiros
        dados_financeiros = services.calcular_dados_financeiros(cliente['id'], distribuidora['id'], referencia)

        # Obtém quantidades de faturas
        geradores = Fatura.count_faturas_geracao(distribuidora['id'], cliente['id'], datetime.strptime(referencia, '%Y-%m-%d'))
        consumidores = Fatura.count_faturas_consumo(distribuidora['id'], cliente['id'], datetime.strptime(referencia, '%Y-%m-%d'))

        # Obtém relatório mensal
        relatorio = services.obter_relatorio(cliente['id'], distribuidora['id'], referencia)
        
        response = {
            "role": "cliente",
            "referencia": referencia,
            "distribuidora": distribuidora,
            "cliente": cliente,
            "geradores_qtd": geradores,
            "consumidores_qtd": consumidores,
            "consumo_cliente": consumo_cliente,
            **dados_financeiros,
            **relatorio,
        }

        return JsonResponse(response)
    
    elif request.auth.tipos == 'GE':
        gerador = get_object_or_404(Gerador, user=request.auth.id)
        referencia, usina = services.obter_referencias_geradores(gerador)

        # Verifica filtros
        filtros_aplicados = all([usina_filtro, referencia_filtro])
        if any([usina_filtro, referencia_filtro]) and not filtros_aplicados:
            raise HttpError(400, "Todos os filtros devem ser fornecidos juntos.")

        if filtros_aplicados:
            usina = usina_filtro
            usina = Usinas.objects.filter(id=usina).first()
            referencia = referencia_filtro

        if not usina:
            raise HttpError(400,"Esta usina não existe")
        
        # Verifica se a usina pertence ao usuário
        if usina.gerador_id != request.auth.id:
            raise HttpError(403,"Você não tem permissão para acessar esta usina")

        cliente = services.get_cliente(gerador.cliente)
        distribuidora = services.get_distribuidora(gerador.distribuidora)

        if referencia != None:
            resultado = services.obter_relatorio_usina(referencia,usina,cliente['id'])
        
        response = {
            'role':"gerador",
            "uc":resultado['uc'],
            "nome":usina.nome,
            "referencia": resultado['referencia'],
            "armazenamento": resultado['armazenamento_total'],
            "faturamento_mensal":resultado['desconto_final'],
            "geracao": Decimal(resultado['geracao']),
            "geracao_fp": Decimal(resultado['geracao_fp']),
            "consumo": Decimal(resultado['consumo']),
            "consumo_fp": Decimal(resultado['consumo_fp']),
            "injecao": resultado['injetada'],
            "cliente": cliente,
            "distribuidora": distribuidora,
        }

        return response
       
    else:
        raise HttpError(403, "Você não tem permissão para acessar este recurso")
    
    """ except Distribuidora.DoesNotExist:
        raise HttpError(404, "Distribuidora não encontrada")
    except Cliente.DoesNotExist:
        raise HttpError(404, "Cliente não encontrado")
    except Administrador.DoesNotExist:
        raise HttpError(404, "Administrador não encontrado")
    except Exception as e:
        raise HttpError(403, f"Erro: {e}") """

@router.get("/grafico_producao",auth=JWTAuth(), tags=["Dashboard Gráfico de Produção"])
@user_roles_required('AD', 'CL', 'GE')
def grafico_producao(request, cliente_filtro: Optional[str] = None, distribuidora_filtro: Optional[str] = None, referencia_filtro: Optional[str] = None):
    
    if request.auth.tipos == 'AD':
        # Obtém administrador e configurações padrão
        administrador = get_object_or_404(Administrador, user=request.auth.id)
        organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
        cliente,referencia, distribuidora = services.obter_cliente_referencia_distribuidora_padrao(administrador)

        # Verifica filtros
        filtros_aplicados = all([cliente_filtro, distribuidora_filtro, referencia_filtro])
        if any([cliente_filtro, distribuidora_filtro, referencia_filtro]) and not filtros_aplicados:
            raise HttpError(400, "Todos os filtros devem ser fornecidos juntos.")

        if filtros_aplicados:
            cliente = Cliente.objects.filter(user_id=cliente_filtro).first()
            if not cliente:
                raise HttpError(404, f"Cliente com ID {cliente_filtro} não encontrado.")
            
            distribuidora_cliente = Cliente_Distribuidora.objects.filter(id=distribuidora_filtro).first()
            distribuidora = distribuidora_cliente.distribuidora.distribuidora
            if not distribuidora:
                raise HttpError(404, f"Distribuidora com ID {distribuidora_filtro} não encontrada.")
            
            try:
                referencia = datetime.strptime(referencia_filtro, '%Y-%m-%d').date()
            except ValueError:
                raise HttpError(400, "Formato de data inválido. Use YYYY-MM-DD.")
            
        if referencia :

            injecao = RelatorioMensal.objects.filter(
                usina__cliente__organizacao=organizacao,
                distribuidora_id=distribuidora
                ).values(
                    'referencia',
                    'valores_totais__injecao_total'
                ).distinct() 
            
            meses = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez']
            data_json = {'geracao': [], 'consumo': [], 'labels': []}

            refs = services.obter_referencias_anteriores(referencia, 12)
            refs = list(reversed(refs))
            for ref in refs:

                injecao_dict = injecao.filter(referencia=ref).order_by('referencia').first() or {}
                injecao_mensal = injecao_dict.get('valores_totais__injecao_total', Decimal('0'))

                # Obtém consumo do cliente
                consumo = ConsumoFaturado.somar_consumo_por_referencia(distribuidora_id=distribuidora.id, cliente_id=cliente.user.id,referencia=ref)
                consumo_mensal = next(
                    (item['soma_consumo'] for item in consumo if item['referencia'] == ref),
                    Decimal('0')
                )

                data_json['consumo'].insert(0, consumo_mensal.quantize(Decimal('0.000')))
                data_json['geracao'].insert(0, injecao_mensal)
                label = f"{meses[ref.month - 1]}-{ref.year}"
                data_json['labels'].insert(0, label)
                
            return data_json
    else:
        raise HttpError(404, "Você não tem permissão para acessar este recurso")

@router.get("/grafico_financeiro",auth=JWTAuth(), tags=["Dashboard Gráfico Financeiro"])
@user_roles_required('AD', 'CL', 'GE')
def grafico_financeiro(request, cliente_filtro: Optional[str] = None, distribuidora_filtro: Optional[str] = None, referencia_filtro: Optional[str] = None):
    
    if request.auth.tipos == 'AD':
        # Obtém administrador e configurações padrão
        administrador = get_object_or_404(Administrador, user=request.auth.id)
        cliente,referencia, distribuidora = services.obter_cliente_referencia_distribuidora_padrao(administrador)

        # Verifica filtros
        filtros_aplicados = all([cliente_filtro, distribuidora_filtro, referencia_filtro])
        if any([cliente_filtro, distribuidora_filtro, referencia_filtro]) and not filtros_aplicados:
            raise HttpError(400, "Todos os filtros devem ser fornecidos juntos.")

        if filtros_aplicados:
            cliente = Cliente.objects.filter(user_id=cliente_filtro).first()
            if not cliente:
                raise HttpError(404, f"Cliente com ID {cliente_filtro} não encontrado.")
            
            distribuidora_cliente = Cliente_Distribuidora.objects.filter(id=distribuidora_filtro).first()
            distribuidora = distribuidora_cliente.distribuidora.distribuidora
            if not distribuidora:
                raise HttpError(404, f"Distribuidora com ID {distribuidora_filtro} não encontrada.")
            
            try:
                referencia = datetime.strptime(referencia_filtro, '%Y-%m-%d').date()
            except ValueError:
                raise HttpError(400, "Formato de data inválido. Use YYYY-MM-DD.")
        

        resultado = {}
        if referencia:

            retorno_total = []
            usinas = Usinas.objects.filter(cliente_id=cliente, distribuidora=distribuidora)  

            for usina in usinas:
                try:
                    valores_usina = services.obter_relatorio_usina(referencia, usina, cliente)
                    if valores_usina:
                        retorno_total.append(valores_usina)
                except Exception:
                    # Se não houver relatório para esta usina, pula para a próxima
                    continue

            valor = []
            labels = []
            for dicionario in retorno_total:
                labels.append(dicionario['nome'])
                valor_bruto = dicionario['desconto_gestao']
                valor.append(locale.currency(Decimal(valor_bruto), grouping=True, symbol=False))

            resultado['valor'] = valor
            resultado['labels'] = labels
        
        return resultado
    else:
        raise HttpError(404, "Você não tem permissão para acessar este recurso")
    
@router.get("/grafico_producao_cliente",auth=JWTAuth(), response=ValoresMensaisClienteResponse, tags=["Dashboard Gráfico de Produção Clientes"])
@user_roles_required('CL')
def grafico_producao_cliente(request, distribuidora_filtro: Optional[str] = None, referencia_filtro: Optional[str] = None):
    
    if request.auth.tipos == 'CL':

        referencia, distribuidora = services.obter_referencia_distribuidora_padrao(request.auth.id)

        # Verifica filtros
        filtros_aplicados = all([distribuidora_filtro, referencia_filtro])
        if any([distribuidora_filtro, referencia_filtro]) and not filtros_aplicados:
            raise HttpError(400, "Todos os filtros devem ser fornecidos juntos.")

        if filtros_aplicados:
            distribuidora_cliente = Cliente_Distribuidora.objects.filter(id=distribuidora_filtro).first()
            distribuidora = distribuidora_cliente.distribuidora.distribuidora
            if not distribuidora:
                raise HttpError(404, f"Distribuidora com ID {distribuidora_filtro} não encontrada.")
            
            try:
                referencia = datetime.strptime(referencia_filtro, '%Y-%m-%d').date()
            except ValueError:
                raise HttpError(400, "Formato de data inválido. Use YYYY-MM-DD.")
            
        meses = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez']
        data_json = {'labels': [], 'consumo_mensal': []}

        if referencia :

            refs = services.obter_referencias_anteriores(referencia, 12)
            refs = list(reversed(refs))
            for ref in refs:

                # Obtém consumo do cliente
                consumo = ConsumoFaturado.somar_consumo_por_referencia(distribuidora_id=distribuidora.id, cliente_id=request.auth.id,referencia=ref)
                consumo_mensal = next(
                    (item['soma_consumo'] for item in consumo if item['referencia'] == ref),
                    Decimal('0')
                )

                data_json['consumo_mensal'].insert(0, consumo_mensal)
                label = f"{meses[ref.month - 1]}-{ref.year}"
                data_json['labels'].insert(0, label)
            
        return JsonResponse(data_json)
    else:
        raise HttpError(404, "Você não tem permissão para acessar este recurso")
    
@router.get("/grafico_financeiro_cliente", auth=JWTAuth(), tags=["Dashboard Gráfico de Financeiro Clientes"])
@user_roles_required('CL')
def grafico_financeiro_cliente(
    request,
    distribuidora_filtro: Optional[str] = None,
    referencia_filtro: Optional[str] = None
) -> JsonResponse:
    """
    Endpoint para obter o gráfico financeiro do cliente.
    
    Se o usuário autenticado for do tipo 'CL', utiliza a referência e a distribuidora padrão,
    a menos que os filtros (distribuidora_filtro e referencia_filtro) sejam fornecidos juntos.
    
    Retorna um JSON com as labels e os valores (desconto, valor pago e valor inicial)
    formatados conforme o padrão.
    
    Raises:
        HttpError: Em caso de erro nos filtros ou se a distribuidora não for encontrada.
    """
    # Verifica se o usuário é do tipo "CL"
    if request.auth.tipos != 'CL':
        raise HttpError(404, "Você não tem permissão para acessar este recurso")
    
    # Obter a referência e a distribuidora padrão para o cliente
    referencia, distribuidora = services.obter_referencia_distribuidora_padrao(request.auth.id)
    
    # Verifica se os filtros foram aplicados: ambos devem ser informados juntos
    filtros_aplicados = all([distribuidora_filtro, referencia_filtro])
    if any([distribuidora_filtro, referencia_filtro]) and not filtros_aplicados:
        raise HttpError(400, "Todos os filtros devem ser fornecidos juntos.")
    
    # Se os filtros foram aplicados, atualiza os valores
    if filtros_aplicados:
        distribuidora_cliente = Cliente_Distribuidora.objects.filter(id=distribuidora_filtro).first()
        distribuidora = distribuidora_cliente.distribuidora.distribuidora
        if not distribuidora:
            raise HttpError(404, f"Distribuidora com ID {distribuidora_filtro} não encontrada.")
        try:
            referencia = datetime.strptime(referencia_filtro, '%Y-%m-%d').date()
        except ValueError:
            raise HttpError(400, "Formato de data inválido. Use YYYY-MM-DD.")
    
    # Lista de meses abreviados e dicionário para armazenar os dados
    meses = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez']
    data_json: Dict[str, Any] = {
        'labels': [],
        'desconto': [],
        'valor_pago': [],
        'valor_inicial': []
    }
    
    if referencia:
        # Obter o desconto do cliente
        desconto_cliente: Decimal = Cliente_Distribuidora.get_desconto_cliente(cliente_id=request.auth.id, distribuidora_id=distribuidora.id)
        
        # Obter as referências dos últimos 12 meses (com a data atual em primeiro lugar)
        refs = services.obter_referencias_anteriores(referencia, 12)
        refs = list(reversed(refs))
        
        for ref in refs:
            relatorio = RelatorioMensal.objects.filter(
                cliente_id=request.auth.id,
                distribuidora_id=distribuidora.id,
                referencia=ref
            ).first()

            credito_bruto_total: Decimal = (
                Decimal(relatorio.valores_totais.credito_bruto_total)
                if relatorio and relatorio.valores_totais and relatorio.valores_totais.credito_bruto_total
                else Decimal('0')
            )
            soma_faturas: Decimal = Decimal(
                Fatura.soma_valores_usinas(
                    distribuidora_id=distribuidora.id,
                    cliente_id=request.auth.id,
                    referencia=ref
                )
            )
            
            # Calcular o desconto
            desconto: Decimal = (credito_bruto_total - soma_faturas) * desconto_cliente
            desconto = desconto.quantize(Decimal('0.00'))
            
            # Formata os valores monetários usando locale
            data_json['desconto'].insert(0, locale.currency(desconto, grouping=True, symbol=False))
            valor_a_pagar: Decimal = ((credito_bruto_total - soma_faturas) - desconto).quantize(Decimal('0.00'))
            data_json['valor_pago'].insert(0, locale.currency(valor_a_pagar, grouping=True, symbol=False))
            data_json['valor_inicial'].insert(0, locale.currency(credito_bruto_total, grouping=True, symbol=False))
            
            # Cria a label no formato "mes-ano", por exemplo, "jan-2025"
            label: str = f"{meses[ref.month - 1]}-{ref.year}"
            data_json['labels'].insert(0, label)
    
    return JsonResponse(data_json)

@router.get("/grafico_preco_energia", auth=JWTAuth(), tags=["Dashboard Gráfico Preço de Energia Geradores"])
@user_roles_required('GE')
def grafico_preco_energia(
    request,
    usina_filtro: Optional[str] = None,
    referencia_filtro: Optional[str] = None
) -> JsonResponse:
    """
    Retorna dados financeiros de uma usina para a geração do gráfico de preço de energia.
    
    Se os filtros (usina_filtro e referencia_filtro) forem informados, ambos devem ser fornecidos.
    O endpoint retorna os valores (preço bruto, preço do cliente, preço da gestão e preço da fatura)
    referentes aos últimos 12 meses, com labels no formato 'mes-ano' (por exemplo, "jan-2025").

    Raises:
        HttpError: Se o formato de data for inválido ou se a usina não pertencer ao gerador autenticado.
    """
    # Verifica se o usuário é do tipo "GE"
    if request.auth.tipos != 'GE':
        raise HttpError(403, "Você não tem permissão para acessar este recurso")
    
    # Obtém a referência padrão e a usina para o gerador
    referencia, usina = services.obter_referencias_geradores(request.auth.id)
    
    # Verifica se os filtros foram aplicados: ambos devem ser informados juntos
    filtros_aplicados = all([usina_filtro, referencia_filtro])
    if any([usina_filtro, referencia_filtro]) and not filtros_aplicados:
        raise HttpError(400, "Todos os filtros devem ser fornecidos juntos.")
    
    # Se os filtros foram aplicados, atualiza os valores
    if filtros_aplicados:
        usina = Usinas.objects.filter(id=usina_filtro).first()
        if not usina:
            raise HttpError(404, f"Usina com ID {usina_filtro} não encontrada.")
        try:
            referencia = datetime.strptime(referencia_filtro, '%Y-%m-%d').date()
        except ValueError:
            raise HttpError(400, "Formato de data inválido. Use YYYY-MM-DD.")
    
    # Verifica se a usina pertence ao usuário (gerador)
    if usina.gerador_id != request.auth.id:
        raise HttpError(403, "Você não tem permissão para acessar esta usina")
    
    # Inicializa o dicionário de resposta
    data_json: Dict[str, Any] = {
        'Valor_Bruto': [],
        'Desconto_Cliente': [],
        'Desconto_Gestao': [],
        'Desconto_Fatura': [],
        'labels': []
    }
    
    # Listas auxiliares para armazenar os valores mensais
    preco_bruto: list[Any] = []
    preco_cliente: list[Any] = []
    preco_gestao: list[Any] = []
    preco_fatura: list[Any] = []
    
    # Obtém todos os relatórios da usina
    relatorios = RelatorioMensal.objects.filter(usina=usina)
    
    # Obter as referências dos últimos 12 meses (iniciando pela data atual)
    refs: list[date] = list(reversed(services.obter_referencias_anteriores(referencia, 12)))
    
    # Lista de meses abreviados
    meses = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez']
    
    for ref in refs:
        # Procura o relatório cuja referência seja igual à data iterada
        relatorio = next((rel for rel in relatorios if rel.referencia == ref), None)
        
        # Se não houver relatório para a referência, usa "0" como valor padrão
        preco_bruto.append(relatorio.preco_bruto if relatorio else "0")
        preco_cliente.append(relatorio.preco_cliente if relatorio else "0")
        preco_gestao.append(relatorio.preco_gestao if relatorio else "0")
        preco_fatura.append(relatorio.preco_fatura if relatorio else "0")
        
        # Cria a label no formato "mes-ano" (por exemplo, "jan-2025")
        label = f"{meses[ref.month - 1]}-{ref.year}"
        data_json['labels'].append(label)
    
    # Preenche o dicionário de resposta com as listas montadas
    data_json['Valor_Bruto'] = preco_bruto
    data_json['Desconto_Cliente'] = preco_cliente
    data_json['Desconto_Gestao'] = preco_gestao
    data_json['Desconto_Fatura'] = preco_fatura
    
    return JsonResponse(data_json)

@router.get("/grafico_energia_armazenada", auth=JWTAuth(), tags=["Dashboard Gráfico Energia Armazenada Geradores"])
@user_roles_required('GE')
def grafico_energia_armazenada(
    request,
    usina_filtro: Optional[str] = None,
    referencia_filtro: Optional[str] = None
) -> JsonResponse:
    """
    Retorna os dados de energia armazenada (total e mensal) para o gráfico do gerador.
    
    Se os filtros usina_filtro e referencia_filtro forem informados, ambos devem ser fornecidos.
    Caso contrário, utiliza os valores padrão obtidos via serviço.
    
    Args:
        request: Objeto da requisição.
        usina_filtro (Optional[str]): ID da usina para filtrar (como string).
        referencia_filtro (Optional[str]): Data no formato 'YYYY-MM-DD' para filtrar.
    
    Returns:
        JsonResponse: Dados com as chaves 'Armazenado_Total', 'Armazenado_Mensal' e 'labels'.
    
    Raises:
        HttpError: Se o usuário não tiver permissão, se os filtros estiverem incompletos,
                   se a usina não for encontrada ou se a referência tiver formato inválido.
    """
    # Verifica se o usuário é do tipo "GE"
    if request.auth.tipos != 'GE':
        raise HttpError(403, "Você não tem permissão para acessar este recurso")
    
    # Obtém a referência e a usina padrão para o gerador
    referencia, usina = services.obter_referencias_geradores(request.auth.id)
    
    # Verifica se ambos os filtros foram aplicados
    filtros_aplicados: bool = all([usina_filtro, referencia_filtro])
    if any([usina_filtro, referencia_filtro]) and not filtros_aplicados:
        raise HttpError(400, "Todos os filtros devem ser fornecidos juntos.")
    
    # Se os filtros foram aplicados, atualiza os valores
    if filtros_aplicados:
        usina_filtrada = Usinas.objects.filter(id=usina_filtro).first()
        if not usina_filtrada:
            raise HttpError(404, f"Usina com ID {usina_filtro} não encontrada.")
        usina = usina_filtrada
        try:
            referencia = datetime.strptime(referencia_filtro, '%Y-%m-%d').date()
        except ValueError:
            raise HttpError(400, "Formato de data inválido. Use YYYY-MM-DD.")
    
    # Verifica se a usina pertence ao gerador autenticado
    if usina.gerador_id != request.auth.id:
        raise HttpError(403, "Você não tem permissão para acessar esta usina")
    
    # Inicializa o dicionário de resposta
    data_json: Dict[str, Any] = {
        'Armazenado_Total': [],
        'Armazenado_Mensal': [],
        'labels': []
    }
    
    # Listas auxiliares para armazenar os valores
    armazenado_total: List[Any] = []
    armazenado_mensal: List[Any] = []
    
    # Obtém todos os relatórios da usina
    relatorios = RelatorioMensal.objects.filter(usina=usina)
    
    # Obter as referências dos últimos 12 meses (iniciando pela data atual)
    refs: List[date] = list(reversed(services.obter_referencias_anteriores(referencia, 12)))
    
    # Lista de meses abreviados
    meses: List[str] = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez']
    
    for ref in refs:
        # Procura o relatório cuja referência seja igual à data iterada
        relatorio = next((r for r in relatorios if r.referencia == ref), None)
        # Se não houver relatório para a referência, usa "0" como valor padrão
        armazenado_total.append(relatorio.armazenamento_total if relatorio else "0")
        # Note que a propriedade 'armazenadoMensal' deve estar definida corretamente no modelo
        armazenado_mensal.append(relatorio.armazenamento_mensal if relatorio else "0")
        # Cria a label no formato "mes-ano" (ex: "jan-2025")
        label: str = f"{meses[ref.month - 1]}-{ref.year}"
        data_json['labels'].append(label)
    
    # Preenche o dicionário de resposta
    data_json['Armazenado_Total'] = armazenado_total
    data_json['Armazenado_Mensal'] = armazenado_mensal
    
    return JsonResponse(data_json)

@router.get("/grafico_historico_faturamento", auth=JWTAuth(), tags=["Dashboard Gráfico Histórico de Faturamento Geradores"])
@user_roles_required('GE')
def grafico_historico_faturamento(
    request,
    usina_filtro: Optional[str] = None,
    referencia_filtro: Optional[str] = None
) -> JsonResponse:
    """
    Retorna os valores de faturamento dos últimos 12 meses para o gerador.
    
    Se os filtros forem aplicados, ambos devem ser fornecidos. 
    As labels são formatadas como 'mes-ano' (ex.: "jan-2025").
    
    Raises:
        HttpError: Em caso de permissão negada, filtros incompletos, usina não encontrada 
                   ou formato de data inválido.
    """
    # Verifica se o usuário é do tipo "GE"
    if request.auth.tipos != 'GE':
        raise HttpError(403, "Você não tem permissão para acessar este recurso")
    
    # Obtém a referência e a usina padrão para o gerador
    referencia, usina = services.obter_referencias_geradores(request.auth.id)
    
    # Verifica se ambos os filtros foram informados juntos
    filtros_aplicados: bool = all([usina_filtro, referencia_filtro])
    if any([usina_filtro, referencia_filtro]) and not filtros_aplicados:
        raise HttpError(400, "Todos os filtros devem ser fornecidos juntos.")
    
    # Se os filtros foram aplicados, atualiza os valores
    if filtros_aplicados:
        usina_filtrada = Usinas.objects.filter(id=usina_filtro).first()
        if not usina_filtrada:
            raise HttpError(404, f"Usina com ID {usina_filtro} não encontrada.")
        usina = usina_filtrada
        try:
            referencia = datetime.strptime(referencia_filtro, '%Y-%m-%d').date()
        except ValueError:
            raise HttpError(400, "Formato de data inválido. Use YYYY-MM-DD.")
    
    # Verifica se a usina pertence ao gerador autenticado
    if usina.gerador_id != request.auth.id:
        raise HttpError(403, "Você não tem permissão para acessar esta usina")
    
    # Inicializa o dicionário de resposta e a lista para armazenar os valores de faturamento
    data_json: Dict[str, Any] = {
        'Faturamento': [],
        'labels': []
    }
    faturamento: List[Any] = []
    
    # Obtém todos os relatórios da usina
    relatorios = RelatorioMensal.objects.filter(usina=usina)
    
    # Obtém as referências dos últimos 12 meses (iniciando pela data atual)
    refs: List[date] = list(reversed(services.obter_referencias_anteriores(referencia, 12)))
    
    # Lista de meses abreviados para formatação dos labels
    meses: List[str] = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez']
    
    for ref in refs:
        # Procura o relatório cuja referência seja igual à data iterada
        rel = next((r for r in relatorios if r.referencia == ref), None)
        # Se não houver relatório, utiliza Decimal('0') como valor padrão
        valor_faturamento = rel.desconto_final if rel else Decimal('0')
        faturamento.append(valor_faturamento)
        
        # Cria a label no formato "mes-ano" (ex.: "jan-2025")
        label: str = f"{meses[ref.month - 1]}-{ref.year}"
        data_json['labels'].append(label)
    
    data_json['Faturamento'] = faturamento
    
    return JsonResponse(data_json)

@router.get("/grafico_de_producao_gerador", auth=JWTAuth(), tags=["Dashboard Gráfico de Produção Geradores"])
@user_roles_required('GE')
def grafico_de_producao_gerador(
    request,
    usina_filtro: Optional[str] = None,
    referencia_filtro: Optional[str] = None
) -> JsonResponse:
    """
    Retorna os dados de produção do gerador para os últimos 12 meses.
    
    Os dados retornados incluem:
      - 'geracao': Geração (valor normal)
      - 'geracao_Ponta': Geração em horário de ponta
      - 'consumo': Consumo (valor normal)
      - 'consumo_Ponta': Consumo em horário de ponta
      - 'labels': Rótulos formatados como "mes-ano" (ex.: "jan-2025")
    
    Se os filtros forem aplicados, ambos (usina_filtro e referencia_filtro) devem ser informados.
    
    Raises:
        HttpError: Se o usuário não tiver permissão, se os filtros estiverem incompletos,
                   se a usina não for encontrada ou se a data tiver formato inválido.
    """
    # Verifica se o usuário é do tipo "GE"
    if request.auth.tipos != 'GE':
        raise HttpError(403, "Você não tem permissão para acessar este recurso")
    
    # Obtém a referência e a usina padrão para o gerador
    referencia, usina = services.obter_referencias_geradores(request.auth.id)
    
    # Verifica se ambos os filtros foram informados juntos
    filtros_aplicados: bool = all([usina_filtro, referencia_filtro])
    if any([usina_filtro, referencia_filtro]) and not filtros_aplicados:
        raise HttpError(400, "Todos os filtros devem ser fornecidos juntos.")
    
    # Se os filtros foram aplicados, atualiza os valores
    if filtros_aplicados:
        usina_filtrada = Usinas.objects.filter(id=usina_filtro).first()
        if not usina_filtrada:
            raise HttpError(404, f"Usina com ID {usina_filtro} não encontrada.")
        usina = usina_filtrada
        try:
            referencia = datetime.strptime(referencia_filtro, '%Y-%m-%d').date()
        except ValueError:
            raise HttpError(400, "Formato de data inválido. Use YYYY-MM-DD.")
    
    # Verifica se a usina pertence ao gerador autenticado
    if usina.gerador_id != request.auth.id:
        raise HttpError(403, "Você não tem permissão para acessar esta usina")
    
    # Inicializa o dicionário de resposta e listas auxiliares
    data_json: Dict[str, Any] = {
        'geracao': [],
        'geracao_Ponta': [],
        'consumo': [],
        'consumo_Ponta': [],
        'labels': []
    }
    consumo: List[Any] = []
    consumo_ponta: List[Any] = []
    geracao: List[Any] = []
    geracao_ponta: List[Any] = []
    
    # Obtém todos os relatórios da usina
    relatorios = RelatorioMensal.objects.filter(usina=usina)
    
    # Obtém as referências dos últimos 12 meses (iniciando pela data atual)
    refs: List[date] = list(reversed(services.obter_referencias_anteriores(referencia, 12)))
    
    # Lista de meses abreviados para formatação dos labels
    meses: List[str] = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez']
    
    for ref in refs:
        # Procura o relatório cuja referência seja igual à data iterada
        rel = next((r for r in relatorios if r.referencia == ref), None)
        # Se o relatório não existir, utiliza "0" como valor padrão
        consumo.append(rel.consumo_fp if rel else "0")
        consumo_ponta.append(rel.consumo if rel else "0")
        geracao.append(rel.geracao_fp if rel else "0")
        geracao_ponta.append(rel.geracao if rel else "0")
        # Cria a label no formato "mes-ano" (ex.: "jan-2025")
        label: str = f"{meses[ref.month - 1]}-{ref.year}"
        data_json['labels'].append(label)
    
    # Atribui as listas aos campos do JSON (mantendo a ordem de inserção)
    data_json['consumo'] = consumo
    data_json['consumo_Ponta'] = consumo_ponta
    data_json['geracao'] = geracao
    data_json['geracao_Ponta'] = geracao_ponta
    
    return JsonResponse(data_json)

    

