"""
Serviços para a área dos consumidores.
Centraliza a lógica de negócio para dashboard, consumo, faturas, pagamentos e perfil.
"""
import logging
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional
from decimal import Decimal

from django.db.models import Sum, Q, Count, Avg
from django.utils import timezone

from .models import UnidadeConsumidora, Users
from faturas.models import Fatura, EnergiaCompensada, Leitura, ConsumoFaturado
from distribuidoras.models import Distribuidora
from faturas.models import BandeiraTarifaria

logger = logging.getLogger(__name__)


class ConsumidorDashboardService:
    """Serviço para gerenciar o dashboard do consumidor."""
    
    def __init__(self, unidade_consumidora: UnidadeConsumidora):
        self.unidade = unidade_consumidora
    
    def obter_resumo_dashboard(self) -> Dict[str, Any]:
        """Obtém dados do resumo do dashboard com desconto aplicado."""
        # Obter faturas da unidade consumidora
        faturas = Fatura.objects.filter(
            unidade_consumidora=self.unidade,
            tipo_fatura=Fatura.TipoFatura.CONSUMO
        ).order_by('-referencia')
        
        percentual_desconto = Decimal(self.unidade.percentual_desconto or 0) / Decimal('100')
        
        # Gráfico comparativo mês a mês
        grafico_faturas = []
        economia_total = Decimal('0.0')
        
        for fatura in faturas:

            if not faturas.exists():
                return {}
            
            
            # Somar kWh a partir de ConsumoFaturado, excluindo PIS, ICMS e CONFINS
            valor_original = ConsumoFaturado.objects.filter(
                fatura=fatura
            ).exclude(
                tipo_consumo__icontains='pis'
            ).exclude(
                tipo_consumo__icontains='icms'
            ).exclude(
                tipo_consumo__icontains='cofins'
            ).aggregate(
                total=Sum('valor_total')
            )["total"] or 0

            valor_original = Decimal(valor_original or 0)
            valor_com_desconto = valor_original * (1 - percentual_desconto)
            desconto = valor_original - valor_com_desconto
            economia_total += desconto
            
            grafico_faturas.append({
                "referencia": fatura.referencia.strftime('%m/%Y'),
                "valor_original": float(valor_original),
                "valor_com_desconto": float(valor_com_desconto),
                "desconto": float(desconto)
            })
        
        # Fatura atual (mais recente)
        fatura_atual = grafico_faturas[0] if grafico_faturas else None
        
        return {
            "resumo": {
                "distribuidora": self.unidade.distribuidora.nome,
                "total_faturas": faturas.count(),
                "economia_total": float(economia_total)
            },
            "fatura_atual": fatura_atual,
            "grafico_faturas": grafico_faturas
        }
    
    def _calcular_economia_total(self) -> float:
        """Calcula a economia total gerada pela unidade."""
        if not self.unidade.usina:
            return 0.0
        
        energia_compensada = EnergiaCompensada.objects.filter(
            fatura__unidade_consumidora=self.unidade
        ).aggregate(total=Sum('valor_total'))['total'] or 0
        
        return float(energia_compensada)
    
    def _gerar_alertas(self, faturas_pendentes: int, consumo_medio: float) -> List[Dict[str, Any]]:
        """Gera alertas para o dashboard."""
        alertas = []
        
        if faturas_pendentes > 0:
            alertas.append({
                "tipo": "warning",
                "titulo": "Faturas Pendentes",
                "mensagem": f"Você tem {faturas_pendentes} fatura(s) pendente(s) de pagamento.",
                "acao": "Ver Faturas"
            })
        
        if consumo_medio > 500:  # Alerta para consumo alto
            alertas.append({
                "tipo": "info",
                "titulo": "Consumo Elevado",
                "mensagem": "Seu consumo está acima da média. Considere medidas de economia.",
                "acao": "Ver Consumo"
            })
        
        # Verificar se há economia disponível
        if self.unidade.usina:
            economia_mes_atual = self._calcular_economia_mes_atual()
            if economia_mes_atual > 0:
                alertas.append({
                    "tipo": "success",
                    "titulo": "Economia Solar",
                    "mensagem": f"Você economizou R$ {economia_mes_atual:.2f} este mês com energia solar!",
                    "acao": "Ver Detalhes"
                })
        
        return alertas
    
    def _calcular_economia_mes_atual(self) -> float:
        """Calcula a economia do mês atual."""
        hoje = timezone.now().date()
        mes_atual = hoje.replace(day=1)
        
        energia_compensada = EnergiaCompensada.objects.filter(
            fatura__unidade_consumidora=self.unidade,
            fatura__referencia=mes_atual
        ).aggregate(total=Sum('valor_total'))['total'] or 0
        
        return float(energia_compensada)


class ConsumidorConsumoService:
    """Serviço para gerenciar dados de consumo do consumidor."""
    
    def __init__(self, unidade_consumidora: UnidadeConsumidora):
        self.unidade = unidade_consumidora
    
    def obter_dados_consumo(
        self, 
        data_inicio: Optional[str] = None,
        data_fim: Optional[str] = None,
        tipo_grafico: str = "mensal"
    ) -> Dict[str, Any]:
        """Obtém dados detalhados de consumo."""
        
        # Filtros de data
        filtros = {'unidade_consumidora': self.unidade, 'tipo_fatura': Fatura.TipoFatura.CONSUMO}
        
        if data_inicio:
            filtros['referencia__gte'] = datetime.strptime(data_inicio, '%Y-%m-%d').date()
        if data_fim:
            filtros['referencia__lte'] = datetime.strptime(data_fim, '%Y-%m-%d').date()
        
        faturas = Fatura.objects.filter(**filtros).order_by('-referencia')
        
        # Dados principais
        consumo_atual = self._obter_consumo_atual(faturas)
        historico_consumo = self._obter_historico_consumo(faturas)
        comparativo_mensal = self._calcular_comparativo_mensal(historico_consumo)
        economia_mensal = self._calcular_economia_mensal(faturas)
        consumo_injecao = self._calcular_consumo_injecao(faturas)
        graficos = self._gerar_dados_graficos(historico_consumo, economia_mensal, comparativo_mensal, consumo_injecao)
        
        resultado = {
            "consumo_atual": consumo_atual,
            "historico_consumo": historico_consumo,
            "comparativo_mensal": comparativo_mensal,
            "meta_consumo": sum(item['consumo_kwh'] for item in historico_consumo) / len(historico_consumo) if historico_consumo else 0,
            "economia_mensal": economia_mensal,
            "graficos": graficos
        }
        
        return resultado
    
    def _obter_consumo_atual(self, faturas) -> Dict[str, Any]:
        """Obtém dados do consumo atual (última fatura)."""
        if not faturas.exists():
            return {}
        
        ultima_fatura = faturas.first()
        
        # Somar kWh a partir de ConsumoFaturado, excluindo PIS, ICMS e CONFINS
        consumo_total = ConsumoFaturado.objects.filter(
            fatura=ultima_fatura
        ).exclude(
            tipo_consumo__icontains='pis'
        ).exclude(
            tipo_consumo__icontains='icms'
        ).exclude(
            tipo_consumo__icontains='cofins'
        ).aggregate(
            total=Sum('quantidade_kwh')
        )["total"] or 0

        
        return {
            "referencia": ultima_fatura.referencia.strftime('%m/%Y'),
            "consumo_kwh": float(consumo_total)
        }
    
    def _obter_historico_consumo(self, faturas) -> List[Dict[str, Any]]:
        """Obtém histórico de consumo dos últimos 12 meses."""
        historico = []
        
        for fatura in faturas[:12]:  # Últimos 12 meses
            # Somar kWh a partir de ConsumoFaturado, excluindo PIS, ICMS e CONFINS
            consumo_total = ConsumoFaturado.objects.filter(
                fatura=fatura
            ).exclude(
                tipo_consumo__icontains='pis'
            ).exclude(
                tipo_consumo__icontains='icms'
            ).exclude(
                tipo_consumo__icontains='cofins'
            ).aggregate(
                total=Sum('quantidade_kwh')
            )["total"] or 0

            
            
            historico.append({
                "referencia": fatura.referencia.strftime('%m/%Y'),
                "consumo_kwh": float(consumo_total),
                "valor": float(fatura.valor_total)
            })
        
        return historico
    
    def _calcular_comparativo_mensal(self, historico: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Calcula comparativo mensal de consumo."""
        if len(historico) < 2:
            return []
        
        comparativo = []
        for i in range(1, len(historico)):
            atual = historico[i-1]
            anterior = historico[i]
            
            if anterior['consumo_kwh'] > 0:
                variacao = ((atual['consumo_kwh'] - anterior['consumo_kwh']) / anterior['consumo_kwh']) * 100
            else:
                variacao = 0
                
            comparativo.append({
                "mes": atual['referencia'],
                "consumo_atual": atual['consumo_kwh'],
                "consumo_anterior": anterior['consumo_kwh'],
                "variacao_percentual": round(variacao, 2)
            })
        
        return comparativo
    
    def _calcular_economia_mensal(self, faturas) -> List[Dict[str, Any]]:
        """Calcula economia mensal (resumo de compensação) da unidade logada, independente de usina."""
        economia = []
        from faturas.models import EnergiaCompensada
        
        logger.info(f"ConsumidorConsumoService: Calculando economia mensal para {faturas.count()} faturas")
        
        for fatura in faturas[:12]:
            logger.info(f"ConsumidorConsumoService: Processando fatura {fatura.id} - referência {fatura.referencia}")
            
            try:
                resumo = EnergiaCompensada.get_resumo_compensacao_uc(
                    unidade_consumidora_id=self.unidade.user_id,
                    distribuidora_id=self.unidade.distribuidora_id,
                    referencia=fatura.referencia.strftime('%Y-%m-%d')
                )
                logger.info(f"ConsumidorConsumoService: Resumo para fatura {fatura.id}: {resumo}")
                
                economia.append({
                    "referencia": fatura.referencia.strftime('%m/%Y'),
                    "kwh": resumo['kwh_compensado'],
                    "valor": resumo['valor_compensado']
                })
            except Exception as e:
                logger.error(f"ConsumidorConsumoService: Erro ao calcular economia para fatura {fatura.id}: {str(e)}")
                economia.append({
                    "referencia": fatura.referencia.strftime('%m/%Y'),
                    "kwh": 0.0,
                    "valor": 0.0
                })
        
        logger.info(f"ConsumidorConsumoService: Economia mensal calculada - {len(economia)} registros")
        return economia
    
    def _calcular_consumo_injecao(self, faturas) -> List[Dict[str, Any]]:
        """Calcula dados de consumo x injeção para o histórico."""
        consumo_injecao = []
        from faturas.models import RelatorioAzul
        
        for fatura in faturas:
            # Consumo: soma de todos os itens da tabela ConsumoFaturado
      
            consumo_total = ConsumoFaturado.objects.filter(
                fatura=fatura
            ).exclude(
                tipo_consumo__icontains='pis'
            ).exclude(
                tipo_consumo__icontains='icms'
            ).exclude(
                tipo_consumo__icontains='cofins'
            ).aggregate(
                total=Sum('quantidade_kwh')
            )["total"] or 0
            
            # Injeção: soma dos itens da tabela EnergiaCompensada + BandeiraTarifaria
            injeção_energia = EnergiaCompensada.objects.filter(fatura=fatura).aggregate(
                total=Sum('quantidade_kwh')
            )["total"] or 0
            
            injeção_bandeira = BandeiraTarifaria.objects.filter(fatura=fatura).aggregate(
                total=Sum('quantidade_kwh')
            )["total"] or 0
            
            injeção_total = injeção_energia + injeção_bandeira
            
            # Acumulado: buscar saldo_final da model RelatorioAzul
            saldo_acumulado = RelatorioAzul.objects.filter(
                uc=self.unidade.user.username,
                referencia=fatura.referencia,
                cliente_id=self.unidade.cliente.user.id,
                distribuidora_id=self.unidade.distribuidora_id
            ).aggregate(
                saldo_final=Sum('saldo_final')
            )['saldo_final'] or 0
            
            consumo_injecao.append({
                "referencia": fatura.referencia.strftime('%m/%Y'),
                "consumo": float(consumo_total),
                "injecao": float(injeção_total),
                "acumulado": float(saldo_acumulado)
            })
        
        return consumo_injecao
    
    def _gerar_dados_graficos(
        self, 
        historico: List[Dict[str, Any]], 
        economia: List[Dict[str, Any]], 
        comparativo: List[Dict[str, Any]],
        consumo_injecao: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Gera dados para gráficos."""
        return {
            "consumo_mensal": [
                {"mes": item['referencia'], "consumo": item['consumo_kwh']} 
                for item in historico
            ],
            "economia_mensal": economia,
            "comparativo_anual": comparativo,
            "consumo_injecao": consumo_injecao
        }


class ConsumidorFaturaService:
    """Serviço para gerenciar faturas do consumidor."""
    
    def __init__(self, unidade_consumidora: UnidadeConsumidora):
        self.unidade = unidade_consumidora
    
    def obter_faturas(
        self,
        page: int = 1,
        page_size: int = 10,
        data_inicio: Optional[str] = None,
        data_fim: Optional[str] = None,
        status: Optional[str] = None
    ) -> Dict[str, Any]:
        """Obtém faturas com filtros e paginação."""
        
        # Aplicar filtros
        filtros = {'unidade_consumidora': self.unidade, 'tipo_fatura': Fatura.TipoFatura.CONSUMO}
        
        if data_inicio:
            filtros['referencia__gte'] = datetime.strptime(data_inicio, '%Y-%m-%d').date()
        if data_fim:
            filtros['referencia__lte'] = datetime.strptime(data_fim, '%Y-%m-%d').date()
        
        faturas_queryset = Fatura.objects.filter(**filtros).order_by('-referencia')
        
        # Aplicar filtro de status
        if status:
            hoje = timezone.now().date()
            if status == 'pendente':
                faturas_queryset = faturas_queryset.filter(vencimento__gte=hoje)
            elif status == 'vencido':
                faturas_queryset = faturas_queryset.filter(vencimento__lt=hoje)
        
        # Aplicar paginação
        from django.core.paginator import Paginator
        paginator = Paginator(faturas_queryset, page_size)
        faturas_page = paginator.get_page(page)
        
        # Preparar dados das faturas
        faturas_list = self._preparar_lista_faturas(faturas_page)
        
        # Calcular estatísticas
        estatisticas = self._calcular_estatisticas_faturas()
        
        # Próxima fatura estimada
        proxima_fatura = self._estimar_proxima_fatura(faturas_queryset)
        
        return {
            "faturas": faturas_list,
            "total_faturas": estatisticas['total_faturas'],
            "valor_total": estatisticas['valor_total'],
            "faturas_pendentes": estatisticas['faturas_pendentes'],
            "valor_pendente": estatisticas['valor_pendente'],
            "proxima_fatura": proxima_fatura
        }
    
    def _preparar_lista_faturas(self, faturas_page) -> List[Dict[str, Any]]:
        """Prepara lista de faturas com dados formatados."""
        faturas_list = []
        hoje = timezone.now().date()
        
        for fatura in faturas_page:
            # Obter dados da leitura
            leitura = fatura.leituras.first()
            consumo_kwh = 0
            if leitura:
                consumo_kwh = float(leitura.consumo_fora_ponta_kwh + leitura.consumo_ponta_kwh)
            
            # Determinar status
            if fatura.vencimento:
                status_fatura = "vencido" if fatura.vencimento < hoje else "pendente"
            else:
                status_fatura = "pendente"
            
            faturas_list.append({
                "id": fatura.id,
                "referencia": fatura.referencia.strftime('%m/%Y'),
                "numero_nota": fatura.numero_nota,
                "vencimento": fatura.vencimento.strftime('%d/%m/%Y') if fatura.vencimento else None,
                "valor_total": float(fatura.valor_total),
                "consumo_kwh": consumo_kwh,
                "dias_faturados": fatura.dias_faturados or 30,
                "status": status_fatura,
                "data_leitura_anterior": fatura.data_leitura_anterior.strftime('%d/%m/%Y') if fatura.data_leitura_anterior else None,
                "data_leitura_atual": fatura.data_leitura_atual.strftime('%d/%m/%Y') if fatura.data_leitura_atual else None
            })
        
        return faturas_list
    
    def _calcular_estatisticas_faturas(self) -> Dict[str, Any]:
        """Calcula estatísticas das faturas."""
        todas_faturas = Fatura.objects.filter(
            unidade_consumidora=self.unidade, 
            tipo_fatura=Fatura.TipoFatura.CONSUMO
        )
        
        total_faturas = todas_faturas.count()
        valor_total = float(todas_faturas.aggregate(total=Sum('valor_total'))['total'] or 0)
        
        hoje = timezone.now().date()
        faturas_vencidas = todas_faturas.filter(vencimento__lt=hoje)
        faturas_pendentes = faturas_vencidas.count()
        valor_pendente = float(faturas_vencidas.aggregate(total=Sum('valor_total'))['total'] or 0)
        
        return {
            'total_faturas': total_faturas,
            'valor_total': valor_total,
            'faturas_pendentes': faturas_pendentes,
            'valor_pendente': valor_pendente
        }
    
    def _estimar_proxima_fatura(self, faturas_queryset) -> Optional[Dict[str, Any]]:
        """Estima dados da próxima fatura."""
        if not faturas_queryset.exists():
            return None
        
        ultima_fatura = faturas_queryset.first()
        if not ultima_fatura.vencimento:
            return None
        
        return {
            "vencimento_estimado": (ultima_fatura.vencimento + timedelta(days=30)).strftime('%d/%m/%Y'),
            "valor_estimado": float(ultima_fatura.valor_total)
        }


class ConsumidorPerfilService:
    """Serviço para gerenciar perfil do consumidor."""
    
    def __init__(self, unidade_consumidora: UnidadeConsumidora):
        self.unidade = unidade_consumidora
    
    def obter_dados_perfil(self) -> Dict[str, Any]:
        """Obtém dados completos do perfil."""
        
        # Dados pessoais
        dados_pessoais = {
            "nome": f"{self.unidade.user.first_name} {self.unidade.user.last_name}".strip(),
            "nome_completo": f"{self.unidade.user.first_name} {self.unidade.user.last_name}".strip(),
            "email": self.unidade.user.email,
            "telefone": self.unidade.user.telefone,
            "endereco": self.unidade.user.endereco,
            "cpf": self.unidade.cpf,
            "cnpj": self.unidade.cnpj,
            "data_cadastro": self.unidade.user.date_joined.strftime('%d/%m/%Y'),
            "ultimo_login": self.unidade.user.last_login.strftime('%d/%m/%Y %H:%M') if self.unidade.user.last_login else None
        }
        
        # Dados da unidade consumidora
        dados_unidade = {
            "codigo_uc": self.unidade.user.username,
            "uc": self.unidade.user.username,
            "consumo_medio": float(self.unidade.consumo_medio or 0),
            "concorrente": self.unidade.concorrente,
            "status": self.unidade.user.is_active,
            "classe_consumo": "Residencial",  # Valor padrão
            "subgrupo": "B1",  # Valor padrão
            "modalidade_tarifaria": "Convencional",  # Valor padrão
            "endereco_instalacao": self.unidade.user.endereco,
            "pix": self.unidade.pix,
            "conta_bancaria": self.unidade.conta_bancaria
        }
        
        # Dados da distribuidora
        dados_distribuidora = {
            "nome": self.unidade.distribuidora.nome,
            "id": self.unidade.distribuidora.id
        }
        
        # Dados da usina (se houver)
        dados_usina = None
        if self.unidade.usina:
            dados_usina = {
                "tem_usina": True,
                "nome": self.unidade.usina.nome,
                "potencia": float(self.unidade.usina.potencia or 0),
                "status": self.unidade.usina.status,
                "tipo_sistema": "Grid-tie",  # Valor padrão
                "data_instalacao": self.unidade.usina.data_contrato.strftime('%d/%m/%Y'),
                "economia_mensal_media": 0.0  # Valor padrão
            }
        else:
            dados_usina = {
                "tem_usina": False
            }
        
        # Dados financeiros
        dados_financeiros = {
            "pix": self.unidade.pix,
            "conta_bancaria": self.unidade.conta_bancaria
        }
        
        # Configurações
        configuracoes = {
            "notificacoes_email": True,
            "notificacoes_sms": False,
            "debito_automatico": True,
            "receber_promocoes": True
        }
        
        return {
            "dados_pessoais": dados_pessoais,
            "dados_unidade": dados_unidade,
            "dados_distribuidora": dados_distribuidora,
            "dados_usina": dados_usina,
            "dados_financeiros": dados_financeiros,
            "configuracoes": configuracoes
        } 