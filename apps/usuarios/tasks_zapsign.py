#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Tasks do Celery para integração com Zapsign
"""

import requests
import json
import base64
import os
from datetime import datetime
from typing import Optional, List, Dict, Any
from celery import shared_task
import logging
from django.core.exceptions import ObjectDoesNotExist
from django.conf import settings

# Configurações do Zapsign
BASE_URL = getattr(settings, 'ZAPSIGN_API_URL', "https://api.zapsign.com.br/api/v1")
TOKEN = getattr(settings, 'ZAPSIGN_API_TOKEN', "41d7076e-d93e-4289-987c-05d5dabc5b812e837fce-0773-4c3a-b5ca-546d641254a9")

# Headers para autenticação
headers = {
    "Authorization": f"Bearer {TOKEN}",
    "Content-Type": "application/json"
}

logger = logging.getLogger(__name__)

def download_termo_adesao_from_drive(file_path: str) -> bool:
    """
    Baixa o arquivo 'termo de adesao.docx' do Google Drive se não existir localmente.
    
    Args:
        file_path (str): Caminho onde o arquivo deve ser salvo
        
    Returns:
        bool: True se o arquivo foi baixado com sucesso ou já existe, False caso contrário
    """
    # Se o arquivo já existe, não precisa baixar
    if os.path.exists(file_path):
        logger.info(f"Arquivo já existe: {file_path}")
        return True
    
    # URL do Google Drive (convertida para download direto)
    # URL original: https://docs.google.com/document/d/1gPITMpCcgq39gf6cSjYCwLGOrL7Kfhpg/edit?rtpof=true
    # URL para download: https://docs.google.com/document/d/FILE_ID/export?format=docx
    file_id = "1gPITMpCcgq39gf6cSjYCwLGOrL7Kfhpg"
    download_url = f"https://docs.google.com/document/d/{file_id}/export?format=docx"
    
    try:
        logger.info(f"Baixando arquivo do Google Drive: {download_url}")
        
        # Fazer o download do arquivo
        response = requests.get(download_url, timeout=30)
        response.raise_for_status()
        
        # Verificar se o conteúdo é realmente um arquivo DOCX
        if response.headers.get('content-type', '').startswith('application/'):
            # Criar o diretório se não existir
            os.makedirs(os.path.dirname(file_path), exist_ok=True)
            
            # Salvar o arquivo
            with open(file_path, 'wb') as f:
                f.write(response.content)
            
            logger.info(f"Arquivo baixado com sucesso: {file_path}")
            return True
        else:
            logger.error(f"Arquivo baixado não é um DOCX válido. Content-Type: {response.headers.get('content-type')}")
            return False
            
    except requests.RequestException as e:
        logger.error(f"Erro ao baixar arquivo do Google Drive: {str(e)}")
        return False
    except Exception as e:
        logger.error(f"Erro inesperado ao baixar arquivo: {str(e)}")
        return False

def convert_docx_to_base64(file_path: str) -> str:
    """Converte um arquivo DOCX para base64"""
    try:
        with open(file_path, 'rb') as file:
            encoded_string = base64.b64encode(file.read()).decode('utf-8')
        logger.info(f"Arquivo convertido para base64: {file_path}")
        return encoded_string
    except FileNotFoundError:
        logger.error(f"Arquivo não encontrado: {file_path}")
        return None
    except Exception as e:
        logger.error(f"Erro ao converter arquivo para base64: {str(e)}")
        return None

def create_template_from_file(
    file_path: str,
    template_name: str,
    lang: str = "pt-br",
    observers: List[str] = None,
    auth_mode: str = "assinaturaTela-tokenEmail",
    qualification: str = "Aderente",
    require_selfie: bool = False,
    require_document_photo: bool = False,
    custom_intro: str = ""
) -> Dict:
    """Cria um template a partir de um arquivo DOCX local"""
    
    # Verifica se o arquivo existe
    if not os.path.exists(file_path):
        logger.error(f"Arquivo não encontrado: {file_path}")
        return None
    
    # Converte para base64
    base64_content = convert_docx_to_base64(file_path)
    
    if not base64_content:
        return None
    
    # Monta os dados da requisição
    data = {
        "name": template_name,
        "base64_docx": base64_content,
        "lang": lang,
        "observers": observers or [],
        "first_signer": {
            "blank_email": False,
            "blank_phone": True,
            "auth_mode": auth_mode,
            "require_selfie_photo": require_selfie,
            "require_document_photo": require_document_photo,
            "qualification": qualification
        }
    }
    
    # Adiciona introdução personalizada se fornecida
    if custom_intro:
        data["custom_intro"] = custom_intro
    
    url = f"{BASE_URL}/templates/create/"
    
    try:
        logger.info(f"Criando template no Zapsign: {template_name}")
        response = requests.post(url, headers=headers, json=data)
        
        if response.status_code in [200, 201]:
            result = response.json()
            logger.info(f"Template criado com sucesso: {result.get('token')}")
            return result
        else:
            logger.error(f"Erro ao criar template: {response.status_code} - {response.text}")
            return None
            
    except Exception as e:
        logger.error(f"Erro de conexão ao criar template: {e}")
        return None

def configure_form_fields(template_token: str, custom_intro: str = ""):
    """Configura todos os campos do formulário com labels e textos de ajuda descritivos"""
    
    # Endpoint para atualizar formulário
    url = f"{BASE_URL}/templates/update-form/"
    
    # Configuração dos campos com labels e textos de ajuda mais descritivos
    inputs = [
        {
            "variable": "{{DIST}}",
            "input_type": "input",
            "label": "DISTRIBUIDORA",
            "help_text": "Coloque o nome da Distribuidora. Exemplo: COPEL",
            "required": True,
            "order": 1
        },
        {
            "variable": "{{NOME}}",
            "input_type": "signer_fullname",
            "label": "NOME COMPLETO",
            "help_text": "Digite o nome completo do Titular da Fatura de Energia",
            "required": True,
            "order": 2
        },
        {
            "variable": "{{CPF_CNPJ)}}",
            "input_type": "input",
            "label": "CPF ou CNPJ do titular da fatura",
            "help_text": "Insira o número do CPF ou do CNPJ",
            "required": True,
            "order": 3
        },
        {
            "variable": "{{END}}",
            "input_type": "input",
            "label": "ENDEREÇO",
            "help_text": "Insira o endereço da fatura de energia (igual da fatura)",
            "required": True,
            "order": 4
        },
        {
            "variable": "{{TEL}}",
            "input_type": "input",
            "label": "TELEFONE",
            "help_text": "Digite seu telefone com DDD. Exemplo: (11) 99999-9999",
            "required": True,
            "order": 5
        },
        {
            "variable": "{{EMAIL}}",
            "input_type": "email",
            "label": "E-MAIL",
            "help_text": "Digite seu e-mail para contato",
            "required": True,
            "order": 6
        },
        {
            "variable": "{{UC1}}",
            "input_type": "input",
            "label": "UC1 - Unidade Beneficiaria",
            "help_text": "Insira o número da Unidade Consumidora que irá receber a energia",
            "required": True,
            "order": 7
        },
        {
            "variable": "{{UC2}}",
            "input_type": "input",
            "label": "UC2 - Unidade Beneficiaria (caso tenha)",
            "help_text": "Caso tenha, insira o número de outra UC",
            "required": False,
            "order": 8
        },
        {
            "variable": "{{UC3}}",
            "input_type": "input",
            "label": "UC3 - Unidade Beneficiaria (caso tenha)",
            "help_text": "Caso tenha, insira o número de outra UC",
            "required": False,
            "order": 9
        },
        {
            "variable": "{{UC4}}",
            "input_type": "input",
            "label": "UC4 - Unidade Beneficiaria (caso tenha)",
            "help_text": "Caso tenha, insira o número de outra UC",
            "required": False,
            "order": 10
        },
        {
            "variable": "{{UC5}}",
            "input_type": "input",
            "label": "UC5 - Unidade Beneficiaria (caso tenha)",
            "help_text": "Caso tenha, insira o número de outra UC",
            "required": False,
            "order": 11
        },
        {
            "variable": "{{UC6}}",
            "input_type": "input",
            "label": "UC6 - Unidade Beneficiaria (caso tenha)",
            "help_text": "Caso tenha, insira o número de outra UC",
            "required": False,
            "order": 12
        },
        {
            "variable": "{{UC7}}",
            "input_type": "input",
            "label": "UC7 - Unidade Beneficiaria (caso tenha)",
            "help_text": "Caso tenha, insira o número de outra UC",
            "required": False,
            "order": 13
        },
        {
            "variable": "{{UC8}}",
            "input_type": "input",
            "label": "UC8 - Unidade Beneficiaria (caso tenha)",
            "help_text": "Caso tenha, insira o número de outra UC",
            "required": False,
            "order": 14
        },
        {
            "variable": "{{UC9}}",
            "input_type": "input",
            "label": "UC9 - Unidade Beneficiaria (caso tenha)",
            "help_text": "Caso tenha, insira o número de outra UC",
            "required": False,
            "order": 15
        },
        {
            "variable": "{{UC10}}",
            "input_type": "input",
            "label": "UC10 - Unidade Beneficiaria (caso tenha)",
            "help_text": "Caso tenha, insira o número de outra UC",
            "required": False,
            "order": 16
        },
        {
            "variable": "{{ANEXO_DOCUMENTO}}",
            "input_type": "file",
            "label": "ANEXAR Documento Pessoal - RG ou CNH",
            "help_text": "Arraste e solte ou busque pelo arquivo do seu documento pessoal (RG ou CNH)",
            "required": True,
            "order": 17
        },
        {
            "variable": "{{ANEXO_FATURA}}",
            "input_type": "file",
            "label": "ANEXAR Fatura de Energia da Concessionária",
            "help_text": "Arraste e solte ou busque pelo arquivo da sua fatura de energia",
            "required": True,
            "order": 18
        }
    ]
    
    data = {
        "template_id": template_token,
        "custom_intro": custom_intro,
        "inputs": inputs
    }
    
    try:
        logger.info(f"Configurando formulário para template: {template_token}")
        response = requests.post(url, headers=headers, json=data)
        
        if response.status_code == 200:
            result = response.json()
            logger.info(f"Formulário configurado com sucesso para template: {template_token}")
            return result
        else:
            logger.error(f"Erro ao configurar formulário: {response.status_code} - {response.text}")
            return None
            
    except Exception as e:
        logger.error(f"Erro de conexão ao configurar formulário: {e}")
    return None

def gerar_nome_template_personalizado(parceiro):
    """
    Gera nome personalizado para o template do Zapsign.
    
    Formato atual: "Termo de Adesão - user_id"
    
    Exemplo:
    - Para parceiro com user.id = 1234 -> "Termo de Adesão - 1234"
    
    Args:
        parceiro: Instância do modelo Parceiro
        
    Returns:
        str: Nome personalizado do template
    """
    # Construir nome final
    nome_template = f"Termo de Adesão - {parceiro.user.id}"
    logger.info(f"Nome do template gerado: {nome_template}")
    return nome_template

def configurar_webhook_template(template_token: str, webhook_url: str) -> bool:
    """
    Configura webhook para um template específico.
    
    Args:
        template_token: Token do template
        webhook_url: URL do webhook para receber eventos
    
    Returns:
        bool: True se configurado com sucesso, False caso contrário
    """
    url = f"{BASE_URL}/templates/webhook/"
    
    data = {
        "template_id": template_token,
        "webhook_url": webhook_url,
        "events": [
            "document_created",
            "document_viewed", 
            "document_signed",
            "document_updated"
        ]
    }
    
    try:
        logger.info(f"Configurando webhook para template {template_token}: {webhook_url}")
        response = requests.post(url, headers=headers, json=data)
        
        if response.status_code in [200, 201]:
            logger.info(f"Webhook configurado com sucesso para template {template_token}")
            return True
        else:
            logger.error(f"Erro ao configurar webhook: {response.status_code} - {response.text}")
            return False
            
    except Exception as e:
        logger.error(f"Erro de conexão ao configurar webhook: {e}")
        return False


def create_form_link(template_token: str, redirect_url: str = ""):
    """Cria um link de formulário onde o usuário preenche os dados antes da assinatura"""
    
    # No Zapsign, o link do formulário é construído diretamente
    form_url = f"https://app.zapsign.com.br/verificar/doc/{template_token}"
    
    if redirect_url:
        form_url += f"?redirect_link={redirect_url}"
    
    return form_url

@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def criar_template_termo_adesao_parceiro(self, parceiro_id):
    """
    Task para criar template no Zapsign quando um parceiro é criado.
    
    Args:
        parceiro_id (int): ID do parceiro criado
    """
    try:
        from .models import Parceiro
        
        # Get the partner
        try:
            parceiro = Parceiro.objects.get(pk=parceiro_id)
        except ObjectDoesNotExist:
            logger.error(f"Parceiro com ID {parceiro_id} não encontrado")
            return {"success": False, "error": f"Parceiro com ID {parceiro_id} não encontrado"}
        
        logger.info(f"Iniciando criação de template para parceiro: {parceiro.user.first_name} (ID: {parceiro_id})")
        
        # Update status to pending
        parceiro.zapsign_status = 'pending'
        parceiro.zapsign_error_message = None
        parceiro.save(update_fields=['zapsign_status', 'zapsign_error_message'])
        
        # Path to the DOCX file
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
        file_path = os.path.join(base_dir, 'termo de adesao.docx')
        
        # Tentar baixar o arquivo do Google Drive se não existir
        if not download_termo_adesao_from_drive(file_path):
            error_msg = f"Erro ao baixar ou localizar arquivo 'termo de adesao.docx' em: {file_path}"
            logger.error(error_msg)
            
            parceiro.zapsign_status = 'error'
            parceiro.zapsign_error_message = error_msg
            parceiro.save(update_fields=['zapsign_status', 'zapsign_error_message'])
            
            return {"success": False, "error": error_msg}
        
        # Step 1: Convert DOCX to base64
        base64_file = convert_docx_to_base64(file_path)
        if not base64_file:
            error_msg = "Erro na conversão do arquivo para base64"
            logger.error(error_msg)
            
            parceiro.zapsign_status = 'error'
            parceiro.zapsign_error_message = error_msg
            parceiro.save(update_fields=['zapsign_status', 'zapsign_error_message'])
            
            return {"success": False, "error": error_msg}
        
        # Step 2: Create template
        template_name = gerar_nome_template_personalizado(parceiro)
        template_result = create_template_from_file(
            file_path=file_path,
            template_name=template_name,
            lang="pt-br",
            observers=[parceiro.user.email, "thiago.silva@uepa.br"],
            auth_mode="assinaturaTela-tokenEmail",
            qualification="Aderente"
        )
        
        if not template_result:
            error_msg = "Erro ao criar template no Zapsign"
            logger.error(error_msg)
            
            parceiro.zapsign_status = 'error'
            parceiro.zapsign_error_message = error_msg
            parceiro.save(update_fields=['zapsign_status', 'zapsign_error_message'])
            
            return {"success": False, "error": error_msg}
        
        template_id = template_result.get('token')
        if not template_id:
            error_msg = "ID do template não encontrado na resposta"
            logger.error(error_msg)
            
            parceiro.zapsign_status = 'error'
            parceiro.zapsign_error_message = error_msg
            parceiro.save(update_fields=['zapsign_status', 'zapsign_error_message'])
            
            return {"success": False, "error": error_msg}
        
        # Step 3: Configure webhook URL
        webhook_url = getattr(settings, 'ZAPSIGN_WEBHOOK_URL', 'https://your-domain.com/api/usuarios/webhook/zapsign/')
        webhook_config_result = configurar_webhook_template(template_id, webhook_url)
        
        if not webhook_config_result:
            logger.warning(f"Webhook não configurado para template {template_id} - continuando sem webhook")
        
        # Step 4: Configure form fields
        form_config_result = configure_form_fields(template_id, f""" Termo de Adesão à Associação de Geração e Compartilhamento de Energia

Por favor, preencha todos os campos do formulário com atenção e siga as etapas indicadas até a finalização do processo.

Esse procedimento é essencial para garantir a correta formalização do Termo de Adesão, por meio do qual a energia gerada por uma usina de fonte renovável será direcionada à sua unidade consumidora, por meio da Associação de Geração Compartilhada, conforme previsto na Resolução Normativa ANEEL nº 482/2012 e suas atualizações.

Ao aderir, sua unidade poderá receber créditos de energia que resultam em desconto de até 15% na fatura, sem qualquer alteração na distribuidora ou na qualidade do fornecimento.
""")
        
        if not form_config_result:
            error_msg = "Erro ao configurar campos do formulário"
            logger.error(error_msg)
            
            parceiro.zapsign_status = 'error'
            parceiro.zapsign_error_message = error_msg
            parceiro.save(update_fields=['zapsign_status', 'zapsign_error_message'])
            
            return {"success": False, "error": error_msg}
        
        # Step 5: Create form link
        form_url = create_form_link(template_id, parceiro.user.first_name)
        if not form_url:
            error_msg = "Erro ao criar link do formulário"
            logger.error(error_msg)
            
            parceiro.zapsign_status = 'error'
            parceiro.zapsign_error_message = error_msg
            parceiro.save(update_fields=['zapsign_status', 'zapsign_error_message'])
            
            return {"success": False, "error": error_msg}
        
        # Step 6: Update partner with success information
        parceiro.id_contrato = template_id
        parceiro.link_parceiro = form_url
        parceiro.zapsign_status = 'created'
        parceiro.zapsign_error_message = None
        parceiro.save(update_fields=['id_contrato', 'link_parceiro', 'zapsign_status', 'zapsign_error_message'])
        
        success_msg = f"Template criado com sucesso para parceiro {parceiro.user.first_name}. Template ID: {template_id}, Form URL: {form_url}"
        logger.info(success_msg)
        
        return {
            "success": True,
            "template_id": template_id,
            "form_url": form_url,
            "parceiro_id": parceiro_id,
            "parceiro_nome": parceiro.user.first_name,
            "message": success_msg
        }
        
    except Exception as e:
        error_msg = f"Erro inesperado ao criar template: {str(e)}"
        logger.error(error_msg, exc_info=True)
        
        try:
            from .models import Parceiro
            parceiro = Parceiro.objects.get(pk=parceiro_id)
            parceiro.zapsign_status = 'error'
            parceiro.zapsign_error_message = error_msg
            parceiro.save(update_fields=['zapsign_status', 'zapsign_error_message'])
        except:
            pass
        
        # Retry the task
        if self.request.retries < self.max_retries:
            logger.info(f"Tentando novamente... (tentativa {self.request.retries + 1}/{self.max_retries})")
            raise self.retry(countdown=60 * (self.request.retries + 1))
        
        return {"success": False, "error": error_msg}

@shared_task
def sincronizar_documento_zapsign(document_id):
    """
    Task para sincronizar um documento específico do Zapsign.
    
    Args:
        document_id (str): ID do documento no Zapsign
    """
    headers = {
        'Authorization': f'Bearer {TOKEN}',
        'Content-Type': 'application/json'
    }
    
    try:
        response = requests.get(f"{BASE_URL}/documents/{document_id}", headers=headers)
        response.raise_for_status()
        
        document_data = response.json()
        logger.info(f"Documento {document_id} sincronizado: {document_data}")
        
        # Here you can add logic to update your database with the document status
        # For example, updating DocumentoParceiro model
        
        return {"success": True, "document_data": document_data}
        
    except requests.RequestException as e:
        error_msg = f"Erro ao sincronizar documento {document_id}: {str(e)}"
        logger.error(error_msg)
        if hasattr(e, 'response') and e.response is not None:
            logger.error(f"Response: {e.response.text}")
        return {"success": False, "error": error_msg}

@shared_task
def sincronizar_documentos_recentes():
    """
    Task para sincronizar documentos recentes do Zapsign.
    Útil para manter a base de dados atualizada.
    """
    headers = {
        'Authorization': f'Bearer {TOKEN}',
        'Content-Type': 'application/json'
    }
    
    try:
        # Get documents from the last 7 days
        response = requests.get(f"{BASE_URL}/documents?days=7", headers=headers)
        response.raise_for_status()
        
        documents_data = response.json()
        logger.info(f"Sincronizados {len(documents_data.get('documents', []))} documentos recentes")
        
        # Process each document
        for document in documents_data.get('documents', []):
            document_id = document.get('id')
            if document_id:
                sincronizar_documento_zapsign.delay(document_id)
        
        return {"success": True, "total_documents": len(documents_data.get('documents', []))}
        
    except requests.RequestException as e:
        error_msg = f"Erro ao sincronizar documentos recentes: {str(e)}"
        logger.error(error_msg)
        if hasattr(e, 'response') and e.response is not None:
            logger.error(f"Response: {e.response.text}")
        return {"success": False, "error": error_msg}

def configurar_webhook_global_zapsign(webhook_url: str) -> Dict[str, Any]:
    """
    Configura webhook global para toda a conta ZapSign.
    
    Este webhook será disparado para TODOS os documentos da conta.
    Só precisa ser configurado uma vez.
    
    Args:
        webhook_url: URL do webhook para receber eventos
    
    Returns:
        Dict: Resultado da configuração
    """
    url = f"{BASE_URL}/user/company/webhook/"
    
    data = {
        "url": webhook_url,
        "type": "",  # "" significa todos os eventos
        "headers": [
            {
                "name": "X-ZapSign-Source",
                "value": "Energee-Sistema"
            }
        ]
    }
    
    try:
        logger.info(f"Configurando webhook global ZapSign: {webhook_url}")
        response = requests.post(url, headers=headers, json=data)
        
        if response.status_code in [200, 201]:
            result = response.json()
            webhook_id = result.get('id')
            logger.info(f"Webhook global configurado com sucesso. ID: {webhook_id}")
            
            return {
                'success': True,
                'webhook_id': webhook_id,
                'webhook_url': webhook_url,
                'message': 'Webhook global configurado com sucesso'
            }
        else:
            error_msg = f"Erro ao configurar webhook: {response.status_code} - {response.text}"
            logger.error(error_msg)
            return {
                'success': False,
                'error': error_msg,
                'status_code': response.status_code
            }
            
    except Exception as e:
        error_msg = f"Erro de conexão ao configurar webhook: {e}"
        logger.error(error_msg, exc_info=True)
        return {
            'success': False,
            'error': error_msg
        }


def listar_webhooks_configurados() -> Dict[str, Any]:
    """
    Lista todos os webhooks configurados na conta ZapSign.
    
    Returns:
        Dict: Lista de webhooks configurados
    """
    url = f"{BASE_URL}/user/company/webhook/"
    
    try:
        logger.info("Listando webhooks configurados no ZapSign")
        response = requests.get(url, headers=headers)
        
        if response.status_code == 200:
            webhooks = response.json()
            logger.info(f"Encontrados {len(webhooks)} webhooks configurados")
            
            return {
                'success': True,
                'webhooks': webhooks,
                'total': len(webhooks)
            }
        else:
            error_msg = f"Erro ao listar webhooks: {response.status_code} - {response.text}"
            logger.error(error_msg)
            return {
                'success': False,
                'error': error_msg
            }
            
    except Exception as e:
        error_msg = f"Erro ao listar webhooks: {e}"
        logger.error(error_msg, exc_info=True)
        return {
            'success': False,
            'error': error_msg
        }


@shared_task
def configurar_webhook_sistema() -> Dict[str, Any]:
    """
    Task para configurar webhook do sistema automaticamente.
    
    Esta task deve ser executada uma única vez para configurar
    o webhook global da conta ZapSign.
    
    Returns:
        Dict: Resultado da configuração
    """
    try:
        # URL do webhook do sistema
        webhook_url = getattr(settings, 'ZAPSIGN_WEBHOOK_URL', 'https://your-domain.com/api/usuarios/webhook/zapsign/')
        
        # Verificar se já existe webhook configurado
        webhooks_existentes = listar_webhooks_configurados()
        
        if webhooks_existentes['success']:
            # Verificar se já existe webhook com nossa URL
            for webhook in webhooks_existentes['webhooks']:
                if webhook.get('url') == webhook_url:
                    logger.info(f"Webhook já configurado com ID: {webhook.get('id')}")
                    return {
                        'success': True,
                        'message': 'Webhook já está configurado',
                        'webhook_id': webhook.get('id'),
                        'webhook_url': webhook_url,
                        'action': 'already_configured'
                    }
        
        # Configurar novo webhook
        resultado = configurar_webhook_global_zapsign(webhook_url)
        
        if resultado['success']:
            logger.info(f"Webhook do sistema configurado: {resultado}")
            return {
                **resultado,
                'action': 'newly_configured'
            }
        else:
            logger.error(f"Falha ao configurar webhook: {resultado}")
            return resultado
        
    except Exception as e:
        error_msg = f"Erro ao configurar webhook do sistema: {str(e)}"
        logger.error(error_msg, exc_info=True)
        return {
            'success': False,
            'error': error_msg
        } 