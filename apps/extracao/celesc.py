import re
from datetime import datetime
from decimal import Decimal
from typing import Optional, List, Dict, Any, Union

from django.db import transaction

from usuarios.models import UnidadeConsumidora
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



import pandas as pd
from datetime import datetime
from django.db import transaction
from faturas.models import RelatorioAzul
from usuarios.models import UnidadeConsumidora, Users
from distribuidoras.models import Distribuidora

class Celesc:

    def __init__(self, cliente_id, distribuidora_id):
        self.cliente_id = cliente_id
        self.distribuidora_id = distribuidora_id
        self.fatura: Dict[str, Any] = {}

    def processa_agrupada_celesc(self,texto: str) -> Dict[str, Any]:

        """
        Processa e armazena os dados extraídos da fatura da Celesc.

        Retorna um dicionário contendo o status do processamento, ID da fatura criada e a contagem de itens processados.
        """
        lista = self.dividir_por_uc(texto)
        processados = {"encargos": 0, "bandeira_tarifaria": 0, "energia_compensada": 0, "consumo_faturado": 0}
        faturas_criadas = []
        
        for i in lista:
            uc = self.extrai_uc_fatura(i)
            referencia = self.extrair_referencia(i)
            valor_fatura = self.extrair_valor(i)
            # Se não houver UC ou valor da fatura, pula para o próximo item
            if not uc or not referencia:
                continue

            data_leitura = self.extrair_datas(i)
            itens = self.extrair_itens_fatura(i)
            itens = self.ajustar_itens_fatura(itens)

            # Converte a referência para um formato compatível com DateField (YYYY-MM-DD)
            referencia_formatada = datetime.strptime(referencia, "%m%Y").date().replace(day=1)

            # Converte datas de leitura
            data_leitura_anterior = data_leitura["Data_Leitura_Anterior"]
            if data_leitura_anterior:
                data_leitura_anterior = datetime.strptime(data_leitura_anterior, "%d/%m/%Y").date()
            
            data_leitura_atual = data_leitura["Data_Leitura_Atual"]
            if data_leitura_atual:
                data_leitura_atual = datetime.strptime(data_leitura_atual, "%d/%m/%Y").date()

            self.fatura['valor_fatura'] = valor_fatura
            self.fatura.update(data_leitura)
            self.fatura.update(itens)

            unidade_consumidora = None
            usina = None
            tipo_fatura = "consumo"

            if uc:
                usina = Usinas.objects.filter(uc=uc).first()
                if usina:
                    tipo_fatura = "geracao"
                else:
                    unidade_consumidora = UnidadeConsumidora.objects.filter(user__username=uc).first()
            print(f'fatura uc {uc}', self.fatura)
            # Criar a fatura dentro de uma transação para garantir integridade
            with transaction.atomic():
                fatura_obj = Fatura.objects.create(
                    uc=uc,
                    referencia=referencia_formatada,
                    tipo_fatura=tipo_fatura,
                    unidade_consumidora=unidade_consumidora,
                    usina=usina,
                    distribuidora_id=2,
                    numero_nota=None,
                    serie=None,
                    data_leitura_anterior=data_leitura_anterior,
                    data_leitura_atual=data_leitura_atual,
                    dias_faturados=data_leitura["Dias_Faturados"],
                    vencimento=None,
                    valor_total=Decimal(valor_fatura),
                )

                self._processar_itens_fatura(fatura_obj, processados)
                if tipo_fatura == "geracao":
                    self._processar_saldo_geracao(fatura_obj)
                
                faturas_criadas.append({
                    "id": fatura_obj.id,
                    "uc": uc,
                    "tipo": tipo_fatura,
                    "referencia": referencia
                })

            print('passou no transação')
            print(f'faturas_criadas {faturas_criadas}')

        return {
            "status": "sucesso", 
            "faturas_criadas": faturas_criadas,
            "itens_processados": processados
        }

    def _processar_itens_fatura(self, fatura_obj: Fatura, processados: Dict[str, int]) -> None:

        itens_fatura = self.fatura.get('textos', {})

        # Converte datas de leitura
        data_leitura_anterior = self.fatura["Data_Leitura_Anterior"]
        if data_leitura_anterior:
            data_leitura_anterior = datetime.strptime(data_leitura_anterior, "%d/%m/%Y").date()
        
        data_leitura_atual = self.fatura["Data_Leitura_Atual"]
        if data_leitura_atual:
            data_leitura_atual = datetime.strptime(data_leitura_atual, "%d/%m/%Y").date()
            
        if not itens_fatura:
            return 
        
        """Processa os itens da fatura e os armazena no banco de dados."""
        for item in self.fatura['textos'].get('itens', []):
            # cada item é um dicionário {tipo: [valores...]}, por isso iteramos.
            for tipo, valores in item.items():
                quantidade_kwh = Decimal(valores[0])
                tarifa_unitaria = Decimal(valores[1])
                valor_total = Decimal(valores[2])

                if 'COSIP' in tipo:
                    Encargos.objects.create(
                        fatura=fatura_obj,
                        tipo_encargo=tipo,
                        quantidade=quantidade_kwh,
                        preco_unitario=tarifa_unitaria,
                        valor_total=valor_total
                    )
                    processados["encargos"] += 1
                elif 'Bandeira' in tipo and valor_total < 0:
                    BandeiraTarifaria.objects.create(
                        fatura=fatura_obj,
                        tipo_bandeira=tipo,
                        periodo_inicio=data_leitura_anterior,
                        periodo_fim=data_leitura_atual,
                        quantidade_kwh=abs(quantidade_kwh),
                        preco_unitario=abs(tarifa_unitaria),
                        valor_total=abs(valor_total)
                    )
                    processados["bandeira_tarifaria"] += 1
                elif 'Bandeira' not in tipo and valor_total <= 0:
                    EnergiaCompensada.objects.create(
                        fatura=fatura_obj,
                        tipo_compensacao=tipo,
                        quantidade_kwh=abs(quantidade_kwh),
                        tarifa_unitaria=abs(tarifa_unitaria),
                        valor_total=abs(valor_total)
                    )
                    processados["energia_compensada"] += 1
                else:
                    ConsumoFaturado.objects.create(
                        fatura=fatura_obj,
                        tipo_consumo=tipo.replace('kWh', ''),
                        quantidade_kwh=abs(quantidade_kwh),
                        tarifa_unitaria=abs(tarifa_unitaria),
                        valor_total=abs(valor_total)
                    )
                    processados["consumo_faturado"] += 1

                """ if 'Consumo' in tipo:
                    Leitura.objects.create(
                        fatura=fatura_obj, leitura_anterior=self.fatura['Data_Leitura_Anterior'],
                        leitura_atual=self.fatura['Data_Leitura_Atual'],
                        consumo_ponta_kwh=Decimal('0'), consumo_fora_ponta_kwh=quantidade_kwh,
                        demanda_medida=None, demanda_faturada=None
                    ) """

    def _processar_saldo_geracao(self, fatura_obj: Fatura) -> None:
        """Processa o saldo de geração de energia injetada.
        Este método deve ser chamado apenas quando a fatura for do tipo 'geracao'.
        """
        if fatura_obj.tipo_fatura != "geracao":
            return
        
        # Inicializa valores padrão para todos os campos
        energia_injetada_fora_ponta = Decimal('0')
        energia_injetada_ponta = Decimal('0')
        consumo_ponta = Decimal('0')
        consumo_fora_ponta = Decimal('0')
        
        # Tenta obter os valores de energia injetada do dicionário 'numeros' se existir
        if 'numeros' in self.fatura:
            numeros = self.fatura['numeros']
            
            # Verifica cada tipo de energia injetada
            if 'Energia injetada Fora ponta' in numeros:
                energia_injetada_fora_ponta = numeros['Energia injetada Fora ponta']
            
            if 'Energia injetada Ponta' in numeros:
                energia_injetada_ponta = numeros['Energia injetada Ponta']
            
            # Se não houver energia específica para ponta/fora ponta mas houver energia injetada
            # colocamos todo o valor em energia_injetada_fora_ponta por padrão
            elif 'Energia injetada' in numeros:
                energia_injetada_fora_ponta = numeros['Energia injetada']
        
        # Buscar os itens de consumo nos textos
        if 'textos' in self.fatura and 'itens' in self.fatura['textos']:
            itens = self.fatura['textos']['itens']
            
            # Valores para consumo genérico (sem especificar ponta/fora ponta)
            consumo_generico = Decimal('0')
            
            # Procurar pelos itens específicos nos textos
            for item in itens:
                for chave, valores in item.items():
                    if valores and len(valores) > 0:
                        # Consumo específico com TE (tarifa de energia)
                        if 'Consumo Ponta TE' in chave:
                            consumo_ponta = valores[0]
                        elif 'Consumo Fora Ponta TE' in chave:
                            consumo_fora_ponta = valores[0]
                        # Consumo genérico TE (sem especificar ponta/fora ponta)
                        elif 'Consumo TE' in chave and not ('Ponta' in chave or 'Fora Ponta' in chave):
                            consumo_generico = valores[0]
            
            # Se não encontrou consumo específico mas encontrou genérico,
            # coloca todo o valor em consumo_fora_ponta por padrão
            if consumo_ponta == Decimal('0') and consumo_fora_ponta == Decimal('0') and consumo_generico > Decimal('0'):
                consumo_fora_ponta = consumo_generico

        # Criar o registro de saldo de geração, sempre, independentemente se existe energia injetada ou não
        SaldoGeracao.objects.create(
            fatura=fatura_obj,
            saldo_anterior=Decimal('0'),
            energia_injetada_ponta=energia_injetada_ponta,
            energia_injetada_fora_ponta=energia_injetada_fora_ponta,
            consumo_ponta=consumo_ponta,
            consumo_fora_ponta=consumo_fora_ponta,
            credito_recebido=Decimal('0'),
            saldo_mes=Decimal('0'),
            saldo_transferido=Decimal('0'),
            credito_utilizado=Decimal('0'),
            saldo_final=Decimal('0')
        )

    def dividir_por_uc(self,texto: str) -> List[str]:
        """
        Divide um texto em blocos separados pela ocorrência de 'UC: '.

        :param texto: Texto completo contendo múltiplas unidades consumidoras (UC).
        :return: Lista de strings, onde cada elemento contém um bloco de texto referente a uma UC.
        """
        # Regex para capturar "UC: " seguido de números e dividir o texto corretamente
        padrao = r'(?=UC:\s\d+)'

        # Divide o texto sem remover o delimitador
        blocos = re.split(padrao, texto)

        # Formatar os blocos corretamente garantindo que "UC: " apareça uma única vez
        blocos_formatados = [bloco.strip() for bloco in blocos if bloco.strip()]

        return blocos_formatados

    def extrai_uc_fatura(self,texto: str) -> Optional[str]:
        """
        Extrai a primeira Unidade Consumidora (UC) encontrada no texto, removendo zeros à esquerda.

        :param texto: Texto contendo a fatura.
        :return: O número da primeira UC sem zeros à esquerda ou None se não for encontrado.
        """
        padrao = r'UC:\s*(\d+)'  # Captura o número que aparece após "UC:"
        match = re.search(padrao, texto)

        return str(int(match.group(1))) if match else None  # Remove os zeros à esquerda

    def extrair_referencia(self,texto: str) -> Optional[str]:
        return "072025"
        """
        Extrai a referência da fatura no formato MMYYYY.

        A função busca um padrão numérico que representa a referência no formato
        'YYYYMM' e o converte para 'MMYYYY'.

        :param texto: Texto contendo as informações da fatura.
        :return: A referência convertida no formato 'MMYYYY' ou None se não for encontrada.
        """
        pattern_ref = re.compile(r"Fatura:\s*(\d{6})(?=-)")  # Captura exatamente 6 dígitos após "Fatura:"

        match = pattern_ref.search(texto)
        if match:
            referencia = match.group(1)  # Exemplo: "202412"
            
            # Converte de "YYYYMM" para "MMYYYY"
            referencia_convertida = referencia[4:6] + referencia[0:4]  # "12" + "2024" = "122024"
            
            return referencia_convertida

        return None  # Retorna None se não encontrar a referência

    def extrair_datas(self,texto: str) -> Dict[str, Optional[str]]:
        """
        Extrai as datas de leitura e os dias faturados de um texto de fatura.

        A função busca três informações principais:
        - Data da leitura anterior.
        - Data da leitura atual.
        - Quantidade de dias faturados.

        :param texto: Texto contendo os dados da fatura.
        :return: Dicionário com as chaves "Data_Leitura_Anterior", "Data_Leitura_Atual" 
                e "Dias_Faturados", contendo os valores extraídos ou None caso não encontrados.
        """
        pattern_datas = re.compile(
            r"Data Leitura Anterior:\s*(\d{2}/\d{2}/\d{4})|"
            r"Data Leitura Atual:\s*(\d{2}/\d{2}/\d{4})|"
            r"Dias Faturados:\s*(\d+)"
        )

        resultado: Dict[str, Optional[str]] = {
            "Data_Leitura_Anterior": None,
            "Data_Leitura_Atual": None,
            "Dias_Faturados": None
        }

        matches = pattern_datas.findall(texto)

        for anterior, atual, dias in matches:
            if anterior:
                resultado["Data_Leitura_Anterior"] = anterior
            if atual:
                resultado["Data_Leitura_Atual"] = atual
            if dias:
                resultado["Dias_Faturados"] = dias

        return resultado

    def extrair_valor(self,texto: str) -> Optional[Decimal]:
        """
        Extrai o valor da fatura a partir do texto e retorna como Decimal.

        A função busca um valor monetário no formato numérico após "Valor:", 
        removendo o símbolo "R$" caso esteja presente.

        :param texto: Texto contendo as informações da fatura.
        :return: O valor extraído como Decimal ou None se não encontrado.
        """
        # Remover qualquer símbolo "R$" do texto
        texto = texto.replace("R$", "").strip()

        # Expressão regular para capturar o valor monetário
        pattern_valor = re.compile(r"Valor:\s*([\d.,]+)")

        match = pattern_valor.search(texto)
        if match:
            return Decimal(match.group(1).replace('.', '').replace(',', '.'))
        
        return Decimal('0')

    def refinar_texto(self,texto: str) -> str:
        """
        Refina o texto da fatura, extraindo apenas o conteúdo após a seção "Valores de Tributos".

        A função localiza a seção "Valores de Tributos" e retorna todo o conteúdo subsequente,
        removendo espaços desnecessários.

        :param texto: Texto contendo as informações da fatura.
        :return: O texto refinado após "Valores de Tributos" ou uma string vazia se não encontrado.
        """
        # Expressão regular para capturar tudo após "Valores de Tributos"
        pattern_trib = re.compile(r"Valores de Tributos\s*(.*)", re.DOTALL | re.IGNORECASE)

        match = pattern_trib.search(texto)
        return match.group(1).strip() if match else ""

    def replace_texto(self,texto: str) -> str:
        """
        Remove trechos indesejados do texto da fatura, corrigindo possíveis erros 
        de codificação e melhorando a legibilidade.

        :param texto: Texto da fatura contendo os trechos a serem removidos.
        :return: Texto limpo, sem os trechos desnecessários.
        """
        # Lista de padrões a serem removidos
        padroes_remover = [
            r"Tributos Base de C�lculo (R$) Al�quota (%) Valor (R$) Pre�o unit�rio CONFINS/ _________ _____Tribu tos Federais Retidos____ ___________",
            r"Itens da Fatura Quantidade c/ tributos Valor \(R\$\) PIS \(R\$\) ICMS \(R\$\) IRPJ \(%\) IRPJ \(R\$\) PIS \(R\$\) COFINS \(R\$\) CSLL \(R\$\)",
            r"Tarifário* Anterior Atual",
            r"Valores Medidos",
            r"Posto Leitura Leitura",
            r"Medidor Grandeza Contante Perdas Apurado",
        ]

        # Substituir cada padrão encontrado por string vazia
        for padrao in padroes_remover:
            texto = re.sub(padrao, "", texto, flags=re.IGNORECASE)

        return texto.strip()  # Remove espaços extras no início e fim do texto

    def extrair_itens_fatura(self,texto: str) -> List[str]:
        """
        Extrai itens de uma fatura a partir de um texto fornecido, capturando
        palavras e números associados a valores monetários.

        O algoritmo busca por sequências que combinam palavras, números inteiros
        e valores numéricos que podem conter sinais negativos, separadores de milhar
        (pontos ou vírgulas) e espaços entre os números.

        Regras de captura:
        - Captura palavras (A-Z, a-z, incluindo acentos) ou números inteiros (mínimo 3 dígitos).
        - Continua capturando palavras ou números inteiros adicionais, separados por espaços.
        - Exige pelo menos um espaço antes dos números reais (com ponto/vírgula).
        - Captura um ou mais blocos numéricos, permitindo negativos e separadores de milhar.

        Parâmetros:
            texto (str): O texto contendo os itens da fatura a serem extraídos.

        Retorno:
            List[str]: Uma lista de strings contendo os itens extraídos.
        """
        pattern = re.compile(
            r"(?:\d{3,}|[A-Za-zÀ-ÖØ-öø-ÿ\u00C0-\u024F]+)"  # Captura palavras ou números inteiros (mínimo 3 dígitos)
            r"(?:\s+(?:\d+|[A-Za-zÀ-ÖØ-öø-ÿ\u00C0-\u024F]+))*"  # Continua capturando palavras/números inteiros
            r"\s+"  # Pelo menos um espaço obrigatório antes dos números reais
            r"(?:-?\d[\d.,]*(?:\s+-?\d[\d.,]*)*)"  # Captura os números com possíveis sinais negativos
        )

        resultados: List[str] = []
        
        texto = self.refinar_texto(texto)
        texto = self.replace_texto(texto)
        for linha in texto.splitlines():
            matches = pattern.findall(linha)
            resultados.extend(matches)
        
        return resultados

    def ajustar_itens_fatura(self,retorno: List[str]) -> Dict[str, Dict[str, Union[float, int]]]:
        """
        Extrai os últimos valores numéricos de cada linha da fatura e os separa em dois dicionários:
        - `textos`: para descrições que começam com letras.
        - `numeros`: para descrições que começam com números.

        Parâmetros:
            retorno (List[str]): Lista de strings contendo os dados extraídos da fatura.

        Retorno:
            Dict[str, Dict[str, Union[float, int]]]:
                Um dicionário contendo dois dicionários:
                - `textos`: mapeia descrições iniciadas com letras aos seus últimos valores numéricos.
                - `numeros`: mapeia descrições iniciadas com números aos seus últimos valores numéricos.
        """
        pattern_text = re.compile(r"^([A-Za-zÀ-ÖØ-öø-ÿ\u00C0-\u024F\s]+)([\d.,\s-]+)$")
        pattern_num = re.compile(r"^\d+\s+([A-Za-zÀ-ÖØ-öø-ÿ\u00C0-\u024F\s]+)([\d.,\s-]+)$")

        resultados_texto: Dict[str, List[Dict[str, List[Decimal]]]] = {"itens": []}
        resultados_numeros: Dict[str, Decimal] = {}

        for linha in retorno:
            match_text = pattern_text.match(linha)
            match_num = pattern_num.match(linha)

            if match_text:
                chave = match_text.group(1).strip()
                valores = [Decimal(valor.replace('.', '').replace(',', '.')) for valor in match_text.group(2).split()]
                if valores:
                    resultados_texto["itens"].append({chave: valores[:3]})
            
            elif match_num:
                chave = match_num.group(1).replace("Único", "").strip()
                if chave in {"Energia injetada Fora ponta", "Energia injetada Ponta", "Energia injetada"}:
                    valores = [Decimal(valor.replace('.', '').replace(',', '.')) for valor in match_num.group(2).split()]
                    if valores:
                        resultados_numeros[chave] = valores[-1]

        return {"textos": resultados_texto, "numeros": resultados_numeros}
    
    # Função segura para tratar nulos
    def trata_valor(self,valor):
        return valor if valor not in [None, '', ' '] else 0

   

    @transaction.atomic
    def importar_relatorios(self):
       
         # Lê o arquivo Excel
        df = pd.read_csv('relatorios_azul_celesc.csv', sep=';', quotechar='"')

        print(df.columns)
        for index, row in df.iterrows():
            uc = str(row['uc']).strip()
            referencia = row['referencia']

            try:
                user = Users.objects.get(username=uc)
                unidade_consumidora = UnidadeConsumidora.objects.get(user=user)

                relatorio = RelatorioAzul(
                    uc = uc,
                    referencia = referencia if isinstance(referencia, datetime) else datetime.strptime(str(referencia), "%Y-%m-%d"),
                    saldo_anterior = self.trata_valor(row['Saldo_Anterior']),
                    credito_recebido = self.trata_valor(row['Cred_Receb']),
                    energia_injetada_fora_ponta = self.trata_valor(row['Energia_Injetada']),
                    energia_injetada_ponta = self.trata_valor(row['Energia_InjetadaFP']),
                    consumo_fora_ponta = self.trata_valor(row['Energia_Ativa']),
                    consumo_ponta = self.trata_valor(row['Energia_AtivaFP']),
                    credito_utilizado = self.trata_valor(row['Credito_Utilizado']),
                    saldo_mes = self.trata_valor(row['Saldo_Mes']),
                    saldo_transferido = self.trata_valor(row['Saldo_Transferido']),
                    saldo_final = self.trata_valor(row['Saldo_Final']),
                    cliente = unidade_consumidora.cliente,
                    distribuidora = unidade_consumidora.distribuidora,
                    unidade_consumidora = unidade_consumidora,
                    usina = unidade_consumidora.usina if unidade_consumidora.usina else None,
                )

                relatorio.save()
                print(f"✅ Relatório criado para UC {uc}, referência {relatorio.referencia.strftime('%m/%Y')}.")

            except Users.DoesNotExist:
                print(f"⚠️  Usuário com UC '{uc}' não encontrado. Pulando linha {index}.")
            except UnidadeConsumidora.DoesNotExist:
                print(f"⚠️  Unidade consumidora para UC '{uc}' não encontrada. Pulando linha {index}.")
            except Exception as e:
                print(f"❌ Erro ao criar relatório para UC '{uc}' na linha {index}: {e}")
                raise  # Interrompe tudo se houver erro inesperado

    from django.db import transaction
    from datetime import datetime
    import pandas as pd

    @transaction.atomic
    def importar_faturas_geracao(self):
        # Lê o arquivo
        df = pd.read_csv('relatorios_usinas_celesc.csv', sep=';', quotechar='"')

        print(df.columns)
        for index, row in df.iterrows():
            uc = str(row['uc']).strip()
            referencia = row['referencia']

            try:
                # Buscar a usina pelo UC
                usina = Usinas.objects.get(uc=uc)

                # Criação da fatura
                fatura = Fatura.objects.create(
                    uc=uc,
                    referencia=referencia if isinstance(referencia, datetime) else datetime.strptime(str(referencia), "%Y-%m-%d"),
                    tipo_fatura=Fatura.TipoFatura.GERACAO,
                    usina=usina,
                    distribuidora=usina.distribuidora,
                    numero_nota=None,
                    serie=None,
                    data_leitura_anterior=None,
                    data_leitura_atual=None,
                    dias_faturados=None,
                    vencimento=None,
                    valor_total=self.trata_valor(row['valor']),
                )

                # Criação do saldo de geração
                SaldoGeracao.objects.create(
                    fatura=fatura,
                    saldo_anterior=self.trata_valor(row.get('Saldo_Anterior')),
                    energia_injetada_ponta=self.trata_valor(row.get('Energia_Injetada')),
                    energia_injetada_fora_ponta=self.trata_valor(row.get('Energia_InjetadaFP')),
                    consumo_ponta=self.trata_valor(row.get('Energia_Ativa')),
                    consumo_fora_ponta=self.trata_valor(row.get('Energia_AtivaFP')),
                    credito_recebido=self.trata_valor(row.get('Cred_Receb')),
                    saldo_mes=self.trata_valor(row.get('Saldo_Mes')),
                    saldo_transferido=self.trata_valor(row.get('Saldo_Transferido')),
                    credito_utilizado=self.trata_valor(row.get('Credito_Utilizado')),
                    saldo_final=self.trata_valor(row.get('Saldo_Final')),
                )

                print(f"✅ Fatura criada para UC {uc}, referência {fatura.referencia.strftime('%m/%Y')}.")

            except Usinas.DoesNotExist:
                print(f"⚠️  Usina com UC '{uc}' não encontrada. Pulando linha {index}.")
            except Exception as e:
                print(f"❌ Erro ao criar fatura para UC '{uc}' na linha {index}: {e}")
                raise  # Para o processo inteiro em caso de erro crítico

    def trata_valor(self, valor):
        try:
            if pd.isna(valor):
                return 0.0
            if isinstance(valor, str):
                valor = valor.replace(',', '.').replace(' ', '')
            return round(float(valor), 3)
        except Exception as e:
            print(f"Erro ao tratar valor '{valor}': {e}")
            return 0.0
