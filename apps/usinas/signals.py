from django.db.models.signals import post_save, post_delete
from django.dispatch import receiver

from .models import Usinas
from .tasks import send_usina_create_notification_task, send_usina_update_notification_task, send_usina_delete_notification_task

@receiver(post_save, sender=Usinas)
def usina_criada_ou_atualizada(sender, instance, created, **kwargs):
    """
    Signal disparado quando uma nova Usina é criada ou atualizada.
    Dispara uma tarefa assíncrona para enviar email de notificação para todos os administradores da organização.
    """
    # Obter todos os administradores ativos da organização
    organizacao = instance.organizacao
    administradores_ativos = organizacao.get_administradores_ativos()
    
    if administradores_ativos.exists():
        try:
            # Criar dicionário com os dados da usina
            usina_data = {
                'nome': instance.nome,
                'uc': instance.uc,
                'fonte_display': instance.get_fonte_display(),
                'potencia': instance.potencia,
            }
            
            # Enviar email para todos os administradores
            for administrador in administradores_ativos:
                if administrador.user.email:
                    if created:
                        # Enviar email de criação (via Celery)
                        send_usina_create_notification_task.delay(
                            usina_data=usina_data,
                            admin_email=administrador.user.email,
                            admin_name=administrador.user.first_name or "Administrador"
                        )
                    else:
                        # Enviar email de atualização (via Celery)
                        send_usina_update_notification_task.delay(
                            usina_data=usina_data,
                            admin_email=administrador.user.email,
                            admin_name=administrador.user.first_name or "Administrador"
                        )
        except Exception as e:
            print(f"Erro ao agendar tarefa de email para usina {instance.id}: {str(e)}")

@receiver(post_delete, sender=Usinas)
def usina_excluida(sender, instance, **kwargs):
    """
    Signal disparado quando uma Usina é excluída.
    Dispara uma tarefa assíncrona para enviar email de notificação para todos os administradores da organização.
    """
    # Obter todos os administradores ativos da organização
    organizacao = instance.organizacao
    administradores_ativos = organizacao.get_administradores_ativos()
    
    if administradores_ativos.exists():
        try:
            # Criar dicionário com os dados da usina
            usina_data = {
                'nome': instance.nome,
                'uc': instance.uc,
                'fonte_display': instance.get_fonte_display(),
                'potencia': instance.potencia,
            }
            
            # Enviar email de exclusão para todos os administradores
            for administrador in administradores_ativos:
                if administrador.user.email:
                    send_usina_delete_notification_task.delay(
                        usina_data=usina_data,
                        admin_email=administrador.user.email,
                        admin_name=administrador.user.first_name or "Administrador"
                    )
        except Exception as e:
            print(f"Erro ao agendar tarefa de email de exclusão para usina {instance.id}: {str(e)}") 