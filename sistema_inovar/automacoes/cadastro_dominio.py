"""Cadastro de empresa nova no Domínio (COMPANY_REGISTRATION).

A empresa ainda não existe no Domínio, então não tem vínculo: os parâmetros são montados
aqui a partir do cadastro da empresa no Inovar (o usuário não digita nada). Depois que o
Contech confirma a inclusão, o vínculo é criado com o código atribuído pelo Domínio.
"""
import re

TIPO = 'COMPANY_REGISTRATION'

# Natureza jurídica (texto livre no Inovar) -> código da tabela CONCLA/IBGE usada no Domínio.
# Siglas sem correspondência segura ficam de fora (o campo não é preenchido).
NATUREZAS = {
    'EI': '213-5',  # Empresário (Individual)
    'MEI': '213-5',
    'EMPRESARIO INDIVIDUAL': '213-5',
    'LTDA': '206-2',  # Sociedade Empresária Limitada
    'SLU': '206-2',
    'EIRELI': '230-5',
}

CAMPOS_OBRIGATORIOS = {
    'cnpj': 'CNPJ', 'endereco': 'Endereço', 'numero': 'Número', 'bairro': 'Bairro',
    'cidade': 'Cidade', 'uf': 'UF', 'cep': 'CEP',
}


def _digitos(valor):
    return re.sub(r'\D', '', valor or '')


def _texto(valor):
    return re.sub(r'\s+', ' ', valor or '').strip()


def eh_cadastro(tipo):
    return tipo == TIPO


def telefone(valor):
    """'5533999642108' -> ('33', '999642108'). Formato fora do padrão: (None, None)."""
    d = _digitos(valor)
    if len(d) in (12, 13) and d.startswith('55'):
        d = d[2:]
    if len(d) in (10, 11):
        return d[:2], d[2:]
    return None, None


def natureza(valor):
    chave = _texto(valor).upper()
    if re.fullmatch(r'\d{3}-\d', chave):
        return chave
    return NATUREZAS.get(chave)


def montar_parametros(empresa):
    """Devolve (parametros, faltando, avisos)."""
    faltando = []
    for campo, rotulo in CAMPOS_OBRIGATORIOS.items():
        if not _texto(getattr(empresa, campo, '')):
            faltando.append(rotulo)
    razao = _texto(empresa.razao_social) or _texto(empresa.nome)
    if not razao:
        faltando.append('Razão social')
    cnpj = _digitos(empresa.cnpj)
    if cnpj and len(cnpj) != 14:
        faltando.append('CNPJ com 14 dígitos')
    cep = _digitos(empresa.cep)
    if cep and len(cep) != 8:
        faltando.append('CEP com 8 dígitos')

    avisos = []
    parametros = {
        'cnpj': cnpj,
        'legalName': razao[:150],
        'address': {
            'street': _texto(empresa.endereco)[:120], 'number': _texto(empresa.numero)[:20],
            'district': _texto(empresa.bairro)[:60], 'city': _texto(empresa.cidade)[:60],
            'uf': _texto(empresa.uf).upper(), 'zip': cep,
        },
    }
    nome = _texto(empresa.nome)
    if nome and nome.upper() != razao.upper():
        parametros['tradeName'] = nome[:150]
    ddd, fone = telefone(empresa.telefone)
    if ddd:
        parametros['ddd'], parametros['phone'] = ddd, fone
    elif _texto(empresa.telefone):
        avisos.append('Telefone fora do padrão (DDD + número): não será preenchido.')
    email = _texto(empresa.email).lower()
    if email and re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', email) and len(email) <= 120:
        parametros['email'] = email
    codigo_natureza = natureza(empresa.natureza_juridica)
    if codigo_natureza:
        parametros['legalNature'] = codigo_natureza
    elif _texto(empresa.natureza_juridica):
        avisos.append(f'Natureza jurídica "{_texto(empresa.natureza_juridica)}" sem código conhecido: '
                      'não será preenchida.')
    if empresa.inicio_atividade:
        parametros['activityStart'] = empresa.inicio_atividade.isoformat()
    return parametros, faltando, avisos
