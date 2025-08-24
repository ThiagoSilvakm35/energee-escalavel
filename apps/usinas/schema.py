from ninja import Schema
from pydantic import BaseModel, Field, validator, EmailStr,field_validator
from typing import List, Optional
from datetime import datetime
from usinas.models import Usinas
import re

class Cliente(BaseModel):
    id: int
    nome: str

class Distribuidora(BaseModel):
    id: int
    nome: str

class Gerador(BaseModel):
    id: int
    nome: str

class UsinaSchemaOut(Schema):
    id: int
    nome: str
    uc : str
    geracao_media: float
    status: bool
    gerador: Optional[Gerador]
    cliente: Optional[Cliente]
    distribuidora: Distribuidora
    fonte : str
    created_at: str
    updated_at: str
  
class UsinaResponse(BaseModel):
    total_items: int
    total_pages: int
    current_page: int
    page_size: int
    has_previous: bool
    has_next: bool
    items: List[UsinaSchemaOut]

class UsinasCreateSchema(BaseModel):
    uc: str = Field(max_length=150)
    nome: str = Field(max_length=150)
    potencia: str = Field(max_length=20)
    geracao_media: str = Field(max_length=20)
    fonte: str = Field(max_length=20)
    data_contrato:  str = Field(max_length=20)
    vencimento_contrato: str = Field(max_length=20)
    imposto: str = Field(max_length=20)
    desconto_gestao: str = Field(max_length=20)
    ponta: bool
    consumidores_exclusivos: bool
    distribuidora_id: int
    cliente_id: int
    gerador_id: Optional[int] = None

    @field_validator('nome')
    def check_strings_length(cls, value, info):
        if len(value) > 150:
            raise ValueError(f'O campo {info.field_name} deve ter no máximo 150 caracteres')
        if len(value) < 3:
            raise ValueError(f"O campo {info.field_name} deve ter pelo menos 3 caracteres")
        return value
    
    @field_validator('uc')
    def check_unique_uc(cls, value, info):
        if not value:
            raise ValueError('Este campo é obrigatório')
        if value and Usinas.objects.filter(uc=value):
            raise ValueError('Esta uc já está registrada')
        if not re.match(r'^\d*$', value):
            raise ValueError(f'O campo {info.field_name} deve conter apenas números')
        return value

    @field_validator('data_contrato', 'vencimento_contrato')
    def validate_date_format(cls, value, info):

        if not value:
            raise ValueError('Este campo é obrigatório')
        try:
            datetime.strptime(value, "%Y-%m-%d")
        except ValueError:
            raise ValueError(f"O campo {info.field_name} deve estar no formato YYYY-MM-DD")
        return value
    
    @field_validator('potencia', 'geracao_media', 'imposto', 'desconto_gestao')
    def validate_numeric_string(cls, value, info):
        if not value:
            raise ValueError('Este campo é obrigatório')
        if not value.replace('.', '', 1).isdigit():
            raise ValueError(f"O campo {info.field_name} deve ser um número ou um número decimal")
        return value
    
    @field_validator('fonte')
    def validate_fonte(cls, value, info):
        if not value:
            raise ValueError('Este campo é obrigatório')
        value = str(value).upper()
        if value not in ['SL', 'BG']:
            raise ValueError(f"O campo {info.field_name} deve ser cadastrado com 'SL' para Solar ou 'BG' para Biogás")
        return value
    
    @field_validator('ponta','consumidores_exclusivos', mode='before')
    def validate_boolean(cls, value, info):
        if not isinstance(value, bool):
            raise ValueError(f"O campo {info.field_name} deve ser um valor booleano (True ou False).")
        return value
    
    @field_validator('distribuidora_id', 'cliente_id')
    def id_must_be_positive(cls, value, info):
        if not value:
            # Determinar o artigo correto com base no nome do campo
            artigo = "uma" if "distribuidora" in info.field_name else "um"
            entidade = info.field_name.replace('_id', '')
            raise ValueError(f'Você precisa selecionar {artigo} {entidade}')
        if value <= 0:
            raise ValueError(f'O campo {info.field_name} precisa ser um número inteiro positivo')
        return value


class UsinasUpdateSchema(BaseModel):
    uc: str = Field(max_length=150)
    nome: str = Field(max_length=150)
    potencia: str = Field(max_length=20)
    geracao_media: str = Field(max_length=20)
    fonte: str = Field(max_length=20)
    data_contrato:  str = Field(max_length=20)
    vencimento_contrato: str = Field(max_length=20)
    imposto: str = Field(max_length=20)
    desconto_gestao: str = Field(max_length=20)
    ponta: bool
    status: bool
    consumidores_exclusivos: bool
    distribuidora_id: int
    cliente_id: int
    gerador_id: Optional[int] = None

    @field_validator('nome')
    def check_strings_length(cls, value, info):
        if len(value) > 150:
            raise ValueError(f'O campo {info.field_name} deve ter no máximo 150 caracteres')
        if len(value) < 3:
            raise ValueError(f"O campo {info.field_name} deve ter pelo menos 3 caracteres")
        return value
    
    @field_validator('uc')
    def check_unique_uc(cls, value, info):
        if not value:
            raise ValueError('Este campo é obrigatório')
        if not re.match(r'^\d*$', value):
            raise ValueError(f'O campo {info.field_name} deve conter apenas números')
        return value

    @field_validator('data_contrato', 'vencimento_contrato')
    def validate_date_format(cls, value, info):

        if not value:
            raise ValueError('Este campo é obrigatório')
        try:
            datetime.strptime(value, "%Y-%m-%d")
        except ValueError:
            raise ValueError(f"O campo {info.field_name} deve estar no formato YYYY-MM-DD")
        return value
    
    @field_validator('potencia', 'geracao_media', 'imposto', 'desconto_gestao')
    def validate_numeric_string(cls, value, info):
        if not value:
            raise ValueError('Este campo é obrigatório')
        if not value.replace('.', '', 1).isdigit():
            raise ValueError(f"O campo {info.field_name} deve ser um número ou um número decimal")
        return value
    
    @field_validator('fonte')
    def validate_fonte(cls, value, info):
        if not value:
            raise ValueError('Este campo é obrigatório')
        value = str(value).upper()
        if len(value) != 2:
            raise ValueError(f"O campo {info.field_name} deve ser cadastrado com 'SL' para Solar ou 'BG' para Biogás")
        return value
    
    @field_validator('ponta','consumidores_exclusivos', mode='before')
    def validate_boolean(cls, value, info):
        if not isinstance(value, bool):
            raise ValueError(f"O campo {info.field_name} deve ser um valor booleano (True ou False).")
        return value
    
    @field_validator('distribuidora_id', 'cliente_id')
    def id_must_be_positive(cls, value, info):
        if not value:
            # Determinar o artigo correto com base no nome do campo
            artigo = "uma" if "distribuidora" in info.field_name else "um"
            entidade = info.field_name.replace('_id', '')
            raise ValueError(f'Você precisa selecionar {artigo} {entidade}')
        if value <= 0:
            raise ValueError(f'O campo {info.field_name} precisa ser um número inteiro positivo')
        return value


class UsinasSchemaResponse(BaseModel):
    msg: str
    id: int
    nome: str
    uc: str
    potencia: str
    geracao_media: str
    fonte: str
    data_contrato: str
    vencimento_contrato: str
    imposto: str
    desconto_gestao: str
    ponta: bool
    status: bool
    consumidores_exclusivos: bool
    distribuidora_id: int
    organizacao_id: int
    cliente_id: int
    gerador_id: Optional[int]
    created_at: str
    updated_at: str

class UsinaDetailSchemaResponse(BaseModel):
    id: int
    nome: str
    uc: str
    cliente: Cliente
    gerador: Optional[Gerador] = None
    distribuidora: Distribuidora
    potencia: str
    geracao_media: str
    data_contrato: str
    vencimento_contrato: str
    fonte: str
    desconto_gestao: str
    imposto: str
    ponta: bool
    consumidores_exclusivos: bool
    status: bool
    created_at: str
    updated_at: str

# Adicionar uma classe para documentação dos filtros no Swagger
class UsinaListFilters(Schema):
    nome: Optional[str] = Field(None, description="Filtrar pelo nome da usina")
    cliente: Optional[int] = Field(None, description="Filtrar pelo ID do cliente")
    cliente_nome: Optional[str] = Field(None, description="Filtrar pelo nome do cliente (nome ou sobrenome)")
    distribuidora: Optional[str] = Field(None, description="Filtrar pelo nome da distribuidora")
    uc: Optional[str] = Field(None, description="Filtrar pelo código UC")
    gerador: Optional[str] = Field(None, description="Filtrar pelo nome do gerador")
    status: Optional[str] = Field(None, description="Filtrar pelo status (ativo/inativo)")
    fonte: Optional[str] = Field(None, description="Filtrar pela fonte (SL/BG)")
    data_contrato_inicio: Optional[str] = Field(None, description="Data inicial do contrato (YYYY-MM-DD)")
    data_contrato_fim: Optional[str] = Field(None, description="Data final do contrato (YYYY-MM-DD)")
    vencimento_contrato_inicio: Optional[str] = Field(None, description="Data inicial de vencimento (YYYY-MM-DD)")
    vencimento_contrato_fim: Optional[str] = Field(None, description="Data final de vencimento (YYYY-MM-DD)")
    potencia_min: Optional[float] = Field(None, description="Potência mínima")
    potencia_max: Optional[float] = Field(None, description="Potência máxima")
    geracao_media_min: Optional[float] = Field(None, description="Geração média mínima")
    geracao_media_max: Optional[float] = Field(None, description="Geração média máxima")
    ponta: Optional[str] = Field(None, description="Filtrar por ponta (true/false)")
    consumidores_exclusivos: Optional[str] = Field(None, description="Filtrar por consumidores exclusivos (true/false)")