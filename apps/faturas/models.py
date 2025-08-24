from django.db import models
from usuarios.models import UnidadeConsumidora,Cliente
from django.core.exceptions import ValidationError
from usinas.models import Usinas
from distribuidoras.models import Distribuidora,Cliente_Distribuidora
from typing import Optional, Union
from typing import List,Dict
from django.shortcuts import get_object_or_404
from collections import defaultdict, Counter
from decimal import Decimal
from django.db.models import Q, Sum, Count, Avg, Min
from typing import List, Dict
from datetime import date
from datetime import datetime
import os

class Fatura(models.Model):
    class TipoFatura(models.TextChoices):
        CONSUMO = 'consumo', 'Consumo'
        GERACAO = 'geracao', 'Geração'

    uc: str = models.CharField(max_length=50)
    referencia: models.DateField = models.DateField(null=True, blank=True)
    tipo_fatura: str = models.CharField(
        max_length=10, choices=TipoFatura.choices, default=TipoFatura.CONSUMO
    )
    unidade_consumidora: Optional[UnidadeConsumidora] = models.ForeignKey(
        UnidadeConsumidora, on_delete=models.CASCADE, related_name='faturas_consumo', blank=True, null=True
    )
    usina: Optional[Usinas] = models.ForeignKey(
        Usinas, on_delete=models.CASCADE, related_name='faturas_geracao', blank=True, null=True
    )
    distribuidora: Distribuidora = models.ForeignKey(
        Distribuidora, on_delete=models.CASCADE, related_name='faturas'
    )
    numero_nota: str= models.CharField(max_length=255, null=True, blank=True)
    serie: str = models.CharField(max_length=255, null=True, blank=True)
    data_leitura_anterior: str = models.DateField(null=True, blank=True)
    data_leitura_atual: str = models.DateField(null=True, blank=True)
    dias_faturados: int = models.IntegerField(null=True, blank=True)
    vencimento = models.DateField(null=True, blank=True)
    valor_total: float = models.DecimalField(max_digits=10, decimal_places=2)

    def __str__(self) -> str:
        associado = self.unidade_consumidora or self.usina
        return f"Fatura {self.numero_nota} - {associado}"
    
    def clean(self):
        super().clean()
        if self.tipo_fatura == self.TipoFatura.CONSUMO and not self.unidade_consumidora:
            raise ValueError("Faturas de consumo devem estar associadas a uma unidade consumidora.")
        if self.tipo_fatura == self.TipoFatura.GERACAO and not self.usina:
            raise ValueError("Faturas de geração devem estar associadas a uma usina.")
        if self.unidade_consumidora and self.usina:
            raise ValueError("Uma fatura não pode estar associada a ambas unidade consumidora e usina.")
        
   
    @classmethod
    def soma_valores_usinas(cls, distribuidora_id, cliente_id=None, referencia=None):
        query = cls.objects.filter(tipo_fatura=cls.TipoFatura.GERACAO, distribuidora_id=distribuidora_id)
        
        if cliente_id:
            query = query.filter(usina__cliente=cliente_id)
        
        if referencia:
            query = query.filter(referencia=referencia)
        
        return query.aggregate(Sum('valor_total'))['valor_total__sum'] or 0
    
    @classmethod
    def count_faturas_geracao(cls, distribuidora_id, cliente_id=None, referencia=None):
        qs = cls.objects.filter(
            tipo_fatura=cls.TipoFatura.GERACAO,
            distribuidora_id=distribuidora_id
        )
        if cliente_id:
            qs = qs.filter(usina__cliente_id=cliente_id)
        if referencia:
            qs = qs.filter(referencia=referencia)
        return qs.aggregate(count_uc=Count('uc', distinct=True))['count_uc'] or 0

    @classmethod
    def count_faturas_consumo(cls, distribuidora_id, cliente_id=None, referencia=None):
        qs = cls.objects.filter(
            tipo_fatura=cls.TipoFatura.CONSUMO,
            distribuidora_id=distribuidora_id,
            unidade_consumidora__concorrente=False,
            unidade_consumidora__user__is_active=True
        )
        if cliente_id:
            qs = qs.filter(unidade_consumidora__cliente_id=cliente_id)
        if referencia:
            qs = qs.filter(referencia=referencia)

        return qs.aggregate(count_uc=Count('uc', distinct=True))['count_uc'] or 0
    
    @classmethod
    def referencias_por_distribuidora(
        cls, cliente_id: int, distribuidora_id: int
    ) -> List[str]:
        """
        Retorna uma lista de referências únicas associadas a uma distribuidora específica
        e pertencentes às unidades consumidoras de um determinado cliente.

        Args:
            cliente_id (int): O ID do cliente cujas unidades consumidoras devem ser consultadas.
            distribuidora_id (int): O ID da distribuidora para a qual as referências devem ser buscadas.

        Returns:
            List[str]: Uma lista de referências ordenadas em ordem decrescente (mais recentes primeiro).
        
        Raises:
            Http404: Se o cliente ou a distribuidora não forem encontrados.
        """
        
        cliente: Cliente = get_object_or_404(Cliente, user_id=cliente_id)
        distribuidora: Distribuidora = get_object_or_404(Distribuidora, id=distribuidora_id)

        referencias: List[str] = list(
            cls.objects.filter(
                distribuidora=distribuidora,
                unidade_consumidora__cliente=cliente
            ).values_list('referencia', flat=True)
        )

        return sorted(set(referencias), reverse=True)

    @classmethod
    def remover_duplicadas_marco_2025(cls):
        """
        Remove faturas duplicadas da distribuidora_id=2 para março de 2025,
        mantendo apenas a fatura mais recente para cada combinação de uc, referencia e tipo_fatura.
        
        Returns:
            int: Quantidade de faturas removidas.
        """
        from django.db.models import Count, Min
        from django.db import transaction
        
        # Encontra combinações que têm duplicatas
        duplicadas = cls.objects.filter(
            distribuidora_id=2,
            referencia__year=2025,
            referencia__month=6
        ).values('uc', 'referencia', 'tipo_fatura').annotate(
            count=Count('id')
        ).filter(count__gt=1)
        
        contador_removidas = 0
        
        with transaction.atomic():
            # Para cada grupo com duplicatas, identifica a fatura mais antiga para manter
            for item in duplicadas:
                faturas_grupo = cls.objects.filter(
                    distribuidora_id=2,
                    uc=item['uc'],
                    referencia=item['referencia'],
                    tipo_fatura=item['tipo_fatura']
                )
                
                # Pega o ID mais baixo (geralmente o mais antigo)
                id_manter = faturas_grupo.aggregate(Min('id'))['id__min']
                
                # Exclui todas as outras faturas do grupo
                faturas_para_excluir = faturas_grupo.exclude(id=id_manter)
                total_excluidas = faturas_para_excluir.count()
                faturas_para_excluir.delete()
                
                contador_removidas += total_excluidas
                
        return contador_removidas

class Leitura(models.Model):
    fatura: 'Fatura' = models.ForeignKey('Fatura', on_delete=models.CASCADE, related_name='leituras')
    leitura_anterior: float = models.DecimalField(max_digits=10, decimal_places=2)
    leitura_atual: float = models.DecimalField(max_digits=10, decimal_places=2)
    consumo_ponta_kwh: float = models.DecimalField(max_digits=10, decimal_places=2, verbose_name="Consumo Ponta (kWh)")
    consumo_fora_ponta_kwh: float = models.DecimalField(max_digits=10, decimal_places=2, verbose_name="Consumo Fora Ponta (kWh)")
    demanda_medida: float = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    demanda_faturada: float = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)

    class Meta:
        verbose_name = "Leitura"
        verbose_name_plural = "Leituras"

    def __str__(self) -> str:
        return f" Consumo {self.consumo_fora_ponta_kwh} kWh"

class ConsumoFaturado(models.Model):
    fatura: Fatura = models.ForeignKey(Fatura, on_delete=models.CASCADE, related_name='consumos_faturados')
    tipo_consumo: str = models.CharField(max_length=255)  # TE, TUSD
    quantidade_kwh: float = models.DecimalField(max_digits=10, decimal_places=4)
    tarifa_unitaria: float = models.DecimalField(max_digits=10, decimal_places=4)
    valor_total: float = models.DecimalField(max_digits=15, decimal_places=2)

    @classmethod
    def somar_consumo_por_referencia(
        cls,
        distribuidora_id: int = None,
        cliente_id: int = None,
        referencia: date = None
    ) -> List[Dict[str, object]]:
        """
        Retorna uma lista de dicionários, onde cada dicionário contém:
          - 'referencia': data da referência (YYYY-MM-DD)
          - 'soma_consumo': soma de kWh, seguindo as regras:
            1) Só soma se tipo_consumo contiver 'consumo' (case-insensitive).
            2) Filtra para faturas cuja unidade consumidora seja `concorrente=False`.
            3) Se a fatura tiver só um tipo repetido (ex.: "ENERGIA ELET CONSUMO" várias vezes), soma tudo.
            4) Se a fatura tiver TUSD e TE, prioriza TE. Senão, soma TUSD.
        
        Filtros opcionais:
          - distribuidora_id
          - cliente_id (via fatura__unidade_consumidora__cliente_id)
          - referencia (data exata)
        """
        # 1. Base da query:
        #    - faturas do tipo CONSUMO
        #    - tipo_consumo contendo 'consumo' (ignora maiúsc./minúsc.)
        #    - unidade_consumidora concorrente=False
        qs = cls.objects.select_related(
            'fatura',
            'fatura__unidade_consumidora', 
            'fatura__unidade_consumidora__cliente',
            'fatura__distribuidora'
        ).filter(
            fatura__tipo_fatura=Fatura.TipoFatura.CONSUMO,
            tipo_consumo__icontains='consumo',
            fatura__unidade_consumidora__concorrente=False
        )

        # 2. Filtros opcionais
        if distribuidora_id:
            qs = qs.filter(fatura__distribuidora_id=distribuidora_id)
        if cliente_id:
            qs = qs.filter(fatura__unidade_consumidora__cliente_id=cliente_id)
        if referencia:
            qs = qs.filter(fatura__referencia=referencia)

        # 3. Organiza dados: {data_referencia: {fatura_id: [ConsumoFaturado, ...]}}
        referencias_dict = defaultdict(lambda: defaultdict(list))
        for item in qs.select_related('fatura'):
            data_ref = item.fatura.referencia
            fatura_id = item.fatura_id
            referencias_dict[data_ref][fatura_id].append(item)

        # 4. Itera para cada referência → agrupa por fatura → aplica a regra TE/TUSD (priorizando TE)
        resultado = []
        for data_ref, faturas_dict in referencias_dict.items():
            soma_referencia = Decimal('0')

            for fatura_id, consumos in faturas_dict.items():
                # Normaliza tipos para uppercase e cria um conjunto
                tipos_distintos = {c.tipo_consumo.upper() for c in consumos}
                
                if len(tipos_distintos) == 1:
                    # Se houver apenas um tipo de consumo, soma tudo
                    soma_fatura = sum(c.quantidade_kwh for c in consumos)
                else:
                    # Se houver mais de um tipo distinto:
                    # Prioriza TE se existir algum registro de TE
                    if any("TE" in t for t in tipos_distintos):
                        soma_fatura = sum(c.quantidade_kwh for c in consumos if "TE" in c.tipo_consumo.upper())
                    else:
                        # Se não houver TE, soma os valores de TUSD
                        soma_fatura = sum(c.quantidade_kwh for c in consumos if "TUSD" in c.tipo_consumo.upper())

                soma_referencia += soma_fatura

            resultado.append({
                "referencia": data_ref,
                "soma_consumo": soma_referencia
            })

        # 5. Ordena por referência e retorna
        return sorted(resultado, key=lambda x: x["referencia"])

    @classmethod
    def consumo_por_unidade(
        cls,
        distribuidora_id: int = None,
        cliente_id: int = None,
        referencia: date = None,
        concorrente: bool = None
    ) -> List[Dict[str, object]]:
        """
        Retorna uma lista de dicionários com a soma do consumo por unidade consumidora e referência,
        priorizando TE sobre TUSD, com opção de filtrar unidades concorrentes ou não.

        Args:
            distribuidora_id (int, optional): ID da distribuidora para filtrar.
            cliente_id (int, optional): ID do cliente para filtrar.
            referencia (date, optional): Data de referência para filtrar.
            concorrente (bool, optional): Se True, considera apenas unidades consumidoras concorrentes.
                                          Se False, considera apenas unidades não concorrentes.
                                          Se None, não aplica o filtro de concorrência.

        Returns:
            List[Dict[str, object]]: Lista contendo UC e a soma do consumo.
        """

        # 1. Base da query com filtros obrigatórios
        qs = cls.objects.select_related(
            'fatura', 
            'fatura__unidade_consumidora', 
            'fatura__unidade_consumidora__user',
            'fatura__unidade_consumidora__cliente'
        ).filter(
            fatura__tipo_fatura=Fatura.TipoFatura.CONSUMO,
            tipo_consumo__icontains="consumo"
        )

        # 2. Aplicação de filtros opcionais
        if distribuidora_id:
            qs = qs.filter(fatura__distribuidora_id=distribuidora_id)
        if cliente_id:
            qs = qs.filter(fatura__unidade_consumidora__cliente_id=cliente_id)
        if referencia:
            qs = qs.filter(fatura__referencia=referencia)
        if concorrente is not None:
            qs = qs.filter(fatura__unidade_consumidora__concorrente=concorrente)

        # 3. Estrutura para armazenar os dados {referencia: {unidade_consumidora: {fatura_id: [consumos...]}}}
        referencias_dict = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))

        # 4. Agrupa os consumos por referência, unidade consumidora e fatura
        for item in qs.select_related("fatura", "fatura__unidade_consumidora"):
            data_ref = item.fatura.referencia
            uc = item.fatura.unidade_consumidora.user.username
            fatura_id = item.fatura_id

            referencias_dict[data_ref][uc][fatura_id].append(item)

        # 5. Aplicação das regras de soma de consumo
        resultado = []
        for data_ref, unidades in referencias_dict.items():
            for uc, faturas in unidades.items():
                soma_consumo = Decimal("0")

                for fatura_id, consumos in faturas.items():
                    tipos_distintos = {c.tipo_consumo.upper() for c in consumos}

                    if len(tipos_distintos) == 1:
                        # Se houver apenas um tipo de consumo, soma tudo
                        soma_fatura = sum(c.quantidade_kwh for c in consumos)
                    else:
                        # Se houver TE e TUSD, priorizar TE
                        if any("TE" in t for t in tipos_distintos):
                            soma_fatura = sum(c.quantidade_kwh for c in consumos if "TE" in c.tipo_consumo.upper())
                        else:
                            # Se não houver TE, mas houver TUSD, soma apenas TUSD
                            soma_fatura = sum(c.quantidade_kwh for c in consumos if "TUSD" in c.tipo_consumo.upper())

                    soma_consumo += soma_fatura

                resultado.append({
                    "unidade_consumidora": uc,
                    "concorrente": any(c.fatura.unidade_consumidora.concorrente for c in consumos),  # Indica se a UC é concorrente
                    "soma_consumo": float(soma_consumo),  # Convertendo para float para JSON
                })

        # 6. Ordenação por unidade consumidora
        return sorted(resultado, key=lambda x: x["unidade_consumidora"])

class EnergiaCompensada(models.Model):
    fatura: Fatura = models.ForeignKey(Fatura, on_delete=models.CASCADE, related_name='energias_compensadas')
    tipo_compensacao: str = models.CharField(max_length=255)  # TE, TUSD, MPT, OPT
    quantidade_kwh: float = models.DecimalField(max_digits=10, decimal_places=4)
    tarifa_unitaria: float = models.DecimalField(max_digits=10, decimal_places=4)
    valor_total: float = models.DecimalField(max_digits=15, decimal_places=2)

    @classmethod
    def media_compensacao(cls, unidade_ids):
        # 1. Seleciona apenas unidades com mais de 2 faturas
        unidades_validas = (
            Fatura.objects
            .filter(unidade_consumidora_id__in=unidade_ids)
            .values('unidade_consumidora_id')
            .annotate(total=Count('id'))
            .filter(total__gt=12)
            .values_list('unidade_consumidora_id', flat=True)
        )

        # 2. Calcula a média apenas para essas unidades válidas e compensações contendo 'te'
        # Otimizar com select_related
        medias = (
            cls.objects
            .select_related('fatura', 'fatura__unidade_consumidora')
            .filter(
                fatura__unidade_consumidora_id__in=unidades_validas,
                tipo_compensacao__icontains="te"
            )
            .values('fatura__unidade_consumidora_id')
            .annotate(avg_kwh=Avg('quantidade_kwh'))
        )

        return {
            item['fatura__unidade_consumidora_id']: float(item['avg_kwh'])
            for item in medias if item['avg_kwh'] is not None
        }

    @classmethod
    def get_total_energia_compensada(
        cls, cliente_id: int, distribuidora_id: int, referencia: str
    ) -> float:
        """
        Retorna a soma total da energia compensada TE (Tarifa de Energia),
        filtrando pelo nome da categoria dentro do campo tipo_compensacao,
        apenas para faturas do tipo consumo e unidades consumidoras que não são concorrentes.

        Args:
            cliente_id (int): ID do cliente.
            distribuidora_id (int): ID da distribuidora.
            referencia (str): Mês/Ano da fatura no formato MMYYYY.

        Returns:
            float: Soma total da energia compensada de TE.
        """
        
        cliente = Cliente.objects.filter(user_id=cliente_id).first()
        distribuidora = Distribuidora.objects.filter(id=distribuidora_id).first()

        referencias_ajuste = os.getenv('REFERENCIAS_AJUSTE_MARCO', '').split(',')
        
        # Verifica se as variáveis de ambiente existem antes de fazer a conversão
        cliente_marco_id = os.getenv('CLIENTE_MARCO_ID')
        celesc_id = os.getenv('CELESC_ID')
        
        if (cliente_marco_id and celesc_id and 
            cliente_id == int(cliente_marco_id) and 
            distribuidora and 
            distribuidora.id == int(celesc_id) and 
            referencia in referencias_ajuste):
            if isinstance(referencia, str):
                referencia_dt = datetime.strptime(referencia, '%Y-%m-%d')
            else:
                referencia_dt = referencia
            
            # Formata a data para buscar a variável de ambiente
            data_key = referencia_dt.strftime('%Y_%m')
            env_key = f'AJUSTE_COMPENSADO_MARCO_{data_key}'
            valor_ajuste = os.getenv(env_key)
            
            if valor_ajuste:
                return Decimal(valor_ajuste)
            else:
                return Decimal('0')

        if not cliente or not distribuidora:
            return 0.0  # Retorna 0 se cliente ou distribuidora não existirem

        # Filtra apenas por cliente, distribuidora e referência
        queryset = cls.objects.select_related(
            'fatura',
            'fatura__unidade_consumidora',
            'fatura__unidade_consumidora__cliente',
            'fatura__distribuidora'
        ).filter(
            fatura__unidade_consumidora__cliente=cliente,
            fatura__distribuidora=distribuidora,
            fatura__referencia=referencia,
            fatura__tipo_fatura=Fatura.TipoFatura.CONSUMO,  # Filtro para faturas do tipo consumo
            fatura__unidade_consumidora__concorrente=False  # Filtro para unidades consumidoras que não são concorrentes
        )

        queryset = queryset.filter(Q(tipo_compensacao__icontains="Te"))

        # Faz a agregação para somar os valores
        total_energia_te = queryset.aggregate(total=Sum("quantidade_kwh"))["total"]

        return total_energia_te or 0.0

    @classmethod
    def get_credito_compensado_por_uc(
        cls, cliente_id: int, distribuidora_id: int, referencia: str, concorrente: bool = None
    ) -> List[Dict[str, object]]:
        """
        Retorna a soma total da energia compensada TE (Tarifa de Energia) por unidade consumidora (UC),
        filtrando pelo nome da categoria dentro do campo tipo_compensacao,
        apenas para faturas do tipo consumo. O usuário pode escolher se quer incluir concorrentes.

        Args:
            cliente_id (int): ID do cliente.
            distribuidora_id (int): ID da distribuidora.
            referencia (str): Mês/Ano da fatura no formato MMYYYY.
            concorrente (bool, optional): Se True, filtra apenas unidades consumidoras concorrentes.
                                          Se False, filtra apenas unidades não concorrentes.
                                          Se None, não aplica filtro.

        Returns:
            List[Dict[str, object]]: Lista contendo UC, concorrente e a soma da energia compensada de TE.
        """

        # Verifica se o cliente e a distribuidora existem
        cliente = Cliente.objects.filter(user_id=cliente_id).first()
        # Buscar a distribuidora diretamente pelo ID
        distribuidora = Distribuidora.objects.filter(id=distribuidora_id).first()

        if not cliente or not distribuidora:
            return []  # Retorna lista vazia se cliente ou distribuidora não existirem

        # Filtra as faturas do cliente para a distribuidora e referência específica
        queryset = cls.objects.select_related(
            'fatura',
            'fatura__unidade_consumidora',
            'fatura__unidade_consumidora__user',
            'fatura__unidade_consumidora__cliente',
            'fatura__distribuidora'
        ).filter(
            fatura__unidade_consumidora__cliente=cliente,
            fatura__distribuidora=distribuidora,
            fatura__referencia=referencia,
            fatura__tipo_fatura=Fatura.TipoFatura.CONSUMO 
        )

        # Aplica filtro de concorrente se fornecido
        if concorrente is not None:
            queryset = queryset.filter(fatura__unidade_consumidora__concorrente=concorrente)

        # Filtra somente compensação TE
        queryset = queryset.filter(Q(tipo_compensacao__icontains="Te"))

        # Faz a agregação para somar os valores por unidade consumidora
        energia_te_por_uc = queryset.values(
            "fatura__unidade_consumidora__user__username",
            "fatura__unidade_consumidora__concorrente"
        ).annotate(
            total_compensado=Sum("quantidade_kwh")
        )

        # Converte o resultado para uma lista formatada
        return [
            {
                "unidade_consumidora": item["fatura__unidade_consumidora__user__username"],
                "concorrente": item["fatura__unidade_consumidora__concorrente"],
                "credito_compensado": Decimal(item["total_compensado"] or 0.0)
            }
            for item in energia_te_por_uc
        ]

    @classmethod
    def get_credito_bruto_total(cls, cliente_id: int, distribuidora_id: int, referencia: str) -> float:
        cliente = Cliente.objects.filter(user_id=cliente_id).exists()
        distribuidora_obj = Distribuidora.objects.filter(id=distribuidora_id).first()

        referencias_ajuste = os.getenv('REFERENCIAS_AJUSTE_MARCO', '').split(',')
        
        # Verifica se as variáveis de ambiente existem antes de fazer a conversão
        cliente_marco_id = os.getenv('CLIENTE_MARCO_ID')
        celesc_id = os.getenv('CELESC_ID')
        
        if (cliente_marco_id and celesc_id and 
            cliente_id == int(cliente_marco_id) and 
            distribuidora_obj and 
            distribuidora_obj.id == int(celesc_id) and 
            referencia in referencias_ajuste):
            
            if isinstance(referencia, str):
                referencia_dt = datetime.strptime(referencia, '%Y-%m-%d')
            else:
                referencia_dt = referencia
                
            # Formata a data para buscar a variável de ambiente
            data_key = referencia_dt.strftime('%Y_%m')
            env_key = f'AJUSTE_CREDITO_MARCO_{data_key}'
            valor_ajuste = os.getenv(env_key)
            
            if valor_ajuste:
                return Decimal(valor_ajuste)
            else:
                return Decimal('0')

        if not cliente or not distribuidora_obj:
            return 0.0

        faturas = Fatura.objects.filter(
            unidade_consumidora__cliente_id=cliente_id,
            distribuidora_id=distribuidora_id,
            referencia=referencia,
            tipo_fatura=Fatura.TipoFatura.CONSUMO,
            unidade_consumidora__concorrente=False
        )

        total_credito_bruto = cls.objects.filter(fatura__in=faturas).aggregate(
            total=Sum("valor_total")
        )["total"] or Decimal("0.0")

        total_bandeiras = BandeiraTarifaria.objects.filter(fatura__in=faturas).aggregate(
            total=Sum("valor_total")
        )["total"] or Decimal("0.0")

        return total_credito_bruto + total_bandeiras

    @classmethod
    def get_credito_bruto_por_uc(
        cls, cliente_id: int, distribuidora_id: int, referencia: str, concorrente: bool = None
    ) -> List[Dict[str, object]]:
        """
        Calcula o crédito bruto total por unidade consumidora (UC), somando o valor total da energia compensada
        e o valor total das bandeiras tarifárias para um cliente, distribuidora e referência.

        Args:
            cliente_id (int): ID do cliente.
            distribuidora_id (int): ID da distribuidora.
            referencia (str): Referência da fatura no formato MMYYYY.
            concorrente (bool, optional): Se True, filtra apenas unidades consumidoras concorrentes.
                                          Se False, filtra apenas unidades não concorrentes.
                                          Se None, não aplica filtro.

        Returns:
            List[Dict[str, object]]: Lista de dicionários contendo UC, concorrente e seus respectivos créditos brutos.
        """

        # Verifica se o cliente e a distribuidora existem
        cliente = Cliente.objects.filter(user_id=cliente_id).exists()
        distribuidora = Distribuidora.objects.filter(id=distribuidora_id).exists()

        if not cliente or not distribuidora:
            return []

        # Filtra faturas do cliente para a distribuidora e referência específica
        faturas = Fatura.objects.filter(
            unidade_consumidora__cliente_id=cliente_id,
            distribuidora_id=distribuidora_id,
            referencia=referencia,
            tipo_fatura=Fatura.TipoFatura.CONSUMO,
        )

        # Aplica filtro de concorrência, se fornecido
        if concorrente is not None:
            faturas = faturas.filter(unidade_consumidora__concorrente=concorrente)

        # Obtém o crédito bruto por unidade consumidora
        creditos = cls.objects.filter(fatura__in=faturas).values(
            "fatura__unidade_consumidora__user__username",
            "fatura__unidade_consumidora__concorrente"
        ).annotate(
            total_credito=Sum("valor_total")
        )

        # Obtém as bandeiras tarifárias por unidade consumidora
        bandeiras = BandeiraTarifaria.objects.filter(fatura__in=faturas).values(
            "fatura__unidade_consumidora__user__username",
            "fatura__unidade_consumidora__concorrente"
        ).annotate(
            total_bandeira=Sum("valor_total")
        )

        # Estrutura para armazenar os resultados
        credito_por_uc = defaultdict(lambda: {"credito_bruto": Decimal("0.0"), "concorrente": None})

        # Adiciona os créditos brutos
        for item in creditos:
            uc = item["fatura__unidade_consumidora__user__username"]
            credito_por_uc[uc]["credito_bruto"] += Decimal(item["total_credito"] or 0.0)
            credito_por_uc[uc]["concorrente"] = item["fatura__unidade_consumidora__concorrente"]

        # Adiciona os valores das bandeiras tarifárias
        for item in bandeiras:
            uc = item["fatura__unidade_consumidora__user__username"]
            credito_por_uc[uc]["credito_bruto"] += Decimal(item["total_bandeira"] or 0.0)
            credito_por_uc[uc]["concorrente"] = item["fatura__unidade_consumidora__concorrente"]
        
        # Retorna a lista formatada
        return [
            {
                "unidade_consumidora": uc,
                "credito_bruto": float(valor["credito_bruto"]),
                "concorrente": valor["concorrente"]
            }
            for uc, valor in credito_por_uc.items()
        ]

    @classmethod
    def get_credito_bruto_por_uc_copel(
        cls, cliente_id: int, distribuidora_id: int, referencia: Union[str, datetime, date], 
        creditos_utilizados: dict, concorrente: bool = None, usina: str = None
    ) -> List[Dict[str, object]]:
        """
        Calcula o crédito bruto total por unidade consumidora (UC), somando o valor total da energia compensada
        e o valor total das bandeiras tarifárias para um cliente, distribuidora e referência.
        Filtra apenas registros onde a UC corresponde às chaves do dicionário e a quantidade_kwh
        corresponde aos valores do dicionário.

        Args:
            cliente_id (int): ID do cliente.
            distribuidora_id (int): ID da distribuidora.
            referencia (Union[str, datetime, date]): Referência da fatura no formato YYYY-MM-DD ou objeto date/datetime.
            creditos_utilizados (dict): Dicionário onde as chaves são as UCs (strings) e os valores são 
                                      as quantidades de crédito utilizadas (Decimal).
                                      Exemplo: {'722': Decimal('0.00'), '161': Decimal('77.00'), ...}
            concorrente (bool, optional): Se True, filtra apenas unidades consumidoras concorrentes.
                                          Se False, filtra apenas unidades não concorrentes.
                                          Se None, não aplica filtro.

        Returns:
            List[Dict[str, object]]: Lista de dicionários contendo UC, concorrente e seus respectivos créditos brutos.
            
        Exemplo de retorno:
            [
                {
                    "unidade_consumidora": "12345678901",
                    "credito_bruto": 450.75,
                    "concorrente": False
                },
                {
                    "unidade_consumidora": "98765432109", 
                    "credito_bruto": 320.50,
                    "concorrente": True
                },
                {
                    "unidade_consumidora": "11122233344",
                    "credito_bruto": 680.25,
                    "concorrente": False
                }
            ]
        """

        if not Cliente.objects.filter(user_id=cliente_id).exists() or \
           not Distribuidora.objects.filter(id=distribuidora_id).exists():
            return []

        # Converte a referência para date se for datetime
        if hasattr(referencia, 'date'):
            # Se é um objeto datetime, extrai a data
            referencia_date = referencia.date()
        elif isinstance(referencia, date):
            # Se já é um objeto date, usa diretamente
            referencia_date = referencia
        elif isinstance(referencia, str):
            # Se é uma string, tenta converter para date
            try:
                # Tenta diferentes formatos
                for fmt in ["%Y-%m-%d", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M:%S.%f"]:
                    try:
                        referencia_date = datetime.strptime(referencia, fmt).date()
                        break
                    except ValueError:
                        continue
                else:
                    return []
            except Exception as e:
                return []
        else:
            # Se não é nenhum dos tipos esperados, tenta usar diretamente
            referencia_date = referencia

        # Processa a estrutura do creditos_utilizados que vem como dict com UCs como chaves e Decimal como valores
        if not creditos_utilizados:
            return []
        
        faturas_queryset = Fatura.objects.filter(
            unidade_consumidora__cliente_id=cliente_id,
            distribuidora_id=distribuidora_id,
            referencia=referencia_date,
            tipo_fatura=Fatura.TipoFatura.CONSUMO,
            unidade_consumidora__user__username__in=creditos_utilizados.keys()
        ).select_related('unidade_consumidora__user', 'unidade_consumidora')

        if concorrente is not None:
            faturas_queryset = faturas_queryset.filter(unidade_consumidora__concorrente=concorrente)

        faturas_dict = {f.id: f for f in faturas_queryset}
        
        creditos_filtrados = cls.objects.filter(
            fatura_id__in=faturas_dict.keys()
        ).select_related('fatura')
        
        # Estrutura para armazenar os resultados finais
        credito_por_uc = {}

        for credito in creditos_filtrados:
            fatura = faturas_dict[credito.fatura_id]
            uc = fatura.unidade_consumidora.user.username
            quantidade_esperada = Decimal(str(creditos_utilizados[uc]))
            quantidade_credito = Decimal(str(credito.quantidade_kwh))
            
            
            if quantidade_credito == quantidade_esperada:
                if uc not in credito_por_uc:
                    credito_por_uc[uc] = {
                        "credito_bruto": Decimal("0.0"),
                        "concorrente": fatura.unidade_consumidora.concorrente
                    }
                credito_por_uc[uc]["credito_bruto"] += credito.valor_total
            else:
                pass

        if not credito_por_uc:
            return []
        
        faturas_com_creditos = [
            fatura.id for fatura in faturas_dict.values()
            if fatura.unidade_consumidora.user.username in credito_por_uc
        ]

        if faturas_com_creditos:
            bandeiras = BandeiraTarifaria.objects.filter(
                fatura_id__in=faturas_com_creditos
            ).select_related('fatura')


            # Processa bandeiras e adiciona aos créditos existentes
            for bandeira in bandeiras:
                fatura = faturas_dict[bandeira.fatura_id]
                uc = fatura.unidade_consumidora.user.username
                if uc in credito_por_uc:
                    quantidade_credito = Decimal(str(creditos_utilizados[uc]))
                    valor_bandeira_proporcional = bandeira.preco_unitario * quantidade_credito
                    credito_por_uc[uc]["credito_bruto"] += valor_bandeira_proporcional
        
        print('credito_por_uc',credito_por_uc)
        resultado_final = [
            {
                "unidade_consumidora": uc,
                "credito_bruto": float(valor["credito_bruto"]),
                "concorrente": valor["concorrente"]
            }
            for uc, valor in credito_por_uc.items()
        ]

        return resultado_final


    @classmethod
    def get_credito_bruto_por_uc_celesc(
        cls, cliente_id: int, distribuidora_id: int, referencia: Union[str, datetime, date], 
        creditos_utilizados: dict, concorrente: bool = None, usina: str = None
    ) -> List[Dict[str, object]]:
        """
        Calcula o crédito bruto total por unidade consumidora (UC), somando o valor total da energia compensada
        e o valor total das bandeiras tarifárias para um cliente, distribuidora e referência.
        Filtra apenas registros onde a UC corresponde às chaves do dicionário e a quantidade_kwh
        corresponde aos valores do dicionário.

        Args:
            cliente_id (int): ID do cliente.
            distribuidora_id (int): ID da distribuidora.
            referencia (Union[str, datetime, date]): Referência da fatura no formato YYYY-MM-DD ou objeto date/datetime.
            creditos_utilizados (dict): Dicionário onde as chaves são as UCs (strings) e os valores são 
                                      as quantidades de crédito utilizadas (Decimal).
                                      Exemplo: {'722': Decimal('0.00'), '161': Decimal('77.00'), ...}
            concorrente (bool, optional): Se True, filtra apenas unidades consumidoras concorrentes.
                                          Se False, filtra apenas unidades não concorrentes.
                                          Se None, não aplica filtro.

        Returns:
            List[Dict[str, object]]: Lista de dicionários contendo UC, concorrente e seus respectivos créditos brutos.
            
        Exemplo de retorno:
            [
                {
                    "unidade_consumidora": "12345678901",
                    "credito_bruto": 450.75,
                    "concorrente": False
                },
                {
                    "unidade_consumidora": "98765432109", 
                    "credito_bruto": 320.50,
                    "concorrente": True
                },
                {
                    "unidade_consumidora": "11122233344",
                    "credito_bruto": 680.25,
                    "concorrente": False
                }
            ]
        """

        if not Cliente.objects.filter(user_id=cliente_id).exists() or \
           not Distribuidora.objects.filter(id=distribuidora_id).exists():
            return []

        # Converte a referência para date se for datetime
        if hasattr(referencia, 'date'):
            # Se é um objeto datetime, extrai a data
            referencia_date = referencia.date()
        elif isinstance(referencia, date):
            # Se já é um objeto date, usa diretamente
            referencia_date = referencia
        elif isinstance(referencia, str):
            # Se é uma string, tenta converter para date
            try:
                # Tenta diferentes formatos
                for fmt in ["%Y-%m-%d", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M:%S.%f"]:
                    try:
                        referencia_date = datetime.strptime(referencia, fmt).date()
                        break
                    except ValueError:
                        continue
                else:
                    return []
            except Exception as e:
                return []
        else:
            # Se não é nenhum dos tipos esperados, tenta usar diretamente
            referencia_date = referencia

        # Processa a estrutura do creditos_utilizados que vem como dict com UCs como chaves e Decimal como valores
        if not creditos_utilizados:
            return []
        
        faturas_queryset = Fatura.objects.filter(
            unidade_consumidora__cliente_id=cliente_id,
            distribuidora_id=distribuidora_id,
            referencia=referencia_date,
            tipo_fatura=Fatura.TipoFatura.CONSUMO,
            unidade_consumidora__concorrente=False,
            unidade_consumidora__user__username__in=creditos_utilizados.keys()
        ).select_related('unidade_consumidora__user', 'unidade_consumidora')

        print('faturas com creditos',usina,'----->',len(faturas_queryset))
        faturas_dict = {f.id: f for f in faturas_queryset}
        
        creditos_filtrados = cls.objects.filter(
            fatura_id__in=faturas_dict.keys()
        ).select_related('fatura')
        
        # Estrutura para armazenar os resultados finais
        credito_por_uc = {}
        # Processa créditos de energia primeiro
        for credito in creditos_filtrados:
            fatura = faturas_dict[credito.fatura_id]
            uc = fatura.unidade_consumidora.user.username
        
            if uc not in credito_por_uc:
                credito_por_uc[uc] = {
                    "credito_bruto": Decimal("0.0"),
                }
            credito_por_uc[uc]["credito_bruto"] += credito.valor_total
        
        print('credito_por_uc',credito_por_uc)
        # Processa TODAS as faturas para incluir bandeiras tarifárias
        # mesmo que não tenham créditos de energia
        todas_faturas_ids = list(faturas_dict.keys())
        
        if todas_faturas_ids:
            bandeiras = BandeiraTarifaria.objects.filter(
                fatura_id__in=todas_faturas_ids
            ).select_related('fatura')

            # Processa bandeiras e adiciona aos créditos existentes
            for bandeira in bandeiras:
                fatura = faturas_dict[bandeira.fatura_id]
                uc = fatura.unidade_consumidora.user.username
                
                # Se a UC não existe no dicionário, cria uma entrada
                if uc not in credito_por_uc:
                    credito_por_uc[uc] = {
                        "credito_bruto": Decimal("0.0"),
                        "concorrente": fatura.unidade_consumidora.concorrente
                    }
                
                credito_por_uc[uc]["credito_bruto"] += bandeira.valor_total
                
        
        
        # Só verifica se há resultados APÓS processar tanto créditos quanto bandeiras
        if not credito_por_uc:
            return []
        
        resultado_final = [
            {
                "unidade_consumidora": uc,
                "credito_bruto": float(valor["credito_bruto"]),
            }
            for uc, valor in credito_por_uc.items()
        ]

        total_credito_bruto_dict = sum(uc_data['credito_bruto'] for uc_data in credito_por_uc.values())
        print('total_credito_bruto_dict',total_credito_bruto_dict)
        
        print('--------------------------------')
        
        return resultado_final

    @classmethod
    def validacao_credito_bruto_copel(cls, cliente_id: int, distribuidora_id: int, referencia_date: date, credito_azul: dict, concorrente: bool = None):
        
        faturas_queryset = Fatura.objects.filter(
            unidade_consumidora__cliente_id=cliente_id,
            distribuidora_id=distribuidora_id,
            referencia=referencia_date,
            tipo_fatura=Fatura.TipoFatura.CONSUMO,
            unidade_consumidora__user__username__in=credito_azul.keys()
        ).select_related('unidade_consumidora__user', 'unidade_consumidora')

        if concorrente is not None:
            faturas_queryset = faturas_queryset.filter(unidade_consumidora__concorrente=concorrente)

        faturas_dict = {f.id: f for f in faturas_queryset}
        
        creditos_filtrados = cls.objects.filter(
            fatura_id__in=faturas_dict.keys()
        ).select_related('fatura')

        resultado_fatura = {}
        
        for credito in creditos_filtrados:
            uc = credito.fatura.unidade_consumidora.user.username
            quantidade_kwh = credito.quantidade_kwh
            
            if uc not in resultado_fatura:
                resultado_fatura[uc] = []
            
            resultado_fatura[uc].append(quantidade_kwh)

        
        repositorio = []
        for i in resultado_fatura.keys():
            fatura = sorted(set(x for x in resultado_fatura[i] if x != 0.0))
            azul = sorted(set(x for x in credito_azul[i] if x != 0.0))
            
            if i not in repositorio:
                repositorio.append(i)
            
            creditos_fatura = set(fatura) - set(azul)
            creditos_azul = set(azul) - set(fatura)
            
            if creditos_fatura:
                for credito in creditos_fatura:
                    credito_fatura = EnergiaCompensada.objects.filter(
                        fatura__unidade_consumidora__user__username=i,
                        fatura__referencia=referencia_date,
                        quantidade_kwh=credito,
                    )

                    for valor in credito_fatura:
                        ValidacaoCreditoFaturaCopel.objects.create(
                            cliente_id=cliente_id,
                            distribuidora_id=distribuidora_id,
                            referencia=referencia_date,
                            credito=valor
                        )
            
            if creditos_azul:
                # Buscar todos os registros do relatório azul para esta UC
                relatorio_azul = RelatorioAzul.objects.filter(
                    unidade_consumidora__user__username=i,
                    referencia=referencia_date,
                    cliente_id=cliente_id,
                    distribuidora_id=distribuidora_id
                ).values_list('credito_utilizado', 'usina')
                
                # Comparar cada crédito em azul com os créditos utilizados no relatório
                for credito in creditos_azul:
                    usinas_com_credito = []
                    for credito_utilizado, usina_id in relatorio_azul:
                        if credito_utilizado == credito:
                            # Buscar a instância de RelatorioAzul correspondente
                            relatorio_azul_instancia = RelatorioAzul.objects.filter(
                                unidade_consumidora__user__username=i,
                                referencia=referencia_date,
                                cliente_id=cliente_id,
                                distribuidora_id=distribuidora_id
                            ).first()
                            
                            # Criar o registro com a instância de RelatorioAzul
                            ValidacaoCreditoAzulCopel.objects.create(
                                cliente_id=cliente_id,
                                distribuidora_id=distribuidora_id,
                                referencia=referencia_date,
                                credito=relatorio_azul_instancia  # Instância de RelatorioAzul
                            )
                            usinas_com_credito.append(usina_id)
            
        return 
    

    @classmethod
    def validacao_credito_bruto_celesc(cls, cliente_id: int, distribuidora_id: int, referencia_date: date, credito_azul: dict, concorrente: bool = None):

        faturas_queryset = Fatura.objects.filter(
            unidade_consumidora__cliente_id=cliente_id,
            distribuidora_id=distribuidora_id,
            referencia=referencia_date,
            tipo_fatura=Fatura.TipoFatura.CONSUMO,
            unidade_consumidora__user__username__in=credito_azul.keys()
        ).select_related('unidade_consumidora__user', 'unidade_consumidora')

        if concorrente is not None:
            faturas_queryset = faturas_queryset.filter(unidade_consumidora__concorrente=concorrente)

        faturas_dict = {f.id: f for f in faturas_queryset}
        
        creditos_filtrados = cls.objects.filter(
            fatura_id__in=faturas_dict.keys(),
            tipo_compensacao__icontains="te"
        ).select_related('fatura')
        
        creditos_por_uc = {}
        for credito in creditos_filtrados:
            uc = credito.fatura.unidade_consumidora.user.username
            if uc not in creditos_por_uc:
                creditos_por_uc[uc] = []
            creditos_por_uc[uc].append(credito.quantidade_kwh)
        

        for uc in creditos_por_uc:
            total_credito = sum(creditos_por_uc[uc])
            total_credito_arredondado = Decimal(round(total_credito)) if total_credito > 0 else 0
            creditos_por_uc[uc] = [total_credito_arredondado] if total_credito_arredondado > 0 else []

        resultado_fatura = {}
        
        for credito in creditos_por_uc:
            uc = credito
            quantidade_kwh = creditos_por_uc[uc]
            
            if uc not in resultado_fatura:
                resultado_fatura[uc] = []
            
            resultado_fatura[uc].append(quantidade_kwh[0])


        repositorio = []
        for i in resultado_fatura.keys():
            fatura = sorted(set(x for x in resultado_fatura[i] if x != 0.0))
            azul = sorted(set(x for x in credito_azul[i] if x != 0.0))
            
            if i not in repositorio:
                repositorio.append(i)
            
            creditos_fatura = set(fatura) - set(azul)
            creditos_azul = set(azul) - set(fatura)

            if creditos_fatura:
                for credito in creditos_fatura:
                    credito_fatura = EnergiaCompensada.objects.filter(
                        fatura__unidade_consumidora__user__username=i,
                        fatura__referencia=referencia_date,
                        quantidade_kwh=credito,
                    )

                    for valor in credito_fatura:
                        ValidacaoCreditoFaturaCopel.objects.create(
                            cliente_id=cliente_id,
                            distribuidora_id=distribuidora_id,
                            referencia=referencia_date,
                            credito=valor
                        )
            
            if creditos_azul:
                # Buscar todos os registros do relatório azul para esta UC
                relatorio_azul = RelatorioAzul.objects.filter(
                    unidade_consumidora__user__username=i,
                    referencia=referencia_date,
                    cliente_id=cliente_id,
                    distribuidora_id=distribuidora_id
                ).values_list('credito_utilizado', 'usina')
                
                # Comparar cada crédito em azul com os créditos utilizados no relatório
                for credito in creditos_azul:
                    usinas_com_credito = []
                    for credito_utilizado, usina_id in relatorio_azul:
                        if credito_utilizado == credito:
                            # Buscar a instância de RelatorioAzul correspondente
                            relatorio_azul_instancia = RelatorioAzul.objects.filter(
                                unidade_consumidora__user__username=i,
                                referencia=referencia_date,
                                cliente_id=cliente_id,
                                distribuidora_id=distribuidora_id
                            ).first()
                            
                            # Criar o registro com a instância de RelatorioAzul
                            ValidacaoCreditoAzulCopel.objects.create(
                                cliente_id=cliente_id,
                                distribuidora_id=distribuidora_id,
                                referencia=referencia_date,
                                credito=relatorio_azul_instancia  # Instância de RelatorioAzul
                            )
                            usinas_com_credito.append(usina_id)
            
        return 


    @classmethod
    def get_resumo_compensacao_uc(
        cls, unidade_consumidora_id: int, distribuidora_id: int, referencia: str
    ) -> dict:
        """
        Retorna um resumo da compensação de energia TE para uma unidade consumidora específica,
        incluindo kWh compensado, valor compensado, valor da fatura e percentual de economia.
        A lógica é idêntica ao método get_credito_compensado_por_uc, considerando apenas TE.
        """
        from decimal import Decimal
        from django.db.models import Sum
        from faturas.models import Fatura
        
        # Busca a fatura da UC para a referência e distribuidora
        fatura = Fatura.objects.filter(
            unidade_consumidora__user_id=unidade_consumidora_id,
            distribuidora_id=distribuidora_id,
            referencia=referencia,
            tipo_fatura=Fatura.TipoFatura.CONSUMO
        ).first()
        if not fatura:
            return {
                'kwh_compensado': 0.0,
                'valor_compensado': 0.0,
                'valor_fatura': 0.0,
                'economia_percentual': 0.0
            }

        # Filtra apenas compensação TE, igual ao método original
        queryset = cls.objects.filter(fatura=fatura, tipo_compensacao__icontains="Te")
        total_kwh = queryset.aggregate(total=Sum('quantidade_kwh'))['total'] or Decimal('0.0')
        total_valor = queryset.aggregate(total=Sum('valor_total'))['total'] or Decimal('0.0')
        valor_fatura = float(fatura.valor_total)
        economia_percentual = (float(total_valor) / valor_fatura * 100) if valor_fatura > 0 else 0.0
        return {
            'kwh_compensado': float(total_kwh),
            'valor_compensado': float(total_valor),
            'valor_fatura': valor_fatura,
            'economia_percentual': round(economia_percentual, 2)
        }

class BandeiraTarifaria(models.Model):
    fatura: Fatura = models.ForeignKey(Fatura, on_delete=models.CASCADE, related_name='bandeiras_tarifarias')
    tipo_bandeira: str = models.CharField(max_length=255)  # Verde, Amarela, Vermelha P1, Vermelha P2
    periodo_inicio: str = models.DateField(null=True, blank=True)
    periodo_fim: str = models.DateField(null=True, blank=True)
    quantidade_kwh: float = models.DecimalField(max_digits=15, decimal_places=4)
    preco_unitario: float = models.DecimalField(max_digits=15, decimal_places=4)
    valor_total: float = models.DecimalField(max_digits=15, decimal_places=2)

class Tributo(models.Model):
    fatura: Fatura = models.ForeignKey(Fatura, on_delete=models.CASCADE, related_name='tributos') 
    nome: str = models.CharField(max_length=255)
    base_calculo: float = models.DecimalField(max_digits=10, decimal_places=2)
    aliquota: float = models.DecimalField(max_digits=5, decimal_places=2)
    valor: float = models.DecimalField(max_digits=10, decimal_places=2)

    def __str__(self) -> str:
        return f"{self.nome} - Fatura {self.fatura.numero_nota}"

class Encargos(models.Model):
    fatura: Fatura = models.ForeignKey(Fatura, on_delete=models.CASCADE, related_name='encargos')
    tipo_encargo: str = models.CharField(max_length=255)  # Iluminação Pública, Contribuição, etc
    quantidade: int = models.DecimalField(max_digits=10, decimal_places=2)
    preco_unitario: float = models.DecimalField(max_digits=10, decimal_places=2)
    valor_total: float = models.DecimalField(max_digits=15, decimal_places=2)

class SaldoGeracao(models.Model):
    fatura: Fatura = models.ForeignKey(Fatura, on_delete=models.CASCADE, related_name='saldos_geracao')
    saldo_anterior: float = models.DecimalField(max_digits=10, decimal_places=3)
    energia_injetada_ponta: float = models.DecimalField(max_digits=10, decimal_places=3)
    energia_injetada_fora_ponta: float = models.DecimalField(max_digits=10, decimal_places=3)
    consumo_ponta: float = models.DecimalField(max_digits=10, decimal_places=3)
    consumo_fora_ponta: float = models.DecimalField(max_digits=10, decimal_places=3)
    credito_recebido: float = models.DecimalField(max_digits=10, decimal_places=3)
    saldo_mes: float = models.DecimalField(max_digits=10, decimal_places=3)
    saldo_transferido: float = models.DecimalField(max_digits=10, decimal_places=3)
    credito_utilizado: float = models.DecimalField(max_digits=10, decimal_places=3)
    saldo_final: float = models.DecimalField(max_digits=10, decimal_places=3)

    @classmethod
    def get_saldo_geracao(
        cls, cliente_id: int, uc: str, referencia: str
    ) -> Dict[str, Optional[float]]:
        """
        Retorna um dicionário com os valores do saldo de geração para uma determinada usina e referência.

        Args:
            cliente_id (int): ID do cliente.
            uc (str): Unidade Consumidora (UC).
            referencia (str): Mês/Ano da fatura (MMYYYY).

        Returns:
            Dict[str, Optional[float]]: Dicionário com os dados do saldo de geração e informações da usina.
        """
        referencia_date = referencia.replace(day=1)

        # Obtém a usina correspondente
        usina = Usinas.objects.filter(cliente_id=cliente_id, uc=uc).first()

        if not usina:
            return cls._default_saldo(uc=uc, referencia=referencia)

        # Obtém a fatura correspondente
        fatura = Fatura.objects.filter(uc=uc, referencia=referencia_date).first()

        # Se não houver fatura, retorna valores zerados
        if not fatura:
            return cls._default_saldo(uc=uc, referencia=referencia)

        # Obtém o saldo de geração correspondente
        saldo_geracao = cls.objects.filter(fatura=fatura).first()

        # Se não houver saldo de geração, retorna valores zerados
        if not saldo_geracao:
            return cls._default_saldo(uc=uc, referencia=referencia, fatura=0)

        # Retorna os valores garantindo que não sejam None
        return {
            "id": usina.id,
            "uc": usina.uc,
            "nome": usina.nome,
            "referencia": referencia,
            "fatura": saldo_geracao.fatura.valor_total if saldo_geracao.fatura else 0,
            **{
                campo: getattr(saldo_geracao, campo, 0.0) or 0.0
                for campo in cls._get_saldo_fields()
            },
        }

    @classmethod
    def _default_saldo(
        cls, uc: str, referencia: str, usina: Optional[Usinas] = None, fatura: float = 0
    ) -> Dict[str, Optional[float]]:
        """
        Retorna um dicionário com valores zerados quando não há saldo de geração ou fatura.

        Args:
            uc (str): Unidade Consumidora (UC).
            referencia (str): Mês/Ano da fatura (MMYYYY).
            usina (Optional[Usinas]): Objeto da usina (opcional).
            fatura (float): Valor da fatura (padrão = 0).

        Returns:
            Dict[str, Optional[float]]: Dicionário com os valores zerados.
        """
        return {
            "id": usina.id if usina else None,
            "uc": uc,
            "nome": usina.nome if usina else "Desconhecido",
            "referencia": referencia,
            "fatura": fatura,
            **{campo: 0.0 for campo in cls._get_saldo_fields()},
        }

    @classmethod
    def _get_saldo_fields(cls) -> list:
        """Retorna os nomes dos campos do saldo de geração para garantir que todos sejam incluídos no dicionário."""
        return [
            "saldo_anterior",
            "energia_injetada_ponta",
            "energia_injetada_fora_ponta",
            "consumo_ponta",
            "consumo_fora_ponta",
            "credito_recebido",
            "saldo_mes",
            "saldo_transferido",
            "credito_utilizado",
            "saldo_final",
        ]

    """ @classmethod
    def get_saldo_geracao(cls, cliente_id, uc, referencia):
        referencia_date = referencia.replace(day=1)

        fatura = Fatura.objects.filter(
            usina__cliente_id=cliente_id,
            uc=uc,
            referencia=referencia_date
        ).first()

        if not fatura:
            return None

        saldo_geracao = cls.objects.filter(fatura=fatura).first()

        if not saldo_geracao:
            return None

        # Converte o objeto para um dicionário legível
        return {
            "saldo_anterior": saldo_geracao.saldo_anterior,
            "energia_injetada_ponta": saldo_geracao.energia_injetada_ponta,
            "energia_injetada_fora_ponta": saldo_geracao.energia_injetada_fora_ponta,
            "consumo_ponta": saldo_geracao.consumo_ponta,
            "consumo_fora_ponta": saldo_geracao.consumo_fora_ponta,
            "credito_recebido": saldo_geracao.credito_recebido,
            "saldo_mes": saldo_geracao.saldo_mes,
            "saldo_transferido": saldo_geracao.saldo_transferido,
            "credito_utilizado": saldo_geracao.credito_utilizado,
            "saldo_final": saldo_geracao.saldo_final
        }
    """

class AjusteFatura(models.Model):
    TIPO_AJUSTE_CHOICES = [
        ('AJUSTE_CONSUMO', 'Ajuste de Consumo Anterior'),
        ('DEVOLUCAO_AJUSTE', 'Devolução de Ajuste de Faturamento'),
        ('JUROS_ANTERIOR', 'Juros Aplicados em Fatura Anterior'),
        ('DEV_JUROS', 'Devolução de Juros de Faturamento'),
        ('MULTA_ANTERIOR', 'Multa de Conta Anterior'),
        ('DEV_DUPLICIDADE', 'Devolução por Pagamento em Duplicidade'),
        ('DEV_CREDITO_ANTERIOR', 'Devolução de Crédito de Mês Anterior'),
        ('CREDITO_NAO_DEVOLVIDO', 'Crédito Não Devolvido'),
        ('VIOL_META_CONTINUIDADE', 'Violação da Meta de Continuidade'),
    ]

    fatura = models.ForeignKey('Fatura', on_delete=models.CASCADE, related_name='ajustes')
    tipo_ajuste = models.CharField(max_length=50, choices=TIPO_AJUSTE_CHOICES)
    valor = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        verbose_name = "Ajuste de Fatura"
        verbose_name_plural = "Ajustes de Faturas"

    def __str__(self):
        return f"{self.get_tipo_ajuste_display()} - R$ {self.valor}"

class RelatorioAzul(models.Model):
    uc = models.CharField(max_length=50)
    referencia = models.DateField(null=True, blank=True)
    saldo_anterior = models.DecimalField(max_digits=10, decimal_places=2)
    credito_recebido = models.DecimalField(max_digits=10, decimal_places=2)
    energia_injetada_fora_ponta = models.DecimalField(max_digits=10, decimal_places=2)
    energia_injetada_ponta = models.DecimalField(max_digits=10, decimal_places=2)
    consumo_fora_ponta = models.DecimalField(max_digits=10, decimal_places=2)
    consumo_ponta = models.DecimalField(max_digits=10, decimal_places=2)
    credito_utilizado = models.DecimalField(max_digits=10, decimal_places=2)
    saldo_mes = models.DecimalField(max_digits=10, decimal_places=2)
    saldo_transferido = models.DecimalField(max_digits=10, decimal_places=2)
    saldo_final = models.DecimalField(max_digits=10, decimal_places=2)

    cliente = models.ForeignKey("usuarios.Cliente", on_delete=models.DO_NOTHING)
    distribuidora = models.ForeignKey("distribuidoras.Distribuidora", on_delete=models.DO_NOTHING)

    unidade_consumidora = models.ForeignKey(
        "usuarios.UnidadeConsumidora",
        on_delete=models.CASCADE,
        related_name="relatorios_azul_consumo",
        blank=True,
        null=True
    )
    usina = models.ForeignKey(
        "usinas.Usinas",
        on_delete=models.CASCADE,
        related_name="relatorios_azul_geracao",
        blank=True,
        null=True
    )

    def __str__(self) -> str:
        return self.referencia.strftime("%m%Y") if self.referencia else "Sem referência"

    def clean(self):
        """
        Valida que o relatório possua associada apenas uma fonte de origem: ou uma Unidade Consumidora ou uma Usina.
        """
        super().clean()
        if self.unidade_consumidora and self.usina:
            raise ValidationError("Um relatório não pode estar associado a ambas, Unidade Consumidora e Usina.")
        if not self.unidade_consumidora and not self.usina:
            raise ValidationError("O relatório deve estar associado a uma Unidade Consumidora ou a uma Usina.")

    @classmethod
    def get_saldo_final_cliente(
        cls, referencia: str, cliente_id: int, distribuidora_id: int, usina_id: Optional[int] = None
    ) -> float:
       
        """
        Retorna a soma do saldo final para um cliente e referência específica.

        Args:
            referencia (str): A referência no formato "MMYYYY".
            cliente_id (int): O ID do cliente.
            distribuidora_id (int): O ID da distribuidora.
            usina_id (Optional[int]): O ID da usina (opcional).

        Returns:
            float: O saldo final somado.
        """
        cliente: Cliente = get_object_or_404(Cliente, user_id=cliente_id)
        distribuidora: Distribuidora = get_object_or_404(Distribuidora, id=distribuidora_id)
        usina: Optional[Usinas] = get_object_or_404(Usinas, id=usina_id) if usina_id else None

        referencias_ajuste = os.getenv('REFERENCIAS_AJUSTE_MARCO', '').split(',')
        
        # Verifica se as variáveis de ambiente existem antes de fazer a conversão
        cliente_marco_id = os.getenv('CLIENTE_MARCO_ID')
        celesc_id = os.getenv('CELESC_ID')
        
        if (cliente_marco_id and celesc_id and 
            cliente_id == int(cliente_marco_id) and 
            distribuidora and 
            distribuidora.id == int(celesc_id) and 
            referencia in referencias_ajuste):
            if isinstance(referencia, str):
                referencia_dt = datetime.strptime(referencia, '%Y-%m-%d')
            else:
                referencia_dt = referencia
            
            # Formata a data para buscar a variável de ambiente
            data_key = referencia_dt.strftime('%Y_%m')
            env_key = f'AJUSTE_SALDO_FINAL_MARCO_{data_key}'
            valor_ajuste = os.getenv(env_key)
            
            if valor_ajuste:
                return Decimal(valor_ajuste)
            else:
                return Decimal('0')

        # Filtrar registros para a referência, cliente e distribuidora
        query = cls.objects.filter(
            referencia=referencia,
            cliente=cliente,
            distribuidora=distribuidora,
            unidade_consumidora__isnull=False
            )

        # Aplicar filtro adicional baseado nos consumidores exclusivos da usina
        if usina:
            try:
                if usina.consumidores_exclusivos:
                    # Filtra apenas unidades consumidoras que pertencem à usina específica
                    query = query.filter(unidade_consumidora__usina_id=usina.id)
                else:
                    # Se a usina não tem consumidores exclusivos, traz apenas unidades sem usina
                    query = query.filter(unidade_consumidora__usina_id__isnull=True)

            except Exception:
                return 0.0
        
        # Somar o saldo final
        saldo_final_total = query.aggregate(saldo_final_sum=Sum("saldo_final"))["saldo_final_sum"]

        return saldo_final_total or 0.0

    @classmethod
    def remover_duplicados(cls) -> Dict[str, int]:
        """
        Remove registros duplicados da tabela RelatorioAzul, mantendo apenas um registro
        por combinação de UC e referência (o registro com ID mais recente).

        Returns:
            Dict[str, int]: Dicionário contendo:
                - 'total_duplicados': número total de registros duplicados encontrados
                - 'total_removidos': número total de registros removidos
        """
        from django.db import transaction
        from django.db.models import Count, Min

        # Encontra combinações que têm duplicatas
        duplicadas = cls.objects.values('uc', 'referencia').annotate(
            count=Count('id')
        ).filter(count__gt=1)

        total_duplicados = sum(item['count'] for item in duplicadas)
        total_removidos = 0

        with transaction.atomic():
            # Para cada grupo com duplicatas
            for item in duplicadas:
                # Busca o ID do registro mais recente do grupo
                id_mais_recente = cls.objects.filter(
                    uc=item['uc'],
                    referencia=item['referencia']
                ).order_by('-id').values_list('id', flat=True).first()

                # Remove todos os registros do grupo exceto o mais recente
                registros_removidos = cls.objects.filter(
                    uc=item['uc'],
                    referencia=item['referencia']
                ).exclude(id=id_mais_recente).delete()

                # Incrementa o contador com o número de registros removidos
                total_removidos += registros_removidos[0]  # registros_removidos retorna uma tupla (número_de_registros, dict)

        return {
            'total_duplicados': total_duplicados,
            'total_removidos': total_removidos
        }

class ValidacaoCreditoFaturaCopel(models.Model):
    cliente = models.ForeignKey("usuarios.Cliente", on_delete=models.DO_NOTHING)
    distribuidora = models.ForeignKey("distribuidoras.Distribuidora", on_delete=models.DO_NOTHING)
    referencia = models.DateField(null=True, blank=True)
    credito = models.ForeignKey("faturas.EnergiaCompensada", on_delete=models.CASCADE, null=True, blank=True)    

    def __str__(self) -> str:
        return self.referencia.strftime("%m%Y") if self.referencia else "Sem referência"

class ValidacaoCreditoAzulCopel(models.Model):  
    cliente = models.ForeignKey("usuarios.Cliente", on_delete=models.DO_NOTHING)
    distribuidora = models.ForeignKey("distribuidoras.Distribuidora", on_delete=models.DO_NOTHING)
    referencia = models.DateField(null=True, blank=True)
    credito = models.ForeignKey("faturas.RelatorioAzul", on_delete=models.CASCADE, null=True, blank=True)    

    def __str__(self) -> str:
        return self.referencia.strftime("%m%Y") if self.referencia else "Sem referência"