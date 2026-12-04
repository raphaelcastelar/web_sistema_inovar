"""Teste de contrato: o cliente só usa caminhos, métodos e campos do openapi.json real.

A cópia versionada fica em automacoes/contrato/openapi.json. Como atualizar: ver
automacoes/contrato/LEIA-ME.md.
"""
import json
import re
from pathlib import Path

from django.test import SimpleTestCase

from automacoes import estados
from automacoes.contech import cliente
from automacoes.views import RE_CODIGO_DOMINIO

from .contech_simulado import contech_simulado

CONTRATO = Path(__file__).resolve().parent.parent / 'contrato' / 'openapi.json'


def _carregar():
    with open(CONTRATO, encoding='utf-8') as arquivo:
        return json.load(arquivo)


def _rota(contrato, metodo, caminho):
    """Encontra o path template do OpenAPI que corresponde a um caminho concreto."""
    for modelo, operacoes in contrato['paths'].items():
        padrao = '^' + re.sub(r'\{[^}]+\}', '[^/]+', modelo.replace('/api/v1', '', 1)) + '$'
        if re.match(padrao, caminho) and metodo.lower() in operacoes:
            return operacoes[metodo.lower()]
    return None


class ContratoTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.contrato = _carregar()
        cls.schemas = cls.contrato['components']['schemas']

    def test_todas_as_chamadas_do_cliente_existem_no_contrato(self):
        with contech_simulado() as contech:
            dados, _, _ = cliente.criar_job({'automationType': 'FISCAL_PARAMETER_AUDIT',
                                             'company': {'dominioCode': '10001'}}, 'chave')
            job_id = dados['jobId']
            contech.propor(job_id)
            aprovacao = contech._pendente(job_id)
            contech.evidencias[job_id] = {'evd-1': (b'x', 'image/png')}
            for chamada in (
                cliente.health, cliente.capacidades, cliente.catalogo, cliente.modelos, cliente.uso,
                lambda: cliente.eventos(), lambda: cliente.job(job_id), lambda: cliente.passos(job_id),
                lambda: cliente.eventos_job(job_id, 0), lambda: cliente.resultado(job_id),
                lambda: cliente.aprovacoes(job_id), lambda: cliente.evidencias(job_id),
                lambda: cliente.arquivo_evidencia(job_id, 'evd-1'), lambda: cliente.uso_job(job_id),
                lambda: cliente.pausar(job_id), lambda: cliente.retomar(job_id),
                lambda: cliente.aprovar(job_id, aprovacao['id'], aprovacao['proposalHash'], 'usuario'),
                lambda: cliente.cancelar(job_id, 'motivo', 'usuario'),
            ):
                chamada()
            contech.propor(job_id)
            aprovacao = contech._pendente(job_id)
            contech.jobs[job_id]['status'] = 'WAITING_APPROVAL'
            cliente.rejeitar(job_id, aprovacao['id'], aprovacao['proposalHash'], 'usuario')
            usadas = {(c['metodo'], c['caminho']) for c in contech.chamadas}
        for metodo, caminho in usadas:
            self.assertIsNotNone(_rota(self.contrato, metodo, caminho), f'{metodo} {caminho} não está no contrato')

    def test_parametros_de_consulta_existem(self):
        for caminho, metodo, nomes in (
            ('/jobs/x/events', 'GET', {'afterSeq'}),
            ('/events', 'GET', {'since', 'limit'}),
            ('/usage', 'GET', {'since', 'until'}),
            ('/jobs', 'POST', {'Idempotency-Key'}),
        ):
            operacao = _rota(self.contrato, metodo, caminho)
            declarados = {p['name'] for p in operacao.get('parameters', [])}
            self.assertTrue(nomes <= declarados, f'{metodo} {caminho}: {nomes - declarados}')

    def test_corpo_de_criacao_respeita_job_create(self):
        from automacoes.servico import corpo_job

        job_create = self.schemas['JobCreate']
        campos = set(job_create['properties'])

        class _Sol:
            referencia = 'ref'
            tipo = 'FISCAL_PARAMETER_AUDIT'
            parametros = {}
            modo_execucao = 'READ_ONLY'
            empresa_id = 1
            codigo_dominio = '10001'
            cnpj = '11222333000181'
            solicitante = type('U', (), {'username': 'u', 'pk': 1})()

        corpo = corpo_job(_Sol())
        self.assertTrue(set(corpo) <= campos, set(corpo) - campos)
        self.assertTrue(set(job_create.get('required', [])) <= set(corpo))
        self.assertIn(corpo['executionMode'], job_create['properties']['executionMode']['enum'])
        self.assertEqual(corpo['module'], job_create['properties']['module']['const'])
        empresa = self.schemas['CompanyRef']['properties']
        self.assertEqual(set(corpo['company']), set(empresa))
        padrao_codigo = empresa['dominioCode']['anyOf'][0]['pattern']
        for codigo in ('1', '10001', '1234567890'):
            self.assertEqual(bool(re.match(padrao_codigo, codigo)), bool(RE_CODIGO_DOMINIO.match(codigo)))
        self.assertTrue(re.match(empresa['cnpj']['anyOf'][0]['pattern'], corpo['company']['cnpj']))

    def test_decisao_e_cancelamento(self):
        decisao = self.schemas['ApprovalDecision']
        self.assertEqual(set(decisao['required']), {'approvalId', 'proposalHash', 'decidedBy'})
        self.assertIn('reason', decisao['properties'])
        self.assertEqual(set(self.schemas['Reason']['properties']), {'reason', 'requestedBy'})

    def test_campos_que_o_cliente_exige_existem_nas_respostas(self):
        self.assertTrue({'jobId', 'status'} <= set(self.schemas['JobAccepted']['required']))
        self.assertTrue({'id', 'status', 'writeState', 'progress'} <= set(self.schemas['JobOut']['required']))
        self.assertTrue({'id', 'jobId', 'seq', 'type', 'status', 'data', 'createdAt'}
                        <= set(self.schemas['EventOut']['required']))
        self.assertTrue({'seq', 'name', 'status'} <= set(self.schemas['StepOut']['required']))
        self.assertTrue({'id', 'mime'} <= set(self.schemas['EvidenceOut']['required']))
        self.assertTrue({'id', 'status', 'proposal', 'proposalHash', 'expiresAt'}
                        <= set(self.schemas['ApprovalOut']['required']))

    def test_estados_conhecidos(self):
        # Os rótulos cobrem os 13 estados reais do Contech (app/jobs/state.py).
        reais = {'PENDING', 'QUEUED', 'WAITING_SESSION', 'RUNNING', 'WAITING_AUTHENTICATION', 'WAITING_APPROVAL',
                 'PAUSED', 'VERIFYING', 'COMPLETED', 'FAILED', 'CANCELLED', 'PARTIAL_COMPLETION', 'REQUIRES_REVIEW'}
        self.assertTrue(reais <= set(estados.ROTULOS))
