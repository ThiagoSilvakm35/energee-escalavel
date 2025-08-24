from ninja import Schema
from pydantic import BaseModel, Field, EmailStr, field_validator
from typing import List, Optional, Dict, Any
from datetime import date, datetime


class ClientePerfilResponse(BaseModel):
    """Schema de resposta para perfil completo do cliente."""
    usuario: dict
    cliente: dict
    estatisticas: dict


class ClientePerfilUpdateSchema(BaseModel):
    """Schema para atualização do perfil do cliente."""
    first_name: Optional[str] = Field(default=None, max_length=150, description="Primeiro nome")
    last_name: Optional[str] = Field(default=None, max_length=150, description="Último nome")
    email: Optional[EmailStr] = Field(default=None, description="Email")
    telefone: Optional[str] = Field(default=None, max_length=15, description="Telefone")
    endereco: Optional[str] = Field(default=None, max_length=255, description="Endereço")
    tipo: Optional[str] = Field(default=None, description="Tipo do cliente (empresa/associacao)")

    @field_validator('telefone')
    def validate_telefone(cls, value):
        if value and len(value.strip()) < 10:
            raise ValueError("Telefone deve ter pelo menos 10 dígitos")
        return value

    @field_validator('tipo')
    def validate_tipo(cls, value):
        if value and value not in ['empresa', 'associacao']:
            raise ValueError("Tipo deve ser 'empresa' ou 'associacao'")
        return value


class ClientePerfilUpdateResponse(BaseModel):
    """Schema de resposta para atualização do perfil do cliente."""
    success: bool
    message: str
    usuario: dict


class ClienteCreateSchema(BaseModel):
    """Schema para criação de um novo cliente."""
    first_name: str = Field(..., max_length=150, description="Primeiro nome")
    last_name: str = Field(..., max_length=150, description="Último nome")
    email: EmailStr = Field(..., description="Email")
    username: str = Field(..., max_length=150, description="Nome de usuário")
    telefone: str = Field(..., max_length=15, description="Telefone")
    endereco: Optional[str] = Field(default="", max_length=255, description="Endereço")
    organizacao_id: int = Field(..., description="ID da organização")
    tipo: str = Field(default="empresa", description="Tipo do cliente")

    @field_validator('username')
    def validate_username(cls, value):
        if len(value.strip()) < 3:
            raise ValueError("Username deve ter pelo menos 3 caracteres")
        return value

    @field_validator('telefone')
    def validate_telefone(cls, value):
        if len(value.strip()) < 10:
            raise ValueError("Telefone deve ter pelo menos 10 dígitos")
        return value

    @field_validator('tipo')
    def validate_tipo(cls, value):
        if value not in ['empresa', 'associacao']:
            raise ValueError("Tipo deve ser 'empresa' ou 'associacao'")
        return value


class ClienteOut(BaseModel):
    """Schema de saída para listagem de clientes."""
    id: int
    username: str
    first_name: str
    last_name: str
    email: str
    telefone: str
    endereco: str
    is_active: bool
    date_joined: datetime
    organizacao_nome: str
    organizacao_id: int
    tipo: str
    tipo_display: str
    total_unidades: int
    total_geradores: int
    total_parceiros: int


class ClienteListResponse(BaseModel):
    """Schema de resposta para listagem paginada de clientes."""
    total_items: int
    total_pages: int
    current_page: int
    items_per_page: int
    clientes: List[ClienteOut]


class ClienteDetailResponse(BaseModel):
    """Schema de resposta para detalhes de um cliente."""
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
    organizacao: dict
    tipo: str
    tipo_display: str
    estatisticas: dict
    unidades_consumidoras: List[dict]


class ClienteDashboardResponse(BaseModel):
    """Schema para dados do dashboard do cliente."""
    cliente: dict
    resumo: dict
    unidades_recentes: List[dict]


class UnidadeConsumidoraClienteOut(BaseModel):
    """Schema para unidades consumidoras do cliente."""
    id: int
    username: str
    nome: str
    email: str
    telefone: str
    distribuidora: str
    consumo_medio: float
    percentual_desconto: float
    usina: Optional[str]
    parceiro: Optional[str]
    economia_total: float
    percentual_economia: float
    status: str
    data_criacao: datetime


class UnidadesConsumidorasClienteResponse(BaseModel):
    """Schema de resposta para listagem de unidades do cliente."""
    total_items: int
    total_pages: int
    current_page: int
    items_per_page: int
    unidades_consumidoras: List[UnidadeConsumidoraClienteOut]


class EstatisticasDetalhadasClienteResponse(BaseModel):
    """Schema para estatísticas detalhadas do cliente."""
    cliente: dict
    resumo_geral: dict
    por_distribuidora: List[dict]
    total_consumo: float
    total_economia: float


class ClienteFiltrosSchema(BaseModel):
    """Schema para filtros de busca de clientes."""
    search: Optional[str] = Field(None, description="Busca por nome, email ou username")
    organizacao_id: Optional[int] = Field(None, description="Filtrar por organização")
    tipo: Optional[str] = Field(None, description="Filtrar por tipo")
    is_active: Optional[bool] = Field(None, description="Filtrar por status ativo")
    
    
class ClienteResponseSchema(BaseModel):
    """Schema de resposta para operações de cliente."""
    success: bool
    message: str
    cliente_id: Optional[int] = None


class ClienteEconomiaResponse(BaseModel):
    """Schema para dados de economia do cliente."""
    periodo: dict
    economia_total: float
    economia_mensal: float
    unidades_com_maior_economia: List[dict]
    distribuidoras_economia: List[dict]