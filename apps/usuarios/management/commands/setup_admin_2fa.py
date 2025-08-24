from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model
from usuarios.models import MFAConfig
import pyotp
import qrcode
import io
import base64

User = get_user_model()

class Command(BaseCommand):
    help = 'Configura 2FA para um usuário admin'

    def add_arguments(self, parser):
        parser.add_argument('username', type=str, help='Username do usuário')
        parser.add_argument('--enable', action='store_true', help='Habilitar 2FA imediatamente')

    def handle(self, *args, **options):
        username = options['username']
        enable = options['enable']

        try:
            user = User.objects.get(username=username)
            
            if not user.is_staff:
                self.stdout.write(
                    self.style.ERROR(f'Usuário {username} não é staff. Apenas usuários staff podem ter 2FA.')
                )
                return

            # Criar ou obter configuração MFA
            mfa_config, created = MFAConfig.objects.get_or_create(user=user)
            
            if mfa_config.is_enabled and not enable:
                self.stdout.write(
                    self.style.WARNING(f'2FA já está habilitado para {username}')
                )
                return

            # Gerar chave secreta se não existir
            if not mfa_config.secret_key:
                mfa_config.generate_secret_key()
                mfa_config.save()

            # Gerar códigos de backup
            backup_codes = mfa_config.generate_backup_codes()

            # Gerar QR code
            provisioning_uri = mfa_config.get_provisioning_uri()
            
            qr = qrcode.QRCode(version=1, box_size=10, border=5)
            qr.add_data(provisioning_uri)
            qr.make(fit=True)
            
            img = qr.make_image(fill_color="black", back_color="white")
            
            # Converter para base64
            buffer = io.BytesIO()
            img.save(buffer, format='PNG')
            qr_code_data = base64.b64encode(buffer.getvalue()).decode()

            self.stdout.write(self.style.SUCCESS(f'=== Configuração 2FA para {username} ==='))
            self.stdout.write('')
            self.stdout.write('📱 Chave Secreta:')
            self.stdout.write(f'   {mfa_config.secret_key}')
            self.stdout.write('')
            self.stdout.write('📋 Códigos de Backup:')
            for code in backup_codes:
                self.stdout.write(f'   {code}')
            self.stdout.write('')
            self.stdout.write('🔗 URI para configuração:')
            self.stdout.write(f'   {provisioning_uri}')
            self.stdout.write('')
            self.stdout.write('📷 QR Code (base64):')
            self.stdout.write(f'   data:image/png;base64,{qr_code_data}')
            self.stdout.write('')
            
            if enable:
                # Habilitar 2FA
                mfa_config.is_enabled = True
                mfa_config.save()
                self.stdout.write(
                    self.style.SUCCESS(f'✅ 2FA habilitado com sucesso para {username}!')
                )
            else:
                self.stdout.write(
                    self.style.WARNING('⚠️  2FA configurado mas não habilitado.')
                )
                self.stdout.write('Para habilitar, use: --enable ou configure via interface web.')

        except User.DoesNotExist:
            self.stdout.write(
                self.style.ERROR(f'Usuário {username} não encontrado.')
            )
        except Exception as e:
            self.stdout.write(
                self.style.ERROR(f'Erro ao configurar 2FA: {str(e)}')
            ) 