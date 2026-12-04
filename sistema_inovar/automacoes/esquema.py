"""Validação dos parâmetros contra o schema publicado no catálogo do Contech.

Implementa o subconjunto de JSON Schema que o Contech gera (Pydantic): type, anyOf,
properties, required, additionalProperties, min/maxProperties, items, min/maxItems,
pattern, min/maxLength, minimum/maximum, enum, const e $ref local.

Além do schema, o Inovar aplica limites próprios para que nenhum texto livre vire
comando no servidor de automação: nomes de campo são identificadores, textos são curtos
e o pedido inteiro é pequeno. O Contech valida de novo (HTTP 422).
"""
import json
import re

TAMANHO_MAXIMO_JSON = 4096
TAMANHO_MAXIMO_TEXTO = 200
PROFUNDIDADE_MAXIMA = 4
RE_IDENTIFICADOR = re.compile(r'^[A-Za-z][A-Za-z0-9_]{0,63}$')
_RE_CONTROLE = re.compile(r'[\x00-\x1f\x7f]')


class ParametrosInvalidos(ValueError):
    def __init__(self, erros):
        super().__init__('; '.join(f'{e["campo"] or "parâmetros"}: {e["mensagem"]}' for e in erros))
        self.erros = erros


def _tipo_ok(valor, tipo):
    if tipo == 'object':
        return isinstance(valor, dict)
    if tipo == 'array':
        return isinstance(valor, list)
    if tipo == 'string':
        return isinstance(valor, str)
    if tipo == 'integer':
        return isinstance(valor, int) and not isinstance(valor, bool)
    if tipo == 'number':
        return isinstance(valor, (int, float)) and not isinstance(valor, bool)
    if tipo == 'boolean':
        return isinstance(valor, bool)
    if tipo == 'null':
        return valor is None
    return True


def _resolver(schema, raiz):
    ref = schema.get('$ref') if isinstance(schema, dict) else None
    if isinstance(ref, str) and ref.startswith('#/'):
        alvo = raiz
        for parte in ref[2:].split('/'):
            alvo = alvo.get(parte, {}) if isinstance(alvo, dict) else {}
        return alvo
    return schema


def _validar(valor, schema, raiz, caminho, erros, profundidade):
    if profundidade > PROFUNDIDADE_MAXIMA:
        erros.append({'campo': caminho, 'mensagem': 'estrutura aninhada demais'})
        return
    schema = _resolver(schema, raiz)
    if schema is True or schema == {} or schema is None:
        _limites_inovar(valor, caminho, erros, profundidade)
        return
    if schema is False:
        erros.append({'campo': caminho, 'mensagem': 'campo não permitido'})
        return

    if 'anyOf' in schema:
        for opcao in schema['anyOf']:
            sub = []
            _validar(valor, opcao, raiz, caminho, sub, profundidade)
            if not sub:
                return
        erros.append({'campo': caminho, 'mensagem': 'valor em formato não aceito'})
        return

    if 'const' in schema and valor != schema['const']:
        erros.append({'campo': caminho, 'mensagem': f'deve ser {schema["const"]}'})
        return
    if 'enum' in schema and valor not in schema['enum']:
        erros.append({'campo': caminho, 'mensagem': 'opção inválida'})
        return

    tipo = schema.get('type')
    tipos = tipo if isinstance(tipo, list) else ([tipo] if tipo else [])
    if tipos and not any(_tipo_ok(valor, t) for t in tipos):
        erros.append({'campo': caminho, 'mensagem': 'tipo de valor inválido'})
        return

    if isinstance(valor, str):
        if _RE_CONTROLE.search(valor):
            erros.append({'campo': caminho, 'mensagem': 'caracteres de controle não são permitidos'})
        if len(valor) > min(schema.get('maxLength', TAMANHO_MAXIMO_TEXTO), TAMANHO_MAXIMO_TEXTO):
            erros.append({'campo': caminho, 'mensagem': 'texto longo demais'})
        if len(valor) < schema.get('minLength', 0):
            erros.append({'campo': caminho, 'mensagem': 'texto curto demais'})
        if schema.get('pattern') and not re.search(schema['pattern'], valor):
            erros.append({'campo': caminho, 'mensagem': 'formato inválido'})
    elif isinstance(valor, (int, float)) and not isinstance(valor, bool):
        if 'minimum' in schema and valor < schema['minimum']:
            erros.append({'campo': caminho, 'mensagem': f'mínimo {schema["minimum"]}'})
        if 'maximum' in schema and valor > schema['maximum']:
            erros.append({'campo': caminho, 'mensagem': f'máximo {schema["maximum"]}'})
        if 'exclusiveMinimum' in schema and valor <= schema['exclusiveMinimum']:
            erros.append({'campo': caminho, 'mensagem': f'deve ser maior que {schema["exclusiveMinimum"]}'})
        if 'exclusiveMaximum' in schema and valor >= schema['exclusiveMaximum']:
            erros.append({'campo': caminho, 'mensagem': f'deve ser menor que {schema["exclusiveMaximum"]}'})
    elif isinstance(valor, list):
        if len(valor) < schema.get('minItems', 0):
            erros.append({'campo': caminho, 'mensagem': f'informe ao menos {schema["minItems"]}'})
        if 'maxItems' in schema and len(valor) > schema['maxItems']:
            erros.append({'campo': caminho, 'mensagem': f'no máximo {schema["maxItems"]}'})
        for indice, item in enumerate(valor):
            _validar(item, schema.get('items', {}), raiz, f'{caminho}[{indice}]', erros, profundidade + 1)
        if all(isinstance(item, str) for item in valor) and len(set(valor)) != len(valor):
            erros.append({'campo': caminho, 'mensagem': 'itens repetidos'})
    elif isinstance(valor, dict):
        propriedades = schema.get('properties', {})
        for obrigatorio in schema.get('required', []):
            if obrigatorio not in valor:
                erros.append({'campo': _juntar(caminho, obrigatorio), 'mensagem': 'obrigatório'})
        if len(valor) < schema.get('minProperties', 0):
            erros.append({'campo': caminho, 'mensagem': f'informe ao menos {schema["minProperties"]}'})
        if 'maxProperties' in schema and len(valor) > schema['maxProperties']:
            erros.append({'campo': caminho, 'mensagem': f'no máximo {schema["maxProperties"]}'})
        adicionais = schema.get('additionalProperties', True)
        for chave, item in valor.items():
            if not isinstance(chave, str) or not RE_IDENTIFICADOR.match(chave):
                erros.append({'campo': caminho, 'mensagem': 'nome de campo inválido'})
                continue
            if chave in propriedades:
                _validar(item, propriedades[chave], raiz, _juntar(caminho, chave), erros, profundidade + 1)
            elif adicionais is False:
                erros.append({'campo': _juntar(caminho, chave), 'mensagem': 'campo não permitido'})
            else:
                _validar(item, adicionais, raiz, _juntar(caminho, chave), erros, profundidade + 1)


def _limites_inovar(valor, caminho, erros, profundidade):
    """Valores sem schema (ex.: additionalProperties: true): só escalares curtos."""
    if isinstance(valor, str):
        if len(valor) > TAMANHO_MAXIMO_TEXTO or _RE_CONTROLE.search(valor):
            erros.append({'campo': caminho, 'mensagem': 'texto inválido'})
    elif isinstance(valor, (dict, list)):
        erros.append({'campo': caminho, 'mensagem': 'informe um valor simples'})


def _juntar(caminho, chave):
    return f'{caminho}.{chave}' if caminho else chave


def validar(parametros, schema):
    """Valida e devolve os parâmetros. Levanta ParametrosInvalidos com a lista de erros."""
    if parametros is None:
        parametros = {}
    if not isinstance(parametros, dict):
        raise ParametrosInvalidos([{'campo': '', 'mensagem': 'os parâmetros devem ser um objeto'}])
    if len(json.dumps(parametros, ensure_ascii=False)) > TAMANHO_MAXIMO_JSON:
        raise ParametrosInvalidos([{'campo': '', 'mensagem': 'parâmetros grandes demais'}])
    raiz = schema if isinstance(schema, dict) else {}
    erros = []
    _validar(parametros, raiz or {'type': 'object'}, raiz, '', erros, 0)
    if erros:
        raise ParametrosInvalidos(erros)
    return parametros
