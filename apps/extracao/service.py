from notifications.signals import notify
from usuarios.models import UnidadeConsumidora,Users,Administrador,Cliente


def notify_user_creation(user,uc):
    notify.send(
        sender=user,
        actor=user,
        recipient=user,
        verb='Novo Cadastro Realizado!',
        description=f'O usuário {uc} foi cadastrado no sistema, pois foi encontrado no site da distribuidora, mas não estava registrado no nosso sistema.',
    )

def notify_status_inativo(user,uc):
    notify.send(
        sender=user,
        actor=user,
        recipient=user,  
        verb=f'Status Atualizado!',
        description=f'A unidade consumidora {uc} foi identificada como desligada no site da distribuidora, resultando na atualização do seu status para inativo.',
    )

def notify_status_ativo(user,uc):
    notify.send(
        sender=user,
        actor=user,
        recipient=user,  
        verb=f'Status Atualizado!',
        description=f'A unidade consumidora {uc} foi identificada como ligada no site da distribuidora, resultando na atualização do seu status para ativo.',
    )