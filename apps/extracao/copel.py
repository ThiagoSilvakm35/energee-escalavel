import re
from datetime import datetime
from decimal import Decimal
from typing import Optional, List, Dict, Any
import logging

from django.db import transaction

from usuarios.models import Users,UnidadeConsumidora
from usinas.models import Usinas
from faturas.models import (
    Fatura,
    Leitura,
    ConsumoFaturado,
    EnergiaCompensada,
    BandeiraTarifaria,
    Encargos,
    SaldoGeracao
)

# Configuração do logger
logger = logging.getLogger("extracao")

class Copel:

    def __init__(self, cliente_id, distribuidora_id):
        self.cliente_id = cliente_id
        self.distribuidora_id = distribuidora_id

    def processa_agrupada_copel(self, pdf_textos: List[str]) -> List[Dict[str, Any]]:
        logger.info("Iniciando processamento de faturas agrupadas Copel. Total de páginas: %d", len(pdf_textos))
        resultados = []

        try:
            with transaction.atomic():
                for pagina, texto in enumerate(pdf_textos, start=1):
                    logger.debug(f"Processando página {pagina}")
                    fatura = self._extrair_dados_fatura(texto)
                    if not fatura:
                        logger.warning(f"Fatura não extraída na página {pagina}")
                        continue  # Pula para a próxima página
                    fatura_obj = self._criar_fatura(fatura)
                    logger.info(f"Fatura criada: id={fatura_obj.id}, uc={fatura.get('uc')}, referencia={fatura.get('referencia')}")
                    processados = self._processar_itens_fatura(fatura_obj, fatura["itens_fatura"])
                    logger.debug(f"Itens processados: {processados}")
                    if "GERAC" in fatura:
                        self._processar_saldo_geracao(fatura_obj, fatura)
                        logger.info(f"Saldo de geração processado para fatura id={fatura_obj.id}")
                    resultado = {
                        "status": "sucesso",
                        "fatura_id": fatura_obj.id,
                        "pagina": pagina,
                        "itens_processados": processados
                    }
                    resultados.append(resultado)
        except Exception as e:
            logger.error(f"Erro ao processar faturas: {e}", exc_info=True)
            print(f"Erro ao processar faturas: {e}")
        logger.info("Processamento finalizado. Total de faturas processadas: %d", len(resultados))
        return resultados

    def _extrair_dados_fatura(self, texto: str) -> Optional[Dict[str, Any]]:
        logger.debug("Extraindo dados da fatura")
        fatura: Dict[str, Any] = {}
        uc: Optional[str] = self.extrai_uc_fatura(texto)
        referencia_valor: Dict[str, Any] = self.extrair_referencia_venc_valor(texto)
        leituras: list[Dict[str, Any]] = self.extrair_dados_periodo(texto)
        itens_fatura: Dict[str, List[List[str]]] = self.extrair_itens_fatura(texto) or {}
        #itens_fatura: Dict[str, list[str]] = self.extrair_itens_fatura(texto)

        if not uc or not referencia_valor:
            logger.warning("UC ou referência/valor não encontrados na fatura.")
            return None

        fatura['uc'] = uc
        fatura.update(referencia_valor)
        fatura["itens_fatura"] = itens_fatura

        if leituras:
            fatura.update(leituras[0])  # Certifique-se de que há pelo menos um item

        fatura['itens_fatura'] = itens_fatura

        unidade_consumidora = None
        usina = None
        tipo_fatura = "consumo"

        if uc:
            usina = Usinas.objects.filter(uc=uc).first()
            if usina:
                logger.info(f"UC {uc} corresponde a uma usina.")
                itens_geracao = self.extrair_consumo_geracao(texto)

                saldo_acumulado = self.extrair_saldo_acumulado(texto)

                fatura.update(itens_geracao)
                fatura['saldo_acumulado'] = saldo_acumulado
                tipo_fatura = "geracao"
                logger.debug(f"Itens de geração: {itens_geracao}")

            else:
                unidade_consumidora = UnidadeConsumidora.objects.filter(user__username=uc).first()
                if not unidade_consumidora:
                    logger.warning(f"Unidade consumidora {uc} não encontrada. Criando nova unidade.")
                    unidade_consumidora = self.cadastrar_unidade_consumidora(uc, self.cliente_id)
                    logger.info(f"Unidade consumidora criada: {unidade_consumidora}")

        fatura["tipo_fatura"] = tipo_fatura
        fatura["unidade_consumidora"] = unidade_consumidora
        fatura["usina"] = usina
        logger.debug(f"Fatura extraída: {fatura}")

        return fatura

    def _criar_fatura(self, fatura: Dict[str, Any]) -> Fatura:
        logger.debug(f"Criando fatura para UC {fatura.get('uc')}, referência {fatura.get('referencia')}")
        """Cria e salva a fatura no banco de dados."""

        # Converte datas de string "DD/MM/YYYY" para datetime.date
        data_leitura_anterior = datetime.strptime(fatura['leitura_anterior'], '%d/%m/%Y').date()
        data_leitura_atual = datetime.strptime(fatura['leitura_atual'], '%d/%m/%Y').date()
        vencimento = datetime.strptime(fatura['data_vencimento'], '%d/%m/%Y').date()

        # Converte referencia "MM/YYYY" para "YYYY-MM-01"
        referencia = datetime.strptime(fatura['referencia'], '%m/%Y').date().replace(day=1)

        valor_str = fatura.get("valor_fatura", "0") \
            .replace("R$", "") \
            .replace(".", "") \
            .replace(",", ".") \
            .strip()

        valor_total = Decimal(valor_str)


        try:
            fatura_obj = Fatura.objects.create(
                uc=fatura['uc'],
                referencia=referencia, 
                tipo_fatura=fatura['tipo_fatura'],
                unidade_consumidora=fatura["unidade_consumidora"],
                usina=fatura["usina"],
                distribuidora_id=self.distribuidora_id,
                numero_nota=None,
                serie=None,
                data_leitura_anterior=data_leitura_anterior,
                data_leitura_atual=data_leitura_atual,
                dias_faturados=fatura['dias_faturados'],
                vencimento=vencimento,
                valor_total=valor_total
            )
            logger.info(f"Fatura criada com sucesso: id={fatura_obj.id}")
            return fatura_obj
        except Exception as e:
            logger.error(f"Erro ao criar fatura: {e}", exc_info=True)
            raise

    def _processar_itens_fatura(self, fatura_obj: Fatura, itens_fatura: Dict[str, List[List[str]]]) -> Dict[str, int]:
        logger.debug(f"Processando itens da fatura id={fatura_obj.id}")
        if not fatura_obj.id:
            raise ValueError("A Fatura precisa ser salva antes de processar os itens.")
        """Processa os itens da fatura e os salva no banco de dados."""
        processados = {"encargos": 0, "bandeira_tarifaria": 0, "energia_compensada": 0, "consumo_faturado": 0}

        for tipo, listas_valores in itens_fatura.items():
            for valores in listas_valores:
                if len(valores) < 3:
                    logger.warning(f"Item de fatura com valores insuficientes: {valores}")
                    continue  # Pula para o próximo item

                quantidade_kwh = Decimal(valores[0].replace('.', '').replace(',', '.'))
                tarifa_unitaria = Decimal(valores[1].replace('.', '').replace(',', '.'))
                valor_total = Decimal(valores[2].replace('.', '').replace(',', '.'))

                if 'UN' in tipo:
                    Encargos.objects.create(
                        fatura=fatura_obj, tipo_encargo=tipo.replace('UN',''),
                        quantidade=quantidade_kwh, preco_unitario=tarifa_unitaria, valor_total=valor_total
                    )
                    processados["encargos"] += 1

                elif 'ENERGIA INJ. BAND' in tipo:
                    BandeiraTarifaria.objects.create(
                        fatura=fatura_obj, tipo_bandeira=tipo.replace('kWh',''),
                        periodo_inicio=fatura_obj.data_leitura_anterior,
                        periodo_fim=fatura_obj.data_leitura_atual,
                        quantidade_kwh=abs(quantidade_kwh), preco_unitario=tarifa_unitaria, valor_total=abs(valor_total)
                    )
                    processados["bandeira_tarifaria"] += 1

                elif quantidade_kwh < 0:
                    EnergiaCompensada.objects.create(
                        fatura=fatura_obj, tipo_compensacao=tipo.replace('kWh',''),
                        quantidade_kwh=abs(quantidade_kwh), tarifa_unitaria=tarifa_unitaria, valor_total=abs(valor_total)
                    )
                    processados["energia_compensada"] += 1
                else:
                    ConsumoFaturado.objects.create(
                        fatura=fatura_obj, tipo_consumo=tipo.replace('kWh',''),
                        quantidade_kwh=quantidade_kwh, tarifa_unitaria=tarifa_unitaria, valor_total=valor_total
                    )
                    processados["consumo_faturado"] += 1

                    if 'ENERGIA ELET CONSUMO' in tipo:
                        Leitura.objects.create(
                            fatura=fatura_obj,
                            leitura_anterior=Decimal('0'),
                            leitura_atual=Decimal('0'),
                            consumo_ponta_kwh=Decimal('0'),
                            consumo_fora_ponta_kwh=quantidade_kwh,
                            demanda_medida=Decimal('0'),
                            demanda_faturada=Decimal('0')
                        )

        logger.info(f"Itens da fatura processados: {processados}")
        return processados

    def _processar_saldo_geracao(self, fatura_obj: Fatura, fatura: Dict[str, Any]) -> None:
        logger.debug(f"Processando saldo de geração para fatura id={fatura_obj.id}")
        """Processa e salva os dados do saldo de geração."""
        
       
        gerac_list = fatura.get("GERAC", [])
        consumo_list = fatura.get("CONSUMO", [])

        energia_injetada_fora_ponta = Decimal(gerac_list[0]["valor"]) if gerac_list else Decimal("0")
        consumo_fora_ponta = Decimal(consumo_list[0]["valor"]) if consumo_list else Decimal("0")


        
        # Obtém saldo acumulado, garantindo um valor padrão caso não exista
        saldo_final = Decimal(fatura.get("saldo_acumulado") or '0')

        # Criação do saldo de geração no banco de dados
        SaldoGeracao.objects.create(
            fatura=fatura_obj,
            saldo_anterior=Decimal('0'),
            energia_injetada_ponta=Decimal('0'),
            energia_injetada_fora_ponta=energia_injetada_fora_ponta,
            consumo_ponta=Decimal('0'),
            consumo_fora_ponta=consumo_fora_ponta,
            credito_recebido=Decimal('0'),
            saldo_mes=Decimal('0'),
            saldo_transferido=Decimal('0'),
            credito_utilizado=Decimal('0'),
            saldo_final=saldo_final
        )
        logger.info(f"Saldo de geração salvo para fatura id={fatura_obj.id}")

    def extrai_uc_fatura(self,texto: str) -> Optional[str]:
        """
        Extrai o número da undade consumidroa (UC) da fatura.

        :param texto: Texto contendo.
        :return: O número da uc encontrada ou None se não houver correspondência.
        """
        try:
            # Encontra a parte do texto que começa com "Endereço:" e vai até a primeira quebra de linha
            match = re.search(r'Endereço: (.*?)\n', texto)

            if not match:
                return None

            linha_endereco = match.group(1)  # Captura apenas o conteúdo do endereço antes da quebra de linha

            # Percorre a string de trás para frente e encontra o primeiro número isolado
            numeros = re.findall(r'\d{5,9}', linha_endereco[::-1])  # Inverte a string e busca números

            if not numeros:
                return None

            return numeros[0][::-1]  # Retorna o primeiro número encontrado, restaurando a ordem original

        except Exception as e:
            raise ValueError(f"Erro ao extrair UC: {str(e)}") from e

    def extrair_referencia_venc_valor(self,texto: str) -> Optional[Dict[str, str]]:
        """
        Extrai a referência da fatura (MM/AAAA), a data de vencimento (DD/MM/AAAA) e o valor (R$X.XXX,XX).

        :param texto: Texto contendo as informações da fatura.
        :return: Um dicionário contendo as chaves:
                - "referencia"
                - "data_vencimento"
                - "valor_fatura"
                ou None se não encontrado.
        :raises ValueError: Se o texto fornecido não for uma string válida.
        """
        if not isinstance(texto, str):
            raise ValueError("O parâmetro 'texto' deve ser uma string.")

        padrao_referencia = r'^(\d{2}/\d{4})\s+(\d{2}/\d{2}/\d{4})\s+(R\$\d{1,3}(?:\.\d{3})*,\d{2})'

        try:
            match = re.search(padrao_referencia, texto, re.MULTILINE)
            if match:
                referencia, data_vencimento, valor_fatura = match.groups()
                return {
                    "referencia": referencia,
                    "data_vencimento": data_vencimento,
                    "valor_fatura": valor_fatura
                }
        except re.error as erro:
            raise RuntimeError(f"Erro ao processar regex: {erro}")

        return None  # Retorna None caso não encontre a referência

    def extrair_dados_periodo(self,texto: str) -> List[Dict[str, str]]:
        """
        Extrai períodos de datas e números da fatura e os retorna como uma lista de dicionários.

        :param texto: Texto contendo as informações da fatura.
        :return: Lista de dicionários contendo as chaves:
                - leitura_anterior
                - leitura_atual
                - dias_faturados
                - proxima_leitura
        :raises ValueError: Se o texto fornecido não for uma string válida.
        """
        if not isinstance(texto, str):
            raise ValueError("O parâmetro 'texto' deve ser uma string.")

        padrao_datas = r'^(\d{2}/\d{2}/\d{4})\s+(\d{2}/\d{2}/\d{4})\s+(\d+)\s+(\d{2}/\d{2}/\d{4})'

        try:
            matches = re.findall(padrao_datas, texto, re.MULTILINE)

            # Transforma as tuplas em dicionários
            resultado = [
                {
                    "leitura_anterior": match[0],
                    "leitura_atual": match[1],
                    "dias_faturados": match[2],
                    "proxima_leitura": match[3]
                }
                for match in matches
            ]

            return resultado if resultado else []  # Retorna lista vazia se nada for encontrado

        except re.error as erro:
            raise RuntimeError(f"Erro ao processar regex: {erro}")

    def extrair_itens_fatura(self,texto: str) -> Dict[str, List[List[str]]]:
        """
        Extrai itens de uma fatura a partir de um texto, identificando linhas
        cujo rótulo termina em 'kWh' ou 'UN' e extraindo os valores numéricos
        subsequentes.

        A função realiza os seguintes passos:
        1. Verifica se o parâmetro de entrada é uma string. Se não for, levanta
        um ValueError.
        2. Separa o texto em linhas com base em quebras de linha.
        3. Para cada linha, remove caracteres não-ASCII (que podem causar falhas
        na regex) e verifica se ela corresponde ao padrão:
        - Rótulo que termina em 'kWh' ou 'UN'.
        - Pelo menos um espaço de separação.
        - Um ou mais números (que podem incluir sinais negativos, vírgulas,
            pontos decimais), separados por espaços.
        4. Caso haja correspondência, o rótulo é utilizado como chave em um dicionário,
        e os números encontrados são adicionados como valores (lista de strings).
        5. Retorna o dicionário contendo todos os rótulos e seus respectivos valores.

        :param texto: Texto contendo as informações da fatura.
        :type texto: str
        :return: Dicionário onde cada chave é o rótulo (terminando em 'kWh' ou 'UN')
                e o valor é uma lista de listas de valores numéricos em formato string.
        :rtype: Dict[str, List[List[str]]]
        :raises ValueError: Se o parâmetro 'texto' não for do tipo string.
        """
        if not isinstance(texto, str):
            raise ValueError("O parâmetro 'texto' deve ser uma string.")

        # Regex para capturar o rótulo e os 3 primeiros números
        padrao = re.compile(
            r'^\s*'
            r'([A-Za-z0-9\s.\-/%,]+(?:kWh|UN))'  # Rótulo que termina com "kWh" ou "UN"
            r'\s+'
            r'(-?\d[\d.,]*)\s+'
            r'(-?\d[\d.,]*)\s+'
            r'(-?\d[\d.,]*)'
        )

        resultado: Dict[str, List[List[str]]] = {}
        linhas = texto.splitlines()

        for linha in linhas:
            # Remove caracteres não ASCII
            linha_limpa: str = linha.encode("ascii", errors="ignore").decode()

            match = padrao.match(linha_limpa)

            if match:
                rotulo: str = match.group(1).strip()
                numeros: List[str] = [
                    match.group(2).strip(),
                    match.group(3).strip(),
                    match.group(4).strip()
                ]

                if rotulo not in resultado:
                    resultado[rotulo] = []

                resultado[rotulo].append(numeros)

        return resultado

    def extrair_consumo_geracao(self,texto: str) -> Dict[str, List[Dict[str, str | int]]]:
        """
        Extrai dados de consumo ou geração de energia de linhas que seguem um padrão específico.

        :param texto: Texto contendo os dados da fatura.
        :return: Dicionário contendo os dados organizados por tipo (CONSUMO/GERAC).
        :raises ValueError: Se o texto fornecido não for uma string válida.
        """
        if not isinstance(texto, str):
            raise ValueError("O parâmetro 'texto' deve ser uma string.")

        padrao = r'(\d+)\s+(CONSUMO|GERAC)\s+kWh\s+([A-Z]+)\s+\d+\s+\d+\s+\d+\s+(\d+)'

        try:
            matches = re.findall(padrao, texto, re.MULTILINE)
            
            resultado = {
                "CONSUMO": [],
                "GERAC": []
            }

            for id_, tipo, codigo, valor in matches:
                item = {
                    "id": id_,
                    "codigo": codigo,
                    "valor": int(valor)
                }
                resultado[tipo].append(item)

            return resultado

        except re.error as erro:
            raise RuntimeError(f"Erro ao processar regex: {erro}")
    
    def extrair_saldo_acumulado(self,texto: str) -> Optional[str]:
        """
        Extrai o primeiro valor numérico após "Saldo Acumulado".

        :param texto: Texto contendo as informações da fatura.
        :return: O saldo acumulado como string ou None se não for encontrado. 
        """
        if not isinstance(texto, str):
            raise ValueError("O parâmetro 'texto' deve ser uma string.") 

        try:
            # Captura o texto entre os delimitadores para evitar falsos positivos
            padrao_bloco = r'Demonstrativo de saldos(.*?)FATURA AGRUPADA - NAO RECEBER'
            match_bloco = re.search(padrao_bloco, texto, re.DOTALL | re.IGNORECASE)

            if not match_bloco:
                return None
            
            
            # Retorno do trecho capturado
            trecho_extraido = match_bloco.group(1).strip() if match_bloco else None

            # Regex para capturar o primeiro número após "Saldo Acumulado"
            padrao_saldo = r'Saldo\s*Acumulado(?:\s+\(\w+\))?\s*\D*?(\d+)'

            match_saldo = re.search(padrao_saldo, trecho_extraido, re.IGNORECASE)

            if match_saldo:
                saldo = match_saldo.group(1).strip()  # Captura o primeiro número encontrado após "Saldo Acumulado"
                return saldo
            else:
                return None

        except re.error as erro:
            raise RuntimeError(f"Erro ao processar regex: {erro}")

    def verifica_consumidores(self, cliente, uc):
        return UnidadeConsumidora.objects.filter(cliente_id=cliente, user__username=uc).exists()
    
    def cadastrar_unidade_consumidora(self, uc, cliente):
        logger.debug(f"Cadastrando nova unidade consumidora: UC={uc}, cliente={cliente}")
        try:
            with transaction.atomic():
                user = Users.objects.create(
                    username=uc,
                    first_name=f'Novo_Cadastro_{uc}',
                    tipos='CO',
                )
                user.set_password(f'{uc}')
                user.save()
                unidade_consumidora = UnidadeConsumidora.objects.create(
                    user=user,
                    distribuidora_id=1,
                    cliente_id=cliente,
                )

            logger.info(f"Unidade consumidora criada com sucesso: {unidade_consumidora}")
            return unidade_consumidora

        except Exception as e:
            # Aqui você pode lidar com qualquer erro que ocorra
            logger.error(f"Erro ao cadastrar unidade consumidora: {str(e)}", exc_info=True)
            raise
