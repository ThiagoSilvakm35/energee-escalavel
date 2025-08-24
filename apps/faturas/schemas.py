from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field
from decimal import Decimal
from datetime import date

# Importar o schema existente do app relatorios
from relatorios.schema import StatusLiberarAcessoSchema

# Schemas para as respostas da API de validação de créditos

class CreditoFaturaSchema(BaseModel):
    """Schema para dados de crédito de fatura"""
    id: int
    cliente: Dict[str, Any]
    distribuidora: Dict[str, Any]
    referencia: Optional[str]
    credito_id: Optional[int]
    uc: Optional[str]
    tipo_compensacao: Optional[str]
    quantidade_kwh: Optional[float]
    tarifa_unitaria: Optional[float]
    valor_total: Optional[float]
    fatura: Optional[Dict[str, Any]]
    unidade_consumidora: Optional[Dict[str, Any]]

class CreditoAzulSchema(BaseModel):
    """Schema para dados de crédito do relatório azul"""
    id: int
    cliente: Dict[str, Any]
    distribuidora: Dict[str, Any]
    referencia: Optional[str]
    credito_id: Optional[int]
    uc: Optional[str]
    saldo_anterior: Optional[float]
    credito_recebido: Optional[float]
    energia_injetada_fora_ponta: Optional[float]
    energia_injetada_ponta: Optional[float]
    consumo_fora_ponta: Optional[float]
    consumo_ponta: Optional[float]
    credito_utilizado: Optional[float]
    saldo_mes: Optional[float]
    saldo_transferido: Optional[float]
    saldo_final: Optional[float]
    unidade_consumidora: Optional[Dict[str, Any]]
    usina: Optional[Dict[str, Any]]

class PaginacaoSchema(BaseModel):
    """Schema para informações de paginação"""
    pagina_atual: int
    tamanho_pagina: int
    total_paginas: int

class ListarValidacaoCreditosResponse(BaseModel):
    """Schema para resposta da API de listar validação de créditos"""
    creditos_fatura: List[CreditoFaturaSchema]
    creditos_azul: List[CreditoAzulSchema]
    total_creditos_fatura: int
    total_creditos_azul: int
    paginacao: PaginacaoSchema

class ResumoClienteSchema(BaseModel):
    """Schema para resumo por cliente"""
    total_creditos: int
    valor_total: float

class ResumoValidacaoCreditosResponse(BaseModel):
    """Schema para resposta da API de resumo de validação de créditos"""
    resumo_geral: Dict[str, Any]
    por_cliente_fatura: Dict[str, ResumoClienteSchema]
    por_cliente_azul: Dict[str, ResumoClienteSchema]

# Schema para filtros opcionais (usado na rota de resumo)
class FiltrosValidacaoSchema(BaseModel):
    """Schema para filtros opcionais de validação"""
    cliente_id: Optional[int] = Field(None, description="ID do cliente para filtrar")
    distribuidora_id: Optional[int] = Field(None, description="ID da distribuidora para filtrar")
    referencia_inicio: Optional[str] = Field(None, description="Data de referência inicial (YYYY-MM-DD)")
    referencia_fim: Optional[str] = Field(None, description="Data de referência final (YYYY-MM-DD)")
