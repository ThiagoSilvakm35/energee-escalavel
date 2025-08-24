from datetime import datetime
from django.core.exceptions import ValidationError
import re
from typing import Optional, Union, List, Dict,Any
from decimal import Decimal,InvalidOperation
from usinas.models import Usinas
from distribuidoras.models import Distribuidora
from decimal import Decimal
from usuarios.models import UnidadeConsumidora,Users,Cliente
from faturas.models import RelatorioAzul
import os


class Azul:

    def __init__(self, cliente_id, distribuidora_id):
        self.cliente_id = cliente_id
        self.distribuidora_id = distribuidora_id
    
    def processa_azul_copel(self, tabela: str, texto: str, usina_uc: str) -> Dict[str, Union[str, Decimal]]:
        """
        Processa os dados extraídos e insere/atualiza o registro de RelatorioAzul.
        
        Extrai a UC a partir do texto, processa os dados da tabela e determina se a origem é uma Usinas
        ou uma UnidadeConsumidora. Em seguida, chama inserir_azul_copel com a origem apropriada.
        
        Args:
            tabela (str): Dados extraídos da tabela.
            texto (str): Texto extraído do PDF.
            usina_uc (str): UC da usina extraída do PDF.
        
        Returns:
            Dict[str, Union[str, Decimal]]: Dicionário com os dados processados.
        """
        uc: str = self.extrai_uc_fatura(texto)
        dados: dict = self.extrai_valores_azul_copel(tabela)
        dados['uc'] = uc 

        if uc:
            usina = Usinas.objects.filter(uc=uc).first()
            
            if usina:
                self.inserir_azul_copel(self.cliente_id, dados, usina_uc, usina)
            else:
                unidade_consumidora = UnidadeConsumidora.objects.filter(user__username=uc).first()
                
                if not unidade_consumidora:
                    # Se a unidade consumidora não existe, cria uma nova
                    unidade_consumidora = self.buscar_ou_criar_unidade_consumidora(uc)
                
                # Salva com unidade_consumidora=unidade_consumidora e usina=usina_do_pdf
                self.inserir_azul_copel(self.cliente_id, dados, usina_uc, unidade_consumidora)
            
        return dados

    def extrai_uc_fatura(self,texto: str) -> Optional[str]:
        """
        Extrai a primeira Unidade Consumidora (UC) encontrada no texto, removendo zeros à esquerda.

        :param texto: Texto contendo a fatura.
        :return: O número da primeira UC sem zeros à esquerda ou None se não for encontrado.
        """
        if self.distribuidora_id == int(os.getenv('COPEL_ID')):
            padrao = r'UC :\s*(\d+)'  # Captura o número que aparece após "UC:"
            match = re.search(padrao, texto)
        elif self.distribuidora_id == int(os.getenv('CELESC_ID')):
            padrao = r'Unidade\s+Consumidora:\s*(\d+)'  # Captura o número após "Unidade Consumidora:"
            match = re.search(padrao, texto)
        else:
            raise ValueError(f"Distribuidora não suportada: {self.distribuidora_id}")

        return str(int(match.group(1))) if match else None  # Remove os zeros à esquerda

    def converte_para_decimal(self, valor: Any) -> Union[Decimal, str]:
        """
        Converte o valor fornecido para Decimal, removendo pontos como separadores,
        se necessário. Caso a conversão falhe, retorna o valor '-' (hífen).

        Args:
            valor (Any): Valor a ser convertido.

        Returns:
            Union[Decimal, str]: Valor convertido para Decimal ou '-' em caso de erro.
        """
        try:
            # Converte o valor para string, remove pontos e tenta converter para Decimal.
            valor_str = str(valor).replace(".", "")
            return Decimal(valor_str)
        except (InvalidOperation, TypeError, ValueError):
            return Decimal(0)

    def extrai_valores_azul_copel(self,tabela: List[Any]) -> Dict[str, Union[str, Decimal]]:
        """
        Extrai e converte valores de uma tabela "azul" extraída de um PDF, retornando um
        dicionário com os dados convertidos para Decimal sempre que possível.

        A função espera que o parâmetro `tabela` seja uma lista de listas, onde os dados de
        interesse estão localizados em `tabela[0][2]`. A partir desse dado, são extraídos os
        seguintes campos:
        
        - 'referencia': Valor da primeira posição (string), com remoção de "/" e "-".
        - 'saldo_anterior': Valor da segunda posição convertido para Decimal.
        - 'cred_receb': Valor da terceira posição convertido para Decimal.
        - 'energia_injetada_fp': Valor da quarta posição convertido para Decimal.
        - 'energia_injetada': Valor fixo 0 convertido para Decimal.
        - 'energia_ativa_fp': Valor da quinta posição convertido para Decimal.
        - 'energia_ativa': Valor fixo 0 convertido para Decimal.
        - 'credito_utilizado': Valor da sexta posição convertido para Decimal.
        - 'saldo_mes': Valor da sétima posição convertido para Decimal.
        - 'saldo_transferido': Valor da oitava posição convertido para Decimal.
        - 'saldo_final': Valor da nona posição convertido para Decimal.
        
        Se ocorrer qualquer exceção durante a extração ou conversão de um campo, o valor
        padrão '-' (hífen) será utilizado para esse campo.

        Args:
            tabela (List[Any]): Estrutura de tabela extraída do PDF, onde se espera que os dados
                estejam em tabela[0][2].

        Returns:
            Dict[str, Union[str, Decimal]]: Dicionário contendo os campos extraídos com as chaves:
                - 'referencia'
                - 'saldo_anterior'
                - 'cred_receb'
                - 'energia_injetada'
                - 'energia_injetada_fp'
                - 'energia_ativa'
                - 'energia_ativa_fp'
                - 'credito_utilizado'
                - 'saldo_mes'
                - 'saldo_transferido'
                - 'saldo_final'
        """
        resultado: Dict[str, Union[str, Decimal]] = {}

        try:
            dados = tabela[0][2]
        except IndexError:
            return resultado

        # Processa o campo 'referencia'
        try:
            referencia = dados[0]
            referencia = referencia.replace("/", "").replace("-", "")
        except Exception:
            referencia = "-"

        saldo_anterior = self.converte_para_decimal(dados[1])
        cred_receb = self.converte_para_decimal(dados[2])
        energia_injetada_fp = self.converte_para_decimal(dados[3])
        energia_injetada: Decimal = Decimal(0)
        energia_ativa_fp = self.converte_para_decimal(dados[4])
        energia_ativa: Decimal = Decimal(0)
        credito_utilizado = self.converte_para_decimal(dados[5])
        saldo_mes = self.converte_para_decimal(dados[6])
        saldo_transferido = self.converte_para_decimal(dados[7])
        saldo_final = self.converte_para_decimal(dados[8])

        resultado["referencia"] = referencia
        resultado["saldo_anterior"] = saldo_anterior
        resultado["cred_receb"] = cred_receb
        resultado["energia_injetada"] = energia_injetada
        resultado["energia_injetada_fp"] = energia_injetada_fp
        resultado["energia_ativa"] = energia_ativa
        resultado["energia_ativa_fp"] = energia_ativa_fp
        resultado["credito_utilizado"] = credito_utilizado
        resultado["saldo_mes"] = saldo_mes
        resultado["saldo_transferido"] = saldo_transferido
        resultado["saldo_final"] = saldo_final

        return resultado

    def inserir_azul_copel(self, cliente: str, dicionario: dict, usina_uc: str, origem: Union[UnidadeConsumidora, Usinas]) -> None:
        """
        Insere um registro de RelatorioAzul.
        
        A origem pode ser uma instância de Usinas ou de UnidadeConsumidora. Se for Usinas, o registro
        será associado ao campo 'usina'; caso contrário, ao campo 'unidade_consumidora'.
        
        Args:
            cliente (str): Identificador do cliente.
            dicionario (dict): Dicionário com os dados necessários.
            usina_uc (str): UC da usina extraída do PDF.
            origem (UnidadeConsumidora | Usinas): Instância da origem.
        
        Raises:
            ValidationError: Se a conversão da referência falhar ou se algum dado estiver ausente.
        """
        
        referencia = None
        try:
            referencia = datetime.strptime(dicionario['referencia'], "%m%Y").date().replace(day=1)
            print(f'referencia --{referencia}')
        except Exception as e:
            print(f"Erro na conversão da referência: {e}")
            return  # Retorna early se não conseguir converter a referência
            
        print(dicionario['uc'])
        # Busca a usina pelo UC extraído do PDF
        usina_do_pdf = Usinas.objects.filter(uc=usina_uc).first()
        
        if dicionario['uc'] and referencia:       
            # Define os campos de relacionamento conforme o tipo de origem
            if isinstance(origem, Usinas):
                # Se a origem é uma Usina, salva com usina=origem e unidade_consumidora=None
                RelatorioAzul.objects.create(
                    uc=dicionario['uc'],
                    referencia=referencia,
                    distribuidora_id=self.distribuidora_id,
                    cliente_id=cliente,
                    saldo_anterior=dicionario['saldo_anterior'],
                    credito_recebido=dicionario['cred_receb'],
                    energia_injetada_fora_ponta=dicionario['energia_injetada_fp'],
                    energia_injetada_ponta=dicionario['energia_injetada'],
                    consumo_fora_ponta=dicionario['energia_ativa_fp'],
                    consumo_ponta=dicionario['energia_ativa'],
                    credito_utilizado=dicionario['credito_utilizado'],
                    saldo_mes=dicionario['saldo_mes'],
                    saldo_transferido=dicionario['saldo_transferido'],
                    saldo_final=dicionario['saldo_final'],
                    usina=origem,
                    unidade_consumidora=None,
                )
            else:
                # Se a origem é uma UnidadeConsumidora, salva com unidade_consumidora=origem e usina=usina_do_pdf
                RelatorioAzul.objects.create(
                    uc=dicionario['uc'],
                    referencia=referencia,
                    distribuidora_id=self.distribuidora_id,
                    cliente_id=cliente,
                    saldo_anterior=dicionario['saldo_anterior'],
                    credito_recebido=dicionario['cred_receb'],
                    energia_injetada_fora_ponta=dicionario['energia_injetada_fp'],
                    energia_injetada_ponta=dicionario['energia_injetada'],
                    consumo_fora_ponta=dicionario['energia_ativa_fp'],
                    consumo_ponta=dicionario['energia_ativa'],
                    credito_utilizado=dicionario['credito_utilizado'],
                    saldo_mes=dicionario['saldo_mes'],
                    saldo_transferido=dicionario['saldo_transferido'],
                    saldo_final=dicionario['saldo_final'],
                    unidade_consumidora=origem,
                    usina=usina_do_pdf,
                )
                print('passou')
    def processa_azul_celesc(self, tabela: List[Any], texto: str, usina_uc: str) -> Dict[str, Union[str, Decimal]]:
        """
        Processa os dados extraídos e insere/atualiza o registro de Azul_Copel_Extracao.
        
        Extrai a UC a partir do texto, processa os dados da tabela e determina se a origem é uma Usinas
        ou uma UnidadeConsumidora. Em seguida, chama inserir_azul_copel com a origem apropriada.
        
        Args:
            tabela (List[Any]): Dados extraídos da tabela.
            texto (str): Texto extraído do PDF.
        
        Returns:
            Dict[str, Union[str, Decimal]]: Dicionário com os dados processados.
        """
        uc: str = self.extrai_uc_fatura(texto)
        dados: dict = {'uc': uc}
        dados.update(self.extrai_valores_azul_celesc(tabela))

       # Tenta encontrar uma instância de Usinas pela UC
        usina = Usinas.objects.filter(uc=uc).first()
        if usina:
            self.inserir_azul_celesc(self.cliente_id, dados, usina_uc, usina)
        else:
            unidade_consumidora = UnidadeConsumidora.objects.filter(user__username=uc).first()
            
            if not unidade_consumidora:
                unidade_consumidora = self.buscar_ou_criar_unidade_consumidora(uc)
            
            self.inserir_azul_celesc(self.cliente_id, dados, usina_uc, unidade_consumidora)
            
        
        return dados

    def extrai_valores_azul_celesc(self, tabela: List[Any]) -> Dict[str, Union[str, Decimal]]:
        
        def para_decimal(valor) -> Decimal:
            """Converte valores para Decimal mantendo precisão."""
            if valor is None:
                return Decimal("0")
            # Garante que vírgula seja tratada como ponto
            valor_str = str(valor).strip().replace('.', '').replace(',', '.')
            try:
                return Decimal(valor_str)
            except:
                return Decimal("0")

        def decimal_para_float(dados):
            """Converte Decimal para float recursivamente."""
            if isinstance(dados, dict):
                return {chave: decimal_para_float(valor) for chave, valor in dados.items()}
            elif isinstance(dados, list):
                return [decimal_para_float(valor) for valor in dados]
            elif isinstance(dados, Decimal):
                return float(dados)
            return dados

        dados_processados = {}
        
        for tabela_item in tabela:
            if not tabela_item:
                continue
                
            # Ignora cabeçalho e processa linhas
            for linha_idx, linha in enumerate(tabela_item[1:], 1):
                if not linha:
                    continue

                # Extrai referência no formato MMyyyy
                if linha[0]:
                    try:
                        partes = linha[0].split("/")
                        if len(partes) == 2:
                            ano, mes = partes
                            referencia = f"{mes.zfill(2)}{ano}"
                        else:
                            referencia = linha[0]
                    except:
                        referencia = linha[0]
                else:
                    referencia = f"linha_{linha_idx}"

                posto_tarifario = linha[1] if len(linha) > 1 and linha[1] else "PT"

                # Extrai valores da linha com validação de índice
                valores = [para_decimal(linha[i]) if len(linha) > i else Decimal('0') for i in range(2, 11)]
                
                consumo_periodo, energia_injetada_periodo, saldo_periodos_anteriores, \
                consumo_faturado_periodo, energia_excedente_periodo, saldo_compensacao, \
                excedentes_distribuidos, energia_alocada, saldo_final = valores

                # Cálculos
                credito_utilizado = (consumo_periodo - consumo_faturado_periodo).quantize(Decimal("0.01"))
                saldo_final_calc = (energia_excedente_periodo + saldo_compensacao).quantize(Decimal("0.01"))

                # Estrutura os dados
                if referencia not in dados_processados:
                    dados_processados[referencia] = {}

                dados_processados[referencia][posto_tarifario] = {
                    "posto tarifario": posto_tarifario,
                    "consumo": consumo_periodo,
                    "energia injetada": energia_injetada_periodo,
                    "saldo anterior": saldo_periodos_anteriores,
                    "consumo faturado": consumo_faturado_periodo,
                    "credito utilizado": credito_utilizado,
                    "saldo mes": energia_excedente_periodo,
                    "saldo apos compensacao": saldo_compensacao,
                    "excedentes distribuídos": excedentes_distribuidos,
                    "energia alocada": energia_alocada,
                    "saldo final": saldo_final_calc
                }

        # Converte Decimals para float antes de retornar
        return dados_processados

    def inserir_azul_celesc(self, cliente: str, dicionario: dict, usina_uc: str, origem: Union[UnidadeConsumidora, Usinas]) -> None:
        """
        Insere um registro de RelatorioAzul.
        
        A origem pode ser uma instância de Usinas ou de UnidadeConsumidora. Se for Usinas, o registro
        será associado ao campo 'usina'; caso contrário, ao campo 'unidade_consumidora'.
        
        Args:
            cliente (str): Identificador do cliente.
            dicionario (dict): Dicionário com os dados necessários.
            usina_uc (str): UC da usina extraída do PDF.
            origem (UnidadeConsumidora | Usinas): Instância da origem.
        
        Raises:
            ValidationError: Se a conversão da referência falhar ou se algum dado estiver ausente.
        """
        
        # Busca a usina pelo UC extraído do PDF
        usina_do_pdf = Usinas.objects.filter(uc=usina_uc).first()
        
        # Processa cada referência encontrada no dicionário
        for referencia_str, dados_referencia in dicionario.items():
            # Pula a chave 'uc' que não é uma referência de data
            if referencia_str == 'uc':
                continue
                
            try:
                # Converte a referência de string para data
                referencia = datetime.strptime(referencia_str, "%m%Y").date().replace(day=1)
            except Exception as e:
                raise ValidationError(f"Erro na conversão da referência '{referencia_str}': {e}")

            # Extrai os dados dos postos tarifários
            dados_fp = dados_referencia.get('FP', {})
            dados_pt = dados_referencia.get('PT', {})
            
            # Define os campos de relacionamento conforme o tipo de origem
            if isinstance(origem, Usinas):
                # Se a origem é uma Usina, salva com usina=origem e unidade_consumidora=None
                RelatorioAzul.objects.create(
                    uc=dicionario['uc'],
                    referencia=referencia,
                    distribuidora_id=self.distribuidora_id,
                    cliente_id=cliente,
                    saldo_anterior=dados_fp.get('saldo anterior', Decimal('0')),
                    credito_recebido=Decimal('0'),
                    energia_injetada_fora_ponta=dados_fp.get('energia injetada', Decimal('0')),
                    energia_injetada_ponta=dados_pt.get('energia injetada', Decimal('0')),
                    consumo_fora_ponta=dados_fp.get('consumo', Decimal('0')),
                    consumo_ponta=dados_pt.get('consumo', Decimal('0')),
                    credito_utilizado=dados_fp.get('credito utilizado', Decimal('0')),
                    saldo_mes=dados_fp.get('saldo mes', Decimal('0')),
                    saldo_transferido=Decimal('0'),
                    saldo_final=dados_fp.get('saldo final', Decimal('0')),
                    usina=origem,
                    unidade_consumidora=None,
                )

            else:
                # Se a origem é uma UnidadeConsumidora, salva com unidade_consumidora=origem e usina=usina_do_pdf
                RelatorioAzul.objects.create(
                    uc=dicionario['uc'],
                    referencia=referencia,
                    distribuidora_id=self.distribuidora_id,
                    cliente_id=cliente,
                    saldo_anterior=dados_fp.get('saldo anterior', Decimal('0')),
                    credito_recebido=Decimal('0'),
                    energia_injetada_fora_ponta=dados_fp.get('energia injetada', Decimal('0')),
                    energia_injetada_ponta=dados_pt.get('energia injetada', Decimal('0')),
                    consumo_fora_ponta=dados_fp.get('consumo', Decimal('0')),
                    consumo_ponta=dados_pt.get('consumo', Decimal('0')),
                    credito_utilizado=dados_fp.get('credito utilizado', Decimal('0')),
                    saldo_mes=dados_fp.get('saldo mes', Decimal('0')),
                    saldo_transferido=Decimal('0'),
                    saldo_final=dados_fp.get('saldo final', Decimal('0')),
                    unidade_consumidora=origem,
                    usina=usina_do_pdf,
                )

    def buscar_ou_criar_unidade_consumidora(self,uc: str) -> UnidadeConsumidora:
        """
        Recupera ou cria uma UnidadeConsumidora para o UC fornecido.

        Primeiro, tenta encontrar uma UnidadeConsumidora associada ao usuário cujo username é igual a `uc`.
        Se não existir, busca o usuário e, se este não existir, cria-o com valores padrão.
        Em seguida, cria uma nova UnidadeConsumidora associando o usuário ao Cliente informado
        e à Distribuidora padrão (ou a especificada pelo parâmetro `distribuidora_pk`).

        Args:
            uc (str): Identificador da Unidade Consumidora, normalmente correspondente ao username do usuário.
            cliente_id (int): ID do Cliente a ser associado à UnidadeConsumidora.
            distribuidora_pk (int, optional): Chave primária da Distribuidora. Default é 1.

        Returns:
            UnidadeConsumidora: Instância existente ou recém-criada da UnidadeConsumidora.

        Raises:
            ValidationError: Se ocorrer algum erro durante a criação do usuário ou UnidadeConsumidora.
        """
        # Tenta encontrar a UnidadeConsumidora existente
        unidade_consumidora = UnidadeConsumidora.objects.filter(user__username=uc).first()
        if unidade_consumidora:
            return unidade_consumidora

        # Se não existir, tenta buscar o usuário correspondente
        user = Users.objects.filter(username=uc).first()
        if not user:
            try:
                # Cria um novo usuário com o username fornecido e define senha inutilizável.
                user = Users.objects.create(username=uc)
                user.set_unusable_password()
                user.save()
            except Exception as e:
                raise ValidationError(f"Erro ao criar usuário para UC '{uc}': {e}")

        try:
            # Recupera a instância do Cliente
            cliente_instance = Cliente.objects.get(pk=self.cliente_id)
        except Cliente.DoesNotExist:
            raise ValidationError(f"Cliente com ID '{self.cliente_id}' não encontrado.")

        try:
            # Recupera a Distribuidora (padrão ou conforme informado)
            distribuidora_instance = Distribuidora.objects.get(pk=self.distribuidora_id)
        except Distribuidora.DoesNotExist:
            raise ValidationError(f"Distribuidora com ID '{self.distribuidora_id}' não encontrada.")

        # Cria e retorna a UnidadeConsumidora
        try:
            unidade_consumidora = UnidadeConsumidora.objects.create(
                user=user,
                distribuidora=distribuidora_instance,
                cliente=cliente_instance
            )
        except Exception as e:
            raise ValidationError(f"Erro ao criar UnidadeConsumidora para UC '{uc}': {e}")

        return unidade_consumidora


