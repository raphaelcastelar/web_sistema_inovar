"""Cliente HTTP do Contech: timeouts, erros, 429 e retentativas (com o CONTECH SIMULADO)."""
import requests
from django.test import SimpleTestCase, override_settings

from automacoes.contech import cliente

from .contech_simulado import RespostaSimulada, contech_simulado


class ClienteContechTests(SimpleTestCase):
    def test_get_repete_em_timeout_e_desiste_com_indisponivel(self):
        with contech_simulado() as contech:
            contech.falhar('GET', '/automations', requests.Timeout('lento'), vezes=3)
            with self.assertRaises(cliente.ContechIndisponivel):
                cliente.catalogo()
            self.assertEqual(len(contech.chamadas_de('GET', '/automations')), 3)
            self.assertTrue(all(c['timeout'] == 15 for c in contech.chamadas))

    def test_disjuntor_evita_novas_esperas_e_health_continua_consultando(self):
        with contech_simulado() as contech:
            contech.fora_do_ar = True
            with self.assertRaises(cliente.ContechIndisponivel):
                cliente.job('x')
            total = len(contech.chamadas)
            with self.assertRaises(cliente.ContechIndisponivel):
                cliente.catalogo()
            self.assertEqual(len(contech.chamadas), total)  # falhou sem chamar
            contech.fora_do_ar = False
            self.assertEqual(cliente.health()['status'], 'ok')  # fecha o disjuntor
            self.assertTrue(cliente.catalogo())

    def test_get_recupera_depois_de_uma_falha(self):
        with contech_simulado() as contech:
            contech.falhar('GET', '/automations', requests.ConnectionError('caiu'))
            self.assertTrue(cliente.catalogo())
            self.assertEqual(len(contech.chamadas_de('GET', '/automations')), 2)

    def test_post_nunca_e_repetido_pelo_cliente(self):
        with contech_simulado() as contech:
            contech.falhar('POST', '/jobs', requests.Timeout('lento'))
            with self.assertRaises(cliente.ContechIndisponivel):
                cliente.criar_job({'automationType': 'DOMINIO_PROBE'}, 'chave-1')
            self.assertEqual(len(contech.chamadas_de('POST', '/jobs')), 1)

    def test_429_respeita_retry_after_curto(self):
        with contech_simulado() as contech:
            contech.falhar('GET', '/automations', RespostaSimulada(429, {'error': {'code': 'RATE_LIMITED',
                                                                                   'message': 'devagar'}},
                                                                   headers={'Retry-After': '1'}))
            self.assertTrue(cliente.catalogo())

    def test_429_com_retry_after_longo_desiste(self):
        with contech_simulado() as contech:
            contech.falhar('GET', '/automations', RespostaSimulada(429, {}, headers={'Retry-After': '120'}))
            with self.assertRaises(cliente.ContechLimite) as ctx:
                cliente.catalogo()
            self.assertEqual(ctx.exception.retry_after, 120)
            self.assertEqual(len(contech.chamadas_de('GET', '/automations')), 1)

    def test_erros_sao_classificados(self):
        with contech_simulado() as contech:
            contech.falhar('GET', '/jobs/x', RespostaSimulada(403, {'error': {'code': 'FORBIDDEN', 'message': 'escopo'}}))
            with self.assertRaises(cliente.ContechAutenticacao):
                cliente.job('x')
            with self.assertRaises(cliente.ContechNaoEncontrado):
                cliente.job('inexistente')
            contech.falhar('POST', '/jobs', RespostaSimulada(
                422, {'detail': [{'loc': ['body', 'parameters', 'effectiveDate'], 'msg': 'formato inválido'}]}))
            with self.assertRaises(cliente.ContechValidacao) as ctx:
                cliente.criar_job({'automationType': 'X'}, 'k')
            self.assertEqual(ctx.exception.detalhes['campos'][0]['campo'], 'parameters.effectiveDate')
            contech.falhar('GET', '/automations', RespostaSimulada(400, {'error': {
                'code': 'BUDGET_EXCEEDED', 'message': 'limite', 'details': {}}}))
            with self.assertRaises(cliente.ContechErro) as ctx:
                cliente.catalogo()
            self.assertEqual(ctx.exception.codigo, 'BUDGET_EXCEEDED')

    def test_resposta_invalida_e_detectada(self):
        with contech_simulado() as contech:
            contech.falhar('GET', '/automations', RespostaSimulada(200, {'sem_items': True}))
            with self.assertRaises(cliente.ContechRespostaInvalida):
                cliente.catalogo()

    def test_cabecalhos_e_logs_sem_a_chave(self):
        with contech_simulado() as contech, self.assertLogs('automacoes.contech.cliente', level='INFO') as logs:
            cliente.catalogo()
        chamada = contech.chamadas[-1]
        self.assertTrue(chamada['headers']['X-Correlation-Id'].startswith('inovar-'))
        self.assertEqual(chamada['headers']['Authorization'], 'Bearer ctk_teste_segredo')
        self.assertFalse(any('ctk_' in linha for linha in logs.output))
        self.assertTrue(any('cid=cid-simulado' in linha for linha in logs.output))

    def test_content_type_em_minusculas_da_evidencia(self):
        # O Contech (uvicorn) envia os nomes dos cabeçalhos em minúsculas.
        with contech_simulado() as contech:
            contech.falhar('GET', '/jobs/j1/evidence/e1', RespostaSimulada(
                200, None, headers={'content-type': 'image/png'}, content=b'\x89PNG'))
            conteudo, mime = cliente.arquivo_evidencia('j1', 'e1')
        self.assertEqual(conteudo, b'\x89PNG')
        self.assertEqual(mime, 'image/png')

    def test_idempotent_replay_em_minusculas_e_detectado(self):
        with contech_simulado() as contech:
            contech.falhar('POST', '/jobs', RespostaSimulada(
                200, {'jobId': 'j1', 'status': 'QUEUED'}, headers={'idempotent-replay': 'true'}))
            dados, replay, _cid = cliente.criar_job({'automationType': 'DOMINIO_PROBE'}, 'chave-1')
        self.assertEqual(dados['jobId'], 'j1')
        self.assertTrue(replay)

    def test_health_nao_envia_chave(self):
        with contech_simulado() as contech:
            self.assertEqual(cliente.health()['status'], 'ok')
            self.assertNotIn('Authorization', contech.chamadas[-1]['headers'])

    @override_settings(CONTECH_AGENT_ENABLED=False)
    def test_desativado_nao_chama(self):
        with contech_simulado() as contech:
            with self.assertRaises(cliente.ContechNaoConfigurado):
                cliente.catalogo()
            self.assertEqual(contech.chamadas, [])
