from celery import shared_task
from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from datetime import datetime
from .api import gerar_senha_segura, send_password_email
from .models import Users

# Importar tasks do Zapsign para registro no Celery
try:
    from .tasks_zapsign import (
        criar_template_termo_adesao_parceiro,
        sincronizar_documento_zapsign,
        sincronizar_documentos_recentes
    )
except ImportError as e:
    # Se houver erro na importação, log mas não interrompa
    import logging
    logger = logging.getLogger(__name__)
    logger.warning(f"Não foi possível importar tasks do Zapsign: {e}")

# Importar tasks de documentos para registro no Celery
try:
    from .tasks_documentos import (
        processar_webhook_zapsign,
        gerar_relatorio_documentos_parceiro,
        limpar_documentos_antigos,
        atualizar_estatisticas_documentos
    )
except ImportError as e:
    import logging
    logger = logging.getLogger(__name__)
    logger.warning(f"Não foi possível importar tasks de documentos: {e}")

@shared_task
def send_password_notification_task(user_id, admin_email, admin_name):
    """
    Tarefa assíncrona para enviar email com senha provisória para um administrador.
    
    Args:
        user_id: ID do usuário criado
        admin_email: Email do administrador
        admin_name: Nome do administrador
    """
    try:
        # Obter o usuário
        user = Users.objects.get(id=user_id)
        
        # Gerar senha provisória
        senha_provisoria = gerar_senha_segura()
        
        # Configurar o usuário com a nova senha
        user.set_password(senha_provisoria)
        user.save(update_fields=['password'])
        
        # Usar a mesma função que funciona na redefinição de senha
        send_password_email(user, senha_provisoria, admin_email)
        
        return f"Email enviado com sucesso para {admin_email}"
    except Users.DoesNotExist:
        return f"Erro: Usuário com ID {user_id} não encontrado"
    except Exception as e:
        return f"Erro ao enviar email: {str(e)}"

@shared_task
def send_update_notification_task(user_id, admin_email, admin_name, entity_type):
    """
    Tarefa assíncrona para enviar email de atualização de usuário.
    
    Args:
        user_id: ID do usuário atualizado
        admin_email: Email do administrador
        admin_name: Nome do administrador
        entity_type: Tipo de entidade (Cliente, Gerador, Unidade Consumidora)
    """
    try:
        # Obter o usuário
        user = Users.objects.get(id=user_id)
        
        # Preparar o email
        subject = f"{entity_type} Atualizado - Energee"
        from_email = settings.DEFAULT_FROM_EMAIL or "painel.energee@gmail.com"
        to_email = [admin_email]
        
        # Incluir o ano atual para o rodapé do email
        current_year = datetime.now().year
        
        # Conteúdo do email (versão texto simples)
        text_content = f"""
        Olá {admin_name},
        
        Um {entity_type.lower()} foi atualizado no sistema Energee:
        
        Nome: {user.get_full_name() or user.username}
        Email: {user.email}
        UC: {user.username}
        
        Esta é uma notificação automática.
        
        Atenciosamente,
        Equipe Energee
        
        © {current_year} Energee - Todos os direitos reservados
        """
        
        # Renderizar o template HTML
        html_content = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="UTF-8">
            <meta name="viewport" content="width=device-width, initial-scale=1.0">
            <title>{entity_type} Atualizado - Energee</title>
            <style>
                body {{
                    font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
                    line-height: 1.6;
                    color: #333;
                    max-width: 600px;
                    margin: 0 auto;
                    padding: 20px;
                    background-color: #f5f5f5;
                }}
                .container {{
                    border-radius: 10px;
                    padding: 30px;
                    background-color: #ffffff;
                    box-shadow: 0 4px 6px rgba(0, 0, 0, 0.05);
                }}
                .header {{
                    text-align: center;
                    margin-bottom: 30px;
                    padding-bottom: 15px;
                    border-bottom: 2px solid #7d4cdb;
                }}
                .company-name {{
                    font-size: 32px;
                    font-weight: bold;
                    color: #7d4cdb;
                    margin: 0;
                    letter-spacing: 1px;
                }}
                .subtitle {{
                    font-size: 18px;
                    color: #444;
                    margin-top: 5px;
                }}
                .footer {{
                    margin-top: 40px;
                    font-size: 13px;
                    color: #777;
                    text-align: center;
                    padding-top: 20px;
                    border-top: 1px solid #eee;
                }}
                p {{
                    margin: 15px 0;
                    font-size: 16px;
                }}
                .greeting {{
                    font-size: 20px;
                    font-weight: 500;
                }}
                .user-info {{
                    margin: 20px 0;
                    padding: 15px;
                    background-color: #f9f9f9;
                    border-radius: 5px;
                }}
                .user-info p {{
                    margin: 8px 0;
                    font-size: 15px;
                }}
                .user-info strong {{
                    font-weight: 600;
                    color: #555;
                }}
            </style>
        </head>
        <body>
            <div class="container">
                <div class="header">
                    <h1 class="company-name">ENERGEE</h1>
                    <p class="subtitle">Gestão de Energia</p>
                </div>
                
                <p class="greeting">Olá, {admin_name}!</p>
                
                <p>Um {entity_type.lower()} foi atualizado no sistema Energee:</p>
                
                <div class="user-info">
                    <p><strong>Nome:</strong> {user.get_full_name() or user.username}</p>
                    <p><strong>Email:</strong> {user.email}</p>
                    <p><strong>UC:</strong> {user.username}</p>
                </div>
                
                <p>Atenciosamente,<br><strong>Equipe Energee</strong></p>
                
                <div class="footer">
                    <p>Este é um email automático, por favor não responda. Para entrar em contato conosco, utilize os canais oficiais disponíveis em nosso site.</p>
                    <p>&copy; {current_year} Energee - Todos os direitos reservados</p>
                </div>
            </div>
        </body>
        </html>
        """
        
        # Configurar o email
        email = EmailMultiAlternatives(subject, text_content, from_email, to_email)
        email.attach_alternative(html_content, "text/html")
        email.send()
        
        return f"Email de atualização enviado com sucesso para {admin_email}"
    except Users.DoesNotExist:
        return f"Erro: Usuário com ID {user_id} não encontrado"
    except Exception as e:
        return f"Erro ao enviar email de atualização: {str(e)}"

@shared_task
def send_delete_notification_task(user_data, admin_email, admin_name, entity_type):
    """
    Tarefa assíncrona para enviar email de exclusão de usuário.
    
    Args:
        user_data: Dicionário com dados do usuário excluído (nome, email, username)
        admin_email: Email do administrador
        admin_name: Nome do administrador
        entity_type: Tipo de entidade (Cliente, Gerador, Unidade Consumidora)
    """
    try:
        # Preparar o email
        subject = f"{entity_type} Excluído - Energee"
        from_email = settings.DEFAULT_FROM_EMAIL or "painel.energee@gmail.com"
        to_email = [admin_email]
        
        # Extrair dados do usuário
        user_name = user_data.get('name', 'Nome não disponível')
        user_email = user_data.get('email', 'Email não disponível')
        user_username = user_data.get('username', 'UC não disponível')
        
        # Incluir o ano atual para o rodapé do email
        current_year = datetime.now().year
        
        # Conteúdo do email (versão texto simples)
        text_content = f"""
        Olá {admin_name},
        
        Um {entity_type.lower()} foi excluído do sistema Energee:
        
        Nome: {user_name}
        Email: {user_email}
        UC: {user_username}
        
        Esta é uma notificação automática.
        
        Atenciosamente,
        Equipe Energee
        
        © {current_year} Energee - Todos os direitos reservados
        """
        
        # Renderizar o template HTML
        html_content = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="UTF-8">
            <meta name="viewport" content="width=device-width, initial-scale=1.0">
            <title>{entity_type} Excluído - Energee</title>
            <style>
                body {{
                    font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
                    line-height: 1.6;
                    color: #333;
                    max-width: 600px;
                    margin: 0 auto;
                    padding: 20px;
                    background-color: #f5f5f5;
                }}
                .container {{
                    border-radius: 10px;
                    padding: 30px;
                    background-color: #ffffff;
                    box-shadow: 0 4px 6px rgba(0, 0, 0, 0.05);
                }}
                .header {{
                    text-align: center;
                    margin-bottom: 30px;
                    padding-bottom: 15px;
                    border-bottom: 2px solid #7d4cdb;
                }}
                .company-name {{
                    font-size: 32px;
                    font-weight: bold;
                    color: #7d4cdb;
                    margin: 0;
                    letter-spacing: 1px;
                }}
                .subtitle {{
                    font-size: 18px;
                    color: #444;
                    margin-top: 5px;
                }}
                .footer {{
                    margin-top: 40px;
                    font-size: 13px;
                    color: #777;
                    text-align: center;
                    padding-top: 20px;
                    border-top: 1px solid #eee;
                }}
                p {{
                    margin: 15px 0;
                    font-size: 16px;
                }}
                .greeting {{
                    font-size: 20px;
                    font-weight: 500;
                }}
                .user-info {{
                    margin: 20px 0;
                    padding: 15px;
                    background-color: #f9f9f9;
                    border-radius: 5px;
                    border-left: 4px solid #ff6b6b;
                }}
                .user-info p {{
                    margin: 8px 0;
                    font-size: 15px;
                }}
                .user-info strong {{
                    font-weight: 600;
                    color: #555;
                }}
                .alert {{
                    background-color: #fff0f0;
                    border-left: 4px solid #ff6b6b;
                    padding: 15px;
                    margin: 20px 0;
                    border-radius: 0 4px 4px 0;
                }}
            </style>
        </head>
        <body>
            <div class="container">
                <div class="header">
                    <h1 class="company-name">ENERGEE</h1>
                    <p class="subtitle">Gestão de Energia</p>
                </div>
                
                <p class="greeting">Olá, {admin_name}!</p>
                
                <div class="alert">
                    <p><strong>Aviso:</strong> Um {entity_type.lower()} foi excluído do sistema Energee.</p>
                </div>
                
                <p>Detalhes do {entity_type.lower()} excluído:</p>
                
                <div class="user-info">
                    <p><strong>Nome:</strong> {user_name}</p>
                    <p><strong>Email:</strong> {user_email}</p>
                    <p><strong>UC:</strong> {user_username}</p>
                </div>
                
                <p>Atenciosamente,<br><strong>Equipe Energee</strong></p>
                
                <div class="footer">
                    <p>Este é um email automático, por favor não responda. Para entrar em contato conosco, utilize os canais oficiais disponíveis em nosso site.</p>
                    <p>&copy; {current_year} Energee - Todos os direitos reservados</p>
                </div>
            </div>
        </body>
        </html>
        """
        
        # Configurar o email
        email = EmailMultiAlternatives(subject, text_content, from_email, to_email)
        email.attach_alternative(html_content, "text/html")
        email.send()
        
        return f"Email de exclusão enviado com sucesso para {admin_email}"
    except Exception as e:
        return f"Erro ao enviar email de exclusão: {str(e)}" 

@shared_task
def processar_ucs_beneficiarias_task():
    """
    Tarefa assíncrona para processar UCs do arquivo Excel de beneficiárias.
    """
    import pandas as pd
    import os
    from datetime import datetime
    from time import sleep
    from .models import Users, Cliente, Distribuidora, UnidadeConsumidora, Usinas
    
    # Definir o caminho para o arquivo Excel na raiz do projeto
    caminho_arquivo = r'Relatório Beneficiárias.xlsx'
    
    try:
        # Ler o arquivo Excel
        df = pd.read_excel(caminho_arquivo)
        
        # Verificar UCs únicas
        ucs_unicas = df['UC'].nunique()
        print(f"Total de UCs únicas encontradas: {ucs_unicas}")
        
        # Calcular média de consumo por UC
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
            first_name = str(row.get('Titular', f'unidade_{username}'))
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
                except Cliente.DoesNotExist:
                    print(f"  AVISO: Cliente com ID {cliente_id} não encontrado")
            
            # Buscar distribuidora
            try:
                distribuidora = Distribuidora.objects.get(pk=distribuidora_id)
            except Distribuidora.DoesNotExist:
                print(f"  ERRO: Distribuidora com ID {distribuidora_id} não encontrada")
                continue
            
            usina = Usinas.objects.get(uc=row["UC Ger."])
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
                pass
        
        sleep(10)
        
        return f"Processamento concluído! {ucs_unicas} UCs processadas com sucesso."
        
    except FileNotFoundError:
        return f"Erro: Arquivo não encontrado no caminho: {caminho_arquivo}"
    except Exception as e:
        return f"Erro ao processar arquivo Excel: {str(e)}" 