from ninja import Schema
from pydantic import BaseModel, Field, EmailStr, field_validator
from typing import List, Optional, Dict, Any
from datetime import date, datetime
from decimal import Decimal


class UnidadeConsumidoraPerfilResponse(BaseModel):
    """Schema de resposta para perfil completo da unidade consumidora."""
    usuario: dict
    unidade_consumidora: dict
    estatisticas: dict


class UnidadeConsumidoraPerfilUpdateSchema(BaseModel):
    """Schema para atualização do perfil da unidade consumidora."""
    first_name: Optional[str] = Field(default=None, max_length=150, description="Primeiro nome")
    last_name: Optional[str] = Field(default=None, max_length=150, description="Último nome")
    email: Optional[EmailStr] = Field(default=None, description="Email")
    telefone: Optional[str] = Field(default=None, max_length=15, description="Telefone")
    endereco: Optional[str] = Field(default=None, max_length=255, description="Endereço")
    cpf: Optional[str] = Field(default=None, max_length=14, description="CPF")
    cnpj: Optional[str] = Field(default=None, max_length=18, description="CNPJ")
    pix: Optional[str] = Field(default=None, max_length=255, description="Chave PIX")
    conta_bancaria: Optional[str] = Field(default=None, max_length=255, description="Dados bancários")
    consumo_medio: Optional[Decimal] = Field(default=None, description="Consumo médio mensal")

    @field_validator('telefone')
    def validate_telefone(cls, value):
        if value and len(value.strip()) < 10:
            raise ValueError("Telefone deve ter pelo menos 10 dígitos")
        return value


class UnidadeConsumidoraPerfilUpdateResponse(BaseModel):
    """Schema de resposta para atualização do perfil da unidade consumidora."""
    success: bool
    message: str
    usuario: dict


class UnidadeConsumidoraCreateSchema(BaseModel):
    """Schema para criação de uma nova unidade consumidora."""
    first_name: str = Field(..., max_length=150, description="Primeiro nome")
    last_name: str = Field(..., max_length=150, description="Último nome")
    email: EmailStr = Field(..., description="Email")
    username: str = Field(..., max_length=150, description="Nome de usuário/Código UC")
    telefone: str = Field(..., max_length=15, description="Telefone")
    endereco: Optional[str] = Field(default="", max_length=255, description="Endereço")
    distribuidora_id: int = Field(..., description="ID da distribuidora")
    cliente_id: int = Field(..., description="ID do cliente")
    consumo_medio: Decimal = Field(default=0, description="Consumo médio mensal")
    parceiro_id: Optional[int] = Field(default=None, description="ID do parceiro")
    usina_id: Optional[int] = Field(default=None, description="ID da usina")
    cpf: Optional[str] = Field(default=None, max_length=14, description="CPF")
    cnpj: Optional[str] = Field(default=None, max_length=18, description="CNPJ")
    pix: Optional[str] = Field(default=None, max_length=255, description="Chave PIX")
    conta_bancaria: Optional[str] = Field(default=None, max_length=255, description="Dados bancários")
    percentual_desconto: Optional[Decimal] = Field(default=15, description="Percentual de desconto")

    @field_validator('username')
    def validate_username(cls, value):
        if len(value.strip()) < 3:
            raise ValueError("Código UC deve ter pelo menos 3 caracteres")
        return value

    @field_validator('telefone')
    def validate_telefone(cls, value):
        if len(value.strip()) < 10:
            raise ValueError("Telefone deve ter pelo menos 10 dígitos")
        return value


class UnidadeConsumidoraOut(BaseModel):
    """Schema de saída para listagem de unidades consumidoras."""
    id: int
    username: str
    first_name: str
    last_name: str
    email: str
    telefone: str
    endereco: str
    is_active: bool
    date_joined: datetime
    distribuidora_nome: str
    distribuidora_id: int
    cliente_nome: str
    cliente_id: int
    parceiro_nome: Optional[str]
    parceiro_id: Optional[int]
    usina_nome: Optional[str]
    usina_id: Optional[int]
    consumo_medio: Decimal
    percentual_desconto: Decimal
    concorrente: bool
    crawler_configurado: bool
    created_at: datetime
    updated_at: datetime


class UnidadeConsumidoraListResponse(BaseModel):
    """Schema de resposta para listagem paginada de unidades consumidoras."""
    total_items: int
    total_pages: int
    current_page: int
    items_per_page: int
    unidades_consumidoras: List[UnidadeConsumidoraOut]


class UnidadeConsumidoraDetailResponse(BaseModel):
    """Schema de resposta para detalhes de uma unidade consumidora."""
    id: int
    username: str
    first_name: str
    last_name: str
    email: str
    telefone: str
    endereco: str
    is_active: bool
    date_joined: datetime
    foto_perfil_url: Optional[str]
    distribuidora: dict
    cliente: dict
    parceiro: Optional[dict]
    usina: Optional[dict]
    consumo_medio: Decimal
    percentual_desconto: Decimal
    concorrente: bool
    crawler_configurado: bool
    estatisticas: dict
    faturas_recentes: List[dict]
    economia_total: dict


class UnidadeConsumidoraDashboardResponse(BaseModel):
    """Schema para dados do dashboard da unidade consumidora."""
    unidade_consumidora: dict
    resumo: dict
    fatura_atual: Optional[dict]
    historico_consumo: List[dict]
    economia: dict


class FaturaUnidadeOut(BaseModel):
    """Schema para faturas da unidade consumidora."""
    id: int
    mes_referencia: date
    valor_original: Decimal
    valor_final: Decimal
    consumo_kwh: Decimal
    economia: Decimal
    percentual_economia: float
    status: str


class FaturasUnidadeResponse(BaseModel):
    """Schema de resposta para listagem de faturas da unidade."""
    total_items: int
    total_pages: int
    current_page: int
    items_per_page: int
    faturas: List[FaturaUnidadeOut]


class UnidadeConsumidoraFiltrosSchema(BaseModel):
    """Schema para filtros de busca de unidades consumidoras."""
    search: Optional[str] = Field(None, description="Busca por nome, email ou username")
    distribuidora_id: Optional[int] = Field(None, description="Filtrar por distribuidora")
    cliente_id: Optional[int] = Field(None, description="Filtrar por cliente")
    parceiro_id: Optional[int] = Field(None, description="Filtrar por parceiro")
    usina_id: Optional[int] = Field(None, description="Filtrar por usina")
    concorrente: Optional[bool] = Field(None, description="Filtrar por concorrente")
    is_active: Optional[bool] = Field(None, description="Filtrar por status ativo")
    crawler_configurado: Optional[bool] = Field(None, description="Filtrar por crawler configurado")
    

class UnidadeConsumidoraResponseSchema(BaseModel):
    """Schema de resposta para operações de unidade consumidora."""
    success: bool
    message: str
    unidade_consumidora_id: Optional[int] = None


class UnidadeConsumidoraEconomiaResponse(BaseModel):
    """Schema para dados de economia da unidade consumidora."""
    periodo: dict
    economia_total: Decimal
    economia_mensal: Decimal
    economia_por_mes: List[dict]
    faturas_economia: List[dict]


class CrawlerConfigSchema(BaseModel):
    """Schema para configuração do crawler."""
    login_crawler: str = Field(..., description="Login da distribuidora")
    senha_crawler: str = Field(..., description="Senha da distribuidora")

    @field_validator('login_crawler')
    def validate_login(cls, value):
        if len(value.strip()) < 3:
            raise ValueError("Login deve ter pelo menos 3 caracteres")
        return value

    @field_validator('senha_crawler')
    def validate_senha(cls, value):
        if len(value.strip()) < 4:
            raise ValueError("Senha deve ter pelo menos 4 caracteres")
        return value


class CrawlerConfigResponse(BaseModel):
    """Schema de resposta para configuração do crawler."""
    success: bool
    message: str
    crawler_configurado: bool