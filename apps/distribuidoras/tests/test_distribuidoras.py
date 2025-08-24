import json
import pytest
from django.test import Client
from usuarios.models import Users, Administrador,Cliente
from distribuidoras.models import (
    Distribuidora,
    Organizacao_Distribuidora,
    Cliente_Distribuidora,
)
from rest_framework_simplejwt.tokens import AccessToken
# Supondo que a rota do endpoint seja "/api/distribuidoras/"
ENDPOINT = "/api/v1/distribuidoras/"

@pytest.fixture
def api_client(db):
    """
    Retorna um cliente autenticado com um token JWT válido para os testes.
    Para este exemplo, utiliza um token fixo; adapte conforme sua implementação.
    """
    client = Client()
    # Cria um usuário de teste
    user = Users.objects.create_user(username="usuario_teste", password="senha123")
    admin = Administrador.objects.create(user=user)
    # Gera um token JWT válido para o usuário criado
    token = AccessToken.for_user(user)
    client.defaults['HTTP_AUTHORIZATION'] = f'Bearer {token}'
    return client

# get "/"
@pytest.fixture
def criar_dados_distribuidora(db):
    """
    Cria dados de teste: duas distribuidoras e associações com um administrador.
    """
    dist1 = Distribuidora.objects.create(nome="Distribuidora A")
    dist2 = Distribuidora.objects.create(nome="Distribuidora B")
    # Cria um administrador de teste (ajuste conforme seu modelo)
    admin = Administrador.objects.create(username="admin_teste")
    # Associa as distribuidoras ao administrador com status diferentes
    Organizacao_Distribuidora.objects.create(administrador=admin, distribuidora=dist1, status=True)
    Organizacao_Distribuidora.objects.create(administrador=admin, distribuidora=dist2, status=False)
    return [dist1, dist2]

def test_listar_distribuidoras_parametros_validos(api_client, criar_dados_distribuidora):
    """
    Testa se, com parâmetros válidos (page=1, page_size=10), o endpoint retorna uma resposta com
    a estrutura esperada.
    """
    response = api_client.get(f"{ENDPOINT}?page=1&page_size=10")
    assert response.status_code == 200
    data = json.loads(response.content)
    assert "total_items" in data
    assert "total_pages" in data
    assert "current_page" in data
    assert "page_size" in data
    assert "items" in data

def test_listar_distribuidoras_parametros_invalidos(api_client):
    """
    Testa se, quando os parâmetros 'page' e 'page_size' são menores que 1, o endpoint retorna erro 400.
    """
    response = api_client.get(f"{ENDPOINT}?page=0&page_size=0")
    assert response.status_code == 400
    data = json.loads(response.content)
    assert "detail" in data

def test_listar_distribuidoras_filtro_nome(api_client, db):
    """
    Testa o filtro por nome: cria uma distribuidora com nome específico e verifica se,
    ao filtrar por parte desse nome, a resposta inclui a distribuidora.
    """
    distribuidora = Distribuidora.objects.create(nome="Distribuidora Específica")
    response = api_client.get(f"{ENDPOINT}?nome=Específica&page=1&page_size=10")
    assert response.status_code == 200
    data = json.loads(response.content)
    for item in data.get("items", []):
        assert "específica" in item["nome"].lower()

def test_listar_distribuidoras_filtro_status_true(api_client, db):
    """
    Testa o filtro por status verdadeiro: cria uma associação com status True e verifica se o
    endpoint retorna registros com status True.
    """
    distribuidora = Distribuidora.objects.create(nome="Distribuidora Status True")
    admin = Administrador.objects.create(username="admin_status_true")
    Organizacao_Distribuidora.objects.create(
        administrador=admin, distribuidora=distribuidora, status=True
    )
    response = api_client.get(f"{ENDPOINT}?status=true&page=1&page_size=10")
    assert response.status_code == 200
    data = json.loads(response.content)
    for item in data.get("items", []):
        if item["id"] == distribuidora.id:
            assert item["status"] is True

def test_listar_distribuidoras_filtro_status_false(api_client, db):
    """
    Testa o filtro por status falso: cria uma associação com status False e verifica se o
    endpoint retorna registros com status False.
    """
    distribuidora = Distribuidora.objects.create(nome="Distribuidora Status False")
    admin = Administrador.objects.create(username="admin_status_false")
    Organizacao_Distribuidora.objects.create(
        administrador=admin, distribuidora=distribuidora, status=False
    )
    response = api_client.get(f"{ENDPOINT}?status=false&page=1&page_size=10")
    assert response.status_code == 200
    data = json.loads(response.content)
    for item in data.get("items", []):
        if item["id"] == distribuidora.id:
            assert item["status"] is False

def test_listar_distribuidoras_paginacao_excedente(api_client, db):
    """
    Testa a paginação: ao solicitar uma página que excede o total de páginas,
    espera-se que a lista de itens esteja vazia.
    """
    # Cria diversas distribuidoras para garantir múltiplas páginas
    for i in range(15):
        Distribuidora.objects.create(nome=f"Distribuidora {i}")
    response = api_client.get(f"{ENDPOINT}?page=100&page_size=10")
    assert response.status_code == 200
    data = json.loads(response.content)
    assert len(data.get("items", [])) == 0

def test_listar_distribuidoras_estrutura_resposta(api_client, db):
    """
    Testa se a resposta do endpoint contém todas as chaves esperadas.
    """
    response = api_client.get(f"{ENDPOINT}?page=1&page_size=10")
    assert response.status_code == 200
    data = json.loads(response.content)
    chaves_esperadas = {"total_items", "total_pages", "current_page", "page_size", "items"}
    assert chaves_esperadas.issubset(data.keys())

def test_listar_distribuidoras_parametros_tipo_invalido(api_client):
    """
    Testa se, ao passar parâmetros de tipos inválidos para 'page' e 'page_size', o endpoint
    retorna um erro adequado (400 ou 500).
    """
    response = api_client.get(f"{ENDPOINT}?page=abc&page_size=xyz")
    assert response.status_code in (400, 500)

def test_listar_distribuidoras_sem_autenticacao(db):
    """
    Testa o comportamento do endpoint quando não há autenticação (token JWT ausente),
    esperando um erro de acesso (401 ou 403).
    """
    client = Client()  # Cliente sem autenticação
    response = client.get(f"{ENDPOINT}?page=1&page_size=10")
    assert response.status_code in (401, 403)

def test_listar_distribuidoras_consistencia_associacao(api_client, db):
    """
    Testa se o campo 'associada' nos itens retornados reflete corretamente se a distribuidora
    está associada ao administrador autenticado.
    """
    distribuidora = Distribuidora.objects.create(nome="Distribuidora Consistente")
    admin = Administrador.objects.create(username="admin_consistente")
    Organizacao_Distribuidora.objects.create(
        administrador=admin, distribuidora=distribuidora, status=True
    )
    response = api_client.get(f"{ENDPOINT}?page=1&page_size=10")
    data = json.loads(response.content)
    for item in data.get("items", []):
        if item["id"] == distribuidora.id:
            assert item["associada"] is True


# post "/"
@pytest.fixture
def criar_distribuidora(db):
    """
    Cria uma Distribuidora de teste.
    
    Objetivo: Disponibilizar uma distribuidora para associação.
    """
    distribuidora = Distribuidora.objects.create(nome="Distribuidora Teste")
    return distribuidora

@pytest.fixture
def payload_valido(criar_distribuidora):
    """
    Define um payload válido com o ID da distribuidora criada.
    
    Objetivo: Fornecer dados corretos para a associação.
    """
    return {
        "distribuidora_id": criar_distribuidora.id
    }

def test_associacao_sucesso(client_autenticado, payload_valido, db):
    """
    Teste 1: Associação bem-sucedida.
    
    Objetivo: Verificar que, com payload válido e administrador autenticado, o endpoint cria a associação e retorna os dados esperados.
    Retorno esperado: Status 200 e JSON com "msg", "id", "nome" e "status".
    """
    response = client_autenticado.post(
        ENDPOINT,
        data=json.dumps(payload_valido),
        content_type="application/json"
    )
    assert response.status_code == 200
    data = json.loads(response.content)
    assert data["msg"] == "Distribuidora associada com sucesso"
    assert "id" in data
    assert "nome" in data
    assert "status" in data

def test_distribuidora_ja_associada(client_autenticado, payload_valido, db):
    """
    Teste 2: Distribuidora já associada.
    
    Objetivo: Verificar que, ao tentar associar uma distribuidora que já está associada ao administrador, o endpoint retorna erro 403.
    Retorno esperado: Status 403 com mensagem "Distribuidora já associada ao administrador".
    """
    # Cria a associação inicial
    user_id = int(client_autenticado.defaults["HTTP_AUTHORIZATION"].split()[-1])
    admin = Administrador.objects.get(user_id=user_id)
    distribuidora = Distribuidora.objects.get(id=payload_valido["distribuidora_id"])
    Organizacao_Distribuidora.objects.create(administrador=admin, distribuidora=distribuidora)
    
    response = client_autenticado.post(
        ENDPOINT,
        data=json.dumps(payload_valido),
        content_type="application/json"
    )
    assert response.status_code == 403
    data = json.loads(response.content)
    assert "Distribuidora já associada ao administrador" in data["detail"]

def test_distribuidora_nao_encontrada(client_autenticado, db):
    """
    Teste 3: Distribuidora inexistente.
    
    Objetivo: Verificar que, ao enviar um ID de distribuidora inexistente, o endpoint retorna erro 404.
    Retorno esperado: Status 404 com mensagem "Distribuidora não encontrada".
    """
    payload = {"distribuidora_id": 99999}  # ID inexistente
    response = client_autenticado.post(
        ENDPOINT,
        data=json.dumps(payload),
        content_type="application/json"
    )
    assert response.status_code == 404
    data = json.loads(response.content)
    assert "Distribuidora não encontrada" in data["detail"]

def test_administrador_nao_encontrado(db):
    """
    Teste 4: Administrador não encontrado.
    
    Objetivo: Simular um token JWT com ID de administrador inexistente, esperando que o endpoint retorne erro.
    Retorno esperado: Status 404 (ou erro equivalente) indicando que o administrador não foi encontrado.
    """
    client = Client()
    client.defaults["HTTP_AUTHORIZATION"] = "Bearer 99999"  # ID inexistente
    payload = {"distribuidora_id": 1}
    response = client.post(
        ENDPOINT,
        data=json.dumps(payload),
        content_type="application/json"
    )
    assert response.status_code == 404

def test_payload_invalido(client_autenticado, db):
    """
    Teste 5: Payload inválido.
    
    Objetivo: Enviar um payload sem o campo obrigatório 'distribuidora_id' para verificar a validação.
    Retorno esperado: Status 400 ou 422 com mensagem de erro na validação dos dados.
    """
    payload = {}  # Payload vazio
    response = client_autenticado.post(
        ENDPOINT,
        data=json.dumps(payload),
        content_type="application/json"
    )
    assert response.status_code in (400, 422)

def test_erro_na_criacao(monkeypatch, client_autenticado, payload_valido, db):
    """
    Teste 6: Erro na criação dentro da transação.
    
    Objetivo: Simular uma exceção na criação da associação (por exemplo, forçando um erro via monkeypatch) e verificar se o endpoint retorna status 400.
    Retorno esperado: Status 400 com mensagem começando com "Erro ao criar Distribuidora:".
    """
    def fake_create(*args, **kwargs):
        raise Exception("Erro simulado")
    monkeypatch.setattr(Organizacao_Distribuidora.objects, "create", fake_create)
    
    response = client_autenticado.post(
        ENDPOINT,
        data=json.dumps(payload_valido),
        content_type="application/json"
    )
    assert response.status_code == 400
    data = json.loads(response.content)
    assert "Erro ao criar Distribuidora:" in data["detail"]

def test_sem_autenticacao(db):
    """
    Teste 7: Acesso sem autenticação.
    
    Objetivo: Tentar acessar o endpoint sem token JWT para verificar se o acesso é negado.
    Retorno esperado: Status 401 ou 403.
    """
    client = Client()  # Cliente sem autenticação
    payload = {"distribuidora_id": 1}
    response = client.post(
        ENDPOINT,
        data=json.dumps(payload),
        content_type="application/json"
    )
    assert response.status_code in (401, 403)

def test_retorno_campos_obrigatorios(client_autenticado, payload_valido, db):
    """
    Teste 8: Retorno dos campos obrigatórios.
    
    Objetivo: Verificar que a resposta da associação contém as chaves "msg", "id", "nome" e "status".
    Retorno esperado: JSON contendo todas as chaves mencionadas.
    """
    response = client_autenticado.post(
        ENDPOINT,
        data=json.dumps(payload_valido),
        content_type="application/json"
    )
    data = json.loads(response.content)
    for chave in ["msg", "id", "nome", "status"]:
        assert chave in data

def test_consistencia_dados_associados(client_autenticado, payload_valido, db):
    """
    Teste 9: Consistência dos dados associados.
    
    Objetivo: Verificar que os dados retornados (como o nome da distribuidora) correspondem aos valores reais no banco.
    Retorno esperado: O campo "nome" na resposta deve ser igual ao nome da distribuidora associada.
    """
    response = client_autenticado.post(
        ENDPOINT,
        data=json.dumps(payload_valido),
        content_type="application/json"
    )
    data = json.loads(response.content)
    distribuidora = Distribuidora.objects.get(id=payload_valido["distribuidora_id"])
    assert data["nome"] == distribuidora.nome

def test_erro_generico(monkeypatch, client_autenticado, payload_valido, db):
    """
    Teste 10: Tratamento de erro genérico.
    
    Objetivo: Forçar um erro inesperado (por exemplo, através de monkeypatch em Distribuidora.objects.get)
    e verificar se o endpoint retorna status 400 com a mensagem apropriada.
    Retorno esperado: Status 400 e mensagem contendo "Erro ao criar Distribuidora:".
    """
    def fake_get(*args, **kwargs):
        raise Exception("Erro genérico")
    monkeypatch.setattr(Distribuidora.objects, "get", fake_get)
    
    response = client_autenticado.post(
        ENDPOINT,
        data=json.dumps(payload_valido),
        content_type="application/json"
    )
    assert response.status_code == 400
    data = json.loads(response.content)
    assert "Erro ao criar Distribuidora:" in data["detail"]


# patch /{id}
@pytest.fixture
def api_client(db):
    """
    Cria um cliente autenticado com um usuário do tipo 'AD' (administrador),
    gerando um token JWT válido.
    """
    client = Client()
    # Cria o usuário com role 'AD'
    user = Users.objects.create_user(username="admin_teste", password="senha123", tipos="AD")
    admin = Administrador.objects.create(user=user)
    # Gera token JWT (exemplo usando djangorestframework-simplejwt)
    from rest_framework_simplejwt.tokens import AccessToken
    token = AccessToken.for_user(user)
    client.defaults["HTTP_AUTHORIZATION"] = f"Bearer {token}"
    return client

@pytest.fixture
def criar_distribuidora_e_associacao(db):
    """
    Cria uma distribuidora e a associa ao administrador 'admin_teste'.
    Também cria um registro em Cliente_Distribuidora para simular a associação.
    """
    distribuidora = Distribuidora.objects.create(nome="Distribuidora Teste")
    user = Users.objects.get(username="admin_teste")
    admin = Administrador.objects.get(user=user)
    associacao = Organizacao_Distribuidora.objects.create(
        administrador=admin, distribuidora=distribuidora, status=False
    )
    # Cria um registro associado em Cliente_Distribuidora (simplificado para o teste)
    Cliente_Distribuidora.objects.create(distribuidora=associacao, status=False)
    return associacao

def test_editar_distribuidoras_sucesso(api_client, criar_distribuidora_e_associacao):
    """
    Teste 1: Edição bem-sucedida.
    
    Objetivo: Verificar que, com payload válido, o status da associação é atualizado.
    Retorno esperado: Resposta JSON com "msg" de sucesso, "id", "nome" e "status" atualizado.
    """
    associacao = criar_distribuidora_e_associacao
    payload = {"status": True}
    url = ENDPOINT + f"{associacao.distribuidora.id}"
    response = api_client.patch(url, data=json.dumps(payload), content_type="application/json")
    assert response.status_code == 200
    data = json.loads(response.content)
    assert data["msg"] == "Distribuidora editada com sucesso"
    assert data["id"] == associacao.id
    assert data["nome"] == associacao.distribuidora.nome
    assert data["status"] is True

def test_editar_distribuidoras_nao_encontrada(api_client):
    """
    Teste 2: Distribuidora não encontrada.
    
    Objetivo: Enviar um ID inexistente na associação do administrador.
    Retorno esperado: HttpError com status 404 e mensagem "Distribuidora não encontrada".
    """
    payload = {"status": True}
    url = ENDPOINT + "99999"  # ID inexistente
    response = api_client.patch(url, data=json.dumps(payload), content_type="application/json")
    assert response.status_code == 404
    data = json.loads(response.content)
    assert "Distribuidora não encontrada" in data["detail"]

def test_editar_distribuidoras_sem_permissao(api_client, criar_distribuidora_e_associacao, db):
    """
    Teste 3: Usuário sem permissão para editar.
    
    Objetivo: Simular que a associação não pertence ao administrador autenticado.
    Retorno esperado: Resposta 403 Forbidden com mensagem de permissão negada.
    """
    associacao = criar_distribuidora_e_associacao
    # Simula alteração: atribui outro administrador à associação
    outro_admin = Administrador.objects.create(user=Users.objects.create_user(username="outro_admin", password="senha"))
    associacao.administrador = outro_admin
    associacao.save()
    payload = {"status": True}
    url = ENDPOINT + f"{associacao.distribuidora.id}"
    response = api_client.patch(url, data=json.dumps(payload), content_type="application/json")
    assert response.status_code == 403
    assert "Você não tem permissão" in response.content.decode()

def test_editar_distribuidoras_payload_invalido(api_client, criar_distribuidora_e_associacao):
    """
    Teste 4: Payload inválido.
    
    Objetivo: Enviar payload sem o campo obrigatório 'status'.
    Retorno esperado: Status 400 ou 422, com mensagem de erro de validação.
    """
    associacao = criar_distribuidora_e_associacao
    payload = {}  # Payload vazio
    url = ENDPOINT + f"{associacao.distribuidora.id}"
    response = api_client.patch(url, data=json.dumps(payload), content_type="application/json")
    assert response.status_code in (400, 422)

def test_editar_distribuidoras_atualiza_cliente_distribuidora(api_client, criar_distribuidora_e_associacao):
    """
    Teste 5: Atualização do registro associado em Cliente_Distribuidora.
    
    Objetivo: Verificar se o status atualizado é propagado para Cliente_Distribuidora.
    Retorno esperado: Após a edição, o registro Cliente_Distribuidora deve refletir o novo status.
    """
    associacao = criar_distribuidora_e_associacao
    payload = {"status": True}
    url = ENDPOINT + f"{associacao.distribuidora.id}"
    response = api_client.patch(url, data=json.dumps(payload), content_type="application/json")
    from distribuidoras.models import Cliente_Distribuidora
    cliente_assoc = Cliente_Distribuidora.objects.filter(distribuidora=associacao).first()
    assert cliente_assoc.status is True

def test_editar_distribuidoras_erro_interno(monkeypatch, api_client, criar_distribuidora_e_associacao):
    """
    Teste 6: Erro interno na edição.
    
    Objetivo: Simular uma exceção inesperada (via monkeypatch) durante o salvamento,
    verificando se o endpoint retorna status 400 com a mensagem de erro.
    Retorno esperado: Status 400 e mensagem contendo "Erro ao criar Distribuidora:".
    """
    associacao = criar_distribuidora_e_associacao
    def fake_save(self, *args, **kwargs):
        raise Exception("Erro simulado")
    monkeypatch.setattr(Organizacao_Distribuidora, "save", fake_save)
    payload = {"status": True}
    url = ENDPOINT + f"{associacao.distribuidora.id}"
    response = api_client.patch(url, data=json.dumps(payload), content_type="application/json")
    assert response.status_code == 400
    data = json.loads(response.content)
    assert "Erro ao criar Distribuidora:" in data["detail"]

def test_editar_distribuidoras_campos_resposta(api_client, criar_distribuidora_e_associacao):
    """
    Teste 7: Retorno dos campos obrigatórios na resposta.
    
    Objetivo: Confirmar que a resposta contém as chaves "msg", "id", "nome" e "status".
    Retorno esperado: JSON com todas as chaves obrigatórias.
    """
    associacao = criar_distribuidora_e_associacao
    payload = {"status": True}
    url = ENDPOINT + f"{associacao.distribuidora.id}"
    response = api_client.patch(url, data=json.dumps(payload), content_type="application/json")
    data = json.loads(response.content)
    for chave in ["msg", "id", "nome", "status"]:
        assert chave in data

def test_editar_distribuidoras_status_falso(api_client, criar_distribuidora_e_associacao):
    """
    Teste 8: Atualização com status falso.
    
    Objetivo: Verificar se a edição atualiza corretamente o status para False.
    Retorno esperado: Resposta JSON onde "status" seja False.
    """
    associacao = criar_distribuidora_e_associacao
    payload = {"status": False}
    url = ENDPOINT + f"{associacao.distribuidora.id}"
    response = api_client.patch(url, data=json.dumps(payload), content_type="application/json")
    data = json.loads(response.content)
    assert data["status"] is False

def test_editar_distribuidoras_sem_role_ad(db):
    """
    Teste 9: Acesso com usuário sem a role 'AD'.
    
    Objetivo: Tentar acessar o endpoint com um usuário que não possui a role 'AD' e esperar
    que o acesso seja negado.
    Retorno esperado: Status 401 ou 403.
    """
    client = Client()
    user = Users.objects.create_user(username="usuario_sem_ad", password="senha123", tipos="CL")
    from rest_framework_simplejwt.tokens import AccessToken
    token = AccessToken.for_user(user)
    client.defaults["HTTP_AUTHORIZATION"] = f"Bearer {token}"
    payload = {"status": True}
    url = ENDPOINT + "1"  # ID arbitrário
    response = client.patch(url, data=json.dumps(payload), content_type="application/json")
    assert response.status_code in (401, 403)

def test_editar_distribuidoras_status_valor_invalido(api_client, criar_distribuidora_e_associacao):
    """
    Teste 10: Payload com valor de status inválido.
    
    Objetivo: Enviar um payload com valor de status não booleano e verificar a resposta.
    Retorno esperado: Status 400 ou 422, com mensagem de erro de validação.
    """
    associacao = criar_distribuidora_e_associacao
    payload = {"status": "valor_invalido"}
    url = ENDPOINT + f"{associacao.distribuidora.id}"
    response = api_client.patch(url, data=json.dumps(payload), content_type="application/json")
    assert response.status_code in (400, 422)



# delete /{id}
@pytest.fixture
def criar_associacao_distribuidora(db):
    """
    Cria uma distribuidora e a associação (Organizacao_Distribuidora) com o administrador "admin_teste".
    Garante que nenhum cliente esteja associado a essa distribuidora para permitir a exclusão.
    """
    distribuidora = Distribuidora.objects.create(nome="Distribuidora Excluir Teste")
    user = Users.objects.get(username="admin_teste")
    admin = Administrador.objects.get(user=user)
    associacao = Organizacao_Distribuidora.objects.create(
        administrador=admin,
        distribuidora=distribuidora,
        status=True
    )
    return associacao

def test_excluir_distribuidora_sucesso(api_client, criar_associacao_distribuidora):
    """
    Teste 1: Exclusão bem-sucedida.
    
    Objetivo: Verificar que, com uma associação válida e sem clientes vinculados,
    o endpoint exclui a associação e retorna a mensagem de sucesso.
    
    Retorno Esperado: Status 200 com JSON contendo "message": "Distribuidora excluída com sucesso".
    """
    associacao = criar_associacao_distribuidora
    url = ENDPOINT + f"{associacao.distribuidora.id}"
    response = api_client.delete(url)
    assert response.status_code == 200
    data = json.loads(response.content)
    assert data.get("message") == "Distribuidora excluída com sucesso"
    # Verifica que a associação foi removida
    assert not Organizacao_Distribuidora.objects.filter(
        distribuidora=associacao.distribuidora,
        administrador=associacao.administrador
    ).exists()

def test_excluir_distribuidora_nao_encontrada(api_client):
    """
    Teste 2: Distribuidora não encontrada.
    
    Objetivo: Tentar excluir uma distribuidora com ID inexistente.
    
    Retorno Esperado: Status 404 com mensagem "Distribuidora não encontrada".
    """
    url = ENDPOINT + "99999"  # ID inexistente
    response = api_client.delete(url)
    assert response.status_code == 404
    data = json.loads(response.content)
    assert "Distribuidora não encontrada" in data.get("detail", "")

def test_excluir_distribuidora_sem_permissao(api_client, criar_associacao_distribuidora, db):
    """
    Teste 3: Exclusão sem permissão.
    
    Objetivo: Simular o caso em que a associação pertence a outro administrador.
    
    Retorno Esperado: Status 403 com mensagem informando que o usuário não tem permissão.
    """
    associacao = criar_associacao_distribuidora
    # Altera o administrador da associação para um outro usuário
    outro_user = Users.objects.create_user(username="outro_admin", password="senha123", tipos="AD")
    outro_admin = Administrador.objects.create(user=outro_user)
    associacao.administrador = outro_admin
    associacao.save()
    
    url = ENDPOINT + f"{associacao.distribuidora.id}"
    response = api_client.delete(url)
    assert response.status_code == 403
    assert "Você não tem permissão" in response.content.decode()

def test_excluir_distribuidora_com_clientes_associados(api_client, criar_associacao_distribuidora, db):
    """
    Teste 4: Exclusão bloqueada por clientes associados.
    
    Objetivo: Verificar que, se houver clientes associados à distribuidora,
    o endpoint não permite a exclusão.
    
    Retorno Esperado: Status 403 com mensagem de permissão negada.
    """
    associacao = criar_associacao_distribuidora
    # Cria um registro em Cliente_Distribuidora vinculado à associação
    Cliente_Distribuidora.objects.create(distribuidora=associacao, status=True)
    
    url = ENDPOINT + f"{associacao.distribuidora.id}"
    response = api_client.delete(url)
    assert response.status_code == 403
    data = json.loads(response.content)
    assert "Permissão negada" in data.get("detail", "")

def test_excluir_distribuidora_erro_interno(monkeypatch, api_client, criar_associacao_distribuidora):
    """
    Teste 5: Erro interno durante a exclusão.
    
    Objetivo: Simular um erro interno (por exemplo, forçando uma exceção na exclusão)
    e verificar se o endpoint retorna status 400 com a mensagem apropriada.
    
    Retorno Esperado: Status 400 e mensagem contendo "Erro ao" (mensagem de exceção).
    """
    associacao = criar_associacao_distribuidora

    def fake_delete(self):
        raise Exception("Erro simulado na exclusão")
    monkeypatch.setattr(Organizacao_Distribuidora, "delete", fake_delete)
    
    url = ENDPOINT + f"{associacao.distribuidora.id}"
    response = api_client.delete(url)
    assert response.status_code == 400
    data = json.loads(response.content)
    assert "Erro ao" in data.get("detail", "")

def test_excluir_distribuidora_sem_autenticacao(db):
    """
    Teste 6: Exclusão sem autenticação.
    
    Objetivo: Tentar acessar o endpoint DELETE sem token JWT.
    
    Retorno Esperado: Status 401 ou 403.
    """
    client = Client()  # Sem autenticação
    url = ENDPOINT + "1"
    response = client.delete(url)
    assert response.status_code in (401, 403)

def test_excluir_distribuidora_usuario_sem_role_ad(db):
    """
    Teste 7: Exclusão com usuário sem a role 'AD'.
    
    Objetivo: Tentar excluir uma distribuidora usando um usuário que não é administrador.
    
    Retorno Esperado: Status 401 ou 403.
    """
    client = Client()
    user = Users.objects.create_user(username="usuario_comum", password="senha123", tipos="CL")
    from rest_framework_simplejwt.tokens import AccessToken
    token = AccessToken.for_user(user)
    client.defaults["HTTP_AUTHORIZATION"] = f"Bearer {token}"
    url = ENDPOINT + "1"
    response = client.delete(url)
    assert response.status_code in (401, 403)

def test_excluir_distribuidora_resposta_json(api_client, criar_associacao_distribuidora):
    """
    Teste 8: Estrutura da resposta JSON.
    
    Objetivo: Verificar que a resposta do endpoint DELETE contém a chave "message" com o valor esperado.
    
    Retorno Esperado: JSON com {"message": "Distribuidora excluída com sucesso"}.
    """
    associacao = criar_associacao_distribuidora
    url = ENDPOINT + f"{associacao.distribuidora.id}"
    response = api_client.delete(url)
    data = json.loads(response.content)
    assert "message" in data
    assert data["message"] == "Distribuidora excluída com sucesso"

def test_excluir_distribuidora_dados_removidos(api_client, criar_associacao_distribuidora, db):
    """
    Teste 9: Verificar a remoção efetiva da associação.
    
    Objetivo: Após a exclusão, confirmar que a associação não existe mais no banco.
    
    Retorno Esperado: A consulta por Organizacao_Distribuidora deve retornar vazio.
    """
    associacao = criar_associacao_distribuidora
    url = ENDPOINT + f"{associacao.distribuidora.id}"
    response = api_client.delete(url)
    assert response.status_code == 200
    # Verifica se a associação foi removida
    assert not Organizacao_Distribuidora.objects.filter(
        distribuidora=associacao.distribuidora,
        administrador=associacao.administrador
    ).exists()

def test_excluir_distribuidora_id_invalido(api_client, db):
    """
    Teste 10: Exclusão com ID inválido (tipo não inteiro).
    
    Objetivo: Tentar chamar o endpoint passando um ID com formato inválido.
    
    Retorno Esperado: O endpoint deve retornar um erro (status 404 ou 400).
    """
    url = ENDPOINT + "id_invalido"
    response = api_client.delete(url)
    # Pode retornar 404, 400 ou outra resposta de erro conforme o tratamento do router
    assert response.status_code in (400, 404)

def test_excluir_distribuidora_de_outro_admin(api_client, db):
    """
    Teste: Tentar excluir uma distribuidora associada a outro administrador.
    
    Objetivo:
        Simular a exclusão de uma distribuidora que está associada a um administrador
        diferente do usuário autenticado. O endpoint deve negar a operação.
    
    Retorno Esperado:
        - Status 403 (Forbidden)
        - Mensagem informando que o usuário não tem permissão para excluir a distribuidora.
    """
    from usuarios.models import Users, Administrador
    from distribuidoras.models import Distribuidora, Organizacao_Distribuidora

    # Cria um administrador "outro" (admin2) que não é o usuário autenticado (admin_teste)
    user_outro = Users.objects.create_user(username="admin_outro", password="senha123", tipos="AD")
    admin_outro = Administrador.objects.create(user=user_outro)

    # Cria uma distribuidora para ser associada a admin_outro
    distribuidora = Distribuidora.objects.create(nome="Distribuidora de Outro Admin")
    associacao = Organizacao_Distribuidora.objects.create(
        administrador=admin_outro,
        distribuidora=distribuidora,
        status=True
    )

    # Tenta excluir a distribuidora usando o api_client (que está autenticado como admin_teste)
    url = ENDPOINT + f"{distribuidora.id}"
    response = api_client.delete(url)

    # Verifica se a resposta indica que o usuário não tem permissão para excluir
    assert response.status_code == 403
    assert "Você não tem permissão" in response.content.decode()

# get /{id}"
@pytest.fixture
def criar_associacao_distribuidora(db):
    """
    Cria uma distribuidora e a associação (Organizacao_Distribuidora) com o administrador "admin_teste".
    
    Objetivo: Disponibilizar uma associação válida para teste do endpoint de detalhes.
    """
    distribuidora = Distribuidora.objects.create(nome="Distribuidora Detalhe Teste")
    user = Users.objects.get(username="admin_teste")
    admin = Administrador.objects.get(user=user)
    associacao = Organizacao_Distribuidora.objects.create(
        administrador=admin,
        distribuidora=distribuidora,
        status=True
    )
    return associacao

def test_detail_distribuidora_sucesso(api_client, criar_associacao_distribuidora):
    """
    Teste 1: Detalhes da distribuidora - sucesso.
    
    Objetivo: Verificar que, com uma associação válida, o endpoint retorna os detalhes da distribuidora.
    Retorno Esperado: Status 200 e JSON contendo as chaves "id", "status" e "distribuidora" com os valores corretos.
    """
    associacao = criar_associacao_distribuidora
    url = ENDPOINT + f"{associacao.distribuidora.id}"
    response = api_client.get(url)
    assert response.status_code == 200
    data = json.loads(response.content)
    assert data["id"] == associacao.id
    assert data["status"] == associacao.status
    assert data["distribuidora"] == associacao.distribuidora.nome

def test_detail_distribuidora_sem_permissao(api_client, criar_associacao_distribuidora, db):
    """
    Teste 2: Detalhes da distribuidora sem permissão.
    
    Objetivo: Simular que a associação pertence a outro administrador diferente do usuário autenticado.
    Retorno Esperado: Status 404 com mensagem informando que o usuário não tem permissão para ver os detalhes.
    """
    associacao = criar_associacao_distribuidora
    # Altera o administrador para outro usuário
    user_outro = Users.objects.create_user(username="admin_outro", password="senha123", tipos="AD")
    outro_admin = Administrador.objects.create(user=user_outro)
    associacao.administrador = outro_admin
    associacao.save()

    url = ENDPOINT + f"{associacao.distribuidora.id}"
    response = api_client.get(url)
    assert response.status_code == 404
    assert "Você não tem permissão" in response.content.decode()

def test_detail_distribuidora_nao_encontrada(api_client, db):
    """
    Teste 3: Detalhes da distribuidora inexistente.
    
    Objetivo: Tentar acessar os detalhes de uma distribuidora com ID que não existe ou sem associação.
    Retorno Esperado: Status 404 e mensagem "Você não tem permissão para ver os detalhes desta distribuidora"
    ou outra mensagem padrão de not found.
    """
    url = ENDPOINT + "99999"  # ID inexistente
    response = api_client.get(url)
    assert response.status_code == 404
    data = json.loads(response.content)
    # A mensagem pode variar conforme a implementação do get_object_or_404
    assert "não tem permissão" in data.get("detail", "").lower() or "not found" in data.get("detail", "").lower()

def test_detail_distribuidora_id_invalido(api_client, db):
    """
    Teste 4: ID inválido.
    
    Objetivo: Tentar acessar o endpoint passando um ID com formato inválido (não numérico).
    Retorno Esperado: O endpoint deve retornar erro (status 400 ou 404).
    """
    url = ENDPOINT + "abc"
    response = api_client.get(url)
    assert response.status_code in (400, 404)

def test_detail_distribuidora_estrutura_resposta(api_client, criar_associacao_distribuidora):
    """
    Teste 5: Estrutura da resposta do endpoint.
    
    Objetivo: Confirmar que a resposta JSON contém as chaves obrigatórias "id", "status" e "distribuidora".
    Retorno Esperado: JSON contendo todas as chaves mencionadas.
    """
    associacao = criar_associacao_distribuidora
    url = ENDPOINT + f"{associacao.distribuidora.id}"
    response = api_client.get(url)
    data = json.loads(response.content)
    for chave in ["id", "status", "distribuidora"]:
        assert chave in data

# Endpoint: GET /distribuidoras_cliente/{id}
ENDPOINT = "/api/v1/distribuidoras_cliente/"

@pytest.fixture
def criar_cliente_com_distribuidoras(db):
    """
    # get /distribuidoras_cliente/{id}
    Cria um cliente e associa duas distribuidoras a ele via Cliente_Distribuidora.
    
    Retorno: Instância do Cliente.
    """
    user = Users.objects.create_user(username="cliente_com_assoc", password="senha123", tipos="CL")
    cliente = Cliente.objects.create(user=user)
    # Cria duas distribuidoras
    distrib1 = Distribuidora.objects.create(nome="Distribuidora Alpha")
    distrib2 = Distribuidora.objects.create(nome="Distribuidora Beta")
    # Associa as distribuidoras ao cliente com status diferente
    Cliente_Distribuidora.objects.create(cliente=cliente, distribuidora=distrib1, status=True)
    Cliente_Distribuidora.objects.create(cliente=cliente, distribuidora=distrib2, status=False)
    return cliente

def test_listar_distribuidoras_cliente_admin(api_client_admin, db, criar_cliente_com_distribuidoras):
    """
    # get /distribuidoras_cliente/{id}
    Testa a listagem para usuário administrador (role "AD").
    
    Objetivo: Verificar que o admin autenticado só retorna as distribuidoras associadas a ele.
    Retorno esperado: Status 200 e resposta JSON contendo "total_items", "items", etc.
    """
    # Simula associação para o cliente com o admin autenticado:
    cliente = criar_cliente_com_distribuidoras
    # Cria uma nova distribuidora e associa-a via Organizacao_Distribuidora
    from distribuidoras.models import Organizacao_Distribuidora
    admin = Administrador.objects.get(user__username="admin_teste")
    distribuidora = Distribuidora.objects.create(nome="Distribuidora Admin")
    Organizacao_Distribuidora.objects.create(administrador=admin, distribuidora=distribuidora, status=True)
    # Também associa essa distribuidora ao cliente
    Cliente_Distribuidora.objects.create(cliente=cliente, distribuidora=distribuidora, status=True)
    
    url = ENDPOINT + f"{cliente.user.id}"
    response = api_client_admin.get(url)
    assert response.status_code == 200
    data = json.loads(response.content)
    assert "total_items" in data
    assert "items" in data
    for item in data["items"]:
        assert "id" in item
        assert "nome" in item
        assert "status" in item

def test_listar_distribuidoras_cliente_cliente(api_client_cliente, db, criar_cliente_com_distribuidoras):
    """
    # get /distribuidoras_cliente/{id}
    Testa a listagem para usuário cliente (role "CL").
    
    Objetivo: Verificar que o cliente autenticado retorna todas as distribuidoras associadas a ele.
    Retorno esperado: Status 200, JSON com "total_items" igual a 2 e itens com os campos esperados.
    """
    cliente = criar_cliente_com_distribuidoras
    url = ENDPOINT + f"{cliente.user.id}"
    response = api_client_cliente.get(url)
    assert response.status_code == 200
    data = json.loads(response.content)
    assert data["total_items"] == 2
    for item in data["items"]:
        assert "id" in item
        assert "nome" in item
        assert "status" in item

def test_listar_distribuidoras_cliente_filtro_nome(api_client_cliente, db, criar_cliente_com_distribuidoras):
    """
    # get /distribuidoras_cliente/{id}
    Testa o filtro por nome.
    
    Objetivo: Verificar que o filtro por nome retorna somente distribuidoras cujo nome contenha a string informada.
    Retorno esperado: Status 200 e itens com "nome" contendo a substring filtrada.
    """
    cliente = criar_cliente_com_distribuidoras
    url = ENDPOINT + f"{cliente.user.id}?nome=alpha"
    response = api_client_cliente.get(url)
    assert response.status_code == 200
    data = json.loads(response.content)
    for item in data["items"]:
        assert "alpha" in item["nome"].lower()

def test_listar_distribuidoras_cliente_filtro_status_true(api_client_cliente, db, criar_cliente_com_distribuidoras):
    """
    # get /distribuidoras_cliente/{id}
    Testa o filtro por status verdadeiro.
    
    Objetivo: Verificar que, ao filtrar por status true, somente os itens com status True são retornados.
    Retorno esperado: Status 200 e todos os itens com status True.
    """
    cliente = criar_cliente_com_distribuidoras
    url = ENDPOINT + f"{cliente.user.id}?status=true"
    response = api_client_cliente.get(url)
    assert response.status_code == 200
    data = json.loads(response.content)
    for item in data["items"]:
        assert item["status"] is True

def test_listar_distribuidoras_cliente_filtro_status_false(api_client_cliente, db, criar_cliente_com_distribuidoras):
    """
    # get /distribuidoras_cliente/{id}
    Testa o filtro por status falso.
    
    Objetivo: Verificar que, ao filtrar por status false, somente os itens com status False são retornados.
    Retorno esperado: Status 200 e todos os itens com status False.
    """
    cliente = criar_cliente_com_distribuidoras
    url = ENDPOINT + f"{cliente.user.id}?status=false"
    response = api_client_cliente.get(url)
    assert response.status_code == 200
    data = json.loads(response.content)
    for item in data["items"]:
        assert item["status"] is False

def test_listar_distribuidoras_cliente_paginacao(api_client_cliente, db):
    """
    # get /distribuidoras_cliente/{id}
    Testa a paginação.
    
    Objetivo: Verificar que, ao solicitar uma página específica com um determinado page_size,
    a resposta reflete corretamente o total de itens, total de páginas, página atual e a quantidade de itens na página.
    Retorno esperado: Status 200, JSON com "total_items", "total_pages", "current_page", "page_size" e "items" com tamanho adequado.
    """
    # Cria um cliente com várias associações para testar paginação
    user = Users.objects.create_user(username="cliente_pag", password="senha123", tipos="CL")
    cliente = Cliente.objects.create(user=user)
    # Cria 15 distribuidoras associadas ao cliente
    for i in range(15):
        distrib = Distribuidora.objects.create(nome=f"Distribuidora {i}")
        Cliente_Distribuidora.objects.create(cliente=cliente, distribuidora=distrib, status=(i % 2 == 0))
    
    from rest_framework_simplejwt.tokens import AccessToken
    token = AccessToken.for_user(user)
    client = Client()
    client.defaults["HTTP_AUTHORIZATION"] = f"Bearer {token}"
    
    url = ENDPOINT + f"{cliente.user.id}?page=2&page_size=10"
    response = client.get(url)
    assert response.status_code == 200
    data = json.loads(response.content)
    assert data["total_items"] == 15
    assert data["total_pages"] == 2
    assert data["current_page"] == 2
    assert len(data["items"]) == 5

def test_listar_distribuidoras_cliente_cliente_inexistente(api_client_cliente, db):
    """
    # get /distribuidoras_cliente/{id}
    Testa o acesso com cliente inexistente.
    
    Objetivo: Tentar acessar os dados de um cliente que não existe e esperar retorno 404.
    Retorno esperado: Status 404.
    """
    url = ENDPOINT + "99999"
    response = api_client_cliente.get(url)
    assert response.status_code == 404

def test_listar_distribuidoras_cliente_id_invalido(api_client_cliente, db):
    """
    # get /distribuidoras_cliente/{id}
    Testa o endpoint passando um ID inválido (não numérico).
    
    Objetivo: Verificar se o endpoint retorna erro (400 ou 404) para ID inválido.
    Retorno esperado: Status 400 ou 404.
    """
    url = ENDPOINT + "abc"
    response = api_client_cliente.get(url)
    assert response.status_code in (400, 404)

def test_listar_distribuidoras_cliente_estrutura_resposta(api_client_cliente, db, criar_cliente_com_distribuidoras):
    """
    # get /distribuidoras_cliente/{id}
    Testa a estrutura da resposta JSON.
    
    Objetivo: Verificar que a resposta contém as chaves "total_items", "total_pages", "current_page", "page_size" e "items".
    Retorno esperado: JSON contendo todas as chaves mencionadas.
    """
    cliente = criar_cliente_com_distribuidoras
    url = ENDPOINT + f"{cliente.user.id}"
    response = api_client_cliente.get(url)
    assert response.status_code == 200
    data = json.loads(response.content)
    for chave in ["total_items", "total_pages", "current_page", "page_size", "items"]:
        assert chave in data

def test_listar_distribuidoras_cliente_outro_cliente(api_client_cliente, db):
    """
    # get /distribuidoras_cliente/{id}
    Teste: Listar distribuidoras de outro cliente.
    
    Objetivo:
        Verificar que um usuário autenticado como cliente (CL) não pode acessar
        as distribuidoras associadas a outro cliente. A expectativa é que o acesso seja negado.
    
    Retorno Esperado:
        - Status HTTP 403 ou 404, indicando que o usuário não tem permissão para visualizar os dados de outro cliente.
    """
    from usuarios.models import Cliente
    from distribuidoras.models import Distribuidora, Cliente_Distribuidora

    # Cria um segundo cliente (cliente_outro) com distribuidoras associadas.
    user_outro = Users.objects.create_user(username="cliente_outro", password="senha123", tipos="CL")
    cliente_outro = Cliente.objects.create(user=user_outro)
    distribuidora = Distribuidora.objects.create(nome="Distribuidora Outro Cliente")
    Cliente_Distribuidora.objects.create(cliente=cliente_outro, distribuidora=distribuidora, status=True)

    # Tenta acessar os dados do cliente_outro usando o token do cliente autenticado (api_client_cliente)
    # Note que o token de api_client_cliente pertence a "cliente_teste" (definido na fixture),
    # e agora estamos solicitando informações do cliente cujo ID é de "cliente_outro".
    url = ENDPOINT + f"{cliente_outro.user.id}"
    response = api_client_cliente.get(url)

    # O comportamento esperado depende da aplicação é não permitir que um cliente veja os dados de outro, esperamos 403 ou 404.
    assert response.status_code in (403, 404)


# patch /distribuidoras_clientes/{cliente_id}/{distribuidora_id}
ENDPOINT = "/api/v1/distribuidoras_clientes/"

@pytest.fixture
def api_client_admin(db):
    """
    # patch /distribuidoras_clientes/{cliente_id}/{distribuidora_id}
    Cria um cliente autenticado com usuário administrador (role "AD")
    e gera um token JWT válido para os testes.
    """
    client = Client()
    user = Users.objects.create_user(username="admin_teste", password="senha123", tipos="AD")
    Administrador.objects.create(user=user)
    from rest_framework_simplejwt.tokens import AccessToken
    token = AccessToken.for_user(user)
    client.defaults["HTTP_AUTHORIZATION"] = f"Bearer {token}"
    return client

@pytest.fixture
def criar_associacao_cliente_distribuidora(db):
    """
    # patch /distribuidoras_clientes/{cliente_id}/{distribuidora_id}
    Cria uma distribuidora e associa-a tanto ao administrador quanto a um cliente,
    criando um registro em Cliente_Distribuidora com desconto inicial 0 e status True.
    Retorna a instância de Cliente_Distribuidora.
    """
    # Cria a distribuidora e associa ao administrador
    distribuidora = Distribuidora.objects.create(nome="Distribuidora Cliente Teste")
    admin_user = Users.objects.get(username="admin_teste")
    admin = Administrador.objects.get(user=admin_user)
    assoc_admin = Organizacao_Distribuidora.objects.create(
        administrador=admin,
        distribuidora=distribuidora,
        status=True
    )
    # Cria um cliente (usuário com role "CL")
    cliente_user = Users.objects.create_user(username="cliente_teste", password="senha123", tipos="CL")
    cliente = Cliente.objects.create(user=cliente_user)
    # Associa a distribuidora ao cliente
    assoc_cliente = Cliente_Distribuidora.objects.create(
        cliente=cliente,
        distribuidora=assoc_admin,
        status=True,
        desconto=0
    )
    return assoc_cliente

def test_editar_distribuidoras_cliente_sucesso(api_client_admin, criar_associacao_cliente_distribuidora):
    """
    # patch /distribuidoras_clientes/{cliente_id}/{distribuidora_id}
    Teste: Edição bem-sucedida de distribuidora para cliente.
    
    Objetivo: Verificar que, com payload válido, o endpoint atualiza os campos "desconto" e "status"
    e retorna os dados esperados.
    
    Retorno esperado: Status 200 com JSON contendo "msg", "id", "cliente", "distribuidora", "status" e "desconto".
    """
    assoc_cliente = criar_associacao_cliente_distribuidora
    payload = {"desconto": 10, "status": True}
    url = ENDPOINT + f"{assoc_cliente.cliente.user.id}/{assoc_cliente.id}"
    response = api_client_admin.patch(url, data=json.dumps(payload), content_type="application/json")
    assert response.status_code == 200
    data = json.loads(response.content)
    assert data.get("msg") == "Distribuidora editada com sucesso"
    assert data.get("id") == assoc_cliente.id
    # Verifica o nome do cliente (usando o first_name, conforme o endpoint)
    assert data.get("cliente") == assoc_cliente.cliente.user.first_name
    # Verifica que o nome da distribuidora foi retornado corretamente
    assert "distribuidora" in data
    assert data.get("status") == payload["status"]
    assert data.get("desconto") == payload["desconto"]

def test_editar_distribuidoras_cliente_sem_permissao(api_client_admin, criar_associacao_cliente_distribuidora, db):
    """
    # patch /distribuidoras_clientes/{cliente_id}/{distribuidora_id}
    Teste: Edição sem permissão.
    
    Objetivo: Simular a tentativa de editar uma distribuidora associada a um administrador diferente
    do usuário autenticado.
    
    Retorno esperado: Status 403 com mensagem "Você não tem permissão para editar esta distribuidora".
    """
    assoc_cliente = criar_associacao_cliente_distribuidora
    # Altera o administrador da associação para outro usuário
    outro_user = Users.objects.create_user(username="admin_outro", password="senha123", tipos="AD")
    outro_admin = Administrador.objects.create(user=outro_user)
    assoc_cliente.distribuidora.administrador = outro_admin
    assoc_cliente.distribuidora.save()
    
    payload = {"desconto": 15, "status": True}
    url = ENDPOINT + f"{assoc_cliente.cliente.user.id}/{assoc_cliente.id}"
    response = api_client_admin.patch(url, data=json.dumps(payload), content_type="application/json")
    assert response.status_code == 403
    assert "Você não tem permissão" in response.content.decode()

def test_editar_distribuidoras_cliente_ativar_distribuidora_inativa(api_client_admin, criar_associacao_cliente_distribuidora, db):
    """
    # patch /distribuidoras_clientes/{cliente_id}/{distribuidora_id}
    Teste: Tentativa de ativar distribuidora inativa.
    
    Objetivo: Verificar que, se a distribuidora estiver inativa e o payload tentar ativá-la,
    o endpoint retorna erro.
    
    Retorno esperado: Status 403 com mensagem "Você não tem permissão para ativar esta distribuidora".
    """
    assoc_cliente = criar_associacao_cliente_distribuidora
    # Define a distribuidora como inativa
    assoc_cliente.distribuidora.status = False
    assoc_cliente.distribuidora.save()
    
    payload = {"desconto": 5, "status": True}  # Tentar ativar
    url = ENDPOINT + f"{assoc_cliente.cliente.user.id}/{assoc_cliente.id}"
    response = api_client_admin.patch(url, data=json.dumps(payload), content_type="application/json")
    assert response.status_code == 403
    assert "Você não tem permissão para ativar" in response.content.decode()

def test_editar_distribuidoras_cliente_payload_invalido(api_client_admin, criar_associacao_cliente_distribuidora):
    """
    # patch /distribuidoras_clientes/{cliente_id}/{distribuidora_id}
    Teste: Payload inválido.
    
    Objetivo: Enviar um payload sem os campos obrigatórios ("desconto" e "status") e verificar a validação.
    
    Retorno esperado: Status 400 ou 422 com mensagem de erro de validação.
    """
    assoc_cliente = criar_associacao_cliente_distribuidora
    payload = {}  # Payload vazio
    url = ENDPOINT + f"{assoc_cliente.cliente.user.id}/{assoc_cliente.id}"
    response = api_client_admin.patch(url, data=json.dumps(payload), content_type="application/json")
    assert response.status_code in (400, 422)

def test_editar_distribuidoras_cliente_id_invalido(api_client_admin, db):
    """
    # patch /distribuidoras_clientes/{cliente_id}/{distribuidora_id}
    Teste: ID inválido.
    
    Objetivo: Tentar editar uma associação passando valores não numéricos para cliente_id ou distribuidora_id.
    
    Retorno esperado: Status 400 ou 404.
    """
    payload = {"desconto": 10, "status": True}
    url = ENDPOINT + "abc/xyz"
    response = api_client_admin.patch(url, data=json.dumps(payload), content_type="application/json")
    assert response.status_code in (400, 404)

def test_editar_distribuidoras_cliente_cliente_inexistente(api_client_admin, db):
    """
    # patch /distribuidoras_clientes/{cliente_id}/{distribuidora_id}
    Teste: Cliente inexistente.
    
    Objetivo: Tentar editar a associação de distribuidora para um cliente que não existe.
    
    Retorno esperado: Status 404.
    """
    # Cria uma distribuidora e associação para garantir que o distribuidora_id exista
    distribuidora = Distribuidora.objects.create(nome="Distribuidora Para Teste")
    admin = Administrador.objects.get(user__username="admin_teste")
    assoc_admin = Organizacao_Distribuidora.objects.create(administrador=admin, distribuidora=distribuidora, status=True)
    Cliente_Distribuidora.objects.create(cliente=Cliente.objects.first(), distribuidora=assoc_admin, status=True, desconto=0)
    
    url = ENDPOINT + f"99999/{assoc_admin.id}"
    payload = {"desconto": 10, "status": True}
    response = api_client_admin.patch(url, data=json.dumps(payload), content_type="application/json")
    assert response.status_code == 404

def test_editar_distribuidoras_cliente_sem_autenticacao(db):
    """
    # patch /distribuidoras_clientes/{cliente_id}/{distribuidora_id}
    Teste: Edição sem autenticação.
    
    Objetivo: Tentar acessar o endpoint PATCH sem um token JWT válido.
    
    Retorno esperado: Status 401 ou 403.
    """
    client = Client()  # Sem autenticação
    payload = {"desconto": 10, "status": True}
    url = ENDPOINT + "1/1"
    response = client.patch(url, data=json.dumps(payload), content_type="application/json")
    assert response.status_code in (401, 403)

def test_editar_distribuidora_cliente_de_outro_cliente(api_client_admin, db):
    """
    # patch /distribuidoras_clientes/{cliente_id}/{distribuidora_id}
    Teste: Tentar editar distribuidora associada a um cliente cujo registro foi criado por outro administrador.
    
    Objetivo:
        Simular a tentativa de edição de uma associação de distribuidora onde o administrador
        vinculado à distribuidora é diferente do administrador autenticado. O endpoint deve
        retornar erro 403, indicando que o usuário não tem permissão para editar esta distribuidora.
    
    Retorno Esperado:
        - Status HTTP 403 com mensagem informando "Você não tem permissão para editar esta distribuidora".
    """
    from usuarios.models import Users, Administrador, Cliente
    from distribuidoras.models import Distribuidora, Organizacao_Distribuidora, Cliente_Distribuidora

    # Cria um segundo administrador (Admin B) que será associado à distribuidora
    user_outro = Users.objects.create_user(username="admin_outro", password="senha123", tipos="AD")
    admin_outro = Administrador.objects.create(user=user_outro)

    # Cria uma distribuidora e associa-a a Admin B
    distribuidora = Distribuidora.objects.create(nome="Distribuidora de Outro Admin")
    associacao_admin = Organizacao_Distribuidora.objects.create(
        administrador=admin_outro,
        distribuidora=distribuidora,
        status=True
    )

    # Cria um cliente e associa a distribuidora (via Cliente_Distribuidora)
    user_cliente = Users.objects.create_user(username="cliente_teste", password="senha123", tipos="CL")
    cliente = Cliente.objects.create(user=user_cliente)
    associacao_cliente = Cliente_Distribuidora.objects.create(
        cliente=cliente,
        distribuidora=associacao_admin,
        status=True,
        desconto=0
    )

    # Tenta editar a associação usando o token do admin autenticado (Admin A) via api_client_admin,
    # que é diferente de Admin B (associado à distribuidora).
    payload = {"desconto": 20, "status": True}
    url = ENDPOINT + f"{cliente.user.id}/{associacao_cliente.id}"
    response = api_client_admin.patch(url, data=json.dumps(payload), content_type="application/json")
    
    assert response.status_code == 403
    assert "Você não tem permissão" in response.content.decode()

# Endpoint: GET /distribuidora_cliente/{cliente_id}/{distribuidora_id}
ENDPOINT = "/api/v1/distribuidora_cliente/"

@pytest.fixture
def criar_associacao_cliente_distribuidora_detail(db, api_client_admin):
    """
    # get /distribuidora_cliente/{cliente_id}/{distribuidora_id}
    Cria uma associação de Cliente_Distribuidora para teste do endpoint de detalhes.
    
    Cria:
      - Uma distribuidora e a associa ao administrador autenticado via Organizacao_Distribuidora.
      - Um cliente e associa a distribuidora por meio de Cliente_Distribuidora.
      
    Retorna a instância de Cliente_Distribuidora.
    """
    # Cria a distribuidora
    distrib = Distribuidora.objects.create(nome="Distribuidora Detail Teste")
    admin_user = Users.objects.get(username="admin_teste")
    admin = Administrador.objects.get(user=admin_user)
    assoc_admin = Organizacao_Distribuidora.objects.create(
        administrador=admin,
        distribuidora=distrib,
        status=True
    )
    # Cria um cliente
    cliente_user = Users.objects.create_user(username="cliente_detail", password="senha123", tipos="CL")
    cliente = Cliente.objects.create(user=cliente_user)
    # Cria a associação entre cliente e distribuidora (Cliente_Distribuidora)
    assoc_cliente = Cliente_Distribuidora.objects.create(
        cliente=cliente,
        distribuidora=assoc_admin,
        status=True,
        desconto=5
    )
    return assoc_cliente

def test_detail_distribuidora_cliente_sucesso(api_client_admin, criar_associacao_cliente_distribuidora_detail):
    """
    # get /distribuidora_cliente/{cliente_id}/{distribuidora_id}
    Teste: Detalhes da distribuidora - sucesso.
    
    Objetivo: Verificar que o endpoint retorna os detalhes corretos da associação,
              incluindo dados do cliente e da distribuidora.
              
    Retorno esperado: Status 200 e JSON contendo as chaves "id", "desconto", "status",
                      "cliente" (com "id" e "nome") e "distribuidora" (com "id" e "nome").
    """
    assoc_cliente = criar_associacao_cliente_distribuidora_detail
    cliente_id = assoc_cliente.cliente.user.id
    # O parâmetro distribuidora_id deve ser o ID do Organizacao_Distribuidora vinculado à associação
    distribuidora_id = assoc_cliente.distribuidora.id
    url = ENDPOINT + f"{cliente_id}/{distribuidora_id}"
    response = api_client_admin.get(url)
    assert response.status_code == 200
    data = json.loads(response.content)
    # Verifica a existência das chaves
    for chave in ["id", "desconto", "status", "cliente", "distribuidora"]:
        assert chave in data
    # Verifica dados do cliente
    assert data["cliente"]["id"] == assoc_cliente.cliente.user.id
    assert data["cliente"]["nome"] == assoc_cliente.cliente.user.first_name
    # Verifica dados da distribuidora
    distribuidora_obj = assoc_cliente.distribuidora.distribuidora  # A distribuidora real vinculada à associação
    assert data["distribuidora"]["id"] == distribuidora_obj.id
    assert data["distribuidora"]["nome"] == distribuidora_obj.nome

def test_detail_distribuidora_cliente_sem_permissao(api_client_admin, criar_associacao_cliente_distribuidora_detail):
    """
    # get /distribuidora_cliente/{cliente_id}/{distribuidora_id}
    Teste: Detalhes sem permissão.
    
    Objetivo: Simular que a associação pertence a um administrador diferente do autenticado.
              O endpoint deve retornar erro 404.
    
    Retorno esperado: Status 404 e mensagem informando que o usuário não tem permissão para ver os detalhes.
    """
    assoc_cliente = criar_associacao_cliente_distribuidora_detail
    # Altera o administrador da associação para outro administrador
    outro_user = Users.objects.create_user(username="admin_outro", password="senha123", tipos="AD")
    outro_admin = Administrador.objects.create(user=outro_user)
    assoc_cliente.distribuidora.administrador = outro_admin
    assoc_cliente.distribuidora.save()
    
    cliente_id = assoc_cliente.cliente.user.id
    distribuidora_id = assoc_cliente.distribuidora.id
    url = ENDPOINT + f"{cliente_id}/{distribuidora_id}"
    response = api_client_admin.get(url)
    assert response.status_code == 404
    data = json.loads(response.content)
    assert "não tem permissão" in data.get("detail", "").lower()

def test_detail_distribuidora_cliente_associacao_inexistente(api_client_admin, db):
    """
    # get /distribuidora_cliente/{cliente_id}/{distribuidora_id}
    Teste: Associação inexistente.
    
    Objetivo: Tentar acessar os detalhes de uma associação que não existe.
    
    Retorno esperado: Status 404.
    """
    url = ENDPOINT + "99999/99999"
    response = api_client_admin.get(url)
    assert response.status_code == 404

def test_detail_distribuidora_cliente_id_invalido(api_client_admin, db):
    """
    # get /distribuidora_cliente/{cliente_id}/{distribuidora_id}
    Teste: IDs inválidos.
    
    Objetivo: Tentar acessar o endpoint passando IDs não numéricos.
    
    Retorno esperado: Status 400 ou 404.
    """
    url = ENDPOINT + "abc/xyz"
    response = api_client_admin.get(url)
    assert response.status_code in (400, 404)

def test_detail_distribuidora_cliente_estrutura_resposta(api_client_admin, criar_associacao_cliente_distribuidora_detail):
    """
    # get /distribuidora_cliente/{cliente_id}/{distribuidora_id}
    Teste: Estrutura da resposta.
    
    Objetivo: Confirmar que a resposta JSON contém as chaves obrigatórias e que a estrutura é consistente.
    
    Retorno esperado: JSON contendo "id", "desconto", "status", "cliente" e "distribuidora".
    """
    assoc_cliente = criar_associacao_cliente_distribuidora_detail
    cliente_id = assoc_cliente.cliente.user.id
    distribuidora_id = assoc_cliente.distribuidora.id
    url = ENDPOINT + f"{cliente_id}/{distribuidora_id}"
    response = api_client_admin.get(url)
    assert response.status_code == 200
    data = json.loads(response.content)
    keys_esperadas = {"id", "desconto", "status", "cliente", "distribuidora"}
    assert keys_esperadas.issubset(data.keys())
