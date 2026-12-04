"""Receptor dos webhooks do Contech Agent.

Validação (obrigatória, nesta ordem):
1. HMAC-SHA256(segredo, "<t>." + corpo bruto) comparado com v1 em tempo constante;
2. |agora - t| <= 300 s;
3. deduplicação por X-Contech-Event-Id (entrega "ao menos uma vez");
4. jobId conhecido localmente e externalReference igual à referência do registro local;
5. ordem pela sequence (feita em servico.aplicar_evento);
6. resposta 2xx rápida; o processamento roda depois do commit.
"""
import hashlib
import hmac
import json
import logging
import time

from django.conf import settings
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from . import servico
from .models import EventoWebhook, SolicitacaoAutomacao

logger = logging.getLogger(__name__)

TOLERANCIA_SEGUNDOS = 300
TAMANHO_MAXIMO = 256 * 1024


def assinatura_valida(segredo, cabecalho, corpo, agora=None):
    """Devolve (válida, motivo)."""
    if not segredo:
        return False, 'segredo não configurado'
    partes = {}
    for item in (cabecalho or '').split(','):
        chave, _, valor = item.strip().partition('=')
        if chave and valor:
            partes[chave] = valor
    try:
        instante = int(partes.get('t', ''))
    except ValueError:
        return False, 'assinatura malformada'
    recebida = partes.get('v1', '')
    if not recebida:
        return False, 'assinatura malformada'
    esperada = hmac.new(segredo.encode(), f'{instante}.'.encode() + corpo, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(esperada, recebida):
        return False, 'assinatura inválida'
    agora = int(time.time()) if agora is None else agora
    if abs(agora - instante) > TOLERANCIA_SEGUNDOS:
        return False, 'assinatura vencida'
    return True, ''


@csrf_exempt
@require_POST
def receber(request):
    segredo = getattr(settings, 'CONTECH_AGENT_WEBHOOK_SECRET', '')
    if not segredo:
        return JsonResponse({'erro': 'webhook não configurado'}, status=503)
    corpo = request.body
    if len(corpo) > TAMANHO_MAXIMO:
        return JsonResponse({'erro': 'corpo grande demais'}, status=413)
    valida, motivo = assinatura_valida(segredo, request.headers.get('X-Contech-Signature', ''), corpo)
    if not valida:
        logger.warning('Webhook do Contech recusado: %s', motivo)
        return JsonResponse({'erro': motivo}, status=401)
    try:
        evento = json.loads(corpo)
    except ValueError:
        return JsonResponse({'erro': 'JSON inválido'}, status=400)
    if not isinstance(evento, dict):
        return JsonResponse({'erro': 'JSON inválido'}, status=400)

    event_id = str(request.headers.get('X-Contech-Event-Id') or evento.get('id') or '')[:64]
    if not event_id or str(evento.get('id') or '') != event_id:
        return JsonResponse({'erro': 'identificador do evento ausente ou divergente'}, status=400)
    job_id = str(evento.get('jobId') or '')[:64]
    try:
        sequencia = int(evento.get('sequence') or 0)
    except (TypeError, ValueError):
        return JsonResponse({'erro': 'sequence inválida'}, status=400)

    solicitacao = SolicitacaoAutomacao.objects.filter(job_id=job_id).first() if job_id else None
    status, motivo = 'recebido', ''
    if solicitacao is None:
        status, motivo = 'ignorado', 'tarefa desconhecida'
    elif str(evento.get('externalReference') or '') != str(solicitacao.referencia):
        # O jobId existe, mas a referência não é a do registro local: não processa.
        solicitacao, status, motivo = None, 'ignorado', 'externalReference não confere'

    try:
        with transaction.atomic():
            EventoWebhook.objects.create(
                event_id=event_id, tipo=str(evento.get('type') or '')[:60], job_id=job_id, sequencia=sequencia,
                solicitacao=solicitacao, payload=evento, status=status, motivo=motivo,
            )
    except IntegrityError:
        return JsonResponse({'recebido': True, 'duplicado': True}, status=200)

    if status == 'recebido':
        if getattr(settings, 'CONTECH_AGENT_PROCESSAMENTO_SINCRONO', False):
            servico.processar_webhooks_pendentes()
        else:
            transaction.on_commit(servico.processar_em_segundo_plano)
    else:
        logger.info('Webhook %s ignorado: %s', event_id, motivo)
    return JsonResponse({'recebido': True}, status=202)
