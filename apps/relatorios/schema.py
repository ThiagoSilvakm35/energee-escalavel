from ninja import Schema
from pydantic import BaseModel, Field, validator, EmailStr,field_validator,model_validator
from typing import List, Optional,Any
from datetime import datetime,date
from usinas.models import Usinas
from ninja.errors import HttpError
from decimal import Decimal
from typing import Dict



class ReferenciaClienteSchema(Schema):
    cliente: int = Field(..., gt=0, description="O ID do cliente deve ser um número inteiro positivo.")
    distribuidora: int = Field(..., gt=0, description="O ID da distribuidora deve ser um número inteiro positivo.")

class RelatorioFinanceirochema(BaseModel): 
    cliente: int
    distribuidora: int
    referencia: str 
    
    @field_validator('distribuidora','cliente')
    def id_must_be_positive(cls, value, info):
        if value <= 0:
            raise ValueError(f'O campo {info.field_name} precisa ser um número inteiro positivo')
        return value
    
    @field_validator('referencia')
    def validate_referencia_format(cls, value):
        try:
            # Tenta converter o valor para o formato de data esperado
            datetime.strptime(value, '%Y-%m-%d')
        except ValueError:
            raise ValueError("A referência precisa estar no formato 'YYYY-MM-DD'")
        return value

class RelatorioCreditoSchema(BaseModel): 
    cliente: int
    distribuidora: int
    referencia_inicio: str 
    referencia_fim: str 
    
    @field_validator('distribuidora','cliente')
    def id_must_be_positive(cls, value, info):
        if value <= 0:
            raise ValueError(f'O campo {info.field_name} precisa ser um número inteiro positivo')
        return value
    
    @field_validator('referencia_inicio','referencia_fim')
    def validate_referencia_format(cls, value):
        try:
            # Tenta converter o valor para o formato de data esperado
            datetime.strptime(value, '%Y-%m-%d')
        except ValueError:
            raise ValueError("A referência precisa estar no formato 'YYYY-MM-DD'")
        return value
    @field_validator('referencia_fim')
    def validate_referencia_period(cls, value, values):
        referencia_inicio = values.data['referencia_inicio']
        if referencia_inicio:
            try:
                referencia_inicio_date = datetime.strptime(referencia_inicio, '%Y-%m-%d')
                referencia_fim_date = datetime.strptime(value, '%Y-%m-%d')
            except ValueError:
                raise ValueError("As referências precisam estar no formato 'YYYY-MM-DD'")
            
            if referencia_fim_date <= referencia_inicio_date:
                raise ValueError("A referência final deve ser maior que a referência inicial")
        return value

class RelatorioDowloadSchema(BaseModel):
    cliente: int
    distribuidora: int
    referencia: str 
    
    @field_validator('distribuidora')
    def id_must_be_positive(cls, value, info):
        if value <= 0:
            raise ValueError(f'O campo {info.field_name} precisa ser um número inteiro positivo')
        return value
    
    @field_validator('referencia')
    def validate_referencia_format(cls, value):
        try:
            # Tenta converter o valor para o formato de data esperado
            datetime.strptime(value, '%Y-%m-%d')
        except ValueError:
            raise ValueError("A referência precisa estar no formato 'YYYY-MM-DD'")
        return value
    
class LiberarAcessoSchema(BaseModel):
    cliente: int
    distribuidora: int
    referencia: str 
    status: bool
    
    @field_validator('distribuidora')
    def id_must_be_positive(cls, value, info):
        if value <= 0:
            raise ValueError(f'O campo {info.field_name} precisa ser um número inteiro positivo')
        return value
    
    @field_validator('referencia')
    def validate_referencia_format(cls, value):
        try:
            # Tenta converter o valor para o formato de data esperado
            datetime.strptime(value, '%Y-%m-%d')
        except ValueError:
            raise ValueError("A referência precisa estar no formato 'YYYY-MM-DD'")
        return value
    
class StatusLiberarAcessoSchema(BaseModel):
    cliente: int
    distribuidora: int
    referencia: str 
    
    @field_validator('distribuidora')
    def id_must_be_positive(cls, value, info):
        if value <= 0:
            raise ValueError(f'O campo {info.field_name} precisa ser um número inteiro positivo')
        return value
    
    @field_validator('referencia')
    def validate_referencia_format(cls, value):
        try:
            # Tenta converter o valor para o formato de data esperado
            datetime.strptime(value, '%Y-%m-%d')
        except ValueError:
            raise ValueError("A referência precisa estar no formato 'YYYY-MM-DD'")
        return value

class ConsumidoresListaBeneficiariasSchema(BaseModel):
    cliente: int = Field(..., description="ID do cliente (user_id)")
    distribuidora: int = Field(..., description="ID da distribuidora")
    page: int = Field(default=1, description="Número da página (padrão: 1)")
    page_size: int = Field(default=50, description="Itens por página (padrão: 50, máximo: 100)")
    search: str = Field(default="", description="Busca por nome ou UC")

    @field_validator('cliente', 'distribuidora')
    @classmethod
    def id_must_be_positive(cls, value: int, info):
        if value <= 0:
            raise ValueError(f"O campo '{info.field_name}' precisa ser um número inteiro positivo")
        return value

    @field_validator('page')
    @classmethod
    def page_must_be_positive(cls, value: int):
        if value <= 0:
            raise ValueError("O número da página deve ser um inteiro positivo")
        return value

    @field_validator('page_size')
    @classmethod
    def page_size_must_be_valid(cls, value: int):
        if value <= 0:
            raise ValueError("O tamanho da página deve ser um inteiro positivo")
        if value > 100:
            raise ValueError("O tamanho máximo da página é 100")
        return value
    
class UsinasListaBeneficiariasSchema(BaseModel):
    cliente: int = Field(..., description="ID do cliente (user_id)")
    distribuidora: int = Field(..., description="ID da distribuidora")

    @field_validator('cliente', 'distribuidora')
    @classmethod
    def id_must_be_positive(cls, value: int, info):
        if value <= 0:
            raise ValueError(f"O campo '{info.field_name}' precisa ser um número inteiro positivo")
        return value


class ConsumidorDistribuicaoSchema(BaseModel):
    id: str = Field(..., description="ID do consumidor")
    uc: str = Field(..., description="UC do consumidor")
    nome: str = Field(..., description="Nome do consumidor")
    fator_ajuste: Decimal = Field(..., description="Valor do fator de ajuste")
    energia_acumulada: Decimal = Field(..., description="Valor da energia acumulada")
    fator_ajuste_acumulo: Decimal = Field(..., description="Valor do fator de ajuste acumulado")
    consumo_corrigido: Decimal = Field(..., description="Valor do consumo corrigido")
    consumo_medio: Decimal = Field(..., description="Valor do consumo médio")
    percentual_alocacao: Decimal = Field(..., description="Valor do percentual de alocação")


class ListaBeneficiariasSchema(BaseModel):
    nome_lista: str = Field(..., description="Nome da lista beneficiária")
    cliente: int = Field(..., gt=0, description="ID do cliente (user_id)")
    distribuidora: int = Field(..., gt=0, description="ID da distribuidora")
    consumo_total: Decimal = Field(..., ge=0, description="Total de consumo da lista")
    consumo_total_corrigido: Decimal = Field(..., ge=0, description="Total de consumo corrigido da lista")
    geracao_total: Decimal = Field(..., ge=0, description="Total de geração da lista")
    referencia: date = Field(..., description="Referência no formato YYYY-MM-DD")
    consumidores: List[ConsumidorDistribuicaoSchema] = Field(..., description="Lista de consumidores com seus dados de distribuição")
    usinas: List[int] = Field(..., description="Lista de IDs das usinas")
    
    @field_validator('cliente', 'distribuidora')
    @classmethod
    def id_must_be_positive(cls, value: int, info):
        if value <= 0:
            raise ValueError(f"O campo '{info.field_name}' precisa ser um número inteiro positivo")
        return value

    @field_validator('consumidores')
    @classmethod
    def consumidores_values_must_be_positive(cls, value: List[ConsumidorDistribuicaoSchema], info):
        for consumidor in value:
            if consumidor.consumo_corrigido < 0:
                raise ValueError(f"Valor de consumo corrigido não pode ser negativo para o consumidor {consumidor.id}")
            if consumidor.percentual_alocacao < 0:
                raise ValueError(f"Valor de percentual de alocação não pode ser negativo para o consumidor {consumidor.id}")
        return value

    @field_validator('usinas')
    @classmethod
    def usinas_values_must_be_positive(cls, value: List[int], info):
        # Não há mais energia_gerada, então não precisa validar
        return value

class ValidarDistribuicaoSchema(BaseModel):
    lista_id: int
    cliente: int
    distribuidora: int
    referencia: date
    margem_permitida: Optional[float] = Field(0.10, ge=0, le=1, description="Margem de erro permitida (0-1, padrão: 0.10)")


class ValidarMultiplasListasSchema(BaseModel):
    cliente: int = Field(..., description="ID do cliente")
    distribuidora: int = Field(..., description="ID da distribuidora")
    referencia: date = Field(..., description="Referência da fatura")
    margem_permitida: Optional[float] = Field(0.10, ge=0, le=1, description="Margem de erro permitida (0-1, padrão: 0.10)")
    lista_ids: Optional[List[int]] = Field(None, description="IDs específicos das listas para validar (se None, valida todas)")
    salvar_validacoes: Optional[bool] = Field(False, description="Se deve salvar as validações no banco de dados")


class ResultadoValidacaoListaSchema(BaseModel):
    lista_id: int
    lista_nome: str
    total_consumidores: int
    total_usinas: int
    consumo_total: float
    geracao_total: float
    referencia_lista: str
    total_unidades: int
    unidades_ok: int
    percentual_ok: float
    unidades_sem_fatura: int
    total_usinas_validadas: int
    usinas_ok: int
    percentual_usinas_ok: float
    usinas_sem_fatura: int
    total_esperado_kwh: float
    total_compensado_kwh: float
    total_gerado_esperado_kwh: float
    total_gerado_efetivo_kwh: float
    diferenca_total_kwh: float
    diferenca_total_percentual: float
    diferenca_total_geracao_kwh: float
    diferenca_total_geracao_percentual: float
    status: str  # 'ok', 'parcial', 'erro'
    mensagem: str
    erro: Optional[str] = None


class ValidacaoMultiplasListasResponse(BaseModel):
    status: str
    total_listas: int
    listas_validadas: int
    listas_com_erro: int
    resumo_geral: dict
    resultados: List[ResultadoValidacaoListaSchema]
    tempo_execucao: float


class ReferenciaUsinaSchema(BaseModel):
    usina: int
    
    @field_validator('usina')
    def id_must_be_positive(cls, value, info):
        if value <= 0:
            raise ValueError(f'O campo {info.field_name} precisa ser um número inteiro positivo')
        return value
    
class RelatorioGeracaoSchema(BaseModel):
    cliente: Optional[int] = Field(None, description="ID do cliente")
    referencia: str = Field(..., description="Referência do relatório")
    usina: Optional[int] = Field(None, description="ID da usina")

    @field_validator('usina', 'cliente')
    def id_must_be_positive(cls, value, info):
        if value is not None and value <= 0:
            raise ValueError(f'O campo {info.field_name} precisa ser um número inteiro positivo')
        return value

    @field_validator('cliente')
    def validate_cliente_for_non_geradores(cls, value, info):
        user_tipo = info.context.get('user_tipo') 
        if user_tipo == 'GE' and value is not None:
            raise HttpError(403,"Usuário gerador não deve fornecer o campo cliente.")
        if user_tipo != 'GE' and value is None:
            raise HttpError(403,"O campo cliente é obrigatório para administradores.")
        return value
    
    @field_validator('referencia')
    def validate_referencia_format(cls, value):
        try:
            # Tenta converter o valor para o formato de data esperado
            datetime.strptime(value, '%Y-%m-%d')
        except ValueError:
            raise ValueError("A referência precisa estar no formato 'YYYY-MM-DD'")
        return value

class EditarValidacaoSchema(Schema):
    pode_validar: bool
    margem_erro: Decimal
    
    class Config:
        schema_extra = {
            "example": {
                "pode_validar": True,
                "margem_erro": "0.05"
            }
        }

class ListaBeneficiariasItemResponse(Schema):
    id: int
    nome: str
    cliente: dict
    distribuidora: dict
    data_criacao: str
    data_atualizacao: str
    referencia: str
    consumo_total: str
    geracao_total: str
    ativo: bool
    tem_problemas: bool = False
    total_problemas: int = 0

class ListaBeneficiariasResponse(Schema):
    total_items: int
    total_pages: int
    current_page: int
    page_size: int
    items: List[ListaBeneficiariasItemResponse]
    
    class Config:
        schema_extra = {
            "example": {
                "total_items": 25,
                "total_pages": 3,
                "current_page": 1,
                "page_size": 10,
                "items": [
                    {
                        "id": 1,
                        "nome": "Lista Janeiro 2023",
                        "cliente": {
                            "id": 5,
                            "nome": "Cliente Exemplo"
                        },
                        "distribuidora": {
                            "id": 3,
                            "nome": "CEMIG"
                        },
                        "data_criacao": "2023-01-15 10:30:00",
                        "data_atualizacao": "2023-01-15 10:30:00",
                        "referencia": "2023-01-01",
                        "consumo_total": "1500.00",
                        "geracao_total": "2000.00",
                        "ativo": True,
                        "tem_problemas": False,
                        "total_problemas": 0
                    }
                ]
            }
        }


# Schema para salvar verificações de inconsistências
class SalvarVerificacaoInconsistenciasSchema(Schema):
    """Schema para salvar uma verificação de inconsistências."""
    
    cliente: int = Field(..., description="ID do cliente")
    distribuidora: int = Field(..., description="ID da relação Cliente-Distribuidora")
    referencia: Optional[date] = Field(None, description="Referência específica (opcional)")
    nome: Optional[str] = Field(None, description="Nome descritivo para a verificação (opcional)")
    resultado: Dict[str, Any] = Field(..., description="Resultado detalhado da verificação")

    
class SalvarValidacaoSchema(BaseModel):
    lista_id: int = Field(..., gt=0, description="ID da lista de beneficiárias")
    cliente: int = Field(..., gt=0, description="ID do cliente")
    distribuidora: int = Field(..., gt=0, description="ID da distribuidora (Cliente_Distribuidora)")
    referencia: date = Field(..., description="Referência da fatura no formato YYYY-MM-DD")
    margem_permitida: Optional[float] = Field(0.10, ge=0, le=1, description="Margem de erro permitida (0-1, padrão: 0.10)")

class ReferenciasSemValidacaoSchema(BaseModel):
    cliente: int = Field(..., gt=0, description="ID do cliente")
    distribuidora: int = Field(..., gt=0, description="ID da distribuidora (Cliente_Distribuidora)")
    lista_id: int = Field(..., gt=0, description="ID da lista de beneficiárias")

class ReferenciasSemValidacaoMultiplasSchema(BaseModel):
    cliente: int = Field(..., gt=0, description="ID do cliente")
    distribuidora: int = Field(..., gt=0, description="ID da distribuidora (Cliente_Distribuidora)")

class ValidacaoListaItem(BaseModel):
    id: int
    lista_id: int
    lista_nome: str
    referencia: str
    data_validacao: str
    margem_permitida: float
    total_unidades: int
    unidades_ok: int
    unidades_nok: int
    percentual_acerto: str
    total_unidades_fatura_nao_lista: int
    total_unidades_lista_nao_fatura: int
    total_usinas_lista_sem_fatura: int
    total_usinas_fatura_nao_lista: int

class ValidacaoListaResponse(BaseModel):
    total_items: int
    total_pages: int
    current_page: int
    page_size: int
    items: List[ValidacaoListaItem]

class ReferenciasFaturasResponse(BaseModel):
    referencias: List[str]

class ListarValidacoesFiltroSchema(BaseModel):
    cliente: int = Field(..., gt=0, description="ID do cliente")
    distribuidora: int = Field(..., gt=0, description="ID da distribuidora (Cliente_Distribuidora)")
    referencia_inicio: Optional[date] = Field(None, description="Filtro por data inicial de referência (YYYY-MM-DD)")
    referencia_fim: Optional[date] = Field(None, description="Filtro por data final de referência (YYYY-MM-DD)")
    
    @field_validator('cliente', 'distribuidora')
    @classmethod
    def id_must_be_positive(cls, value: int, info):
        if value <= 0:
            raise ValueError(f"O campo '{info.field_name}' precisa ser um número inteiro positivo")
        return value
    
    @field_validator('referencia_fim')
    @classmethod
    def validate_date_range(cls, value, info):
        if value and info.data.get('referencia_inicio') and value < info.data.get('referencia_inicio'):
            raise ValueError("A data final deve ser maior ou igual à data inicial")
        return value

class UsinaEdicaoSchema(BaseModel):
    id: int = Field(..., description="ID da usina")

class ConsumidorEdicaoSchema(BaseModel):
    id: int = Field(..., gt=0, description="ID do consumidor")
    uc: str = Field(..., description="UC do consumidor")
    nome: str = Field(..., description="Nome do consumidor")
    fator_ajuste: Decimal = Field(..., description="Valor do fator de ajuste")
    energia_acumulada: Decimal = Field(..., description="Valor da energia acumulada")
    fator_ajuste_acumulo: Decimal = Field(..., description="Valor do fator de ajuste acumulado")
    consumo_corrigido: Decimal = Field(..., description="Valor do consumo corrigido")
    consumo_medio: Decimal = Field(..., description="Valor do consumo médio")
    percentual_alocacao: Decimal = Field(..., description="Valor do percentual de alocação")

class EditarListaBeneficiariasSchema(BaseModel):
    nome_lista: str = Field(..., description="Nome da lista beneficiária")
    cliente: int = Field(..., gt=0, description="ID do cliente (user_id)")
    distribuidora: int = Field(..., gt=0, description="ID da distribuidora")
    consumo_total: Decimal = Field(..., ge=0, description="Total de consumo da lista")
    consumo_total_corrigido: Decimal = Field(..., ge=0, description="Total de consumo corrigido da lista")
    geracao_total: Decimal = Field(..., ge=0, description="Total de geração da lista")
    referencia: date = Field(..., description="Referência no formato YYYY-MM-DD")
    ativo: Optional[bool] = Field(None, description="Status da lista (ativo/inativo)")
    consumidores: List[ConsumidorEdicaoSchema] = Field(..., description="Lista de consumidores com seus dados de distribuição")
    usinas: List[UsinaEdicaoSchema] = Field(..., description="Lista de usinas")
    
    @field_validator('cliente', 'distribuidora')
    @classmethod
    def id_must_be_positive(cls, value: int, info):
        if value <= 0:
            raise ValueError(f"O campo '{info.field_name}' precisa ser um número inteiro positivo")
        return value

    @field_validator('consumidores')
    @classmethod
    def consumidores_values_must_be_positive(cls, value: List[ConsumidorEdicaoSchema], info):
        for consumidor in value:
            if consumidor.consumo_corrigido < 0:
                raise ValueError(f"Valor de consumo corrigido não pode ser negativo para o consumidor {consumidor.id}")
            if consumidor.percentual_alocacao < 0:
                raise ValueError(f"Valor de percentual de alocação não pode ser negativo para o consumidor {consumidor.id}")
        return value

    @field_validator('usinas')
    @classmethod
    def usinas_values_must_be_positive(cls, value: List[UsinaEdicaoSchema], info):
        # Não há mais energia_gerada, então não precisa validar
        return value

class ImportarCSVSchema(Schema):
    """Schema para importação de arquivos CSV"""
    arquivo_csv: Any = Field(..., description="Arquivo CSV a ser importado")
    
    class Config:
        schema_extra = {
            "example": {
                "arquivo_csv": "arquivo.csv"
            }
        }

class ConsumidorStatusSchema(Schema):
    id: int
    uc_id: Optional[int] = None
    uc: str
    nome: str
    tem_problema: bool = False
    tipo_problema: Optional[str] = None  # 'inativa' ou 'excluida'
    motivo_problema: Optional[str] = None
    energia_destinada: Decimal
    percentual: Decimal
    fator_ajuste: Decimal
    energia_acumulada: Decimal
    fator_ajuste_acumulo: Decimal
    consumo_corrigido: Decimal
    consumo_medio: Decimal

class ProblemaUnidadeSchema(Schema):
    id: int
    uc_id: Optional[int] = None
    uc_codigo: str
    nome: str
    motivo: str
    tipo: str  # 'inativa' ou 'excluida'

class ListaComProblemasResponse(Schema):
    id: int
    nome: str
    cliente: dict
    distribuidora: dict
    data_criacao: str
    referencia: str
    consumo_total: str
    geracao_total: str
    ativo: bool
    tem_problemas: bool = True
    total_problemas: int
    problemas: List[ProblemaUnidadeSchema]

class ListasComProblemasResponse(Schema):
    total_items: int
    total_pages: int
    current_page: int
    page_size: int
    items: List[ListaComProblemasResponse]

class HistoricoPagamentoUsinaItemSchema(Schema):
    referencia: str
    valor_fatura: str
    geracao: Decimal
    geracao_fp: Decimal
    consumo: Decimal
    consumo_fp: Decimal
    acumulado_usina: Decimal
    injetada: Decimal
    armazenamento_mensal: Decimal
    armazenamento_total: Decimal
    creditos_compensado_usina: Decimal
    valor_bruto_usina: Decimal
    preco_bruto: Decimal
    desconto_fatura: Decimal
    preco_fatura: Decimal
    desconto_cliente: Decimal
    preco_cliente: Decimal
    desconto_gestao: Decimal
    preco_gestao: Decimal
    desconto_final: Decimal
    preco_final: Decimal
    consumidores_exclusivos: bool
    status: bool

class HistoricoPagamentoUsinaResponse(Schema):
    usina_id: int
    usina_nome: str
    usina_uc: str
    pagamentos: List[HistoricoPagamentoUsinaItemSchema]
    total_items: int
    total_pages: int
    current_page: int
    page_size: int

class ComparacaoListaBeneficiariasSchema(Schema):
    cliente: int = Field(..., gt=0, description="ID do cliente")
    distribuidora: int = Field(..., gt=0, description="ID da distribuidora")
    referencia: date = Field(..., description="Data de referência para comparação")

class UCComparacaoSchema(Schema):
    uc: str
    nome: str
    status: str  # 'presente', 'ausente'

class UsinaComparacaoSchema(Schema):
    uc: str
    nome: str

class ResultadoComparacaoSchema(Schema):
    lista_id: int
    lista_nome: str
    usina: UsinaComparacaoSchema
    consumidores_presentes_em_ambos: List[UCComparacaoSchema]
    consumidores_apenas_na_lista: List[UCComparacaoSchema]
    consumidores_apenas_no_relatorio: List[UCComparacaoSchema]

class ComparacaoResponseSchema(Schema):
    cliente_id: int
    cliente_nome: str
    distribuidora_id: int
    distribuidora_nome: str
    referencia: date
    total_listas: int
    listas_comparadas: List[ResultadoComparacaoSchema]
    resumo_geral: Dict[str, Any]
