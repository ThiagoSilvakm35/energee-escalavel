from usinas.models import Usinas
from distribuidoras.models import Distribuidora,Cliente_Distribuidora
from usuarios.models import Cliente,UnidadeConsumidora
from datetime import date, datetime
from dateutil.relativedelta import relativedelta
from django.db.models import Avg, OuterRef, Subquery, Exists,Sum
from django.db.models.functions import TruncMonth
from decimal import Decimal
from django.shortcuts import get_object_or_404
from faturas.models import RelatorioAzul,SaldoGeracao,EnergiaCompensada, ConsumoFaturado, Fatura
from decimal import Decimal, InvalidOperation,DivisionUndefined
from typing import Dict, List, Optional
from django.db import transaction
from typing import Dict, Any
from relatorios.models import (
    RelatorioMensal,
    ValoresTotais,
    RelatorioMensalAudit,
    ValoresTotaisAudit,
    ListaBeneficiarias,
    UsinasListaBeneficiarias,
    ConsumidoresListaBeneficiarias,
    ValidacaoDistribuicao
)

import time
import os
import hashlib
from django.db.models import Avg, Count
from faturas.models import EnergiaCompensada
from collections import defaultdict

class Relatorios_Services:

    def __init__(self, cliente_id, distribuidora_id):
        self.cliente = Cliente.objects.filter(user_id=cliente_id).first()
        self.distribuidora = Distribuidora.objects.filter(id=distribuidora_id).first()
        self.usinas = Usinas.objects.filter(cliente_id=cliente_id, distribuidora_id=distribuidora_id)
        self.ids_usinas = Usinas.get_ids_usinas(cliente_id,distribuidora_id)

    def _referencia_anterior(self, referencia: date) -> datetime:
        """
        Retorna a referência do mês anterior.

        Args:
            referencia (date): Data de referência atual.

        Returns:
            datetime: Data representando o primeiro dia do mês anterior.
        """
        return datetime(referencia.year, referencia.month, 1) - relativedelta(months=1)

    def _gera_hash(self) -> str:
        """Gera um hash único baseado no timestamp atual e na UC do cliente.

        Returns:
            str: Hash SHA-256 gerado.
        """
        timestamp: str = str(time.time())
        data_to_hash: str = f"{timestamp}-{self.cliente.user.username}"
        
        hash_object: hashlib._hashlib.HASH = hashlib.sha256(data_to_hash.encode())
        return hash_object.hexdigest()
    
    def _injetada_individual(self, usina_id, referencia):
        usina = get_object_or_404(Usinas, id=usina_id)
        referencia_anterior = self._referencia_anterior(referencia)

        valor_usina = SaldoGeracao.get_saldo_geracao(self.cliente.user.id,usina.uc,referencia)
        valor_anterior_usina = SaldoGeracao.get_saldo_geracao(self.cliente.user.id,usina.uc,referencia_anterior)


        if not valor_usina:
            valor_usina = {}

        if not valor_anterior_usina:
            valor_anterior_usina = {}


        consumo = Decimal(valor_usina.get("consumo_ponta", 0)) 
        consumo_fp = Decimal(valor_usina.get("consumo_fora_ponta", 0)) 
        geracao = Decimal(valor_usina.get("energia_injetada_ponta", 0)) 
        geracao_fp = Decimal(valor_usina.get("energia_injetada_fora_ponta", 0)) 
        saldo_final_atual = Decimal(valor_usina.get("saldo_final", 0) or 0)  
        saldo_final_anterior = Decimal(valor_anterior_usina.get("saldo_final", 0) or 0) 

        acumulado = saldo_final_atual - saldo_final_anterior 
        
        
        
        
        if usina.ponta:
            injetada_fp = max(0, Decimal(geracao_fp) - Decimal(consumo_fp)) 
            injetada = max(0, Decimal(geracao) - Decimal(consumo)) 
            injetada = (injetada * Decimal(1.62)) + injetada_fp 
        else:
            if geracao_fp < consumo_fp:
                injetada = 0
            else:
                injetada = (geracao_fp - consumo_fp) - acumulado 
        
        return max(Decimal(injetada), 0)
    
    def _injetada_total(self, referencia: datetime) -> Decimal:
        """
        Retorna o valor total da injeção de energia para todas as usinas de um cliente e distribuidora.
        
        Args:
            referencia (datetime): A referência da injeção (mês/ano).

        Returns:
            Decimal: O total da energia injetada por todas as usinas.
        """
        total_injecao = Decimal(0)

        for usina_id in self.ids_usinas:
            total_injecao += self._injetada_individual(usina_id, referencia)

        return total_injecao
    
    def _split_credito_inicial(self, credito_compensado, injecao, injecao_total):
        if injecao_total == 0:
            return 0
        try:
            split = Decimal(credito_compensado) * (Decimal(injecao) / Decimal(injecao_total))
            return Decimal(split)
        except DivisionUndefined:
            return 0
        
    def _split_credito(
            self,
            credito_compensado: Decimal,
            injecao: Decimal,
            soma_injecao: Decimal,
            armazenamento_total: Dict[str, Dict[str, Decimal]],
            referencia_anterior: str,
            uc_usina: str
        ) -> Decimal:
            """
            Calcula a divisão de crédito compensado proporcionalmente à injeção e ao armazenamento total.
            """

            try:
                credito_compensado = Decimal(credito_compensado)
                injecao = round(Decimal(injecao))
                soma_injecao = Decimal(soma_injecao)

                total_anterior_usina = armazenamento_total.get(referencia_anterior.strftime("%Y-%m-%d") , {}).get(uc_usina, Decimal(0))
                total_referencia_anterior = armazenamento_total.get(referencia_anterior.strftime("%Y-%m-%d") , {})
                referencia_anterior_total_sum = sum(total_referencia_anterior.values())

                if soma_injecao == 0:
                    return Decimal(0)
                
                if soma_injecao > credito_compensado:
                    split = credito_compensado * (injecao / soma_injecao)
                else:
                    split = soma_injecao * (injecao / soma_injecao)
                    try:
                       acrescimo = (
                            (credito_compensado - soma_injecao) * total_anterior_usina / referencia_anterior_total_sum
                        )
                       
                        
                    except (ZeroDivisionError, InvalidOperation):
                        acrescimo = Decimal(0)
                    
                    split += acrescimo

                return Decimal(split)

            except (InvalidOperation, TypeError, ValueError):
                return Decimal(0)
    
    def _credito_por_usina_copel(self, referencia) -> dict:
        """
        Calcula créditos por usina para Copel.
        """
        
        usinas_map = {usina.id: usina for usina in Usinas.objects.filter(id__in=self.ids_usinas)}
        
        creditos_por_usina = RelatorioAzul.objects.filter(
            cliente_id=self.cliente.user.id, 
            distribuidora_id=self.distribuidora.id, 
            referencia=referencia, 
            usina_id__in=self.ids_usinas,
            unidade_consumidora__isnull=False
        ).values('usina_id').annotate(
            total_credito=Sum('credito_utilizado')
        ).values_list('usina_id', 'total_credito')
        
        
        credito_usina = {usina.uc: Decimal(0) for usina in usinas_map.values()}
        
        for usina_id, credito_total in creditos_por_usina:
            usina = usinas_map.get(usina_id)
            if usina:
                credito_convertido = credito_total or Decimal(0)
                credito_usina[usina.uc] = credito_convertido

        return credito_usina
    
    def _credito_por_usina(self, referencia, armazenamento_total) -> dict:

        """
        Gera o dicionário de créditos acumulados diretamente, sem criar uma lista intermediária.

        Args:
            referencia (datetime): Data de referência para calcular os créditos.
            armazenamento_total (Decimal): Valor total de armazenamento disponível.

        Returns:
            dict: Dicionário acumulado {uc: credito_total}.
        """
        credito_usina = {}
        referencia_anterior = self._referencia_anterior(referencia)
        
        credito_compensado = EnergiaCompensada.get_total_energia_compensada(self.cliente.user.id, self.distribuidora.id, referencia)
        injecao_total = self._injetada_total(referencia)  

        for usina_id in self.ids_usinas:
            usina = Usinas.objects.filter(id=usina_id).first()
            if not usina:
                continue 
            
            injecao = self._injetada_individual(usina_id, referencia)

            if usina.consumidores_exclusivos:
                # Obtém a lista de todas as compensações por UC
                compensacoes_por_uc = EnergiaCompensada.get_credito_compensado_por_uc(
                    self.cliente.user.id,
                    self.distribuidora.id,
                    referencia
                )
                
                # Filtra apenas as UCs vinculadas a esta usina específica
                ucs_vinculadas = UnidadeConsumidora.objects.filter(
                    usina=usina
                ).values_list('user__username', flat=True)
                
                # Soma os valores das UCs vinculadas
                split_credito = Decimal(0)
                for comp in compensacoes_por_uc:
                    if comp['unidade_consumidora'] in ucs_vinculadas:
                        valor_comp = Decimal(str(comp['credito_compensado']))
                        split_credito += valor_comp

            else:
                primeira_referencia = RelatorioMensal.get_primeira_referencia(cliente_id=self.cliente.user.id,distribuidora_id=self.distribuidora.id)
                if not primeira_referencia:
                    split_credito = self._split_credito_inicial(credito_compensado,injecao,injecao_total)
                else:
                    split_credito = self._split_credito(credito_compensado, injecao, injecao_total, armazenamento_total, referencia_anterior, usina.uc) 
            
            if usina.uc in credito_usina:
                credito_usina[usina.uc] += split_credito
            else:
                credito_usina[usina.uc] = split_credito
                    
        return credito_usina

    def _valor_bruto_usinas(self, credito_por_usina: dict, referencia: datetime) -> dict:
        """
        Calcula o valor do crédito bruto proporcional para cada usina com base nos créditos compensados.

        O método distribui o valor total do crédito bruto proporcionalmente entre as usinas, 
        considerando os créditos compensados por cada uma.

        Args:
            credito_por_usina (dict): Dicionário contendo os créditos compensados por usina, 
                                    onde as chaves são as UCs das usinas e os valores são 
                                    os montantes de crédito compensado.
            referencia (datetime): Data de referência para cálculo do crédito bruto no formato YYYYMMDD.

        Returns:
            dict: Dicionário contendo os valores de crédito bruto proporcional por usina, 
                onde as chaves são as UCs das usinas e os valores são os montantes de crédito bruto proporcional.
        """
        soma_creditos = sum(credito_por_usina.values())  # Soma total dos crédito
        credito_bruto_total = EnergiaCompensada.get_credito_bruto_total(self.cliente.user.id, self.distribuidora.id, referencia)

        if soma_creditos == 0:
            return {usina_uc: Decimal(0) for usina_uc in credito_por_usina}  # Retorna 0 para todas as usinas se a soma for 0

        return {
            usina_uc: (credito_compensado / soma_creditos) * credito_bruto_total
            for usina_uc, credito_compensado in credito_por_usina.items()
        }
    
    def _valor_bruto_usinas_copel(self, referencia) -> dict:
                    
        valor_bruto_usinas = {}
        
        usinas_dict = {
            usina.id: usina for usina in Usinas.objects.filter(id__in=self.ids_usinas)
        }
        
        creditos_todos = RelatorioAzul.objects.filter(
            cliente_id=self.cliente.user.id, 
            distribuidora_id=self.distribuidora.id, 
            referencia=referencia, 
            usina_id__in=self.ids_usinas,
            unidade_consumidora__isnull=False,         
            unidade_consumidora__concorrente=False
        ).values('usina_id', 'unidade_consumidora__user__username', 'credito_utilizado')

          
        # Agrupa créditos por unidade consumidora
        creditos_por_consumidor = {}
        for credito in creditos_todos:
            uc = str(credito['unidade_consumidora__user__username'])
            valor_credito = credito['credito_utilizado']
            
            if uc not in creditos_por_consumidor:
                creditos_por_consumidor[uc] = []
            
            creditos_por_consumidor[uc].append(valor_credito)
            
        if self.distribuidora.id == int(os.getenv('COPEL_ID')):
            EnergiaCompensada.validacao_credito_bruto_copel(self.cliente.user.id, self.distribuidora.id, referencia, creditos_por_consumidor)     
        elif self.distribuidora.id == int(os.getenv('CELESC_ID')):
            EnergiaCompensada.validacao_credito_bruto_celesc(self.cliente.user.id, self.distribuidora.id, referencia, creditos_por_consumidor)     


        creditos_por_usina = {}
        for credito in creditos_todos:
            usina_id = credito['usina_id']
            if usina_id not in creditos_por_usina:
                creditos_por_usina[usina_id] = {}

            uc_consumidor = str(credito['unidade_consumidora__user__username'])
            valor_credito = credito['credito_utilizado']
            creditos_por_usina[usina_id][uc_consumidor] = valor_credito


        for usina_id in self.ids_usinas:
            if usina_id not in usinas_dict:
                continue
                
            usina = usinas_dict[usina_id]
            
            creditos_utilizados = creditos_por_usina.get(usina_id, {})  
            
            if not creditos_utilizados:
                valor_bruto_usinas[usina.uc] = 0
                continue
        
            if self.distribuidora.id == int(os.getenv('COPEL_ID')):
                creditos_brutos_por_uc = EnergiaCompensada.get_credito_bruto_por_uc_copel(
                    cliente_id=self.cliente.user.id,
                    distribuidora_id=self.distribuidora.id, 
                    referencia=referencia,
                    creditos_utilizados=creditos_utilizados,
                    usina=usina.uc
                )
            elif self.distribuidora.id == int(os.getenv('CELESC_ID')):
                creditos_brutos_por_uc = EnergiaCompensada.get_credito_bruto_por_uc_celesc(
                    cliente_id=self.cliente.user.id,
                    distribuidora_id=self.distribuidora.id, 
                    referencia=referencia,
                    creditos_utilizados=creditos_utilizados,
                    usina=usina.uc
                )
            credito_bruto_total = sum(item['credito_bruto'] for item in creditos_brutos_por_uc)
            
            valor_bruto_usinas[usina.uc] = credito_bruto_total
        return valor_bruto_usinas
    


    def _valor_bruto_usinas_copel_backup(self, referencia) -> dict:
                    
        valor_bruto_usinas = {}
        
        usinas_dict = {
            usina.id: usina for usina in Usinas.objects.filter(id__in=self.ids_usinas)
        }
        
        creditos_todos = RelatorioAzul.objects.filter(
            cliente_id=self.cliente.user.id, 
            distribuidora_id=self.distribuidora.id, 
            referencia=referencia, 
            usina_id__in=self.ids_usinas,
            unidade_consumidora__isnull=False,         
            unidade_consumidora__concorrente=False
        ).values('usina_id', 'unidade_consumidora__user__username', 'credito_utilizado')

          
        # Agrupa créditos por unidade consumidora
        creditos_por_consumidor = {}
        for credito in creditos_todos:
            uc = str(credito['unidade_consumidora__user__username'])
            valor_credito = credito['credito_utilizado']
            
            if uc not in creditos_por_consumidor:
                creditos_por_consumidor[uc] = []
            
            creditos_por_consumidor[uc].append(valor_credito)
            
        
        if self.distribuidora.id == int(os.getenv('COPEL_ID')):
            EnergiaCompensada.validacao_credito_bruto_copel(self.cliente.user.id, self.distribuidora.id, referencia, creditos_por_consumidor)     
        elif self.distribuidora.id == int(os.getenv('CELESC_ID')):
            EnergiaCompensada.validacao_credito_bruto_celesc(self.cliente.user.id, self.distribuidora.id, referencia, creditos_por_consumidor)     


        creditos_por_usina = {}
        for credito in creditos_todos:
            usina_id = credito['usina_id']
            if usina_id not in creditos_por_usina:
                creditos_por_usina[usina_id] = {}

            uc_consumidor = str(credito['unidade_consumidora__user__username'])
            valor_credito = credito['credito_utilizado']
            creditos_por_usina[usina_id][uc_consumidor] = valor_credito

        for usina_id in self.ids_usinas:
            if usina_id not in usinas_dict:
                continue
                
            usina = usinas_dict[usina_id]
            
            creditos_utilizados = creditos_por_usina.get(usina_id, {})  
            
            if not creditos_utilizados:
                valor_bruto_usinas[usina.uc] = 0
                continue
        
            if self.distribuidora.id == int(os.getenv('COPEL_ID')):
                creditos_brutos_por_uc = EnergiaCompensada.get_credito_bruto_por_uc_copel(
                    cliente_id=self.cliente.user.id,
                    distribuidora_id=self.distribuidora.id, 
                    referencia=referencia,
                    creditos_utilizados=creditos_utilizados,
                    usina=usina.uc
                )
            elif self.distribuidora.id == int(os.getenv('CELESC_ID')):
                creditos_brutos_por_uc = EnergiaCompensada.get_credito_bruto_por_uc_celesc(
                    cliente_id=self.cliente.user.id,
                    distribuidora_id=self.distribuidora.id, 
                    referencia=referencia,
                    creditos_utilizados=creditos_utilizados,
                    usina=usina.uc
                )
            credito_bruto_total = sum(item['credito_bruto'] for item in creditos_brutos_por_uc)
            
            valor_bruto_usinas[usina.uc] = credito_bruto_total
        return valor_bruto_usinas

  



    def _calcular_descontos_consumidor(self, valor_bruto_usinas: dict) -> dict:
        """
        Calcula o valor final para o consumidor após aplicar o desconto do cliente (percentual) sobre o valor bruto das usinas.

        Args: 
            valor_bruto_usinas (dict): Dicionário com os valores brutos das usinas {uc: valor_bruto}.
            referencia (datetime): Ano/Mês/Dia da fatura (YYYYMMDD).

        Returns:
            dict: Dicionário com os valores finais após desconto {uc: valor_final}.
        """
        descontos_por_usina = {}

        for uc, valor_bruto in valor_bruto_usinas.items():
            # Obter o desconto do cliente (percentual, ex: 0.15 para 15%)
            desconto_cliente = Cliente_Distribuidora.get_desconto_cliente(self.cliente.user.id, self.distribuidora.id)
            try:
                desconto_percentual = Decimal(str(desconto_cliente))
            except (InvalidOperation, TypeError, ValueError):
                desconto_percentual = Decimal(0)

            # Calcula o valor final: valor_bruto - (valor_bruto * desconto_percentual)
            try:
                valor_final = Decimal(valor_bruto) - (Decimal(valor_bruto) * desconto_percentual)
                print(uc)
                print(f'valor_final = {valor_final}')
            except (InvalidOperation, TypeError, ValueError):
                valor_final = Decimal(valor_bruto)

            descontos_por_usina[uc] = valor_final

        return descontos_por_usina

    def _calcular_desconto_gestao(self, valor_bruto_usinas: dict, desconto_consumidor: dict) -> dict:
        """
        Calcula o valor final após aplicar o desconto de gestão (porcentagem do gerador) sobre o valor bruto
        e, em seguida, subtrai o desconto do consumidor já aplicado (valor monetário).

        Args:
            valor_bruto_usinas (dict): Dicionário com os valores brutos das usinas {uc: valor_bruto}.
            desconto_consumidor (dict): Dicionário com os valores de desconto do cliente já calculados {uc: desconto_cliente_valor}.

        Returns:
            dict: Dicionário com os valores finais após desconto de gestão e subtração do desconto do consumidor {uc: valor_final}.
        """
        descontos_gestao_por_usina = {}

        for uc, valor_bruto in valor_bruto_usinas.items():
            # Obter a porcentagem de desconto do gerador (desconto de gestão)
            desconto_gestao = Usinas.get_desconto_gestao(uc)
            try:
                desconto_percentual = Decimal(str(desconto_gestao))
            except (InvalidOperation, TypeError, ValueError):
                desconto_percentual = Decimal(0)

            try:
                # Aplica o desconto de gestão sobre o valor bruto
                valor_pos_gestao = Decimal(valor_bruto) * desconto_percentual
                # Subtrai o desconto do consumidor (valor já calculado)
                valor_pos_consumidor = Decimal(desconto_consumidor.get(uc, 0))
                valor_final = valor_pos_consumidor - valor_pos_gestao
                valor_final = valor_final.quantize(Decimal('0.00'))  # Garantir formato de moeda
            except (InvalidOperation, TypeError, ValueError):
                valor_final = Decimal(0).quantize(Decimal('0.00'))

            descontos_gestao_por_usina[uc] = valor_final

        return descontos_gestao_por_usina

    def _calcular_descontos_faturas(self, desconto_gestao: dict, referencia: datetime) -> dict:
        """
        Calcula o valor do desconto de gestão subtraído do valor da fatura (saldo de geração) para cada usina.

        Args:
            desconto_gestao (dict): Dicionário com os valores de desconto de gestão já aplicados {uc: valor}.
            referencia (datetime): Data de referência.

        Returns:
            dict: Dicionário com o valor final (desconto de gestão - valor da fatura) por usina.
        """
        descontos_por_usina = {}

        for uc, valor_gestao in desconto_gestao.items():
            # Obtém o saldo de geração da usina
            saldo_geracao = SaldoGeracao.get_saldo_geracao(self.cliente.user.id, uc, referencia)
            valor_fatura_saldo = Decimal(saldo_geracao.get('fatura', 0) or 0)

            try:
                valor_final = (Decimal(valor_gestao) - valor_fatura_saldo).quantize(Decimal('0.00'))
            except Exception:
                valor_final = Decimal(0).quantize(Decimal('0.00'))

            descontos_por_usina[uc] = valor_final

        return descontos_por_usina

    def _calcular_preco_energia(self,creditos_usinas: dict, valor_usinas: dict) -> dict:
        """
        Calcula o preço de energia para cada usina.

        Args:
            creditos_usinas (dict): Dicionário com os créditos das usinas {uc: credito}.
            valor_usinas (dict): Dicionário com o valor  das usinas {uc: valor}.

        Returns:
            dict: Dicionário com o preço de energia por usina {uc: preco}.
        """
        preco_energia = {}

        for uc, credito in creditos_usinas.items():
            try:
                valor = valor_usinas.get(uc, Decimal(0))
                preco = Decimal(valor) / Decimal(credito) if credito != 0 else Decimal(0)
                preco = preco.quantize(Decimal('0.000'))  # Formatar para 3 casas decimais
            except Exception:
                preco = Decimal(0)

            preco_energia[uc] = preco

        return preco_energia

    def _criar_relatorio(
        self,
        armazenamento_total: Dict[str, Decimal],
        armazenamento_mensal: Dict[str, Decimal],
        creditos_usinas: Dict[str, Decimal],
        valor_bruto_usinas: Dict[str, Decimal],
        preco_bruto: Dict[str, Decimal],
        desconto_consumidor: Dict[str, Decimal],
        preco_consumidor: Dict[str, Decimal],
        desconto_gestao: Dict[str, Decimal],
        preco_gestao: Dict[str, Decimal],
        desconto_fatura: Dict[str, Decimal],
        preco_fatura: Dict[str, Decimal],
        referencia: datetime,
        valores_totais: Any
    ) -> List[RelatorioMensal]:
         
        """
        Cria instâncias de RelatorioMensal consolidando os valores passados nos parâmetros.

        Args:
            armazenamento_total (dict): Armazenamento total por unidade consumidora.
            armazenamento_mensal (dict): Armazenamento mensal por unidade consumidora.
            creditos_usinas (dict): Créditos das usinas por unidade consumidora.
            valor_bruto_usinas (dict): Valores brutos das faturas por unidade consumidora.
            preco_bruto (dict): Preço bruto por unidade consumidora.
            desconto_fatura (dict): Desconto aplicado na fatura por unidade consumidora.
            preco_fatura (dict): Preço final da fatura por unidade consumidora.
            desconto_cliente (dict): Desconto aplicado ao cliente por unidade consumidora.
            preco_cliente (dict): Preço final para o cliente por unidade consumidora.
            desconto_gestao (dict): Desconto aplicado pela gestão por unidade consumidora.
            preco_gestao (dict): Preço final da gestão por unidade consumidora.
            referencia (datetime): Data de referência do relatório.
            valores_totais (object): Instância de valores_totais.

        Returns:
            List[RelatorioMensal]: Lista de instâncias do modelo `RelatorioMensal`.
        """

        relatorios = []

        for uc in valor_bruto_usinas.keys():
            # Obtém os dados do saldo de geração da usina
            saldo_geracao_usina = SaldoGeracao.get_saldo_geracao(self.cliente.user.id, uc, referencia)

            # Obtém a usina associada à unidade consumidora
            usina = Usinas.objects.filter(uc=uc).first()
            if not usina:
                continue

            
            # Obtém a quantidade de energia injetada individualmente pela usina
            injetada = self._injetada_individual(usina.id, referencia)

            # Obtém o desconto diretamente da usina pela relação com a fatura
            desconto_gestao_usina = Decimal(
                usina.desconto_gestao if usina else 0
            )

            # Obtém se os consumidores são exclusivos diretamente da fatura
            consumidores_exclusivos = usina.consumidores_exclusivos if usina else False
            
            referencia_str = referencia.strftime('%Y-%m-%d')

            # Criar instância do relatório
            relatorios.append(
                RelatorioMensal(
                    referencia=referencia,
                    valor_fatura=Decimal(saldo_geracao_usina.get("fatura", 0)),
                    desconto=desconto_gestao_usina,  
                    consumidores_exclusivos=consumidores_exclusivos,  
                    geracao=Decimal(saldo_geracao_usina.get("energia_injetada_ponta", 0)),
                    geracao_fp=Decimal(saldo_geracao_usina.get("energia_injetada_fora_ponta", 0)),  
                    consumo=Decimal(saldo_geracao_usina.get("consumo_ponta", 0)),
                    consumo_fp=Decimal(saldo_geracao_usina.get("consumo_fora_ponta", 0)),  
                    injetada=Decimal(injetada),
                    acumulado_usina=Decimal(saldo_geracao_usina.get("saldo_final", 0)),
                    creditos_compensado_usina=Decimal(creditos_usinas.get(uc, 0)),
                    armazenamento_mensal=Decimal(armazenamento_mensal.get(referencia_str, {}).get(uc, Decimal('0'))),
                    armazenamento_total=Decimal(armazenamento_total.get(referencia_str, {}).get(uc, Decimal('0'))),
                    valor_bruto_usina=Decimal(valor_bruto_usinas.get(uc, 0)),
                    preco_bruto=Decimal(preco_bruto.get(uc, 0)),
                    desconto_fatura=Decimal(desconto_fatura.get(uc, 0)),
                    preco_fatura=Decimal(preco_fatura.get(uc, 0)),
                    desconto_cliente=Decimal(desconto_consumidor.get(uc, 0)),
                    preco_cliente=Decimal(preco_consumidor.get(uc, 0)),
                    desconto_gestao=Decimal(desconto_gestao.get(uc, 0)),
                    preco_gestao=Decimal(preco_gestao.get(uc, 0)),
                    desconto_final=Decimal(desconto_fatura.get(uc, 0)),
                    preco_final=Decimal(preco_fatura.get(uc, 0)),
                    valores_totais=valores_totais,
                    cliente_id = self.cliente.user.id,
                    distribuidora_id = self.distribuidora.id,
                    usina=usina,
                    status=True
                )
            )

        return relatorios

    def _valores_totais_relatorio(self, referencia: datetime) -> dict:
        """
        Calcula e retorna os valores totais do relatório para a referência informada.

        Este método consolida os valores totais, incluindo créditos compensados, 
        crédito bruto, injeção total e saldo acumulado para o cliente e distribuidora.

        Args:
            referencia (datetime): Data de referência no formato YYYYMMDD.

        Returns:
            dict: Dicionário contendo os valores totais do relatório, estruturado da seguinte forma:
                {
                    "credito_compensado_total": Decimal,
                    "credito_bruto_total": Decimal,
                    "injecao_total": Decimal,
                    "acumulado_total": Decimal
                }
        """
        valores_totais = {}

        credito_compensado_total = Decimal(EnergiaCompensada.get_total_energia_compensada(
            self.cliente.user.id, self.distribuidora.id, referencia
        ) or 0)
        credito_bruto_total = Decimal(EnergiaCompensada.get_credito_bruto_total(
            self.cliente.user.id, self.distribuidora.id, referencia
        ) or 0)
        injecao_total = Decimal(self._injetada_total(referencia) or 0)
        acumulado_total = Decimal(RelatorioAzul.get_saldo_final_cliente(
            referencia, self.cliente.user.id, self.distribuidora.id
        ) or 0)

        valores_totais["credito_compensado_total"] = credito_compensado_total
        valores_totais["credito_bruto_total"] = credito_bruto_total
        valores_totais["injecao_total"] = injecao_total
        valores_totais["acumulado_total"] = acumulado_total
        
        try:
            with transaction.atomic():
               valores_totais_instance = ValoresTotais.objects.create(
                    credito_compensado_total=credito_compensado_total,
                    credito_bruto_total=credito_bruto_total,
                    injecao_total=injecao_total,
                    acumulado_total=acumulado_total
                )

        except Exception as e:
            valores_totais["error"] = f"Erro ao salvar valores totais: {str(e)}"

        return valores_totais_instance

    def _salvar_auditoria_relatorio(self, relatorio, usuario, tipo_acao):
        
        RelatorioMensalAudit.objects.create(
            relatorio_original=relatorio,
            referencia=relatorio.referencia,
            valor_fatura=relatorio.valor_fatura,
            desconto=relatorio.desconto,
            geracao=relatorio.geracao,
            geracao_fp=relatorio.geracao_fp,
            consumo=relatorio.consumo,
            consumo_fp=relatorio.consumo_fp,
            acumulado_usina=relatorio.acumulado_usina,
            injetada=relatorio.injetada,
            armazenamento_mensal=relatorio.armazenamento_mensal,
            armazenamento_total=relatorio.armazenamento_total,
            creditos_compensado_usina=relatorio.creditos_compensado_usina,
            valor_bruto_usina=relatorio.valor_bruto_usina,
            preco_bruto=relatorio.preco_bruto,
            desconto_fatura=relatorio.desconto_fatura,
            preco_fatura=relatorio.preco_fatura,
            desconto_cliente=relatorio.desconto_cliente,
            preco_cliente=relatorio.preco_cliente,
            desconto_gestao=relatorio.desconto_gestao,
            preco_gestao=relatorio.preco_gestao,
            consumidores_exclusivos=relatorio.consumidores_exclusivos,
            cliente=relatorio.cliente,
            distribuidora=relatorio.distribuidora,
            usina=relatorio.usina,
            valores_totais=relatorio.valores_totais,
            usuario_responsavel=usuario,
            tipo_acao=tipo_acao
        )

    def _salvar_auditoria_valores_totais(self,valores, usuario, tipo_acao):
        ValoresTotaisAudit.objects.create(
            valores_totais_original=valores,
            credito_compensado_total=valores.credito_compensado_total,
            credito_bruto_total=valores.credito_bruto_total,
            injecao_total=valores.injecao_total,
            acumulado_total=valores.acumulado_total,
            usuario_responsavel=usuario,
            tipo_acao=tipo_acao
        )

    def excluir_relatorios_por_referencia(self,referencia, usuario):
        """
        Exclui todos os Relatórios Mensais de uma determinada referência e salva na auditoria.

        Args:
            referencia (date): A data de referência dos relatórios a serem excluídos.
            usuario (User): O usuário que solicitou a exclusão.

        Returns:
            dict: Mensagem de sucesso indicando quantos relatórios foram excluídos.
        """
        
        # Obtém todos os relatórios da referência
        relatorios = RelatorioMensal.objects.filter(referencia=referencia,distribuidora_id=self.distribuidora,cliente_id=self.cliente)

        if not relatorios.exists():
            return {"msg": "Nenhum relatório encontrado para a referência fornecida."}

        # Lista para armazenar os IDs dos Valores Totais já registrados na auditoria
        valores_totais_auditados = set()

        for relatorio in relatorios:
            # Salva o Relatório Mensal na auditoria antes da exclusão
            self._salvar_auditoria_relatorio(relatorio, usuario, tipo_acao="Excluído")

            # Se for a primeira vez que encontramos esse `ValoresTotais`, registramos na auditoria
            if relatorio.valores_totais.id not in valores_totais_auditados:
                self._salvar_auditoria_valores_totais(relatorio.valores_totais, usuario, tipo_acao="Excluído")
                valores_totais_auditados.add(relatorio.valores_totais.id)

            # Exclui o relatório
            relatorio.delete()

        return {"msg": f"Todos os {relatorios.count()} relatórios da referência {referencia.strftime('%m-%Y')} foram excluídos e registrados na auditoria."}

    def relatorios_gerador(self,referencia,usina):

        #try:
        relatorio = RelatorioMensal.objects.get(usina=usina,referencia=referencia)
        valores_usina = {} 
        valores_usina['distribuidora'] = usina.distribuidora.id
        valores_usina['uc'] = usina.uc
        valores_usina['nome'] = usina.nome
        valores_usina['referencia'] = referencia
        valores_usina['geracao'] = relatorio.geracao
        valores_usina['consumo'] = relatorio.consumo
        valores_usina['geracaoFP'] = relatorio.geracao_fp
        valores_usina['consumoFP'] = relatorio.consumo_fp
        valores_usina['injetado'] = relatorio.injetada
        valores_usina['acumulado'] = relatorio.acumulado_usina
        valores_usina['injecao_individual'] = relatorio.injetada
        #valores_usina['Saldo_Final'] = relatorio.Saldo_Final
        #valores_usina['Credito_Bruto'] = relatorio.Credito_Bruto
        #valores_usina['injecao_Total'] = round(Decimal(relatorio.injecao_Total),2)
        #valores_usina['Credito_Compensado'] = relatorio.Credito_Compensado
        valores_usina['Cliente_id'] = usina.cliente.user.id
        valores_usina['compensado'] = relatorio.creditos_compensado_usina
        valores_usina['armazenamento_mensal'] = relatorio.armazenamento_mensal
        valores_usina['armazenamento_total'] = relatorio.armazenamento_total
        valores_usina['valor_bruto'] = relatorio.valor_bruto_usina
        valores_usina['split_bruto'] = relatorio.preco_bruto
        valores_usina['desconto_cliente'] = relatorio.desconto_cliente
        valores_usina['split_cliente'] = relatorio.preco_cliente
        valores_usina['desconto_gestao'] = relatorio.desconto_gestao
        valores_usina['split_gestao'] = relatorio.preco_gestao
        valores_usina['desconto_fatura'] = relatorio.desconto_fatura
        valores_usina['split_fatura'] = relatorio.preco_fatura
        #valores_usina['desconto_imposto'] = relatorio.desconto_imposto
        #valores_usina['split_imposto'] = relatorio.split_imposto
        valores_usina['fatura'] = relatorio.valor_fatura
        #valores_usina['valor_final'] = relatorio.valor_final
        valores_usina['Multiplos_Consumidores'] = relatorio.consumidores_exclusivos
        """ except:
            valores_usina = {} """
        
        return valores_usina
    
    def set_consumo_medio(self, unidades_consumidoras):
        """
        Atualiza o consumo médio das unidades consumidoras baseado nos últimos 12 meses de consumo.
        Considera apenas uma fatura por mês (a primeira encontrada) que tenha tipo_consumo='consumo'.
        OTIMIZADO: Faz uma única consulta para todas as unidades ao invés de uma por unidade.
        """ 
        if not unidades_consumidoras:
            return unidades_consumidoras
            
        data_atual = datetime.now()
        ultimos_12_meses = [
            (data_atual - relativedelta(months=i)).replace(day=1).date()
            for i in range(12)
        ]

        # Extrai os IDs das unidades para a consulta otimizada
        # UnidadeConsumidora usa user como chave primária, então usamos user_id
        unidades_ids = [u.user_id for u in unidades_consumidoras]
        
        # OTIMIZAÇÃO 1: Uma única consulta para todas as faturas de todas as unidades
        faturas_todas = (
            Fatura.objects
            .filter(
                unidade_consumidora_id__in=unidades_ids,
                referencia__in=ultimos_12_meses,
                tipo_fatura=Fatura.TipoFatura.CONSUMO
            )
            .select_related('unidade_consumidora')
            .annotate(
                mes=TruncMonth("referencia"),
                tem_consumo=Exists(
                    ConsumoFaturado.objects.filter(
                        fatura_id=OuterRef("id"),
                        tipo_consumo__icontains="consumo"
                    )
                )
            )
            .filter(tem_consumo=True)
            .order_by("unidade_consumidora_id", "mes", "id")
        )

        # OTIMIZAÇÃO 2: Uma única consulta para todos os consumos faturados
        faturas_ids = list(faturas_todas.values_list('id', flat=True))
        
        consumos_faturados = {
            cf.fatura_id: cf.quantidade_kwh
            for cf in ConsumoFaturado.objects.filter(
                fatura_id__in=faturas_ids,
                tipo_consumo__icontains="consumo"
            ).select_related('fatura')
        }

        # Organiza as faturas por unidade e mês
        unidades_faturas = {}
        for fatura in faturas_todas:
            unidade_id = fatura.unidade_consumidora_id
            mes = fatura.referencia.replace(day=1)
            
            if unidade_id not in unidades_faturas:
                unidades_faturas[unidade_id] = {}
            
            # Pega apenas a primeira fatura de cada mês
            if mes not in unidades_faturas[unidade_id]:
                unidades_faturas[unidade_id][mes] = fatura.id

        # Calcula a média para cada unidade
        for unidade in unidades_consumidoras:
            # UnidadeConsumidora usa user como chave primária
            faturas_distintas = unidades_faturas.get(unidade.user_id, {})
            
            if len(faturas_distintas) >= 12:
                # Soma os consumos das faturas válidas
                total_consumo = 0
                count_faturas = 0
                
                for fatura_id in faturas_distintas.values():
                    if fatura_id in consumos_faturados:
                        total_consumo += consumos_faturados[fatura_id]
                        count_faturas += 1
                
                if count_faturas > 0:
                    unidade.consumo_medio = total_consumo / count_faturas
                # Se não conseguiu calcular, mantém o valor existente (não altera nada)
            # Se tem menos de 3 faturas, mantém o valor existente do campo consumo_medio (não altera nada)

        # OTIMIZAÇÃO 3: Atualização em lote de todas as unidades
        UnidadeConsumidora.objects.bulk_update(unidades_consumidoras, ['consumo_medio'])
        return unidades_consumidoras

    @staticmethod
    def validar_distribuicao(
        lista_id: int,
        cliente_id: int,
        distribuidora_id: int,
        referencia: str,
        margem_permitida: float = 0.10  # Margem de erro padrão de 10%
    ) -> Dict[str, object]:
        """
        Compara energia destinada com energia compensada real por unidade consumidora.
        Também verifica se todas as unidades e usinas da lista possuem faturas correspondentes.
        Agora inclui comparação da geração esperada e efetiva das usinas.

        Args:
            lista_id (int): ID da lista beneficiária
            cliente_id (int): ID do cliente
            distribuidora_id (int): ID da relação Cliente_Distribuidora
            referencia (str): Referência da fatura (YYYY-MM-DD)
            margem_permitida (float): Margem de erro permitida (valor entre 0 e 1)

        Returns:
            Dict: Resultado da validação contendo:
                - unidades_validadas: Lista com os resultados por unidade
                - unidades_lista_sem_fatura: Unidades na lista mas sem faturas
                - usinas_lista_sem_fatura: Usinas na lista mas sem faturas
                - usinas_validadas: Lista com os resultados da validação de geração das usinas
                - resumo: Resumo estatístico da validação
        """
        try:
            lista = get_object_or_404(ListaBeneficiarias, id=lista_id)
            
            # Obter consumidores e usinas vinculados à lista
            vinculados = lista.consumidores.select_related("consumidor__user")
            usinas_vinculadas = lista.geradores.select_related("usina")
            
            
            # Obter o ID real da distribuidora a partir da relação Cliente_Distribuidora
            cliente = get_object_or_404(Cliente, user_id=cliente_id)
            
            try:
                cliente_distribuidora = get_object_or_404(
                    Cliente_Distribuidora,
                    id=distribuidora_id,
                    cliente=cliente
                )
                distribuidora_real_id = cliente_distribuidora.distribuidora.distribuidora.id
            except Exception as e:
                raise

            # 1. PARTE 1: Verificar se as unidades têm faturas
            
            # Buscar todas as UCs que têm faturas para esta referência
            faturas_ucs = Fatura.objects.filter(
                referencia=referencia,
                distribuidora_id=distribuidora_real_id,
                unidade_consumidora__cliente_id=cliente_id,
                tipo_fatura='CONSUMO'
            ).values_list('uc', flat=True)
            
            ucs_com_faturas = set(faturas_ucs)

            
            # Verificar quais UCs da lista não têm faturas
            ucs_lista_sem_fatura = []
            for consumidor in vinculados:
                uc = consumidor.consumidor.user.username

                if uc not in ucs_com_faturas:
                    ucs_lista_sem_fatura.append({
                        "unidade_consumidora": uc,
                        "nome": consumidor.consumidor.user.first_name,
                        "energia_destinada": float(consumidor.energia_destinada)
                    })
            
            # 2. PARTE 2: Verificar se as usinas têm faturas
            usinas_na_lista = [usina.usina.uc for usina in usinas_vinculadas]
            
            # Buscar todas as usinas que têm faturas para esta referência
            faturas_usinas = Fatura.objects.filter(
                referencia=referencia,
                distribuidora_id=distribuidora_real_id,
                usina__cliente_id=cliente_id,
                tipo_fatura='GERACAO'
            ).values_list('uc', flat=True)
            
            usinas_com_faturas = set(faturas_usinas)
            
            # Verificar quais usinas da lista não têm faturas
            usinas_lista_sem_fatura = []
            for usina_vinculada in usinas_vinculadas:
                uc = usina_vinculada.usina.uc
                if uc not in usinas_com_faturas:
                    usinas_lista_sem_fatura.append({
                        "uc": uc,
                        "nome": usina_vinculada.usina.nome,
                        "energia_gerada": float(usina_vinculada.energia_gerada)
                    })

            # 3. PARTE 3: Validação original da distribuição de créditos
            
             # Busca energia compensada real da fatura por UC
            try:
                # Passamos o ID real da distribuidora
                energia_compensada = EnergiaCompensada.get_credito_compensado_por_uc(
                    cliente_id=cliente_id,
                    distribuidora_id=distribuidora_real_id,  # ID real da Distribuidora
                    referencia=referencia,
                    concorrente=False
                )

                
                energia_real_por_uc = {
                    item["unidade_consumidora"]: Decimal(item["credito_compensado"])
                    for item in energia_compensada
                }
                
            except Exception as e:
                 # Re-lançar exceção para ser capturada e registrada pelo chamador
                raise

            # Unidades consumidoras validadas
            resultado_validacao = []
            
            # Variáveis para estatísticas agregadas
            total_esperado_kwh = Decimal("0.00")
            total_compensado_kwh = Decimal("0.00")
            maior_diferenca_kwh = Decimal("0.00")
            maior_diferenca_percentual = Decimal("0.00")
            uc_maior_diferenca_percentual = None
            uc_maior_diferenca_kwh = None

            for vinculo in vinculados:
                uc = vinculo.consumidor
                uc_username = uc.user.username
                energia_esperada = vinculo.energia_destinada or Decimal("0.00")
                energia_real = energia_real_por_uc.get(uc_username, Decimal("0.00"))

                # Acumular totais
                total_esperado_kwh += energia_esperada
                total_compensado_kwh += energia_real

                # Verificação com margem de erro
                diferenca = energia_real - energia_esperada
                diferenca_percentual = abs(diferenca) / energia_esperada if energia_esperada > 0 else Decimal('1.0')
                
                # Atualizar estatísticas de maior diferença
                if abs(diferenca) > abs(maior_diferenca_kwh):
                    maior_diferenca_kwh = diferenca
                    uc_maior_diferenca_kwh = uc_username
                
                if diferenca_percentual > maior_diferenca_percentual:
                    maior_diferenca_percentual = diferenca_percentual
                    uc_maior_diferenca_percentual = uc_username
                
                # Verifica se está dentro da margem permitida
                ok = diferenca_percentual <= Decimal(str(margem_permitida))

                resultado_validacao.append({
                    "unidade_consumidora": uc_username,
                    "nome": uc.user.first_name,
                    "esperado_kwh": float(energia_esperada),
                    "compensado_kwh": float(energia_real),
                    "diferenca_kwh": float(diferenca),
                    "diferenca_percentual": float(diferenca_percentual),
                    "margem_permitida": float(margem_permitida),
                    "ok": ok,
                    "tem_fatura": uc_username in ucs_com_faturas
                })

            # 4. PARTE 4: Nova validação da geração das usinas
            usinas_validadas = []
            total_gerado_esperado_kwh = Decimal("0.00")
            total_gerado_efetivo_kwh = Decimal("0.00")

            for usina_vinculada in usinas_vinculadas:
                usina = usina_vinculada.usina
                uc_usina = usina.uc
                geracao_esperada = usina_vinculada.energia_gerada or Decimal("0.00")
                
                # Acumular total esperado
                total_gerado_esperado_kwh += geracao_esperada

                # Buscar geração efetiva da usina
                geracao_efetiva = Decimal("0.00")
                tem_fatura = uc_usina in usinas_com_faturas
                
                if tem_fatura:
                    try:
                        # Buscar informação de geração real das faturas
                        saldo_geracao = SaldoGeracao.get_saldo_geracao(
                            cliente_id=cliente_id,
                            uc=uc_usina,
                            referencia=referencia
                        )
                        
                        if saldo_geracao:
                            # Somar energia injetada em ponta e fora de ponta
                            energia_injetada_ponta = Decimal(saldo_geracao.get("energia_injetada_ponta", 0) or 0)
                            energia_injetada_fora_ponta = Decimal(saldo_geracao.get("energia_injetada_fora_ponta", 0) or 0)
                            geracao_efetiva = energia_injetada_ponta + energia_injetada_fora_ponta
                    except Exception as e:
                        pass  # Se houver erro, mantém a geração efetiva como 0
                
                # Acumular total efetivo
                total_gerado_efetivo_kwh += geracao_efetiva
                
                # Calcular diferença e verificar se está dentro da margem permitida
                diferenca_geracao = geracao_efetiva - geracao_esperada
                diferenca_percentual_geracao = abs(diferenca_geracao) / geracao_esperada if geracao_esperada > 0 else Decimal('1.0')
                ok_geracao = diferenca_percentual_geracao <= Decimal(str(margem_permitida))
                
                usinas_validadas.append({
                    "uc": uc_usina,
                    "nome": usina.nome,
                    "gerado_esperado_kwh": float(geracao_esperada),
                    "gerado_efetivo_kwh": float(geracao_efetiva),
                    "diferenca_kwh": float(diferenca_geracao),
                    "diferenca_percentual": float(diferenca_percentual_geracao),
                    "margem_permitida": float(margem_permitida),
                    "ok": ok_geracao,
                    "tem_fatura": tem_fatura
                })

            # Calcular diferença total e percentuais gerais para unidades consumidoras
            diferenca_total_kwh = total_compensado_kwh - total_esperado_kwh
            diferenca_total_percentual = abs(diferenca_total_kwh) / total_esperado_kwh if total_esperado_kwh > 0 else Decimal('1.0')
            
            # Calcular diferença total e percentuais gerais para usinas
            diferenca_total_geracao_kwh = total_gerado_efetivo_kwh - total_gerado_esperado_kwh
            diferenca_total_geracao_percentual = abs(diferenca_total_geracao_kwh) / total_gerado_esperado_kwh if total_gerado_esperado_kwh > 0 else Decimal('1.0')
             
            # Contar unidades dentro da margem
            unidades_ok = sum(1 for item in resultado_validacao if item["ok"])
            
            # Contar usinas dentro da margem
            usinas_ok = sum(1 for item in usinas_validadas if item["ok"])
            
            # Construir resposta final com todas as partes
            return {
                "unidades_validadas": resultado_validacao,
                "unidades_lista_sem_fatura": ucs_lista_sem_fatura,
                "usinas_lista_sem_fatura": usinas_lista_sem_fatura,
                "usinas_validadas": usinas_validadas,  # Nova seção com validação das usinas
                "resumo": {
                    "total_unidades": len(resultado_validacao),
                    "unidades_ok": unidades_ok,
                    "unidades_sem_fatura": len(ucs_lista_sem_fatura),
                    "total_usinas": len(usinas_vinculadas),
                    "usinas_ok": usinas_ok,  # Nova estatística
                    "usinas_sem_fatura": len(usinas_lista_sem_fatura),
                    "total_esperado_kwh": float(total_esperado_kwh),
                    "total_compensado_kwh": float(total_compensado_kwh),
                    "diferenca_total_kwh": float(diferenca_total_kwh),
                    "diferenca_total_percentual": float(diferenca_total_percentual),
                    "maior_diferenca_kwh": float(maior_diferenca_kwh),
                    "maior_diferenca_percentual": float(maior_diferenca_percentual),
                    "uc_maior_diferenca_kwh": uc_maior_diferenca_kwh,
                    "uc_maior_diferenca_percentual": uc_maior_diferenca_percentual,
                    "total_gerado_esperado_kwh": float(total_gerado_esperado_kwh),  # Novas estatísticas para usinas
                    "total_gerado_efetivo_kwh": float(total_gerado_efetivo_kwh),
                    "diferenca_total_geracao_kwh": float(diferenca_total_geracao_kwh),
                    "diferenca_total_geracao_percentual": float(diferenca_total_geracao_percentual),
                    "distribuidora_real_id": distribuidora_real_id
                }
            }
            
        except Exception as e:
            # Re-lançar a exceção para ser tratada pelo chamador
            raise


from datetime import datetime
from dateutil.relativedelta import relativedelta
from django.db.models import Sum
from collections import defaultdict

class DistribuicaoService:

    def __init__(self, consumidores: list, usinas: list, cliente_id: int, distribuidora_id: int):
        self.consumidores = consumidores
        self.usinas = usinas
        self.cliente_id = cliente_id
        self.distribuidora_id = distribuidora_id
        self.avisos = []
        # gerar datas apenas uma vez
        hoje = datetime.today()
        self.referencias_atuais = [
            (hoje - relativedelta(months=i)).replace(day=1).strftime('%Y-%m-%d')
            for i in range(3, 0, -1)
        ]
        self.referencias_anteriores = [
            (hoje - relativedelta(months=i, years=1)).replace(day=1).strftime('%Y-%m-%d')
            for i in range(3, 0, -1)
        ]
        # dicionários para resultados pré-carregados
        self._faturas_por_uc = {}
        self._saldo_por_uc = {}

    def preload(self):
        ucs = [c.uc for c in self.consumidores if c.uc]
        print('entrou no preload')
        print(ucs)
        # Buscar as 3 últimas referências do banco para este cliente/distribuidora
        referencias_cadastradas = Fatura.referencias_por_distribuidora(
            cliente_id=self.cliente_id,
            distribuidora_id=self.distribuidora_id
        )

        print('entrou em referencias_cadastradas')
        print(referencias_cadastradas)
        
        # Pegar as 3 mais recentes
        self.referencias_atuais = referencias_cadastradas[:3] if len(referencias_cadastradas) >= 3 else referencias_cadastradas
        
        # Criar as referências do ano anterior correspondentes
        self.referencias_anteriores = []
        for ref in self.referencias_atuais:
            # Verificar o tipo de ref
            if isinstance(ref, datetime) or isinstance(ref, date):
                # Se já for um objeto datetime ou date, não precisamos converter
                ref_ano_anterior = (ref - relativedelta(years=1))
            else:
                # Se for string, convertemos para datetime
                data_ref = datetime.strptime(ref, '%Y-%m-%d')
                ref_ano_anterior = (data_ref - relativedelta(years=1))
            
            self.referencias_anteriores.append(ref_ano_anterior)
        
        # Obtém consumo atual
        consumo_atual = []
        for ref in self.referencias_atuais:
            consumo = ConsumoFaturado.consumo_por_unidade(
                distribuidora_id=self.distribuidora_id,
                cliente_id=self.cliente_id,
                referencia=ref
            )
            consumo_atual.extend(consumo)

        # Obtém consumo anterior
        consumo_anterior = []
        for ref in self.referencias_anteriores:
            consumo = ConsumoFaturado.consumo_por_unidade(
                distribuidora_id=self.distribuidora_id,
                cliente_id=self.cliente_id,
                referencia=ref
            )
            consumo_anterior.extend(consumo)
      
        # Agrupa os resultados
        agrup = defaultdict(lambda: {"atual": Decimal('0'), "anterior": Decimal('0')})
        
        # Processa consumo atual - calcula a média
        consumo_atual_por_uc = defaultdict(list)
        for item in consumo_atual:
            consumo_atual_por_uc[item["unidade_consumidora"]].append(Decimal(str(item["soma_consumo"])))
        
        for uc, consumos in consumo_atual_por_uc.items():
            agrup[uc]["atual"] = sum(consumos) / len(consumos) if consumos else Decimal('0')
        
        # Processa consumo anterior - calcula a média
        consumo_anterior_por_uc = defaultdict(list)
        for item in consumo_anterior:
            consumo_anterior_por_uc[item["unidade_consumidora"]].append(Decimal(str(item["soma_consumo"])))
        
        for uc, consumos in consumo_anterior_por_uc.items():
            agrup[uc]["anterior"] = sum(consumos) / len(consumos) if consumos else Decimal('0')
        
        self._faturas_por_uc = agrup
        
        # Popula self._saldo_por_uc com os saldos acumulados individuais para cada UC
        saldo_por_uc = {}
        referencia_mais_recente = self.referencias_atuais[0] if self.referencias_atuais else None
        
        if referencia_mais_recente:
            # Buscar saldos individuais por UC
            saldos_individuais = self._obter_saldos_individuais_por_uc(
                referencia=referencia_mais_recente,
                ucs=ucs
            )
            
            # Adicionar saldos ao dicionário
            for uc, saldo in saldos_individuais.items():
                saldo_por_uc[uc] = saldo
        
        self._saldo_por_uc = saldo_por_uc

    def _obter_saldos_individuais_por_uc(self, referencia, ucs):
        """
        Obtém os saldos finais individuais para cada UC.
        
        Args:
            referencia: Data de referência para consulta
            ucs: Lista de UCs para buscar saldos
            
        Returns:
            dict: Dicionário {uc: saldo_final}
        """
        saldos = {}
        
        # Consulta os relatórios diretamente no modelo RelatorioAzul
        # Filtrando por cliente, distribuidora, referência e unidades consumidoras
        # Otimizar com select_related
        relatorios = RelatorioAzul.objects.select_related(
            'cliente', 'distribuidora', 'unidade_consumidora'
        ).filter(
            cliente_id=self.cliente_id,
            distribuidora_id=self.distribuidora_id,
            referencia=referencia,
            # Filtramos pelas UCs que temos que considerar
            uc__in=ucs,
            # Garantimos que estamos olhando para UCs, não usinas
            unidade_consumidora__isnull=False
        ).values('uc', 'saldo_final')
        
        # Populamos o dicionário com os resultados
        for relatorio in relatorios:
            uc = relatorio['uc']
            saldo_final = Decimal(str(relatorio['saldo_final']))
            saldos[uc] = saldo_final
        
        # Para UCs que não têm relatório, definimos como 0
        for uc in ucs:
            if uc not in saldos:
                saldos[uc] = Decimal('0')
        
        return saldos

    def calcular_geracao_total(self) -> Decimal:
        """Calcula a geração total de todas as usinas."""
        return sum(Decimal(str(usina.geracao_media)) for usina in self.usinas)

    def calcular_fator_ajuste(self, uc: str) -> Decimal:
        """Calcula o fator de ajuste para uma UC específica."""
        dados = self._faturas_por_uc.get(uc, {"atual": Decimal('0'), "anterior": Decimal('0')})

        atual = dados["atual"]
        anterior = dados["anterior"]
        
        if anterior == 0:
            return Decimal('1')
            
        fator = atual / anterior

        return max(Decimal('0.7'), min(Decimal('1.3'), fator))

    def calcular_energia_acumulada(self, uc: str) -> Decimal:
        """Calcula a energia acumulada para uma UC específica."""
        return self._saldo_por_uc.get(uc, Decimal('0'))

    def calcular_fator_ajuste_acumulo(self, uc: str) -> Decimal:
        """Calcula o fator de ajuste acumulado para uma UC específica."""
        energia_acumulada = self.calcular_energia_acumulada(uc)
        consumidor = next((c for c in self.consumidores if c.uc == uc), None)
        
        if not consumidor or Decimal(str(consumidor.consumo_medio)) == 0:
            return Decimal('1')
            
        return Decimal('1') / (Decimal('1') + (energia_acumulada / Decimal(str(consumidor.consumo_medio))))

    def calcular_consumo_corrigido(self, uc: str) -> Decimal:
        """Calcula o consumo corrigido para uma UC específica."""
        fator_ajuste = self.calcular_fator_ajuste(uc)
        fator_ajuste_acumulo = self.calcular_fator_ajuste_acumulo(uc)
        
        # Encontra o consumidor correspondente
        consumidor = next((c for c in self.consumidores if c.uc == uc), None)
        if not consumidor:
            return Decimal('0')
            
        return Decimal(str(consumidor.consumo_medio)) * fator_ajuste * fator_ajuste_acumulo

    def processar(self):
        self.preload()
        geracao_total = self.calcular_geracao_total()
        resultado = []
        avisos = []
        
        # Variáveis para somatórios
        soma_consumo_medio = Decimal('0')
        soma_consumo_corrigido = Decimal('0')

        # Primeiro loop para calcular os somatórios
        for consumidor in self.consumidores:
            try:
                consumo_corrigido = self.calcular_consumo_corrigido(consumidor.uc)
                soma_consumo_medio += Decimal(str(consumidor.consumo_medio))
                soma_consumo_corrigido += consumo_corrigido
            except Exception as e:
                avisos.append(f"Erro ao calcular somatórios para consumidor {consumidor.uc}: {str(e)}")

        # Segundo loop para montar o resultado com os percentuais
        for consumidor in self.consumidores:
            try:
                fator_ajuste = self.calcular_fator_ajuste(consumidor.uc)
                energia_acumulada = self.calcular_energia_acumulada(consumidor.uc)
                fator_ajuste_acumulo = self.calcular_fator_ajuste_acumulo(consumidor.uc)
                consumo_corrigido = self.calcular_consumo_corrigido(consumidor.uc)
                
                # Calcula o percentual de alocação
                percentual_alocacao = (consumo_corrigido / soma_consumo_corrigido * Decimal('100')) if soma_consumo_corrigido > 0 else Decimal('0')

                resultado.append({
                    "uc": consumidor.uc,
                    "nome": consumidor.nome,
                    "fator_ajuste": fator_ajuste,
                    "energia_acumulada": energia_acumulada,
                    "fator_ajuste_acumulo": fator_ajuste_acumulo,
                    "consumo_corrigido": consumo_corrigido,
                    "consumo_medio": Decimal(str(consumidor.consumo_medio)),
                    "percentual_alocacao": percentual_alocacao
                })
            except Exception as e:
                avisos.append(f"Erro ao processar consumidor {consumidor.uc}: {str(e)}")

        return {
            "geracao_total": geracao_total,
            "soma_consumo_medio": soma_consumo_medio,
            "soma_consumo_corrigido": soma_consumo_corrigido,
            "resultado": resultado,
            "avisos": avisos
        }
