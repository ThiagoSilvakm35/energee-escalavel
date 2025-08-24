from django.db import models
from django.utils import timezone
from usuarios.models import Users
from distribuidoras.models import Distribuidora


class Gerador(models.Model):
    """
    Modelo que representa um gerador no sistema.
    
    Um gerador é responsável pela gestão de usinas de energia
    e está vinculado a uma distribuidora específica.
    
    Attributes:
        user (Users): Referência ao usuário base
        cpf_cnpj (str): CPF ou CNPJ do gerador
        cliente (Cliente): Cliente associado (opcional)
        distribuidora (Distribuidora): Distribuidora vinculada
        created_at (DateTime): Data de criação
        updated_at (DateTime): Data da última atualização
    """
    
    user = models.OneToOneField(Users, on_delete=models.CASCADE, primary_key=True)
    cpf_cnpj = models.CharField(
        default="0", 
        max_length=30, 
        db_index=True,
        help_text="CPF ou CNPJ do gerador"
    )
    cliente = models.ForeignKey(
        'clientes.Cliente', 
        on_delete=models.SET_NULL, 
        null=True, 
        blank=True,
        db_index=True,
        help_text="Cliente associado ao gerador"
    )
    distribuidora = models.ForeignKey(
        Distribuidora, 
        on_delete=models.CASCADE, 
        db_index=True,
        help_text="Distribuidora vinculada ao gerador"
    )
    created_at = models.DateTimeField(
        auto_now_add=True, 
        help_text="Data e hora de criação do gerador"
    )
    updated_at = models.DateTimeField(
        auto_now=True, 
        help_text="Data e hora da última atualização do gerador"
    )
    
    class Meta:
        indexes = [
            models.Index(fields=['cliente']),
            models.Index(fields=['distribuidora']),
            models.Index(fields=['cpf_cnpj']),
            models.Index(fields=['created_at']),
            models.Index(fields=['updated_at']),
        ]
        verbose_name = "Gerador"
        verbose_name_plural = "Geradores"
    
    def __str__(self):
        return f"{self.user.first_name} - {self.distribuidora.nome}"

    def get_usinas(self):
        """
        Retorna todas as usinas associadas ao gerador.
        
        Returns:
            QuerySet: Usinas do gerador
        """
        from usinas.models import Usinas
        return Usinas.objects.filter(gerador=self)

    def get_estatisticas(self):
        """
        Retorna estatísticas do gerador.
        
        Returns:
            dict: Estatísticas do gerador
        """
        usinas = self.get_usinas()
        return {
            'distribuidora': self.distribuidora.nome,
            'cliente': self.cliente.user.first_name if self.cliente else None,
            'total_usinas': usinas.count(),
            'data_criacao': self.created_at,
            'data_ultima_atualizacao': self.updated_at,
        }

    def get_producao_total(self):
        """
        Retorna a produção total de todas as usinas do gerador.
        
        Returns:
            Decimal: Produção total em kWh
        """
        from django.db.models import Sum
        usinas = self.get_usinas()
        resultado = usinas.aggregate(total=Sum('potencia_instalada'))
        return resultado['total'] or 0

    def pode_acessar_distribuidora(self, distribuidora_id):
        """
        Verifica se o gerador pode acessar uma distribuidora específica.
        
        Args:
            distribuidora_id (int): ID da distribuidora
            
        Returns:
            bool: True se pode acessar, False caso contrário
        """
        return self.distribuidora.id == distribuidora_id