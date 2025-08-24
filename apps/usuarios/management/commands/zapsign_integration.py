#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Comando de gerenciamento Django para integração com Zapsign
"""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from usuarios.models import Parceiro
from usuarios.tasks_zapsign import (
    criar_template_termo_adesao_parceiro,
    sincronizar_documento_zapsign,
    sincronizar_documentos_recentes
)
import time
from datetime import datetime


class Command(BaseCommand):
    help = 'Gerencia a integração com Zapsign para parceiros'

    def add_arguments(self, parser):
        parser.add_argument(
            'action',
            choices=['status', 'create', 'recreate', 'sync', 'sync-all'],
            help='Ação a ser executada'
        )
        
        parser.add_argument(
            '--parceiro-id',
            type=int,
            help='ID do parceiro (obrigatório para actions específicas)'
        )
        
        parser.add_argument(
            '--all',
            action='store_true',
            help='Aplicar ação a todos os parceiros'
        )
        
        parser.add_argument(
            '--wait',
            action='store_true',
            help='Aguardar conclusão das tasks assíncronas'
        )
        
        parser.add_argument(
            '--timeout',
            type=int,
            default=300,
            help='Timeout em segundos para aguardar tasks (padrão: 300)'
        )

    def handle(self, *args, **options):
        action = options['action']
        
        if action == 'status':
            self.show_status(options)
        elif action == 'create':
            self.create_templates(options)
        elif action == 'recreate':
            self.recreate_templates(options)
        elif action == 'sync':
            self.sync_documents(options)
        elif action == 'sync-all':
            self.sync_all_documents()

    def show_status(self, options):
        """Mostra o status dos templates Zapsign dos parceiros."""
        
        if options['parceiro_id']:
            parceiros = Parceiro.objects.filter(pk=options['parceiro_id'])
        elif options['all']:
            parceiros = Parceiro.objects.all()
        else:
            # Mostra apenas parceiros com problemas por padrão
            parceiros = Parceiro.objects.filter(
                zapsign_status__in=['pending', 'error']
            )
        
        self.stdout.write(self.style.SUCCESS(f"=== STATUS DOS TEMPLATES ZAPSIGN ==="))
        self.stdout.write(f"Data/Hora: {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}")
        self.stdout.write("")
        
        total_parceiros = parceiros.count()
        if total_parceiros == 0:
            self.stdout.write(self.style.WARNING("Nenhum parceiro encontrado."))
            return
        
        # Estatísticas
        stats = {
            'created': parceiros.filter(zapsign_status='created').count(),
            'pending': parceiros.filter(zapsign_status='pending').count(),
            'error': parceiros.filter(zapsign_status='error').count(),
            'sem_template': parceiros.filter(id_contrato__isnull=True).count(),
            'sem_link': parceiros.filter(link_parceiro__isnull=True).count(),
        }
        
        self.stdout.write(f"Total de parceiros: {total_parceiros}")
        self.stdout.write(f"✓ Criados com sucesso: {stats['created']}")
        self.stdout.write(f"⏳ Pendentes: {stats['pending']}")
        self.stdout.write(f"✗ Com erro: {stats['error']}")
        self.stdout.write(f"📝 Sem template: {stats['sem_template']}")
        self.stdout.write(f"🔗 Sem link: {stats['sem_link']}")
        self.stdout.write("")
        
        # Detalhes dos parceiros
        for parceiro in parceiros.order_by('user__first_name'):
            status_icon = {
                'created': '✓',
                'pending': '⏳',
                'error': '✗'
            }.get(parceiro.zapsign_status, '?')
            
            self.stdout.write(f"{status_icon} {parceiro.user.first_name} (ID: {parceiro.pk})")
            self.stdout.write(f"    Status: {parceiro.zapsign_status}")
            
            if parceiro.id_contrato:
                self.stdout.write(f"    Template ID: {parceiro.id_contrato}")
            else:
                self.stdout.write(f"    Template ID: {self.style.WARNING('Não definido')}")
                
            if parceiro.link_parceiro:
                self.stdout.write(f"    Link: {parceiro.link_parceiro}")
            else:
                self.stdout.write(f"    Link: {self.style.WARNING('Não definido')}")
                
            if parceiro.zapsign_error_message:
                self.stdout.write(f"    Erro: {self.style.ERROR(parceiro.zapsign_error_message)}")
            
            self.stdout.write("")

    def create_templates(self, options):
        """Cria templates para parceiros que não possuem."""
        
        if options['parceiro_id']:
            parceiros = Parceiro.objects.filter(pk=options['parceiro_id'])
        elif options['all']:
            # Cria para todos que não têm template
            parceiros = Parceiro.objects.filter(id_contrato__isnull=True)
        else:
            raise CommandError("Especifique --parceiro-id ou --all")
        
        total_parceiros = parceiros.count()
        if total_parceiros == 0:
            self.stdout.write(self.style.WARNING("Nenhum parceiro sem template encontrado."))
            return
        
        self.stdout.write(f"Iniciando criação de templates para {total_parceiros} parceiro(s)...")
        
        tasks = []
        for parceiro in parceiros:
            self.stdout.write(f"Criando template para: {parceiro.user.first_name}")
            task = criar_template_termo_adesao_parceiro.delay(parceiro.pk)
            tasks.append((parceiro, task))
        
        if options['wait']:
            self.wait_for_tasks(tasks, options['timeout'])
        else:
            self.stdout.write(self.style.SUCCESS(f"Tasks iniciadas para {len(tasks)} parceiro(s)."))
            self.stdout.write("Use 'status' para verificar o progresso.")

    def recreate_templates(self, options):
        """Recria templates para parceiros específicos."""
        
        if options['parceiro_id']:
            parceiros = Parceiro.objects.filter(pk=options['parceiro_id'])
        elif options['all']:
            parceiros = Parceiro.objects.all()
        else:
            raise CommandError("Especifique --parceiro-id ou --all")
        
        total_parceiros = parceiros.count()
        if total_parceiros == 0:
            self.stdout.write(self.style.WARNING("Nenhum parceiro encontrado."))
            return
        
        self.stdout.write(f"Recriando templates para {total_parceiros} parceiro(s)...")
        
        tasks = []
        for parceiro in parceiros:
            # Reset status
            parceiro.zapsign_status = 'pending'
            parceiro.zapsign_error_message = None
            parceiro.save(update_fields=['zapsign_status', 'zapsign_error_message'])
            
            self.stdout.write(f"Recriando template para: {parceiro.user.first_name}")
            task = criar_template_termo_adesao_parceiro.delay(parceiro.pk)
            tasks.append((parceiro, task))
        
        if options['wait']:
            self.wait_for_tasks(tasks, options['timeout'])
        else:
            self.stdout.write(self.style.SUCCESS(f"Tasks de recriação iniciadas para {len(tasks)} parceiro(s)."))
            self.stdout.write("Use 'status' para verificar o progresso.")

    def sync_documents(self, options):
        """Sincroniza documentos de parceiros específicos."""
        
        if options['parceiro_id']:
            parceiros = Parceiro.objects.filter(pk=options['parceiro_id'], id_contrato__isnull=False)
        elif options['all']:
            parceiros = Parceiro.objects.filter(id_contrato__isnull=False)
        else:
            raise CommandError("Especifique --parceiro-id ou --all")
        
        total_parceiros = parceiros.count()
        if total_parceiros == 0:
            self.stdout.write(self.style.WARNING("Nenhum parceiro com template encontrado."))
            return
        
        self.stdout.write(f"Sincronizando documentos para {total_parceiros} parceiro(s)...")
        
        for parceiro in parceiros:
            if parceiro.id_contrato:
                self.stdout.write(f"Sincronizando documento para: {parceiro.user.first_name}")
                sincronizar_documento_zapsign.delay(parceiro.id_contrato)
        
        self.stdout.write(self.style.SUCCESS(f"Sincronização iniciada para {total_parceiros} documento(s)."))

    def sync_all_documents(self):
        """Sincroniza todos os documentos recentes do Zapsign."""
        
        self.stdout.write("Iniciando sincronização de documentos recentes...")
        task = sincronizar_documentos_recentes.delay()
        
        self.stdout.write(self.style.SUCCESS("Sincronização de documentos recentes iniciada."))
        self.stdout.write(f"Task ID: {task.id}")

    def wait_for_tasks(self, tasks, timeout):
        """Aguarda a conclusão das tasks assíncronas."""
        
        self.stdout.write(f"Aguardando conclusão das tasks (timeout: {timeout}s)...")
        
        start_time = time.time()
        completed = 0
        
        while completed < len(tasks) and (time.time() - start_time) < timeout:
            time.sleep(2)  # Check every 2 seconds
            
            completed = 0
            for parceiro, task in tasks:
                if task.ready():
                    completed += 1
                    result = task.result
                    
                    if isinstance(result, dict) and result.get('success'):
                        self.stdout.write(
                            f"✓ {parceiro.user.first_name}: Template criado com sucesso"
                        )
                    else:
                        error = result.get('error', 'Erro desconhecido') if isinstance(result, dict) else str(result)
                        self.stdout.write(
                            f"✗ {parceiro.user.first_name}: {self.style.ERROR(error)}"
                        )
        
        if completed == len(tasks):
            self.stdout.write(self.style.SUCCESS(f"Todas as {len(tasks)} tasks foram concluídas."))
        else:
            remaining = len(tasks) - completed
            self.stdout.write(
                self.style.WARNING(f"Timeout atingido. {remaining} task(s) ainda em execução.")
            )
            self.stdout.write("Use 'status' para verificar o progresso.")

    def get_parceiro_or_error(self, parceiro_id):
        """Obtém um parceiro ou levanta erro se não encontrado."""
        try:
            return Parceiro.objects.get(pk=parceiro_id)
        except Parceiro.DoesNotExist:
            raise CommandError(f"Parceiro com ID {parceiro_id} não encontrado.") 