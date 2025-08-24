# Usa a imagem Python baseada no Debian Buster como base
FROM python:3.10-buster

# Define o diretório de trabalho dentro do container
WORKDIR /app

# Instala as dependências do sistema necessárias
RUN apt-get update && apt-get install -y \
    build-essential \
    libssl-dev \
    libffi-dev \
    libmariadb-dev-compat \
    libmariadb-dev \
    pkg-config \
    gcc \
    python3-dev \
    python3-pip \
    libc6-dev \
    locales && \
    apt-get clean && rm -rf /var/lib/apt/lists/*

# Gera os locales necessários
RUN sed -i '/pt_BR.UTF-8/s/^# //g' /etc/locale.gen && \
    sed -i '/en_US.UTF-8/s/^# //g' /etc/locale.gen && \
    locale-gen

# Define a localidade padrão para pt_BR.UTF-8
ENV LANG=pt_BR.UTF-8  
ENV LANGUAGE=pt_BR:pt  
ENV LC_ALL=pt_BR.UTF-8

# Atualiza o pip
RUN python -m pip install --upgrade pip

# Copia o arquivo de requisitos para o container
COPY requirements.txt ./

COPY wait-for-it.sh /app/wait-for-it.sh
RUN chmod +x /app/wait-for-it.sh
# Instala as dependências do projeto, ignorando falhas específicas
RUN pip install --no-cache-dir --no-binary twisted-iocpsupport -r requirements.txt || true

# Tenta instalar o Django e outras dependências importantes novamente para garantir que sejam instaladas
RUN pip install Django djangorestframework channels channels-redis gunicorn || true

# Copia todo o código do projeto para o container
COPY . .

# Adiciona um novo usuário não root
RUN useradd -ms /bin/bash django_user

# Cria o diretório de logs com permissões para o usuário django_user
RUN mkdir -p /app/logs && chown -R django_user:django_user /app/logs

# Muda o usuário para o novo usuário criado
USER django_user

# Define a porta padrão que o Django irá usar
EXPOSE 8000

# Comando para rodar o servidor Django
CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]
