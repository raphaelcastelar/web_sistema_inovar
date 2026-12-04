"""Catálogo de automações: vem do Contech (GET /automations), nunca de lista fixa no código.

Regra de disponibilidade no Inovar:
- PLANNED ou enabled=false → "Em desenvolvimento" (o Contech responderia 422);
- validatedOnDominio=false → "Em desenvolvimento", a menos que um administrador tenha
  liberado aquele tipo para teste (aparece como experimental, com aviso);
- o funcionário ainda precisa da permissão de leitura ou de escrita conforme o acesso.
"""
from django.core.cache import cache

from .contech import cliente
from .models import ConfiguracaoIntegracao
from .permissoes import tem_permissao

CHAVE_CACHE = 'automacoes:catalogo'
CHAVE_CACHE_MODELOS = 'automacoes:modelos'
SEGUNDOS_CACHE = 60

DISPONIVEL = 'disponivel'
EXPERIMENTAL = 'experimental'
EM_DESENVOLVIMENTO = 'em_desenvolvimento'


def obter(forcar=False):
    """Lista crua do catálogo (cache curto, por processo)."""
    if not forcar:
        itens = cache.get(CHAVE_CACHE)
        if itens is not None:
            return itens
    itens = cliente.catalogo()
    cache.set(CHAVE_CACHE, itens, SEGUNDOS_CACHE)
    return itens


def obter_modelos(forcar=False):
    if not forcar:
        itens = cache.get(CHAVE_CACHE_MODELOS)
        if itens is not None:
            return itens
    itens = cliente.modelos()
    cache.set(CHAVE_CACHE_MODELOS, itens, SEGUNDOS_CACHE)
    return itens


def item_por_tipo(tipo, forcar=False):
    for item in obter(forcar=forcar):
        if item.get('type') == tipo:
            return item
    if not forcar:
        return item_por_tipo(tipo, forcar=True)
    return None


def acesso_escrita(item):
    return str(item.get('access', '')).upper() == 'WRITE'


def modo_execucao(item):
    return 'APPROVAL_REQUIRED' if acesso_escrita(item) else 'READ_ONLY'


def permissao_necessaria(item):
    return 'solicitar_escrita' if acesso_escrita(item) else 'solicitar_leitura'


def situacao(item, liberados=None):
    """(situação, motivo) do item, sem considerar o usuário."""
    if liberados is None:
        liberados = ConfiguracaoIntegracao.atual().tipos_experimentais_liberados or []
    status = str(item.get('status', '')).upper()
    if status == 'PLANNED':
        return EM_DESENVOLVIMENTO, 'Prevista; ainda não executável.'
    if not item.get('enabled'):
        return EM_DESENVOLVIMENTO, 'Ainda não liberada no serviço de automação.'
    if not item.get('validatedOnDominio'):
        if item.get('type') in liberados:
            return EXPERIMENTAL, 'Ainda não validada no Domínio real. Liberada para teste por um administrador.'
        return EM_DESENVOLVIMENTO, 'Ainda não validada no Domínio real.'
    return DISPONIVEL, ''


def avaliar(item, usuario, liberados=None):
    """Item do catálogo como a tela mostra, com o que o usuário pode fazer com ele."""
    estado, motivo = situacao(item, liberados)
    permitido = tem_permissao(usuario, permissao_necessaria(item))
    return {
        'tipo': item.get('type'),
        'titulo': item.get('title') or item.get('type'),
        'descricao': item.get('description') or '',
        'categoria': item.get('module') or '',
        'acesso': 'escrita' if acesso_escrita(item) else 'leitura',
        'exige_aprovacao': acesso_escrita(item),
        'versao': str(item.get('version') or ''),
        'status_contech': item.get('status'),
        'habilitada': bool(item.get('enabled')),
        'validada_no_dominio': bool(item.get('validatedOnDominio')),
        'exige_empresa': item.get('requiresCompany', True) is not False,
        'situacao': estado,
        'motivo': motivo,
        'permitida_ao_usuario': permitido,
        'pode_solicitar': permitido and estado in (DISPONIVEL, EXPERIMENTAL),
        'schema': item.get('parametersSchema') or {},
    }
