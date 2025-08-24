# -*- coding: utf-8 -*-
"""
Modelos de Usuários - Arquivo de compatibilidade

Este arquivo mantém as importações dos modelos que foram movidos para apps específicos
para garantir compatibilidade com código existente.

Os modelos foram reorganizados da seguinte forma:
- Users, Organizacao, UserSession, MFAConfig -> usuarios_api
- Administrador -> administradores
- Cliente -> clientes  
- Gerador -> geradores
- Parceiro, ComissaoParceiro, DocumentoParceiro, HistoricoDocumentoParceiro -> parceiros
- UnidadeConsumidora -> unidades_consumidoras
"""

# Importações para compatibilidade
from usuarios_api.models import (
    Users, 
    Organizacao, 
    UserSession, 
    MFAConfig,
    upload_to_profile_photos,
    upload_to_organization_logos
)

from administradores.models import Administrador
from clientes.models import Cliente
from geradores.models import Gerador
from parceiros.models import (
    Parceiro, 
    ComissaoParceiro, 
    DocumentoParceiro, 
    HistoricoDocumentoParceiro
)
from unidades_consumidoras.models import UnidadeConsumidora

# Para manter compatibilidade com imports existentes
__all__ = [
    'Users',
    'Organizacao', 
    'Administrador',
    'Cliente',
    'Gerador',
    'Parceiro',
    'UnidadeConsumidora',
    'ComissaoParceiro',
    'DocumentoParceiro',
    'HistoricoDocumentoParceiro',
    'UserSession',
    'MFAConfig',
    'upload_to_profile_photos',
    'upload_to_organization_logos',
]