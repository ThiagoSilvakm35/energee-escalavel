from pydantic import BaseModel,Field
from typing import List
from decimal import Decimal
from datetime import date

class SalvaAgrupadaSchema(BaseModel):
    cliente: int

class UpdateUsuariosSchema(BaseModel):
    cliente: int
    ucs_ligadas: List[str]
    ucs_desligadas: List[str]
    ucs_nao_cadastradas: List[str]

class GetUCSchema(BaseModel):
    cliente: int


class SalvaUsinaSchema(BaseModel):
    uc: str = Field(..., description="Código da Unidade Consumidora")
    cliente: int = Field(..., description="id do cliente")
    referencia: str = Field(..., description="Data de referência")
    valor: float = Field(..., description="Valor da conta")
    Saldo_Final: int = Field(..., description="Saldo final da unidade")
    Saldo_Mes: int = Field(..., description="Saldo do mês")
    Energia_AtivaFP: int = Field(..., description="Energia ativa fornecida")
    Energia_InjetadaFP: int = Field(..., description="Energia injetada fornecida")

    class Config:
        json_schema_extra = {
            "example": {
                "uc": "103710124",
                "cliente":"1",
                "referencia": "092024",
                "valor": "378.29",
                "Saldo_Final": "11831",
                "Saldo_Mes": "0",
                "Energia_AtivaFP": "2160",
                "Energia_InjetadaFP": "20440"
            }
        }


class SalvaAzulSchema(BaseModel):

    uc: str = Field(..., description="Código da Unidade Consumidora")
    cliente: int = Field(..., description="id do cliente")
    referencia: str = Field(..., description="Mês e ano de referência no formato MMYYYY")
    Saldo_Final: int = Field(..., description="Saldo final da unidade")
    Saldo_Mes: int = Field(..., description="Saldo do mês")
    Energia_AtivaFP: int = Field(..., description="Energia ativa fornecida")
    Energia_InjetadaFP: int = Field(..., description="Energia injetada fornecida")
    Saldo_Anterior: int = Field(..., description="Saldo anterior da unidade")
    Cred_Receb: int = Field(..., description="Credito Recebido pela unidade")
    Credito_Utilizado: int = Field(..., description="Credito utilizado pela unidade")
    Saldo_Transferido: int = Field(..., description="Saldo Transferido pela unidade")


class SalvaFaturaSchema(BaseModel):
    cliente: int = Field(..., description="ID do Cliente")
    caminho: str = Field(..., description="Caminho do arquivo PDF no servidor")
