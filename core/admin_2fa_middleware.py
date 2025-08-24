import os
import logging
from django.http import HttpResponseForbidden, HttpResponseRedirect
from django.conf import settings
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from django.contrib import messages
from django.shortcuts import render
from django.views.decorators.csrf import csrf_protect
from django.utils.decorators import method_decorator
from django.views import View
from django.contrib.auth.decorators import login_required
from django.utils.decorators import method_decorator
from django.contrib.auth.mixins import LoginRequiredMixin
import qrcode
import io
import base64

User = get_user_model()
logger = logging.getLogger(__name__)

class Admin2FAMiddleware:
    """
    Middleware para implementar autenticação de 2 fatores no admin Django
    """
    
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # Só aplicar para URLs do admin
        if not request.path.startswith('/admin/'):
            return self.get_response(request)
        
        # Permitir acesso ao login do admin
        if request.path == '/admin/login/':
            return self.get_response(request)
        
        # Se não está autenticado, redirecionar para login
        if not request.user.is_authenticated:
            return self.get_response(request)
        
        # Se não é staff, negar acesso
        if not request.user.is_staff:
            return HttpResponseForbidden("Acesso negado: apenas staff pode acessar o admin")
        
        # Verificar se o usuário tem MFA configurado
        try:
            from usuarios.models import MFAConfig
            mfa_config = MFAConfig.objects.get(user=request.user, is_enabled=True)
            
            # Se tem MFA habilitado, verificar se já passou pela verificação
            if not request.session.get('admin_2fa_verified'):
                # Redirecionar para verificação 2FA
                return HttpResponseRedirect('/admin-2fa/verify/')
                
        except Exception:
            # Se não tem MFA configurado, permitir acesso normal
            pass
        
        return self.get_response(request)


class Admin2FAVerificationView(LoginRequiredMixin, View):
    """
    View para verificação de 2FA no admin
    """
    template_name = 'admin/2fa_verification.html'
    
    def get(self, request):
        # Verificar se o usuário tem MFA configurado
        try:
            from usuarios.models import MFAConfig
            mfa_config = MFAConfig.objects.get(user=request.user, is_enabled=True)
            
            # Se já foi verificado nesta sessão, redirecionar para admin
            if request.session.get('admin_2fa_verified'):
                return HttpResponseRedirect('/admin/')
            
            return render(request, self.template_name, {
                'user': request.user,
                'mfa_config': mfa_config
            })
            
        except Exception:
            # Se não tem MFA, redirecionar para admin
            return HttpResponseRedirect('/admin/')
    
    def post(self, request):
        try:
            from usuarios.models import MFAConfig
            mfa_config = MFAConfig.objects.get(user=request.user, is_enabled=True)
            
            # Verificar código MFA
            mfa_code = request.POST.get('mfa_code', '').strip()
            backup_code = request.POST.get('backup_code', '').strip()
            
            is_valid = False
            
            if mfa_code:
                # Verificar código TOTP
                is_valid = mfa_config.verify_token(mfa_code)
            elif backup_code:
                # Verificar código de backup
                is_valid = mfa_config.verify_backup_code(backup_code)
            
            if is_valid:
                # Marcar como verificado na sessão
                request.session['admin_2fa_verified'] = True
                request.session['admin_2fa_verified_at'] = timezone.now().isoformat()
                
                messages.success(request, 'Verificação 2FA realizada com sucesso!')
                return HttpResponseRedirect('/admin/')
            else:
                messages.error(request, 'Código inválido. Tente novamente.')
                
        except Exception as e:
            logger.error(f"Erro na verificação 2FA do admin: {str(e)}")
            messages.error(request, 'Erro na verificação. Tente novamente.')
        
        return render(request, self.template_name, {
            'user': request.user,
            'mfa_config': mfa_config
        })


class Admin2FASetupView(LoginRequiredMixin, View):
    """
    View para configuração de 2FA no admin
    """
    template_name = 'admin/2fa_setup.html'
    
    def get(self, request):
        try:
            from usuarios.models import MFAConfig
            mfa_config, created = MFAConfig.objects.get_or_create(user=request.user)
            
            if mfa_config.is_enabled:
                messages.info(request, 'MFA já está habilitado para sua conta.')
                return HttpResponseRedirect('/admin/')
            
            # Gerar nova chave secreta se não existir
            if not mfa_config.secret_key:
                mfa_config.generate_secret_key()
                mfa_config.save()
            
            # Gerar códigos de backup
            backup_codes = mfa_config.generate_backup_codes()
            
            # Gerar QR code
            provisioning_uri = mfa_config.get_provisioning_uri()
            
            # Criar QR code
            qr = qrcode.QRCode(version=1, box_size=10, border=5)
            qr.add_data(provisioning_uri)
            qr.make(fit=True)
            
            img = qr.make_image(fill_color="black", back_color="white")
            
            # Converter para base64
            buffer = io.BytesIO()
            img.save(buffer, format='PNG')
            qr_code_data = base64.b64encode(buffer.getvalue()).decode()
            qr_code_url = f"data:image/png;base64,{qr_code_data}"
            
            return render(request, self.template_name, {
                'user': request.user,
                'mfa_config': mfa_config,
                'backup_codes': backup_codes,
                'qr_code_url': qr_code_url,
                'provisioning_uri': provisioning_uri
            })
            
        except Exception as e:
            logger.error(f"Erro no setup 2FA do admin: {str(e)}")
            messages.error(request, 'Erro ao configurar MFA.')
            return HttpResponseRedirect('/admin/')
    
    def post(self, request):
        try:
            from usuarios.models import MFAConfig
            mfa_config = MFAConfig.objects.get(user=request.user)
            
            verification_code = request.POST.get('verification_code', '').strip()
            
            if mfa_config.verify_token_setup(verification_code):
                # Ativar MFA
                mfa_config.is_enabled = True
                mfa_config.save()
                
                messages.success(request, 'MFA habilitado com sucesso!')
                return HttpResponseRedirect('/admin/')
            else:
                messages.error(request, 'Código de verificação inválido.')
                
        except Exception as e:
            logger.error(f"Erro na ativação 2FA do admin: {str(e)}")
            messages.error(request, 'Erro ao ativar MFA.')
        
        return HttpResponseRedirect('/admin-2fa/setup/')


class Admin2FAManageView(LoginRequiredMixin, View):
    """
    View para gerenciar 2FA no admin
    """
    template_name = 'admin/2fa_manage.html'
    
    def get(self, request):
        try:
            from usuarios.models import MFAConfig
            mfa_config, created = MFAConfig.objects.get_or_create(user=request.user)
            
            return render(request, self.template_name, {
                'user': request.user,
                'mfa_config': mfa_config,
                'backup_codes_count': mfa_config.get_remaining_backup_codes_count()
            })
            
        except Exception as e:
            logger.error(f"Erro ao gerenciar 2FA: {str(e)}")
            messages.error(request, 'Erro ao carregar configurações.')
            return HttpResponseRedirect('/admin/')
    
    def post(self, request):
        try:
            from usuarios.models import MFAConfig
            from django.contrib.auth.hashers import check_password
            
            mfa_config = MFAConfig.objects.get(user=request.user)
            action = request.POST.get('action')
            
            if action == 'disable':
                # Verificar senha atual
                password = request.POST.get('password', '')
                if not check_password(password, request.user.password):
                    messages.error(request, 'Senha atual incorreta.')
                    return HttpResponseRedirect('/admin-2fa/manage/')
                
                # Verificar código MFA se fornecido
                verification_code = request.POST.get('verification_code', '').strip()
                if verification_code:
                    is_valid = (mfa_config.verify_token(verification_code) or 
                               mfa_config.verify_backup_code(verification_code))
                    if not is_valid:
                        messages.error(request, 'Código de verificação inválido.')
                        return HttpResponseRedirect('/admin-2fa/manage/')
                
                # Desabilitar MFA
                mfa_config.disable_mfa()
                messages.success(request, '2FA desabilitado com sucesso!')
                
            elif action == 'regenerate_backup':
                # Verificar senha atual
                password = request.POST.get('password', '')
                if not check_password(password, request.user.password):
                    messages.error(request, 'Senha atual incorreta.')
                    return HttpResponseRedirect('/admin-2fa/manage/')
                
                # Gerar novos códigos de backup
                backup_codes = mfa_config.generate_backup_codes()
                messages.success(request, 'Novos códigos de backup gerados!')
                
                return render(request, self.template_name, {
                    'user': request.user,
                    'mfa_config': mfa_config,
                    'backup_codes_count': mfa_config.get_remaining_backup_codes_count(),
                    'new_backup_codes': backup_codes
                })
                
        except Exception as e:
            logger.error(f"Erro ao gerenciar 2FA: {str(e)}")
            messages.error(request, 'Erro ao processar solicitação.')
        
        return HttpResponseRedirect('/admin-2fa/manage/')


def admin_2fa_logout(request):
    """
    Logout que limpa a verificação 2FA
    """
    # Limpar verificação 2FA da sessão
    request.session.pop('admin_2fa_verified', None)
    request.session.pop('admin_2fa_verified_at', None)
    
    # Fazer logout normal
    from django.contrib.auth import logout
    logout(request)
    
    messages.success(request, 'Logout realizado com sucesso!')
    return HttpResponseRedirect('/admin/login/')