import pandas as pd
import os
from datetime import datetime

# Definir o caminho para o arquivo Excel na raiz do projeto
caminho_arquivo = r'Relatório Beneficiárias.xlsx'

try:
    # Ler o arquivo Excel
    df = pd.read_excel(caminho_arquivo)
    
    # Verificar UCs únicas
    ucs_unicas = df['UC'].nunique()
    print(f"Total de UCs únicas encontradas: {ucs_unicas}")

except Exception as e:
    print(f"Erro ao ler o arquivo Excel: {str(e)}")

"""  # Calcular média de consumo por UC
    media_consumo_por_uc = df.groupby('UC')['E. Ativa TP'].mean()
    consumo_medio = {}
    for uc, media_consumo in media_consumo_por_uc.items():
        consumo_medio[uc] = media_consumo
    
    # Obter dados únicos por UC (primeira ocorrência de cada UC)
    df_unicas = df.drop_duplicates(subset=['UC'], keep='first')
    
    # Percorrer cada UC única do DataFrame e criar um consumidor
    print("\n" + "="*50)
    print("CRIANDO CONSUMIDORES A PARTIR DAS UCs ÚNICAS:")
    print("="*50)
    
    for index, row in df_unicas.iterrows():

        username = str(row.get('username', int(f'{str(row["UC"]).replace(".0", "")}')))   
        first_name = str(row.get('Titular', f'unidade_{row["UC"]}'))
        email = str(row.get('email', f'{first_name}@example.com'))
        cpf_cnpj = str(row.get('CPF/CNPJ', '123.456.789-00'))
        cliente_id = row.get('cliente_id', 1065)
        distribuidora_id = row.get('distribuidora_id', 1)  # Default para Copel
        senha_temporaria = "Temporary123!"
        
        print(f"Processando UC única: {row['UC']}")
        
        # Criar ou buscar o usuário
        user, user_created = Users.objects.get_or_create(
            username=username,
            defaults={
                'first_name': first_name,
                'email': email,
                'tipos': 'CO',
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
        
        usina = Usinas.objects.get(uc=row["UC Ger."]).first()
        # Criar ou atualizar a unidade consumidora
        unidade, unidade_created = UnidadeConsumidora.objects.get_or_create(
            user=user,
            defaults={
                'distribuidora': distribuidora,
                'cliente': cliente,
                'consumo_medio': consumo_medio[row["UC"]],
                'concorrente': False,
                'usina': usina,
                'cpf': cpf_cnpj if len(cpf_cnpj.replace('.', '').replace('-', '').replace('/', '')) == 11 else None,
                'cnpj': cpf_cnpj if len(cpf_cnpj.replace('.', '').replace('-', '').replace('/', '')) == 14 else None,
                'percentual_desconto': 0,
                'crawler_configurado': False,
                'created_at': datetime.now(),
                'updated_at': datetime.now()
            }
        )
        
        if unidade_created:
            print(f"  ✅ Unidade Consumidora criada com sucesso: {unidade}")
        else:
            # Atualizar dados se necessário
            unidade.distribuidora = distribuidora
            unidade.cliente = cliente
            if len(cpf_cnpj.replace('.', '').replace('-', '').replace('/', '')) == 11:
                unidade.cpf = cpf_cnpj
            elif len(cpf_cnpj.replace('.', '').replace('-', '').replace('/', '')) == 14:
                unidade.cnpj = cpf_cnpj
            unidade.save()
            print(f"  ✅ Unidade Consumidora atualizada: {unidade}")
                
        
        print("-" * 50)

    print(f"\nProcessamento concluído! Total de UCs únicas processadas: {len(df_unicas)}")

except FileNotFoundError:
    print(f"Arquivo não encontrado no caminho: {caminho_arquivo}")
except Exception as e:
    print(f"Erro ao ler o arquivo Excel: {str(e)}")
 """