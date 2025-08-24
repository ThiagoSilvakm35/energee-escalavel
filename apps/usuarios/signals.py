from django.db.models.signals import post_save, post_delete, pre_save
from django.dispatch import receiver
import functools
from .models import Cliente, Gerador, UnidadeConsumidora, ComissaoParceiro, Parceiro, DocumentoParceiro
from .tasks import send_password_notification_task, send_update_notification_task, send_delete_notification_task
# from notificacoes.services import NotificacaoService  # Comentado temporariamente
from channels.layers import get_channel_layer
from asgiref.sync import async_to_sync
from decimal import Decimal
from django.db import transaction
from datetime import datetime
from typing import Optional
from faturas.models import Fatura
from django.conf import settings

# Função para evitar duplicação de sinais
def prevent_signal_duplication(signal_handler):
    """Decorador para evitar registro duplicado de sinais"""
    
    # Manteremos uma lista de instâncias já processadas em memória
    # para evitar múltiplos processamentos da mesma instância na mesma operação
    processed_instances = set()
    
    @functools.wraps(signal_handler)
    def wrapper(*args, **kwargs):
        # Obter a instância do modelo
        instance = kwargs.get('instance')
        created = kwargs.get('created', None)
        
        # Gerar uma chave única para essa instância e ação (criar/atualizar)
        # Para post_save, usamos pk+created, para post_delete apenas pk
        instance_key = (
            instance.pk, 
            created if 'created' in kwargs else 'delete'
        )
        
        # Se esta instância já foi processada, pular
        if instance_key in processed_instances:
            return None
        
        # Marcar esta instância como processada
        processed_instances.add(instance_key)
        
        # Limpar a lista de processados se ficar muito grande
        if len(processed_instances) > 1000:
            processed_instances.clear()
        
        # Executar o handler original
        result = signal_handler(*args, **kwargs)
        
        return result
  
    return wrapper

@receiver(post_save, sender=Cliente)
@prevent_signal_duplication
def cliente_criado(sender, instance, created, **kwargs):
    """
    Signal disparado quando um novo Cliente é criado ou atualizado.
    Dispara uma tarefa assíncrona para enviar email de notificação
    e cria notificações no sistema.
    """
    if created:
        # Obter os administradores da organização relacionada
        administradores = instance.organizacao.get_administradores_ativos()
        
        # Enviar notificação para todos os administradores da organização
        for administrador in administradores:
            if administrador.user.email:
                try:
                    # Enviar email com a senha provisória (via Celery)
                    send_password_notification_task.delay(
                        user_id=instance.user.id,
                        admin_email=administrador.user.email,
                        admin_name=administrador.user.first_name or "Administrador"
                    )
                    
                    # Criar notificação no sistema para o administrador
                    # notificacao = NotificacaoService.criar_notificacao(
                    #     usuario=administrador.user,
                    #     titulo="Novo cliente cadastrado",
                    #     mensagem=f"O cliente {instance.user.first_name} {instance.user.last_name} foi cadastrado com sucesso.",
                    #     tipo="info"
                    # )
                    
                    # Enviar contagem de notificações não lidas via WebSocket
                    # enviar_contagem_notificacoes(administrador.user)
                    
                except Exception as e:
                    print(f"Erro ao enviar notificações para administrador {administrador.user.id}: {str(e)}")
    else:
        # Cliente foi atualizado
        administradores = instance.organizacao.get_administradores_ativos()
        
        # Enviar notificação para todos os administradores da organização
        for administrador in administradores:
            if administrador.user.email:
                try:
                    # Enviar email de atualização (via Celery)
                    send_update_notification_task.delay(
                        user_id=instance.user.id,
                        admin_email=administrador.user.email,
                        admin_name=administrador.user.first_name or "Administrador",
                        entity_type="Cliente"
                    )
                    
                    # Criar notificação de atualização
                    # notificacao = NotificacaoService.criar_notificacao(
                    #     usuario=administrador.user,
                    #     titulo="Cliente atualizado",
                    #     mensagem=f"O cliente {instance.user.first_name} {instance.user.last_name} foi atualizado com sucesso.",
                    #     tipo="update"
                    # )
                    
                    # Enviar contagem de notificações não lidas via WebSocket
                    # enviar_contagem_notificacoes(administrador.user)
                    
                except Exception as e:
                    print(f"Erro ao enviar notificações de atualização para administrador {administrador.user.id}: {str(e)}")

@receiver(post_delete, sender=Cliente)
@prevent_signal_duplication
def cliente_excluido(sender, instance, **kwargs):
    """
    Signal disparado quando um Cliente é excluído.
    Dispara uma tarefa assíncrona para enviar email de notificação
    e cria notificações no sistema.
    """
    # Obter os administradores da organização relacionada
    administradores = instance.organizacao.get_administradores_ativos()
    
    # Salvar os dados do usuário antes que ele seja excluído
    user_data = {
        'name': instance.user.get_full_name() or instance.user.username,
        'email': instance.user.email,
        'username': instance.user.username
    }
    
    # Enviar notificação para todos os administradores da organização
    for administrador in administradores:
        if administrador.user.email:
            try:
                # Enviar email de exclusão (via Celery)
                send_delete_notification_task.delay(
                    user_data=user_data,
                    admin_email=administrador.user.email,
                    admin_name=administrador.user.first_name or "Administrador",
                    entity_type="Cliente"
                )
                
                # Criar notificação de exclusão
                # notificacao = NotificacaoService.criar_notificacao(
                #     usuario=administrador.user,
                #     titulo="Cliente excluído",
                #     mensagem=f"O cliente {user_data['name']} foi excluído do sistema.",
                #     tipo="warning"
                # )
                
                # Enviar contagem de notificações não lidas via WebSocket
                # enviar_contagem_notificacoes(administrador.user)
                
            except Exception as e:
                print(f"Erro ao enviar notificações de exclusão para administrador {administrador.user.id}: {str(e)}")

@receiver(post_save, sender=Gerador)
@prevent_signal_duplication
def gerador_criado(sender, instance, created, **kwargs):
    """
    Signal disparado quando um novo Gerador é criado ou atualizado.
    Dispara uma tarefa assíncrona para enviar email de notificação
    e cria notificações no sistema.
    """
    if created:
        # Obter os administradores da organização relacionada através do cliente
        administradores = instance.cliente.organizacao.get_administradores_ativos()
        
        # Enviar notificação para todos os administradores da organização
        for administrador in administradores:
            if administrador.user.email:
                try:
                    # Enviar email com a senha provisória (via Celery)
                    send_password_notification_task.delay(
                        user_id=instance.user.id,
                        admin_email=administrador.user.email,
                        admin_name=administrador.user.first_name or "Administrador"
                    )
                    
                    # Criar notificação no sistema para o administrador
                    # notificacao = NotificacaoService.criar_notificacao(
                    #     usuario=administrador.user,
                    #     titulo="Novo gerador cadastrado",
                    #     mensagem=f"O gerador {instance.user.first_name} {instance.user.last_name} foi cadastrado com sucesso.",
                    #     tipo="info"
                    # )
                    
                    # Enviar contagem de notificações não lidas via WebSocket
                    # enviar_contagem_notificacoes(administrador.user)
                    
                except Exception as e:
                    print(f"Erro ao enviar notificações para administrador {administrador.user.id}: {str(e)}")
    else:
        # Gerador foi atualizado
        administradores = instance.cliente.organizacao.get_administradores_ativos() 
        
        # Enviar notificação para todos os administradores da organização
        for administrador in administradores:
            if administrador.user.email:
                try:
                    # Enviar email de atualização (via Celery)
                    send_update_notification_task.delay(
                        user_id=instance.user.id,
                        admin_email=administrador.user.email,
                        admin_name=administrador.user.first_name or "Administrador",
                        entity_type="Gerador"
                    )
                    
                    # Criar notificação de atualização
                    # notificacao = NotificacaoService.criar_notificacao(
                    #     usuario=administrador.user,
                    #     titulo="Gerador atualizado",
                    #     mensagem=f"O gerador {instance.user.first_name} {instance.user.last_name} foi atualizado com sucesso.",
                    #     tipo="update"
                    # )
                    
                    # Enviar contagem de notificações não lidas via WebSocket
                    # enviar_contagem_notificacoes(administrador.user)
                    
                    
                except Exception as e:
                    print(f"Erro ao enviar notificações de atualização para administrador {administrador.user.id}: {str(e)}")

@receiver(post_delete, sender=Gerador)
@prevent_signal_duplication
def gerador_excluido(sender, instance, **kwargs):
    """
    Signal disparado quando um Gerador é excluído.
    Dispara uma tarefa assíncrona para enviar email de notificação
    e cria notificações no sistema.
    """ 
    administradores = instance.cliente.organizacao.get_administradores_ativos() 
    
    # Salvar os dados do usuário antes que ele seja excluído
    user_data = {
        'name': instance.user.get_full_name() or instance.user.username,
        'email': instance.user.email,
        'username': instance.user.username
    }
    
    # Enviar notificação para todos os administradores da organização
    for administrador in administradores:
        if administrador.user.email:
            try:
                # Enviar email de exclusão (via Celery)
                send_delete_notification_task.delay(
                    user_data=user_data,
                    admin_email=administrador.user.email,
                    admin_name=administrador.user.first_name or "Administrador",
                    entity_type="Gerador"
                )
                
                # Criar notificação de exclusão
                # notificacao = NotificacaoService.criar_notificacao(
                #     usuario=administrador.user,
                #     titulo="Gerador excluído",
                #     mensagem=f"O gerador {user_data['name']} foi excluído do sistema.",
                #     tipo="warning"
                # )
                
                # Enviar contagem de notificações não lidas via WebSocket
                # enviar_contagem_notificacoes(administrador.user)
                
            except Exception as e:
                print(f"Erro ao enviar notificações de exclusão para administrador {administrador.user.id}: {str(e)}")

@receiver(post_save, sender=UnidadeConsumidora)
@prevent_signal_duplication
def unidade_consumidora_criada(sender, instance, created, **kwargs):
    """
    Signal disparado quando uma nova Unidade Consumidora é criada ou atualizada.
    Dispara uma tarefa assíncrona para enviar email de notificação
    e cria notificações no sistema.
    """
    if created:
        administradores = instance.cliente.organizacao.get_administradores_ativos() 
        
        # Enviar notificação para todos os administradores da organização
        for administrador in administradores:
            if administrador.user.email:
                try:
                    # Enviar email com a senha provisória (via Celery)
                    send_password_notification_task.delay(
                        user_id=instance.user.id,
                        admin_email=administrador.user.email,
                        admin_name=administrador.user.first_name or "Administrador"
                    )
                    
                    # Criar notificação no sistema para o administrador
                    # notificacao = NotificacaoService.criar_notificacao(
                    #     usuario=administrador.user,
                    #     titulo="Nova unidade consumidora cadastrada",
                    #     mensagem=f"A unidade consumidora {instance.user.first_name} {instance.user.last_name} foi cadastrada com sucesso.",
                    #     tipo="info"
                    # )
                    
                    # Enviar contagem de notificações não lidas via WebSocket
                    # enviar_contagem_notificacoes(administrador.user)
                    
                except Exception as e:
                    print(f"Erro ao enviar notificações para administrador {administrador.user.id}: {str(e)}")
    else:
        # Unidade Consumidora foi atualizada
        administradores = instance.cliente.organizacao.get_administradores_ativos()
        
        # Enviar notificação para todos os administradores da organização
        for administrador in administradores:
            if administrador.user.email:
                try:
                    # Enviar email de atualização (via Celery)
                    send_update_notification_task.delay(
                        user_id=instance.user.id,
                        admin_email=administrador.user.email,
                        admin_name=administrador.user.first_name or "Administrador",
                        entity_type="Unidade Consumidora"
                    )
                    
                    # Criar notificação de atualização
                    # notificacao = NotificacaoService.criar_notificacao(
                    #     usuario=administrador.user,
                    #     titulo="Unidade consumidora atualizada",
                    #     mensagem=f"A unidade consumidora {instance.user.first_name} {instance.user.last_name} foi atualizada com sucesso.",
                    #     tipo="update"
                    # )
                    
                    # Enviar contagem de notificações não lidas via WebSocket
                    # enviar_contagem_notificacoes(administrador.user)
                    
                except Exception as e:
                    print(f"Erro ao enviar notificações de atualização para administrador {administrador.user.id}: {str(e)}")

@receiver(post_delete, sender=UnidadeConsumidora)
@prevent_signal_duplication
def unidade_consumidora_excluida(sender, instance, **kwargs):
    """
    Signal disparado quando uma Unidade Consumidora é excluída.
    Dispara uma tarefa assíncrona para enviar email de notificação
    e cria notificações no sistema.
    """
    administradores = instance.cliente.organizacao.get_administradores_ativos() 
    
    # Salvar os dados do usuário antes que ele seja excluído
    user_data = {
        'name': instance.user.get_full_name() or instance.user.username,
        'email': instance.user.email,
        'username': instance.user.username
    }
    
    # Enviar notificação para todos os administradores da organização
    for administrador in administradores:
        if administrador.user.email:
            try:
                # Enviar email de exclusão (via Celery)
                send_delete_notification_task.delay(
                    user_data=user_data,
                    admin_email=administrador.user.email,
                    admin_name=administrador.user.first_name or "Administrador",
                    entity_type="Unidade Consumidora"
                )
                
                # Criar notificação de exclusão
                # notificacao = NotificacaoService.criar_notificacao(
                #     usuario=administrador.user,
                #     titulo="Unidade consumidora excluída",
                #     mensagem=f"A unidade consumidora {user_data['name']} foi excluída do sistema.",
                #     tipo="warning"
                # )
                
                # Enviar contagem de notificações não lidas via WebSocket
                # enviar_contagem_notificacoes(administrador.user)

            except Exception as e:
                print(f"Erro ao enviar notificações de exclusão para administrador {administrador.user.id}: {str(e)}")

def enviar_contagem_notificacoes(usuario):
    """
    Envia a contagem de notificações não lidas para o canal do usuário via WebSocket
    
    Args:
        usuario: Instância do modelo User
    """
    try:
        # Função desativada temporariamente
        # Comentário: anteriormente buscava contagem de notificações e enviava via WebSocket
        pass
        
        """
        # Obter contagem de notificações não lidas
        from notificacoes.models import Notificacao
        contagem = Notificacao.objects.filter(usuario=usuario, lida=0).count()
        
        # Obter channel layer
        channel_layer = get_channel_layer()
        
        # Enviar evento para o grupo do usuário
        async_to_sync(channel_layer.group_send)(
            f"notificacoes_usuario_{usuario.id}",
            {
                "type": "notificacao_contagem",
                "contagem": contagem
            }
        )
        """
    except Exception as e:
        print(f"Erro ao enviar contagem de notificações: {str(e)}")

# Função para testar a criação de notificação
def testar_notificacao_cliente(admin_user_id, cliente_user_id, nome="Teste", sobrenome="Teste"):
    """
    Função para testes manuais de notificação.
    Pode ser chamada diretamente do shell do Django:
    
    from apps.usuarios.signals import testar_notificacao_cliente
    testar_notificacao_cliente(1, 2)  # Substitua com IDs reais
    """
    try:
        from django.contrib.auth import get_user_model
        from .models import Administrador
        User = get_user_model()
        
        admin_user = User.objects.get(id=admin_user_id)
        cliente_user = User.objects.get(id=cliente_user_id)
        
        admin = Administrador.objects.get(user=admin_user)
        
        # Simular dados de cliente
        cliente_user.first_name = nome
        cliente_user.last_name = sobrenome
        
        # notificacao = NotificacaoService.criar_notificacao(
        #     usuario=admin_user,
        #     titulo="Teste de notificação de cliente",
        #     mensagem=f"O cliente {nome} {sobrenome} foi cadastrado com sucesso (TESTE).",
        #     tipo="info"
        # )
        
        return True
    except Exception as e:
        return False

@receiver(post_save, sender=Fatura)
def calcular_comissao_parceiro_automatico(sender, instance: Fatura, created: bool, **kwargs):
    """
    Signal executado após uma fatura ser criada ou atualizada.
    
    Calcula automaticamente a comissão do parceiro se:
    - A fatura for de consumo (tipo_fatura = 'consumo')
    - A unidade consumidora tiver um parceiro associado
    - O parceiro estiver ativo
    """
    # Só processa faturas de consumo
    if instance.tipo_fatura != Fatura.TipoFatura.CONSUMO:
        return
    
    # Verifica se tem unidade consumidora
    if not instance.unidade_consumidora:
        return
    
    # Verifica se a unidade consumidora tem parceiro
    try:
        parceiro = instance.unidade_consumidora.parceiro
        if not parceiro:
            return
    except AttributeError:
        return
    
    # Verifica se o parceiro está ativo
    if not parceiro.ativo:
        return
    
    try:
        with transaction.atomic():
            _processar_comissao_fatura(instance, parceiro)
            
    except Exception as e:
        import traceback
        print(f"Erro ao calcular comissão para fatura {instance.id}: {str(e)}")
        print(f"Traceback: {traceback.format_exc()}")

def _processar_comissao_fatura(fatura: Fatura, parceiro: Parceiro) -> None:
    """
    Processa o cálculo da comissão para uma fatura específica.
    
    Args:
        fatura: Instância da fatura
        parceiro: Instância do parceiro
    """
    # Calcula o valor da comissão
    valor_fatura = Decimal(str(fatura.valor_total))
    percentual_comissao = parceiro.percentual_comissao
    valor_comissao = (valor_fatura * percentual_comissao) / Decimal('100')
    
    # Verifica se já existe comissão para esta fatura
    comissao_existente = ComissaoParceiro.objects.filter(
        parceiro=parceiro,
        unidade_consumidora=fatura.unidade_consumidora,
        fatura_id=fatura.id,
        mes_referencia=fatura.referencia
    ).first()
    
    if comissao_existente:
        # Atualiza a comissão existente se os valores mudaram
        if (comissao_existente.valor_fatura != valor_fatura or 
            comissao_existente.percentual_comissao != percentual_comissao):
            
            comissao_existente.valor_fatura = valor_fatura
            comissao_existente.percentual_comissao = percentual_comissao
            comissao_existente.valor_comissao = valor_comissao
            comissao_existente.data_calculo = datetime.now()
            
            # Se já foi paga, mantém como paga, senão volta para pendente
            if comissao_existente.status != 'pago':
                comissao_existente.status = 'pendente'
            
            comissao_existente.save()
            
            print(f"Comissão atualizada para fatura {fatura.id}, valor: R$ {valor_comissao}")
        else:
            print(f"Comissão já existe e não precisa ser atualizada para fatura {fatura.id}")
    else:
        # Cria nova comissão
        comissao = ComissaoParceiro.objects.create(
            parceiro=parceiro,
            unidade_consumidora=fatura.unidade_consumidora,
            fatura_id=fatura.id,
            valor_fatura=valor_fatura,
            percentual_comissao=percentual_comissao,
            valor_comissao=valor_comissao,
            mes_referencia=fatura.referencia,
            status='pendente',
            data_calculo=datetime.now()
        )
        
@receiver(pre_save, sender=Fatura)
def validar_alteracao_fatura(sender, instance: Fatura, **kwargs):
    """
    Signal executado antes de salvar uma fatura.
    
    Valida se a fatura pode ser alterada caso já tenha comissões calculadas.
    """
    if not instance.pk:  # Nova fatura, não precisa validar
        return
    
    # Busca a fatura original no banco
    try:
        fatura_original = Fatura.objects.get(pk=instance.pk)
    except Fatura.DoesNotExist:
        return
    
    # Verifica se há comissões pagas para esta fatura
    comissoes_pagas = ComissaoParceiro.objects.filter(
        fatura_id=instance.id,
        status='pago'
    ).exists()
    
    if comissoes_pagas:
        # Verifica se mudanças críticas foram feitas
        mudancas_criticas = (
            fatura_original.valor_total != instance.valor_total or
            fatura_original.referencia != instance.referencia or
            fatura_original.unidade_consumidora != instance.unidade_consumidora
        )
        
        if mudancas_criticas:
            print(f"Tentativa de alterar fatura {instance.id} que possui comissões pagas. Alterações podem afetar comissões já processadas.")

@receiver(post_save, sender=Parceiro)
@prevent_signal_duplication
def parceiro_criado(sender, instance, created, **kwargs):
    """
    Signal disparado quando um novo Parceiro é criado ou atualizado.
    
    Se for criado, dispara uma tarefa assíncrona para:
    1. Criar template do Zapsign
    2. Enviar email de notificação
    """
    if created:
        # Obter os administradores da organização relacionada
        administradores = instance.administrador.organizacao.get_administradores_ativos()
        
        # Criar template do Zapsign de forma assíncrona
        try:
            # Importar a task do Zapsign
            from .tasks_zapsign import criar_template_termo_adesao_parceiro
            
            # Executar a criação do template ZapSign de forma síncrona
            result = criar_template_termo_adesao_parceiro(instance.pk)
            
        except ImportError as e:
            print(f"Erro ao importar task do Zapsign: {e}")
        except Exception as e:
            print(f"Erro ao iniciar task do Zapsign para parceiro {instance.user.id}: {str(e)}")
        
        # Enviar notificação para todos os administradores da organização
        for administrador in administradores:
            if administrador.user.email:
                try:
                    # Enviar email com a senha provisória (via Celery)
                    send_password_notification_task.delay(
                        user_id=instance.user.id,
                        admin_email=administrador.user.email,
                        admin_name=administrador.user.first_name or "Administrador"
                    )
                    
                    # Criar notificação no sistema para o administrador
                    # notificacao = NotificacaoService.criar_notificacao(
                    #     usuario=administrador.user,
                    #     titulo="Novo parceiro cadastrado",
                    #     mensagem=f"O parceiro {instance.user.first_name} {instance.user.last_name} foi cadastrado com sucesso. O template do Zapsign está sendo criado automaticamente.",
                    #     tipo="info"
                    # )
                    
                    # Enviar contagem de notificações não lidas via WebSocket
                    # enviar_contagem_notificacoes(administrador.user)
                    
                except Exception as e:
                    print(f"Erro ao enviar notificações para administrador {administrador.user.id}: {str(e)}")
    else:
        # Parceiro foi atualizado
        administradores = instance.administrador.organizacao.get_administradores_ativos()
        
        # Enviar notificação para todos os administradores da organização
        for administrador in administradores:
            if administrador.user.email:
                try:
                    # Enviar email de atualização (via Celery)
                    send_update_notification_task.delay(
                        user_id=instance.user.id,
                        admin_email=administrador.user.email,
                        admin_name=administrador.user.first_name or "Administrador",
                        entity_type="Parceiro"
                    )
                    
                    # Criar notificação de atualização
                    # notificacao = NotificacaoService.criar_notificacao(
                    #     usuario=administrador.user,
                    #     titulo="Parceiro atualizado",
                    #     mensagem=f"O parceiro {instance.user.first_name} {instance.user.last_name} foi atualizado com sucesso.",
                    #     tipo="update"
                    # )
                    
                    # Enviar contagem de notificações não lidas via WebSocket
                    # enviar_contagem_notificacoes(administrador.user)
                    
                except Exception as e:
                    print(f"Erro ao enviar notificações de atualização para administrador {administrador.user.id}: {str(e)}")

@receiver(post_delete, sender=Parceiro)
@prevent_signal_duplication
def parceiro_excluido(sender, instance, **kwargs):
    """
    Signal disparado quando um Parceiro é excluído.
    Dispara uma tarefa assíncrona para enviar email de notificação
    e cria notificações no sistema.
    """
    # Obter os administradores da organização relacionada
    administradores = instance.administrador.organizacao.get_administradores_ativos()
    
    # Salvar os dados do usuário antes que ele seja excluído
    user_data = {
        'name': instance.user.get_full_name() or instance.user.username,
        'email': instance.user.email,
        'username': instance.user.username
    }
    
    # Enviar notificação para todos os administradores da organização
    for administrador in administradores:
        if administrador.user.email:
            try:
                # Enviar email de exclusão (via Celery)
                send_delete_notification_task.delay(
                    user_data=user_data,
                    admin_email=administrador.user.email,
                    admin_name=administrador.user.first_name or "Administrador",
                    entity_type="Parceiro"
                )
                
                # Criar notificação de exclusão
                # notificacao = NotificacaoService.criar_notificacao(
                #     usuario=administrador.user,
                #     titulo="Parceiro excluído",
                #     mensagem=f"O parceiro {user_data['name']} foi excluído do sistema.",
                #     tipo="warning"
                # )
                
                # Enviar contagem de notificações não lidas via WebSocket
                # enviar_contagem_notificacoes(administrador.user)

            except Exception as e:
                print(f"Erro ao enviar notificações de exclusão para administrador {administrador.user.id}: {str(e)}")


@receiver(post_save, sender=DocumentoParceiro)
@prevent_signal_duplication
def documento_parceiro_atualizado(sender, instance, created, **kwargs):
    """
    Signal executado quando um documento do parceiro é criado ou atualizado.
    A criação automática de unidades consumidoras é feita exclusivamente via webhook ZapSign,
    pois só ali temos os dados completos (answers) para criar as UCs corretamente.
    """
    pass
