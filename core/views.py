from django.shortcuts import render
from django.http import JsonResponse
from django.contrib.auth.decorators import login_required, user_passes_test
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator
from django.views.generic import View
from django.db.models import Count, Sum, Avg, Q
from django.utils import timezone
from datetime import datetime, timedelta
import json

# Imports existentes
from django.http import HttpResponse
from django.urls import reverse

# Novos imports para o dashboard
from usuarios.models import Users, Cliente, Parceiro, UnidadeConsumidora
from faturas.models import Fatura, ConsumoFaturado
from distribuidoras.models import Distribuidora
from relatorios.models import RelatorioMensal


def index(request):
    return render(request, 'index.html')


def websocket_exemplo(request):
    return render(request, 'websocket_exemplo.html')


def redefinir_senha(request, uid, token):
    context = {
        'uid': uid,
        'token': token,
    }
    return render(request, 'redefinir_senha.html', context)


def is_admin_user(user):
    """Verificar se o usuário é admin"""
    return user.is_staff or user.is_superuser


@login_required
@user_passes_test(is_admin_user)
def dashboard_metrics_api(request):
    """API para métricas do dashboard em tempo real"""
    
    # Calcular métricas principais
    total_users = Users.objects.count()
    total_clientes = Cliente.objects.count()
    total_parceiros = Parceiro.objects.count()
    total_ucs = UnidadeConsumidora.objects.count()
    
    # Estatísticas de faturas
    total_faturas = Fatura.objects.count()
    faturas_este_mes = Fatura.objects.filter(
        vencimento__month=timezone.now().month,
        vencimento__year=timezone.now().year
    ).count()
    
    # Energia total processada
    total_energia = ConsumoFaturado.objects.aggregate(
        total=Sum('quantidade_kwh')
    )['total'] or 0
    
    # Receita total
    total_receita = Fatura.objects.aggregate(
        total=Sum('valor_total')
    )['total'] or 0
    
    receita_este_mes = Fatura.objects.filter(
        vencimento__month=timezone.now().month,
        vencimento__year=timezone.now().year
    ).aggregate(total=Sum('valor_total'))['total'] or 0
    
    # Usuários ativos
    usuarios_ativos = Users.objects.filter(is_active=True).count()
    usuarios_inativos = Users.objects.filter(is_active=False).count()
    
    # Distribuidoras ativas
    distribuidoras_ativas = Distribuidora.objects.count()
    
    # Calcular crescimento mensal
    mes_anterior = timezone.now() - timedelta(days=30)
    
    faturas_mes_anterior = Fatura.objects.filter(
        vencimento__gte=mes_anterior,
        vencimento__lt=timezone.now() - timedelta(days=timezone.now().day)
    ).count()
    
    crescimento_faturas = 0
    if faturas_mes_anterior > 0:
        crescimento_faturas = ((faturas_este_mes - faturas_mes_anterior) / faturas_mes_anterior) * 100
    
    data = {
        'total_users': total_users,
        'total_clientes': total_clientes,
        'total_parceiros': total_parceiros,
        'total_ucs': total_ucs,
        'total_faturas': total_faturas,
        'faturas_este_mes': faturas_este_mes,
        'total_energia': round(total_energia, 2),
        'total_receita': round(total_receita, 2),
        'receita_este_mes': round(receita_este_mes, 2),
        'usuarios_ativos': usuarios_ativos,
        'usuarios_inativos': usuarios_inativos,
        'distribuidoras_ativas': distribuidoras_ativas,
        'crescimento_faturas': round(crescimento_faturas, 1),
        'timestamp': timezone.now().isoformat()
    }
    
    return JsonResponse(data)


@login_required
@user_passes_test(is_admin_user)
def dashboard_charts_api(request):
    """API para dados dos gráficos do dashboard"""
    
    chart_type = request.GET.get('type', 'energy')
    
    if chart_type == 'energy':
        # Dados de energia por mês (últimos 12 meses)
        data = get_energy_chart_data()
    elif chart_type == 'revenue':
        # Dados de receita por mês
        data = get_revenue_chart_data()
    elif chart_type == 'users':
        # Distribuição de usuários por tipo
        data = get_users_chart_data()
    elif chart_type == 'distributors':
        # Distribuição por distribuidoras
        data = get_distributors_chart_data()
    else:
        data = {'error': 'Tipo de gráfico inválido'}
    
    return JsonResponse(data)


def get_energy_chart_data():
    """Dados para gráfico de consumo de energia"""
    from django.db.models import TruncMonth
    
    # Últimos 12 meses
    end_date = timezone.now()
    start_date = end_date - timedelta(days=365)
    
    data = ConsumoFaturado.objects.filter(
        fatura__referencia__gte=start_date,
        fatura__referencia__lte=end_date
    ).annotate(
        month=TruncMonth('fatura__referencia')
    ).values('month').annotate(
        total_kwh=Sum('quantidade_kwh'),
        count=Count('id')
    ).order_by('month')
    
    labels = []
    values = []
    counts = []
    
    for item in data:
        if item['month']:
            labels.append(item['month'].strftime('%b/%Y'))
            values.append(float(item['total_kwh'] or 0))
            counts.append(item['count'])
    
    return {
        'labels': labels,
        'values': values,
        'counts': counts,
        'title': 'Consumo de Energia (kWh)'
    }


def get_revenue_chart_data():
    """Dados para gráfico de receita"""
    from django.db.models import TruncMonth
    
    end_date = timezone.now()
    start_date = end_date - timedelta(days=365)
    
    data = Fatura.objects.filter(
        vencimento__gte=start_date,
        vencimento__lte=end_date
    ).annotate(
        month=TruncMonth('vencimento')
    ).values('month').annotate(
        total_revenue=Sum('valor_total'),
        count=Count('id')
    ).order_by('month')
    
    labels = []
    values = []
    counts = []
    
    for item in data:
        if item['month']:
            labels.append(item['month'].strftime('%b/%Y'))
            values.append(float(item['total_revenue'] or 0))
            counts.append(item['count'])
    
    return {
        'labels': labels,
        'values': values,
        'counts': counts,
        'title': 'Receita Mensal (R$)'
    }


def get_users_chart_data():
    """Distribuição de usuários por tipo"""
    data = Users.objects.values('tipos').annotate(
        count=Count('id')
    ).order_by('-count')
    
    labels = []
    values = []
    colors = [
        '#3b82f6', '#ef4444', '#10b981', 
        '#f59e0b', '#8b5cf6', '#06b6d4'
    ]
    
    for i, item in enumerate(data):
        if item['tipos']:
            labels.append(item['tipos'].title())
            values.append(item['count'])
    
    return {
        'labels': labels,
        'values': values,
        'colors': colors[:len(labels)],
        'title': 'Distribuição de Usuários'
    }


def get_distributors_chart_data():
    """Distribuição por distribuidoras"""
    data = Fatura.objects.values(
        'distribuidora__nome_fantasia'
    ).annotate(
        count=Count('id'),
        total_value=Sum('valor_total')
    ).order_by('-count')[:10]  # Top 10
    
    labels = []
    values = []
    revenue = []
    
    for item in data:
        if item['distribuidora__nome_fantasia']:
            labels.append(item['distribuidora__nome_fantasia'])
            values.append(item['count'])
            revenue.append(float(item['total_value'] or 0))
    
    return {
        'labels': labels,
        'values': values,
        'revenue': revenue,
        'title': 'Top Distribuidoras (por Faturas)'
    }


@login_required
@user_passes_test(is_admin_user)
def dashboard_activities_api(request):
    """API para atividades recentes"""
    
    activities = []
    
    # Usuários criados recentemente
    recent_users = Users.objects.filter(
        date_joined__gte=timezone.now() - timedelta(days=7)
    ).order_by('-date_joined')[:10]
    
    for user in recent_users:
        activities.append({
            'type': 'user_created',
            'icon': 'fas fa-user-plus',
            'title': f'Novo usuário: {user.get_full_name() or user.username}',
            'description': f'Usuário {user.tipos or "padrão"} criado',
            'timestamp': user.date_joined.isoformat(),
            'url': f'/admin/usuarios/users/{user.id}/change/'
        })
    
    # Faturas adicionadas recentemente
    recent_faturas = Fatura.objects.order_by('-id')[:10]
    
    for fatura in recent_faturas:
        activities.append({
            'type': 'fatura_created',
            'icon': 'fas fa-file-invoice',
            'title': f'Nova fatura: {fatura.numero_nota or fatura.uc}',
            'description': f'Valor: R$ {fatura.valor_total:,.2f}',
            'timestamp': fatura.vencimento.isoformat() if fatura.vencimento else '',
            'url': f'/admin/faturas/fatura/{fatura.id}/change/'
        })
    
    # Ordenar por timestamp
    activities.sort(key=lambda x: x['timestamp'], reverse=True)
    
    return JsonResponse({
        'activities': activities[:20],  # Últimas 20 atividades
        'timestamp': timezone.now().isoformat()
    })


@login_required
@user_passes_test(is_admin_user)
def export_dashboard_data(request):
    """Exportar dados do dashboard"""
    
    format_type = request.GET.get('format', 'json')
    
    # Coletar todos os dados
    metrics_data = dashboard_metrics_api(request)
    charts_data = dashboard_charts_api(request)
    activities_data = dashboard_activities_api(request)
    
    if format_type == 'json':
        combined_data = {
            'metrics': json.loads(metrics_data.content),
            'charts': json.loads(charts_data.content),
            'activities': json.loads(activities_data.content),
            'export_timestamp': timezone.now().isoformat()
        }
        
        response = JsonResponse(combined_data)
        response['Content-Disposition'] = f'attachment; filename=dashboard_data_{timezone.now().strftime("%Y%m%d_%H%M%S")}.json'
        
        return response
    
    elif format_type == 'csv':
        # Implementar exportação CSV
        import csv
        from django.http import HttpResponse
        
        response = HttpResponse(content_type='text/csv')
        response['Content-Disposition'] = f'attachment; filename=dashboard_metrics_{timezone.now().strftime("%Y%m%d_%H%M%S")}.csv'
        
        writer = csv.writer(response)
        
        # Escrever métricas principais
        metrics = json.loads(metrics_data.content)
        writer.writerow(['Métrica', 'Valor'])
        for key, value in metrics.items():
            if key != 'timestamp':
                writer.writerow([key.replace('_', ' ').title(), value])
        
        return response
    
    else:
        return JsonResponse({'error': 'Formato não suportado'}, status=400)
