"""Trilha de auditoria das ações dos funcionários no módulo Automações."""
import logging

from .models import RegistroAuditoria

logger = logging.getLogger(__name__)

_CHAVES_PROIBIDAS = ('senha', 'password', 'token', 'secret', 'segredo', 'api_key', 'authorization')


def _sanitizar(valor):
    if isinstance(valor, dict):
        return {k: ('***' if any(p in str(k).lower() for p in _CHAVES_PROIBIDAS) else _sanitizar(v))
                for k, v in valor.items()}
    if isinstance(valor, (list, tuple)):
        return [_sanitizar(v) for v in valor]
    if isinstance(valor, (str, int, float, bool)) or valor is None:
        return valor
    return str(valor)


def registrar(usuario, operacao, *, resultado='sucesso', empresa=None, solicitacao=None, detalhes=None):
    try:
        return RegistroAuditoria.objects.create(
            usuario=usuario if getattr(usuario, 'pk', None) else None,
            empresa=empresa, solicitacao=solicitacao, operacao=operacao[:60], resultado=resultado[:20],
            detalhes=_sanitizar(detalhes or {}),
        )
    except Exception:  # noqa: BLE001 - auditoria não pode derrubar a operação principal
        logger.exception('Falha ao registrar auditoria da operação %s', operacao)
        return None
