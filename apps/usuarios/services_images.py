"""
Serviços para upload e processamento otimizado de imagens
"""

import os
import uuid
import logging
from io import BytesIO
from typing import Dict, Any, Tuple, Optional
from PIL import Image, ImageOps
from django.core.files.uploadedfile import InMemoryUploadedFile
from django.core.files.storage import default_storage
from django.core.files.base import ContentFile
from django.conf import settings

logger = logging.getLogger(__name__)

class ImageUploadService:
    """
    Serviço para upload otimizado de imagens com foco na performance
    """
    
    # Configurações de otimização
    ALLOWED_EXTENSIONS = ['jpg', 'jpeg', 'png', 'webp']
    MAX_FILE_SIZE = 5 * 1024 * 1024  # 5MB
    
    # Tamanhos para diferentes tipos de imagem
    PROFILE_PHOTO_SIZES = {
        'thumbnail': (150, 150),
        'medium': (300, 300),
        'large': (600, 600)
    }
    
    ORGANIZATION_LOGO_SIZES = {
        'small': (100, 100),
        'medium': (250, 250), 
        'large': (500, 500)
    }
    
    def __init__(self):
        self.storage = default_storage
    
    def validate_image(self, image_file: InMemoryUploadedFile) -> Dict[str, Any]:
        """
        Valida se a imagem atende aos critérios de upload
        
        Args:
            image_file: Arquivo de imagem
            
        Returns:
            Dict com resultado da validação
        """
        try:
            # Verificar tamanho do arquivo
            if image_file.size > self.MAX_FILE_SIZE:
                return {
                    'valid': False,
                    'error': f'Arquivo muito grande. Máximo permitido: {self.MAX_FILE_SIZE / 1024 / 1024:.1f}MB'
                }
            
            # Verificar extensão
            file_extension = image_file.name.split('.')[-1].lower()
            if file_extension not in self.ALLOWED_EXTENSIONS:
                return {
                    'valid': False,
                    'error': f'Formato não suportado. Formatos aceitos: {", ".join(self.ALLOWED_EXTENSIONS)}'
                }
            
            # Tentar abrir a imagem para verificar se é válida
            try:
                image = Image.open(image_file)
                image.verify()
                
                # Resetar o ponteiro do arquivo
                image_file.seek(0)
                
                return {
                    'valid': True,
                    'file_extension': file_extension,
                    'original_size': image_file.size
                }
                
            except Exception as e:
                return {
                    'valid': False,
                    'error': 'Arquivo não é uma imagem válida'
                }
                
        except Exception as e:
            logger.error(f"Erro na validação da imagem: {str(e)}")
            return {
                'valid': False,
                'error': 'Erro interno na validação da imagem'
            }
    
    def optimize_image(self, image_file: InMemoryUploadedFile, target_sizes: Dict[str, Tuple[int, int]], 
                      quality: int = 85) -> Dict[str, ContentFile]:
        """
        Otimiza a imagem criando múltiplas versões em diferentes tamanhos
        
        Args:
            image_file: Arquivo de imagem original
            target_sizes: Dicionário com nomes e tamanhos desejados
            quality: Qualidade de compressão (1-100)
            
        Returns:
            Dicionário com as imagens otimizadas
        """
        try:
            # Abrir a imagem original
            original_image = Image.open(image_file)
            
            # Converter para RGB se necessário (para JPEG)
            if original_image.mode in ('RGBA', 'LA', 'P'):
                background = Image.new('RGB', original_image.size, (255, 255, 255))
                if original_image.mode == 'P':
                    original_image = original_image.convert('RGBA')
                background.paste(original_image, mask=original_image.split()[-1] if original_image.mode == 'RGBA' else None)
                original_image = background
            
            # Corrigir orientação baseada nos dados EXIF
            original_image = ImageOps.exif_transpose(original_image)
            
            optimized_images = {}
            
            for size_name, (width, height) in target_sizes.items():
                # Criar cópia da imagem
                resized_image = original_image.copy()
                
                # Redimensionar mantendo proporção
                resized_image.thumbnail((width, height), Image.LANCZOS)
                
                # Salvar em BytesIO
                output = BytesIO()
                
                # Determinar formato de saída (WebP para melhor compressão)
                if size_name == 'large':
                    # Manter formato original para versão grande
                    format_name = 'JPEG'
                    file_extension = 'jpg'
                else:
                    # Usar WebP para versões menores (melhor compressão)
                    format_name = 'WebP'
                    file_extension = 'webp'
                
                # Salvar com qualidade otimizada
                save_kwargs = {'format': format_name, 'quality': quality, 'optimize': True}
                if format_name == 'WebP':
                    save_kwargs['method'] = 6  # Melhor compressão para WebP
                
                resized_image.save(output, **save_kwargs)
                output.seek(0)
                
                # Criar ContentFile
                optimized_images[size_name] = ContentFile(
                    output.getvalue(), 
                    name=f"{size_name}.{file_extension}"
                )
            
            return optimized_images
            
        except Exception as e:
            logger.error(f"Erro na otimização da imagem: {str(e)}")
            raise Exception(f"Erro ao processar imagem: {str(e)}")
    
    def upload_profile_photo(self, user, image_file: InMemoryUploadedFile) -> Dict[str, Any]:
        """
        Upload otimizado de foto de perfil
        
        Args:
            user: Instância do usuário
            image_file: Arquivo de imagem
            
        Returns:
            Resultado do upload
        """
        try:
            # Validar imagem
            validation_result = self.validate_image(image_file)
            if not validation_result['valid']:
                return {
                    'success': False,
                    'error': validation_result['error']
                }
            
            # Remover foto anterior se existir
            if user.foto_perfil:
                user.delete_foto_perfil()
            
            # Otimizar imagem
            optimized_images = self.optimize_image(image_file, self.PROFILE_PHOTO_SIZES)
            
            # Upload da versão principal (medium) para o campo do modelo
            main_image = optimized_images['medium']
            
            # Gerar nome único
            file_extension = 'webp'
            unique_filename = f"{uuid.uuid4().hex}.{file_extension}"
            file_path = f"profile_photos/{user.tipos}/{user.id}/{unique_filename}"
            
            # Salvar no S3
            saved_path = self.storage.save(file_path, main_image)
            
            # Atualizar usuário
            user.foto_perfil = saved_path
            user.save(update_fields=['foto_perfil'])
            
            # Upload das outras versões para cache/CDN
            uploaded_versions = {'main': saved_path}
            for size_name, optimized_image in optimized_images.items():
                if size_name != 'medium':  # Já foi salvo como main
                    version_path = f"profile_photos/{user.tipos}/{user.id}/{size_name}_{unique_filename}"
                    version_saved_path = self.storage.save(version_path, optimized_image)
                    uploaded_versions[size_name] = version_saved_path
            
            return {
                'success': True,
                'message': 'Foto de perfil atualizada com sucesso!',
                'file_url': user.get_foto_perfil_url(),
                'file_path': saved_path,
                'versions': uploaded_versions,
                'file_size': validation_result['original_size']
            }
            
        except Exception as e:
            logger.error(f"Erro no upload da foto de perfil para usuário {user.id}: {str(e)}")
            return {
                'success': False,
                'error': 'Erro interno no upload da imagem. Tente novamente.'
            }
    
    def upload_organization_logo(self, organization, image_file: InMemoryUploadedFile) -> Dict[str, Any]:
        """
        Upload otimizado de logo da organização
        
        Args:
            organization: Instância da organização
            image_file: Arquivo de imagem
            
        Returns:
            Resultado do upload
        """
        try:
            # Validar imagem
            validation_result = self.validate_image(image_file)
            if not validation_result['valid']:
                return {
                    'success': False,
                    'error': validation_result['error']
                }
            
            # Remover logo anterior se existir
            if organization.logo:
                organization.delete_logo()
            
            # Otimizar imagem
            optimized_images = self.optimize_image(image_file, self.ORGANIZATION_LOGO_SIZES, quality=90)
            
            # Upload da versão principal (medium) para o campo do modelo
            main_image = optimized_images['medium']
            
            # Gerar nome único
            file_extension = 'webp'
            unique_filename = f"logo_{uuid.uuid4().hex}.{file_extension}"
            file_path = f"organization_logos/{organization.id}/{unique_filename}"
            
            # Salvar no S3
            saved_path = self.storage.save(file_path, main_image)
            
            # Atualizar organização
            organization.logo = saved_path
            organization.save(update_fields=['logo'])
            
            # Upload das outras versões para cache/CDN
            uploaded_versions = {'main': saved_path}
            for size_name, optimized_image in optimized_images.items():
                if size_name != 'medium':  # Já foi salvo como main
                    version_path = f"organization_logos/{organization.id}/{size_name}_{unique_filename}"
                    version_saved_path = self.storage.save(version_path, optimized_image)
                    uploaded_versions[size_name] = version_saved_path
            
            return {
                'success': True,
                'message': 'Logo da organização atualizado com sucesso!',
                'file_url': organization.get_logo_url(),
                'file_path': saved_path,
                'versions': uploaded_versions,
                'file_size': validation_result['original_size']
            }
            
        except Exception as e:
            logger.error(f"Erro no upload do logo para organização {organization.id}: {str(e)}")
            return {
                'success': False,
                'error': 'Erro interno no upload da imagem. Tente novamente.'
            }
    
    def get_cached_image_url(self, base_path: str, size: str = 'medium') -> Optional[str]:
        """
        Retorna URL da versão em cache de uma imagem
        
        Args:
            base_path: Caminho base da imagem
            size: Tamanho desejado
            
        Returns:
            URL da imagem ou None se não encontrada
        """
        try:
            if not base_path:
                return None
                
            # Extrair informações do caminho
            path_parts = base_path.split('/')
            filename = path_parts[-1]
            directory = '/'.join(path_parts[:-1])
            
            # Construir caminho da versão
            if size != 'medium':
                name_parts = filename.split('.')
                cached_filename = f"{size}_{name_parts[0]}.{name_parts[1]}"
                cached_path = f"{directory}/{cached_filename}"
            else:
                cached_path = base_path
            
            # Verificar se existe
            if self.storage.exists(cached_path):
                return self.storage.url(cached_path)
            
            return None
            
        except Exception as e:
            logger.error(f"Erro ao buscar URL da imagem em cache: {str(e)}")
            return None 