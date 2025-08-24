import pytest
from django.db.models import QuerySet
from django.contrib.auth import get_user_model
from usuarios.models import Administrador, Cliente
from usinas.models import Usinas
from distribuidoras.models import Distribuidora
from datetime import datetime
from decimal import Decimal
from unittest.mock import patch
from relatorios.armazenamento import ArmazenamentoService
from faturas.models import SaldoGeracao,Fatura

User = get_user_model()


#Criando um Administrador reutilizável
@pytest.fixture
def administrador():
    admin_user = User.objects.create(username="admin", tipos="AD", first_name="Admin Teste")
    return Administrador.objects.create(user=admin_user)


#Criando uma Distribuidora reutilizável
@pytest.fixture
def distribuidora():
    return Distribuidora.objects.create(nome="Distribuidora Teste")

#Criando um Cliente reutilizável
@pytest.fixture
def cliente(administrador):
    cliente_user = User.objects.create(username="cliente", tipos="CL", first_name="Cliente Teste")
    return Cliente.objects.create(user=cliente_user, administrador=administrador)


#Criando um segundo Cliente para testes com múltiplas distribuidoras
@pytest.fixture
def cliente2(administrador):
    cliente_user = User.objects.create(username="cliente2", tipos="CL", first_name="Cliente Dois")
    return Cliente.objects.create(user=cliente_user, administrador=administrador)

#Criando várias Usinas reutilizáveis
@pytest.fixture
def usinas(cliente, distribuidora, administrador):
    usina1 = Usinas.objects.create(
        nome="Usina 1", uc="123456", potencia="10.5", geracao_media="1000",
        fonte="SL", data_contrato="2023-01-01", vencimento_contrato="2030-01-01",
        distribuidora=distribuidora, administrador=administrador, cliente=cliente
    )

    usina2 = Usinas.objects.create(
        nome="Usina 2", uc="654321", potencia="15.0", geracao_media="2000",
        fonte="BG", data_contrato="2023-05-01", vencimento_contrato="2032-05-01",
        distribuidora=distribuidora, administrador=administrador, cliente=cliente
    )

    usina3 = Usinas.objects.create(
        nome="Usina 3", uc="789012", potencia="8.0", geracao_media="800",
        fonte="SL", data_contrato="2024-02-01", vencimento_contrato="2035-02-01",
        distribuidora=distribuidora, administrador=administrador, cliente=cliente
    )

    return [usina1, usina2, usina3]

#Criando uma única usina para casos onde não é necessário múltiplas usinas
@pytest.fixture
def usina(cliente, distribuidora, administrador):
    return Usinas.objects.create(
        nome="Usina Teste", uc="111222", potencia="5.0", geracao_media="500",
        fonte="SL", data_contrato="2023-07-01", vencimento_contrato="2033-07-01",
        distribuidora=distribuidora, administrador=administrador, cliente=cliente
    )

#Criando uma Fatura associada a uma usina
@pytest.fixture
def fatura(usina):
    return Fatura.objects.create(
        uc=usina.uc,
        referencia=datetime.strptime('2024-02-01', "%Y-%m-%d"),
        tipo_fatura=Fatura.TipoFatura.GERACAO,
        usina=usina,
        distribuidora=usina.distribuidora,
        numero_nota="12345",
        serie="A1",
        data_leitura_anterior="2024-01-01",
        data_leitura_atual="2024-02-01",
        dias_faturados=30,
        vencimento="2024-02-15",
        valor_total=500.00
    )

#Criando um Saldo de Geração associado a uma fatura
@pytest.fixture
def saldo_geracao(fatura):
    return SaldoGeracao.objects.create(
        fatura=fatura,
        saldo_anterior=100,
        energia_injetada_ponta=200,
        energia_injetada_fora_ponta=150,
        consumo_ponta=120,
        consumo_fora_ponta=80,
        credito_recebido=50,
        saldo_mes=30,
        saldo_transferido=20,
        credito_utilizado=10,
        saldo_final=90
    )


#Teste utilizando as Fixtures
@pytest.mark.django_db
def test_armazenamento_service_init(cliente, distribuidora, usinas):
    """Testa a inicialização do serviço de armazenamento."""

    # Mock para evitar acesso ao banco no método get_ids_usinas
    with patch.object(Usinas, 'get_ids_usinas', return_value=[u.id for u in usinas]):
        service = ArmazenamentoService(cliente_id=cliente.user.id, distribuidora_id=distribuidora.id)

    # Verificações
    assert service.cliente_id == cliente.user.id
    assert service.distribuidora_id == distribuidora.id
    assert isinstance(service.usinas, QuerySet)
    assert service.usinas.count() == 3
    assert set(service.usinas.values_list("id", flat=True)) == {u.id for u in usinas}

#Teste reutilizando os objetos
@pytest.mark.django_db
def test_referencia_anterior(cliente, distribuidora):
    """Testa se a referência anterior é calculada corretamente."""
    
    service = ArmazenamentoService(cliente_id=cliente.user.id, distribuidora_id=distribuidora.id)
    referencia = datetime(2024, 2, 1)
    referencia_anterior = service._referencia_anterior(referencia)

    assert referencia_anterior == datetime(2024, 1, 1)

#Teste reutilizando os objetos
@pytest.mark.django_db
def test_injetada_individual(cliente, distribuidora, usinas):
    """Testa a injeção individual de energia."""

    service = ArmazenamentoService(cliente_id=cliente.user.id, distribuidora_id=distribuidora.id)
    injecao = service._injetada_individual(usinas[0].id, datetime(2024, 2, 1))

    assert injecao == 0  # Ajuste conforme a lógica do seu sistema

#Teste do cálculo do primeiro armazenamento com mocks
@pytest.mark.django_db
def test_calcula_primeiro_armazenamento_saldo_positivo(cliente, distribuidora, usinas):
    """Testa o cálculo do primeiro armazenamento de energia, mockando métodos dependentes."""

    service = ArmazenamentoService(cliente_id=cliente.user.id, distribuidora_id=distribuidora.id)
    
    with patch.object(service, "_get_soma_injecao", return_value=100), \
         patch.object(service, "_injetada_individual", return_value=50), \
         patch.object(SaldoGeracao, "get_saldo_geracao", return_value={"saldo_final": 150}):
        
        valor = service._calcula_primeiro_armazenamento(200, 150, 50, datetime(2024, 2, 1), usinas[0])

    assert isinstance(valor, Decimal)
    assert valor == Decimal(25)
    #(200-150)*(50/100)

@pytest.mark.django_db
def test_calcula_primeiro_armazenamento_saldo_negativo(cliente, distribuidora, usinas):
    """Testa o cálculo do primeiro armazenamento de energia, mockando métodos dependentes."""

    service = ArmazenamentoService(cliente_id=cliente.user.id, distribuidora_id=distribuidora.id)
    
    with patch.object(service, "_get_soma_injecao", return_value=100), \
         patch.object(service, "_injetada_individual", return_value=50), \
         patch.object(SaldoGeracao, "get_saldo_geracao", return_value={"saldo_final": 150}):
        
        valor = service._calcula_primeiro_armazenamento(150, 200, 50, datetime(2024, 2, 1), usinas[0])

    assert isinstance(valor, Decimal)
    assert valor == Decimal(0)

@pytest.mark.django_db
def test_calcula_armazenamento_posterior(cliente, distribuidora, usinas):
    """Testa o cálculo do armazenamento posterior, mockando métodos dependentes."""

    service = ArmazenamentoService(cliente_id=cliente.user.id, distribuidora_id=distribuidora.id)

    with patch.object(service, "_get_soma_injecao", return_value=100):

        # Cenário 1: total_atual > total_anterior, soma_injecao != 0
        valor = service._calcula_armazenamento_posterior(
            total_atual=200,
            total_anterior=150,
            injecao=50,
            total_anterior_gerador=120,
            referencia=datetime(2024, 2, 1),
            usina=usinas[0],
            total_anterior_referencia=300
        )
        assert isinstance(valor, int)
        assert valor == round((200 - 150) * (Decimal(50) / Decimal(100)))

        # Cenário 2: total_atual > total_anterior, soma_injecao == 0 (evita divisão por zero)
        with patch.object(service, "_get_soma_injecao", return_value=0):
            valor = service._calcula_armazenamento_posterior(
                total_atual=200,
                total_anterior=150,
                injecao=50,
                total_anterior_gerador=120,
                referencia=datetime(2024, 2, 1),
                usina=usinas[0],
                total_anterior_referencia=300
            )
            assert valor == 0

        #Cenário 3: total_atual <= total_anterior, total_anterior_referencia == 0
        valor = service._calcula_armazenamento_posterior(
            total_atual=150,
            total_anterior=150,
            injecao=50,
            total_anterior_gerador=120,
            referencia=datetime(2024, 2, 1),
            usina=usinas[0],
            total_anterior_referencia=0
        )
        assert valor == 0

        #Cenário 4: total_atual <= total_anterior, total_anterior_referencia != 0
        valor = service._calcula_armazenamento_posterior(
            total_atual=150,
            total_anterior=160,
            injecao=50,
            total_anterior_gerador=120,
            referencia=datetime(2024, 2, 1),
            usina=usinas[0],
            total_anterior_referencia=300
        )
        assert isinstance(valor, int)
        assert valor == round((150 - 160) * (Decimal(120) / Decimal(300)))



    #Cenário 5: injecao == 0 → O armazenamento deve ser zero
        valor = service._calcula_armazenamento_posterior(
            total_atual=200,
            total_anterior=150,
            injecao=0,
            total_anterior_gerador=120,
            referencia=datetime(2024, 2, 1),
            usina=usinas[0],
            total_anterior_referencia=300
        )
        assert valor == 0  # Sem injeção de energia, sem armazenamento

        #Cenário 6: total_anterior_gerador = 0 → O cálculo evita divisão por zero
        valor = service._calcula_armazenamento_posterior(
            total_atual=150,
            total_anterior=160,
            injecao=50,
            total_anterior_gerador=0,  # ⚠️ Testando com valor zero
            referencia=datetime(2024, 2, 1),
            usina=usinas[0],
            total_anterior_referencia=300
        )
        assert valor == 0  # Sem energia gerada anteriormente, nada é armazenado

        #Cenário 7: total_atual = total_anterior e injecao > 0 → O armazenamento deve ser zero
        valor = service._calcula_armazenamento_posterior(
            total_atual=150,
            total_anterior=150,
            injecao=50,  # Existe injeção, mas o total atual e anterior são iguais
            total_anterior_gerador=120,
            referencia=datetime(2024, 2, 1),
            usina=usinas[0],
            total_anterior_referencia=300
        )
        assert valor == 0  # Sem variação no total, nada é armazenado

        #Cenário 8: total_atual < total_anterior e total_anterior_referencia = 0 → O cálculo deve retornar 0
        valor = service._calcula_armazenamento_posterior(
            total_atual=140,
            total_anterior=150,
            injecao=50,
            total_anterior_gerador=120,
            referencia=datetime(2024, 2, 1),
            usina=usinas[0],
            total_anterior_referencia=0  # ⚠️ Nenhuma referência anterior
        )
        assert valor == 0  # Sem referência, não há armazenamento









#Teste do Saldo de Geração existente
@pytest.mark.django_db
def test_saldo_geracao_existente(cliente, usina, fatura, saldo_geracao):
    """Testa se a função retorna os valores corretos do saldo de geração existente."""
    referencia = datetime.strptime('2024-02-01', "%Y-%m-%d")
    resultado = SaldoGeracao.get_saldo_geracao(cliente.user.id, usina.uc, referencia)

    assert resultado["saldo_anterior"] == 100
    assert resultado["energia_injetada_ponta"] == 200
    assert resultado["energia_injetada_fora_ponta"] == 150
    assert resultado["saldo_final"] == 90

#Teste quando a usina não é encontrada
@pytest.mark.django_db
def test_usina_nao_encontrada(cliente):
    """Deve retornar valores zerados quando a usina não existir."""
    referencia = datetime.strptime('2024-02-01', "%Y-%m-%d")
    resultado = SaldoGeracao.get_saldo_geracao(cliente.user.id, "999999", referencia)

    assert resultado["saldo_final"] == 0

#Teste quando a fatura não é encontrada
@pytest.mark.django_db
def test_fatura_nao_encontrada(cliente, usina):
    """Deve retornar valores zerados quando a fatura não existir."""
    referencia = datetime.strptime('2024-12-01', "%Y-%m-%d")
    resultado = SaldoGeracao.get_saldo_geracao(cliente.user.id, usina.uc, referencia)

    assert resultado["saldo_final"] == 0

#Teste quando o saldo de geração não é encontrado
@pytest.mark.django_db
def test_saldo_geracao_nao_encontrado(cliente, usina, fatura):
    """Deve retornar valores zerados quando o saldo de geração não existir."""
    referencia = datetime.strptime('2024-12-01', "%Y-%m-%d")
    resultado = SaldoGeracao.get_saldo_geracao(cliente.user.id, usina.uc, referencia)

    assert resultado["saldo_final"] == 0

#Teste quando o valor da fatura está ausente
@pytest.mark.django_db
def test_valor_fatura_ausente(cliente, usina, fatura):
    """Deve retornar fatura como 0 quando não houver valor associado."""
    fatura.valor_total = 0
    fatura.save()

    referencia = datetime.strptime('2024-02-01', "%Y-%m-%d")
    resultado = SaldoGeracao.get_saldo_geracao(cliente.user.id, usina.uc, referencia)

    assert resultado["fatura"] == 0

#Teste garantindo que os campos de saldo estejam presentes
@pytest.mark.django_db
def test_campos_saldo_presentes(cliente, usina, fatura, saldo_geracao):
    """Garante que todos os campos do saldo de geração estão presentes no retorno."""
    referencia = datetime.strptime('2024-02-01', "%Y-%m-%d")
    resultado = SaldoGeracao.get_saldo_geracao(cliente.user.id, usina.uc, referencia)

    for campo in SaldoGeracao._get_saldo_fields():
        assert campo in resultado
exit

#Teste para múltiplos clientes e distribuidoras
@pytest.mark.django_db
def test_multiplos_clientes_distribuidoras(cliente, cliente2, distribuidora, usina, fatura, saldo_geracao):
    """Verifica se o saldo de geração é filtrado corretamente por cliente e distribuidora."""
    referencia = datetime.strptime('2024-02-01', "%Y-%m-%d")
    resultado1 = SaldoGeracao.get_saldo_geracao(cliente.user.id, usina.uc, referencia)
    resultado2 = SaldoGeracao.get_saldo_geracao(cliente2.user.id, usina.uc, referencia)

    assert resultado1["saldo_final"] == 90
    assert resultado2["saldo_final"] == 0  # Cliente 2 não tem saldo



