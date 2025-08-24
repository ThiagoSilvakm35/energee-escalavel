"""
Serviço para upload de imagens de perfil e logos
"""

import os
import uuid
import logging
from io import BytesIO
from typing import Dict, Any
from PIL import Image, ImageOps
from django.core.files.uploadedfile import InMemoryUploadedFile
from django.core.files.storage import default_storage
from django.core.files.base import ContentFile

logger = logging.getLogger(__name__)

class ImageUploadService:
    """Serviço para upload otimizado de imagens"""
    
    ALLOWED_EXTENSIONS = ['jpg', 'jpeg', 'png', 'webp']
    MAX_FILE_SIZE = 5 * 1024 * 1024  # 5MB
    
    def __init__(self):
        self.storage = default_storage
        
    def _save_with_public_acl(self, file_path, file_obj, content_type='image/jpeg'):
        """
        Salva arquivo no S3 com ACL público para permitir acesso direto
        """
        try:
            import boto3
            from django.conf import settings
            
            # Configurar cliente S3
            s3_client = boto3.client(
                's3',
                aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
                aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
                region_name=settings.AWS_S3_REGION_NAME
            )
            
            # Reset do ponteiro do arquivo
            file_obj.seek(0)
            
            # Upload com ACL público
            s3_client.upload_fileobj(
                file_obj,
                settings.AWS_STORAGE_BUCKET_NAME,
                file_path,
                ExtraArgs={
                    'ACL': 'public-read',
                    'ContentType': content_type
                }
            )
            
            return file_path
            
        except Exception as e:
            logger.error(f"Erro no upload com ACL público: {str(e)}")
            # Fallback para método padrão
            return self.storage.save(file_path, file_obj)
    
    def validate_image(self, image_file: InMemoryUploadedFile) -> Dict[str, Any]:
        """Valida se a imagem atende aos critérios"""
        try:
            if image_file.size > self.MAX_FILE_SIZE:
                return {
                    'valid': False,
                    'error': f'Arquivo muito grande. Máximo: 5MB'
                }
            
            file_extension = image_file.name.split('.')[-1].lower()
            if file_extension not in self.ALLOWED_EXTENSIONS:
                return {
                    'valid': False,
                    'error': f'Formato não suportado. Use: jpg, png, webp'
                }
            
            try:
                image = Image.open(image_file)
                image.verify()
                image_file.seek(0)
                
                return {
                    'valid': True,
                    'file_extension': file_extension,
                    'original_size': image_file.size
                }
                
            except Exception:
                return {
                    'valid': False,
                    'error': 'Arquivo não é uma imagem válida'
                }
                
        except Exception as e:
            logger.error(f"Erro na validação: {str(e)}")
            return {
                'valid': False,
                'error': 'Erro interno na validação'
            }
    
    def optimize_image(self, image_file: InMemoryUploadedFile, max_size: tuple = (600, 600), preserve_format: bool = False) -> ContentFile:
        """Otimiza e redimensiona a imagem"""
        try:
            original_image = Image.open(image_file)
            
            # Detectar formato original
            original_format = original_image.format or 'JPEG'
            file_extension = image_file.name.split('.')[-1].lower()
            
            # Determinar formato de saída
            if preserve_format and file_extension in ['png', 'webp']:
                output_format = file_extension.upper()
                output_extension = file_extension
            else:
                output_format = 'JPEG'
                output_extension = 'jpg'
            
            # Converter para RGB se necessário (exceto para PNG com transparência)
            if output_format == 'JPEG' and original_image.mode in ('RGBA', 'LA', 'P'):
                background = Image.new('RGB', original_image.size, (255, 255, 255))
                if original_image.mode == 'P':
                    original_image = original_image.convert('RGBA')
                if original_image.mode == 'RGBA':
                    background.paste(original_image, mask=original_image.split()[-1])
                original_image = background
            elif output_format == 'PNG' and original_image.mode != 'RGBA':
                original_image = original_image.convert('RGBA')
            
            # Corrigir orientação
            original_image = ImageOps.exif_transpose(original_image)
            
            # Redimensionar
            original_image.thumbnail(max_size, Image.LANCZOS)
            
            # Salvar otimizado
            output = BytesIO()
            if output_format == 'JPEG':
                original_image.save(output, format='JPEG', quality=85, optimize=True)
            else:
                original_image.save(output, format=output_format, optimize=True)
            output.seek(0)
            
            return ContentFile(output.getvalue(), name=f"optimized.{output_extension}")
            
        except Exception as e:
            logger.error(f"Erro na otimização: {str(e)}")
            raise Exception(f"Erro ao processar imagem: {str(e)}")
    
    def upload_profile_photo(self, user, image_file: InMemoryUploadedFile) -> Dict[str, Any]:
        """Upload de foto de perfil"""
        try:
            validation_result = self.validate_image(image_file)
            if not validation_result['valid']:
                return {
                    'success': False,
                    'error': validation_result['error']
                }
            
            # Remover foto anterior
            if user.foto_perfil:
                user.delete_foto_perfil()
            
            # Otimizar imagem (preservar formato se for PNG)
            file_extension = image_file.name.split('.')[-1].lower()
            preserve_format = file_extension == 'png'
            optimized_image = self.optimize_image(image_file, (400, 400), preserve_format)
            
            # Gerar nome único
            file_extension = image_file.name.split('.')[-1].lower()
            preserve_format = file_extension == 'png'
            unique_filename = f"{uuid.uuid4().hex}.{file_extension if preserve_format else 'jpg'}"
            file_path = f"profile_photos/{user.tipos}/{user.id}/{unique_filename}"
            
            # Salvar no S3 com ACL público
            content_type = 'image/png' if preserve_format else 'image/jpeg'
            saved_path = self._save_with_public_acl(file_path, optimized_image, content_type)
            
            # Atualizar usuário
            user.foto_perfil = saved_path
            user.save(update_fields=['foto_perfil'])
            
            return {
                'success': True,
                'message': 'Foto de perfil atualizada com sucesso!',
                'file_url': user.get_foto_perfil_url(),
                'file_path': saved_path
            }
            
        except Exception as e:
            logger.error(f"Erro no upload da foto: {str(e)}")
            return {
                'success': False,
                'error': 'Erro interno no upload da imagem'
            }
    
    def upload_organization_logo(self, organization, image_file: InMemoryUploadedFile) -> Dict[str, Any]:
        """Upload de logo da organização"""
        try:
            validation_result = self.validate_image(image_file)
            if not validation_result['valid']:
                return {
                    'success': False,
                    'error': validation_result['error']
                }
            
            # Remover logo anterior
            if organization.logo:
                organization.delete_logo()
            
            # Otimizar imagem (preservar formato se for PNG)
            file_extension = image_file.name.split('.')[-1].lower()
            preserve_format = file_extension == 'png'
            optimized_image = self.optimize_image(image_file, (500, 500), preserve_format)
            
            # Gerar nome único
            file_extension = image_file.name.split('.')[-1].lower()
            preserve_format = file_extension == 'png'
            unique_filename = f"logo_{uuid.uuid4().hex}.{file_extension if preserve_format else 'jpg'}"
            file_path = f"organization_logos/{organization.id}/{unique_filename}"
            
            # Salvar no S3 com ACL público
            content_type = 'image/png' if preserve_format else 'image/jpeg'
            saved_path = self._save_with_public_acl(file_path, optimized_image, content_type)
            
            # Atualizar organização
            organization.logo = saved_path
            organization.save(update_fields=['logo'])
            
            return {
                'success': True,
                'message': 'Logo atualizado com sucesso!',
                'file_url': organization.get_logo_url(),
                'file_path': saved_path
            }
            
        except Exception as e:
            logger.error(f"Erro no upload do logo: {str(e)}")
            return {
                'success': False,
                'error': 'Erro interno no upload da imagem'
            } 