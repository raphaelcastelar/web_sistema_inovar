# empresas/filters.py
import datetime
import re

from django.db.models import Q
from django.utils import timezone
from django_filters import rest_framework as filters

from .models import HistoricoEnvios


class HistoricoEnviosFilter(filters.FilterSet):
    # Ano e mês viram um intervalo em 'data_hora' (ver filter_queryset), o que
    # permite ao banco usar o índice de data em vez de extrair ano/mês linha a linha.
    year = filters.NumberFilter(method='_aplicado_em_filter_queryset')
    month = filters.NumberFilter(method='_aplicado_em_filter_queryset')
    search = filters.CharFilter(method='filtrar_busca')

    class Meta:
        model = HistoricoEnvios
        fields = ['year', 'month', 'status', 'search']

    def _aplicado_em_filter_queryset(self, queryset, name, value):
        return queryset

    def filtrar_busca(self, queryset, name, value):
        termo = (value or '').strip()
        if not termo:
            return queryset
        condicao = (
            Q(empresa__nome__icontains=termo)
            | Q(remetente__icontains=termo)
            | Q(arquivo__icontains=termo)
            | Q(message_id__icontains=termo)
            | Q(erro__icontains=termo)
        )
        digitos = re.sub(r'\D', '', termo)
        if digitos and digitos != termo:
            # Telefones digitados com máscara, ex.: "(33) 99983-1371".
            condicao |= Q(remetente__contains=digitos)
        return queryset.filter(condicao)

    def filter_queryset(self, queryset):
        queryset = super().filter_queryset(queryset)
        ano = self.form.cleaned_data.get('year')
        mes = self.form.cleaned_data.get('month')
        intervalo = intervalo_competencia(ano, mes)
        if intervalo:
            inicio, fim = intervalo
            return queryset.filter(data_hora__gte=inicio, data_hora__lt=fim)
        if mes:
            return queryset.filter(data_hora__month=int(mes))
        return queryset


def intervalo_competencia(ano, mes=None):
    """Converte ano (e mês opcional) em [início, fim) no fuso configurado; None se inválido."""
    try:
        ano = int(ano) if ano else None
        mes = int(mes) if mes else None
    except (TypeError, ValueError):
        return None
    if not ano or not 1 <= ano < 9999 or (mes is not None and not 1 <= mes <= 12):
        return None
    fuso = timezone.get_current_timezone()
    if mes:
        inicio = datetime.datetime(ano, mes, 1)
        fim = datetime.datetime(ano + (mes == 12), mes % 12 + 1, 1)
    else:
        inicio = datetime.datetime(ano, 1, 1)
        fim = datetime.datetime(ano + 1, 1, 1)
    return timezone.make_aware(inicio, fuso), timezone.make_aware(fim, fuso)
