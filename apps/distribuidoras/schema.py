from ninja import Schema
from pydantic import BaseModel, Field, validator, EmailStr, field_validator, ConfigDict
from typing import List, Optional
from datetime import datetime
from usinas.models import Usinas
import re

class DistribuidoraSchemaOut(Schema):
    """Schema de saída para distribuidoras básicas."""
    id: int = Field(..., description="ID único da distribuidora")
    nome: str = Field(..., description="Nome da distribuidora")
    status: bool = Field(..., description="Status ativo/inativo da distribuidora")
    associada: bool = Field(..., description="Indica se está associada ao administrador")
  
class DistribuidoraResponse(BaseModel):
    """Resposta paginada para lista de distribuidoras."""
    model_config = ConfigDict(str_strip_whitespace=True)
    
    total_items: int = Field(..., ge=0, description="Total de itens encontrados")
    total_pages: int = Field(..., ge=0, description="Total de páginas")
    current_page: int = Field(..., ge=1, description="Página atual")
    page_size: int = Field(..., ge=1, le=100, description="Tamanho da página")
    has_previous: bool = Field(..., description="Indica se há página anterior")
    has_next: bool = Field(..., description="Indica se há próxima página")
    items: List[DistribuidoraSchemaOut] = Field(..., description="Lista de distribuidoras")

class DistribuidoraClienteSchemaOut(Schema):
    """Schema de saída para distribuidoras de clientes."""
    id: int = Field(..., description="ID do relacionamento cliente-distribuidora")
    distribuidora_id: int = Field(..., description="ID da associação administrador-distribuidora")
    distribuidora_principal_id: int = Field(..., description="ID da distribuidora principal")
    nome: str = Field(..., description="Nome da distribuidora")
    status: bool = Field(..., description="Status da associação cliente-distribuidora")
    distribuidora_status: bool = Field(..., description="Status da distribuidora principal")
    desconto: str = Field(..., description="Desconto aplicado ao cliente")
    login: str = Field(..., description="Login do cliente na distribuidora")
    administrador: dict = Field(..., description="Dados do administrador responsável")
  
class DistribuidoraClienteResponse(BaseModel):
    """Resposta paginada para lista de distribuidoras de clientes."""
    model_config = ConfigDict(str_strip_whitespace=True)
    
    total_items: int = Field(..., ge=0, description="Total de itens encontrados")
    total_pages: int = Field(..., ge=0, description="Total de páginas")
    current_page: int = Field(..., ge=1, description="Página atual")
    page_size: int = Field(..., ge=1, le=100, description="Tamanho da página")
    has_previous: bool = Field(..., description="Indica se há página anterior")
    has_next: bool = Field(..., description="Indica se há próxima página")
    items: List[DistribuidoraClienteSchemaOut] = Field(..., description="Lista de distribuidoras do cliente")

class DistribuidorasCreateSchema(BaseModel):
    """Schema para criação/associação de distribuidoras."""
    model_config = ConfigDict(str_strip_whitespace=True)
    
    distribuidora_id: int = Field(..., gt=0, description="ID da distribuidora a ser associada")
    
    @field_validator('distribuidora_id')
    @classmethod
    def validate_distribuidora_id(cls, value):
        if value <= 0:
            raise ValueError('O ID da distribuidora deve ser um número inteiro positivo')
        return value
    
class DistribuidorasUpdateSchema(BaseModel):
    """Schema para atualização de distribuidoras."""
    model_config = ConfigDict(str_strip_whitespace=True)
    
    status: bool = Field(..., description="Novo status da distribuidora")
    desconto: str = Field(default="0", max_length=10, description="Desconto aplicado (0-100)")
    login: str = Field(default="", max_length=255, description="Login do cliente na distribuidora")
    password: str = Field(default="", max_length=255, description="Senha do cliente na distribuidora")

    @field_validator('status')
    @classmethod
    def validate_status(cls, value):
        if not isinstance(value, bool):
            raise ValueError("O status deve ser um valor booleano (True ou False)")
        return value
    
    @field_validator('desconto')
    @classmethod
    def validate_desconto(cls, value):
        # Remove espaços
        value = value.strip()
        
        # Verifica se é apenas números, vírgulas ou pontos
        if not re.match(r'^\d*[.,]?\d*$', value):
            raise ValueError('O desconto deve conter apenas números')
        
        if len(value) > 10:
            raise ValueError('O desconto deve ter 10 caracteres ou menos')
        
        # Converte vírgula para ponto e valida range
        try:
            desconto_float = float(value.replace(',', '.'))
            if desconto_float < 0 or desconto_float > 100:
                raise ValueError('O desconto deve estar entre 0 e 100')
        except ValueError:
            raise ValueError('Desconto deve ser um número válido')
            
        return value

class DistribuidorasSchemaResponse(BaseModel): 
    """Resposta para operações de CRUD em distribuidoras."""
    model_config = ConfigDict(str_strip_whitespace=True)
    
    msg: str = Field(..., description="Mensagem de sucesso")
    id: int = Field(..., description="ID da distribuidora/associação")
    nome: str = Field(..., description="Nome da distribuidora")
    status: bool = Field(..., description="Status atual")

class DistribuidorasClienteUpdateSchema(BaseModel):
    """Schema para atualização de distribuidoras de clientes."""
    model_config = ConfigDict(str_strip_whitespace=True)
    
    status: bool = Field(..., description="Status da associação")
    desconto: str = Field(..., max_length=10, description="Desconto aplicado (0-100)")

    @field_validator('status')
    @classmethod
    def validate_status(cls, value):
        if not isinstance(value, bool):
            raise ValueError("O status deve ser um valor booleano (True ou False)")
        return value
    
    @field_validator('desconto')
    @classmethod
    def validate_desconto(cls, value):
        # Remove espaços
        value = value.strip()
        
        # Verifica se é apenas números, vírgulas ou pontos
        if not re.match(r'^\d*[.,]?\d*$', value):
            raise ValueError('O desconto deve conter apenas números')
        
        if len(value) > 10:
            raise ValueError('O desconto deve ter 10 caracteres ou menos')
        
        # Converte vírgula para ponto e valida range
        try:
            desconto_float = float(value.replace(',', '.'))
            if desconto_float < 0 or desconto_float > 100:
                raise ValueError('O desconto deve estar entre 0 e 100')
        except ValueError:
            raise ValueError('Desconto deve ser um número válido')
            
        return value

class DistribuidorasClienteSchemaResponse(BaseModel):
    """Resposta para operações de CRUD em distribuidoras de clientes."""
    model_config = ConfigDict(str_strip_whitespace=True)
    
    msg: str = Field(..., description="Mensagem de sucesso")
    id: int = Field(..., description="ID da associação")
    cliente: str = Field(..., description="Nome do cliente")
    distribuidora: str = Field(..., description="Nome da distribuidora")
    status: bool = Field(..., description="Status da associação")
    desconto: str = Field(..., description="Desconto aplicado")

class Cliente(BaseModel):
    """Schema para dados básicos de cliente."""
    model_config = ConfigDict(str_strip_whitespace=True)
    
    id: int = Field(..., description="ID do cliente")
    nome: str = Field(..., description="Nome do cliente")

class Distribuidora(BaseModel):
    """Schema para dados básicos de distribuidora."""
    model_config = ConfigDict(str_strip_whitespace=True)

    id: int = Field(..., description="ID da distribuidora")
    nome: str = Field(..., description="Nome da distribuidora")

class DistribuidoraClienteDetailSchemaResponse(BaseModel):
    """Resposta detalhada para distribuidora de cliente."""
    model_config = ConfigDict(str_strip_whitespace=True)
    
    id: int = Field(..., description="ID da associação")
    desconto: str = Field(..., description="Desconto aplicado")
    status: bool = Field(..., description="Status da associação")
    cliente: Cliente = Field(..., description="Dados do cliente")
    distribuidora: Distribuidora = Field(..., description="Dados da distribuidora")
  
class DistribuidoraDetailSchemaResponse(BaseModel):
    """Resposta detalhada para distribuidora."""
    model_config = ConfigDict(str_strip_whitespace=True)
    
    id: int = Field(..., description="ID da associação")
    status: bool = Field(..., description="Status da associação")
    distribuidora: str = Field(..., description="Nome da distribuidora")
    desconto: str = Field(..., description="Desconto aplicado")
    login: str = Field(..., description="Login do cliente na distribuidora")
    password: str = Field(..., description="Senha do cliente na distribuidora")

class DistribuidoraDisponiveisOut(Schema):
    """Schema de saída para distribuidoras disponíveis."""
    id: int = Field(..., description="ID da distribuidora")
    nome: str = Field(..., description="Nome da distribuidora")
    status: bool = Field(..., description="Status da distribuidora")
  
class DistribuidorasDisponiveisResponse(BaseModel):
    """Resposta paginada para distribuidoras disponíveis."""
    model_config = ConfigDict(str_strip_whitespace=True)
    
    total_items: int = Field(..., ge=0, description="Total de itens encontrados")
    total_pages: int = Field(..., ge=0, description="Total de páginas")
    current_page: int = Field(..., ge=1, description="Página atual")
    page_size: int = Field(..., ge=1, le=100, description="Tamanho da página")
    has_previous: bool = Field(..., description="Indica se há página anterior")
    has_next: bool = Field(..., description="Indica se há próxima página")
    items: List[DistribuidoraDisponiveisOut] = Field(..., description="Lista de distribuidoras disponíveis")
