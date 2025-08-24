"""
Tasks do Celery para gerenciamento de documentos dos parceiros.

Este módulo contém tasks para:
- Sincronização de documentos do ZapSign
- Processamento de eventos de documentos
- Relatórios e estatísticas de documentos
"""

from celery import shared_task
from django.utils import timezone
from datetime import datetime, timedelta
import logging
import requests
from typing import Dict, Any, Optional

from .models import DocumentoParceiro, Parceiro, HistoricoDocumentoParceiro

logger = logging.getLogger(__name__)


def extrair_dados_zapsign(webhook_data):
    """
    Extrai campos relevantes do payload do ZapSign para o processamento interno.
    """
    document_id = webhook_data.get('token') or webhook_data.get('document_id')
    
    # Tentar extrair template_id de diferentes formatos
    template_id = (
        webhook_data.get('template_id') or  # Formato direto
        webhook_data.get('template', {}).get('token') or  # Formato aninhado
        webhook_data.get('template', {}).get('id')  # Formato alternativo
    )
    
    document_url = (
        webhook_data.get('document_url') or  # Formato direto
        webhook_data.get('original_file') or 
        webhook_data.get('signed_file')
    )
    
    titulo = webhook_data.get('titulo') or webhook_data.get('name')
    
    # Extrair dados do cliente de diferentes formatos
    answers = {a['variable']: a['value'] for a in webhook_data.get('answers', [])}
    client_name = (
        webhook_data.get('client_name') or  # Formato direto
        answers.get('NOME', 'Cliente')  # Formato ZapSign
    )
    client_email = (
        webhook_data.get('client_email') or  # Formato direto
        answers.get('EMAIL')  # Formato ZapSign
    )
    client_phone = (
        webhook_data.get('client_phone') or  # Formato direto
        answers.get('TEL')  # Formato ZapSign
    )
    
    return {
        'document_id': document_id,
        'template_id': template_id,
        'client_name': client_name,
        'client_email': client_email,
        'client_phone': client_phone,
        'document_url': document_url,
        'titulo': titulo,
    }


@shared_task(bind=True, max_retries=3, default_retry_delay=30)
def processar_webhook_zapsign(self, webhook_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Task para processar webhooks do ZapSign de forma assíncrona.
    
    Args:
        webhook_data: Dados recebidos do webhook
    
    Returns:
        Dict: Resultado do processamento
    """
    try:
        # Extrair dados do payload
        dados = extrair_dados_zapsign(webhook_data)
        document_id = dados['document_id']
        template_id = dados['template_id']
        event_type = webhook_data.get('event_type', 'document_created')
        
        logger.info(f"Processando webhook ZapSign: {event_type} para documento {document_id}")
        
        # Buscar parceiro pelo template_id
        try:
            if not template_id:
                logger.error("Template ID não fornecido no webhook")
                return {
                    'success': False,
                    'error': 'Template ID não fornecido no webhook'
                }
            
            parceiro = Parceiro.objects.get(id_contrato=template_id)
        except Parceiro.DoesNotExist:
            logger.error(f"Parceiro não encontrado para template_id: {template_id}")
            return {
                'success': False,
                'error': f'Parceiro não encontrado para template_id: {template_id}'
            }
        except Parceiro.MultipleObjectsReturned:
            logger.error(f"Múltiplos parceiros encontrados para template_id: {template_id}")
            # Pegar o primeiro parceiro ativo como fallback
            parceiro = Parceiro.objects.filter(
                id_contrato=template_id,
                user__is_active=True
            ).first()
            if not parceiro:
                return {
                    'success': False,
                    'error': f'Múltiplos parceiros encontrados para template_id: {template_id}'
                }
        
        # Processar baseado no tipo de evento
        if event_type in ['document_created', 'doc_created']:
            resultado = _processar_documento_criado(webhook_data, parceiro, dados)
        elif event_type in ['document_viewed', 'document_signed', 'document_updated', 'doc_viewed', 'doc_signed']:
            resultado = _processar_documento_atualizado(webhook_data, parceiro, dados)
        else:
            logger.warning(f"Tipo de evento não reconhecido: {event_type}")
            return {'success': True, 'message': f'Evento {event_type} ignorado'}
        
        logger.info(f"Webhook processado com sucesso: {resultado}")
        return resultado
        
    except Exception as e:
        error_msg = f"Erro ao processar webhook ZapSign: {str(e)}"
        logger.error(error_msg, exc_info=True)
        
        # Retry automático
        if self.request.retries < self.max_retries:
            logger.info(f"Tentando novamente... (tentativa {self.request.retries + 1}/{self.max_retries})")
            raise self.retry(countdown=30 * (self.request.retries + 1))
        
        return {'success': False, 'error': error_msg}


def _processar_documento_criado(webhook_data: Dict[str, Any], parceiro: Parceiro, dados: dict = None) -> Dict[str, Any]:
    """
    Processa evento de criação de documento.
    
    Args:
        webhook_data: Dados do webhook
        parceiro: Instância do parceiro
        dados: Dados extraídos do payload do ZapSign
    
    Returns:
        Dict: Resultado do processamento
    """
    if dados is None:
        # fallback para compatibilidade
        client_name = webhook_data.get('client_name', 'Cliente')
        client_email = webhook_data.get('client_email')
        client_phone = webhook_data.get('client_phone')
        document_url = webhook_data.get('document_url')
        document_id = webhook_data.get('document_id')
        titulo = webhook_data.get('titulo', f"Termo de Adesão - {client_name}")
    else:
        client_name = dados['client_name']
        client_email = dados['client_email']
        client_phone = dados['client_phone']
        document_url = dados['document_url']
        document_id = dados['document_id']
        titulo = dados.get('titulo') or f"Termo de Adesão - {client_name}"

    # Verificar se documento já existe
    documento_existente = DocumentoParceiro.objects.filter(
        parceiro=parceiro,
        link_externo=document_url
    ).first()
    if not documento_existente and document_id:
        documento_existente = DocumentoParceiro.objects.filter(
            parceiro=parceiro,
            zapsign_token=document_id
        ).first()

    if documento_existente:
        logger.info(f"Documento já existe: {documento_existente.uuid}")
        return {
            'success': True,
            'message': 'Documento já existe',
            'documento_uuid': str(documento_existente.uuid),
            'action': 'updated'
        }
    
    # Criar novo documento
    documento = DocumentoParceiro.objects.create(
        parceiro=parceiro,
        tipo_documento='termo',
        titulo=titulo,
        nome_cliente=client_name,
        email_cliente=client_email,
        telefone_cliente=client_phone,
        link_externo=document_url,
        zapsign_token=document_id,
        observacoes=f"Documento criado via ZapSign (ID: {document_id})"
    )
    
    logger.info(f"Novo documento criado: {documento.uuid} para parceiro {parceiro.user.first_name}")
    
    return {
        'success': True,
        'message': 'Documento criado com sucesso',
        'documento_uuid': str(documento.uuid),
        'parceiro_nome': parceiro.user.first_name,
        'action': 'created'
    }


def _processar_documento_atualizado(webhook_data: Dict[str, Any], parceiro: Parceiro, dados: dict = None) -> Dict[str, Any]:
    """
    Processa evento de atualização de documento.
    
    Args:
        webhook_data: Dados do webhook
        parceiro: Instância do parceiro
        dados: Dados extraídos do payload do ZapSign
    
    Returns:
        Dict: Resultado do processamento
    """
    if dados is None:
        document_url = webhook_data.get('document_url')
        event_type = webhook_data.get('event_type')
        status = webhook_data.get('status')
    else:
        document_url = dados['document_url']
        event_type = webhook_data.get('event_type')
        status = webhook_data.get('status')

    # Buscar documento - priorizar busca por token do ZapSign
    document_token = webhook_data.get('token')
    documento = None
    
    # Primeira tentativa: buscar por zapsign_token (mais confiável)
    if document_token:
        documento = DocumentoParceiro.objects.filter(
            parceiro=parceiro,
            zapsign_token=document_token
        ).first()
        logger.info(f"DEBUG - Buscando documento por token: {document_token} - {'ENCONTRADO' if documento else 'NÃO ENCONTRADO'}")
    
    # Segunda tentativa: buscar por link_externo (original_file)
    if not documento and webhook_data.get('original_file'):
        documento = DocumentoParceiro.objects.filter(
            parceiro=parceiro,
            link_externo=webhook_data.get('original_file')
        ).first()
        logger.info(f"DEBUG - Buscando documento por original_file: {webhook_data.get('original_file')} - {'ENCONTRADO' if documento else 'NÃO ENCONTRADO'}")
    
    # Terceira tentativa: buscar por link_externo usando signed_file
    if not documento and webhook_data.get('signed_file'):
        documento = DocumentoParceiro.objects.filter(
            parceiro=parceiro,
            link_externo=webhook_data.get('signed_file')
        ).first()
        logger.info(f"DEBUG - Buscando documento por signed_file: {webhook_data.get('signed_file')} - {'ENCONTRADO' if documento else 'NÃO ENCONTRADO'}")
    
    # Quarta tentativa: buscar por document_url dos dados extraídos
    if not documento and document_url:
        documento = DocumentoParceiro.objects.filter(
            parceiro=parceiro,
            link_externo=document_url
        ).first()
        logger.info(f"DEBUG - Buscando documento por document_url: {document_url} - {'ENCONTRADO' if documento else 'NÃO ENCONTRADO'}")
    
    if not documento:
        logger.warning(f"Documento não encontrado para parceiro {parceiro.user.first_name} (ID: {parceiro.user.pk}) - Token: {document_token}")
        return {
            'success': True,
            'message': 'Documento não encontrado - ignorando',
            'action': 'ignored'
        }
    
    # Processar evento específico
    eventos_processados = []
    
    # Log detalhado para debug
    logger.info(f"DEBUG - event_type: '{event_type}', status: '{status}', webhook_data keys: {list(webhook_data.keys())}")
    
    # Verificar visualização por evento ou times_viewed
    documento_foi_visualizado = False
    
    if event_type in ['document_viewed', 'doc_viewed'] or status == 'viewed' or status == 'lido':
        documento_foi_visualizado = True
        logger.info(f"Documento visualizado por evento: {event_type} ou status: {status}")
    
    # Verificar times_viewed nos signers (alternativa para detectar visualização)
    signers = webhook_data.get('signers', [])
    for signer in signers:
        times_viewed = signer.get('times_viewed', 0)
        last_view_at = signer.get('last_view_at')
        if times_viewed > 0 and last_view_at:
            documento_foi_visualizado = True
            logger.info(f"Documento visualizado detectado via signer - Times viewed: {times_viewed}, Last view: {last_view_at}")
            break
    
    # Marcar como lido se foi visualizado
    if documento_foi_visualizado:
        documento.marcar_como_lido()
        eventos_processados.append('lido')
        logger.info(f"Documento {documento.uuid} marcado como lido")
    
    if event_type in ['document_signed', 'doc_signed'] or status == 'signed' or status == 'assinado':
        documento.marcar_como_assinado()
        eventos_processados.append('assinado')
        
        # Tentar criar UC automaticamente quando documento é assinado
        logger.info(f"Tentando criar UC automaticamente para documento {documento.uuid}")
        try:
            unidades = documento.criar_unidade_consumidora_automatica(webhook_data=webhook_data)
            if unidades:
                logger.info(f"UC(s) criada(s) com sucesso para documento {documento.uuid}: {len(unidades)} unidades")
            else:
                logger.warning(f"Não foi possível criar UC para documento {documento.uuid}")
        except Exception as e:
            logger.error(f"Erro ao criar UC para documento {documento.uuid}: {str(e)}")
    
    
    # Verificar se há signatários no payload e se algum assinou
    for signer in signers:
        if signer.get('signed_at') or signer.get('status') == 'signed':
            documento.marcar_como_assinado()
            eventos_processados.append('assinado')
            logger.info(f"Documento assinado via status do signatário: {signer.get('status')}")
            break
    
    # Registrar outros eventos específicos
    if webhook_data.get('code_sent'):
        documento.registrar_codigo_enviado(
            metodo=webhook_data.get('send_method', 'Email'),
            email_destino=webhook_data.get('email_destino')
        )
        eventos_processados.append('codigo_enviado')
    
    if webhook_data.get('data_accepted'):
        documento.registrar_aceitacao_dados(
            ip_address=webhook_data.get('ip_address'),
            user_agent=webhook_data.get('user_agent')
        )
        eventos_processados.append('dados_aceitos')
    
    logger.info(f"Documento {documento.uuid} atualizado: {eventos_processados}")
    
    return {
        'success': True,
        'message': 'Documento atualizado',
        'documento_uuid': str(documento.uuid),
        'eventos': eventos_processados,
        'action': 'updated'
    }


@shared_task
def gerar_relatorio_documentos_parceiro(parceiro_id: int, periodo_dias: int = 30) -> Dict[str, Any]:
    """
    Gera relatório detalhado de documentos de um parceiro.
    
    Args:
        parceiro_id: ID do parceiro
        periodo_dias: Período em dias para o relatório
    
    Returns:
        Dict: Relatório completo
    """
    try:
        from django.db.models import Count, Avg
        
        parceiro = Parceiro.objects.get(pk=parceiro_id)
        data_limite = timezone.now() - timedelta(days=periodo_dias)
        
        # Documentos do período
        documentos = DocumentoParceiro.objects.filter(
            parceiro=parceiro,
            data_criacao__gte=data_limite
        )
        
        # Estatísticas básicas
        total_documentos = documentos.count()
        documentos_lidos = documentos.filter(data_primeira_leitura__isnull=False).count()
        documentos_assinados = documentos.filter(data_assinatura__isnull=False).count()
        
        # Estatísticas por tipo
        documentos_por_tipo = documentos.values('tipo_documento').annotate(
            total=Count('id')
        ).order_by('-total')
        
        # Estatísticas por status
        documentos_por_status = documentos.values('status').annotate(
            total=Count('id')
        ).order_by('-total')
        
        # Média de visualizações
        media_visualizacoes = documentos.aggregate(
            media=Avg('total_visualizacoes')
        )['media'] or 0
        
        # Taxa de conversão
        taxa_leitura = (documentos_lidos / total_documentos * 100) if total_documentos > 0 else 0
        taxa_assinatura = (documentos_assinados / total_documentos * 100) if total_documentos > 0 else 0
        
        # Documentos mais recentes
        documentos_recentes = documentos.order_by('-data_criacao')[:10]
        documentos_recentes_data = []
        
        for doc in documentos_recentes:
            documentos_recentes_data.append({
                'uuid': str(doc.uuid),
                'titulo': doc.titulo,
                'nome_cliente': doc.nome_cliente,
                'status': doc.status,
                'data_criacao': doc.data_criacao.isoformat(),
                'foi_lido': doc.foi_lido,
                'foi_assinado': doc.foi_assinado,
                'total_visualizacoes': doc.total_visualizacoes
            })
        
        relatorio = {
            'parceiro': {
                'id': parceiro.user.pk,
                'nome': parceiro.user.first_name,
                'email': parceiro.user.email
            },
            'periodo': {
                'dias': periodo_dias,
                'data_inicio': data_limite.isoformat(),
                'data_fim': timezone.now().isoformat()
            },
            'estatisticas_gerais': {
                'total_documentos': total_documentos,
                'documentos_lidos': documentos_lidos,
                'documentos_assinados': documentos_assinados,
                'taxa_leitura': round(taxa_leitura, 2),
                'taxa_assinatura': round(taxa_assinatura, 2),
                'media_visualizacoes': round(media_visualizacoes, 2)
            },
            'documentos_por_tipo': list(documentos_por_tipo),
            'documentos_por_status': list(documentos_por_status),
            'documentos_recentes': documentos_recentes_data
        }
        
        logger.info(f"Relatório gerado para parceiro {parceiro.user.first_name}: {total_documentos} documentos")
        
        return {
            'success': True,
            'relatorio': relatorio
        }
        
    except Parceiro.DoesNotExist:
        return {
            'success': False,
            'error': f'Parceiro com ID {parceiro_id} não encontrado'
        }
    except Exception as e:
        error_msg = f"Erro ao gerar relatório: {str(e)}"
        logger.error(error_msg, exc_info=True)
        return {
            'success': False,
            'error': error_msg
        }


@shared_task
def limpar_documentos_antigos(dias_limite: int = 365) -> Dict[str, Any]:
    """
    Remove documentos muito antigos do sistema.
    
    Args:
        dias_limite: Documentos mais antigos que este limite serão removidos
    
    Returns:
        Dict: Resultado da limpeza
    """
    try:
        data_limite = timezone.now() - timedelta(days=dias_limite)
        
        # Encontrar documentos antigos
        documentos_antigos = DocumentoParceiro.objects.filter(
            data_criacao__lt=data_limite
        )
        
        total_documentos = documentos_antigos.count()
        
        if total_documentos == 0:
            return {
                'success': True,
                'message': 'Nenhum documento antigo encontrado',
                'documentos_removidos': 0
            }
        
        # Marcar como removidos antes de deletar (para histórico)
        for documento in documentos_antigos:
            documento.marcar_como_removido(
                usuario_email='sistema@energee.com',
                usuario_nome='Sistema Automático'
            )
        
        # Remover documentos
        documentos_antigos.delete()
        
        logger.info(f"Limpeza concluída: {total_documentos} documentos removidos")
        
        return {
            'success': True,
            'message': f'Limpeza concluída com sucesso',
            'documentos_removidos': total_documentos,
            'data_limite': data_limite.isoformat()
        }
        
    except Exception as e:
        error_msg = f"Erro na limpeza de documentos: {str(e)}"
        logger.error(error_msg, exc_info=True)
        return {
            'success': False,
            'error': error_msg
        }


@shared_task
def atualizar_estatisticas_documentos() -> Dict[str, Any]:
    """
    Atualiza estatísticas em cache dos documentos dos parceiros.
    
    Returns:
        Dict: Resultado da atualização
    """
    try:
        from django.core.cache import cache
        from django.db.models import Count, Avg
        
        # Estatísticas globais
        total_documentos = DocumentoParceiro.objects.count()
        documentos_lidos = DocumentoParceiro.objects.filter(data_primeira_leitura__isnull=False).count()
        documentos_assinados = DocumentoParceiro.objects.filter(data_assinatura__isnull=False).count()
        
        # Taxa de conversão geral
        taxa_leitura_geral = (documentos_lidos / total_documentos * 100) if total_documentos > 0 else 0
        taxa_assinatura_geral = (documentos_assinados / total_documentos * 100) if total_documentos > 0 else 0
        
        # Estatísticas por parceiro
        parceiros_stats = []
        parceiros = Parceiro.objects.filter(
            documentoparceiro__isnull=False
        ).distinct()
        
        for parceiro in parceiros:
            docs_parceiro = DocumentoParceiro.objects.filter(parceiro=parceiro)
            total_parceiro = docs_parceiro.count()
            lidos_parceiro = docs_parceiro.filter(data_primeira_leitura__isnull=False).count()
            assinados_parceiro = docs_parceiro.filter(data_assinatura__isnull=False).count()
            
            parceiros_stats.append({
                'parceiro_id': parceiro.user.pk,
                'parceiro_nome': parceiro.user.first_name,
                'total_documentos': total_parceiro,
                'taxa_leitura': (lidos_parceiro / total_parceiro * 100) if total_parceiro > 0 else 0,
                'taxa_assinatura': (assinados_parceiro / total_parceiro * 100) if total_parceiro > 0 else 0
            })
        
        # Salvar no cache
        estatisticas = {
            'timestamp': timezone.now().isoformat(),
            'global': {
                'total_documentos': total_documentos,
                'documentos_lidos': documentos_lidos,
                'documentos_assinados': documentos_assinados,
                'taxa_leitura_geral': round(taxa_leitura_geral, 2),
                'taxa_assinatura_geral': round(taxa_assinatura_geral, 2)
            },
            'por_parceiro': parceiros_stats
        }
        
        cache.set('estatisticas_documentos', estatisticas, timeout=3600)  # 1 hora
        
        logger.info(f"Estatísticas atualizadas: {total_documentos} documentos, {len(parceiros_stats)} parceiros")
        
        return {
            'success': True,
            'message': 'Estatísticas atualizadas com sucesso',
            'estatisticas': estatisticas
        }
        
    except Exception as e:
        error_msg = f"Erro ao atualizar estatísticas: {str(e)}"
        logger.error(error_msg, exc_info=True)
        return {
            'success': False,
            'error': error_msg
        } 