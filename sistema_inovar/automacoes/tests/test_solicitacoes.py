"""Pedidos: vínculo, catálogo, permissões, isolamento, idempotência e indisponibilidade."""
import requests
from django.test import override_settings

from automacoes import estados, servico
from automacoes.models import ConfiguracaoIntegracao, SolicitacaoAutomacao, VinculoDominio
from empresas.models import Atividade

from .base import AutomacoesTestCase
from .contech_simulado import RespostaSimulada


class CriacaoTests(AutomacoesTestCase):
    def test_auditoria_cria_registro_local_e_tarefa_com_idempotency_key(self):
        resposta = self.solicitar_auditoria()
        self.assertEqual(resposta.status_code, 201, resposta.content)
        sol = self.solicitacao(resposta)
        chamada = self.contech.chamadas_de('POST', '/jobs')[0]
        self.assertEqual(chamada['headers']['Idempotency-Key'], str(sol.referencia))
        self.assertEqual(chamada['json']['externalReference'], str(sol.referencia))
        self.assertEqual(chamada['json']['executionMode'], 'READ_ONLY')
        self.assertEqual(chamada['json']['company'], {'externalId': str(self.empresa.pk), 'dominioCode': '10001',
                                                      'cnpj': '11222333000181'})
        self.assertEqual(chamada['json']['requestedBy'], 'fiscal-a')
        self.assertTrue(sol.job_id)
        self.assertEqual(sol.status, estados.QUEUED)
        self.assertEqual(sol.carteira, 'INOVAR ES')

    def test_escrita_usa_aprovacao_obrigatoria(self):
        admin = self.admin
        resposta = self.solicitar_alteracao(admin)
        self.assertEqual(resposta.status_code, 201, resposta.content)
        self.assertEqual(self.contech.chamadas_de('POST', '/jobs')[0]['json']['executionMode'], 'APPROVAL_REQUIRED')
        self.assertTrue(resposta.json()['exige_aprovacao'])

    def test_sem_vinculo_bloqueia(self):
        self.vinculo.delete()
        resposta = self.solicitar_auditoria()
        self.assertEqual(resposta.status_code, 422)
        self.assertIn('configure o vínculo com o Domínio', resposta.json()['erro'])
        self.assertFalse(SolicitacaoAutomacao.objects.exists())
        self.assertEqual(self.contech.chamadas_de('POST', '/jobs'), [])

    def test_vinculo_inativo_bloqueia(self):
        self.vinculo.status = VinculoDominio.STATUS_INATIVO
        self.vinculo.save()
        self.assertEqual(self.solicitar_auditoria().status_code, 422)

    def test_empresa_de_outro_funcionario_nao_pode(self):
        VinculoDominio.objects.create(empresa=self.empresa_outra, codigo_dominio='20002', cnpj='22333444000155')
        resposta = self.solicitar_auditoria(empresa_id=self.empresa_outra.pk)
        self.assertEqual(resposta.status_code, 404)
        self.assertFalse(SolicitacaoAutomacao.objects.exists())

    def test_escrita_exige_permissao_explicita(self):
        self.assertEqual(self.solicitar_alteracao(self.fiscal).status_code, 403)
        fiscal = self.conceder(self.fiscal, 'solicitar_escrita')
        self.assertEqual(self.solicitar_alteracao(fiscal).status_code, 201)

    def test_planejada_e_nao_validada_ficam_em_desenvolvimento(self):
        for tipo in ('ACCUMULATOR_CONFIGURATION', 'EXPERIMENTAL_NAO_VALIDADA'):
            resposta = self.solicitar_auditoria(tipo=tipo, parametros={})
            self.assertEqual(resposta.status_code, 422, tipo)
        catalogo = {i['tipo']: i for i in self.cliente(self.fiscal).get('/api/automacoes/catalogo/').json()['itens']}
        self.assertEqual(catalogo['ACCUMULATOR_CONFIGURATION']['situacao'], 'em_desenvolvimento')
        self.assertFalse(catalogo['EXPERIMENTAL_NAO_VALIDADA']['pode_solicitar'])
        self.assertTrue(catalogo['FISCAL_PARAMETER_AUDIT']['pode_solicitar'])
        self.assertFalse(catalogo['FISCAL_PARAMETER_UPDATE']['pode_solicitar'])  # fiscal sem escrita

    def test_administrador_libera_experimental_para_teste(self):
        resposta = self.cliente(self.admin).put('/api/automacoes/configuracao/',
                                                {'tipos_experimentais_liberados': ['EXPERIMENTAL_NAO_VALIDADA']},
                                                format='json')
        self.assertEqual(resposta.status_code, 200, resposta.content)
        resposta = self.solicitar_auditoria(tipo='EXPERIMENTAL_NAO_VALIDADA', parametros={})
        self.assertEqual(resposta.status_code, 201, resposta.content)
        self.assertTrue(resposta.json()['experimental'])

    def test_desabilitada_no_contech_nao_e_liberavel(self):
        ConfiguracaoIntegracao.objects.update_or_create(pk=1, defaults={
            'tipos_experimentais_liberados': ['ACCUMULATOR_CONFIGURATION']})
        self.assertEqual(self.solicitar_auditoria(tipo='ACCUMULATOR_CONFIGURATION', parametros={}).status_code, 422)

    def test_parametros_validados_pelo_schema_do_catalogo(self):
        resposta = self.solicitar_auditoria(parametros={'effectiveDate': '2022-13', 'parameters': []})
        self.assertEqual(resposta.status_code, 400)
        campos = {e['campo'] for e in resposta.json()['erros']}
        self.assertEqual(campos, {'effectiveDate', 'parameters'})
        resposta = self.solicitar_auditoria(parametros={'effectiveDate': '2022-01', 'parameters': ['x'],
                                                        'comando': 'rm -rf /'})
        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(self.contech.chamadas_de('POST', '/jobs'), [])

    def test_probe_dispensa_empresa(self):
        resposta = self.cliente(self.admin).post('/api/automacoes/solicitacoes/', {
            'tipo': 'DOMINIO_PROBE', 'parametros': {}}, format='json')
        self.assertEqual(resposta.status_code, 422)  # ainda não validada no Domínio
        ConfiguracaoIntegracao.objects.update_or_create(pk=1, defaults={'tipos_experimentais_liberados': ['DOMINIO_PROBE']})
        resposta = self.cliente(self.admin).post('/api/automacoes/solicitacoes/', {
            'tipo': 'DOMINIO_PROBE', 'parametros': {}}, format='json')
        self.assertEqual(resposta.status_code, 201, resposta.content)
        self.assertNotIn('company', self.contech.chamadas_de('POST', '/jobs')[0]['json'])

    @override_settings(CONTECH_AGENT_API_KEY='')
    def test_sem_chave_aparece_aguardando_liberacao(self):
        resposta = self.solicitar_auditoria()
        self.assertEqual(resposta.status_code, 503)
        self.assertIn('ainda não foi liberada', resposta.json()['erro'])
        self.assertEqual(self.cliente(self.fiscal).get('/api/automacoes/catalogo/').status_code, 503)


class IdempotenciaTests(AutomacoesTestCase):
    def test_contech_fora_do_ar_registra_e_reenvia_com_a_mesma_chave(self):
        self.contech.falhar('POST', '/jobs', requests.ConnectionError('caiu'))
        resposta = self.solicitar_auditoria()
        self.assertEqual(resposta.status_code, 201)
        self.assertIn('reenviado automaticamente', resposta.json()['aviso'])
        sol = self.solicitacao(resposta)
        self.assertEqual(sol.status, estados.ENVIANDO)
        self.assertIsNone(sol.job_id)

        servico.reconciliar()
        sol.refresh_from_db()
        self.assertTrue(sol.job_id)
        chaves = {c['headers']['Idempotency-Key'] for c in self.contech.chamadas_de('POST', '/jobs')}
        self.assertEqual(chaves, {str(sol.referencia)})

    def test_mesma_chave_devolve_a_mesma_tarefa(self):
        sol = self.solicitacao(self.solicitar_auditoria())
        job_original = sol.job_id
        servico.enviar(sol)  # reenvio (ex.: resposta perdida): replay
        sol.refresh_from_db()
        self.assertEqual(sol.job_id, job_original)
        self.assertEqual(len(self.contech.jobs), 1)

    def test_mesma_chave_com_outro_conteudo_e_conflito(self):
        sol = self.solicitacao(self.solicitar_auditoria())
        SolicitacaoAutomacao.objects.filter(pk=sol.pk).update(
            parametros={'effectiveDate': '2023-01', 'parameters': ['x']}, job_id=None, status=estados.ENVIANDO)
        sol.refresh_from_db()
        servico.enviar(sol)
        sol.refresh_from_db()
        self.assertEqual(sol.status, estados.ERRO_ENVIO)
        self.assertEqual(sol.erro_codigo, 'IDEMPOTENCY_CONFLICT')

    def test_recusa_422_vira_erro_de_envio_com_detalhe_so_para_admin(self):
        self.contech.falhar('POST', '/jobs', RespostaSimulada(422, {'error': {'code': 'JOB_REJECTED',
                                                                              'message': 'indisponível'}}))
        resposta = self.solicitar_auditoria()
        self.assertEqual(resposta.status_code, 422)
        self.assertNotIn('tecnico', resposta.json())
        self.contech.falhar('POST', '/jobs', RespostaSimulada(422, {'error': {'code': 'JOB_REJECTED',
                                                                              'message': 'indisponível'}}))
        resposta = self.solicitar_auditoria(usuario=self.admin)
        self.assertEqual(resposta.json()['tecnico']['codigo'], 'JOB_REJECTED')

    def test_chave_invalida_tem_mensagem_propria(self):
        self.contech.falhar('POST', '/jobs', RespostaSimulada(401, {'error': {'code': 'UNAUTHORIZED', 'message': 'x'}}))
        resposta = self.solicitar_auditoria()
        self.assertIn('não está autorizado', resposta.json()['erro'])


class IsolamentoTests(AutomacoesTestCase):
    def test_funcionario_so_ve_pedidos_das_suas_empresas(self):
        sol = self.solicitacao(self.solicitar_auditoria())
        outro = self.cliente(self.outro)
        self.assertEqual(outro.get('/api/automacoes/solicitacoes/').json()['count'], 0)
        self.assertEqual(outro.get(f'/api/automacoes/solicitacoes/{sol.pk}/').status_code, 404)
        self.assertEqual(outro.post(f'/api/automacoes/solicitacoes/{sol.pk}/cancelar/').status_code, 404)
        self.assertEqual(self.cliente(self.fiscal).get('/api/automacoes/solicitacoes/').json()['count'], 1)
        self.assertEqual(self.cliente(self.admin).get('/api/automacoes/solicitacoes/').json()['count'], 1)

    def test_painel_conta_so_o_que_e_visivel(self):
        self.solicitar_auditoria()
        self.assertEqual(self.cliente(self.outro).get('/api/automacoes/painel/').json()['indicadores']['total'], 0)
        self.assertEqual(self.cliente(self.fiscal).get('/api/automacoes/painel/').json()['indicadores']['total'], 1)

    def test_evidencia_confere_acesso_e_tarefa(self):
        sol = self.solicitacao(self.solicitar_auditoria())
        self.contech.evidencias[sol.job_id] = {'evd-1': (b'\x89PNG', 'image/png')}
        url = f'/api/automacoes/solicitacoes/{sol.pk}/evidencias/evd-1/'
        resposta = self.cliente(self.fiscal).get(url)
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta['Content-Type'], 'image/png')
        self.assertEqual(resposta['X-Content-Type-Options'], 'nosniff')
        self.assertEqual(self.cliente(self.outro).get(url).status_code, 404)
        # evidência de outra tarefa (troca de ids)
        self.contech.evidencias['job-alheio'] = {'evd-2': (b'x', 'image/png')}
        self.assertEqual(self.cliente(self.fiscal).get(
            f'/api/automacoes/solicitacoes/{sol.pk}/evidencias/evd-2/').status_code, 404)

    def test_evidencia_exige_permissao(self):
        sol = self.solicitacao(self.solicitar_auditoria())
        self.outro.cargo = 'pessoal'
        self.outro.save()
        self.outro.empresas_gerenciadas.set([self.empresa])
        self.assertEqual(self.cliente(self.outro).get(
            f'/api/automacoes/solicitacoes/{sol.pk}/evidencias/x/').status_code, 403)

    def test_vinculo_so_com_permissao_e_cnpj_do_cadastro(self):
        url = f'/api/automacoes/empresas/{self.empresa.pk}/vinculo/'
        self.assertEqual(self.cliente(self.fiscal).put(url, {'codigo_dominio': '123'}, format='json').status_code, 403)
        admin = self.cliente(self.admin)
        self.assertEqual(admin.put(url, {'codigo_dominio': '12a'}, format='json').status_code, 400)
        self.assertEqual(admin.put(url, {'codigo_dominio': '123', 'cnpj': '99999999000199'},
                                   format='json').status_code, 400)
        resposta = admin.put(url, {'codigo_dominio': '123'}, format='json')
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.json()['vinculo']['codigo_dominio'], '123')
        self.assertEqual(self.cliente(self.outro).get(url).status_code, 404)


class IndisponibilidadeTests(AutomacoesTestCase):
    def test_historico_funciona_com_contech_fora_do_ar(self):
        sol = self.solicitacao(self.solicitar_auditoria())
        self.contech.fora_do_ar = True
        api = self.cliente(self.fiscal)
        self.assertEqual(api.get('/api/automacoes/solicitacoes/').status_code, 200)
        detalhe = api.get(f'/api/automacoes/solicitacoes/{sol.pk}/')
        self.assertEqual(detalhe.status_code, 200)
        self.assertFalse(detalhe.json()['contech_disponivel'])
        situacao = api.get('/api/automacoes/situacao/').json()
        self.assertFalse(situacao['disponivel'])
        self.assertIn('indisponível', situacao['mensagem'])


class TarefaInternaTests(AutomacoesTestCase):
    def test_vincula_tarefa_e_nao_conclui_sozinha(self):
        atividade = Atividade.objects.create(titulo='Conferir parâmetros', empresa=self.empresa,
                                             responsavel=self.fiscal, autor=self.fiscal)
        sol = self.solicitacao(self.solicitar_auditoria(atividade_id=atividade.pk))
        atividade.refresh_from_db()
        self.assertEqual(sol.atividade_id, atividade.pk)
        self.assertEqual(atividade.estado, 'em_andamento')
        self.contech.emitir(sol.job_id, 'job.started', 'RUNNING')
        self.contech.concluir(sol.job_id, {'company': {'dominioCode': '10001'}, 'readings': {}, 'divergences': []})
        servico.sincronizar_solicitacao(sol, forcar=True)
        atividade.refresh_from_db()
        self.assertEqual(atividade.estado, 'em_andamento')

    def test_tarefa_de_outro_funcionario_nao_vincula(self):
        atividade = Atividade.objects.create(titulo='Privada', empresa=self.empresa, responsavel=self.outro,
                                             autor=self.outro)
        self.assertEqual(self.solicitar_auditoria(atividade_id=atividade.pk).status_code, 404)
