import os
import logging
from django.http import HttpResponseForbidden, HttpResponseRedirect
from django.conf import settings
from django.contrib.auth import get_user_model

User = get_user_model()
logger = logging.getLogger(__name__)

class RestrictSwaggerMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
        # Cache para evitar múltiplas consultas ao banco
        self._allowed_user_cache = None
        self._cache_timestamp = None

    def __call__(self, request):
        # Verifica se a requisição é para a documentação do Swagger
        if not request.path.startswith('/api/v1/docs'):
            return self.get_response(request)
        
        logger.info(f"Middleware: Acessando docs - Path: {request.path}")
        logger.info(f"Middleware: Usuário autenticado: {request.user.is_authenticated}")
        
        # Verifica se o usuário está autenticado - se não, redireciona para login do admin
        if not request.user.is_authenticated:
            logger.info("Middleware: Usuário não autenticado, redirecionando para admin")
            # Redireciona para login do admin Django
            return HttpResponseRedirect('/admin/login/?next=/api/v1/docs')
        
        logger.info(f"Middleware: Usuário: {request.user.username}")
        logger.info(f"Middleware: Superuser: {request.user.is_superuser}")
        
        # Verifica se o usuário é superusuário
        if not request.user.is_superuser:
            logger.warning("Middleware: Usuário não é superusuário")
            return HttpResponseForbidden("Acesso negado: apenas superusuários podem acessar a documentação")
        
        # Se a variável de ambiente estiver configurada, verifica o username específico
        allowed_username = os.getenv('SWAGGER_ALLOWED_USERNAME')
        logger.info(f"Middleware: SWAGGER_ALLOWED_USERNAME: {allowed_username}")
        
        if allowed_username and request.user.username != allowed_username:
            logger.warning(f"Middleware: Username não autorizado. Esperado: {allowed_username}, Atual: {request.user.username}")
            return HttpResponseForbidden("Acesso negado: username não autorizado")
        
        logger.info("Middleware: Acesso permitido aos docs")
        return self.get_response(request)
