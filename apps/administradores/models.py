from django.db import models
from usuarios.models import Users, Organizacao


class Administrador(models.Model):
    """
    Modelo que representa um administrador no sistema.
    
    Um administrador é responsável pela gestão de uma organização,
    incluindo controle de usuários, relatórios e configurações.
    
    Attributes:
        user (Users): Referência ao usuário base
        organizacao (Organizacao): Organização à qual o administrador pertence
    """
    
    user = models.OneToOneField(Users, on_delete=models.CASCADE, primary_key=True)
    organizacao = models.ForeignKey(
        Organizacao,
        on_delete=models.CASCADE,
        db_index=True,
        help_text="Organização à qual o administrador pertence"
    )

    class Meta:
        indexes = [
            models.Index(fields=['organizacao']),
            models.Index(fields=['user', 'organizacao']),
        ]
        verbose_name = "Administrador"
        verbose_name_plural = "Administradores"

    def __str__(self):
        return f"{self.user.first_name} - {self.organizacao.nome}"

    def get_estatisticas(self):
        """
        Retorna estatísticas do administrador.
        
        Returns:
            dict: Estatísticas do administrador
        """
        return {
            'organizacao_id': self.organizacao.id,
            'organizacao_nome': self.organizacao.nome,
            'total_clientes': self.organizacao.cliente_set.count(),
            'total_parceiros': self.organizacao.parceiro_set.count(),
            'total_geradores': self.organizacao.gerador_set.count(),
            'total_unidades_consumidoras': self.organizacao.unidadeconsumidora_set.count(),
        }

    def pode_gerenciar_organizacao(self, organizacao_id):
        """
        Verifica se o administrador pode gerenciar uma organização específica.
        
        Args:
            organizacao_id (int): ID da organização
            
        Returns:
            bool: True se pode gerenciar, False caso contrário
        """
        return self.organizacao.id == organizacao_id