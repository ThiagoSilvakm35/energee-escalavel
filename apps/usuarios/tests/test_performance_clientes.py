"""
Testes de performance para o endpoint otimizado de clientes.
"""

import time
import json
from django.test import TestCase, Client
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db import connection, reset_queries
from django.test.utils import override_settings

from usuarios.models import Cliente, Administrador, Organizacao
from distribuidoras.models import Distribuidora, Cliente_Distribuidora

User = get_user_model()

class PerformanceClientesTestCase(TestCase):
    """
    Testes de performance para o endpoint de clientes otimizado.
    """
    
    def setUp(self):
        """Configuração inicial para os testes."""
        # Limpa cache antes dos testes
        cache.clear()
        
        # Cria organização de teste
        self.organizacao = Organizacao.objects.create(
            nome="Organização Teste Performance",
            cnpj="12345678000199"
        )
        
        # Cria administrador de teste
        self.admin_user = User.objects.create_user(
            username="admin_perf",
            email="admin@teste.com",
            password="teste123",
            first_name="Admin",
            last_name="Performance"
        )
        
        self.administrador = Administrador.objects.create(
            user=self.admin_user,
            organizacao=self.organizacao
        )
        
        # Cria distribuidora de teste
        self.distribuidora = Distribuidora.objects.create(
            nome="Distribuidora Teste",
            cnpj="98765432000188"
        )
        
        # Cria clientes de teste em massa
        self.criar_clientes_teste(100)
        
        # Configura cliente de teste
        self.client = Client()
        
    def criar_clientes_teste(self, quantidade):
        """Cria clientes de teste para simular carga."""
        clientes = []
        
        for i in range(quantidade):
            # Cria usuário
            user = User.objects.create_user(
                username=f"cliente{i:03d}",
                email=f"cliente{i:03d}@teste.com",
                password="teste123",
                first_name=f"Cliente {i:03d}",
                last_name="Teste",
                telefone=f"1199999{i:04d}",
                endereco=f"Rua Teste {i}, {i}",
                is_active=True
            )
            
            # Cria cliente
            cliente = Cliente.objects.create(
                user=user,
                organizacao=self.organizacao,
                tipo='empresa' if i % 2 == 0 else 'associacao'
            )
            
            # Cria relacionamento com distribuidora
            Cliente_Distribuidora.objects.create(
                cliente=cliente,
                distribuidora=self.distribuidora
            )
            
            clientes.append(cliente)
        
        return clientes
    
    def tearDown(self):
        """Limpeza após os testes."""
        cache.clear()
        reset_queries()
    
    def test_performance_consulta_sem_cache(self):
        """Testa performance da consulta sem cache."""
        # Habilita contagem de queries
        reset_queries()
        
        start_time = time.time()
        
        # Faz requisição para o endpoint
        response = self.client.get('/api/clientes/', {
            'page': 1,
            'page_size': 50
        })
        
        end_time = time.time()
        tempo_resposta = end_time - start_time
        num_queries = len(connection.queries)
        
        # Validações de performance
        self.assertLess(tempo_resposta, 1.0, "Tempo de resposta deve ser menor que 1 segundo")
        self.assertLess(num_queries, 10, "Número de queries deve ser menor que 10")
        self.assertEqual(response.status_code, 200)
        
        # Log de performance
        print(f"\nPerformance sem cache:")
        print(f"Tempo: {tempo_resposta:.3f}s")
        print(f"Queries: {num_queries}")
        print(f"Registros: {len(response.json()['items'])}")
    
    def test_performance_consulta_com_cache(self):
        """Testa performance da consulta com cache."""
        # Primeira requisição (sem cache)
        reset_queries()
        start_time = time.time()
        
        response1 = self.client.get('/api/clientes/', {
            'page': 1,
            'page_size': 50
        })
        
        tempo1 = time.time() - start_time
        queries1 = len(connection.queries)
        
        # Segunda requisição (com cache)
        reset_queries()
        start_time = time.time()
        
        response2 = self.client.get('/api/clientes/', {
            'page': 1,
            'page_size': 50
        })
        
        tempo2 = time.time() - start_time
        queries2 = len(connection.queries)
        
        # Validações
        self.assertEqual(response1.json(), response2.json(), "Respostas devem ser idênticas")
        self.assertLess(tempo2, tempo1 * 0.5, "Cache deve reduzir tempo pela metade")
        self.assertLess(queries2, queries1 * 0.3, "Cache deve reduzir queries significativamente")
        
        # Log de performance
        print(f"\nPerformance com cache:")
        print(f"Primeira requisição: {tempo1:.3f}s, {queries1} queries")
        print(f"Segunda requisição: {tempo2:.3f}s, {queries2} queries")
        print(f"Melhoria: {((tempo1 - tempo2) / tempo1 * 100):.1f}%")
    
    def test_performance_filtros_complexos(self):
        """Testa performance com filtros complexos."""
        reset_queries()
        start_time = time.time()
        
        # Aplica múltiplos filtros
        response = self.client.get('/api/clientes/', {
            'page': 1,
            'page_size': 25,
            'nome': 'Cliente',
            'tipo': 'empresa',
            'ativo': True,
            'ordenar_por': 'nome',
            'ordem': 'asc'
        })
        
        tempo_resposta = time.time() - start_time
        num_queries = len(connection.queries)
        
        # Validações
        self.assertLess(tempo_resposta, 1.5, "Filtros complexos devem responder em menos de 1.5s")
        self.assertLess(num_queries, 15, "Filtros complexos não devem gerar muitas queries")
        self.assertEqual(response.status_code, 200)
        
        # Log de performance
        print(f"\nPerformance com filtros complexos:")
        print(f"Tempo: {tempo_resposta:.3f}s")
        print(f"Queries: {num_queries}")
        print(f"Filtros aplicados: nome, tipo, ativo, ordenação")
    
    def test_performance_paginacao_grande(self):
        """Testa performance com paginação grande."""
        reset_queries()
        start_time = time.time()
        
        # Acessa página do meio
        response = self.client.get('/api/clientes/', {
            'page': 5,
            'page_size': 20
        })
        
        tempo_resposta = time.time() - start_time
        num_queries = len(connection.queries)
        
        # Validações
        self.assertLess(tempo_resposta, 1.0, "Paginação grande deve ser rápida")
        self.assertLess(num_queries, 10, "Paginação não deve gerar muitas queries")
        self.assertEqual(response.status_code, 200)
        
        # Log de performance
        print(f"\nPerformance com paginação grande:")
        print(f"Tempo: {tempo_resposta:.3f}s")
        print(f"Queries: {num_queries}")
        print(f"Página: 5, Tamanho: 20")
    
    def test_performance_ordenacao(self):
        """Testa performance com diferentes ordenações."""
        ordenacoes = ['nome', 'uc', 'data_criacao', 'email']
        
        for ordenacao in ordenacoes:
            reset_queries()
            start_time = time.time()
            
            response = self.client.get('/api/clientes/', {
                'page': 1,
                'page_size': 50,
                'ordenar_por': ordenacao,
                'ordem': 'asc'
            })
            
            tempo_resposta = time.time() - start_time
            num_queries = len(connection.queries)
            
            # Validações
            self.assertLess(tempo_resposta, 1.0, f"Ordenação por {ordenacao} deve ser rápida")
            self.assertLess(num_queries, 10, f"Ordenação por {ordenacao} não deve gerar muitas queries")
            
            # Log de performance
            print(f"\nOrdenação por {ordenacao}: {tempo_resposta:.3f}s, {num_queries} queries")
    
    def test_cache_invalidation(self):
        """Testa invalidação de cache quando dados mudam."""
        # Primeira requisição (cria cache)
        response1 = self.client.get('/api/clientes/', {'page': 1, 'page_size': 10})
        
        # Modifica dados
        cliente = Cliente.objects.first()
        cliente.user.first_name = "Nome Modificado"
        cliente.user.save()
        
        # Segunda requisição (deve invalidar cache)
        response2 = self.client.get('/api/clientes/', {'page': 1, 'page_size': 10})
        
        # Validações
        self.assertNotEqual(response1.json(), response2.json(), "Cache deve ser invalidado")
        
        print(f"\nCache invalidation: OK")
    
    def test_memory_usage(self):
        """Testa uso de memória durante consultas."""
        import psutil
        import os
        
        process = psutil.Process(os.getpid())
        memory_before = process.memory_info().rss / 1024 / 1024  # MB
        
        # Faz múltiplas consultas
        for i in range(10):
            self.client.get('/api/clientes/', {
                'page': i + 1,
                'page_size': 10
            })
        
        memory_after = process.memory_info().rss / 1024 / 1024  # MB
        memory_increase = memory_after - memory_before
        
        # Validações
        self.assertLess(memory_increase, 50, "Aumento de memória deve ser menor que 50MB")
        
        print(f"\nUso de memória:")
        print(f"Antes: {memory_before:.1f} MB")
        print(f"Depois: {memory_after:.1f} MB")
        print(f"Aumento: {memory_increase:.1f} MB")
    
    def test_concurrent_requests(self):
        """Testa performance com requisições concorrentes."""
        import threading
        import queue
        
        results = queue.Queue()
        
        def make_request(thread_id):
            """Faz requisição em thread separada."""
            start_time = time.time()
            
            response = self.client.get('/api/clientes/', {
                'page': 1,
                'page_size': 25
            })
            
            end_time = time.time()
            results.put({
                'thread_id': thread_id,
                'tempo': end_time - start_time,
                'status': response.status_code
            })
        
        # Cria múltiplas threads
        threads = []
        for i in range(5):
            thread = threading.Thread(target=make_request, args=(i,))
            threads.append(thread)
            thread.start()
        
        # Aguarda todas as threads
        for thread in threads:
            thread.join()
        
        # Coleta resultados
        tempos = []
        while not results.empty():
            result = results.get()
            tempos.append(result['tempo'])
            self.assertEqual(result['status'], 200, "Todas as requisições devem ter sucesso")
        
        # Validações
        tempo_medio = sum(tempos) / len(tempos)
        self.assertLess(tempo_medio, 1.0, "Tempo médio deve ser menor que 1 segundo")
        
        print(f"\nRequisições concorrentes:")
        print(f"Threads: 5")
        print(f"Tempo médio: {tempo_medio:.3f}s")
        print(f"Tempos individuais: {[f'{t:.3f}s' for t in tempos]}")

class CachePerformanceTestCase(TestCase):
    """Testes específicos para performance do cache."""
    
    def setUp(self):
        """Configuração para testes de cache."""
        cache.clear()
    
    def test_cache_key_generation(self):
        """Testa geração de chaves de cache."""
        from usuarios.api import _generate_cache_key
        
        # Testa diferentes combinações de filtros
        key1 = _generate_cache_key(1, page=1, page_size=10)
        key2 = _generate_cache_key(1, page=1, page_size=10)
        key3 = _generate_cache_key(1, page=2, page_size=10)
        
        # Validações
        self.assertEqual(key1, key2, "Chaves idênticas devem ser iguais")
        self.assertNotEqual(key1, key3, "Chaves diferentes devem ser diferentes")
        
        print(f"\nGeração de chaves de cache: OK")
    
    def test_cache_ttl(self):
        """Testa TTL (Time To Live) do cache."""
        from usuarios.api import CACHE_TTL_CLIENTES
        
        # Define valor no cache
        cache.set('test_key', 'test_value', CACHE_TTL_CLIENTES)
        
        # Verifica se está no cache
        value = cache.get('test_key')
        self.assertEqual(value, 'test_value', "Valor deve estar no cache")
        
        print(f"\nTTL do cache: {CACHE_TTL_CLIENTES}s - OK")

if __name__ == '__main__':
    # Executa testes com output detalhado
    import unittest
    unittest.main(verbosity=2)
