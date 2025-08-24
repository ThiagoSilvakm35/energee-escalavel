from celery import shared_task
import time
from .copel import Copel
from .celesc import Celesc
from .azul import Azul
from django.core.files.storage import default_storage
import pdfplumber
from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from typing import Optional, List, Dict, Any
import logging
import os

@shared_task
def espera(segundos=None, *args, **kwargs):
    if segundos is None or not isinstance(segundos, (int, float)):
        segundos = 10 
    time.sleep(segundos)

def processa_paginas_pdf(pdf: pdfplumber.PDF, pagina: int) -> Optional[str]:
    """
    Extrai o texto de uma página específica de um PDF e envia status via WebSockets.

    Args:
        pdf (pdfplumber.PDF): Objeto PDF aberto com pdfplumber.
        pagina (int): Número da página a ser processada (base 0).

    Returns:
        Optional[str]: Texto extraído da página ou None se falhar.
    """
    total_pages: int = len(pdf.pages)
    channel_layer = get_channel_layer()

    try:
        text: Optional[str] = pdf.pages[pagina].extract_text()
        if text is None:
            text = ""  # Garantir que retorna uma string vazia caso não haja texto extraído
    except Exception as e:
        text = None

    # Envia status de progresso via WebSockets
    async_to_sync(channel_layer.group_send)(
        "pdf_progress",
        {
            "type": "page_processed",
            "uc": "N/A",
            "page_number": pagina + 1,
            "total_pages": total_pages,
            "status": "Processando",
        },
    )

    return text

@shared_task
def processar_pdf_copel(cliente, caminho_s3: str, paginas: List[int]) -> List[Dict[str, Any]]:
    """
    Tarefa Celery para processar um PDF armazenado no S3 e extrair texto das páginas especificadas.

    Args:
        cliente (int): ID do cliente.
        caminho_s3 (str): Caminho do PDF armazenado no S3.
        paginas (List[int]): Lista de números de páginas a serem processadas.

    Returns:
        List[Dict[str, Any]]: Lista de resultados do processamento de cada página.
    """
    copel = Copel(cliente_id=cliente, distribuidora_id=1)
    resultados = []

    try:
        with default_storage.open(caminho_s3, "rb") as pdf_file:
            with pdfplumber.open(pdf_file) as pdf:
                for pagina in paginas:
                    texto = processa_paginas_pdf(pdf, pagina)

                    # Copel.processa_agrupada_copel espera uma lista de textos, então passamos [texto]
                    resultado_pagina = copel.processa_agrupada_copel([texto])
                    resultados.append({
                        "pagina": pagina,
                        "resultado": resultado_pagina
                    })

    except Exception as e:
        pass

    return resultados

@shared_task
def processar_pdf_celesc(cliente, caminho_s3: str, paginas: List[int]) -> List[Dict[str, Any]]:
    """
    Tarefa Celery para processar um PDF armazenado no S3 e extrair texto das páginas especificadas.

    Args:
        cliente (int): ID do cliente.
        caminho_s3 (str): Caminho do PDF armazenado no S3.
        paginas (List[int]): Lista de números de páginas a serem processadas.

    Returns:
        List[Dict[str, Any]]: Lista de resultados do processamento de cada página.
    """
    celesc = Celesc(cliente_id=cliente, distribuidora_id=2)
    resultados = []

    try:
        with default_storage.open(caminho_s3, "rb") as pdf_file:
            with pdfplumber.open(pdf_file) as pdf:
                total_pages = len(pdf.pages)
                channel_layer = get_channel_layer()
                
                for pagina in paginas:
                    # Ajusta o índice da página (base 0)
                    idx_pagina = pagina - 1
                    if idx_pagina < 0 or idx_pagina >= total_pages:
                        continue
                        
                    try:
                        text = pdf.pages[idx_pagina].extract_text() or ""
                    except Exception as e:
                        text = ""
                    
                    # Envia status de progresso via WebSockets
                    async_to_sync(channel_layer.group_send)(
                        "pdf_progress",
                        {
                            "type": "page_processed",
                            "uc": "N/A",
                            "page_number": pagina,
                            "total_pages": total_pages,
                            "status": "Processando",
                        },
                    )
                    
                    # Processa o texto extraído
                    resultado = celesc.processa_agrupada_celesc(text)
                    resultados.append({
                        "pagina": pagina,
                        "resultado": resultado
                    })
    except Exception as e:
        pass

    return resultados


@shared_task
def processar_pdf_azul_copel(cliente: int, caminho_s3: str, paginas: List[int]) -> List[Dict[str, Any]]:
    
    """
    Tarefa Celery para processar um PDF extraído do S3 e extrair tabelas e textos para a distribuidora Azul Copel.

    Args:
        cliente (int): ID do cliente associado ao processamento do PDF.
        caminho_s3 (str): Caminho do arquivo PDF armazenado no S3.
        paginas (List[int]): Lista de números de páginas a serem processadas.

    Returns:
        List[Dict[str, Any]]: Lista de resultados do processamento de cada página.
    """
    azul = Azul(cliente_id=cliente, distribuidora_id=int(os.getenv('COPEL_ID')))
    resultados = []
    
    try:
        with default_storage.open(caminho_s3, "rb") as pdf_file:
            with pdfplumber.open(pdf_file) as pdf:
                total_pages = len(pdf.pages)
                print(total_pages)
                channel_layer = get_channel_layer()

                texto_usina = pdf.pages[0].extract_text()
                usina_uc = azul.extrai_uc_fatura(texto_usina)

                for pagina in paginas:
                    idx_pagina = pagina - 1
                    print(idx_pagina)
                    if idx_pagina < 0 or idx_pagina >= total_pages:
                        continue
                    
                    try:
                        tabelas = pdf.pages[idx_pagina].extract_tables() or []
                        texto = pdf.pages[idx_pagina].extract_text() or ""
                    except Exception as e:
                        tabelas = []
                        texto = ""

                    async_to_sync(channel_layer.group_send)(
                        "pdf_progress",
                        {
                            "type": "page_processed",
                            "uc": usina_uc,
                            "page_number": pagina,
                            "total_pages": total_pages,
                            "status": "Processando",
                        },
                    )

                    resultado = azul.processa_azul_copel(tabelas, texto, usina_uc)
                    resultados.append({
                        "pagina": pagina,
                        "resultado": resultado
                    })
    except Exception as e:
        print('erro', e)
        logging.getLogger(__name__).exception("Erro ao processar PDF Azul Copel")

    return resultados


@shared_task
def processar_pdf_azul_celesc(cliente: int, caminho_s3: str, paginas: List[int]) -> List[Dict[str, Any]]:
    
    """
    Tarefa Celery para processar um PDF extraído do S3 e extrair tabelas e textos para a distribuidora Azul Copel.

    Args:
        cliente (int): ID do cliente associado ao processamento do PDF.
        caminho_s3 (str): Caminho do arquivo PDF armazenado no S3.
        paginas (List[int]): Lista de números de páginas a serem processadas.

    Returns:
        List[Dict[str, Any]]: Lista de resultados do processamento de cada página.
    """
    azul = Azul(cliente_id=cliente, distribuidora_id=int(os.getenv('CELESC_ID')))
    resultados = []
    
    try:
        with default_storage.open(caminho_s3, "rb") as pdf_file:
            with pdfplumber.open(pdf_file) as pdf:
                total_pages = len(pdf.pages)
                channel_layer = get_channel_layer()

                texto_usina = pdf.pages[0].extract_text()
                usina_uc = azul.extrai_uc_fatura(texto_usina)

                for pagina in paginas:
                    idx_pagina = pagina - 1
                    if idx_pagina < 0 or idx_pagina >= total_pages:
                        continue
                    
                    try:
                        tabelas = pdf.pages[idx_pagina].extract_tables() or []
                        texto = pdf.pages[idx_pagina].extract_text() or ""
                    except Exception as e:
                        tabelas = []
                        texto = ""

                    async_to_sync(channel_layer.group_send)(
                        "pdf_progress",
                        {
                            "type": "page_processed",
                            "uc": usina_uc,
                            "page_number": pagina,
                            "total_pages": total_pages,
                            "status": "Processando",
                        },
                    )

                    resultado = azul.processa_azul_celesc(tabelas, texto, usina_uc)
                    resultados.append({
                        "pagina": pagina,
                        "resultado": resultado
                    })
    except Exception as e:
        print('erro', e)    
        logging.getLogger(__name__).exception("Erro ao processar PDF Azul Celesc")

    return resultados
