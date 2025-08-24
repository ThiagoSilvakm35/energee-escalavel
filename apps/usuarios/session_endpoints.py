"""
Endpoints para gerenciamento de sessões de usuários
"""
import logging
from typing import Optional
from ninja import Router
from ninja.errors import HttpError
from django.http import HttpRequest

from .schema import JWTAuth
from .api import user_roles_required

# Logger de segurança
security_logger = logging.getLogger('security')

# Router para sessões
session_router = Router()

def _get_device_info(user_agent):
    """
    Extrai informações básicas do dispositivo a partir do User-Agent
    
    Args:
        user_agent (str): String do User-Agent
        
    Returns:
        str: Informação resumida do dispositivo
    """
    if not user_agent:
        return "Desconhecido"
    
    user_agent = user_agent.lower()
    device_info = []
    
    # Sistema operacional
    if 'windows' in user_agent:
        device_info.append('Windows')
    elif 'mac' in user_agent:
        device_info.append('Mac')
    elif 'linux' in user_agent:
        device_info.append('Linux')
    elif 'android' in user_agent:
        device_info.append('Android')
    elif 'iphone' in user_agent or 'ipad' in user_agent:
        device_info.append('iOS')
    
    # Navegador
    if 'chrome' in user_agent and 'edg' not in user_agent:
        device_info.append('Chrome')
    elif 'firefox' in user_agent:
        device_info.append('Firefox')
    elif 'safari' in user_agent and 'chrome' not in user_agent:
        device_info.append('Safari')
    elif 'edg' in user_agent:
        device_info.append('Edge')
    
    # Tipo de dispositivo
    if 'mobile' in user_agent:
        device_info.append('Mobile')
    elif 'tablet' in user_agent:
        device_info.append('Tablet')
    else:
        device_info.append('Desktop')
    
    return ' '.join(device_info[:3]) if device_info else "Desconhecido"

@session_router.get("/sessoes/", auth=JWTAuth(), tags=["Sessões"])
@user_roles_required('AD', 'CL', 'GE', 'CO', 'PA')
def listar_sessoes_ativas(request: HttpRequest):
    """
    Lista as sessões ativas do usuário atual
    """
    from .models import UserSession
    
    sessoes = UserSession.objects.filter(
        user=request.auth,
        is_active=True
    ).order_by('-last_activity')
    
    return {
        'sessoes': [
            {
                'id': sessao.id,
                'ip_address': sessao.ip_address,
                'device_info': sessao.device_info,
                'created_at': sessao.created_at.strftime('%d/%m/%Y %H:%M'),
                'last_activity': sessao.last_activity.strftime('%d/%m/%Y %H:%M'),
                'is_current': sessao.session_key in request.META.get('HTTP_AUTHORIZATION', ''),
                'is_suspicious': sessao.is_suspicious()
            }
            for sessao in sessoes
        ],
        'total': len(sessoes)
    }

@session_router.delete("/sessoes/{sessao_id}", auth=JWTAuth(), tags=["Sessões"])
@user_roles_required('AD', 'CL', 'GE', 'CO', 'PA')
def encerrar_sessao(request: HttpRequest, sessao_id: int):
    """
    Encerra uma sessão específica do usuário
    """
    from .models import UserSession
    
    try:
        sessao = UserSession.objects.get(
            id=sessao_id,
            user=request.auth,
            is_active=True
        )
        
        sessao.deactivate()
        
        # Log da ação
        security_logger.info(
            f"Session {sessao_id} terminated by user {request.auth.email}"
        )
        
        return {"sucesso": True, "mensagem": "Sessão encerrada com sucesso"}
        
    except UserSession.DoesNotExist:
        raise HttpError(404, "Sessão não encontrada")

@session_router.delete("/sessoes/todas", auth=JWTAuth(), tags=["Sessões"])
@user_roles_required('AD', 'CL', 'GE', 'CO', 'PA')
def encerrar_todas_sessoes(request: HttpRequest):
    """
    Encerra todas as sessões do usuário (exceto a atual)
    """
    from .models import UserSession
    
    # Obter token atual
    auth_header = request.META.get('HTTP_AUTHORIZATION', '')
    token_atual = auth_header.replace('Bearer ', '') if auth_header else ''
    
    # Desativar todas as sessões exceto a atual
    sessoes_para_encerrar = UserSession.objects.filter(
        user=request.auth,
        is_active=True
    ).exclude(session_key=token_atual)
    
    count = sessoes_para_encerrar.count()
    sessoes_para_encerrar.update(is_active=False)
    
    # Log da ação
    security_logger.info(
        f"All sessions terminated by user {request.auth.email} (count: {count})"
    )
    
    return {
        "sucesso": True, 
        "mensagem": f"{count} sessões foram encerradas",
        "sessoes_encerradas": count
    }

@session_router.get("/admin/sessoes/", auth=JWTAuth(), tags=["Admin Sessões"])
@user_roles_required('AD')
def listar_sessoes_admin(request: HttpRequest, user_id: Optional[int] = None, suspeitas: Optional[bool] = None):
    """
    Lista sessões de todos os usuários (apenas administradores)
    """
    from .models import UserSession
    
    queryset = UserSession.objects.filter(is_active=True).select_related('user')
    
    if user_id:
        queryset = queryset.filter(user_id=user_id)
    
    sessoes_resultado = []
    for sessao in queryset.order_by('-last_activity'):
        is_suspicious = sessao.is_suspicious()
        
        # Se filtro de suspeitas está ativo, só incluir se for suspeita
        if suspeitas and not is_suspicious:
            continue
            
        sessoes_resultado.append({
            'id': sessao.id,
            'user_id': sessao.user.id,
            'user_email': sessao.user.email,
            'ip_address': sessao.ip_address,
            'device_info': sessao.device_info,
            'created_at': sessao.created_at.strftime('%d/%m/%Y %H:%M'),
            'last_activity': sessao.last_activity.strftime('%d/%m/%Y %H:%M'),
            'is_suspicious': is_suspicious
        })
    
    return {
        'sessoes': sessoes_resultado,
        'total': len(sessoes_resultado)
    }

@session_router.delete("/admin/sessoes/usuario/{user_id}", auth=JWTAuth(), tags=["Admin Sessões"])
@user_roles_required('AD')
def force_logout_user(request: HttpRequest, user_id: int):
    """
    Força logout de todas as sessões de um usuário específico
    """
    from .models import UserSession, Users
    
    try:
        user = Users.objects.get(id=user_id)
        count = UserSession.force_logout_user(user_id)
        
        # Log da ação
        security_logger.warning(
            f"Force logout executed by admin {request.auth.email} for user {user.email} (sessions: {count})"
        )
        
        return {
            "sucesso": True,
            "mensagem": f"Logout forçado executado para {user.email}",
            "sessoes_encerradas": count
        }
        
    except Users.DoesNotExist:
        raise HttpError(404, "Usuário não encontrado")

@session_router.post("/admin/limpeza-sessoes/", auth=JWTAuth(), tags=["Admin Sessões"])
@user_roles_required('AD')
def limpeza_sessoes_antigas(request: HttpRequest, dias: Optional[int] = 30):
    """
    Remove sessões antigas para manter a base de dados limpa
    """
    from .models import UserSession
    
    count = UserSession.cleanup_old_sessions(dias)
    
    # Log da ação
    security_logger.info(
        f"Session cleanup executed by admin {request.auth.email} - removed {count} sessions older than {dias} days"
    )
    
    return {
        "sucesso": True,
        "mensagem": f"Limpeza concluída: {count} sessões antigas removidas",
        "sessoes_removidas": count
    } 