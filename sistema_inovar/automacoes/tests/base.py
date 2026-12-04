import hashlib
import hmac
import json
import shutil
import tempfile
import time

from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from automacoes.models import SolicitacaoAutomacao, VinculoDominio
from empresas.models import Empresa, Funcionario

from .contech_simulado import contech_simulado

SEGREDO = 'whsec_teste'


def assinar(corpo, segredo=SEGREDO, instante=None):
    instante = int(time.time()) if instante is None else instante
    mac = hmac.new(segredo.encode(), f'{instante}.'.encode() + corpo, hashlib.sha256).hexdigest()
    return f't={instante},v1={mac}'


class AutomacoesTestCase(TestCase):
    """Base dos testes: usa o CONTECH SIMULADO (nunca o serviço real)."""

    @classmethod
    def setUpClass(cls):
        # O cadastro de empresas cria pastas em MEDIA_ROOT: isola em diretório temporário.
        cls._media = tempfile.mkdtemp(prefix='autom-media-')
        cls._override = override_settings(MEDIA_ROOT=cls._media)
        cls._override.enable()
        super().setUpClass()

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        cls._override.disable()
        shutil.rmtree(cls._media, ignore_errors=True)

    def setUp(self):
        cache.clear()
        self._simulado = contech_simulado()
        self.contech = self._simulado.__enter__()
        self.addCleanup(self._simulado.__exit__, None, None, None)

        self.admin = Funcionario.objects.create_user('admin-aut', password='x', cargo='admin', is_staff=True)
        self.fiscal = Funcionario.objects.create_user('fiscal-a', password='x', cargo='fiscal')
        self.outro = Funcionario.objects.create_user('fiscal-b', password='x', cargo='fiscal')
        self.empresa = Empresa.objects.create(nome='EMPRESA TESTE', cnpj='11.222.333/0001-81', uf='ES',
                                              carteira_clientes='INOVAR ES')
        self.empresa_outra = Empresa.objects.create(nome='OUTRA EMPRESA', cnpj='22.333.444/0001-55', uf='MG')
        # O cadastro atribui todas as empresas a todos: aqui cada fiscal fica com a sua.
        self.fiscal.empresas_gerenciadas.set([self.empresa])
        self.outro.empresas_gerenciadas.set([self.empresa_outra])
        self.vinculo = VinculoDominio.objects.create(empresa=self.empresa, codigo_dominio='10001',
                                                     cnpj='11222333000181')

    def cliente(self, usuario):
        api = APIClient()
        api.force_authenticate(usuario)
        return api

    def conceder(self, usuario, *codigos):
        from django.contrib.auth.models import Permission

        for codigo in codigos:
            usuario.user_permissions.add(Permission.objects.get(codename=codigo, content_type__app_label='automacoes'))
        # has_perm guarda cache no objeto: recarrega.
        return Funcionario.objects.get(pk=usuario.pk)

    def solicitar_auditoria(self, usuario=None, **extra):
        usuario = usuario or self.fiscal
        corpo = {'tipo': 'FISCAL_PARAMETER_AUDIT', 'empresa_id': self.empresa.pk,
                 'parametros': {'effectiveDate': '2022-01', 'parameters': ['simplesRevenueLimitWarningPercentage']}}
        corpo.update(extra)
        return self.cliente(usuario).post('/api/automacoes/solicitacoes/', corpo, format='json')

    def solicitar_alteracao(self, usuario):
        corpo = {'tipo': 'FISCAL_PARAMETER_UPDATE', 'empresa_id': self.empresa.pk,
                 'parametros': {'effectiveDate': '2022-01',
                                'changes': {'simplesRevenueLimitWarningPercentage': 85}}}
        return self.cliente(usuario).post('/api/automacoes/solicitacoes/', corpo, format='json')

    def enviar_webhook(self, evento, segredo=SEGREDO, instante=None, event_id=None):
        corpo = json.dumps(evento).encode()
        return self.client.post(
            '/api/webhook/contech-agent/', data=corpo, content_type='application/json',
            HTTP_X_CONTECH_EVENT_ID=event_id or evento['id'], HTTP_X_CONTECH_EVENT_TYPE=evento['type'],
            HTTP_X_CONTECH_SIGNATURE=assinar(corpo, segredo, instante),
        )

    def solicitacao(self, resposta):
        return SolicitacaoAutomacao.objects.get(pk=resposta.json()['id'])
