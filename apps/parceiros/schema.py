from ninja import Schema
from pydantic import BaseModel, Field, EmailStr, field_validator
from typing import List, Optional, Dict, Any
from datetime import date, datetime
from decimal import Decimal


class ParceiroPerfilResponse(BaseModel):
    """Schema de resposta para perfil completo do parceiro."""
    usuario: dict
    parceiro: dict
    estatisticas: dict


class ParceiroPerfilUpdateSchema(BaseModel):
    """Schema para atualização do perfil do parceiro."""
    first_name: Optional[str] = Field(default=None, max_length=150, description="Primeiro nome")
    last_name: Optional[str] = Field(default=None, max_length=150, description="Último nome")
    email: Optional[EmailStr] = Field(default=None, description="Email")
    telefone: Optional[str] = Field(default=None, max_length=15, description="Telefone")
    endereco: Optional[str] = Field(default=None, max_length=255, description="Endereço")
    cpf: Optional[str] = Field(default=None, max_length=14, description="CPF")
    cnpj: Optional[str] = Field(default=None, max_length=18, description="CNPJ")
    pix: Optional[str] = Field(default=None, max_length=255, description="Chave PIX")
    conta_bancaria: Optional[str] = Field(default=None, description="Dados bancários")
    observacoes: Optional[str] = Field(default=None, description="Observações")

    @field_validator('telefone')
    def validate_telefone(cls, value):
        if value and len(value.strip()) < 10:
            raise ValueError("Telefone deve ter pelo menos 10 dígitos")
        return value


class ParceiroPerfilUpdateResponse(BaseModel):
    """Schema de resposta para atualização do perfil do parceiro."""
    success: bool
    message: str
    usuario: dict


class ParceiroCreateSchema(BaseModel):
    """Schema para criação de um novo parceiro."""
    first_name: str = Field(..., max_length=150, description="Primeiro nome")
    last_name: str = Field(..., max_length=150, description="Último nome")
    email: EmailStr = Field(..., description="Email")
    username: str = Field(..., max_length=150, description="Nome de usuário")
    telefone: str = Field(..., max_length=15, description="Telefone")
    endereco: Optional[str] = Field(default="", max_length=255, description="Endereço")
    organizacao_id: int = Field(..., description="ID da organização")
    cliente_id: Optional[int] = Field(default=None, description="ID do cliente")
    distribuidora_id: Optional[int] = Field(default=None, description="ID da distribuidora")
    percentual_comissao: Optional[Decimal] = Field(default=5.00, description="Percentual de comissão")
    cpf: Optional[str] = Field(default=None, max_length=14, description="CPF")
    cnpj: Optional[str] = Field(default=None, max_length=18, description="CNPJ")
    pix: Optional[str] = Field(default=None, max_length=255, description="Chave PIX")
    conta_bancaria: Optional[str] = Field(default=None, description="Dados bancários")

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


class ParceiroOut(BaseModel):
    """Schema de saída para listagem de parceiros."""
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
    cliente_nome: Optional[str]
    cliente_id: Optional[int]
    distribuidora_nome: Optional[str]
    distribuidora_id: Optional[int]
    percentual_comissao: Decimal
    ativo: bool
    data_inicio: date
    total_unidades: int
    total_comissoes_pendentes: Decimal
    total_comissoes_pagas: Decimal


class ParceiroListResponse(BaseModel):
    """Schema de resposta para listagem paginada de parceiros."""
    total_items: int
    total_pages: int
    current_page: int
    items_per_page: int
    parceiros: List[ParceiroOut]


class ParceiroDetailResponse(BaseModel):
    """Schema de resposta para detalhes de um parceiro."""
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
    cliente: Optional[dict]
    distribuidora: Optional[dict]
    percentual_comissao: Decimal
    ativo: bool
    data_inicio: date
    estatisticas: dict
    unidades_consumidoras: List[dict]
    comissoes_recentes: List[dict]


class ParceiroDashboardResponse(BaseModel):
    """Schema para dados do dashboard do parceiro."""
    parceiro: dict
    resumo: dict
    unidades_recentes: List[dict]
    comissoes_recentes: List[dict]


class ComissaoParceiroOut(BaseModel):
    """Schema para comissões do parceiro."""
    id: int
    unidade_consumidora_nome: str
    unidade_consumidora_username: str
    fatura_id: int
    valor_fatura: Decimal
    percentual_comissao: Decimal
    valor_comissao: Decimal
    mes_referencia: date
    status: str
    data_calculo: datetime
    data_pagamento: Optional[datetime]
    observacoes: Optional[str]


class ComissoesParceiroResponse(BaseModel):
    """Schema de resposta para listagem de comissões do parceiro."""
    total_items: int
    total_pages: int
    current_page: int
    items_per_page: int
    comissoes: List[ComissaoParceiroOut]


class ParceiroFiltrosSchema(BaseModel):
    """Schema para filtros de busca de parceiros."""
    search: Optional[str] = Field(None, description="Busca por nome, email ou username")
    organizacao_id: Optional[int] = Field(None, description="Filtrar por organização")
    cliente_id: Optional[int] = Field(None, description="Filtrar por cliente")
    distribuidora_id: Optional[int] = Field(None, description="Filtrar por distribuidora")
    ativo: Optional[bool] = Field(None, description="Filtrar por status ativo")
    is_active: Optional[bool] = Field(None, description="Filtrar por usuário ativo")
    

class ParceiroResponseSchema(BaseModel):
    """Schema de resposta para operações de parceiro."""
    success: bool
    message: str
    parceiro_id: Optional[int] = None


class ParceiroComissoesResumoResponse(BaseModel):
    """Schema para resumo de comissões do parceiro."""
    periodo: dict
    total_pendente: Decimal
    total_pago: Decimal
    total_geral: Decimal
    comissoes_por_mes: List[dict]
    unidades_com_maior_comissao: List[dict]


class DocumentoParceiroCreateSchema(BaseModel):
    """Schema para criação de documento do parceiro."""
    tipo_documento: str = Field(..., description="Tipo do documento")
    nome_documento: str = Field(..., max_length=255, description="Nome do documento")
    url_documento: Optional[str] = Field(default=None, description="URL do documento")
    observacoes: Optional[str] = Field(default=None, description="Observações")

    @field_validator('tipo_documento')
    def validate_tipo_documento(cls, value):
        tipos_validos = ['proposta', 'termo', 'contrato', 'simulacao', 'cadastro', 'outro']
        if value not in tipos_validos:
            raise ValueError(f"Tipo deve ser um dos: {', '.join(tipos_validos)}")
        return value


class DocumentoParceiroOut(BaseModel):
    """Schema para documentos do parceiro."""
    id: int
    tipo_documento: str
    nome_documento: str
    status: str
    url_documento: Optional[str]
    data_criacao: datetime
    data_assinatura: Optional[datetime]
    observacoes: Optional[str]


class DocumentosParceiroResponse(BaseModel):
    """Schema de resposta para listagem de documentos do parceiro."""
    total_items: int
    total_pages: int
    current_page: int
    items_per_page: int
    documentos: List[DocumentoParceiroOut]