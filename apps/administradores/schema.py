from ninja import Schema
from pydantic import BaseModel, Field, EmailStr, field_validator
from typing import List, Optional, Dict, Any
from datetime import date, datetime


class AdministradorPerfilResponse(BaseModel):
    """Schema de resposta para perfil completo do administrador."""
    usuario: dict
    administrador: dict
    estatisticas: dict


class AdministradorPerfilUpdateSchema(BaseModel):
    """Schema para atualização do perfil do administrador."""
    first_name: Optional[str] = Field(default=None, max_length=150, description="Primeiro nome")
    last_name: Optional[str] = Field(default=None, max_length=150, description="Último nome")
    email: Optional[EmailStr] = Field(default=None, description="Email")
    telefone: Optional[str] = Field(default=None, max_length=15, description="Telefone")
    endereco: Optional[str] = Field(default=None, max_length=255, description="Endereço")

    @field_validator('telefone')
    def validate_telefone(cls, value):
        if value and len(value.strip()) < 10:
            raise ValueError("Telefone deve ter pelo menos 10 dígitos")
        return value


class AdministradorPerfilUpdateResponse(BaseModel):
    """Schema de resposta para atualização do perfil do administrador."""
    success: bool
    message: str
    usuario: dict


class AdministradorCreateSchema(BaseModel):
    """Schema para criação de um novo administrador."""
    first_name: str = Field(..., max_length=150, description="Primeiro nome")
    last_name: str = Field(..., max_length=150, description="Último nome")
    email: EmailStr = Field(..., description="Email")
    username: str = Field(..., max_length=150, description="Nome de usuário")
    telefone: str = Field(..., max_length=15, description="Telefone")
    endereco: Optional[str] = Field(default="", max_length=255, description="Endereço")
    organizacao_id: int = Field(..., description="ID da organização")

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


class AdministradorOut(BaseModel):
    """Schema de saída para listagem de administradores."""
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


class AdministradorListResponse(BaseModel):
    """Schema de resposta para listagem paginada de administradores."""
    total_items: int
    total_pages: int
    current_page: int
    items_per_page: int
    administradores: List[AdministradorOut]


class AdministradorDetailResponse(BaseModel):
    """Schema de resposta para detalhes de um administrador."""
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
    estatisticas: dict


class OrganizacaoEstatisticasResponse(BaseModel):
    """Schema para estatísticas da organização."""
    organizacao: dict
    totais: dict
    usuarios_ativos: dict


class DashboardAdministradorResponse(BaseModel):
    """Schema para dados do dashboard do administrador."""
    organizacao: str
    periodo: dict
    novos_usuarios_30_dias: dict
    total_usuarios: dict
    resumo: dict


class AdministradorFiltrosSchema(BaseModel):
    """Schema para filtros de busca de administradores."""
    search: Optional[str] = Field(None, description="Busca por nome, email ou username")
    organizacao_id: Optional[int] = Field(None, description="Filtrar por organização")
    is_active: Optional[bool] = Field(None, description="Filtrar por status ativo")
    
    
class AdministradorResponseSchema(BaseModel):
    """Schema de resposta para operações de administrador."""
    success: bool
    message: str
    administrador_id: Optional[int] = None