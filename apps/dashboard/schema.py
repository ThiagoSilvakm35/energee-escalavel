from pydantic import FieldValidationInfo,BaseModel,field_validator
from typing import List, Optional
import re
from datetime import datetime


class Distribuidora(BaseModel):
    id: int
    nome: str

class Cliente(BaseModel):
    id: int
    nome: str 

class ValoresMensaisResponse(BaseModel):
    role: str
    referencia: str
    distribuidora : Optional[Distribuidora] = None
    cliente: Optional[Cliente] = None
    geradores_qtd: int
    consumidores_qtd: int
    consumo_cliente: str
    credito_bruto: str
    desconto_do_cliente: str
    soma_faturas: str
    valor_a_receber: str
    acumulado: str
    injecao_total: str
    credito_compensado: str


class ValoresMensaisClienteResponse(BaseModel):
    referencia: str
    distribuidora : Optional[Distribuidora] = None
    cliente: Optional[Cliente] = None
    geradores_qtd: int
    consumidores_qtd: int
    consumo_mensal: str
    credito_recebido: str
    economia_mensal: str
    soma_faturas: str
    valor_a_pagar: str
