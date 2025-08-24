from celery import shared_task
from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from datetime import datetime

@shared_task
def send_usina_create_notification_task(usina_data, admin_email, admin_name):
    """
    Tarefa assíncrona para enviar email de notificação de criação de usina.
    
    Args:
        usina_data: Dicionário com dados da usina criada
        admin_email: Email do administrador
        admin_name: Nome do administrador
    """
    try:
        # Preparar o email
        subject = "Nova Usina Criada - Energee"
        from_email = settings.DEFAULT_FROM_EMAIL or "painel.energee@gmail.com"
        to_email = [admin_email]
        
        # Extrair dados da usina
        usina_nome = usina_data.get('nome', 'Nome não disponível')
        usina_uc = usina_data.get('uc', 'UC não disponível')
        usina_fonte = usina_data.get('fonte_display', 'Fonte não disponível')
        usina_potencia = usina_data.get('potencia', 'Potência não disponível')
        
        # Incluir o ano atual para o rodapé do email
        current_year = datetime.now().year
        
        # Conteúdo do email (versão texto simples)
        text_content = f"""
        Olá {admin_name},
        
        Uma nova usina foi criada no sistema Energee:
        
        Nome: {usina_nome}
        UC: {usina_uc}
        Fonte: {usina_fonte}
        Potência: {usina_potencia}
        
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
            <title>Nova Usina Criada - Energee</title>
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
                .usina-info {{
                    margin: 20px 0;
                    padding: 15px;
                    background-color: #f9f9f9;
                    border-radius: 5px;
                    border-left: 4px solid #4CAF50;
                }}
                .usina-info p {{
                    margin: 8px 0;
                    font-size: 15px;
                }}
                .usina-info strong {{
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
                
                <p>Uma nova usina foi criada no sistema Energee:</p>
                
                <div class="usina-info">
                    <p><strong>Nome:</strong> {usina_nome}</p>
                    <p><strong>UC:</strong> {usina_uc}</p>
                    <p><strong>Fonte:</strong> {usina_fonte}</p>
                    <p><strong>Potência:</strong> {usina_potencia}</p>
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
        
        return f"Email de criação de usina enviado com sucesso para {admin_email}"
    except Exception as e:
        return f"Erro ao enviar email de criação de usina: {str(e)}"

@shared_task
def send_usina_update_notification_task(usina_data, admin_email, admin_name):
    """
    Tarefa assíncrona para enviar email de notificação de atualização de usina.
    
    Args:
        usina_data: Dicionário com dados da usina atualizada
        admin_email: Email do administrador
        admin_name: Nome do administrador
    """
    try:
        # Preparar o email
        subject = "Usina Atualizada - Energee"
        from_email = settings.DEFAULT_FROM_EMAIL or "painel.energee@gmail.com"
        to_email = [admin_email]
        
        # Extrair dados da usina
        usina_nome = usina_data.get('nome', 'Nome não disponível')
        usina_uc = usina_data.get('uc', 'UC não disponível')
        usina_fonte = usina_data.get('fonte_display', 'Fonte não disponível')
        usina_potencia = usina_data.get('potencia', 'Potência não disponível')
        
        # Incluir o ano atual para o rodapé do email
        current_year = datetime.now().year
        
        # Conteúdo do email (versão texto simples)
        text_content = f"""
        Olá {admin_name},
        
        Uma usina foi atualizada no sistema Energee:
        
        Nome: {usina_nome}
        UC: {usina_uc}
        Fonte: {usina_fonte}
        Potência: {usina_potencia}
        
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
            <title>Usina Atualizada - Energee</title>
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
                .usina-info {{
                    margin: 20px 0;
                    padding: 15px;
                    background-color: #f9f9f9;
                    border-radius: 5px;
                    border-left: 4px solid #2196F3;
                }}
                .usina-info p {{
                    margin: 8px 0;
                    font-size: 15px;
                }}
                .usina-info strong {{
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
                
                <p>Uma usina foi atualizada no sistema Energee:</p>
                
                <div class="usina-info">
                    <p><strong>Nome:</strong> {usina_nome}</p>
                    <p><strong>UC:</strong> {usina_uc}</p>
                    <p><strong>Fonte:</strong> {usina_fonte}</p>
                    <p><strong>Potência:</strong> {usina_potencia}</p>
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
        
        return f"Email de atualização de usina enviado com sucesso para {admin_email}"
    except Exception as e:
        return f"Erro ao enviar email de atualização de usina: {str(e)}"

@shared_task
def send_usina_delete_notification_task(usina_data, admin_email, admin_name):
    """
    Tarefa assíncrona para enviar email de notificação de exclusão de usina.
    
    Args:
        usina_data: Dicionário com dados da usina excluída
        admin_email: Email do administrador
        admin_name: Nome do administrador
    """
    try:
        # Preparar o email
        subject = "Usina Excluída - Energee"
        from_email = settings.DEFAULT_FROM_EMAIL or "painel.energee@gmail.com"
        to_email = [admin_email]
        
        # Extrair dados da usina
        usina_nome = usina_data.get('nome', 'Nome não disponível')
        usina_uc = usina_data.get('uc', 'UC não disponível')
        usina_fonte = usina_data.get('fonte_display', 'Fonte não disponível')
        usina_potencia = usina_data.get('potencia', 'Potência não disponível')
        
        # Incluir o ano atual para o rodapé do email
        current_year = datetime.now().year
        
        # Conteúdo do email (versão texto simples)
        text_content = f"""
        Olá {admin_name},
        
        Uma usina foi excluída do sistema Energee:
        
        Nome: {usina_nome}
        UC: {usina_uc}
        Fonte: {usina_fonte}
        Potência: {usina_potencia}
        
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
            <title>Usina Excluída - Energee</title>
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
                .usina-info {{
                    margin: 20px 0;
                    padding: 15px;
                    background-color: #f9f9f9;
                    border-radius: 5px;
                    border-left: 4px solid #ff6b6b;
                }}
                .usina-info p {{
                    margin: 8px 0;
                    font-size: 15px;
                }}
                .usina-info strong {{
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
                    <p><strong>Aviso:</strong> Uma usina foi excluída do sistema Energee.</p>
                </div>
                
                <p>Detalhes da usina excluída:</p>
                
                <div class="usina-info">
                    <p><strong>Nome:</strong> {usina_nome}</p>
                    <p><strong>UC:</strong> {usina_uc}</p>
                    <p><strong>Fonte:</strong> {usina_fonte}</p>
                    <p><strong>Potência:</strong> {usina_potencia}</p>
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
        
        return f"Email de exclusão de usina enviado com sucesso para {admin_email}"
    except Exception as e:
        return f"Erro ao enviar email de exclusão de usina: {str(e)}" 