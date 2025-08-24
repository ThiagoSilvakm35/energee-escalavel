import pytest
from unittest.mock import patch, MagicMock
from extracao.api import processar_pdf_em_lotes

def test_processar_pdf_em_lotes():
    cliente = "cliente_teste"
    caminho_s3 = "caminho/s3/teste.pdf"
    pdf_file = "arquivo_teste.pdf"

    with patch("extracao.api.contar_paginas_pdf", return_value=230) as mock_contar_paginas:
        with patch("extracao.tasks.processar_pdf.si", side_effect=lambda c, p, l: MagicMock(name="extracao.tasks.processar_pdf")) as mock_processar:
            with patch("extracao.tasks.espera.s", side_effect=lambda t: MagicMock(name="extracao.tasks.espera")) as mock_espera:
                with patch("extracao.api.chain") as mock_chain:
                    
                    resultado = processar_pdf_em_lotes(cliente, caminho_s3, pdf_file)

                    # Verifica se chain foi chamado corretamente
                    mock_chain.assert_called_once()

                    # Verifica se a contagem de páginas foi chamada corretamente
                    mock_contar_paginas.assert_called_once_with(pdf_file)

                    # Verifica se as tarefas foram criadas corretamente
                    assert mock_processar.call_count == 2  # Dois lotes: 1-200 e 201-230

                    # Verifica que o retorno é um dicionário, sem testar um ID fixo
                    assert isinstance(resultado, dict)
                    assert "task_id" in resultado
                    assert isinstance(resultado["task_id"], MagicMock)  # Garantir que é um mock

def test_processar_pdf_em_lotes_pdf_pequeno():
    cliente = "cliente_teste"
    caminho_s3 = "caminho/s3/teste.pdf"
    pdf_file = "arquivo_teste.pdf"

    with patch("extracao.api.contar_paginas_pdf", return_value=150) as mock_contar_paginas:
        with patch("extracao.tasks.processar_pdf.si", side_effect=lambda c, p, l: MagicMock(name="extracao.tasks.processar_pdf")) as mock_processar:
            with patch("extracao.tasks.espera.s", side_effect=lambda t: MagicMock(name="extracao.tasks.espera")) as mock_espera:
                with patch("extracao.api.chain") as mock_chain:
                    
                    resultado = processar_pdf_em_lotes(cliente, caminho_s3, pdf_file)

                    # Verifica se `chain()` foi chamado
                    mock_chain.assert_called_once()

                    # O PDF tem menos de 200 páginas, então deve haver apenas 1 chamada para `processar_pdf.si()`
                    assert mock_processar.call_count == 1


def test_processar_pdf_em_lotes_pdf_exatamente_200_paginas():
    cliente = "cliente_teste"
    caminho_s3 = "caminho/s3/teste.pdf"
    pdf_file = "arquivo_teste.pdf"

    with patch("extracao.api.contar_paginas_pdf", return_value=200) as mock_contar_paginas:
        with patch("extracao.tasks.processar_pdf.si", side_effect=lambda c, p, l: MagicMock(name="extracao.tasks.processar_pdf")) as mock_processar:
            with patch("extracao.tasks.espera.s", side_effect=lambda t: MagicMock(name="extracao.tasks.espera")) as mock_espera:
                with patch("extracao.api.chain") as mock_chain:
                    
                    resultado = processar_pdf_em_lotes(cliente, caminho_s3, pdf_file)

                    # Verifica se `chain()` foi chamado
                    mock_chain.assert_called_once()

                    # O PDF tem exatamente 200 páginas, então deve haver apenas 1 chamada para `processar_pdf.si()`
                    assert mock_processar.call_count == 1



def test_processar_pdf_em_lotes_pdf_grande():
    cliente = "cliente_teste"
    caminho_s3 = "caminho/s3/teste.pdf"
    pdf_file = "arquivo_teste.pdf"

    with patch("extracao.api.contar_paginas_pdf", return_value=450) as mock_contar_paginas:
        with patch("extracao.tasks.processar_pdf.si", side_effect=lambda c, p, l: MagicMock(name="extracao.tasks.processar_pdf")) as mock_processar:
            with patch("extracao.tasks.espera.s", side_effect=lambda t: MagicMock(name="extracao.tasks.espera")) as mock_espera:
                with patch("extracao.api.chain") as mock_chain:
                    
                    resultado = processar_pdf_em_lotes(cliente, caminho_s3, pdf_file)

                    # Verifica se `chain()` foi chamado
                    mock_chain.assert_called_once()

                    # O PDF de 450 páginas deve ser dividido em 3 lotes: (1-200), (201-400) e (401-450)
                    assert mock_processar.call_count == 3


def test_processar_pdf_em_lotes_pdf_201_paginas():
    cliente = "cliente_teste"
    caminho_s3 = "caminho/s3/teste.pdf"
    pdf_file = "arquivo_teste.pdf"

    with patch("extracao.api.contar_paginas_pdf", return_value=201) as mock_contar_paginas:
        with patch("extracao.tasks.processar_pdf.si", side_effect=lambda c, p, l: MagicMock(name="extracao.tasks.processar_pdf")) as mock_processar:
            with patch("extracao.tasks.espera.s", side_effect=lambda t: MagicMock(name="extracao.tasks.espera")) as mock_espera:
                with patch("extracao.api.chain") as mock_chain:
                    
                    resultado = processar_pdf_em_lotes(cliente, caminho_s3, pdf_file)

                    # Verifica se `chain()` foi chamado
                    mock_chain.assert_called_once()

                    # Deve haver **dois** lotes: (1-200) e (201)
                    assert mock_processar.call_count == 2

def test_processar_pdf_em_lotes_pdf_vazio():
    cliente = "cliente_teste"
    caminho_s3 = "caminho/s3/teste.pdf"
    pdf_file = "arquivo_teste.pdf"

    with patch("extracao.api.contar_paginas_pdf", return_value=0) as mock_contar_paginas:
        with patch("extracao.tasks.processar_pdf.si", side_effect=lambda c, p, l: MagicMock(name="extracao.tasks.processar_pdf")) as mock_processar:
            with patch("extracao.tasks.espera.s", side_effect=lambda t: MagicMock(name="extracao.tasks.espera")) as mock_espera:
                with patch("extracao.api.chain") as mock_chain:
                    
                    resultado = processar_pdf_em_lotes(cliente, caminho_s3, pdf_file)

                    # Se o PDF não tem páginas, `processar_pdf.si()` **não** deve ser chamado
                    assert mock_processar.call_count == 0

                    # `chain()` também **não** deve ser chamado
                    mock_chain.assert_not_called()

                    # O retorno esperado deve indicar erro
                    assert resultado == {"task_id": None}

def test_processar_pdf_em_lotes_erro_ao_abrir_pdf():
    cliente = "cliente_teste"
    caminho_s3 = "caminho/s3/teste.pdf"
    pdf_file = "arquivo_teste.pdf"

    with patch("extracao.api.contar_paginas_pdf", side_effect=Exception("Erro ao abrir PDF")) as mock_contar_paginas:
        with patch("extracao.tasks.processar_pdf.si") as mock_processar:
            with patch("extracao.tasks.espera.s") as mock_espera:
                with patch("extracao.api.chain") as mock_chain:
                    
                    resultado = processar_pdf_em_lotes(cliente, caminho_s3, pdf_file)

                    # `processar_pdf.si()` **não** deve ser chamado
                    assert mock_processar.call_count == 0

                    # `chain()` também **não** deve ser chamado
                    mock_chain.assert_not_called()

                    # O retorno esperado deve indicar erro
                    assert resultado == {"task_id": None}


