from django.db import models
from django.db.models import Count, Sum
from usuarios.models import Users, Organizacao


class Cliente(models.Model):
    """
    Modelo que representa um cliente no sistema.
    
    Um cliente é uma empresa ou associação que pode ter unidades consumidoras,
    geradores e parceiros associados.
    
    Attributes:
        user (Users): Referência ao usuário base
        organizacao (Organizacao): Organização à qual o cliente pertence
        tipo (str): Tipo do cliente (empresa ou associação)
    """
    
    user = models.OneToOneField(Users, on_delete=models.CASCADE, primary_key=True)
    organizacao = models.ForeignKey(
        Organizacao, 
        on_delete=models.CASCADE, 
        db_index=True,
        help_text="Organização à qual o cliente pertence"
    )
    
    # Novo campo tipo com choices
    TIPO_CHOICES = (
        ('empresa', 'Empresa'),
        ('associacao', 'Associação')
    )
    tipo = models.CharField(
        max_length=10, 
        choices=TIPO_CHOICES, 
        default='empresa',
        db_index=True,
        help_text="Tipo do cliente: Empresa ou Associação"
    )

    class Meta:
        indexes = [
            models.Index(fields=['user']),
            models.Index(fields=['tipo']),
            models.Index(fields=['organizacao']),
        ]
        verbose_name = "Cliente"
        verbose_name_plural = "Clientes"

    def __str__(self):
        return self.user.first_name

    def get_estatisticas(self):
        """
        Retorna estatísticas do cliente.
        
        Returns:
            dict: Estatísticas do cliente
        """
        from unidades_consumidoras.models import UnidadeConsumidora
        from geradores.models import Gerador
        from parceiros.models import Parceiro
        
        return {
            'tipo': self.get_tipo_display(),
            'total_unidades_consumidoras': UnidadeConsumidora.objects.filter(cliente=self).count(),
            'total_geradores': Gerador.objects.filter(cliente=self).count(),
            'total_parceiros': Parceiro.objects.filter(cliente=self).count(),
        }

    def get_unidades_consumidoras_ativas(self):
        """
        Retorna todas as unidades consumidoras ativas do cliente.
        
        Returns:
            QuerySet: Unidades consumidoras ativas
        """
        from unidades_consumidoras.models import UnidadeConsumidora
        return UnidadeConsumidora.objects.filter(
            cliente=self,
            user__is_active=True
        )

    def get_total_consumo(self):
        """
        Retorna o total de consumo de todas as unidades do cliente.
        
        Returns:
            Decimal: Soma do consumo médio de todas as unidades
        """
        from unidades_consumidoras.models import UnidadeConsumidora
        resultado = UnidadeConsumidora.objects.filter(cliente=self).aggregate(
            total=Sum('consumo_medio')
        )
        return resultado['total'] or 0