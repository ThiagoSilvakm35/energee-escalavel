"""
API endpoints para upload de imagens de perfil e logos de organização
"""

import logging
from typing import Dict, Any
from django.http import HttpRequest
from django.shortcuts import get_object_or_404
from ninja import Router, File, UploadedFile
from ninja.errors import HttpError

from .models import Users, Administrador, Cliente, Parceiro, Organizacao
from .schema import (
    JWTAuth, ProfilePhotoResponse, OrganizationLogoResponse, 
    ImageDeleteResponse
)
from .image_services import ImageUploadService
from .api import user_roles_required

logger = logging.getLogger(__name__)

# Router para endpoints de imagens
image_router = Router()

@image_router.post("/upload/foto-perfil/", response=ProfilePhotoResponse, auth=JWTAuth(), tags=["Upload de Imagens"])
@user_roles_required('AD', 'CL', 'GE', 'PA', 'CO')
def upload_foto_perfil(request: HttpRequest, image: UploadedFile = File(...)):
    """
    Upload de foto de perfil para qualquer tipo de usuário.
    
    Este endpoint permite que usuários de todos os tipos façam upload 
    de sua foto de perfil com otimização automática.
    
    Features:
    - Validação de tipo e tamanho de arquivo
    - Compressão automática da imagem 
    - Upload direto para S3
    - Redimensionamento para diferentes tamanhos
    - Exclusão automática da foto anterior
    
    Args:
        request: Request HTTP com autenticação JWT
        image: Arquivo de imagem (JPG, PNG, WebP - máx 5MB)
        
    Returns:
        ProfilePhotoResponse: URL da imagem e informações do upload
        
    Raises:
        HttpError: 400 para arquivo inválido, 500 para erros internos
    """
    try:
        # Inicializar serviço de upload
        upload_service = ImageUploadService()
        
        # Validar a imagem
        validation = upload_service.validate_image(image)
        if not validation['valid']:
            raise HttpError(400, validation['error'])
        
        # Obter usuário autenticado
        user = request.auth
        
        # Fazer upload da imagem otimizada
        upload_result = upload_service.upload_profile_photo(user, image)
        
        if not upload_result['success']:
            raise HttpError(400, upload_result['error'])
        
        # Atualizar o campo foto_perfil do usuário
        user.foto_perfil = upload_result['file_path']
        user.save(update_fields=['foto_perfil'])
        
        # Recarregar o usuário do banco para garantir consistência
        user.refresh_from_db()
        
        # Obter URL usando o método do model
        foto_url = user.get_foto_perfil_url()
        
        # Log da operação
        logger.info(f"Foto de perfil atualizada para usuário {user.id}: {foto_url}")
        
        return {
            "success": True,
            "message": "Foto de perfil atualizada com sucesso!",
            "foto_perfil_url": foto_url,
            "usuario_id": user.id,
            "usuario_nome": user.first_name or user.username
        }
        
    except HttpError:
        raise
    except Exception as e:
        logger.error(f"Erro no upload de foto de perfil para usuário {request.auth.id}: {str(e)}")
        raise HttpError(500, "Erro interno do servidor")

@image_router.post("/upload/logo-organizacao/", response=OrganizationLogoResponse, auth=JWTAuth(), tags=["Upload de Imagens"])
@user_roles_required('AD')
def upload_logo_organizacao(request: HttpRequest, image: UploadedFile = File(...)):
    """
    Upload de logo da organização - restrito a administradores.
    
    Este endpoint permite que apenas administradores façam upload do logo 
    da sua organização, que será exibido em toda a interface do sistema.
    
    Features:
    - Validação específica para logos (formatos e dimensões)
    - Compressão e otimização automática
    - Upload direto para S3 com CDN
    - Múltiplos tamanhos para diferentes contextos
    - Backup automático do logo anterior
    
    Args:
        request: Request HTTP com autenticação JWT de administrador
        image: Arquivo de imagem (PNG, JPG, SVG - máx 5MB)
        
    Returns:
        OrganizationLogoResponse: URLs do logo e informações do upload
        
    Raises:
        HttpError: 400 para arquivo inválido, 403 se não for admin, 500 para erros internos
    """
    try:
        # Inicializar serviço de upload
        upload_service = ImageUploadService()
        
        # Validar a imagem
        validation = upload_service.validate_image(image)
        if not validation['valid']:
            raise HttpError(400, validation['error'])
        
        # Obter administrador e organização
        administrador = get_object_or_404(Administrador, user_id=request.auth.id)
        organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
        
        # Fazer upload do logo otimizado
        upload_result = upload_service.upload_organization_logo(organizacao, image)
        
        if not upload_result['success']:
            raise HttpError(400, upload_result['error'])
        
        # Atualizar o campo logo da organização
        organizacao.logo = upload_result['file_path']
        organizacao.save(update_fields=['logo'])
        
        # Recarregar a organização do banco para garantir consistência
        organizacao.refresh_from_db()
        
        # Obter URL usando o método do model
        logo_url = organizacao.get_logo_url()
        
        # Log da operação
        logger.info(f"Logo da organização {organizacao.id} atualizado por admin {request.auth.id}: {logo_url}")
        
        return {
            "success": True,
            "message": "Logo da organização atualizado com sucesso!",
            "logo_url": logo_url,
            "organizacao_id": organizacao.id,
            "organizacao_nome": organizacao.nome
        }
        
    except HttpError:
        raise
    except Exception as e:
        logger.error(f"Erro no upload de logo da organização para admin {request.auth.id}: {str(e)}")
        raise HttpError(500, "Erro interno do servidor")

@image_router.delete("/upload/foto-perfil/", response=ImageDeleteResponse, auth=JWTAuth(), tags=["Upload de Imagens"])
@user_roles_required('AD', 'CL', 'GE', 'PA', 'CO')
def deletar_foto_perfil(request: HttpRequest):
    """
    Remove a foto de perfil do usuário autenticado.
    
    Este endpoint permite que usuários removam sua foto de perfil atual,
    deletando o arquivo do S3 e resetando o campo no banco de dados.
    
    Args:
        request: Request HTTP com autenticação JWT
        
    Returns:
        ImageDeleteResponse: Status da operação de exclusão
        
    Raises:
        HttpError: 404 se não houver foto, 500 para erros internos
    """
    try:
        # Obter usuário autenticado
        user = request.auth
        
        # Verificar se usuário tem foto de perfil
        if not user.foto_perfil:
            raise HttpError(404, "Usuário não possui foto de perfil")
        
        # Inicializar serviço de upload
        upload_service = ImageUploadService()
        
        # Deletar arquivo do S3
        delete_result = upload_service.delete_image(user.foto_perfil)
        
        # Resetar campo no banco mesmo se a exclusão do S3 falhar
        user.foto_perfil = None
        user.save(update_fields=['foto_perfil'])
        
        # Log da operação
        logger.info(f"Foto de perfil removida para usuário {user.id}")
        
        return {
            "success": True,
            "message": "Foto de perfil removida com sucesso!",
            "s3_deleted": delete_result
        }
        
    except HttpError:
        raise
    except Exception as e:
        logger.error(f"Erro ao deletar foto de perfil para usuário {request.auth.id}: {str(e)}")
        raise HttpError(500, "Erro interno do servidor")

@image_router.delete("/upload/logo-organizacao/", response=ImageDeleteResponse, auth=JWTAuth(), tags=["Upload de Imagens"])
@user_roles_required('AD')
def deletar_logo_organizacao(request: HttpRequest):
    """
    Remove o logo da organização - restrito a administradores.
    
    Este endpoint permite que administradores removam o logo da organização,
    deletando o arquivo do S3 e resetando o campo no banco de dados.
    
    Args:
        request: Request HTTP com autenticação JWT de administrador
        
    Returns:
        ImageDeleteResponse: Status da operação de exclusão
        
    Raises:
        HttpError: 404 se não houver logo, 403 se não for admin, 500 para erros internos
    """
    try:
        # Obter administrador e organização
        administrador = get_object_or_404(Administrador, user_id=request.auth.id)
        organizacao = get_object_or_404(Organizacao, id=administrador.organizacao_id)
        
        # Verificar se organização tem logo
        if not organizacao.logo:
            raise HttpError(404, "Organização não possui logo")
        
        # Inicializar serviço de upload
        upload_service = ImageUploadService()
        
        # Deletar arquivo do S3
        delete_result = upload_service.delete_image(organizacao.logo)
        
        # Resetar campo no banco mesmo se a exclusão do S3 falhar
        organizacao.logo = None
        organizacao.save(update_fields=['logo'])
        
        # Log da operação
        logger.info(f"Logo da organização {organizacao.id} removido por admin {request.auth.id}")
        
        return {
            "success": True,
            "message": "Logo da organização removido com sucesso!",
            "s3_deleted": delete_result
        }
        
    except HttpError:
        raise
    except Exception as e:
        logger.error(f"Erro ao deletar logo da organização para admin {request.auth.id}: {str(e)}")
        raise HttpError(500, "Erro interno do servidor")

@image_router.get("/upload/info/", auth=JWTAuth(), tags=["Upload de Imagens"])
@user_roles_required('AD', 'CL', 'GE', 'PA', 'CO')
def info_imagens_usuario(request: HttpRequest):
    """
    Retorna informações sobre as imagens do usuário e organização.
    
    Este endpoint fornece URLs das imagens atuais do usuário e da organização,
    permitindo que o frontend exiba as imagens corretamente.
    
    Args:
        request: Request HTTP com autenticação JWT
        
    Returns:
        Dict: URLs das imagens disponíveis e informações relacionadas
    """
    try:
        user = request.auth
        
        # Informações básicas do usuário
        info = {
            "usuario": {
                "id": user.id,
                "nome": user.first_name,
                "tipo": user.tipos,
                "foto_perfil_url": user.get_foto_perfil_url() if user.foto_perfil else None,
                "tem_foto_perfil": bool(user.foto_perfil)
            },
            "organizacao": None
        }
        
        # Adicionar informações da organização se usuário estiver vinculado
        try:
            if user.tipos == 'AD':
                administrador = Administrador.objects.get(user_id=user.id)
                organizacao = administrador.organizacao
            elif user.tipos == 'CL':
                cliente = Cliente.objects.get(user_id=user.id)
                organizacao = cliente.organizacao
            elif user.tipos == 'PA':
                parceiro = Parceiro.objects.get(user_id=user.id)
                organizacao = parceiro.organizacao
            else:
                organizacao = None
                
            if organizacao:
                info["organizacao"] = {
                    "id": organizacao.id,
                    "nome": organizacao.nome,
                    "logo_url": organizacao.get_logo_url() if organizacao.logo else None,
                    "tem_logo": bool(organizacao.logo)
                }
                
        except (Administrador.DoesNotExist, Cliente.DoesNotExist, Parceiro.DoesNotExist):
            pass
        
        return info
        
    except Exception as e:
        logger.error(f"Erro ao obter info de imagens para usuário {request.auth.id}: {str(e)}")
        raise HttpError(500, "Erro interno do servidor") 