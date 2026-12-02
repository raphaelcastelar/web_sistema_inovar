import os
import re

import unidecode

from .folder_structure import FOLDER_DEFINITIONS


DOCUMENT_TYPE_CATALOG = (
    ('cartao_cnpj', 'Cartão CNPJ', 'constitutivo', 'constitutivos_inscricoes', 'sem_periodo'),
    ('contrato_social', 'Contrato social', 'constitutivo', 'constitutivos_societario', 'sem_periodo'),
    ('inscricao_estadual', 'Inscrição estadual', 'constitutivo', 'constitutivos_inscricoes', 'sem_periodo'),
    ('inscricao_municipal', 'Inscrição municipal', 'constitutivo', 'constitutivos_inscricoes', 'sem_periodo'),
    ('ultima_alteracao', 'Última alteração contratual', 'constitutivo', 'constitutivos_societario', 'eventual'),
    ('folha_pagamento', 'Folha de pagamento', 'pessoal', 'pessoal_folha_pagamento', 'mensal'),
    ('guia_fgts', 'Guia FGTS', 'pessoal', 'pessoal_guias', 'mensal'),
    ('guia_inss', 'Guia INSS', 'pessoal', 'pessoal_guias', 'mensal'),
    ('recibo_dctfweb', 'Recibo DCTFWeb', 'pessoal', 'pessoal_relatorios', 'mensal'),
    ('declaracao_dctfweb', 'Declaração DCTFWeb', 'pessoal', 'pessoal_relatorios', 'mensal'),
    ('das_simples', 'DAS - Simples Nacional', 'fiscal', 'fiscal_guias', 'mensal'),
    ('extrato_simples', 'Extrato do Simples Nacional', 'fiscal', 'fiscal_extratos', 'mensal'),
    ('recibo_simples', 'Declaração/recibo do Simples Nacional', 'fiscal', 'fiscal_extratos', 'mensal'),
    ('guia_parcelamento_simples', 'Guia de parcelamento do Simples', 'fiscal', 'fiscal_guias', 'mensal'),
    ('situacao_fiscal', 'Relatório de Situação Fiscal', 'fiscal', 'fiscal_extratos', 'eventual'),
    ('xml_fiscal', 'Arquivo fiscal XML', 'fiscal', 'fiscal_xml', 'mensal'),
    ('balanco_anual', 'Balanço anual', 'contabil', 'contabil_balanco_anual', 'anual'),
    ('honorario', 'Honorário contábil', 'financeiro', 'financeiro_honorarios_mensais', 'mensal'),
    ('outro', 'Outro', 'outros', 'outros', 'eventual'),
)


# Tipo "Outro" presente em todas as pastas. Diferente dos demais tipos, ele
# não substitui o documento anterior: cada arquivo é independente e aparece no
# aplicativo com o próprio nome (inclusive depois de renomeado na pasta).
FREE_DOCUMENT_TYPE_NAME = 'Outro'
_FOLDER_PREFIX_CATEGORY = (
    ('constitutivos_', 'constitutivo'),
    ('pessoal_', 'pessoal'),
    ('fiscal_', 'fiscal'),
    ('contabil_', 'contabil'),
    ('financeiro_', 'financeiro'),
)
_FOLDER_PERIOD_PERIODICITY = {'monthly': 'mensal', 'annual': 'anual', 'none': 'eventual'}


def free_document_type_code(folder_key):
    """Código do tipo "Outro" da pasta; a pasta Outros mantém o código legado."""
    return 'outro' if folder_key == 'outros' else f'outro_{folder_key}'


def is_free_document_type(code):
    code = str(code or '')
    return code == 'outro' or code.startswith('outro_')


def free_document_type_catalog():
    """Um tipo "Outro" por pasta, no mesmo formato de DOCUMENT_TYPE_CATALOG."""
    catalog = []
    for folder_key, definition in FOLDER_DEFINITIONS.items():
        if folder_key == 'outros':
            continue
        category = next(
            (value for prefix, value in _FOLDER_PREFIX_CATEGORY if folder_key.startswith(prefix)),
            'outros',
        )
        catalog.append((
            free_document_type_code(folder_key),
            FREE_DOCUMENT_TYPE_NAME,
            category,
            folder_key,
            _FOLDER_PERIOD_PERIODICITY[definition['period']],
        ))
    return tuple(catalog)


def normalize_document_name(value):
    value = unidecode.unidecode(str(value or '')).upper()
    return re.sub(r'[^A-Z0-9]+', '_', value).strip('_')


# Padrões dos arquivos que o departamento pessoal recebe prontos. Só os números
# mudam de um arquivo para outro; o restante do nome precisa bater exatamente.
# Um sufixo de cópia do navegador/sistema operacional (" (1)") é aceito.
_COPY_SUFFIX = r'(?: ?\(\d+\))?'
_PERSONNEL_PATTERNS = (
    # Folha impressa pelo CutePDF: "CutePDF Writer (from DESKTOP-EQRSRGP) - Job #164.pdf"
    ('folha_pagamento', re.compile(
        rf'^CutePDF Writer \(from [A-Za-z0-9_-]+\) - Job #\d+{_COPY_SUFFIX}\.pdf$', re.IGNORECASE,
    )),
    # Guia do FGTS Digital: identificador de 16 dígitos + dígito verificador,
    # por exemplo "0126112675117015-4.pdf".
    ('guia_fgts', re.compile(rf'^\d{{16}}-\d{_COPY_SUFFIX}\.pdf$', re.IGNORECASE)),
    # Guia DCTFWeb (INSS): "GUIA_DCTFWEB_<CNPJ 14 dígitos>_<AAAAMM>.pdf"
    ('guia_inss', re.compile(
        rf'^GUIA_DCTFWEB_(?P<cnpj>\d{{14}})_(?P<ano>\d{{4}})(?P<mes>0[1-9]|1[0-2]){_COPY_SUFFIX}\.pdf$',
        re.IGNORECASE,
    )),
)


def recognize_personnel_document(filename):
    """Reconhece Folha, FGTS e INSS pelo nome do arquivo.

    Retorna ``{'codigo', 'cnpj', 'ano', 'mes'}`` (CNPJ e competência só quando
    o nome os traz) ou ``None`` quando o arquivo não segue nenhum padrão.
    """
    name = os.path.basename(str(filename or '').strip())
    for code, pattern in _PERSONNEL_PATTERNS:
        match = pattern.match(name)
        if match:
            groups = match.groupdict()
            return {
                'codigo': code,
                'cnpj': groups.get('cnpj') or '',
                'ano': groups.get('ano') or '',
                'mes': groups.get('mes') or '',
            }
    return None


def infer_document_type_code(folder_key, filename):
    """Classifica legados de forma determinística; novos uploads devem informar o tipo."""
    if str(folder_key).startswith('pessoal_'):
        recognized = recognize_personnel_document(filename)
        if recognized:
            return recognized['codigo']

    name = normalize_document_name(filename)

    prefix_rules = (
        ('GUIA_PARCELAMENTO_SN', 'guia_parcelamento_simples'),
        ('EXTRATO_SIMPLES', 'extrato_simples'),
        ('RECIBO_SIMPLES', 'recibo_simples'),
        ('GUIA_DCTFWEB', 'guia_inss'),
        ('RECIBO_DCTFWEB', 'recibo_dctfweb'),
        ('DECLARACAO_COMPLETA_DCTFWEB', 'declaracao_dctfweb'),
        ('DAS_', 'das_simples'),
    )
    for marker, code in prefix_rules:
        if name.startswith(marker) or marker in name:
            return code

    if folder_key == 'constitutivos_inscricoes':
        if 'INSCRICAO_ESTADUAL' in name:
            return 'inscricao_estadual'
        if 'INSCRICAO_MUNICIPAL' in name:
            return 'inscricao_municipal'
        if 'CNPJ' in name or 'CARTAO' in name:
            return 'cartao_cnpj'
        return free_document_type_code(folder_key)
    if folder_key == 'constitutivos_societario':
        if 'ALTERACAO' in name:
            return 'ultima_alteracao'
        if 'CONTRATO' in name or 'ESTATUTO' in name:
            return 'contrato_social'
        return free_document_type_code(folder_key)
    if str(folder_key).startswith('constitutivos_'):
        return free_document_type_code(folder_key)
    if folder_key == 'pessoal_folha_pagamento':
        return 'folha_pagamento'
    if folder_key == 'pessoal_guias':
        if 'FGTS' in name:
            return 'guia_fgts'
        if 'INSS' in name or 'DCTF' in name or 'DARF' in name:
            return 'guia_inss'
        return free_document_type_code(folder_key)
    if folder_key == 'pessoal_relatorios':
        return free_document_type_code(folder_key)
    if folder_key == 'fiscal_xml':
        return 'xml_fiscal'
    if folder_key == 'fiscal_extratos':
        return free_document_type_code(folder_key)
    if folder_key in ('fiscal_guias', 'fiscal_declaracoes'):
        return free_document_type_code(folder_key)
    if folder_key == 'contabil_balanco_anual':
        return 'balanco_anual'
    if str(folder_key).startswith('contabil_'):
        return free_document_type_code(folder_key)
    if folder_key == 'financeiro_honorarios_mensais':
        return 'honorario'
    return 'outro'

