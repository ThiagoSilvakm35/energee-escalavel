from ninja import Schema, File, UploadedFile
from rest_framework_simplejwt.tokens import AccessToken
from .models import Users
from usuarios.models import Cliente
from usinas.models import Usinas
from distribuidoras.models import Distribuidora
from pydantic import BaseModel, Field, EmailStr, field_validator, model_validator
from typing import List, Optional, Dict, Any
from ninja.security import HttpBearer
import re
from datetime import date

class ResetPasswordRequestSchema(BaseModel):
    email: str

class ResetPasswordSchema(BaseModel):
    uid: str
    token: str
    new_password: str = Field(..., min_length=8, description="A senha deve ter no mínimo 8 caracteres")

def validate_cpf(cpf: str) -> bool:
    """Valida o CPF com base nos dígitos verificadores."""
    if len(cpf) != 11 or len(set(cpf)) == 1:  # CPF inválido se todos os dígitos forem iguais
        return False

    # Cálculo do primeiro dígito verificador
    soma1 = sum(int(cpf[i]) * (10 - i) for i in range(9))
    dv1 = 11 - (soma1 % 11)
    if dv1 >= 10:
        dv1 = 0

    # Cálculo do segundo dígito verificador
    soma2 = sum(int(cpf[i]) * (11 - i) for i in range(10))
    dv2 = 11 - (soma2 % 11)
    if dv2 >= 10:
        dv2 = 0

    return cpf[-2:] == f"{dv1}{dv2}"


def validate_cnpj(cnpj: str) -> bool:
    """Valida o CNPJ com base nos dígitos verificadores."""
    if len(cnpj) != 14 or len(set(cnpj)) == 1:  # CNPJ inválido se todos os dígitos forem iguais
        return False

    # Cálculo do primeiro dígito verificador
    pesos1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    soma1 = sum(int(cnpj[i]) * pesos1[i] for i in range(12))
    dv1 = 11 - (soma1 % 11)
    if dv1 >= 10:
        dv1 = 0

    # Cálculo do segundo dígito verificador
    pesos2 = [6] + pesos1
    soma2 = sum(int(cnpj[i]) * pesos2[i] for i in range(13))
    dv2 = 11 - (soma2 % 11)
    if dv2 >= 10:
        dv2 = 0

    return cnpj[-2:] == f"{dv1}{dv2}"


class JWTAuth(HttpBearer):
    def authenticate(self, request, token):
        import logging
        from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
        from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken
        
        security_logger = logging.getLogger('security')
        client_ip = request.META.get('REMOTE_ADDR', 'unknown')
        
        try:
            # Validar token JWT
            access_token = AccessToken(token)
            payload = access_token.payload
            user_id = payload.get('user_id')
            
            if user_id is None:
                security_logger.warning(f"JWT token without user_id from IP {client_ip}")
                return None
                
            # Verificar se o usuário existe e está ativo
            try:
                user = Users.objects.get(id=user_id, is_active=True)
            except Users.DoesNotExist:
                security_logger.warning(f"JWT token for non-existent/inactive user {user_id} from IP {client_ip}")
                return None
            
            # Verificar se o token não está blacklisted (se disponível)
            try:
                from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken
                jti = payload.get('jti')
                if jti and BlacklistedToken.objects.filter(token__jti=jti).exists():
                    security_logger.warning(f"Blacklisted JWT token used by user {user_id} from IP {client_ip}")
                    return None
            except ImportError:
                # Token blacklist não está disponível, pular verificação
                pass
            
            # Log de autenticação bem-sucedida (apenas em DEBUG)
            if logging.getLogger().isEnabledFor(logging.DEBUG):
                security_logger.debug(f"Successful JWT authentication for user {user_id} from IP {client_ip}")
                
            return user
            
        except (InvalidToken, TokenError) as e:
            security_logger.warning(f"Invalid JWT token from IP {client_ip}: {str(e)}")
            return None
        except Exception as e:
            security_logger.error(f"JWT authentication error from IP {client_ip}: {str(e)}")
            return None

class LoginSchema(Schema):
    email: str
    password: str

class MFAVerificationSchema(Schema):
    email: str
    password: str
    mfa_code: str

class MFASetupStartSchema(Schema):
    password: str  # Confirmar senha atual para segurança

class MFASetupCompleteSchema(Schema):
    verification_code: str

class MFABackupCodeSchema(Schema):
    email: str
    password: str
    backup_code: str

class MFADisableSchema(Schema):
    password: str
    verification_code: Optional[str] = None  # Código MFA ou backup

class MFAStatusResponse(BaseModel):
    is_enabled: bool
    backup_codes_count: int
    last_used: Optional[str] = None
    is_locked: bool

class MFASetupResponse(BaseModel):
    secret_key: str
    qr_code_url: str
    backup_codes: List[str]

class UserCreateSchema(BaseModel):
    telefone: str = Field(max_length=15)
    endereco: Optional[str] = Field(default="", max_length=255)
    nome: str = Field(max_length=150)
    email: str

    @field_validator('nome')
    def check_strings_length(cls, value, info):
        if len(value) > 150:
            raise ValueError(f'O campo {info.field_name} deve ter no máximo 150 caracteres')
        if len(value) < 3:
            raise ValueError(f"O campo {info.field_name} deve ter pelo menos 3 caracteres")
        return value

    @field_validator('telefone')
    def check_telefone(cls, value: str, info):
        # Remove todos os caracteres que não são números
        cleaned_value = re.sub(r'\D', '', value)
        
        # Verifica se o valor contém até 15 dígitos
        if not re.match(r'^\d{0,15}$', cleaned_value):
            raise ValueError(f'O campo {info.field_name} deve conter apenas números e ter no máximo 15 dígitos')
        
        return cleaned_value


    @field_validator('endereco')
    def check_endereco(cls, value, info):
        if value and len(value) > 255:
            raise ValueError(f'O campo {info.field_name} deve ter no máximo 255 caracteres')
        return value or ""

    @field_validator('email')
    def check_unique_email(cls, v): 
        # Verifica se o e-mail está vazio
        if not v:
            raise ValueError('O campo de e-mail é obrigatório')

        # Verifica se o formato do e-mail é válido
        email_regex = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        if not re.match(email_regex, v):
            raise ValueError('Formato de e-mail inválido')

        # Verifica se o e-mail já está registrado
        if Users.objects.filter(email=v).exists():

            print(Users.objects.filter(email=v))
            raise ValueError('Este e-mail já foi registrado')

        # Retorna o e-mail válido
        return v

class Cliente(BaseModel):
    id: int
    nome: str

class Distribuidora(BaseModel):
    id: int
    nome: str

class Usina(BaseModel):
    id: int
    nome: str

# ===== SCHEMAS SIMPLES PARA RELACIONAMENTOS =====

class ParceiroSimple(BaseModel):
    """Schema simples para representar um parceiro nas respostas da API."""
    id: int
    nome: str

#------ Clientes ---------
class ClientesCreateSchema(UserCreateSchema):
    distribuidoras: List[int]
    tipo: str = Field(default="empresa", description="Tipo do cliente: empresa ou associacao")

    @field_validator('distribuidoras')
    def check_distribuidoras(cls, value, info):
        if not value:
            raise ValueError("A lista de distribuidoras não pode estar vazia")
        return value
    
    @field_validator('tipo')
    def check_tipo(cls, value, info):
        if value not in ['empresa', 'associacao']:
            raise ValueError("Tipo deve ser 'empresa' ou 'associacao'")
        return value

class ClientesUpdateSchema(BaseModel):
    nome: Optional[str] = Field(default=None, max_length=150)
    telefone: Optional[str] = Field(default=None, max_length=15)
    endereco: Optional[str] = Field(default=None, max_length=255)
    email: Optional[EmailStr] = None
    status: Optional[bool]
    distribuidoras: List[int]
    tipo: Optional[str] = Field(default=None, description="Tipo do cliente: empresa ou associacao")

    @field_validator('nome')
    def check_strings_length(cls, value, info):
        if len(value) > 150:
            raise ValueError(f'O campo {info.field_name} deve ter no máximo 150 caracteres')
        if len(value) < 3:
            raise ValueError(f"O campo {info.field_name} deve ter pelo menos 3 caracteres")
        return value

    @field_validator('email')
    def check_unique_email(cls, v):
        return v

    @field_validator('telefone')
    def check_telefone(cls, value, info):
        print(value)
        if not re.match(r'^\d{0,15}$', value):
            raise ValueError(f'O campo {info.field_name} deve conter apenas números e ter no máximo 15 dígitos')
        return value

    @field_validator('endereco')
    def check_endereco(cls, value, info):
        if value and len(value) > 255:
            raise ValueError(f'O campo {info.field_name} deve ter no máximo 255 caracteres')
        return value or ""
    
    @field_validator('status', mode='before')
    def validate_boolean(cls, value, info):
        if not isinstance(value, bool):
            raise ValueError(f"O campo {info.field_name} deve ser um valor booleano (True ou False).")
        return value
    
    @field_validator('distribuidoras')
    def check_distribuidoras(cls, value, info):
        if not value:
            raise ValueError("A lista de distribuidoras não pode estar vazia")
        return value
    
    @field_validator('tipo')
    def check_tipo(cls, value, info):
        if value and value not in ['empresa', 'associacao']:
            raise ValueError("Tipo deve ser 'empresa' ou 'associacao'")
        return value
    
class DistribuidoraSchema(BaseModel):
    id: int
    nome: str
    
class ClientesSchemaResponse(BaseModel):
    msg: str
    id: int
    uc: Optional[str]
    nome: str 
    email: EmailStr
    telefone: str 
    endereco: str 
    status: Optional[bool]
    distribuidoras: list[DistribuidoraSchema]
    tipo: str = "empresa"
    
class ClienteOut(BaseModel):
    id: int
    uc: str
    nome: str
    email: str
    telefone: Optional[str] = ""
    endereco: Optional[str] = ""
    status: bool
    data_criacao: str
    tipo: str = "empresa"

class ClienteResponse(BaseModel):
    total_items: int
    total_pages: int
    current_page: int
    page_size: int
    items: List[ClienteOut]

class ClientesDetailSchemaResponse(BaseModel):
    id: int
    uc: str
    nome: str
    email: str
    telefone: str
    endereco: str
    status: bool
    distribuidoras: List[Distribuidora]
    tipo: str = "empresa"


#------ Geradores ---------
class GeradoresCreateSchema(UserCreateSchema):
    cpf_cnpj: str
    cliente_id: int
    distribuidora_id: int
    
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

    @field_validator('cpf_cnpj')
    def check_cpf_cnpj(cls, value: str, info):
        """
        Valida o campo cpf_cnpj garantindo que:
        - Seja obrigatório
        - Contenha apenas números
        - Seja um CPF (11 dígitos) ou CNPJ (14 dígitos) válido
        """

        if not value or value.strip() == '':
            raise ValueError(f'Este campo é obrigatório')

        # Remove todos os caracteres que não são números
        value = re.sub(r'\D', '', value)

        # Validação de CPF
        if len(value) == 11:
            if not validate_cpf(value):
                raise ValueError(f'O CPF informado é inválido')
            return value

        # Validação de CNPJ
        elif len(value) == 14:
            if not validate_cnpj(value):
                raise ValueError(f'O CNPJ informado é inválido')
            return value

        # Caso não seja CPF nem CNPJ
        raise ValueError(f'O campo {info.field_name} deve ter 11 dígitos para CPF ou 14 dígitos para CNPJ')

    
class GeradoresUpdateSchema(BaseModel):  # Não herdar de CreateSchema
    email: Optional[EmailStr] = None
    uc: Optional[str] = Field(default=None, max_length=150)
    nome: Optional[str] = Field(default=None, max_length=150)
    telefone: Optional[str] = Field(default=None, max_length=15)
    endereco: Optional[str] = Field(default=None, max_length=255)
    distribuidora_id: Optional[int] = None
    cliente_id: Optional[int] = None
    cpf_cnpj: Optional[str] = Field(default=None, max_length=15)
    status: Optional[bool] = None  # ✅ Opcional
    
    class Config:
        from_attributes = True

    # Exemplo de validador para imprimir o valor de nome
    @field_validator('nome', mode='before')
    def validate_nome(cls, value):
        print(f"Validando nome: {value}")
        return value

    @field_validator('email')
    def check_unique_email(cls, v):
        return v
    

    @field_validator('uc')
    def check_unique_uc(cls, value, info):
        return value


    class Config:
        from_attributes = True
  
class GeradorSchemaResponse(BaseModel):
    msg: str
    id: int
    uc: str
    nome: str 
    email: EmailStr
    telefone: str 
    endereco: str 
    status: bool
    distribuidora_id: int
    cliente_id: int
    cpf_cnpj: str
    created_at: str
    updated_at: str

class GeradorOut(BaseModel):
    id: int
    uc: str
    nome: str
    email: str
    telefone: Optional[str] = ""
    endereco: Optional[str] = ""
    cpf_cnpj: str
    status: bool
    data_criacao: str
    cliente: Cliente
    distribuidora: Distribuidora
    created_at: str
    updated_at: str
    
class GeradorResponse(BaseModel):
    total_items: int
    total_pages: int
    current_page: int
    page_size: int
    items: List[GeradorOut]

class GeradoresDetailSchemaResponse(BaseModel):
    id: int
    uc: str
    nome: str 
    email: EmailStr
    telefone: Optional[str] = None
    endereco: Optional[str] = None
    cpf_cnpj: str 
    status: bool
    cliente: Cliente
    distribuidora: Distribuidora
    created_at: str
    updated_at: str
    
#------ Unidade Consumidora --------
class UnidadeConsumidoraCreateSchema(UserCreateSchema):
    uc: str = Field(max_length=150)
    distribuidora_id: int
    cliente_id: int
    concorrente: bool = Field(default=False)
    usina_id: Optional[int] = None
    parceiro_id: Optional[int] = Field(default=None, description="ID do parceiro responsável pela unidade")
    # Campos financeiros (opcionais para clientes tipo associação)
    cpf: Optional[str] = Field(default=None, max_length=14, description="CPF no formato 000.000.000-00")
    cnpj: Optional[str] = Field(default=None, max_length=18, description="CNPJ no formato 00.000.000/0000-00")
    pix: Optional[str] = Field(default=None, max_length=255, description="Chave PIX")
    conta_bancaria: Optional[str] = Field(default=None, max_length=255, description="Dados da conta bancária")
    # Campos de crawler (opcionais)
    login_crawler: Optional[str] = Field(default=None, max_length=255, description="Login para acesso ao sistema da distribuidora")
    senha_crawler: Optional[str] = Field(default=None, max_length=255, description="Senha para acesso ao sistema da distribuidora")
    consumo_medio: Optional[float] = Field(default=None, ge=0, description="Consumo médio em kWh")

    @field_validator('uc')
    def check_unique_uc(cls, value, info):
        if value and Users.objects.filter(username=value):
            raise ValueError('Esta uc já está registrada')
        if not re.match(r'^\d*$', value):
            raise ValueError(f'O campo {info.field_name} deve conter apenas números')
        return value

    @field_validator('distribuidora_id', 'cliente_id')
    def id_must_be_positive(cls, value, info):
        if not value or value == 0:
            # Determinar o artigo correto com base no nome do campo
            artigo = "uma" if "distribuidora" in info.field_name else "um"
            entidade = info.field_name.replace('_id', '')
            raise ValueError(f'Você precisa selecionar {artigo} {entidade}')
        if value <= 0:
            raise ValueError(f'O campo {info.field_name} precisa ser um número inteiro positivo')
        return value
    
    @field_validator('parceiro_id')
    def check_parceiro_id(cls, value, info):
        if value is not None and value <= 0:
            raise ValueError('ID do parceiro deve ser um número positivo')
        return value
    
    @field_validator('cpf')
    def validate_cpf(cls, value, info):
        if value:
            # Remove caracteres especiais
            cpf_limpo = re.sub(r'\D', '', value)
            if len(cpf_limpo) != 11:
                raise ValueError('CPF deve ter 11 dígitos')
            if not validate_cpf(cpf_limpo):
                raise ValueError('CPF inválido')
        return value
    
    @field_validator('cnpj')
    def validate_cnpj(cls, value, info):
        if value:
            # Remove caracteres especiais
            cnpj_limpo = re.sub(r'\D', '', value)
            if len(cnpj_limpo) != 14:
                raise ValueError('CNPJ deve ter 14 dígitos')
            if not validate_cnpj(cnpj_limpo):
                raise ValueError('CNPJ inválido')
        return value

class UnidadeConsumidoraUpdateSchema(UnidadeConsumidoraCreateSchema):
    uc: Optional[str] = Field(default=None, max_length=150) 
    nome: Optional[str] = Field(default=None, max_length=150)
    telefone: Optional[str] = Field(default=None, max_length=15)
    endereco: Optional[str] = Field(default=None, max_length=255)
    email: Optional[EmailStr] = None
    distribuidora_id: Optional[int]
    cliente_id: Optional[int]
    concorrente: Optional[bool] = Field(default=False)
    usina_id: Optional[int] = Field(default=None)
    parceiro_id: Optional[int] = Field(default=None, description="ID do parceiro responsável pela unidade")
    status: bool
    # Campos financeiros (herdados da classe pai, mas agora opcionais na atualização)
    cpf: Optional[str] = Field(default=None, max_length=14, description="CPF no formato 000.000.000-00")
    cnpj: Optional[str] = Field(default=None, max_length=18, description="CNPJ no formato 00.000.000/0000-00")
    pix: Optional[str] = Field(default=None, max_length=255, description="Chave PIX")
    conta_bancaria: Optional[str] = Field(
        default=None, 
        max_length=1000, 
        description="Dados da conta bancária para recebimento"
    )
    id_contrato: Optional[str] = Field(
        default=None, 
        max_length=50, 
        description="Código alfanumérico do contrato do parceiro"
    )
    link_parceiro: Optional[str] = Field(
        default=None, 
        max_length=500, 
        description="Link personalizado do parceiro"
    )
    consumo_medio: Optional[float] = Field(default=None, ge=0, description="Consumo médio em kWh")

    class Config:
        from_attributes = True

    @field_validator('email')
    def check_unique_email(cls, v):
        return v

    @field_validator('usina_id')
    def check_usina_id(cls, v):
        return v

    @field_validator('uc')
    def check_unique_uc(cls, v):
        return v
    
class UnidadeConsumidoraOut(BaseModel):
    id: int
    uc: str
    nome: str
    email: Optional[str] = ""
    telefone: Optional[str] = ""
    endereco: Optional[str] = ""
    consumo_medio: float
    concorrente: bool
    status: bool
    data_criacao: str
    cliente: Cliente
    distribuidora: Distribuidora
    usina: Optional[Usina] = None
    parceiro: Optional[ParceiroSimple] = None
    # Campos financeiros
    cpf: Optional[str] = None
    cnpj: Optional[str] = None
    pix: Optional[str] = None
    conta_bancaria: Optional[str] = None
    id_contrato: Optional[str] = None
    link_parceiro: Optional[str] = None
    # Campos de crawler
    login_crawler: Optional[str] = None
    senha_crawler: Optional[str] = None
    
class UnidadeConsumidoraResponse(BaseModel):
    total_items: int
    total_pages: int
    current_page: int
    page_size: int
    items: List[UnidadeConsumidoraOut]

class UnidadeConsumidoraSchemaResponse(BaseModel):
    msg: str
    id: int
    uc: str
    nome: str 
    email: EmailStr
    telefone: str 
    endereco: str 
    status: bool
    distribuidora_id: int
    cliente_id:  int
    concorrente: bool
    usina_id: Optional[int]
    parceiro_id: Optional[int] = None
    # Campos financeiros
    cpf: Optional[str] = None
    cnpj: Optional[str] = None
    pix: Optional[str] = None
    conta_bancaria: Optional[str] = None
    # Campos de crawler
    login_crawler: Optional[str] = None
    senha_crawler: Optional[str] = None
    consumo_medio: Optional[float] = None  # Adicionado para compatibilidade

class UnidadeConsumidoraDetailSchemaResponse(BaseModel):
    id: int
    uc: str
    nome: str 
    email: Optional[EmailStr] = None 
    telefone: Optional[str] = None
    endereco: Optional[str] = None
    status: bool
    concorrente: bool
    cliente: Cliente
    distribuidora: Distribuidora
    usina: Optional[Usina] = None
    parceiro: Optional[ParceiroSimple] = None
    # IDs para compatibilidade com formulários
    cliente_id: int
    distribuidora_id: int
    usina_id: Optional[int] = None
    parceiro_id: Optional[int] = None
    # Campos financeiros
    cpf: Optional[str] = None
    cnpj: Optional[str] = None
    pix: Optional[str] = None
    conta_bancaria: Optional[str] = None
    # Campos de crawler
    login_crawler: Optional[str] = None
    senha_crawler: Optional[str] = None
    consumo_medio: Optional[float] = None  # Adicionado para detalhamento
    # Campos de timestamp
    created_at: str
    updated_at: str
    

# ===== SCHEMAS PARA PARCEIROS =====

class ParceiroCreateSchema(UserCreateSchema):
    """Schema para criação de um novo parceiro."""
    percentual_comissao: float = Field(
        default=5.0, 
        ge=0.01, 
        le=50.0, 
        description="Percentual de comissão (0.01 a 50.0)"
    )
    observacoes: Optional[str] = Field(
        default=None, 
        max_length=1000, 
        description="Observações sobre o parceiro"
    )
    # Vínculos opcionais
    cliente_id: Optional[int] = Field(
        default=None, 
        description="ID do cliente vinculado ao parceiro"
    )
    distribuidora_id: Optional[int] = Field(
        default=None, 
        description="ID da distribuidora vinculada ao parceiro"
    )
    # Campos financeiros para recebimento de comissões
    cpf: Optional[str] = Field(
        default=None, 
        max_length=14, 
        description="CPF do parceiro no formato 000.000.000-00"
    )
    cnpj: Optional[str] = Field(
        default=None, 
        max_length=18, 
        description="CNPJ do parceiro no formato 00.000.000/0000-00"
    )
    pix: Optional[str] = Field(
        default=None, 
        max_length=255, 
        description="Chave PIX para recebimento das comissões"
    )
    conta_bancaria: Optional[str] = Field(
        default=None, 
        max_length=1000, 
        description="Dados da conta bancária para recebimento"
    )
    id_contrato: Optional[str] = Field(
        default=None, 
        max_length=50, 
        description="Código alfanumérico do contrato do parceiro"
    )
    link_parceiro: Optional[str] = Field(
        default=None, 
        max_length=500, 
        description="Link personalizado do parceiro"
    )

    @field_validator('percentual_comissao')
    def validate_percentual_comissao(cls, value, info):
        if value <= 0 or value > 50:
            raise ValueError('Percentual de comissão deve estar entre 0.01 e 50.0')
        return value

    @field_validator('cliente_id', 'distribuidora_id')
    def validate_ids(cls, value, info):
        if value is not None and value <= 0:
            field_name = info.field_name.replace('_id', '')
            raise ValueError(f'ID do(a) {field_name} deve ser um número positivo')
        return value

    @field_validator('cpf')
    def validate_cpf(cls, value, info):
        if value and not validate_cpf(value):
            raise ValueError('CPF inválido')
        return value

    @field_validator('cnpj')
    def validate_cnpj(cls, value, info):
        if value and not validate_cnpj(value):
            raise ValueError('CNPJ inválido')
        return value

class ParceiroUpdateSchema(BaseModel):
    """Schema para atualização de um parceiro existente."""
    nome: Optional[str] = Field(default=None, max_length=150)
    telefone: Optional[str] = Field(default=None, max_length=15)
    endereco: Optional[str] = Field(default=None, max_length=255)
    email: Optional[EmailStr] = None
    percentual_comissao: Optional[float] = Field(
        default=None, 
        ge=0.01, 
        le=50.0, 
        description="Percentual de comissão"
    )
    ativo: Optional[bool] = None
    observacoes: Optional[str] = Field(
        default=None, 
        max_length=1000, 
        description="Observações sobre o parceiro"
    )
    status: Optional[bool] = None  # Para ativar/desativar o usuário
    # Vínculos opcionais
    cliente_id: Optional[int] = Field(
        default=None, 
        description="ID do cliente vinculado ao parceiro"
    )
    distribuidora_id: Optional[int] = Field(
        default=None, 
        description="ID da distribuidora vinculada ao parceiro"
    )
    # Campos financeiros para recebimento de comissões
    cpf: Optional[str] = Field(
        default=None, 
        max_length=14, 
        description="CPF do parceiro no formato 000.000.000-00"
    )
    cnpj: Optional[str] = Field(
        default=None, 
        max_length=18, 
        description="CNPJ do parceiro no formato 00.000.000/0000-00"
    )
    pix: Optional[str] = Field(
        default=None, 
        max_length=255, 
        description="Chave PIX para recebimento das comissões"
    )
    conta_bancaria: Optional[str] = Field(
        default=None, 
        max_length=1000, 
        description="Dados da conta bancária para recebimento"
    )
    id_contrato: Optional[str] = Field(
        default=None, 
        max_length=50, 
        description="Código alfanumérico do contrato do parceiro"
    )
    link_parceiro: Optional[str] = Field(
        default=None, 
        max_length=500, 
        description="Link personalizado do parceiro"
    )

    @field_validator('nome')
    def check_nome_length(cls, value, info):
        if value is not None and len(value.strip()) < 2:
            raise ValueError('Nome deve ter pelo menos 2 caracteres')
        return value

    @field_validator('telefone')
    def check_telefone(cls, value, info):
        if value is not None and len(value.strip()) < 10:
            raise ValueError('Telefone deve ter pelo menos 10 caracteres')
        return value

    @field_validator('percentual_comissao')
    def validate_percentual_comissao(cls, value, info):
        if value is not None and (value <= 0 or value > 50):
            raise ValueError('Percentual de comissão deve estar entre 0.01 e 50.0')
        return value

    @field_validator('cliente_id', 'distribuidora_id')
    def validate_ids(cls, value, info):
        if value is not None and value <= 0:
            field_name = info.field_name.replace('_id', '')
            raise ValueError(f'ID do(a) {field_name} deve ser um número positivo')
        return value

    @field_validator('cpf')
    def validate_cpf(cls, value, info):
        if value and not validate_cpf(value):
            raise ValueError('CPF inválido')
        return value

    @field_validator('cnpj')
    def validate_cnpj(cls, value, info):
        if value and not validate_cnpj(value):
            raise ValueError('CNPJ inválido')
        return value

class ParceiroOut(BaseModel):
    """Schema de saída para listagem de parceiros."""
    id: int
    uc: str
    nome: str
    email: str
    telefone: Optional[str] = ""
    endereco: Optional[str] = ""
    percentual_comissao: float
    ativo: bool
    status: bool  # Status do usuário (is_active)
    data_criacao: str
    data_inicio: str
    total_unidades: int = 0
    comissao_total_recebida: float = 0.0  # Total de todas as comissões já pagas (histórico completo)
    comissao_pendente: float = 0.0
    # Manter para compatibilidade (será igual a comissao_total_recebida)
    comissao_mes_atual: float = 0.0
    # Campos financeiros
    cpf: Optional[str] = None
    cnpj: Optional[str] = None
    pix: Optional[str] = None
    conta_bancaria: Optional[str] = None
    id_contrato: Optional[str] = None
    link_parceiro: Optional[str] = None
    # Campos do Zapsign
    zapsign_status: Optional[str] = None
    zapsign_error_message: Optional[str] = None

class ParceiroResponse(BaseModel):
    """Schema de resposta para listagem paginada de parceiros."""
    total_items: int
    total_pages: int
    current_page: int
    page_size: int
    filtros_aplicados: dict
    items: List[ParceiroOut]

class ParceiroSchemaResponse(BaseModel):
    """Schema de resposta para criação/edição de parceiro."""
    msg: str
    id: int
    uc: str
    nome: str
    email: EmailStr
    telefone: str
    endereco: str
    status: bool
    percentual_comissao: float
    ativo: bool
    observacoes: Optional[str] = None
    # Campos financeiros
    cpf: Optional[str] = None
    cnpj: Optional[str] = None
    pix: Optional[str] = None
    conta_bancaria: Optional[str] = None
    id_contrato: Optional[str] = None
    link_parceiro: Optional[str] = None
    # Campos do Zapsign
    zapsign_status: Optional[str] = None
    # Vínculos
    cliente_id: Optional[int] = None
    cliente_nome: Optional[str] = None
    distribuidora_id: Optional[int] = None
    distribuidora_nome: Optional[str] = None

class ParceiroDetailSchemaResponse(BaseModel):
    """Schema de resposta para detalhes de um parceiro."""
    id: int
    uc: str
    nome: str
    email: str
    telefone: Optional[str] = None
    endereco: Optional[str] = None
    percentual_comissao: float
    ativo: bool
    status: bool
    data_inicio: str
    observacoes: Optional[str] = None
    # Estatísticas
    total_unidades: int
    total_unidades_ativas: int
    comissao_mes_atual: float
    comissao_total_pendente: float
    comissao_total_paga: float
    valor_total_faturas_mes: float
    # Campos financeiros
    cpf: Optional[str] = None
    cnpj: Optional[str] = None
    pix: Optional[str] = None
    conta_bancaria: Optional[str] = None
    id_contrato: Optional[str] = None
    link_parceiro: Optional[str] = None
    # Campos do Zapsign
    zapsign_status: Optional[str] = None
    zapsign_error_message: Optional[str] = None
    # Vínculos
    cliente_id: Optional[int] = None
    cliente_nome: Optional[str] = None
    distribuidora_id: Optional[int] = None
    distribuidora_nome: Optional[str] = None

# ===== SCHEMAS PARA COMISSÕES =====

class ComissaoParceiroOut(BaseModel):
    """Schema de saída para listagem de comissões."""
    id: int
    unidade_consumidora: str  # UC (username)
    nome_unidade: str  # Nome da unidade consumidora
    valor_fatura: float
    percentual_comissao: float
    valor_comissao: float
    mes_referencia: str
    status: str
    data_calculo: str
    data_pagamento: Optional[str] = None
    observacoes: Optional[str] = None

class ComissaoParceiroResponse(BaseModel):
    """Schema de resposta para listagem paginada de comissões."""
    total_items: int
    total_pages: int
    current_page: int
    page_size: int
    filtros_aplicados: dict
    resumo: dict  # Total pendente, pago, etc.
    items: List[ComissaoParceiroOut]

class ResumoFinanceiroParceiroResponse(BaseModel):
    """Schema para resumo financeiro do parceiro."""
    parceiro_id: int
    parceiro_nome: str
    mes_referencia: Optional[str] = None
    total_unidades: int
    total_unidades_ativas: int
    valor_total_faturas: float
    percentual_comissao_medio: float
    comissao_total: float
    comissao_pendente: float
    comissao_paga: float
    ultimo_pagamento: Optional[str] = None

class DashboardParceiroResponse(BaseModel):
    """Schema para dashboard do parceiro."""
    resumo_atual: ResumoFinanceiroParceiroResponse
    ultimas_comissoes: List[ComissaoParceiroOut]
    grafico_comissoes_ultimos_meses: List[dict]
    top_unidades_por_comissao: List[dict]

class MarcarComissaoPagaRequest(BaseModel):
    """Schema para marcar comissão como paga."""
    observacao: Optional[str] = Field(default=None, max_length=500)

# ===== SCHEMAS PARA OPÇÕES DE FORMULÁRIOS =====

class ParceiroOpcaoSchema(BaseModel):
    """Schema para opções de parceiros em formulários."""
    id: int
    nome: str
    uc: str
    percentual_comissao: float

class ParceirosOpcoesResponse(BaseModel):
    """Schema de resposta para listagem de opções de parceiros."""
    parceiros: List[ParceiroOpcaoSchema]
    total: int

# ===== SCHEMAS PARA UNIDADES CONSUMIDORAS DO PARCEIRO =====

class UnidadeConsumidoraParceiroCreateSchema(BaseModel):
    """Schema específico para parceiros criarem unidades consumidoras."""
    uc: str = Field(max_length=150)
    nome: str = Field(max_length=150)
    email: str
    telefone: str = Field(max_length=15)
    endereco: str = Field(max_length=255)
    distribuidora_id: int
    cliente_id: int
    concorrente: bool = Field(default=False)
    usina_id: Optional[int] = None
    # Campos financeiros (opcionais)
    cpf: Optional[str] = Field(default=None, max_length=14)
    cnpj: Optional[str] = Field(default=None, max_length=18)
    pix: Optional[str] = Field(default=None, max_length=255)
    conta_bancaria: Optional[str] = Field(default=None, max_length=255)
    # Campos de crawler (opcionais)
    login_crawler: Optional[str] = Field(default=None, max_length=255)
    senha_crawler: Optional[str] = Field(default=None, max_length=255)

    @field_validator('uc')
    def check_unique_uc(cls, value, info):
        if value and Users.objects.filter(username=value):
            raise ValueError('Esta UC já está registrada')
        if not re.match(r'^\d*$', value):
            raise ValueError('UC deve conter apenas números')
        return value

    @field_validator('distribuidora_id', 'cliente_id')
    def id_must_be_positive(cls, value, info):
        if not value or value <= 0:
            entidade = info.field_name.replace('_id', '')
            raise ValueError(f'Você precisa selecionar um(a) {entidade} válido(a)')
        return value

    @field_validator('nome')
    def check_nome_length(cls, value, info):
        if len(value) < 3:
            raise ValueError("Nome deve ter pelo menos 3 caracteres")
        return value

    @field_validator('email')
    def check_email_format(cls, value, info):
        email_regex = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        if not re.match(email_regex, value):
            raise ValueError('Formato de e-mail inválido')
        return value

    @field_validator('telefone')
    def check_telefone(cls, value, info):
        cleaned_value = re.sub(r'\D', '', value)
        if not re.match(r'^\d{0,15}$', cleaned_value):
            raise ValueError('Telefone deve conter apenas números e ter no máximo 15 dígitos')
        return cleaned_value
    

# ===== SCHEMAS PARA ÁREA DE PARCEIROS =====

class ParceiroPerfilResponse(BaseModel):
    """Schema de resposta para perfil completo do parceiro."""
    usuario: dict
    parceiro: dict
    estatisticas: dict
    administrador: dict

class ParceiroPerfilUpdateSchema(BaseModel):
    """Schema para atualização do perfil do parceiro."""
    first_name: Optional[str] = Field(default=None, max_length=150)
    last_name: Optional[str] = Field(default=None, max_length=150)
    email: Optional[EmailStr] = None
    telefone: Optional[str] = Field(default=None, max_length=15)
    endereco: Optional[str] = Field(default=None, max_length=255)
    # Campos financeiros
    cpf: Optional[str] = Field(default=None, max_length=14, description="CPF no formato 000.000.000-00")
    cnpj: Optional[str] = Field(default=None, max_length=18, description="CNPJ no formato 00.000.000/0000-00")
    pix: Optional[str] = Field(default=None, max_length=255, description="Chave PIX")
    conta_bancaria: Optional[str] = Field(default=None, max_length=1000, description="Dados da conta bancária")
    id_contrato: Optional[str] = Field(default=None, max_length=50, description="Código alfanumérico do contrato do parceiro")
    link_parceiro: Optional[str] = Field(default=None, max_length=500, description="Link personalizado do parceiro")

    @field_validator('first_name', 'last_name')
    def check_name_length(cls, value, info):
        if value and len(value.strip()) < 2:
            raise ValueError(f"{info.field_name} deve ter pelo menos 2 caracteres")
        return value.strip() if value else None

    @field_validator('telefone')
    def check_telefone(cls, value, info):
        if value:
            cleaned_value = re.sub(r'\D', '', value)
            if not re.match(r'^\d{0,15}$', cleaned_value):
                raise ValueError('Telefone deve conter apenas números e ter no máximo 15 dígitos')
            return cleaned_value
        return value
    
    @field_validator('cpf')
    def validate_cpf_format(cls, value, info):
        if value and not validate_cpf(value):
            raise ValueError('CPF inválido')
        return value
    
    @field_validator('cnpj')
    def validate_cnpj_format(cls, value, info):
        if value and not validate_cnpj(value):
            raise ValueError('CNPJ inválido')
        return value

class ParceiroPerfilUpdateResponse(BaseModel):
    """Schema de resposta para atualização do perfil do parceiro."""
    success: bool
    message: str
    usuario: dict

class DashboardParceiroResumoResponse(BaseModel):
    """Schema de resposta para resumo do dashboard do parceiro."""
    periodo_referencia: dict
    metricas_principais: dict
    status_comissoes_mes: dict
    unidades_consumidoras: dict
    top_unidades_mes: List[dict]
    evolucao_6_meses: List[dict]

class RelatorioComissoesParceiroResponse(BaseModel):
    """Schema de resposta para relatório de comissões do parceiro."""
    parametros: dict
    estatisticas_gerais: dict
    dados_agrupados: List[dict]
    message: Optional[str] = None

class UnidadesParceiroDetalhesResponse(BaseModel):
    """Schema de resposta para listagem detalhada de unidades do parceiro."""
    total_items: int
    total_pages: int
    current_page: int
    page_size: int
    parametros: dict
    items: List[dict]

class ConfiguracoesParceiroResponse(BaseModel):
    """Schema de resposta para configurações do parceiro."""
    usuario: dict
    parceiro: dict
    notificacoes: dict
    sistema: dict

# Schemas para DocumentoParceiro
class DocumentoParceiroCreateSchema(BaseModel):
    """Schema para criação de documento do parceiro."""
    parceiro_id: int = Field(..., description="ID do parceiro")
    tipo_documento: str = Field(..., description="Tipo do documento")
    titulo: str = Field(..., max_length=255, description="Título do documento")
    nome_cliente: str = Field(..., max_length=255, description="Nome do cliente/lead")
    email_cliente: Optional[EmailStr] = Field(None, description="Email do cliente")
    telefone_cliente: Optional[str] = Field(None, max_length=20, description="Telefone do cliente")
    link_externo: Optional[str] = Field(None, description="Link externo do documento")
    observacoes: Optional[str] = Field(None, description="Observações sobre o documento")
    
    # Campos para criação automática de UC
    # NOTA: distribuidora_id e cliente_id são ignorados na criação automática
    # A UC será criada com a primeira distribuidora e cliente do administrador do parceiro
    distribuidora_id: Optional[int] = Field(None, description="ID da distribuidora (IGNORADO: será usado a distribuidora do administrador do parceiro)")
    cliente_id: Optional[int] = Field(None, description="ID do cliente (IGNORADO: será usado o cliente do administrador do parceiro)")
    uc_numero: Optional[str] = Field(None, max_length=20, description="Número da UC para criação automática")
    endereco_completo: Optional[str] = Field(None, description="Endereço completo")
    cpf_cliente: Optional[str] = Field(None, max_length=14, description="CPF do cliente")
    cnpj_cliente: Optional[str] = Field(None, max_length=18, description="CNPJ do cliente")
    pix_cliente: Optional[str] = Field(None, description="PIX do cliente")
    conta_bancaria_cliente: Optional[str] = Field(None, description="Conta bancária do cliente")

    @field_validator('tipo_documento')
    def validate_tipo_documento(cls, value):
        tipos_validos = ['proposta', 'termo', 'contrato', 'simulacao', 'cadastro', 'outro']
        if value not in tipos_validos:
            raise ValueError(f"Tipo deve ser um dos: {', '.join(tipos_validos)}")
        return value

class DocumentoParceiroOut(BaseModel):
    """Schema de saída para documentos do parceiro."""
    id: int
    uuid: str
    tipo_documento: str
    titulo: str
    nome_cliente: str
    email_cliente: Optional[str] = None
    telefone_cliente: Optional[str] = None
    status: str
    data_criacao: str
    data_primeira_leitura: Optional[str] = None
    data_ultima_leitura: Optional[str] = None
    data_assinatura: Optional[str] = None
    total_visualizacoes: int
    foi_lido: bool
    foi_assinado: bool
    link_externo: Optional[str] = None
    observacoes: Optional[str] = None
    # Informações do histórico
    total_eventos_historico: Optional[int] = None
    ultimo_evento: Optional[str] = None
    # Informações sobre criação de UC
    unidade_criada: Optional[bool] = None
    unidade_consumidora_uc: Optional[str] = None  # Username da UC criada
    # Campos para criação de UC
    distribuidora_id: Optional[int] = None
    cliente_id: Optional[int] = None
    uc_numero: Optional[str] = None
    endereco_completo: Optional[str] = None
    cpf_cliente: Optional[str] = None
    cnpj_cliente: Optional[str] = None
    pix_cliente: Optional[str] = None
    conta_bancaria_cliente: Optional[str] = None
    # Campos do parceiro (para admin)
    parceiro_id: Optional[int] = None
    parceiro_nome: Optional[str] = None
    parceiro_uc: Optional[str] = None

class DocumentoParceiroResponse(BaseModel):
    """Schema de resposta para listagem de documentos."""
    total_items: int
    total_pages: int
    current_page: int
    page_size: int
    estatisticas: dict  # Métricas gerais dos documentos
    items: List[DocumentoParceiroOut]

class MetricasDocumentosResponse(BaseModel):
    """Schema para métricas consolidadas do parceiro."""
    parceiro_id: int
    parceiro_nome: str
    periodo: dict
    metricas_documentos: dict  # Total criado, lido, assinado
    taxa_conversao: dict  # Taxa de leitura, taxa de assinatura
    tempo_medio_resposta: dict  # Tempo médio para leitura/assinatura
    top_tipos_documento: List[dict]

class MetricasDocumentosParceiroResponse(BaseModel):
    """Schema para resposta das métricas de documentos do parceiro."""
    success: bool
    metricas: dict  # Métricas organizadas por período (geral, mes_atual, hoje)

class MetricasGeralDocumentosSchema(BaseModel):
    """Schema para métricas gerais de documentos."""
    total_documentos: int
    documentos_lidos: int
    documentos_assinados: int
    taxa_leitura: float
    taxa_assinatura: float
    media_visualizacoes: float

class MetricasPeriodoDocumentosSchema(BaseModel):
    """Schema para métricas de documentos por período."""
    total_documentos: int
    documentos_lidos: int
    documentos_assinados: int

class MarcarAssinaturaSchema(BaseModel):
    """Schema para marcar documento como assinado."""
    observacao: Optional[str] = Field(None, max_length=500, description="Observação sobre a assinatura")

# Schemas para Histórico de Documentos
class HistoricoEventoOut(BaseModel):
    """Schema de saída para eventos do histórico."""
    id: int
    tipo_evento: str
    tipo_evento_display: str
    data_evento: str
    usuario_email: Optional[str] = None
    usuario_nome: Optional[str] = None
    descricao: Optional[str] = None
    total_visualizacoes: Optional[int] = None
    metodo_envio: Optional[str] = None
    email_destino: Optional[str] = None
    ip_address: Optional[str] = None

class HistoricoDocumentoResponse(BaseModel):
    """Schema de resposta para histórico de um documento."""
    documento: dict
    estatisticas: dict
    eventos: List[HistoricoEventoOut]

    @classmethod
    def from_documento(cls, documento):
        # Obter histórico
        historico = documento.obter_historico_detalhado()
        eventos = []
        for evento in historico:
            eventos.append(HistoricoEventoOut(
                id=evento.id,
                tipo_evento=evento.tipo_evento,
                tipo_evento_display=evento.get_tipo_evento_display(),
                data_evento=evento.data_evento.isoformat(),
                usuario_email=evento.usuario_email,
                usuario_nome=evento.usuario_nome,
                descricao=evento.descricao,
                total_visualizacoes=evento.total_visualizacoes,
                metodo_envio=evento.metodo_envio,
                email_destino=evento.email_destino,
                ip_address=evento.ip_address
            ))

        # Estatísticas do documento
        estatisticas = documento.historico_resumo

        # Informações do documento
        documento_data = {
            "uuid": str(documento.uuid),
            "titulo": documento.titulo,
            "nome_cliente": documento.nome_cliente,
            "email_cliente": documento.email_cliente,
            "tipo_documento": documento.tipo_documento,
            "status": documento.status,
            "data_criacao": documento.data_criacao.isoformat(),
            "data_primeira_leitura": documento.data_primeira_leitura.isoformat() if documento.data_primeira_leitura else None,
            "data_assinatura": documento.data_assinatura.isoformat() if documento.data_assinatura else None,
            "total_visualizacoes": documento.total_visualizacoes,
            "link_externo": documento.link_externo,
            "parceiro_id": documento.parceiro.user_id,
            "parceiro_nome": f"{documento.parceiro.user.first_name} {documento.parceiro.user.last_name}".strip(),
            "parceiro_uc": documento.parceiro.user.username
        }

        return cls(
            documento=documento_data,
            estatisticas=estatisticas,
            eventos=eventos
        )

class ProcessarEventoSchema(BaseModel):
    """Schema para processar eventos de documentos."""
    tipo_evento: str = Field(..., description="Tipo do evento")
    usuario_email: Optional[str] = Field(None, description="Email do usuário")
    usuario_nome: Optional[str] = Field(None, description="Nome do usuário")
    descricao: Optional[str] = Field(None, description="Descrição do evento")
    total_visualizacoes: Optional[int] = Field(None, description="Total de visualizações")
    metodo_envio: Optional[str] = Field(None, description="Método de envio")
    email_destino: Optional[str] = Field(None, description="Email de destino")
    ip_address: Optional[str] = Field(None, description="IP do usuário")
    dados_extras: Optional[dict] = Field(None, description="Dados extras do evento")

    @field_validator('tipo_evento')
    def validate_tipo_evento(cls, value):
        tipos_validos = [
            'criado', 'visualizado', 'lido', 'codigo_enviado', 
            'dados_aceitos', 'assinado', 'concluido', 'removido', 'erro', 'outro'
        ]
        if value not in tipos_validos:
            raise ValueError(f"Tipo deve ser um dos: {', '.join(tipos_validos)}")
        return value

# Schemas para Perfil do Administrador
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
    endereco: Optional[str] = Field(default=None, max_length=255, description="Endereço completo")
    
    @field_validator('first_name', 'last_name')
    def check_name_length(cls, value, info):
        if value is not None and len(value.strip()) < 2:
            raise ValueError(f"O campo {info.field_name} deve ter pelo menos 2 caracteres")
        return value.strip() if value else None

    @field_validator('telefone')
    def check_telefone(cls, value, info):
        if value is not None:
            # Remove todos os caracteres que não são números
            cleaned_value = re.sub(r'\D', '', value)
            # Verifica se o valor contém até 15 dígitos
            if not re.match(r'^\d{0,15}$', cleaned_value):
                raise ValueError('O telefone deve conter apenas números e ter no máximo 15 dígitos')
            return cleaned_value
        return value

class AdministradorPerfilUpdateResponse(BaseModel):
    """Schema de resposta para atualização do perfil do administrador."""
    success: bool
    message: str
    usuario: dict

# ==============================|| SCHEMAS PARA PERFIL DO GERADOR ||============================== //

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
    endereco: Optional[str] = Field(default=None, max_length=255, description="Endereço completo")

    @field_validator('first_name', 'last_name')
    def check_name_length(cls, value, info):
        if value and len(value.strip()) < 2:
            raise ValueError(f'{info.field_name} deve ter pelo menos 2 caracteres')
        return value

    @field_validator('telefone')
    def check_telefone(cls, value, info):
        if value:
            # Remove todos os caracteres que não são números
            clean_value = ''.join(filter(str.isdigit, value))
            if len(clean_value) < 10:
                raise ValueError('Telefone deve ter pelo menos 10 dígitos')
        return value

class GeradorPerfilUpdateResponse(BaseModel):
    """Schema de resposta para atualização do perfil do gerador."""
    success: bool
    message: str
    usuario: dict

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
    endereco: Optional[str] = Field(default=None, max_length=255, description="Endereço completo")

    @field_validator('first_name', 'last_name')
    def check_name_length(cls, value, info):
        if value and len(value) < 2:
            raise ValueError("O campo deve ter pelo menos 2 caracteres.")
        return value

    @field_validator('telefone')
    def check_telefone(cls, value, info):
        if value:
            cleaned_phone = re.sub(r'\D', '', value)
            if not 10 <= len(cleaned_phone) <= 11:
                raise ValueError("O telefone deve ter 10 ou 11 dígitos.")
        return value

class ClientePerfilUpdateResponse(BaseModel):
    """Schema de resposta para atualização do perfil do cliente."""
    success: bool
    message: str
    usuario: dict
    
# Schemas para Área dos Consumidores
class FaturaGrafico(BaseModel):
    referencia: str
    valor_original: float
    valor_com_desconto: float
    desconto: float

class FaturaAtual(BaseModel):
    referencia: str
    valor_original: float
    valor_com_desconto: float
    desconto: float

class ResumoDashboard(BaseModel):
    distribuidora: str
    total_faturas: int
    economia_total: float

class ConsumidorDashboardResponse(BaseModel):
    resumo: ResumoDashboard
    fatura_atual: Optional[FaturaAtual]
    grafico_faturas: List[FaturaGrafico]

class ConsumidorConsumoResponse(Schema):
    """Schema para resposta do consumo do consumidor."""
    consumo_atual: Dict[str, Any] = Field(..., description="Dados do consumo atual")
    historico_consumo: List[Dict[str, Any]] = Field(..., description="Histórico de consumo")
    comparativo_mensal: List[Dict[str, Any]] = Field(..., description="Comparativo mensal")
    meta_consumo: Optional[float] = Field(None, description="Meta de consumo estabelecida")
    economia_mensal: List[Dict[str, Any]] = Field(..., description="Economia mensal gerada")
    graficos: Dict[str, Any] = Field(..., description="Dados para gráficos")

class ConsumidorFaturaResponse(Schema):
    """Schema para resposta das faturas do consumidor."""
    faturas: List[Dict[str, Any]] = Field(..., description="Lista de faturas")
    total_faturas: int = Field(..., description="Total de faturas")
    valor_total: float = Field(..., description="Valor total das faturas")
    faturas_pendentes: int = Field(..., description="Número de faturas pendentes")
    valor_pendente: float = Field(..., description="Valor pendente de pagamento")
    proxima_fatura: Optional[Dict[str, Any]] = Field(None, description="Dados da próxima fatura")

class ConsumidorPagamentoResponse(Schema):
    """Schema para resposta dos pagamentos do consumidor."""
    pagamentos: List[Dict[str, Any]] = Field(..., description="Lista de pagamentos")
    total_pagamentos: int = Field(..., description="Total de pagamentos")
    valor_total_pago: float = Field(..., description="Valor total pago")
    formas_pagamento: List[Dict[str, Any]] = Field(..., description="Formas de pagamento disponíveis")
    historico_pagamentos: List[Dict[str, Any]] = Field(..., description="Histórico de pagamentos")

class ConsumidorPerfilResponse(Schema):
    """Schema para resposta do perfil do consumidor."""
    dados_pessoais: Dict[str, Any] = Field(..., description="Dados pessoais do consumidor")
    dados_unidade: Dict[str, Any] = Field(..., description="Dados da unidade consumidora")
    dados_distribuidora: Dict[str, Any] = Field(..., description="Dados da distribuidora")
    dados_usina: Optional[Dict[str, Any]] = Field(None, description="Dados da usina associada")
    dados_financeiros: Dict[str, Any] = Field(..., description="Dados financeiros do consumidor")
    configuracoes: Dict[str, Any] = Field(..., description="Configurações do usuário")

class ConsumidorPerfilUpdateSchema(Schema):
    """Schema para atualização do perfil do consumidor."""
    first_name: Optional[str] = Field(None, description="Nome")
    last_name: Optional[str] = Field(None, description="Sobrenome")
    email: Optional[str] = Field(None, description="Email")
    telefone: Optional[str] = Field(None, description="Telefone")
    endereco: Optional[str] = Field(None, description="Endereço")
    cpf: Optional[str] = Field(None, description="CPF")
    cnpj: Optional[str] = Field(None, description="CNPJ")
    pix: Optional[str] = Field(None, description="Chave PIX")
    conta_bancaria: Optional[str] = Field(None, description="Dados bancários")

class ConsumidorPerfilUpdateResponse(Schema):
    """Schema para resposta da atualização do perfil do consumidor."""
    sucesso: bool = Field(..., description="Indica se a atualização foi bem-sucedida")
    mensagem: str = Field(..., description="Mensagem de retorno")
    dados_atualizados: Dict[str, Any] = Field(..., description="Dados atualizados")

class ConsumidorSetupVerificacaoResponse(Schema):
    """Schema para resposta da verificação de setup do consumidor."""
    setup_completo: bool = Field(..., description="Indica se o setup está completo")
    dados_necessarios: Dict[str, Any] = Field(..., description="Dados necessários para completar o setup")
    
    @field_validator('setup_completo', mode='before')
    def validate_setup_completo(cls, value):
        """Valida e converte o valor para boolean."""
        if isinstance(value, str):
            if value.lower() in ['true', '1', 'yes', 'on']:
                return True
            elif value.lower() in ['false', '0', 'no', 'off']:
                return False
            else:
                raise ValueError(f"Valor inválido para setup_completo: {value}")
        return bool(value)

class ConsumidorSetupCrawlerSchema(Schema):
    """Schema para configuração dos dados de crawler do consumidor."""
    login_crawler: str = Field(..., description="Login para acesso ao sistema da distribuidora")
    senha_crawler: str = Field(..., description="Senha para acesso ao sistema da distribuidora")

class ConsumidorSetupCrawlerResponse(Schema):
    """Schema para resposta da configuração dos dados de crawler."""
    sucesso: bool = Field(..., description="Indica se a configuração foi bem-sucedida")
    mensagem: str = Field(..., description="Mensagem de retorno")
    setup_completo: bool = Field(..., description="Indica se o setup está completo")

class ConsumidorFiltroConsumoSchema(Schema):
    """Schema para filtros de consumo."""
    data_inicio: Optional[date] = Field(None, description="Data de início")
    data_fim: Optional[date] = Field(None, description="Data de fim")
    tipo_grafico: Optional[str] = Field("mensal", description="Tipo de gráfico (mensal, diário, anual)")
    incluir_previsao: bool = Field(False, description="Incluir previsão de consumo")

class ConsumidorFiltroFaturaSchema(Schema):
    """Schema para filtros de faturas."""
    data_inicio: Optional[date] = Field(None, description="Data de início")
    data_fim: Optional[date] = Field(None, description="Data de fim")
    status: Optional[str] = Field(None, description="Status da fatura (pago, pendente, vencido)")
    valor_min: Optional[float] = Field(None, description="Valor mínimo")
    valor_max: Optional[float] = Field(None, description="Valor máximo")

class ConsumidorFiltroPagamentoSchema(Schema):
    """Schema para filtros de pagamentos."""
    data_inicio: Optional[date] = Field(None, description="Data de início")
    data_fim: Optional[date] = Field(None, description="Data de fim")
    forma_pagamento: Optional[str] = Field(None, description="Forma de pagamento")
    valor_min: Optional[float] = Field(None, description="Valor mínimo")
    valor_max: Optional[float] = Field(None, description="Valor máximo")

class FiltrosPagamentosSchema(BaseModel):
    """Schema para filtros de pagamentos."""
    data_inicio: Optional[date] = Field(None, description="Data de início")
    data_fim: Optional[date] = Field(None, description="Data de fim")
    forma_pagamento: Optional[str] = Field(None, description="Forma de pagamento")
    valor_min: Optional[float] = Field(None, description="Valor mínimo")
    valor_max: Optional[float] = Field(None, description="Valor máximo")

# ===== SCHEMAS PARA UPLOAD DE IMAGENS =====

class ImageUploadResponse(BaseModel):
    """Schema de resposta para upload de imagens"""
    success: bool
    message: str
    file_url: Optional[str] = None
    file_path: Optional[str] = None
    error: Optional[str] = None

class ProfilePhotoResponse(BaseModel):
    """Schema de resposta específico para foto de perfil"""
    success: bool
    message: str
    foto_perfil_url: Optional[str] = None
    usuario_id: int
    usuario_nome: str

class OrganizationLogoResponse(BaseModel):
    """Schema de resposta específico para logo da organização"""
    success: bool
    message: str
    logo_url: Optional[str] = None
    organizacao_id: int
    organizacao_nome: str

class ImageDeleteResponse(BaseModel):
    """Schema de resposta para remoção de imagens"""
    success: bool
    message: str
    
