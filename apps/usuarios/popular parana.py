import pandas as pd
import os
from datetime import datetime

# Definir o caminho para o arquivo Excel na raiz do projeto
caminho_arquivo = r'Relatório Geradores.xlsx'

try:
    # Ler o arquivo Excel
    df = pd.read_excel(caminho_arquivo)
    
    # Exibir informações básicas sobre o arquivo
    print(f"Arquivo carregado com sucesso!")
    print(f"Dimensões: {df.shape}")
    print(f"Colunas: {list(df.columns)}")
    print("\nPrimeiras linhas:")
    print(df.head())
    
    # Percorrer cada linha do DataFrame e criar um gerador
    print("\n" + "="*50)
    print("CRIANDO GERADORES A PARTIR DO DATAFRAME:")
    print("="*50)
    
    for index, row in df.iterrows():
        
        username = str(row.get('username', f'{row["UC Ger."]}'))   
        first_name = str(row.get('Titular', f'gerador_{row["UC Ger."]}'))
        email = str(row.get('email', f'{first_name}@example.com'))
        cpf_cnpj = str(row.get('CPF/CNPJ', '123.456.789-00'))
        cliente_id = row.get('cliente_id', 1065)
        distribuidora_id = row.get('distribuidora_id', 1)  # Default para Copel

        print(username)
        print(first_name)
        print(email)
        print(cpf_cnpj)
        print(cliente_id)
        print(distribuidora_id)

        senha_temporaria = "Temporary123!"
        
        # Criar ou buscar o usuário
        user, user_created = Users.objects.get_or_create(
            username=username,
            defaults={
                'first_name': first_name,
                'email': email,
                'tipos': 'GE',
                'is_active': True,
                'telefone': '1234567890',
                'endereco': 'Rua Exemplo, 123'
            }
        )

        user.set_password(senha_temporaria)
        user.save()

        if user_created:
            print(f"  Usuário criado: {username}")
        else:
            print(f"  Usuário já existe: {username}")
        
        # Buscar cliente se informado
        cliente = None
        if cliente_id:
            try:
                cliente = Cliente.objects.get(user_id=cliente_id)
                print(f"  Cliente encontrado: {cliente}")
            except Cliente.DoesNotExist:
                print(f"  AVISO: Cliente com ID {cliente_id} não encontrado")
        
        # Buscar distribuidora
        try:
            distribuidora = Distribuidora.objects.get(pk=distribuidora_id)
            print(f"  Distribuidora encontrada: {distribuidora}")
        except Distribuidora.DoesNotExist:
            print(f"  ERRO: Distribuidora com ID {distribuidora_id} não encontrada")
            continue
        
        # Criar ou atualizar o gerador
        gerador, gerador_created = Gerador.objects.get_or_create(
            user=user,
            defaults={
                'cpf_cnpj': cpf_cnpj,
                'cliente': cliente,
                'distribuidora': distribuidora,
                'created_at': datetime.now(),
                'updated_at': datetime.now()
            }
        )
        
        if gerador_created:
            print(f"  ✅ Gerador criado com sucesso: {gerador}")
        else:
            # Atualizar dados se necessário
            gerador.cpf_cnpj = cpf_cnpj
            gerador.cliente = cliente
            gerador.distribuidora = distribuidora
            gerador.save()
            print(f"  ✅ Gerador atualizado: {gerador}")
                
        
        print("-" * 50)
    
    print(f"\nProcessamento concluído! Total de linhas processadas: {len(df)}")
    
except FileNotFoundError:
    print(f"Arquivo não encontrado no caminho: {caminho_arquivo}")
except Exception as e:
    print(f"Erro ao ler o arquivo Excel: {str(e)}")
