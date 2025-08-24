from django.db import models
from datetime import date
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.shortcuts import get_object_or_404
from typing import Optional
from distribuidoras.models import Distribuidora
from usuarios.models import Cliente, UnidadeConsumidora
from usinas.models import Usinas

class ValoresTotais(models.Model):

    credito_compensado_total = models.DecimalField(max_digits=12, decimal_places=3, default=Decimal('0.00'))
    credito_bruto_total = models.DecimalField(max_digits=12, decimal_places=3, default=Decimal('0.000'))
    injecao_total = models.DecimalField(max_digits=12, decimal_places=3, default=Decimal('0.000'))
    acumulado_total = models.DecimalField(max_digits=12, decimal_places=3, default=Decimal('0.000'))

    def __str__(self):
        return f"Valores Totais - {self.id}"

class RelatorioMensal(models.Model):

    referencia: date = models.DateField()
    valor_fatura: str = models.CharField(max_length=10)
    desconto = models.CharField(max_length=100, default=0)
    geracao: Decimal = models.DecimalField(max_digits=12, decimal_places=3)
    geracao_fp: Decimal = models.DecimalField(max_digits=12, decimal_places=3)
    consumo: Decimal = models.DecimalField(max_digits=12, decimal_places=3)
    consumo_fp: Decimal = models.DecimalField(max_digits=12, decimal_places=3)
    acumulado_usina: Decimal = models.DecimalField(max_digits=12, decimal_places=3)
    injetada: Decimal = models.DecimalField(max_digits=12, decimal_places=3)
    armazenamento_mensal: Decimal = models.DecimalField(max_digits=12, decimal_places=3)
    armazenamento_total: Decimal = models.DecimalField(max_digits=12, decimal_places=3)
    creditos_compensado_usina: Decimal = models.DecimalField(max_digits=12, decimal_places=3)
    valor_bruto_usina: Decimal = models.DecimalField(max_digits=12, decimal_places=3)
    preco_bruto: Decimal = models.DecimalField(max_digits=12, decimal_places=3)
    desconto_fatura: Decimal = models.DecimalField(max_digits=12, decimal_places=3)
    preco_fatura: Decimal = models.DecimalField(max_digits=12, decimal_places=3)
    desconto_cliente: Decimal = models.DecimalField(max_digits=12, decimal_places=3)
    preco_cliente: Decimal = models.DecimalField(max_digits=12, decimal_places=3)
    desconto_gestao: Decimal = models.DecimalField(max_digits=12, decimal_places=3)
    preco_gestao: Decimal = models.DecimalField(max_digits=12, decimal_places=3)
    desconto_final: Decimal = models.DecimalField(max_digits=12, decimal_places=3)
    preco_final: Decimal = models.DecimalField(max_digits=12, decimal_places=3)
    consumidores_exclusivos: bool = models.BooleanField(default=False)
    cliente = models.ForeignKey("usuarios.Cliente", on_delete=models.DO_NOTHING)
    distribuidora = models.ForeignKey("distribuidoras.Distribuidora", on_delete=models.DO_NOTHING)
    usina = models.ForeignKey("usinas.Usinas", on_delete=models.DO_NOTHING)
    valores_totais = models.ForeignKey(ValoresTotais, on_delete=models.DO_NOTHING, related_name="relatorios_mensais")
    status: bool = models.BooleanField(default=True)

    def __str__(self) -> str:
            return self.referencia.strftime('%m-%Y')
    
    @classmethod
    def get_referencias_unicas(cls, usina_id):
        return cls.objects.filter(usina_id=usina_id).values_list("referencia", flat=True).distinct().order_by('-referencia')
    
    @classmethod
    def get_primeira_referencia(
        cls, cliente_id: int, distribuidora_id: int
    ) -> Optional[str]:
        """
        Retorna a primeira referência (mais antiga) das faturas de um determinado cliente
        para uma determinada distribuidora.

        Args:
            cliente_id (int): ID do cliente.
            distribuidora_id (int): ID da distribuidora.

        Returns:
            Optional[str]: A referência mais antiga no formato MMYYYY ou None se não houver faturas.
        """
        cliente: Cliente = get_object_or_404(Cliente, user_id=cliente_id)
        distribuidora: Distribuidora = get_object_or_404(Distribuidora, id=distribuidora_id)

        primeira_fatura = (
            cls.objects.filter(distribuidora=distribuidora, cliente=cliente)
            .order_by("referencia")
            .first()
        )

        return primeira_fatura.referencia if primeira_fatura else None

class ValoresTotaisAudit(models.Model):
    valores_totais_original = models.ForeignKey(
        "ValoresTotais", on_delete=models.SET_NULL, null=True, blank=True
    )
    credito_compensado_total = models.DecimalField(max_digits=12, decimal_places=3, default=Decimal("0.00"))
    credito_bruto_total = models.DecimalField(max_digits=12, decimal_places=3, default=Decimal("0.000"))
    injecao_total = models.DecimalField(max_digits=12, decimal_places=3, default=Decimal("0.000"))
    acumulado_total = models.DecimalField(max_digits=12, decimal_places=3, default=Decimal("0.000"))

    # Informações de auditoria
    usuario_responsavel = models.ForeignKey(
        get_user_model(), on_delete=models.SET_NULL, null=True, blank=True
    )
    data_modificacao = models.DateTimeField(auto_now_add=True)
    tipo_acao = models.CharField(
        max_length=20,
        choices=[("Criado", "Criado"), ("Editado", "Editado"), ("Excluído", "Excluído")],
    )

    def __str__(self):
        return f"Histórico de Valores Totais - {self.tipo_acao} em {self.data_modificacao}"

class RelatorioMensalAudit(models.Model):
    relatorio_original = models.ForeignKey(
        "RelatorioMensal", on_delete=models.SET_NULL, null=True, blank=True
    )
    referencia = models.DateField()
    valor_fatura = models.CharField(max_length=10)
    desconto = models.CharField(max_length=100, default=0)
    geracao = models.DecimalField(max_digits=12, decimal_places=3)
    geracao_fp = models.DecimalField(max_digits=12, decimal_places=3)
    consumo = models.DecimalField(max_digits=12, decimal_places=3)
    consumo_fp = models.DecimalField(max_digits=12, decimal_places=3)
    acumulado_usina = models.DecimalField(max_digits=12, decimal_places=3)
    injetada = models.DecimalField(max_digits=12, decimal_places=3)
    armazenamento_mensal = models.DecimalField(max_digits=12, decimal_places=3)
    armazenamento_total = models.DecimalField(max_digits=12, decimal_places=3)
    creditos_compensado_usina = models.DecimalField(max_digits=12, decimal_places=3)
    valor_bruto_usina = models.DecimalField(max_digits=12, decimal_places=3)
    preco_bruto = models.DecimalField(max_digits=12, decimal_places=3)
    desconto_fatura = models.DecimalField(max_digits=12, decimal_places=3)
    preco_fatura = models.DecimalField(max_digits=12, decimal_places=3)
    desconto_cliente = models.DecimalField(max_digits=12, decimal_places=3)
    preco_cliente = models.DecimalField(max_digits=12, decimal_places=3)
    desconto_gestao = models.DecimalField(max_digits=12, decimal_places=3)
    preco_gestao = models.DecimalField(max_digits=12, decimal_places=3)
    consumidores_exclusivos = models.BooleanField(default=False)
    cliente = models.ForeignKey("usuarios.Cliente", on_delete=models.DO_NOTHING)
    distribuidora = models.ForeignKey("distribuidoras.Distribuidora", on_delete=models.DO_NOTHING)
    usina = models.ForeignKey("usinas.Usinas", on_delete=models.DO_NOTHING)
    valores_totais = models.ForeignKey(
        "relatorios.ValoresTotais", on_delete=models.DO_NOTHING, related_name="relatorios_audit"
    )
    status = models.BooleanField(default=True)

    # Informações de auditoria
    usuario_responsavel = models.ForeignKey(
        get_user_model(), on_delete=models.SET_NULL, null=True, blank=True
    )
    data_modificacao = models.DateTimeField(auto_now_add=True)
    tipo_acao = models.CharField(
        max_length=20,
        choices=[("Criado", "Criado"), ("Editado", "Editado"), ("Excluído", "Excluído")],
    )

    def __str__(self):
        return f"Histórico {self.referencia.strftime('%m-%Y')} - {self.tipo_acao}"

class ListaBeneficiarias(models.Model):
    nome = models.CharField(max_length=100, blank=True, null=True)
    consumo_total = models.DecimalField(max_digits=12, decimal_places=3, default=Decimal('0.000'))
    consumo_total_corrigido = models.DecimalField(max_digits=12, decimal_places=3, default=Decimal('0.000'))
    geracao_total = models.DecimalField(max_digits=12, decimal_places=3, default=Decimal('0.000'))
    cliente = models.ForeignKey(Cliente, on_delete=models.CASCADE)
    distribuidora = models.ForeignKey(Distribuidora, on_delete=models.CASCADE)
    referencia = models.DateField()
    data_criacao = models.DateTimeField(auto_now_add=True)
    data_atualizacao = models.DateTimeField(auto_now=True)
    ativo = models.BooleanField(default=True)

    def total_consumo(self):
        """Soma o consumo de todas as unidades consumidoras da lista."""
        return sum(uc.consumidor.consumo_medio for uc in self.consumidores.all())

    def total_geracao(self):
        """Soma a geração total de todas as usinas associadas."""
        return sum(gerador.energia_gerada for gerador in self.geradores.all())

    def consumo_excede_geracao(self):
        """Verifica se o consumo total excede a geração total disponível."""
        return self.total_consumo() > self.total_geracao()

    def unidade_consumidora_em_uso(self, unidade_consumidora_id):
        """Verifica se uma unidade consumidora já está em outra lista ativa."""
        return ConsumidoresListaBeneficiarias.objects.filter(
            consumidor_id=unidade_consumidora_id,
            lista__ativo=True
        ).exclude(lista=self).exists()

    def usina_em_uso(self, usina_id):
        """Verifica se uma usina já está em outra lista ativa."""
        return UsinasListaBeneficiarias.objects.filter(
            usina_id=usina_id,
            lista__ativo=True
        ).exclude(lista=self).exists()

    def tem_problemas(self):
        """Verifica se a lista possui problemas com unidades consumidoras inativas ou excluídas."""
        return len(self.get_unidades_com_problema()) > 0

    def get_unidades_com_problema(self):
        """Retorna lista de unidades consumidoras com problemas (inativas ou excluídas)."""
        problemas = []
        
        for consumidor in self.consumidores.select_related('consumidor__user').all():
            try:
                uc = consumidor.consumidor
                if uc and uc.user:
                    if not uc.user.is_active:
                        problemas.append({
                            'id': consumidor.id,
                            'uc_id': uc.user_id,
                            'uc_codigo': uc.user.username,
                            'nome': uc.user.first_name or uc.user.username,
                            'motivo': 'UC inativa',
                            'tipo': 'inativa'
                        })
                else:
                    # UC foi excluída
                    problemas.append({
                        'id': consumidor.id,
                        'uc_id': None,
                        'uc_codigo': 'UC não encontrada',
                        'nome': 'Unidade excluída',
                        'motivo': 'UC excluída',
                        'tipo': 'excluida'
                    })
            except Exception:
                # Erro ao acessar UC (possivelmente excluída)
                problemas.append({
                    'id': consumidor.id,
                    'uc_id': None,
                    'uc_codigo': 'UC não encontrada',
                    'nome': 'Unidade excluída',
                    'motivo': 'UC excluída',
                    'tipo': 'excluida'
                })
        
        return problemas

    def get_status_consumidores(self):
        """Retorna status detalhado de todos os consumidores da lista."""
        consumidores_status = []
        problemas = {p['id']: p for p in self.get_unidades_com_problema()}
        
        for consumidor in self.consumidores.select_related('consumidor__user').all():
            tem_problema = consumidor.id in problemas
            
            if tem_problema:
                problema_info = problemas[consumidor.id]
                status = {
                    'id': consumidor.id,
                    'uc_id': problema_info['uc_id'],
                    'uc': problema_info['uc_codigo'],
                    'nome': problema_info['nome'],
                    'tem_problema': True,
                    'tipo_problema': problema_info['tipo'],
                    'motivo_problema': problema_info['motivo'],
                    'energia_destinada': consumidor.energia_destinada,
                    'percentual': consumidor.percentual,
                    'fator_ajuste': consumidor.fator_ajuste,
                    'energia_acumulada': consumidor.energia_acumulada,
                    'fator_ajuste_acumulo': consumidor.fator_ajuste_acumulo,
                    'consumo_corrigido': consumidor.consumo_corrigido,
                    'consumo_medio': consumidor.consumo_medio
                }
            else:
                try:
                    uc = consumidor.consumidor
                    status = {
                        'id': consumidor.id,
                        'uc_id': uc.user_id if uc else None,
                        'uc': uc.user.username if uc else 'UC não encontrada',
                        'nome': uc.user.first_name or uc.user.username if (uc and uc.user) else 'Nome não disponível',
                        'tem_problema': False,
                        'tipo_problema': None,
                        'motivo_problema': None,
                        'energia_destinada': consumidor.energia_destinada,
                        'percentual': consumidor.percentual,
                        'fator_ajuste': consumidor.fator_ajuste,
                        'energia_acumulada': consumidor.energia_acumulada,
                        'fator_ajuste_acumulo': consumidor.fator_ajuste_acumulo,
                        'consumo_corrigido': consumidor.consumo_corrigido,
                        'consumo_medio': consumidor.consumo_medio
                    }
                except Exception:
                    # Fallback para erros
                    status = {
                        'id': consumidor.id,
                        'uc_id': None,
                        'uc': 'UC não encontrada',
                        'nome': 'Nome não disponível',
                        'tem_problema': True,
                        'tipo_problema': 'excluida',
                        'motivo_problema': 'Erro ao acessar UC',
                        'energia_destinada': consumidor.energia_destinada,
                        'percentual': consumidor.percentual,
                        'fator_ajuste': consumidor.fator_ajuste,
                        'energia_acumulada': consumidor.energia_acumulada,
                        'fator_ajuste_acumulo': consumidor.fator_ajuste_acumulo,
                        'consumo_corrigido': consumidor.consumo_corrigido,
                        'consumo_medio': consumidor.consumo_medio
                    }
            
            consumidores_status.append(status)
        
        return consumidores_status

    def __str__(self):
        return f"{self.nome} ({'Ativa' if self.ativo else 'Inativa'})"

class ConsumidoresListaBeneficiarias(models.Model):
    consumidor = models.ForeignKey(UnidadeConsumidora, on_delete=models.CASCADE, related_name="listas")
    lista = models.ForeignKey(ListaBeneficiarias, on_delete=models.CASCADE, related_name="consumidores")
    energia_destinada = models.DecimalField(max_digits=10, decimal_places=3, default=Decimal('0.000'))
    percentual = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal('0.00'))
    fator_ajuste = models.DecimalField(max_digits=10, decimal_places=3, default=Decimal('1.000'))
    energia_acumulada = models.DecimalField(max_digits=10, decimal_places=3, default=Decimal('0.000'))
    fator_ajuste_acumulo = models.DecimalField(max_digits=10, decimal_places=3, default=Decimal('1.000'))
    consumo_corrigido = models.DecimalField(max_digits=10, decimal_places=3, default=Decimal('0.000'))
    consumo_medio = models.DecimalField(max_digits=10, decimal_places=3, default=Decimal('0.000'))

    def save(self, *args, **kwargs):
        # Verifica se a unidade consumidora já está em outra lista ativa
        if self.lista.unidade_consumidora_em_uso(self.consumidor_id):
            raise ValueError(f"A unidade consumidora {self.consumidor} já está em outra lista ativa.")
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.consumidor} - {self.energia_destinada} kWh ({self.percentual}%)"

class UsinasListaBeneficiarias(models.Model):
    usina = models.ForeignKey(Usinas, on_delete=models.CASCADE, related_name="listas")
    lista = models.ForeignKey(ListaBeneficiarias, on_delete=models.CASCADE, related_name="geradores")

    @property
    def energia_gerada(self):
        return self.usina.geracao_media

    def save(self, *args, **kwargs):
        # Verifica se a usina já está em outra lista ativa
        if self.lista.usina_em_uso(self.usina_id):
            raise ValueError(f"A usina {self.usina} já está em outra lista ativa.")
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.usina} - {self.energia_gerada} kWh"

class ValidacaoDistribuicao(models.Model):
    """
    Armazena os resultados de validação de distribuição de energia para uma lista de beneficiárias
    em uma determinada referência, incluindo um snapshot dos dados da lista no momento da validação.
    """
    lista = models.ForeignKey(ListaBeneficiarias, on_delete=models.CASCADE, related_name="validacoes")
    referencia = models.DateField()
    data_validacao = models.DateTimeField(auto_now_add=True)
    resultado = models.JSONField(help_text="Resultado detalhado da validação")
    # Snapshot dos dados da lista no momento da validação
    snapshot_lista = models.JSONField(help_text="Snapshot dos dados da lista no momento da validação", null=True)
    margem_permitida = models.DecimalField(max_digits=5, decimal_places=4, default=0.10, help_text="Margem de erro permitida na validação")
    
    class Meta:
        unique_together = ('lista', 'referencia')
        ordering = ['-data_validacao']
        
    def __str__(self):
        return f"Validação {self.lista.nome} - {self.referencia.strftime('%Y-%m-%d')}"
    
    @property
    def total_unidades(self):
        """Retorna o total de unidades consumidoras verificadas na validação."""
        try:
            return len(self.resultado["unidades_validadas"])
        except (KeyError, TypeError):
            return 0
    
    @property
    def unidades_ok(self):
        """Retorna o número de unidades com distribuição correta dentro da margem permitida."""
        try:
            return sum(1 for item in self.resultado["unidades_validadas"] if item.get("ok", False))
        except (KeyError, TypeError):
            return 0
    
    @property
    def unidades_nok(self):
        """Retorna o número de unidades com divergência maior que a margem permitida."""
        try:
            return sum(1 for item in self.resultado["unidades_validadas"] if not item.get("ok", True))
        except (KeyError, TypeError):
            return 0
    
    @property
    def percentual_acerto(self):
        """Retorna o percentual de unidades com distribuição correta dentro da margem permitida."""
        total = self.total_unidades
        if total == 0:
            return Decimal('0')
        return Decimal(self.unidades_ok) / Decimal(total) * 100

    @property
    def total_unidades_fatura_nao_lista(self):
        """Retorna o total de unidades que estão na fatura mas não na lista."""
        try:
            return len(self.resultado["unidades_fatura_nao_lista"])
        except (KeyError, TypeError):
            return 0
        
    @property
    def total_unidades_lista_nao_fatura(self):
        """Retorna o total de unidades que estão na lista mas não na fatura."""
        try:
            return len(self.resultado["unidades_lista_nao_fatura"])
        except (KeyError, TypeError):
            return 0
        
    @property
    def total_usinas_lista_sem_fatura(self):
        """Retorna o total de usinas que estão na lista mas não têm faturas."""
        try:
            return len(self.resultado["usinas_lista_sem_fatura"])
        except (KeyError, TypeError):
            return 0
        
    @property
    def total_usinas_fatura_nao_lista(self):
        """Retorna o total de usinas que têm faturas mas não estão na lista."""
        try:
            return len(self.resultado["usinas_fatura_nao_lista"])
        except (KeyError, TypeError):
            return 0

class VerificacaoInconsistencias(models.Model):
    """
    Armazena resultados de verificações de inconsistências entre listas de beneficiários e faturas.
    Registra unidades consumidoras e usinas que estão presentes nas listas mas não têm faturas,
    e também aquelas que têm faturas mas não estão incluídas em nenhuma lista ativa.
    """
    cliente = models.ForeignKey(Cliente, on_delete=models.CASCADE, related_name="verificacoes_inconsistencias")
    distribuidora = models.ForeignKey(Distribuidora, on_delete=models.CASCADE, related_name="verificacoes_inconsistencias")
    referencia = models.DateField(null=True, blank=True, help_text="Referência específica para a verificação (se aplicável)")
    data_verificacao = models.DateTimeField(auto_now_add=True)
    nome = models.CharField(max_length=150, blank=True, help_text="Nome descritivo opcional para a verificação")
    
    # Resultados da verificação
    resultado = models.JSONField(help_text="Resultado detalhado da verificação de inconsistências")
    
    class Meta:
        ordering = ['-data_verificacao']
        verbose_name = "Verificação de Inconsistências"
        verbose_name_plural = "Verificações de Inconsistências"
    
    def __str__(self):
        ref_str = f" - {self.referencia.strftime('%Y-%m-%d')}" if self.referencia else ""
        nome_str = self.nome if self.nome else f"Verificação #{self.id}"
        return f"{nome_str}{ref_str} ({self.cliente})"
    
    @property
    def total_listas_verificadas(self):
        """Retorna o número total de listas verificadas."""
        try:
            return self.resultado.get("total_listas", 0)
        except (KeyError, TypeError, AttributeError):
            return 0
    
    @property
    def ucs_em_listas_sem_faturas(self):
        """Retorna o número de UCs que estão em listas mas não têm faturas."""
        try:
            return len(self.resultado.get("ucs_em_listas_sem_faturas", []))
        except (KeyError, TypeError, AttributeError):
            return 0
    
    @property
    def ucs_com_faturas_nao_em_listas(self):
        """Retorna o número de UCs que têm faturas mas não estão em nenhuma lista."""
        try:
            return len(self.resultado.get("ucs_com_faturas_nao_em_listas", []))
        except (KeyError, TypeError, AttributeError):
            return 0
    
    @property
    def usinas_em_listas_sem_faturas(self):
        """Retorna o número de usinas que estão em listas mas não têm faturas."""
        try:
            return len(self.resultado.get("usinas_em_listas_sem_faturas", []))
        except (KeyError, TypeError, AttributeError):
            return 0
    
    @property
    def usinas_com_faturas_nao_em_listas(self):
        """Retorna o número de usinas que têm faturas mas não estão em nenhuma lista."""
        try:
            return len(self.resultado.get("usinas_com_faturas_nao_em_listas", []))
        except (KeyError, TypeError, AttributeError):
            return 0

