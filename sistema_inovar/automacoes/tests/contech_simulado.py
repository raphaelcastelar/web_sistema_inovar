"""CONTECH SIMULADO — somente para testes automatizados.

Imita a API real do Contech Agent (automacoes/contrato/openapi.json) em memória,
substituindo requests.request no cliente. Não representa o comportamento do Domínio:
as transições são disparadas pelos próprios testes (emitir, propor, concluir...).
"""
import hashlib
import json
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from unittest import mock
from urllib.parse import urlparse

import requests
from requests.structures import CaseInsensitiveDict

CATALOGO_SIMULADO = [
    {'type': 'DOMINIO_PROBE', 'version': '1', 'title': 'Diagnóstico da sessão do Domínio',
     'description': 'Captura e descreve o estado atual da sessão.', 'module': 'ESCRITA_FISCAL', 'access': 'READ',
     'status': 'EXPERIMENTAL', 'validatedOnDominio': False, 'requiresCompany': False, 'enabled': True,
     'parametersSchema': {'additionalProperties': False, 'properties': {}, 'title': 'ProbeParams', 'type': 'object'}},
    {'type': 'FISCAL_PARAMETER_AUDIT', 'version': '1', 'title': 'Auditoria de parâmetros fiscais',
     'description': 'Lê parâmetros e compara com valores esperados.', 'module': 'ESCRITA_FISCAL', 'access': 'READ',
     'status': 'VALIDATED', 'validatedOnDominio': True, 'requiresCompany': True, 'enabled': True,
     'parametersSchema': {
         'additionalProperties': False, 'type': 'object', 'title': 'AuditParams',
         'properties': {
             'effectiveDate': {'pattern': r'^\d{4}-(0[1-9]|1[0-2])$', 'title': 'Effectivedate', 'type': 'string'},
             'parameters': {'items': {'type': 'string'}, 'maxItems': 10, 'minItems': 1, 'title': 'Parameters',
                            'type': 'array'},
             'templateId': {'anyOf': [{'type': 'string'}, {'type': 'null'}], 'default': None, 'title': 'Templateid'},
             'expected': {'additionalProperties': True, 'type': 'object', 'title': 'Expected'},
         },
         'required': ['effectiveDate', 'parameters'],
     }},
    {'type': 'FISCAL_PARAMETER_UPDATE', 'version': '1', 'title': 'Alteração controlada de parâmetro fiscal',
     'description': 'Propõe a alteração e grava após aprovação humana.', 'module': 'ESCRITA_FISCAL',
     'access': 'WRITE', 'status': 'VALIDATED', 'validatedOnDominio': True, 'requiresCompany': True, 'enabled': True,
     'parametersSchema': {
         'additionalProperties': False, 'type': 'object', 'title': 'UpdateParams',
         'properties': {
             'effectiveDate': {'pattern': r'^\d{4}-(0[1-9]|1[0-2])$', 'title': 'Effectivedate', 'type': 'string'},
             'changes': {'additionalProperties': {'anyOf': [{'type': 'number'}, {'type': 'string'}]},
                         'maxProperties': 1, 'minProperties': 1, 'title': 'Changes', 'type': 'object'},
         },
         'required': ['effectiveDate', 'changes'],
     }},
    {'type': 'ACCUMULATOR_CONFIGURATION', 'version': '1', 'title': 'Configuração de acumuladores',
     'description': 'Prevista.', 'module': 'ESCRITA_FISCAL', 'access': 'WRITE', 'status': 'PLANNED',
     'validatedOnDominio': False, 'requiresCompany': True, 'enabled': False, 'parametersSchema': {'type': 'object'}},
    # Schema copiado do Contech (RegistrationParams) para validar o que o Inovar monta.
    {'type': 'COMPANY_REGISTRATION', 'version': '1', 'title': 'Cadastro de empresa nova', 'description': 'Inclui.',
     'module': 'ESCRITA_FISCAL', 'access': 'WRITE', 'status': 'EXPERIMENTAL', 'validatedOnDominio': False,
     'requiresCompany': False, 'enabled': True, 'parametersSchema': {'$defs': {'Address': {'additionalProperties': False,
                            'properties': {'street': {'maxLength': 120,
                                                      'minLength': 1,
                                                      'title': 'Street',
                                                      'type': 'string'},
                                           'number': {'maxLength': 20,
                                                      'minLength': 1,
                                                      'title': 'Number',
                                                      'type': 'string'},
                                           'complement': {'anyOf': [{'maxLength': 60, 'type': 'string'},
                                                                    {'type': 'null'}],
                                                          'default': None,
                                                          'title': 'Complement'},
                                           'district': {'maxLength': 60,
                                                        'minLength': 1,
                                                        'title': 'District',
                                                        'type': 'string'},
                                           'city': {'maxLength': 60,
                                                    'minLength': 1,
                                                    'title': 'City',
                                                    'type': 'string'},
                                           'uf': {'pattern': '^[A-Za-z]{2}$', 'title': 'Uf', 'type': 'string'},
                                           'zip': {'title': 'Zip', 'type': 'string'}},
                            'required': ['street', 'number', 'district', 'city', 'uf', 'zip'],
                            'title': 'Address',
                            'type': 'object'}},
      'additionalProperties': False,
      'properties': {'cnpj': {'title': 'Cnpj', 'type': 'string'},
                     'legalName': {'description': 'Razão social',
                                   'maxLength': 150,
                                   'minLength': 2,
                                   'title': 'Legalname',
                                   'type': 'string'},
                     'name': {'anyOf': [{'maxLength': 40, 'type': 'string'}, {'type': 'null'}],
                              'default': None,
                              'description': 'Campo Nome (máx. 40); padrão: razão social cortada em 40',
                              'title': 'Name'},
                     'nickname': {'anyOf': [{'maxLength': 20, 'type': 'string'}, {'type': 'null'}],
                                  'default': None,
                                  'description': 'Apelido (máx. 20); padrão: Nome cortado em 20',
                                  'title': 'Nickname'},
                     'tradeName': {'anyOf': [{'maxLength': 150, 'type': 'string'}, {'type': 'null'}],
                                   'default': None,
                                   'title': 'Tradename'},
                     'address': {'$ref': '#/$defs/Address'},
                     'ddd': {'anyOf': [{'pattern': '^\\d{2}$', 'type': 'string'}, {'type': 'null'}],
                             'default': None,
                             'title': 'Ddd'},
                     'phone': {'anyOf': [{'pattern': '^\\d{8,9}$', 'type': 'string'}, {'type': 'null'}],
                               'default': None,
                               'title': 'Phone'},
                     'email': {'anyOf': [{'maxLength': 120,
                                          'pattern': '^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$',
                                          'type': 'string'},
                                         {'type': 'null'}],
                               'default': None,
                               'title': 'Email'},
                     'stateRegistration': {'anyOf': [{'maxLength': 20, 'type': 'string'}, {'type': 'null'}],
                                           'default': None,
                                           'title': 'Stateregistration'},
                     'municipalRegistration': {'anyOf': [{'maxLength': 20, 'type': 'string'}, {'type': 'null'}],
                                               'default': None,
                                               'title': 'Municipalregistration'},
                     'legalNature': {'anyOf': [{'pattern': '^\\d{3}-\\d$', 'type': 'string'}, {'type': 'null'}],
                                     'default': None,
                                     'description': 'Código, ex.: 213-5',
                                     'title': 'Legalnature'},
                     'activityStart': {'anyOf': [{'format': 'date', 'type': 'string'}, {'type': 'null'}],
                                       'default': None,
                                       'title': 'Activitystart'},
                     'dominioCode': {'anyOf': [{'pattern': '^\\d{1,10}$', 'type': 'string'}, {'type': 'null'}],
                                     'default': None,
                                     'description': 'Código desejado; vazio = sugerido pelo Domínio',
                                     'title': 'Dominiocode'}},
      'required': ['cnpj', 'legalName', 'address'],
      'title': 'RegistrationParams',
      'type': 'object'}},
    {'type': 'EXPERIMENTAL_NAO_VALIDADA', 'version': '1', 'title': 'Leitura experimental', 'description': 'Teste.',
     'module': 'ESCRITA_FISCAL', 'access': 'READ', 'status': 'EXPERIMENTAL', 'validatedOnDominio': False,
     'requiresCompany': True, 'enabled': True, 'parametersSchema': {'type': 'object', 'properties': {}}},
]


class RespostaSimulada:
    def __init__(self, status_code, dados=None, headers=None, content=None):
        self.status_code = status_code
        self._dados = dados
        # Como no requests: nomes de cabeçalho sem distinção de maiúsculas.
        self.headers = CaseInsensitiveDict({'X-Correlation-Id': 'cid-simulado', **(headers or {})})
        self.content = content if content is not None else (json.dumps(dados).encode() if dados is not None else b'')
        self.text = self.content.decode('utf-8', 'ignore') if isinstance(self.content, bytes) else ''

    def json(self):
        if self._dados is None:
            raise ValueError('sem JSON')
        return self._dados


def _erro(status, codigo, mensagem, **detalhes):
    return RespostaSimulada(status, {'error': {'code': codigo, 'message': mensagem, 'details': detalhes}})


class ContechSimulado:
    def __init__(self):
        self.catalogo = json.loads(json.dumps(CATALOGO_SIMULADO))
        self.jobs = {}
        self.eventos = {}
        self.idempotencia = {}
        self.aprovacoes = {}
        self.evidencias = {}
        self.modelos = [{'id': 'tpl-1', 'name': 'Padrão Simples', 'version': 2, 'active': True,
                         'content': {'parameters': {'simplesRevenueLimitWarningPercentage': 80}},
                         'approvedBy': 'contador', 'approvedAt': '2026-11-01T10:00:00Z'}]
        self.chamadas = []
        self.falhas = []  # lista de (metodo, prefixo_caminho, resposta|exceção), consumidas em ordem
        self.fora_do_ar = False
        self._relogio = 0

    # --- utilidades para os testes --------------------------------------------------------

    def falhar(self, metodo, caminho, resposta_ou_excecao, vezes=1):
        for _ in range(vezes):
            self.falhas.append((metodo, caminho, resposta_ou_excecao))

    def chamadas_de(self, metodo, caminho):
        return [c for c in self.chamadas if c['metodo'] == metodo and c['caminho'] == caminho]

    def _agora(self):
        self._relogio += 1
        if not hasattr(self, '_inicio'):
            self._inicio = datetime.now(timezone.utc).replace(microsecond=0)
        return (self._inicio + timedelta(seconds=self._relogio)).isoformat()

    def emitir(self, job_id, tipo, status, dados=None):
        job = self.jobs[job_id]
        job['status'] = status
        evento = {'id': f'ev-{uuid.uuid4().hex[:12]}', 'jobId': job_id, 'seq': len(self.eventos[job_id]) + 1,
                  'type': tipo, 'status': status, 'data': dados or {}, 'createdAt': self._agora()}
        self.eventos[job_id].append(evento)
        return evento

    def como_webhook(self, evento):
        job = self.jobs[evento['jobId']]
        return {'id': evento['id'], 'type': evento['type'], 'jobId': evento['jobId'],
                'externalReference': job['externalReference'], 'sequence': evento['seq'],
                'occurredAt': evento['createdAt'], 'status': evento['status'], 'data': evento['data']}

    def propor(self, job_id, de='80', para='85', approval_id=None):
        approval_id = approval_id or f'apr-{uuid.uuid4().hex[:8]}'
        proposta = {'jobId': job_id, 'company': {'dominioCode': self.jobs[job_id]['dominioCompanyCode'],
                                                 'nameDisplayed': 'EMPRESA TESTE LTDA'},
                    'effectiveDate': '2022-01', 'periodDisplayed': '01/2022',
                    'changes': [{'parameter': 'simplesRevenueLimitWarningPercentage', 'label': 'Percentual de aviso',
                                 'from': de, 'to': para}],
                    'evidence': {'before': 'evd-antes'}}
        hash_ = hashlib.sha256(json.dumps(proposta, sort_keys=True).encode()).hexdigest()
        for anterior in self.aprovacoes.get(job_id, []):
            if anterior['status'] == 'PENDING':
                anterior['status'] = 'SUPERSEDED'
        self.aprovacoes.setdefault(job_id, []).append({
            'id': approval_id, 'status': 'PENDING', 'proposal': proposta, 'proposalHash': hash_,
            'requestedAt': self._agora(), 'expiresAt': '2026-12-04T12:00:00+00:00', 'decidedAt': None,
            'decidedBy': None, 'reason': None})
        self.evidencias.setdefault(job_id, {})['evd-antes'] = (b'\x89PNG-simulado', 'image/png')
        return self.emitir(job_id, 'job.approval_required', 'WAITING_APPROVAL', {
            'approvalId': approval_id, 'proposal': proposta, 'proposalHash': hash_,
            'summary': f'Percentual de aviso: {de} -> {para}', 'expiresAt': '2026-12-04T12:00:00+00:00'})

    def concluir(self, job_id, resultado, write_state='NONE', status='COMPLETED', tipo='job.completed'):
        self.jobs[job_id]['result'] = resultado
        self.jobs[job_id]['writeState'] = write_state
        return self.emitir(job_id, tipo, status, {})

    def falhar_job(self, job_id, codigo='EXECUTOR_ERROR', detalhes=None):
        self.jobs[job_id]['error'] = {'code': codigo, 'message': 'falha simulada', 'details': detalhes or {}}
        return self.emitir(job_id, 'job.failed', 'FAILED', {'code': codigo})

    # --- servidor ----------------------------------------------------------------------------

    def __call__(self, metodo, url, params=None, json=None, headers=None, timeout=None):  # noqa: A002
        caminho = urlparse(url).path.replace('/api/v1', '', 1)
        self.chamadas.append({'metodo': metodo, 'caminho': caminho, 'params': params, 'json': json,
                              'headers': dict(headers or {}), 'timeout': timeout})
        if self.fora_do_ar:
            raise requests.ConnectionError('simulado fora do ar')
        for indice, (m, prefixo, falha) in enumerate(self.falhas):
            if m == metodo and caminho.startswith(prefixo):
                self.falhas.pop(indice)
                if isinstance(falha, Exception):
                    raise falha
                return falha
        if caminho != '/health' and headers.get('Authorization') != 'Bearer ctk_teste_segredo':
            return _erro(401, 'UNAUTHORIZED', 'chave inválida')
        return self._rotear(metodo, caminho, params or {}, json)

    def _rotear(self, metodo, caminho, params, corpo):
        partes = [p for p in caminho.split('/') if p]
        if caminho == '/health':
            return RespostaSimulada(200, {'status': 'ok', 'database': True})
        if caminho == '/capabilities':
            return RespostaSimulada(200, {'apiVersion': 'v1', 'yourScopes': ['jobs:read', 'jobs:write'],
                                          'webhookEvents': ['job.completed'], 'sessionModel': 'single-session-sequential',
                                          'enabledAutomations': ['DOMINIO_PROBE']})
        if caminho == '/automations':
            return RespostaSimulada(200, {'items': self.catalogo})
        if caminho == '/templates':
            return RespostaSimulada(200, self.modelos)
        if caminho == '/usage':
            return RespostaSimulada(200, {'calls': 3, 'estimatedCostUsd': '0.120000'})
        if caminho == '/events':
            todos = sorted((e for lista in self.eventos.values() for e in lista), key=lambda e: e['createdAt'])
            desde = params.get('since')
            if desde:
                limite = datetime.fromisoformat(desde.replace('Z', '+00:00'))
                todos = [e for e in todos if datetime.fromisoformat(e['createdAt']) > limite]
            return RespostaSimulada(200, todos[: int(params.get('limit', 100))])
        if partes[:1] == ['jobs'] and len(partes) == 1 and metodo == 'POST':
            return self._criar(corpo)
        if partes[:1] == ['jobs'] and len(partes) >= 2:
            job = self.jobs.get(partes[1])
            if job is None:
                return _erro(404, 'NOT_FOUND', 'tarefa não encontrada')
            return self._job(metodo, job, partes[2:], params, corpo)
        return RespostaSimulada(404, {'detail': 'Not Found'})

    def _criar(self, corpo):
        chave = self.chamadas[-1]['headers'].get('Idempotency-Key')
        assinatura = hashlib.sha256(json.dumps(corpo, sort_keys=True).encode()).hexdigest()
        if chave in self.idempotencia:
            job_id, assinatura_anterior = self.idempotencia[chave]
            if assinatura != assinatura_anterior:
                return _erro(409, 'IDEMPOTENCY_CONFLICT', 'Idempotency-Key reutilizada com outro conteúdo')
            job = self.jobs[job_id]
            return RespostaSimulada(200, {'jobId': job_id, 'status': job['status'],
                                          'externalReference': job['externalReference']},
                                    headers={'Idempotent-Replay': 'true'})
        tipo = corpo.get('automationType')
        item = next((i for i in self.catalogo if i['type'] == tipo), None)
        if item is None or not item['enabled']:
            return _erro(422, 'JOB_REJECTED', 'automação indisponível')
        job_id = f'job-{uuid.uuid4().hex[:10]}'
        empresa = corpo.get('company') or {}
        self.jobs[job_id] = {'id': job_id, 'externalReference': corpo.get('externalReference'),
                             'automationType': tipo, 'dominioCompanyCode': empresa.get('dominioCode'),
                             'status': 'PENDING', 'writeState': 'NONE', 'result': None, 'error': None,
                             'progress': 0, 'parameters': corpo.get('parameters')}
        self.eventos[job_id] = []
        self.idempotencia[chave] = (job_id, assinatura)
        self.emitir(job_id, 'job.created', 'PENDING', {'automationType': tipo})
        self.emitir(job_id, 'job.queued', 'QUEUED', {})
        return RespostaSimulada(202, {'jobId': job_id, 'status': 'QUEUED',
                                      'externalReference': corpo.get('externalReference')})

    def _pendente(self, job_id):
        return next((a for a in self.aprovacoes.get(job_id, []) if a['status'] == 'PENDING'), None)

    def _job(self, metodo, job, resto, params, corpo):
        job_id = job['id']
        if not resto:
            return RespostaSimulada(200, job)
        acao = resto[0]
        if acao == 'events':
            depois = int(params.get('afterSeq', 0))
            return RespostaSimulada(200, [e for e in self.eventos[job_id] if e['seq'] > depois])
        if acao == 'steps':
            return RespostaSimulada(200, [{'seq': 1, 'kind': 'PHASE', 'name': 'abrindo empresa', 'status': 'OK',
                                           'data': {}, 'createdAt': '2026-12-03T12:00:00+00:00'}])
        if acao == 'result':
            return RespostaSimulada(200, {'jobId': job_id, 'status': job['status'], 'result': job['result'],
                                          'error': job['error'], 'writeState': job['writeState'],
                                          'pendingApproval': self._pendente(job_id)})
        if acao == 'approvals':
            return RespostaSimulada(200, self.aprovacoes.get(job_id, []))
        if acao == 'usage':
            return RespostaSimulada(200, {'calls': 1, 'estimatedCostUsd': '0.040000'})
        if acao == 'evidence':
            arquivos = self.evidencias.get(job_id, {})
            if len(resto) == 1:
                return RespostaSimulada(200, [{'id': eid, 'kind': 'screenshot', 'label': eid, 'mime': mime,
                                               'sha256': 'x', 'sizeBytes': len(conteudo),
                                               'createdAt': '2026-12-03T12:00:00+00:00', 'expiresAt': None}
                                              for eid, (conteudo, mime) in arquivos.items()])
            if resto[1] not in arquivos:
                return _erro(404, 'NOT_FOUND', 'evidência não encontrada')
            conteudo, mime = arquivos[resto[1]]
            return RespostaSimulada(200, None, headers={'Content-Type': mime}, content=conteudo)
        if acao in ('approve', 'reject') and metodo == 'POST':
            pendente = self._pendente(job_id)
            if (pendente is None or pendente['id'] != corpo.get('approvalId')
                    or pendente['proposalHash'] != corpo.get('proposalHash')):
                return _erro(409, 'INVALID_STATE_TRANSITION', 'aprovação não está pendente')
            pendente['status'] = 'APPROVED' if acao == 'approve' else 'REJECTED'
            pendente['decidedBy'] = corpo.get('decidedBy')
            if acao == 'approve':
                self.emitir(job_id, 'job.queued', 'QUEUED', {'approvalId': pendente['id']})
            else:
                self.emitir(job_id, 'job.cancelled', 'CANCELLED', {'reason': 'proposta rejeitada'})
            return RespostaSimulada(200, {'jobId': job_id, 'status': job['status'], 'approvalId': pendente['id'],
                                          'approvalStatus': pendente['status']})
        if acao == 'cancel' and metodo == 'POST':
            if job['status'] in ('COMPLETED', 'FAILED', 'CANCELLED', 'REQUIRES_REVIEW', 'PARTIAL_COMPLETION'):
                return _erro(409, 'INVALID_STATE_TRANSITION', 'transição inválida')
            self.emitir(job_id, 'job.cancelled', 'CANCELLED', {'by': (corpo or {}).get('requestedBy')})
            return RespostaSimulada(200, {'jobId': job_id, 'status': 'CANCELLED', 'cancelRequested': True})
        if acao == 'pause' and metodo == 'POST':
            self.emitir(job_id, 'job.paused', 'PAUSED', {})
            return RespostaSimulada(200, {'jobId': job_id, 'status': 'PAUSED', 'pauseRequested': True})
        if acao == 'resume' and metodo == 'POST':
            self.emitir(job_id, 'job.queued', 'QUEUED', {})
            return RespostaSimulada(200, {'jobId': job_id, 'status': 'QUEUED'})
        return RespostaSimulada(404, {'detail': 'Not Found'})


@contextmanager
def contech_simulado():
    from django.core.cache import cache

    cache.clear()
    simulado = ContechSimulado()
    with mock.patch('automacoes.contech.cliente.requests.request', side_effect=simulado), \
            mock.patch('automacoes.contech.cliente._dormir', lambda segundos: None):
        yield simulado
