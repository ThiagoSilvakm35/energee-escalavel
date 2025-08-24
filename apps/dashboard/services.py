from usuarios.models import Cliente,Organizacao
from distribuidoras.models import Distribuidora,Cliente_Distribuidora,Organizacao_Distribuidora
from decimal import Decimal
from datetime import datetime
from relatorios.models import RelatorioMensal
import locale
from usinas.models import Usinas
from django.shortcuts import get_object_or_404
from django.db.models import Sum
from ninja.errors import HttpError
from faturas.models import Fatura,ConsumoFaturado,EnergiaCompensada
from dateutil.relativedelta import relativedelta
from datetime import date
from decimal import Decimal
from django.shortcuts import get_object_or_404
from django.http import Http404
from typing import Any, Dict

locale.setlocale(locale.LC_ALL, 'pt_BR.utf-8')


class Dashboard_Services:

    def obter_referencias_anteriores(self,referencia, quantidade=12):
        return [referencia - relativedelta(months=i) for i in range(quantidade)]
    
    def obter_referencias_por_distribuidora(self, distribuidora,cliente):
        return list(
            Fatura.objects.filter(distribuidora=distribuidora, usina__cliente=cliente)
            .values_list('referencia', flat=True)
            .distinct()
            .order_by('-referencia')
        )

    def obter_cliente_referencia_distribuidora_padrao(self, administrador):
        organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
        clientes = Cliente.objects.filter(organizacao=organizacao)

        for cliente in clientes:
            distribuidoras_cliente = Cliente_Distribuidora.objects.filter(cliente_id=cliente).select_related('distribuidora')

            for cliente_distribuidora in distribuidoras_cliente:
                distribuidora_real = cliente_distribuidora.distribuidora.distribuidora  
                referencias = self.obter_referencias_por_distribuidora(distribuidora_real,cliente=cliente)
                
                if referencias:
                    return cliente, referencias[0], distribuidora_real  

        return None, None, None  
    
    def obter_referencia_distribuidora_padrao(self, cliente):

        distribuidoras_cliente = Cliente_Distribuidora.objects.filter(cliente_id=cliente).select_related('distribuidora')

        for cliente_distribuidora in distribuidoras_cliente:
            distribuidora_real = cliente_distribuidora.distribuidora.distribuidora  
            referencias = self.obter_referencias_por_distribuidora(distribuidora_real,cliente)
            
            if referencias:
                return referencias[0], distribuidora_real  

        return None, None 
    
    def consumo_total(self, distribuidora, cliente_id):
        referencias_com_soma = {}

        resultados = (
            ConsumoFaturado.objects
            .filter(
                fatura__distribuidora_id=distribuidora, 
                fatura__unidade_consumidora__cliente__user_id=cliente_id  
            )
            .values('fatura__referencia')
            .annotate(soma_qtdconsumo=Sum('quantidade_kwh'))
        )

        for resultado in resultados:
            referencia = resultado['fatura__referencia']
            soma_qtdconsumo = resultado['soma_qtdconsumo']

            if referencia:
                referencias_com_soma[referencia] = round(soma_qtdconsumo, 2)
        return referencias_com_soma

    def desconto_cliente(self, cliente, distribuidora_id):
        try:
            distribuidora = Distribuidora.objects.get(id=distribuidora_id)
            distribuidora_organizacao = Organizacao_Distribuidora.objects.filter(distribuidora=distribuidora).first()
            if not distribuidora_organizacao:
                return Decimal(0)
            cliente_distribuidora = Cliente_Distribuidora.objects.filter(cliente_id=cliente, distribuidora=distribuidora_organizacao).first()
            if not cliente_distribuidora:
                return Decimal(0)

            desconto = Decimal(cliente_distribuidora.desconto) / Decimal(100.0)
            return desconto

        except (Distribuidora.DoesNotExist, Organizacao_Distribuidora.DoesNotExist, Cliente_Distribuidora.DoesNotExist):
            return Decimal(0)

    def format_currency(self,value):
        """ Formata valores para moeda sem símbolo. """
        return locale.currency(value, grouping=True, symbol=False)

    def get_cliente(self,cliente):
        """ Obtém cliente pelo ID e retorna um dicionário com informações. """
        if not cliente or not hasattr(cliente, 'user') or not cliente.user:
            return {"id": None, "nome": "Cliente não encontrado"}
        return {"id": cliente.user.id, "nome": cliente.user.first_name or "Nome não informado"}

    def get_distribuidora(self,distribuidora):
        """ Obtém distribuidora pelo ID e retorna um dicionário com informações. """
        #distribuidora = Distribuidora.objects.filter(id=distribuidora_id).first()
        if not distribuidora:
            raise HttpError(404, "Distribuidora não encontrada")
        return {"id": distribuidora.id, "nome": distribuidora.nome}

    def calcular_dados_financeiros(self, cliente_id, distribuidora_id, referencia):

        """ Calcula valores financeiros do cliente. """
        credito_bruto = EnergiaCompensada.get_credito_bruto_total(cliente_id, distribuidora_id, referencia)
        soma_faturas = Fatura.soma_valores_usinas(distribuidora_id, cliente_id, referencia) or 0
        valor_desconto = self.desconto_cliente(cliente_id, distribuidora_id)
         
        soma_faturas = Decimal(soma_faturas)  

        desconto = max(Decimal(0), (Decimal(credito_bruto) - Decimal(soma_faturas)) * Decimal(valor_desconto))
        valor_a_receber = ((Decimal(credito_bruto) - soma_faturas) - desconto).quantize(Decimal('0.00'))

        return {
            "credito_bruto": self.format_currency(credito_bruto),
            "desconto_do_cliente": self.format_currency(Decimal(credito_bruto) - ((Decimal(credito_bruto) - soma_faturas) - desconto)),
            "soma_faturas": self.format_currency(soma_faturas.quantize(Decimal('0.00'))),
            "valor_a_receber": self.format_currency(valor_a_receber),
        }
    
    def obter_relatorio(self, cliente_id, distribuidora_id, referencia):
        """ Obtém informações do relatório mensal. """
        relatorio = RelatorioMensal.objects.select_related("valores_totais").filter(
            cliente_id=cliente_id, distribuidora_id=distribuidora_id, referencia=referencia
        ).first()

        return {
            "acumulado": relatorio.valores_totais.acumulado_total if relatorio and relatorio.valores_totais else Decimal("0.00"),
            "injecao_total": relatorio.valores_totais.injecao_total if relatorio and relatorio.valores_totais else Decimal("0.00"),
            "credito_compensado": relatorio.valores_totais.credito_compensado_total if relatorio and relatorio.valores_totais else Decimal("0.00"),
        }
    
    def obter_referencias_geradores(self,gerador):
        usina = Usinas.objects.filter(gerador=gerador).first()
        referencias = self.referencias_usinas(usina)
        if referencias:
            return referencias[0], usina
        
        return None, None 

    def referencias_usinas(self, usina):

        if usina:
            referencias = RelatorioMensal.objects.filter(usina=usina).values_list('referencia', flat=True)
            referencias_unicas = {referencia for referencia in referencias}
            referencias_ordenadas = sorted(referencias_unicas, reverse=True)
            return referencias_ordenadas
        else:
            return None
    
    def obter_relatorio_usina(
        self,
        referencia: date,
        usina: Any,  # substitua Any pelo tipo correto, ex: Usinas
        cliente_id: int,
    ) -> Dict[str, Any]:
        """
        Obtém o relatório de uma usina para a referência e cliente informados.

        Args:
            referencia (date): A data de referência (geralmente o primeiro dia do mês).
            usina (Usinas): Instância da usina.
            cliente_id (int): ID do cliente.

        Returns:
            dict: Dicionário contendo os dados do relatório da usina.

        Raises:
            Http404: Se o cliente ou o relatório não forem encontrados.
            ValueError: Se ocorrer um erro inesperado durante a obtenção do relatório.
        """
        try:
            cliente = get_object_or_404(Cliente, user_id=cliente_id)
        except Exception as e:
            raise Http404("Cliente não encontrado.") from e

        try:
            relatorio = RelatorioMensal.objects.get(
                usina=usina,
                referencia=referencia,
                cliente=cliente,
            )
        except RelatorioMensal.DoesNotExist as e:
            raise Http404(
                "Relatório não encontrado para a usina e referência informadas."
            ) from e
        except Exception as e:
            raise ValueError("Erro ao obter o relatório da usina.") from e

        valor_usina: Dict[str, Any] = {
            "distribuidora": relatorio.distribuidora,
            "uc": usina.uc,
            "nome": usina.nome,
            "referencia": relatorio.referencia,
            "valor_fatura": relatorio.valor_fatura,
            "desconto": relatorio.desconto,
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
            "cliente": relatorio.cliente,
            "usina": relatorio.usina,
            "valores_totais": relatorio.valores_totais,
            "status": relatorio.status,
        }

        return valor_usina

    