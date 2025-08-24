from ninja import Schema
from pydantic import BaseModel, Field, EmailStr, field_validator
from typing import List, Optional, Dict, Any
from datetime import date, datetime


class GeradorPerfilResponse(BaseModel):
    """Schema de resposta para perfil completo do gerador."""
    usuario: dict
    gerador: dict
    estatisticas: dict


class GeradorPerfilUpdateSchema(BaseModel):
    """Schema para atualização do perfil do gerador."""
    first_name: Optional[str] = Field(default=None, max_length=150, description="Primeiro nome")
    last_name: Optional[str] = Field(default=None, max_length=150, description="Último nome")
    email: Optional[EmailStr] = Field(default=None, description="Email")
    telefone: Optional[str] = Field(default=None, max_length=15, description="Telefone")
    endereco: Optional[str] = Field(default=None, max_length=255, description="Endereço")
    cpf_cnpj: Optional[str] = Field(default=None, max_length=30, description="CPF ou CNPJ")

    @field_validator('telefone')
    def validate_telefone(cls, value):
        if value and len(value.strip()) < 10:
            raise ValueError("Telefone deve ter pelo menos 10 dígitos")
        return value

    @field_validator('cpf_cnpj')
    def validate_cpf_cnpj(cls, value):
        if value and len(value.strip()) < 11:
            raise ValueError("CPF/CNPJ deve ter pelo menos 11 caracteres")
        return value


class GeradorPerfilUpdateResponse(BaseModel):
    """Schema de resposta para atualização do perfil do gerador."""
    success: bool
    message: str
    usuario: dict


class GeradorCreateSchema(BaseModel):
    """Schema para criação de um novo gerador."""
    first_name: str = Field(..., max_length=150, description="Primeiro nome")
    last_name: str = Field(..., max_length=150, description="Último nome")
    email: EmailStr = Field(..., description="Email")
    username: str = Field(..., max_length=150, description="Nome de usuário")
    telefone: str = Field(..., max_length=15, description="Telefone")
    endereco: Optional[str] = Field(default="", max_length=255, description="Endereço")
    cpf_cnpj: str = Field(..., max_length=30, description="CPF ou CNPJ")
    distribuidora_id: int = Field(..., description="ID da distribuidora")
    cliente_id: Optional[int] = Field(default=None, description="ID do cliente (opcional)")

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

    @field_validator('cpf_cnpj')
    def validate_cpf_cnpj(cls, value):
        if len(value.strip()) < 11:
            raise ValueError("CPF/CNPJ deve ter pelo menos 11 caracteres")
        return value


class GeradorOut(BaseModel):
    """Schema de saída para listagem de geradores."""
    id: int
    username: str
    first_name: str
    last_name: str
    email: str
    telefone: str
    endereco: str
    cpf_cnpj: str
    is_active: bool
    date_joined: datetime
    distribuidora_nome: str
    distribuidora_id: int
    cliente_nome: Optional[str]
    cliente_id: Optional[int]
    total_usinas: int
    producao_total: float
    created_at: datetime
    updated_at: datetime


class GeradorListResponse(BaseModel):
    """Schema de resposta para listagem paginada de geradores."""
    total_items: int
    total_pages: int
    current_page: int
    items_per_page: int
    geradores: List[GeradorOut]


class GeradorDetailResponse(BaseModel):
    """Schema de resposta para detalhes de um gerador."""
    id: int
    username: str
    first_name: str
    last_name: str
    email: str
    telefone: str
    endereco: str
    cpf_cnpj: str
    is_active: bool
    date_joined: datetime
    foto_perfil_url: Optional[str]
    distribuidora: dict
    cliente: Optional[dict]
    estatisticas: dict
    usinas: List[dict]


class GeradorDashboardResponse(BaseModel):
    """Schema para dados do dashboard do gerador."""
    gerador: dict
    resumo: dict
    usinas: List[dict]


class UsinaGeradorOut(BaseModel):
    """Schema para usinas do gerador."""
    id: int
    nome: str
    potencia_instalada: float
    status: str
    data_criacao: Optional[datetime]


class UsinasGeradorResponse(BaseModel):
    """Schema de resposta para listagem de usinas do gerador."""
    total_usinas: int
    usinas: List[UsinaGeradorOut]


class GeradorFiltrosSchema(BaseModel):
    """Schema para filtros de busca de geradores."""
    search: Optional[str] = Field(None, description="Busca por nome, email ou username")
    distribuidora_id: Optional[int] = Field(None, description="Filtrar por distribuidora")
    cliente_id: Optional[int] = Field(None, description="Filtrar por cliente")
    is_active: Optional[bool] = Field(None, description="Filtrar por status ativo")
    
    
class GeradorResponseSchema(BaseModel):
    """Schema de resposta para operações de gerador."""
    success: bool
    message: str
    gerador_id: Optional[int] = None


class GeradorProducaoResponse(BaseModel):
    """Schema para dados de produção do gerador."""
    periodo: dict
    producao_total: float
    producao_mensal: float
    usinas_producao: List[dict]
    distribuidora_stats: dict