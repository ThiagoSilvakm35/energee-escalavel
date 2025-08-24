from django.db.models import Max, Sum
from decimal import Decimal
from django.shortcuts import get_object_or_404
from collections import defaultdict
from datetime import datetime
from usinas.models import Usinas
from faturas.models import Fatura,RelatorioAzul,SaldoGeracao
from decimal import Decimal, DivisionUndefined, InvalidOperation, DivisionByZero
from relatorios.models import RelatorioMensal
import os

class ArmazenamentoService:

    def __init__(self, cliente_id, distribuidora_id):
        self.cliente_id = cliente_id
        self.distribuidora_id = distribuidora_id
        self.usinas = Usinas.objects.filter(cliente_id=cliente_id, distribuidora_id=distribuidora_id)
        self.ids_usinas = Usinas.get_ids_usinas(cliente_id,distribuidora_id)

    def calcular_armazenamentos(self):
        referencias_cliente = Fatura.referencias_por_distribuidora(self.cliente_id,self.distribuidora_id)
        referencia_total, referencia_mensal = self._processar_referencias(referencias_cliente)
        return referencia_total, referencia_mensal

    def _processar_referencias(self, referencias_cliente):

        referencia_total = defaultdict(dict)
        referencia_mensal = defaultdict(dict)

        if self._verifica_exist_RelatorioMensal():
            referencia_total, referencia_mensal, referencias_cliente = self._ajusta_armazenamentos(referencias_cliente)

        for referencia in referencias_cliente:
            armazenado_mensal, armazenamento_total = self._calcula_armazenamentos_para_referencia(referencia, referencia_mensal, referencia_total)
            referencia_mensal[referencia.strftime('%Y-%m-%d')] = armazenado_mensal
            referencia_total[referencia.strftime('%Y-%m-%d')] = armazenamento_total

        return referencia_total, referencia_mensal
    
    def _ajusta_armazenamentos(self, referencias_cliente):
        """
        Ajusta os dicionários de armazenamento mensal e total para cada unidade consumidora (UC),
        garantindo que todas as UCs sejam incluídas e preenchidas corretamente.
        """

        referencia_total = {}
        referencia_mensal = {}

        ultima_referencia_relatorio = self._get_ultima_referencia_relatorio(referencias_cliente)
        ultima_referencia_str = ultima_referencia_relatorio.strftime('%Y-%m-%d')

        # Recupera os valores de armazenamento total para cada UC
        uc_retorno_total = RelatorioMensal.objects.filter(
            cliente_id=self.cliente_id,
            distribuidora_id=self.distribuidora_id,
            referencia=ultima_referencia_relatorio
        ).values('usina__uc', 'armazenamento_total')

        referencia_total[ultima_referencia_str] = {
            item['usina__uc']: item['armazenamento_total'] for item in uc_retorno_total
        }

        # Recupera os valores de armazenamento mensal para cada UC
        uc_retorno_mensal = RelatorioMensal.objects.filter(
            cliente_id=self.cliente_id,
            distribuidora_id=self.distribuidora_id,
            referencia=ultima_referencia_relatorio
        ).values('usina__uc', 'armazenamento_mensal')

        referencia_mensal[ultima_referencia_str] = {
            item['usina__uc']: item['armazenamento_mensal'] for item in uc_retorno_mensal
        }

        # Completa os dicionários com valores padrões, caso alguma UC esteja faltando
        referencia_total[ultima_referencia_str] = self._completa_dicionario(referencia_total[ultima_referencia_str])
        referencia_mensal[ultima_referencia_str] = self._completa_dicionario(referencia_mensal[ultima_referencia_str])

        # Filtra as referências restantes, mantendo apenas as que são mais recentes
        referencias_cliente = [ref for ref in referencias_cliente if ref > ultima_referencia_relatorio]

        return referencia_total, referencia_mensal, referencias_cliente

    def _calcula_armazenamento_copel(self, usina_id, referencia):
        """
        Calcula o armazenamento para Copel
        """
        
        # Busca todos os registros e soma os valores
        resultado = RelatorioAzul.objects.filter(
            cliente_id=self.cliente_id, 
            distribuidora_id=self.distribuidora_id, 
            referencia=referencia, 
            usina_id=usina_id,
            unidade_consumidora__isnull=False
        ).aggregate(
            total_saldo_anterior=Sum('saldo_anterior'),
            total_saldo_final=Sum('saldo_final')
        )
        
        if not resultado or (resultado['total_saldo_anterior'] is None and resultado['total_saldo_final'] is None):
            return Decimal('0'), Decimal('0')
        
        saldo_anterior = resultado.get('total_saldo_anterior', 0) or 0
        saldo_final = resultado.get('total_saldo_final', 0) or 0
        
        valor_total = Decimal(str(saldo_final))
        valor_mensal = valor_total - Decimal(str(saldo_anterior))

        return valor_total, valor_mensal
    
    def _calcula_armazenamento_celesc(self, usina_id, referencia):   
        """
        Calcula o armazenamento para Copel
        """
        referencia_anterior = self._referencia_anterior(referencia)

        resultado_atual = RelatorioAzul.objects.filter(
            cliente_id=self.cliente_id, 
            distribuidora_id=self.distribuidora_id, 
            referencia=referencia, 
            usina_id=usina_id
        ).values('saldo_final').first()

        resultado_anterior = RelatorioAzul.objects.filter(
            cliente_id=self.cliente_id, 
            distribuidora_id=self.distribuidora_id, 
            referencia=referencia_anterior, 
            usina_id=usina_id
        ).values('saldo_final').first()

        if not resultado_atual or not resultado_anterior:
            return Decimal('0'), Decimal('0')
        
        saldo_anterior = resultado_anterior.get('saldo_final', 0) or 0
        saldo_final = resultado_atual.get('saldo_final', 0) or 0
        
        valor_total = Decimal(str(saldo_final))
        valor_mensal = valor_total - Decimal(str(saldo_anterior))

        return valor_total, valor_mensal
    
    def _calcula_armazenamentos_para_referencia(self, referencia, referencia_mensal, referencia_total):

        armazenado_mensal = {}
        armazenamento_total = {}

        referencia_anterior = self._referencia_anterior(referencia)

        for usina_id in self.ids_usinas:
            usina = get_object_or_404(Usinas, id=usina_id)
            uc_usina = usina.uc

            
            if self.distribuidora_id == int(os.getenv('COPEL_ID')):
                valor_total, valor_mensal = self._calcula_armazenamento_copel(usina_id, referencia)
            elif self.distribuidora_id == int(os.getenv('CELESC_ID')):
                valor_total, valor_mensal = self._calcula_armazenamento_celesc(usina_id, referencia)
            else:
                total_armazenado_atual = RelatorioAzul.get_saldo_final_cliente(referencia, self.cliente_id,self.distribuidora_id,usina_id)
                total_armazenado_anterior = RelatorioAzul.get_saldo_final_cliente(referencia_anterior,self.cliente_id,self.distribuidora_id,usina_id)

                valor_mensal, valor_total = self._calcula_valores_armazenamento(
                    total_armazenado_atual, total_armazenado_anterior, usina, referencia, referencia_anterior, referencia_total
                )

            armazenado_mensal[uc_usina] = valor_mensal
            armazenamento_total[uc_usina] = valor_total


        return armazenado_mensal, armazenamento_total

    def _calcula_valores_armazenamento(self, total_armazenado_atual, total_armazenado_anterior, usina, referencia, referencia_anterior, referencia_total):
        injecao = self._injetada_individual(usina.id, referencia)
        if not self._verifica_RelatorioMensal(referencia_anterior):
            valor_mensal = self._calcula_primeiro_armazenamento(total_armazenado_atual, total_armazenado_anterior, injecao, referencia, usina)
            valor_total = valor_mensal
        else:
            total_anterior_gerador = referencia_total[referencia_anterior.strftime('%Y-%m-%d')][usina.uc]
            total_anterior_referencia = sum(referencia_total[referencia_anterior.strftime('%Y-%m-%d')].values())

            valor_mensal = self._calcula_armazenamento_posterior(
                total_armazenado_atual, total_armazenado_anterior, injecao, total_anterior_gerador, referencia, usina, total_anterior_referencia
            )
            valor_total = total_anterior_gerador + valor_mensal

        return valor_mensal, valor_total

    def _verifica_exist_RelatorioMensal(self):
        return RelatorioMensal.objects.filter(cliente_id=self.cliente_id, distribuidora_id=self.distribuidora_id).exists()

    def _get_ultima_referencia_relatorio(self, referencias_cliente): #
        # Verificar e converter as referências para garantir que sejam comparáveis
        referencias_formatadas = []
        for ref in referencias_cliente:
            if isinstance(ref, str):
                try:
                    # Tentar converter string para datetime
                    referencias_formatadas.append(datetime.strptime(ref, "%Y-%m-%d").date())
                except:
                    # Se falhar, ignorar essa referência
                    pass
            else:
                # Se já for date ou datetime, adicionar diretamente
                referencias_formatadas.append(ref)

        # Log dos relatórios do cliente e distribuidora
        relatorios_cliente_dist = list(RelatorioMensal.objects.filter(
            cliente_id=self.cliente_id,
            distribuidora_id=self.distribuidora_id
        ).values('id', 'referencia'))
        
        # Verificar a interseção entre as referências do cliente e os relatórios
        referencia_cliente_set = set(referencias_formatadas)
        referencias_relatorios = set(r['referencia'] for r in relatorios_cliente_dist)
        interseção = referencia_cliente_set.intersection(referencias_relatorios)
        
        if interseção:
            # Se houver interseção, fazer a consulta original
            resultado = RelatorioMensal.objects.filter(
                referencia__in=referencias_formatadas,
                cliente_id=self.cliente_id,
                distribuidora_id=self.distribuidora_id
            ).aggregate(max_referencia=Max('referencia'))['max_referencia']
        else:
            # Se não houver interseção, pegar o último relatório para o cliente/distribuidora
            resultado = RelatorioMensal.objects.filter(
                cliente_id=self.cliente_id,
                distribuidora_id=self.distribuidora_id
            ).aggregate(max_referencia=Max('referencia'))['max_referencia']
        
        return resultado

    def _referencia_anterior(self, referencia): #
        ano = referencia.year
        mes = referencia.month
        if mes == 1:
            mes = 12
            ano -= 1
        else:
            mes -= 1

        return datetime(ano, mes, 1)

    def _verifica_RelatorioMensal(self, referencia): #
        return RelatorioMensal.objects.filter(
            cliente_id=self.cliente_id, distribuidora_id=self.distribuidora_id, referencia=referencia
        ).exists()

    def _injetada_individual(self, usina_id, referencia):
        usina = get_object_or_404(Usinas, id=usina_id)
        referencia_anterior = self._referencia_anterior(referencia)

        valor_usina = SaldoGeracao.get_saldo_geracao(self.cliente_id,usina.uc,referencia)
        valor_anterior_usina = SaldoGeracao.get_saldo_geracao(self.cliente_id,usina.uc,referencia_anterior)


        if not valor_usina:
            valor_usina = {}

        if not valor_anterior_usina:
            valor_anterior_usina = {}
            
        consumo = Decimal(valor_usina.get("consumo_ponta", 0))
        geracao = Decimal(valor_usina.get("energia_injetada_ponta", 0))
        consumo_fp = Decimal(valor_usina.get("consumo_fora_ponta", 0))
        geracao_fp = Decimal(valor_usina.get("energia_injetada_fora_ponta", 0))
        saldo_final_atual = Decimal(valor_usina.get("saldo_final", 0) or 0)
        saldo_final_anterior = Decimal(valor_anterior_usina.get("saldo_final", 0) or 0)

        acumulado = saldo_final_atual - saldo_final_anterior

        if usina.ponta:
            injetada_fp = max(0, int(geracao_fp) - int(consumo_fp))
            injetada = max(0, int(geracao) - int(consumo))
            
            multiplicador_ponta = Decimal(os.getenv('MULTIPLICADOR_PONTA', '0'))
            injetada = (injetada * multiplicador_ponta) + injetada_fp
        else:
            if geracao_fp < consumo_fp:
                injetada = 0
            else:
                
                desconto_consumo = int(os.getenv('DESCONTO_CONSUMO_COPEL', '0'))
                if self.distribuidora_id == int(os.getenv('COPEL_ID')) and referencia == datetime(2023, 12, 1):
                    consumo_fp -= desconto_consumo
                injetada = (geracao_fp - consumo_fp) - acumulado

        return max(Decimal(injetada), 0)

    def _calcula_primeiro_armazenamento(self, total_atual, total_anterior, injecao, referencia, usina):
        soma_injecao = self._get_soma_injecao(injecao, referencia, usina)

        # Se a soma da injeção for zero, evita a divisão por zero
        if soma_injecao == 0:
            return Decimal(0)

        try:
            total_atual = Decimal(total_atual) 
            total_anterior = Decimal(total_anterior)
            injecao = Decimal(injecao)  
            soma_injecao = Decimal(soma_injecao) 

            if total_atual > total_anterior:
                resultado = (total_atual - total_anterior) * (injecao / soma_injecao)
            else:
                resultado = Decimal(0)
        except (DivisionUndefined, ZeroDivisionError, InvalidOperation):
            resultado = Decimal(0)

        return Decimal(round(resultado, 2))
   
    def _calcula_armazenamento_posterior(self, total_atual, total_anterior, injecao, total_anterior_gerador, referencia, usina, total_anterior_referencia):
        
        soma_injecao = self._get_soma_injecao(injecao, referencia, usina)

        # Garantir que todos os valores sejam Decimal para operações consistentes
        total_atual = Decimal(str(total_atual))
        total_anterior = Decimal(str(total_anterior))
        injecao = Decimal(str(injecao))
        total_anterior_gerador = Decimal(str(total_anterior_gerador))
        total_anterior_referencia = Decimal(str(total_anterior_referencia))
        soma_injecao = Decimal(str(soma_injecao))

        try:
            if total_atual > total_anterior:
                if soma_injecao == 0:
                    return Decimal('0')
                return round((total_atual - total_anterior) * (injecao / soma_injecao), 2)
            if total_anterior_referencia == 0:
                return Decimal('0')
            
            return round((total_atual - total_anterior) * (total_anterior_gerador / total_anterior_referencia), 2)
        except (InvalidOperation, DivisionByZero, DivisionUndefined):
            # Tratamento para erros de divisão por zero ou operações inválidas
            return Decimal('0')

    def _completa_dicionario(self, dicionario):
        ucs_usinas = {usina.uc for usina in self.usinas}
        dicionario.update({uc: 0 for uc in ucs_usinas if uc not in dicionario})
        return dicionario

    def _get_soma_injecao(self, injecao, referencia, usina):
        if usina.consumidores_exclusivos:
            return injecao

        usinas = self.usinas.filter(consumidores_exclusivos=False)
        
        # Calcular uma vez só e armazenar
        injetadas = []
        for usina_item in usinas:
            injetada_valor = self._injetada_individual(usina_item.id, referencia)
            if injetada_valor > 0:
                injetadas.append(injetada_valor)
        
        return sum(injetadas) or 0
