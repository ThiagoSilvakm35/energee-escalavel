from faturas.models import RelatorioAzul
from .tasks import processar_pdf_copel, processar_pdf_celesc,processar_pdf_azul_copel,processar_pdf_azul_celesc,espera
from typing import Dict, Any
from relatorios.services import Relatorios_Services
from ninja import Router, File,Form
from ninja.files import UploadedFile
import pdfplumber
from django.views.decorators.csrf import csrf_exempt
from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.shortcuts import render
from usuarios.models import Cliente,Administrador,UnidadeConsumidora,Users
from usuarios.api import user_roles_required
from .copel import Copel
from .celesc import Celesc
from .azul import Azul
from usinas.models import Usinas
from usuarios.schema import JWTAuth
from distribuidoras.models import Distribuidora, Organizacao_Distribuidora,Cliente_Distribuidora
from cryptography.fernet import Fernet
from django.http import JsonResponse
from django.db import transaction, IntegrityError
from django.db.models.functions import ExtractMonth, ExtractYear
import os
from collections import defaultdict
from datetime import datetime
from dotenv import load_dotenv
from .schema import UpdateUsuariosSchema,GetUCSchema,SalvaUsinaSchema,SalvaFaturaSchema,SalvaAzulSchema,SalvaAgrupadaSchema
from .service import notify_status_ativo,notify_status_inativo,notify_user_creation
#from .tasks import processar_pdf, processar_pdf_celesc,processar_pdf_azul_copel,espera
from django.core.files.storage import default_storage
from django.core.files.base import ContentFile
from celery import chain
from faturas.models import Fatura,RelatorioAzul

load_dotenv()

key = os.getenv("ENCRYPTION_KEY")
cipher = Fernet(key)

router = Router()

# Função para criptografar
def encrypt_data(data):
    return cipher.encrypt(data.encode()).decode()

def contar_paginas_pdf(pdf_file: ContentFile) -> int:
    """
    Conta o número total de páginas em um arquivo PDF.

    Args:
        pdf_file (str): Caminho do arquivo PDF.

    Returns:
        int: Número total de páginas no PDF.
    """
    try:
        with pdfplumber.open(pdf_file) as pdf:
            return len(pdf.pages)
    except Exception as e:
        print(f"Erro ao abrir o PDF '{pdf_file}': {e}")
        return 0  # Retorna 0 em caso de erro

def processar_pdf_em_lotes(cliente: int, caminho_s3: str, pdf_file: ContentFile) -> Dict[str, Any]:
    """
    Processa um arquivo PDF em lotes de até 50 páginas e cria tarefas no Celery.

    Args:
        cliente (ind): ID do cliente.
        caminho_s3 (str): Caminho onde o PDF está armazenado no S3.
        pdf_file (str): Caminho do arquivo PDF local.

    Returns:
        Dict[str, Any]: Um dicionário contendo o ID da tarefa Celery.
    """
    try:
        total_paginas: int = contar_paginas_pdf(pdf_file)
    except Exception as e:
        return {"task_id": None}

    if total_paginas == 0:
        return {"task_id": None}

    # Criar lotes de até 50 páginas
    lotes: list[list[int]] = [
        list(range(i + 1, min(i + 51, total_paginas + 1)))
        for i in range(0, total_paginas, 50)
    ]

    # Criar lista de tarefas encadeadas
    tarefas: list = [
        processar_pdf_copel.si(cliente, caminho_s3, lote) for lote in lotes
    ]

    # Adiciona tempo de espera entre os lotes
    if len(tarefas) > 1:
        tarefas_with_delay = []
        for idx, tarefa in enumerate(tarefas):
            tarefas_with_delay.append(tarefa)
            if idx < len(tarefas) - 1:  # Não adiciona espera após o último lote
                tarefas_with_delay.append(espera.s(15))
        tarefas = tarefas_with_delay

    # Encadeia as tarefas para execução sequencial
    workflow = chain(*tarefas)

    retorno = workflow()
    return {"task_id": retorno.id}

def salvar_arquivo_no_s3(caminho_s3: str, pdf_file: ContentFile) -> str:
    """
    Salva um arquivo PDF no Amazon S3, evitando sobrescrita se o arquivo já existir.

    :param caminho_s3: Caminho onde o arquivo será salvo no S3.
    :type caminho_s3: str
    :param pdf_file: Arquivo PDF a ser salvo.
    :type pdf_file: ContentFile
    :return: Caminho do arquivo salvo no S3.
    :rtype: str
    """
    if not default_storage.exists(caminho_s3):
        default_storage.save(caminho_s3, ContentFile(pdf_file.read()))

    return caminho_s3

def verifica_cadastro_azul_copel(uc,referencia,cliente):
    mes = int(referencia[:2])
    ano = int(referencia[2:])
    return RelatorioAzul.objects.annotate(
        mes=ExtractMonth('referencia'),
        ano=ExtractYear('referencia')
        ).filter(uc=uc,mes=mes, ano=ano, cliente_id=cliente).exists()

def cadastrar_unidade_consumidora(cliente_id,lista):
        for uc in lista:
            try:
                with transaction.atomic():
                    user = Users.objects.create(
                        username=uc,
                        first_name=f'Novo_Cadastro_{uc}',
                        tipos='CO'
                    )
                    user.set_password(f'{uc}')
                    user.save()
                    UnidadeConsumidora.objects.create(
                        user=user,
                        distribuidora_id=1,
                        cliente_id=cliente_id,
                    )
                    
                    cliente = Cliente.objects.get(user_id=cliente_id)
                    administrador = Administrador.objects.get(user_id=cliente.administrador_id)
                    user = Users.objects.get(id=administrador.user_id)

            except IntegrityError as e:
                pass
        return True

def process_pdf_pages(pdf_file):
    with pdfplumber.open(pdf_file) as pdf:
        total_pages = len(pdf.pages)
        channel_layer = get_channel_layer()
        for page in pdf.pages:
            text = page.extract_text()
            tables = page.extract_tables()
            words = page.extract_words()
            async_to_sync(channel_layer.group_send)(
                "pdf_progress",
                {"type": "page_processed", "page_number": page.page_number, "total_pages": total_pages, "status": "processando o PDF"}
            )
            yield text, tables, words

def processa_gerador_copel(texts_and_tables, cliente, hash_code):
    for text, tables, words in texts_and_tables:
        uc = Copel.Extrai_UC(text)
        if isinstance(uc, str):
            usina = Usinas.objects.filter(uc=uc)
            if usina.exists():
                usinas = Copel.extrai_valores_usinas_copel(text)
                if usinas is not None:
                    Copel.Salva_Usinas_Agrupada_Copel(usinas, cliente, hash_code)   

def processa_gerador_celesc(texts_and_tables, cliente, hash_code):
    for text, tables, words in texts_and_tables:
        retorno = Celesc.extrai_valores_gerador(text)
        if retorno['uc'] != '-':
            Celesc.Salva_Usinas_Agrupada_Celesc(retorno, cliente, hash_code)

def processa_azul_celesc(texts_and_tables, cliente, hash_code):
    for text, tables, words in texts_and_tables:
        tabela = tables[0][2]
        uc = Azul.Extrai_UC_Azul(text)
        if isinstance(uc, str):
            usina = Usinas.objects.filter(uc=uc)
            if len(tabela) == 9:
                valores = Celesc.Extrai_Valores_Azul(tabela)
            elif len(tabela) == 17:
                valores = Celesc.Extrai_Valores_Gerador_Azul_FP(tabela)
            else:
                valores = Celesc.Extrai_Valores_Azul_FP(tabela)
            
            valores['uc']=uc
            if usina.exists():
                Celesc.Inserir_Relatorio_Azul_Gerador_Celesc_Extracao(cliente,valores,hash_code)
            else:
                Celesc.Inserir_Azul_Celesc_Extracao(cliente, valores, hash_code)

@csrf_exempt
@user_roles_required('AD')
@router.post("/extracao", auth=JWTAuth(), tags=["Extração"])
def extracao(request, cliente: str = Form(...), distribuidora: int = Form(...), documento: str = Form(...), pdf_files: list[UploadedFile] = File(...)):
    
    #-----Copel-------#
    if documento == 'Conta Agrupada' and distribuidora == int(os.getenv('COPEL_ID')):
        retorno = None  # Inicializa a variável para armazenar o último retorno válido

        for pdf_file in pdf_files:
            if pdf_file.name.endswith('.pdf'):
                # Gera o caminho do arquivo no S3
                caminho_s3 = f'temporarios/{cliente}/{pdf_file.name}'

                # Salva o arquivo no S3
                salvar_arquivo_no_s3(caminho_s3, pdf_file)

                # Processa o PDF e armazena o retorno (será sobrescrito a cada iteração)
                retorno = processar_pdf_em_lotes(cliente, caminho_s3, pdf_file)

        return retorno
    
    if documento == 'Relatório Azul' and distribuidora == int(os.getenv('COPEL_ID')):
        retorno = None  # Inicializa a variável para armazenar o último retorno válido
        
        for pdf_file in pdf_files:
            if pdf_file.name.endswith('.pdf'):
                
                # Gera o caminho do arquivo no S3
                caminho_s3 = f'temporarios/{cliente}/{pdf_file.name}'
                
                # Salva o arquivo no S3
                salvar_arquivo_no_s3(caminho_s3, pdf_file)
                
                # Processa o PDF em lotes e armazena o retorno
                retorno = processar_pdf_azul_em_lotes(distribuidora, cliente, caminho_s3, pdf_file)

        return retorno
    
    if documento == 'Conta Agrupada' and distribuidora == int(os.getenv('CELESC_ID')):
        retorno = None  # Inicializa a variável para armazenar o último retorno válido

        for pdf_file in pdf_files:
            if pdf_file.name.endswith('.pdf'):
                # Gera o caminho do arquivo no S3
                caminho_s3 = f'temporarios/{cliente}/{pdf_file.name}'

                # Salva o arquivo no S3
                salvar_arquivo_no_s3(caminho_s3, pdf_file)
                
                # Processa o PDF em lotes e armazena o retorno
                retorno = processar_pdf_celesc_em_lotes(cliente, caminho_s3, pdf_file)
    
    if documento == 'Relatório Azul' and distribuidora == int(os.getenv('CELESC_ID')):
        retorno = None  # Inicializa a variável para armazenar o último retorno válido
        
        for pdf_file in pdf_files:
            if pdf_file.name.endswith('.pdf'):
                
                # Gera o caminho do arquivo no S3
                caminho_s3 = f'temporarios/{cliente}/{pdf_file.name}'
                
                # Salva o arquivo no S3
                salvar_arquivo_no_s3(caminho_s3, pdf_file)
                
                # Processa o PDF em lotes e armazena o retorno
                retorno = processar_pdf_azul_em_lotes(distribuidora, cliente, caminho_s3, pdf_file)

        return retorno
    return {"msg": "Extração finalizada com sucesso"}

# ------------------------ Rotas Crawler ---------------------------------#
@router.get("/get_clientes_copel", auth=JWTAuth(), tags=["Clientes Copel Crawler"])
@user_roles_required('API')
def get_clientes_copel(request):

    # 1. Buscar a distribuidora
    distribuidora = Distribuidora.objects.filter(id=1).first()
    if not distribuidora:
        return {"error": "Distribuidora não encontrada"}

    # 2. Buscar todos os administradores dessa distribuidora
    administradores = Organizacao_Distribuidora.objects.filter(distribuidora=distribuidora)
    if not administradores.exists():
        return {"error": "Nenhum administrador para esta distribuidora"}

    # 3. Buscar todos os clientes (Cliente_Distribuidora) cujos administradores estão na lista acima
    clientes = Cliente_Distribuidora.objects.filter(distribuidora__in=administradores)
    if not clientes.exists():
        return {"error": "Nenhum cliente encontrado"}

    result = {}
    for cliente_rel in clientes:

        ucs_consumidores = set(
            UnidadeConsumidora.objects.filter(cliente=cliente_rel.cliente, distribuidora_id=1)
            .values_list('user__username', flat=True)
        )
        ucs_usinas = set(
            Usinas.objects.filter(cliente__user_id=cliente_rel.cliente.user.id, distribuidora_id=1)
            .values_list('uc', flat=True)
        )

        cli_dict = {
            "id": cliente_rel.cliente.user.id,
            "uc": cliente_rel.cliente.user.username,
            "consumidores": list(ucs_consumidores),
            "usinas": list(ucs_usinas),
            "login": encrypt_data(cliente_rel.login),
            "senha": encrypt_data(cliente_rel.password),
        }

        # Aqui, uso o "uc" como chave só para ilustrar
        result[cli_dict["uc"]] = cli_dict

    return result

@router.post("/update_usuarios", auth=JWTAuth(), tags=["Update Usuarios Crawler"])
@user_roles_required('API')
def update_usuarios(request, payload: UpdateUsuariosSchema):

    cliente = Cliente.objects.filter(user_id=payload.cliente).first()
    administrador = Administrador.objects.filter(user_id=cliente.administrador_id).first()
    user = Users.objects.filter(id=administrador.user_id).first()
    # Conjuntos de UCs dos consumidores e usinas
    ucs_consumidores = set(UnidadeConsumidora.objects.filter(cliente=cliente, distribuidora_id=1).values_list('user__username', flat=True))
    ucs_usinas = set(Usinas.objects.filter(cliente__user_id=cliente.user.id, distribuidora_id=1).values_list('uc', flat=True))
    ucs_total = ucs_consumidores | ucs_usinas

    # Processa UCs ligadas
    if payload.ucs_ligadas:
        ucs_ligadas = set(payload.ucs_ligadas)

        for uc in ucs_ligadas:
            usuario = Users.objects.filter(username=uc).first()
            if usuario and not usuario.is_active:
                notify_status_ativo(user, uc)
                
            usina = Usinas.objects.filter(uc=uc).first()
            if usina and not usina.status:
                notify_status_ativo(user, uc)

        Users.objects.filter(username__in=ucs_ligadas).update(is_active=True)
        Usinas.objects.filter(uc__in=ucs_ligadas).update(status=True)

    # Processa UCs desligadas
    if payload.ucs_desligadas:
        ucs_desligadas = set(payload.ucs_desligadas) | (ucs_total - ucs_ligadas)

        for uc in ucs_desligadas:
            usuario = Users.objects.filter(username=uc).first()
            if usuario and usuario.is_active:
                notify_status_inativo(user, uc)

            usina = Usinas.objects.filter(uc=uc).first()
            if usina and usina.status:
                notify_status_inativo(user, uc)

        Users.objects.filter(username__in=ucs_desligadas).update(is_active=False)
        Usinas.objects.filter(uc__in=ucs_desligadas).update(status=False)

    # Processa UCs não cadastradas
    if payload.ucs_nao_cadastradas:
        ucs_nao_cadastradas = set(payload.ucs_nao_cadastradas) - ucs_consumidores - ucs_usinas

        if ucs_nao_cadastradas:
            cadastrar_unidade_consumidora(cliente.user_id,ucs_nao_cadastradas)

    return JsonResponse({'status': 'Downloads completos!'})

@router.post("/get_ucs_relatorio", auth=JWTAuth(), tags=["UCs Relatorio Crawler"])
@user_roles_required('API')
def get_ucs_relatorio(request,payload: GetUCSchema):

    cliente = Cliente.objects.filter(user_id=payload.cliente).first()

    dados_referencias = defaultdict(lambda: {'consumidores': [], 'usinas': [], 'azul': []})

    consumidores = Fatura.objects.filter(unidade_consumidora__cliente=cliente,distribuidora_id=1,tipo_fatura='consumo')
    usinas = Fatura.objects.filter(usina__cliente=cliente,distribuidora_id=1,tipo_fatura='geracao')
    relatorio_azul = RelatorioAzul.objects.filter(cliente=cliente,distribuidora_id=1)

    for consumidor in consumidores:
        mes_ano = consumidor.referencia.strftime('%m%Y')
        dados_referencias[mes_ano]['consumidores'].append(consumidor.uc)

    for usina in usinas:
        mes_ano = usina.referencia.strftime('%m%Y')
        dados_referencias[mes_ano]['usinas'].append(usina.uc)

    for azul in relatorio_azul:
        mes_ano = azul.referencia.strftime('%m%Y')
        dados_referencias[mes_ano]['azul'].append(azul.uc)

    return dict(dados_referencias)
 
@router.post("/salva_azul", auth=JWTAuth(), tags=["Salva Azul Crawler"])
@user_roles_required('API')
def salva_azul(request, payload: SalvaAzulSchema):
    """
    Processa o Relatório Azul a partir do caminho do arquivo no storage (ex.: S3).
    """

    azul = Azul(cliente_id=payload.cliente, distribuidora_id=1)

    try:
        # Caminho do arquivo recebido no payload
        file_path = payload.caminho

        # Verifica se o arquivo existe
        if not default_storage.exists(file_path):
            return JsonResponse({'error': 'Arquivo não encontrado'}, status=404)

        # Abre e processa o PDF diretamente do caminho
        with default_storage.open(file_path, 'rb') as pdf_file:
            with pdfplumber.open(pdf_file) as pdf:
                
                # Itera por cada página
                for page_number, page in enumerate(pdf.pages, start=1):
                    # Extrai texto da página
                    texto = page.extract_text() or ""

                    # Extrai tabelas da página
                    tabelas = page.extract_tables() or []

                    # Processa a página individualmente
                    azul.processa_azul_copel(tabelas, texto)

        return JsonResponse({'message': 'Relatório salvo com sucesso'})

    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)

@router.post("/salvar_fatura", auth=JWTAuth(), tags=["Salva fatura Crawler"])
@user_roles_required('API')
def salvar_fatura(request, payload: SalvaFaturaSchema):
    """
    Processa a fatura a partir do caminho do arquivo no s3.
    """

    copel = Copel(cliente_id=payload.cliente, distribuidora_id=1)

    try:
        # Caminho do arquivo recebido no payload
        file_path = payload.caminho

        # Verifica se o arquivo existe
        if not default_storage.exists(file_path):
            return JsonResponse({'error': 'Arquivo não encontrado'}, status=404)

        # Abre e processa o PDF diretamente do caminho
        with default_storage.open(file_path, 'rb') as pdf_file:
            with pdfplumber.open(pdf_file) as pdf:
                texto = "\n".join(page.extract_text() for page in pdf.pages if page.extract_text())

        # Processa o texto extraído
        copel.processa_agrupada_copel([texto])

        return JsonResponse({'message': 'Fatura salva com sucesso'})

    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)

def processar_pdf_celesc_em_lotes(cliente: int, caminho_s3: str, pdf_file: ContentFile) -> Dict[str, Any]:
    """
    Processa um arquivo PDF da Celesc em lotes de até 50 páginas e cria tarefas no Celery.

    Args:
        cliente (int): ID do cliente.
        caminho_s3 (str): Caminho onde o PDF está armazenado no S3.
        pdf_file (ContentFile): Arquivo PDF a ser processado.

    Returns:
        Dict[str, Any]: Um dicionário contendo o ID da tarefa Celery.
    """
    try:
        total_paginas: int = contar_paginas_pdf(pdf_file)
    except Exception as e:
        return {"task_id": None}

    if total_paginas == 0:
        return {"task_id": None}

    # Criar lotes de até 50 páginas
    lotes: list[list[int]] = [
        list(range(i + 1, min(i + 51, total_paginas + 1)))
        for i in range(0, total_paginas, 50)
    ]

    # Criar lista de tarefas encadeadas
    tarefas: list = [
        processar_pdf_celesc.si(cliente, caminho_s3, lote) for lote in lotes
    ]

    # Adiciona tempo de espera entre os lotes
    if len(tarefas) > 1:
        tarefas_with_delay = []
        for idx, tarefa in enumerate(tarefas):
            tarefas_with_delay.append(tarefa)
            if idx < len(tarefas) - 1:  # Não adiciona espera após o último lote
                tarefas_with_delay.append(espera.s(15))
        tarefas = tarefas_with_delay

    # Encadeia as tarefas para execução sequencial
    workflow = chain(*tarefas)

    retorno = workflow()
    return {"task_id": retorno.id}

def processar_pdf_azul_em_lotes(distribuidora: int, cliente: int, caminho_s3: str, pdf_file: ContentFile) -> Dict[str, Any]:
    
    """
    Processa um arquivo PDF em lotes de até 50 páginas e cria tarefas no Celery.

    Args:
        cliente (ind): ID do cliente.
        caminho_s3 (str): Caminho onde o PDF está armazenado no S3.
        pdf_file (str): Caminho do arquivo PDF local.

    Returns:
        Dict[str, Any]: Um dicionário contendo o ID da tarefa Celery.
    """
    
    try:
        total_paginas: int = contar_paginas_pdf(pdf_file)
    except Exception as e:
        return {"task_id": None}

    if total_paginas == 0:
        return {"task_id": None}

    # Criar lotes de até 50 páginas
    lotes: list[list[int]] = [
        list(range(i + 1, min(i + 51, total_paginas + 1)))
        for i in range(0, total_paginas, 50)
    ]
    
    if distribuidora == int(os.getenv('COPEL_ID')):
        # Criar lista de tarefas encadeadas
        tarefas: list = [
            processar_pdf_azul_copel.si(cliente, caminho_s3, lote) for lote in lotes
        ]
    elif distribuidora == int(os.getenv('CELESC_ID')):
        # Criar lista de tarefas encadeadas
        tarefas: list = [
            processar_pdf_azul_celesc.si(cliente, caminho_s3, lote) for lote in lotes
        ]

    # Adiciona tempo de espera entre os lotes
    if len(tarefas) > 1:
        tarefas_with_delay = []
        for idx, tarefa in enumerate(tarefas):
            tarefas_with_delay.append(tarefa)
            if idx < len(tarefas) - 1:  # Não adiciona espera após o último lote
                tarefas_with_delay.append(espera.s(15))
        tarefas = tarefas_with_delay

    # Encadeia as tarefas para execução sequencial
    workflow = chain(*tarefas)

    retorno = workflow()
    return {"task_id": retorno.id}
    
