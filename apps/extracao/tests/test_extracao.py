import pytest
from unittest.mock import patch
from datetime import datetime
from decimal import Decimal
from django.db.utils import IntegrityError
from relatorios.armazenamento import ArmazenamentoService
from faturas.models import Fatura, SaldoGeracao
from extracao.copel import Copel
from usuarios.models import UnidadeConsumidora
from usinas.models import Usinas

@pytest.mark.django_db
class TestCopelProcessamento:

    def test_processa_agrupada_copel_vazio(self):
        """Deve retornar uma lista vazia se pdf_textos for vazio."""
        copel = Copel(cliente_id=1, distribuidora_id=1)
        resultado = copel.processa_agrupada_copel([])
        assert resultado == []

    @patch.object(Copel, "_extrair_dados_fatura", return_value=None)
    def test_processa_agrupada_copel_pagina_invalida(self, mock_extrair):
        """Deve ignorar páginas sem dados válidos."""
        copel = Copel(cliente_id=1, distribuidora_id=1)
        resultado = copel.processa_agrupada_copel(["Texto inválido"])
        assert resultado == []

    @patch.object(Copel, "_extrair_dados_fatura")
    @patch.object(Copel, "_criar_fatura")
    def test_processa_agrupada_copel_criacao_fatura(self, mock_criar, mock_extrair):
        """Deve criar uma fatura para cada página válida."""
        copel = Copel(cliente_id=1, distribuidora_id=1)
        mock_criar.return_value = Fatura(id=1, uc="9198750")

        
        mock_fatura = {
            "uc": "9198750",
            "referencia": "01/2025",
            "itens_fatura": {},  
            "tipo_fatura": "consumo"
        }
        
        mock_extrair.return_value = mock_fatura

        resultado = copel.processa_agrupada_copel(["Texto válido"])

        
        assert resultado  # Garante que a lista não está vazia
        assert resultado[0]["status"] == "sucesso"
        assert resultado[0]["fatura_id"] == 1


    @patch.object(Copel, "_processar_itens_fatura")
    def test_processa_agrupada_copel_processa_itens(self, mock_processar):
        """Deve chamar _processar_itens_fatura para cada fatura criada."""
        copel = Copel(cliente_id=1, distribuidora_id=1)
        mock_processar.return_value = {"encargos": 2}

        # Corrigindo o retorno do mock para incluir 'itens_fatura'
        mock_fatura = {
            "uc": "9198750",
            "referencia": "01/2025",
            "itens_fatura": {},    
            "tipo_fatura": "consumo"
        }

        with patch.object(Copel, "_extrair_dados_fatura", return_value=mock_fatura):
            with patch.object(Copel, "_criar_fatura", return_value=Fatura(id=1, uc="9198750")):
                resultado = copel.processa_agrupada_copel(["Texto válido"])
                # Agora, resultado não deve ser vazio
                assert resultado[0]["status"] == "sucesso"
                assert resultado[0]["itens_processados"]["encargos"] == 2


    @patch.object(Copel, "_processar_saldo_geracao")
    def test_processa_agrupada_copel_processa_saldo(self, mock_saldo):
        """Deve chamar _processar_saldo_geracao quando há GERAC na fatura."""
        copel = Copel(cliente_id=1, distribuidora_id=1)
        mock_saldo.return_value = None

        # Corrigindo o mock para garantir que 'GERAC' seja uma lista não vazia
        mock_fatura = {
            "uc": "9198750",
            "referencia": "01/2025",
            "GERAC": [{"id": "0040621219", "codigo": "TP", "valor": 3480}],
            "itens_fatura": {},
            "tipo_fatura": "geracao"
        }

        with patch.object(Copel, "_extrair_dados_fatura", return_value=mock_fatura):
            with patch.object(Copel, "_criar_fatura", return_value=Fatura(id=1, uc="9198750")):
                copel.processa_agrupada_copel(["Texto válido"])

                # Verificando se o método foi chamado corretamente
                mock_saldo.assert_called_once()
    
    @patch.object(Copel, "_processar_saldo_geracao")
    def test_processa_agrupada_copel_saldo_acumulado_sem_gerac(self, mock_saldo):
        """Deve chamar _processar_saldo_geracao mesmo sem GERAC, se saldo_acumulado existir."""
        copel = Copel(cliente_id=1, distribuidora_id=1)
        mock_saldo.return_value = None

        mock_fatura = {
            "uc": "9198750",
            "referencia": "01/2025",
            "GERAC": [],  # Lista vazia
            "saldo_acumulado": "146",  # Possui saldo acumulado
            "itens_fatura": {},
            "tipo_fatura": "geracao"
        }

        with patch.object(Copel, "_extrair_dados_fatura", return_value=mock_fatura):
            with patch.object(Copel, "_criar_fatura", return_value=Fatura(id=1, uc="9198750")):
                copel.processa_agrupada_copel(["Texto válido"])

                mock_saldo.assert_called_once()

    def test_processa_agrupada_copel_erro_na_transacao(self):
        """Deve reverter a transação se um erro ocorrer."""
        copel = Copel(cliente_id=1, distribuidora_id=1)

        with patch.object(Copel, "_criar_fatura", side_effect=IntegrityError("Erro no banco")):
            resultado = copel.processa_agrupada_copel(["Texto válido"])
            assert resultado == []


@pytest.mark.django_db
class TestExtracaoFatura:

    def test_extrai_dados_fatura_vazio(self):
        """Deve retornar None se a fatura não tiver dados essenciais."""
        copel = Copel(cliente_id=1, distribuidora_id=1)
        resultado = copel._extrair_dados_fatura("")
        assert resultado is None

    def test_extrai_dados_fatura_completa(self):
        """Deve extrair corretamente os dados de uma fatura válida."""
        copel = Copel(cliente_id=1, distribuidora_id=1)
        texto_fatura = "Texto de exemplo contendo os dados da fatura..."
        with patch.object(Copel, "extrai_uc_fatura", return_value="9198750"):
            with patch.object(Copel, "extrair_referencia_venc_valor", return_value={"referencia": "01/2025"}):
                resultado = copel._extrair_dados_fatura(texto_fatura)
                assert resultado["uc"] == "9198750"
                assert resultado["referencia"] == "01/2025"



@pytest.mark.django_db
class TestCriarFatura:

    def test_criar_fatura_sucesso(self):
        """Deve criar uma fatura corretamente."""
        copel = Copel(cliente_id=1, distribuidora_id=1)
        
        # Simulando uma fatura com unidade consumidora
        dados_fatura = {
            "uc": "9198750",
            "referencia": "01/2025",
            "data_vencimento": "20/02/2025",
            "valor_fatura": "R$325,46",
            "leitura_anterior": "04/12/2024",
            "leitura_atual": "04/01/2025",
            "dias_faturados": "31",
            "tipo_fatura": "consumo",
            "unidade_consumidora": UnidadeConsumidora(user_id=1),
            "usina": None
        }

        with patch.object(Fatura.objects, "create", return_value=Fatura(id=1, uc="9198750")):
            resultado = copel._criar_fatura(dados_fatura)

        assert resultado.uc == "9198750"

    
    def test_criar_fatura_sucesso_geracao(self):
        """Deve criar uma fatura corretamente para uma usina."""
        copel = Copel(cliente_id=1, distribuidora_id=1)
        
        # Simulando uma fatura de geração para uma usina
        dados_fatura = {
            "uc": "9198750",
            "referencia": "01/2025",
            "data_vencimento": "20/02/2025",
            "valor_fatura": "R$325,46",
            "leitura_anterior": "04/12/2024",
            "leitura_atual": "04/01/2025",
            "dias_faturados": "31",
            "tipo_fatura": "geracao",
            "unidade_consumidora": None,  
            "usina": Usinas(id=1)  
        }

        with patch.object(Fatura.objects, "create", return_value=Fatura(id=1, uc="9198750")):
            resultado = copel._criar_fatura(dados_fatura)

        assert resultado.uc == "9198750"

@pytest.mark.django_db
class TestProcessamentoItens:

    def test_processar_itens_fatura_vazio(self):
        """Deve retornar contagens zeradas se a fatura não tiver itens."""
        copel = Copel(cliente_id=1, distribuidora_id=1)
        resultado = copel._processar_itens_fatura(Fatura(id=1), {})
        assert resultado == {"encargos": 0, "bandeira_tarifaria": 0, "energia_compensada": 0, "consumo_faturado": 0}

    