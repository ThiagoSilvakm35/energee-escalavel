from django.db import models
from django.db.models import Sum, Avg
from django.utils import timezone
from usuarios.models import Users
from distribuidoras.models import Distribuidora
from usinas.models import Usinas


class UnidadeConsumidora(models.Model):
    """
    Modelo que representa uma unidade consumidora no sistema.
    
    Uma unidade consumidora é um consumidor final de energia elétrica
    que pode ter descontos através de compensação de energia solar.
    
    Attributes:
        user (Users): Referência ao usuário base
        distribuidora (Distribuidora): Distribuidora de energia
        consumo_medio (Decimal): Consumo médio mensal em kWh
        cliente (Cliente): Cliente responsável pela unidade
        concorrente (bool): Indica se é concorrente
        usina (Usinas): Usina associada para compensação
        parceiro (Parceiro): Parceiro responsável (opcional)
        cpf (str): CPF do responsável
        cnpj (str): CNPJ (se pessoa jurídica)
        pix (str): Chave PIX para pagamentos
        conta_bancaria (str): Dados bancários
        login_crawler (str): Login para automação
        senha_crawler (str): Senha para automação
        crawler_configurado (bool): Se dados de automação foram configurados
        percentual_desconto (Decimal): Percentual de desconto aplicado
    """
    
    user = models.OneToOneField(Users, on_delete=models.CASCADE, primary_key=True)
    distribuidora = models.ForeignKey(
        Distribuidora, 
        on_delete=models.CASCADE, 
        db_index=True,
        help_text="Distribuidora de energia da unidade"
    )
    consumo_medio = models.DecimalField(
        default=0, 
        max_digits=10, 
        decimal_places=3,
        help_text="Consumo médio mensal em kWh"
    )
    cliente = models.ForeignKey(
        'clientes.Cliente', 
        on_delete=models.CASCADE, 
        db_index=True,
        help_text="Cliente responsável pela unidade"
    )
    concorrente = models.BooleanField(
        default=False, 
        db_index=True,
        help_text="Indica se é uma unidade concorrente"
    )
    usina = models.ForeignKey(
        Usinas, 
        on_delete=models.SET_NULL, 
        null=True, 
        blank=True, 
        db_index=True,
        help_text="Usina solar associada para compensação"
    )
    
    # Campo para associar a um parceiro (opcional)
    parceiro = models.ForeignKey(
        'parceiros.Parceiro', 
        on_delete=models.SET_NULL, 
        null=True, 
        blank=True, 
        db_index=True,
        help_text="Parceiro responsável por esta unidade consumidora"
    )
    
    # Campos financeiros
    cpf = models.CharField(
        max_length=14, 
        blank=True, 
        null=True, 
        db_index=True, 
        help_text="CPF no formato 000.000.000-00"
    )
    cnpj = models.CharField(
        max_length=18, 
        blank=True, 
        null=True, 
        db_index=True, 
        help_text="CNPJ no formato 00.000.000/0000-00"
    )
    pix = models.CharField(
        max_length=255, 
        blank=True, 
        null=True, 
        help_text="Chave PIX (CPF, CNPJ, telefone, email ou chave aleatória)"
    )
    conta_bancaria = models.CharField(
        max_length=255, 
        blank=True, 
        null=True, 
        help_text="Dados da conta bancária"
    )
    
    # Novos campos para crawler
    login_crawler = models.CharField(
        max_length=255, 
        blank=True, 
        null=True, 
        help_text="Login para acesso ao sistema da distribuidora"
    )
    senha_crawler = models.CharField(
        max_length=255, 
        blank=True, 
        null=True, 
        help_text="Senha para acesso ao sistema da distribuidora"
    )
    
    # Campo para controlar se os dados de crawler foram configurados no primeiro acesso
    crawler_configurado = models.BooleanField(
        default=False, 
        db_index=True,
        help_text="Indica se os dados de login da distribuidora foram configurados no primeiro acesso"
    )

    percentual_desconto = models.DecimalField(
        max_digits=5, 
        decimal_places=2, 
        default=15, 
        null=True,
        help_text="Percentual de desconto aplicado ao consumidor"
    )
    
    # Campos de timestamp
    created_at = models.DateTimeField(
        auto_now_add=True,
        help_text="Data e hora de criação da unidade consumidora"
    )
    updated_at = models.DateTimeField(
        auto_now=True,
        help_text="Data e hora da última atualização"
    )

    class Meta:
        indexes = [
            models.Index(fields=['distribuidora']),
            models.Index(fields=['cliente']),
            models.Index(fields=['usina']),
            models.Index(fields=['concorrente']),
            models.Index(fields=['consumo_medio']),
            models.Index(fields=['parceiro']),
            models.Index(fields=['cliente', 'distribuidora']),
            models.Index(fields=['cliente', 'concorrente']),
            models.Index(fields=['parceiro', 'cliente']),
            # Índices para os campos financeiros
            models.Index(fields=['cpf']),
            models.Index(fields=['cnpj']),
            # Índice para login_crawler (para buscas de automação)
            models.Index(fields=['login_crawler']),
            # Índice para crawler_configurado (para verificação de primeiro acesso)
            models.Index(fields=['crawler_configurado']),
            # Índices para timestamps
            models.Index(fields=['created_at']),
            models.Index(fields=['updated_at']),
        ]
        verbose_name = "Unidade Consumidora"
        verbose_name_plural = "Unidades Consumidoras"

    def __str__(self):
        return f"{self.user.username} - {self.distribuidora.nome}"

    def get_faturas(self):
        """
        Retorna todas as faturas da unidade consumidora.
        
        Returns:
            QuerySet: Faturas da unidade
        """
        from faturas.models import Fatura
        return Fatura.objects.filter(unidade_consumidora=self)

    def get_fatura_atual(self):
        """
        Retorna a fatura mais recente da unidade.
        
        Returns:
            Fatura: Fatura mais recente ou None
        """
        from faturas.models import Fatura
        return Fatura.objects.filter(
            unidade_consumidora=self
        ).order_by('-mes_referencia').first()

    def get_historico_consumo(self, meses=12):
        """
        Retorna o histórico de consumo dos últimos meses.
        
        Args:
            meses (int): Número de meses para buscar
            
        Returns:
            QuerySet: Faturas dos últimos meses
        """
        from faturas.models import Fatura
        return Fatura.objects.filter(
            unidade_consumidora=self
        ).order_by('-mes_referencia')[:meses]

    def get_consumo_medio_calculado(self):
        """
        Calcula o consumo médio baseado no histórico de faturas.
        
        Returns:
            Decimal: Consumo médio calculado
        """
        from faturas.models import Fatura
        resultado = Fatura.objects.filter(
            unidade_consumidora=self
        ).aggregate(media=Avg('consumo_kwh'))
        return resultado['media'] or self.consumo_medio

    def get_economia_total(self):
        """
        Calcula a economia total gerada pela compensação solar.
        
        Returns:
            dict: Dados de economia (valor, percentual, etc.)
        """
        from faturas.models import Fatura
        faturas = Fatura.objects.filter(unidade_consumidora=self)
        
        total_original = faturas.aggregate(
            total=Sum('valor_original')
        )['total'] or 0
        
        total_final = faturas.aggregate(
            total=Sum('valor_final')
        )['total'] or 0
        
        economia = total_original - total_final
        percentual_economia = (economia / total_original * 100) if total_original > 0 else 0
        
        return {
            'valor_original_total': total_original,
            'valor_final_total': total_final,
            'economia_total': economia,
            'percentual_economia': round(percentual_economia, 2),
        }

    def get_estatisticas(self):
        """
        Retorna estatísticas da unidade consumidora.
        
        Returns:
            dict: Estatísticas da unidade
        """
        economia = self.get_economia_total()
        
        return {
            'distribuidora': self.distribuidora.nome,
            'cliente': self.cliente.user.first_name,
            'parceiro': self.parceiro.user.first_name if self.parceiro else None,
            'usina': self.usina.nome if self.usina else None,
            'consumo_medio': self.consumo_medio,
            'percentual_desconto': self.percentual_desconto,
            'concorrente': self.concorrente,
            'crawler_configurado': self.crawler_configurado,
            'economia_total': economia['economia_total'],
            'percentual_economia': economia['percentual_economia'],
            'data_criacao': self.created_at,
        }

    def pode_ser_acessada_por_parceiro(self, parceiro_id):
        """
        Verifica se uma unidade pode ser acessada por um parceiro específico.
        
        Args:
            parceiro_id (int): ID do parceiro
            
        Returns:
            bool: True se pode acessar, False caso contrário
        """
        return self.parceiro and self.parceiro.id == parceiro_id

    def configurar_crawler(self, login, senha):
        """
        Configura os dados de acesso para automação da distribuidora.
        
        Args:
            login (str): Login da distribuidora
            senha (str): Senha da distribuidora
        """
        self.login_crawler = login
        self.senha_crawler = senha
        self.crawler_configurado = True
        self.save(update_fields=['login_crawler', 'senha_crawler', 'crawler_configurado'])

    def limpar_dados_crawler(self):
        """
        Remove os dados de acesso da automação por segurança.
        """
        self.login_crawler = None
        self.senha_crawler = None
        self.crawler_configurado = False
        self.save(update_fields=['login_crawler', 'senha_crawler', 'crawler_configurado'])