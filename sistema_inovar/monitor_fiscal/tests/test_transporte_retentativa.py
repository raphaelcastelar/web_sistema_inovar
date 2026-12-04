from http.client import RemoteDisconnected
from types import SimpleNamespace
from unittest import mock

import requests
from django.test import SimpleTestCase
from urllib3.exceptions import ProtocolError

from monitor_fiscal.clientes import transporte
from monitor_fiscal.clientes.transporte import ComunicacaoError, TransporteMTLS
from monitor_fiscal.seguranca import criptografar

from . import utils

URL = 'https://adn.nfse.gov.br/contribuintes/DFe/0'


def _desconexao():
    """Mesma cadeia que o requests gera quando o ADN fecha a conexão sem responder."""
    causa = RemoteDisconnected('Remote end closed connection without response')
    erro = ProtocolError('Connection aborted.', causa)
    erro.__context__ = causa
    return requests.exceptions.ConnectionError(erro)


def _ok():
    resposta = requests.Response()
    resposta.status_code = 200
    resposta._content = b'{}'
    return resposta


@mock.patch.object(transporte.time, 'sleep')
class RetentativaTests(SimpleTestCase):
    def setUp(self):
        pfx, _ = utils.gerar_pfx('11222333000181')
        self.certificado = SimpleNamespace(arquivo_cifrado=criptografar(pfx), senha_cifrada=criptografar(b'1234'))

    def _executar(self, efeitos, metodo='get'):
        with mock.patch.object(requests.Session, 'request', side_effect=efeitos) as req:
            cliente = TransporteMTLS(self.certificado)
            try:
                if metodo == 'get':
                    resultado = cliente.get(URL)
                else:
                    resultado = cliente.post(URL, b'<x/>', {})
            except ComunicacaoError as exc:
                resultado = exc
        return resultado, req.call_count

    def test_get_repete_quando_conexao_cai_sem_resposta(self, sleep):
        resultado, chamadas = self._executar([_desconexao(), _ok()])
        self.assertEqual(resultado.status, 200)
        self.assertEqual(chamadas, 2)
        sleep.assert_called_once()

    def test_get_desiste_apos_limite_de_tentativas(self, sleep):
        resultado, chamadas = self._executar([_desconexao()] * 5)
        self.assertIsInstance(resultado, ComunicacaoError)
        self.assertIn('encerrou a conexão sem responder', str(resultado))
        self.assertEqual(chamadas, 1 + transporte.TENTATIVAS_EXTRAS_GET)

    def test_post_nunca_repete(self, sleep):
        resultado, chamadas = self._executar([_desconexao(), _ok()], metodo='post')
        self.assertIsInstance(resultado, ComunicacaoError)
        self.assertEqual(chamadas, 1)
        sleep.assert_not_called()

    def test_nao_repete_timeout_nem_tls(self, sleep):
        for erro in (requests.exceptions.ConnectTimeout('lento'), requests.exceptions.SSLError('tls')):
            with self.subTest(erro=type(erro).__name__):
                resultado, chamadas = self._executar([erro, _ok()])
                self.assertIsInstance(resultado, ComunicacaoError)
                self.assertEqual(chamadas, 1)

    def test_nao_repete_outras_falhas_de_conexao(self, sleep):
        resultado, chamadas = self._executar([requests.exceptions.ConnectionError('Name or service not known'), _ok()])
        self.assertIsInstance(resultado, ComunicacaoError)
        self.assertEqual(chamadas, 1)
