from django.db import models
from distribuidoras.models import Distribuidora
from typing import List
from django.shortcuts import get_object_or_404
from django.apps import apps
from decimal import Decimal
from django.core.exceptions import ValidationError
from django.db.models import Count, Avg
from django.core.cache import cache

class Usinas(models.Model):
    nome = models.CharField(max_length=50, db_index=True)
    uc = models.CharField(max_length=100, blank=True, unique=True, db_index=True)
    choices_fonte = (('SL', 'Solar'), ('BG', 'Biogás'))
    potencia = models.CharField(default=0, max_length=20, db_index=True)
    geracao_media = models.DecimalField(default=0, max_digits=10, decimal_places=3, db_index=True)
    fonte = models.CharField(max_length=2, choices=choices_fonte, db_index=True)
    data_contrato = models.DateField(db_index=True)
    vencimento_contrato = models.DateField(db_index=True)     
    imposto = models.CharField(default=0, max_length=20)
    desconto_gestao = models.CharField(default=0, max_length=20)
    ponta = models.BooleanField(default=False, db_index=True)
    status = models.BooleanField(default=True, db_index=True)
    consumidores_exclusivos = models.BooleanField(default=False, db_index=True)    
    distribuidora = models.ForeignKey(Distribuidora, on_delete=models.DO_NOTHING, db_index=True)
    cliente = models.ForeignKey('usuarios.Cliente', on_delete=models.SET_NULL, null=True, db_index=True)
    gerador = models.ForeignKey('usuarios.Gerador', on_delete=models.SET_NULL, null=True, blank=True, db_index=True)
    organizacao = models.ForeignKey(
        'usuarios.Organizacao', 
        on_delete=models.CASCADE, 
        db_index=True,
        help_text="Organização à qual a usina pertence"
    )
    created_at = models.DateTimeField(auto_now_add=True, help_text="Data e hora de criação da usina")
    updated_at = models.DateTimeField(auto_now=True, help_text="Data e hora da última atualização da usina")

    class Meta:
        app_label = "usinas"
        indexes = [
            models.Index(fields=['nome']),
            models.Index(fields=['uc']),
            models.Index(fields=['status']),
            models.Index(fields=['fonte']),
            models.Index(fields=['cliente']),
            models.Index(fields=['distribuidora']),
            models.Index(fields=['gerador']),
            models.Index(fields=['data_contrato']),
            models.Index(fields=['vencimento_contrato']),
            models.Index(fields=['potencia']),
            models.Index(fields=['geracao_media']),
            models.Index(fields=['ponta']),
            models.Index(fields=['consumidores_exclusivos']),
            # Índices compostos para consultas comuns
            models.Index(fields=['cliente', 'distribuidora']),
            models.Index(fields=['cliente', 'status']),
            models.Index(fields=['gerador', 'status']),
            models.Index(fields=['fonte', 'status']),
            models.Index(fields=['data_contrato', 'status']),
            models.Index(fields=['vencimento_contrato', 'status']),
            # Índices para organização
            models.Index(fields=['organizacao']),
            models.Index(fields=['cliente', 'organizacao']),
        ]
        
    def __str__(self):
        return self.nome

    def get_fonte_display(self):
        return dict(self.choices_fonte).get(self.fonte)
    
    @classmethod
    def get_ids_usinas(
        cls, cliente_id: int, distribuidora_id: int
    ) -> List[int]:
        
        # Cache key para otimizar consultas repetidas
        cache_key = f"usinas_ids_{cliente_id}_{distribuidora_id}"
        cached_result = cache.get(cache_key)
        if cached_result is not None:
            return cached_result
        
        Cliente = apps.get_model("usuarios", "Cliente")
        cliente = get_object_or_404(Cliente, user_id=cliente_id)
        distribuidora = get_object_or_404(Distribuidora, id=distribuidora_id)

        usinas_ids: List[int] = list(
            cls.objects.filter(cliente=cliente, distribuidora=distribuidora)
            .values_list("id", flat=True)
        )
        
        # Salvar no cache por 1 hora
        cache.set(cache_key, usinas_ids, 3600)
        
        return usinas_ids

    @classmethod
    def get_imposto(cls, usina_id: int) -> Decimal:
        """
        Retorna o imposto da usina como um Decimal percentual (ex: 10% vira 0.10).
        
        Args:
            usina_id (int): ID da usina.

        Returns:
            Decimal: Valor do imposto convertido para percentual.
        """
        # Cache para melhorar performance
        cache_key = f"usina_imposto_{usina_id}"
        cached_result = cache.get(cache_key)
        if cached_result is not None:
            return cached_result
            
        try:
            usina = cls.objects.only('imposto').get(id=usina_id)
            result = Decimal(usina.imposto) / Decimal(100.0)
            # Cache por 1 hora
            cache.set(cache_key, result, 3600)
            return result
        except (cls.DoesNotExist, ValueError, TypeError, ValidationError):
            return Decimal(0)  # Retorna 0 se houver erro
        
    @classmethod
    def get_desconto_gestao(cls, uc: str) -> Decimal:
        """
        Retorna o desconto de gestão da usina como um Decimal percentual (ex: 5% vira 0.05).

        Args:
            uc (str): UC da usina.

        Returns:
            Decimal: Valor do desconto de gestão
        """
        # Cache para melhorar performance
        cache_key = f"usina_desconto_{uc}"
        cached_result = cache.get(cache_key)
        if cached_result is not None:
            return cached_result
            
        try:
            usina = cls.objects.only('desconto_gestao').get(uc=uc)
            desconto_gestao = Decimal(usina.desconto_gestao)
            desconto_gestao_percentual = desconto_gestao / Decimal(100.0)

            # Cache por 1 hora
            cache.set(cache_key, desconto_gestao_percentual, 3600)
            return desconto_gestao_percentual

        except cls.DoesNotExist:
            return Decimal(0)
        except (ValueError, TypeError, ValidationError) as e:
            return Decimal(0)

    @classmethod
    def set_geracao_media(cls, cliente_id: int, distribuidora_id: int):
        """
        Atualiza o campo 'geracao_media' das usinas ativas que possuam pelo menos 12 relatórios mensais,
        usando a média do campo 'injetada' presente em RelatorioMensal.
        Se não houver 12 relatórios, mantém o valor atual do campo geracao_media.
        Retorna uma lista de dicionários com o ID, nome e geração considerada.
        """

        from relatorios.models import RelatorioMensal
        from decimal import Decimal
        
        # 1. Obter o queryset de usinas ativas
        usinas = cls.objects.filter(
            cliente_id=cliente_id, 
            distribuidora_id=distribuidora_id,
            status=True
        ).select_related('cliente__user')

        # 2. Iterar e processar cada usina
        usinas_atualizadas = []     
        resultado = []

        for usina in usinas:
            # Calcular total de relatórios e média diretamente
            relatorios = RelatorioMensal.objects.filter(usina=usina)
            total_rel = relatorios.count()
            
            if total_rel >= 12:
                # Calcular média apenas dos últimos 12 meses
                # Ordenar por referência (mais recente primeiro) e pegar os últimos 12
                relatorios_ultimos_12 = relatorios.order_by('-referencia')[:12]
                
                # Calcular média dos últimos 12 meses
                media_injetada = relatorios_ultimos_12.aggregate(media=Avg('injetada'))['media']
                
                if media_injetada is not None:
                    # Converter para Decimal se necessário
                    if isinstance(media_injetada, (int, float)):
                        media_injetada_decimal = Decimal(str(media_injetada))
                    else:
                        media_injetada_decimal = media_injetada
                    
                    usina.geracao_media = media_injetada_decimal
                    usinas_atualizadas.append(usina)

            resultado.append({
                "id": usina.id,
                "uc": usina.uc,
                "nome": usina.nome,
                "injecao_media": float(usina.geracao_media)
            })

        # 3. Atualizar o banco
        if usinas_atualizadas:
            try:
                cls.objects.bulk_update(usinas_atualizadas, ['geracao_media'], batch_size=100)
            except Exception:
                # Fallback: atualizar uma por uma
                for usina in usinas_atualizadas:
                    try:
                        usina.save(update_fields=['geracao_media'])
                    except Exception:
                        # Última tentativa: update() direto no queryset
                        cls.objects.filter(id=usina.id).update(geracao_media=usina.geracao_media)

        # Limpar cache relacionado
        cache_pattern = f"usinas_ids_{cliente_id}_{distribuidora_id}"
        cache.delete(cache_pattern)
        
        return resultado