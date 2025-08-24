from django.db import models
from django.core.exceptions import ValidationError
from decimal import Decimal, InvalidOperation

class Distribuidora(models.Model):
    nome = models.CharField(max_length=255, db_index=True)  # Índice para buscas por nome
    status = models.BooleanField(default=True, db_index=True)  # Índice para filtros de status

    class Meta:
        indexes = [
            models.Index(fields=['nome', 'status']),  # Índice composto para filtros combinados
        ]
        verbose_name = "Distribuidora"
        verbose_name_plural = "Distribuidoras"

    def __str__(self): 
        return self.nome

class Organizacao_Distribuidora(models.Model):
    distribuidora = models.ForeignKey(Distribuidora, on_delete=models.CASCADE, db_index=True)
    organizacao = models.ForeignKey(
        'usuarios.Organizacao', 
        on_delete=models.CASCADE, 
        db_index=True,
        help_text="Organização à qual pertence esta relação"
    )
    status = models.BooleanField(default=True, db_index=True)

    class Meta:
        indexes = [
            models.Index(fields=['distribuidora', 'status']),  # Para filtros da distribuidora
            models.Index(fields=['organizacao']),  # Para filtros por organização
            models.Index(fields=['distribuidora', 'organizacao']),  # Para consultas por distribuidora e org
        ]
        unique_together = ['distribuidora', 'organizacao']  # Evita duplicatas
        verbose_name = "Organização Distribuidora"
        verbose_name_plural = "Organizações Distribuidoras"

    def __str__(self):
        return f"{self.distribuidora.nome} - {self.organizacao.nome}"

class Cliente_Distribuidora(models.Model):
    cliente = models.ForeignKey('usuarios.Cliente', on_delete=models.CASCADE, db_index=True)
    distribuidora = models.ForeignKey(Organizacao_Distribuidora, on_delete=models.CASCADE, db_index=True)
    desconto = models.CharField(max_length=100, default='0', db_index=True)  # Índice para filtros de desconto
    status = models.BooleanField(default=True, db_index=True)
    login = models.CharField(max_length=255, db_index=True)  # Índice para buscas por login
    password = models.CharField(max_length=255)

    class Meta:
        indexes = [
            models.Index(fields=['cliente', 'status']),  # Para filtros do cliente
            models.Index(fields=['distribuidora', 'status']),  # Para filtros da distribuidora
            models.Index(fields=['cliente', 'distribuidora']),  # Para consultas específicas
            models.Index(fields=['desconto', 'status']),  # Para filtros de desconto
        ]
        unique_together = ['cliente', 'distribuidora']  # Evita duplicatas
        verbose_name = "Cliente Distribuidora"
        verbose_name_plural = "Clientes Distribuidoras"

    def __str__(self):
        return f"{self.distribuidora.distribuidora.nome} - {self.cliente.user.first_name}"
    
    @classmethod
    def get_desconto_cliente(cls, cliente_id: int, distribuidora_id: int) -> Decimal:
        """
        Retorna o desconto do cliente como um Decimal percentual (ex: 5% vira 0.05).

        Args:
            cliente_id (int): ID do cliente.
            distribuidora_id (int): ID da Distribuidora (do modelo Distribuidora).

        Returns:
            Decimal: Valor do desconto convertido para percentual.
        """
        try:
            cliente_distribuidora = cls.objects.select_related(
                'distribuidora__distribuidora'
            ).get(
                cliente_id=cliente_id,
                distribuidora__distribuidora_id=distribuidora_id,
            )
            # Validação adicional para garantir que desconto é numérico
            desconto_str = cliente_distribuidora.desconto.strip()
            if not desconto_str.replace('.', '').replace(',', '').isdigit():
                return Decimal('0')
            
            # Normaliza vírgulas para pontos
            desconto_str = desconto_str.replace(',', '.')
            return Decimal(desconto_str) / Decimal('100')
            
        except (cls.DoesNotExist, ValueError, TypeError, ValidationError, InvalidOperation):
            return Decimal('0')

    @classmethod
    def get_distribuidoras_cliente_ativas(cls, cliente_id: int):
        """
        Retorna todas as distribuidoras ativas associadas a um cliente em uma organização.
        Otimizado com select_related.
        """
        return cls.objects.select_related(
            'distribuidora__distribuidora',
            'distribuidora__organizacao'
        ).filter(
            cliente_id=cliente_id,
            status=True,
            distribuidora__status=True,
            distribuidora__distribuidora__status=True
        )

    def clean(self):
        """Validação customizada do modelo."""
        super().clean()
        
        # Validação do desconto
        if self.desconto:
            try:
                desconto_value = float(self.desconto.replace(',', '.'))
                if desconto_value < 0 or desconto_value > 100:
                    raise ValidationError("Desconto deve estar entre 0 e 100")
            except (ValueError, TypeError):
                raise ValidationError("Desconto deve ser um número válido")

    def save(self, *args, **kwargs):
        """Override do save para executar validações."""
        self.clean()
        super().save(*args, **kwargs)

