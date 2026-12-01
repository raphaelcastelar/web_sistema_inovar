from datetime import date, timedelta
from unittest import mock

from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from monitor_fiscal import constantes as c
from monitor_fiscal import integracao_dominio as servico
from monitor_fiscal.clientes import dominio as api
from monitor_fiscal.models import AlertaFiscal, DocumentoFiscal, EnvioDominio, IntegracaoDominio, TokenDominio
from monitor_fiscal.seguranca import descriptografar

from . import utils
from .base import MonitorFiscalTestCase

CREDENCIAIS = dict(DOMINIO_CLIENT_ID='id-parceiro', DOMINIO_CLIENT_SECRET='segredo', DOMINIO_AMBIENTES_DOCUMENTO=[1])
XML = '<nfeProc><NFe/></nfeProc>'


class Resposta:
    def __init__(self, status, corpo):
        self.status_code = status
        self._corpo = corpo
        self.text = str(corpo)

    def json(self):
        return self._corpo


class Base(MonitorFiscalTestCase):
    def setUp(self):
        super().setUp()
        self.integracao = servico.salvar_configuracao(self.empresa, {'chave': 'CHAVE-ONVIO-1234'}, self.admin)

    def doc(self, numero, **extra):
        dados = dict(
            empresa=self.empresa, tipo_documento=c.TIPO_NFE, chave=utils.chave(numero=numero), numero=str(numero),
            ambiente=c.PRODUCAO, situacao_xml='completo', xml_completo=XML, classificacao='entrada',
            situacao_fiscal='autorizado', data_emissao=timezone.now(),
        )
        dados.update(extra)
        return DocumentoFiscal.objects.create(**dados)


class ConfiguracaoTests(Base):
    def test_chave_fica_cifrada_e_so_final_visivel(self):
        self.assertNotIn(b'CHAVE-ONVIO', bytes(self.integracao.chave_cifrada))
        self.assertEqual(descriptografar(self.integracao.chave_cifrada).decode(), 'CHAVE-ONVIO-1234')
        self.assertEqual(self.integracao.chave_final, '1234')
        self.assertEqual(self.integracao.situacao, 'pendente')

    def test_atualizar_sem_chave_mantem_chave(self):
        servico.salvar_configuracao(self.empresa, {'envio_automatico': True}, self.admin)
        self.integracao.refresh_from_db()
        self.assertTrue(self.integracao.envio_automatico)
        self.assertEqual(descriptografar(self.integracao.chave_cifrada).decode(), 'CHAVE-ONVIO-1234')

    def test_classificacao_invalida(self):
        with self.assertRaises(servico.ConfiguracaoInvalidaError):
            servico.salvar_configuracao(self.empresa, {'classificacoes': ['outros']}, self.admin)


class ElegibilidadeTests(Base):
    def test_regras(self):
        casos = {
            'homologação': self.doc(1, ambiente=c.HOMOLOGACAO),
            'resumo': self.doc(2, situacao_xml='resumo', xml_completo=''),
            'MDF-e': self.doc(3, tipo_documento=c.TIPO_MDFE),
            'saída': self.doc(4, classificacao='saida'),
            'antes da data inicial': self.doc(5, data_emissao=timezone.now() - timedelta(days=60)),
        }
        self.integracao.data_inicial = date.today() - timedelta(days=30)
        for nome, doc in casos.items():
            with self.subTest(nome):
                self.assertIsNotNone(servico.motivo_inelegivel(doc, self.integracao))
        self.assertIsNone(servico.motivo_inelegivel(self.doc(6), self.integracao))

    def test_enfileirar_ignora_duplicado_e_armazenado(self):
        doc = self.doc(10)
        self.assertEqual(servico.enfileirar([doc])['enfileirados'], 1)
        self.assertEqual(servico.enfileirar([doc])['ignorados'][0]['motivo'],
                         'Já está na fila ou aguardando confirmação.')
        EnvioDominio.objects.filter(documento=doc).update(situacao='armazenado')
        self.assertEqual(servico.enfileirar([doc])['enfileirados'], 0)
        self.assertEqual(servico.enfileirar([doc], reenviar=True)['enfileirados'], 1)

    def test_automatico_respeita_configuracao(self):
        self.doc(20)
        self.doc(21, classificacao='saida')
        self.assertEqual(servico.enfileirar_automatico(), 0)  # envio automático desligado
        servico.salvar_configuracao(self.empresa, {'envio_automatico': True}, self.admin)
        self.assertEqual(servico.enfileirar_automatico(), 1)
        self.assertEqual(servico.enfileirar_automatico(), 0)


@override_settings(**CREDENCIAIS)
class EnvioTests(Base):
    def _requests(self, respostas):
        """Simula a API: cada chamada consome a próxima resposta da lista."""
        fila = list(respostas)
        chamadas = []

        def fake(metodo, url, **kwargs):
            chamadas.append((metodo, url, kwargs))
            item = fila.pop(0)
            if isinstance(item, Exception):
                raise item
            return item
        return mock.patch.object(api.requests, 'request', side_effect=fake), chamadas

    def test_fluxo_completo_ate_armazenado(self):
        doc = self.doc(30)
        servico.enfileirar([doc])
        patch, chamadas = self._requests([
            Resposta(200, {'access_token': 'tok', 'expires_in': 86400}),
            Resposta(200, {'accountingOfficeName': 'INOVAR', 'clientFederalId': '11222333000181'}),
            Resposta(200, {'integrationKey': 'INT-KEY'}),
            Resposta(201, {'id': 'lote-1', 'status': {'code': 'PROCESSING'}}),
            Resposta(200, {'id': 'lote-1', 'status': {'code': 'PROCESSED'}}),
        ])
        with patch:
            self.assertEqual(servico.processar_fila(), {'enviado': 1})
            envio = EnvioDominio.objects.get(documento=doc)
            self.assertEqual(envio.identificador_lote, 'lote-1')
            envio.proxima_tentativa = timezone.now()
            envio.save()
            self.assertEqual(servico.consultar_enviados(), {'armazenado': 1})
        envio.refresh_from_db()
        self.assertEqual(envio.situacao, 'armazenado')
        self.integracao.refresh_from_db()
        self.assertEqual(self.integracao.situacao, 'ativa')
        # chave do cliente na ativação, chave de integração no envio, token reaproveitado
        self.assertEqual(chamadas[0][2]['data']['audience'], '409f91f6-dc17-44c8-a5d8-e0a1bafd8b67')
        self.assertEqual(chamadas[1][0], 'GET')  # activation/info
        self.assertEqual(chamadas[2][2]['headers']['x-integration-key'], 'CHAVE-ONVIO-1234')
        self.assertEqual(chamadas[3][2]['headers']['x-integration-key'], 'INT-KEY')
        self.assertEqual(chamadas[4][2]['headers']['Authorization'], 'Bearer tok')
        self.assertEqual(sum(1 for ch in chamadas if 'oauth' in ch[1]), 1)
        self.assertNotIn(b'tok', bytes(TokenDominio.objects.get().token_cifrado))

    def test_falha_de_rede_reagenda(self):
        doc = self.doc(31)
        servico.enfileirar([doc])
        patch, _ = self._requests([
            Resposta(200, {'access_token': 'tok'}),
            Resposta(200, {}),
            Resposta(200, {'integrationKey': 'INT-KEY'}),
            Resposta(503, {'message': 'indisponível'}),
        ])
        with patch:
            self.assertEqual(servico.processar_fila(), {'reagendado': 1})
        envio = EnvioDominio.objects.get(documento=doc)
        self.assertEqual((envio.situacao, envio.tentativas), ('pendente', 1))
        self.assertGreater(envio.proxima_tentativa, timezone.now())

    def test_recusa_do_xml_vira_erro_com_alerta(self):
        doc = self.doc(32)
        servico.enfileirar([doc])
        patch, _ = self._requests([
            Resposta(200, {'access_token': 'tok'}),
            Resposta(200, {}),
            Resposta(200, {'integrationKey': 'INT-KEY'}),
            Resposta(400, {'message': 'Empresa não encontrada na Domínio'}),
        ])
        with patch:
            self.assertEqual(servico.processar_fila(), {'erro': 1})
        envio = EnvioDominio.objects.get(documento=doc)
        self.assertEqual(envio.situacao, 'erro')
        self.assertIn('Empresa não encontrada', envio.mensagem)
        self.assertTrue(AlertaFiscal.objects.filter(tipo='falha_dominio', documento=doc).exists())

    def test_chave_invalida_segura_a_fila_e_alerta(self):
        docs = [self.doc(33), self.doc(34)]
        servico.enfileirar(docs)
        patch, chamadas = self._requests([
            Resposta(200, {'access_token': 'tok'}),
            Resposta(401, {'message': 'Chave inválida'}),
        ])
        with patch:
            self.assertEqual(servico.processar_fila(), {'aguardando_chave': 2})
        self.assertEqual(len(chamadas), 2)  # uma única tentativa de ativação para a empresa
        self.integracao.refresh_from_db()
        self.assertEqual(self.integracao.situacao, 'erro')
        self.assertEqual(EnvioDominio.objects.filter(situacao='pendente').count(), 2)
        self.assertTrue(AlertaFiscal.objects.filter(tipo='falha_dominio', documento__isnull=True).exists())

    def test_chave_de_outro_cnpj_e_recusada(self):
        patch, chamadas = self._requests([
            Resposta(200, {'access_token': 'tok'}),
            Resposta(200, {'client': {'cnpj': '99.888.777/0001-00', 'name': 'OUTRA'}}),
        ])
        with patch:
            ok, mensagem = servico.validar_chave(self.integracao)
        self.assertFalse(ok)
        self.assertIn('99888777000100', mensagem)
        self.assertEqual(len(chamadas), 2)  # não chegou a ativar
        self.integracao.refresh_from_db()
        self.assertEqual(self.integracao.situacao, 'erro')

    def test_sem_credenciais_rotina_nao_faz_nada(self):
        with override_settings(DOMINIO_CLIENT_ID=''):
            self.assertEqual(servico.executar_rotina(), {'configurado': False})


class InterpretacaoTests(MonitorFiscalTestCase):
    def test_variacoes(self):
        self.assertEqual(api.interpretar_situacao({'status': 'PROCESSED'})[0], api.SITUACAO_ARMAZENADO)
        self.assertEqual(api.interpretar_situacao({'status': {'code': 'ERROR', 'message': 'x'}}),
                         (api.SITUACAO_ERRO, 'x'))
        self.assertEqual(api.interpretar_situacao({'filesExpanded': [{'status': 'stored'}]})[0],
                         api.SITUACAO_ARMAZENADO)
        self.assertEqual(api.interpretar_situacao({'status': 'algo novo'})[0], api.SITUACAO_PROCESSANDO)


class ApiTests(Base):
    def setUp(self):
        super().setUp()
        self.client = APIClient()
        self.client.force_authenticate(self.admin)

    def test_painel_e_documentos(self):
        doc = self.doc(40)
        resposta = self.client.post('/api/monitor-fiscal/dominio/enviar/', {'documentos': [doc.pk]}, format='json')
        self.assertEqual(resposta.status_code, 200, resposta.content)
        self.assertEqual(resposta.data['enfileirados'], 1)
        painel = self.client.get('/api/monitor-fiscal/dominio/').data
        self.assertEqual(painel['totais'], {'pendente': 1})
        self.assertNotIn('chave_cifrada', painel['empresas'][0])
        lista = self.client.get('/api/monitor-fiscal/documentos/', {'ambiente': 1, 'dominio': 'pendente'}).data
        self.assertEqual(lista['results'][0]['dominio']['situacao'], 'pendente')
        conc = self.client.get('/api/monitor-fiscal/dominio/conciliacao/').data['linhas'][0]
        self.assertEqual((conc['capturados'], conc['na_fila']), (1, 1))

    def test_configuracao_pela_api_nao_devolve_chave(self):
        resposta = self.client.put(f'/api/monitor-fiscal/dominio/empresas/{self.empresa.pk}/',
                                   {'chave': 'OUTRA-CHAVE-9999', 'data_inicial': '2026-12-01'}, format='json')
        self.assertEqual(resposta.status_code, 200, resposta.content)
        self.assertEqual(resposta.data['chave_final'], '9999')
        self.assertNotIn('OUTRA-CHAVE', str(resposta.data))
