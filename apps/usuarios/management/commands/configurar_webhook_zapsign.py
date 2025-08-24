"""
Comando para configurar webhook do ZapSign.

Este comando configura o webhook global da conta ZapSign para
receber eventos de todos os documentos.

Uso:
    python manage.py configurar_webhook_zapsign
    python manage.py configurar_webhook_zapsign --url https://meudominio.com/webhook/
    python manage.py configurar_webhook_zapsign --listar
"""

from django.core.management.base import BaseCommand, CommandError
from django.conf import settings
from apps.usuarios.tasks_zapsign import (
    configurar_webhook_global_zapsign,
    listar_webhooks_configurados
)


class Command(BaseCommand):
    help = 'Configura webhook global do ZapSign para receber eventos de documentos'

    def add_arguments(self, parser):
        parser.add_argument(
            '--url',
            type=str,
            help='URL do webhook (padrão: ZAPSIGN_WEBHOOK_URL do settings)',
        )
        
        parser.add_argument(
            '--listar',
            action='store_true',
            help='Lista webhooks configurados ao invés de criar novo',
        )
        
        parser.add_argument(
            '--force',
            action='store_true',
            help='Força criação mesmo se já existir webhook configurado',
        )

    def handle(self, *args, **options):
        self.stdout.write(
            self.style.SUCCESS('🔗 Configurador de Webhook ZapSign')
        )
        self.stdout.write('=' * 50)
        
        # Se é para listar webhooks
        if options['listar']:
            self.listar_webhooks()
            return
        
        # Determinar URL do webhook
        webhook_url = options['url'] or getattr(
            settings, 
            'ZAPSIGN_WEBHOOK_URL', 
            'https://your-domain.com/api/usuarios/webhook/zapsign/'
        )
        
        self.stdout.write(f"URL do webhook: {webhook_url}")
        
        # Verificar webhooks existentes
        if not options['force']:
            self.stdout.write("\n🔍 Verificando webhooks existentes...")
            webhooks_existentes = listar_webhooks_configurados()
            
            if webhooks_existentes['success']:
                for webhook in webhooks_existentes['webhooks']:
                    if webhook.get('url') == webhook_url:
                        self.stdout.write(
                            self.style.WARNING(
                                f"⚠️  Webhook já configurado com ID: {webhook.get('id')}"
                            )
                        )
                        self.stdout.write(
                            "Use --force para recriar ou --listar para ver todos"
                        )
                        return
        
        # Configurar webhook
        self.stdout.write("\n🚀 Configurando webhook...")
        resultado = configurar_webhook_global_zapsign(webhook_url)
        
        if resultado['success']:
            self.stdout.write(
                self.style.SUCCESS(
                    f"✅ Webhook configurado com sucesso!"
                )
            )
            self.stdout.write(f"   ID: {resultado['webhook_id']}")
            self.stdout.write(f"   URL: {resultado['webhook_url']}")
            
            self.stdout.write("\n📋 Eventos configurados:")
            self.stdout.write("   • Document Created (Documento Criado)")
            self.stdout.write("   • Document Signed (Documento Assinado)")
            self.stdout.write("   • Document Viewed (Documento Visualizado)")
            self.stdout.write("   • Document Refused (Documento Recusado)")
            self.stdout.write("   • Document Deleted (Documento Deletado)")
            
            self.stdout.write(
                self.style.SUCCESS(
                    "\n🎉 Configuração concluída! O sistema agora receberá "
                    "eventos de todos os documentos ZapSign."
                )
            )
            
        else:
            self.stdout.write(
                self.style.ERROR(
                    f"❌ Erro ao configurar webhook: {resultado['error']}"
                )
            )
            if 'status_code' in resultado:
                self.stdout.write(f"   Status Code: {resultado['status_code']}")
            
            raise CommandError("Falha na configuração do webhook")

    def listar_webhooks(self):
        """Lista todos os webhooks configurados."""
        self.stdout.write("🔍 Listando webhooks configurados...\n")
        
        resultado = listar_webhooks_configurados()
        
        if resultado['success']:
            webhooks = resultado['webhooks']
            
            if not webhooks:
                self.stdout.write(
                    self.style.WARNING("📭 Nenhum webhook configurado")
                )
                return
            
            self.stdout.write(f"📊 Total: {len(webhooks)} webhook(s)")
            self.stdout.write("-" * 50)
            
            for i, webhook in enumerate(webhooks, 1):
                self.stdout.write(f"\n#{i} Webhook ID: {webhook.get('id', 'N/A')}")
                self.stdout.write(f"   URL: {webhook.get('url', 'N/A')}")
                self.stdout.write(f"   Tipo: {webhook.get('type', 'Todos os eventos')}")
                
                # Mostrar headers se existirem
                if webhook.get('headers'):
                    self.stdout.write("   Headers:")
                    for header in webhook['headers']:
                        self.stdout.write(f"     • {header.get('name')}: {header.get('value')}")
                
                self.stdout.write(f"   Status: Ativo")
            
            self.stdout.write(
                self.style.SUCCESS(
                    f"\n✅ Listagem concluída: {len(webhooks)} webhook(s) encontrado(s)"
                )
            )
            
        else:
            self.stdout.write(
                self.style.ERROR(
                    f"❌ Erro ao listar webhooks: {resultado['error']}"
                )
            )
            raise CommandError("Falha ao listar webhooks") 