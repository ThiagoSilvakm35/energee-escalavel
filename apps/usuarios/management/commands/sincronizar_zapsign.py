#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Management command para sincronizar documentos do ZapSign
Uso: python manage.py sincronizar_zapsign [opções]
"""

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from apps.usuarios.tasks_zapsign import (
    sincronizar_documento_zapsign,
    sincronizar_documentos_zapsign_batch,
    sincronizar_documentos_recentes
)
from apps.usuarios.models import DocumentoParceiro


class Command(BaseCommand):
    help = 'Sincroniza documentos do ZapSign com o banco de dados Django'
    
    def add_arguments(self, parser):
        parser.add_argument(
            '--documento',
            type=str,
            help='Token específico do documento para sincronizar'
        )
        
        parser.add_argument(
            '--batch',
            action='store_true',
            help='Sincronização em lote (múltiplos documentos)'
        )
        
        parser.add_argument(
            '--recentes',
            type=int,
            default=24,
            help='Sincronizar documentos das últimas N horas (padrão: 24)'
        )
        
        parser.add_argument(
            '--paginas',
            type=int,
            default=5,
            help='Número máximo de páginas para sincronização em lote (padrão: 5)'
        )
        
        parser.add_argument(
            '--force',
            action='store_true',
            help='Força atualização mesmo se documento já existir'
        )
        
        parser.add_argument(
            '--stats',
            action='store_true',
            help='Mostra estatísticas dos documentos existentes'
        )
    
    def handle(self, *args, **options):
        self.stdout.write(
            self.style.SUCCESS('🚀 SINCRONIZAÇÃO ZAPSIGN - ENERGEE')
        )
        self.stdout.write('=' * 50)
        
        # Mostra estatísticas se solicitado
        if options['stats']:
            self.mostrar_estatisticas()
            return
        
        # Sincronização de documento específico
        if options['documento']:
            self.sincronizar_documento_especifico(
                options['documento'], 
                options['force']
            )
        
        # Sincronização em lote
        elif options['batch']:
            self.sincronizar_batch(options['paginas'])
        
        # Sincronização de documentos recentes (padrão)
        else:
            self.sincronizar_recentes(options['recentes'])
    
    def mostrar_estatisticas(self):
        """Mostra estatísticas dos documentos no banco"""
        self.stdout.write(
            self.style.WARNING('\n📊 ESTATÍSTICAS DOS DOCUMENTOS')
        )
        self.stdout.write('-' * 40)
        
        total_docs = DocumentoParceiro.objects.count()
        self.stdout.write(f"Total de documentos: {total_docs}")
        
        if total_docs == 0:
            self.stdout.write(
                self.style.WARNING("Nenhum documento encontrado no banco!")
            )
            return
        
        # Por status
        self.stdout.write("\n📋 Por Status:")
        for status_choice in DocumentoParceiro.STATUS_CHOICES:
            status_code = status_choice[0]
            status_name = status_choice[1]
            count = DocumentoParceiro.objects.filter(status=status_code).count()
            self.stdout.write(f"  • {status_name}: {count}")
        
        # Por tipo
        self.stdout.write("\n📄 Por Tipo:")
        for tipo_choice in DocumentoParceiro.TIPO_DOCUMENTO_CHOICES:
            tipo_code = tipo_choice[0]
            tipo_name = tipo_choice[1]
            count = DocumentoParceiro.objects.filter(tipo_documento=tipo_code).count()
            self.stdout.write(f"  • {tipo_name}: {count}")
        
        # Por parceiro
        self.stdout.write("\n👥 Por Parceiro:")
        from django.db.models import Count
        parceiros_stats = DocumentoParceiro.objects.values(
            'parceiro__user__first_name', 
            'parceiro__user__last_name'
        ).annotate(
            total=Count('id')
        ).order_by('-total')[:5]
        
        for stat in parceiros_stats:
            nome = f"{stat['parceiro__user__first_name']} {stat['parceiro__user__last_name']}"
            self.stdout.write(f"  • {nome}: {stat['total']}")
        
        # Documentos recentes
        from datetime import timedelta
        recentes = DocumentoParceiro.objects.filter(
            data_criacao__gte=timezone.now() - timedelta(days=7)
        ).count()
        self.stdout.write(f"\n🕒 Documentos criados nos últimos 7 dias: {recentes}")
        
        # Métricas
        total_visualizacoes = sum(
            doc.total_visualizacoes for doc in DocumentoParceiro.objects.all()
        )
        self.stdout.write(f"👁️  Total de visualizações: {total_visualizacoes}")
        
        assinados = DocumentoParceiro.objects.filter(status='assinado').count()
        if total_docs > 0:
            taxa_conversao = (assinados / total_docs) * 100
            self.stdout.write(f"✅ Taxa de conversão (assinatura): {taxa_conversao:.1f}%")
    
    def sincronizar_documento_especifico(self, doc_token, force_update):
        """Sincroniza um documento específico"""
        self.stdout.write(
            self.style.WARNING(f'\n🔍 Sincronizando documento: {doc_token}')
        )
        
        try:
            resultado = sincronizar_documento_zapsign(doc_token, force_update)
            
            if resultado['success']:
                self.stdout.write(
                    self.style.SUCCESS(f"✅ {resultado['message']}")
                )
                
                if 'documento_id' in resultado:
                    self.stdout.write(f"   ID no banco: {resultado['documento_id']}")
                if 'parceiro' in resultado:
                    self.stdout.write(f"   Parceiro: {resultado['parceiro']}")
                if 'cliente' in resultado:
                    self.stdout.write(f"   Cliente: {resultado['cliente']}")
                if 'total_eventos_historico' in resultado:
                    self.stdout.write(f"   Eventos no histórico: {resultado['total_eventos_historico']}")
            else:
                self.stdout.write(
                    self.style.ERROR(f"❌ {resultado['message']}")
                )
                
        except Exception as e:
            self.stdout.write(
                self.style.ERROR(f"❌ Erro: {str(e)}")
            )
    
    def sincronizar_batch(self, max_pages):
        """Sincronização em lote"""
        self.stdout.write(
            self.style.WARNING(f'\n📦 Sincronização em lote (máximo {max_pages} páginas)')
        )
        
        try:
            resultado = sincronizar_documentos_zapsign_batch(
                page=1, 
                page_size=50, 
                max_pages=max_pages
            )
            
            if resultado['success']:
                self.stdout.write(
                    self.style.SUCCESS(f"✅ {resultado['message']}")
                )
                self.stdout.write(f"   Documentos processados: {resultado['documentos_processados']}")
                self.stdout.write(f"   Sucessos: {resultado['sucessos']}")
                self.stdout.write(f"   Erros: {resultado['erros']}")
                
                # Mostra alguns detalhes
                if resultado['detalhes']:
                    self.stdout.write("\n📋 Primeiros resultados:")
                    for i, detalhe in enumerate(resultado['detalhes'][:5], 1):
                        status_icon = "✅" if detalhe['success'] else "❌"
                        self.stdout.write(f"   {i}. {status_icon} {detalhe['message']}")
            else:
                self.stdout.write(
                    self.style.ERROR(f"❌ {resultado['message']}")
                )
                
        except Exception as e:
            self.stdout.write(
                self.style.ERROR(f"❌ Erro na sincronização em lote: {str(e)}")
            )
    
    def sincronizar_recentes(self, horas):
        """Sincroniza documentos recentes"""
        self.stdout.write(
            self.style.WARNING(f'\n🕒 Sincronizando documentos das últimas {horas} horas')
        )
        
        try:
            resultado = sincronizar_documentos_recentes(horas)
            
            if resultado['success']:
                self.stdout.write(
                    self.style.SUCCESS(f"✅ {resultado['message']}")
                )
                self.stdout.write(f"   Documentos encontrados: {resultado['documentos_encontrados']}")
                self.stdout.write(f"   Sucessos: {resultado['sucessos']}")
                self.stdout.write(f"   Erros: {resultado['erros']}")
                
                # Mostra alguns detalhes
                if resultado['detalhes']:
                    self.stdout.write("\n📋 Resultados:")
                    for i, detalhe in enumerate(resultado['detalhes'][:10], 1):
                        status_icon = "✅" if detalhe['success'] else "❌"
                        action_text = {
                            'created': 'CRIADO',
                            'updated': 'ATUALIZADO', 
                            'skipped': 'PULADO'
                        }.get(detalhe.get('action', ''), 'PROCESSADO')
                        
                        self.stdout.write(f"   {i}. {status_icon} {action_text} - {detalhe['message']}")
            else:
                self.stdout.write(
                    self.style.ERROR(f"❌ {resultado['message']}")
                )
                
        except Exception as e:
            self.stdout.write(
                self.style.ERROR(f"❌ Erro na sincronização de recentes: {str(e)}")
            )
        
        # Mostra estatísticas finais
        self.stdout.write('\n' + '=' * 50)
        self.stdout.write(
            self.style.SUCCESS('🎯 Sincronização concluída!')
        )
        self.mostrar_estatisticas() 