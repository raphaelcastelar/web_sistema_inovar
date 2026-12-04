"""Webhooks, ordem de eventos, reconciliação, aprovações, cancelamento e REQUIRES_REVIEW."""
import time

from automacoes import estados, servico
from automacoes.models import DecisaoAprovacao, EventoWebhook, SolicitacaoAutomacao
from empresas.models import Notificacao

from .base import AutomacoesTestCase


class WebhookTests(AutomacoesTestCase):
    def setUp(self):
        super().setUp()
        self.sol = self.solicitacao(self.solicitar_auditoria())

    def _evento(self, tipo, status, dados=None):
        return self.contech.como_webhook(self.contech.emitir(self.sol.job_id, tipo, status, dados))

    def test_assinatura_valida_e_processado(self):
        resposta = self.enviar_webhook(self._evento('job.started', 'RUNNING'))
        self.assertEqual(resposta.status_code, 202)
        self.sol.refresh_from_db()
        self.assertEqual(self.sol.status, estados.RUNNING)
        self.assertIsNotNone(self.sol.iniciada_em)
        self.assertEqual(EventoWebhook.objects.get().status, 'processado')

    def test_assinatura_invalida_e_recusada(self):
        resposta = self.enviar_webhook(self._evento('job.started', 'RUNNING'), segredo='outro')
        self.assertEqual(resposta.status_code, 401)
        self.sol.refresh_from_db()
        self.assertEqual(self.sol.status, estados.QUEUED)
        self.assertFalse(EventoWebhook.objects.exists())

    def test_timestamp_vencido_e_recusado(self):
        resposta = self.enviar_webhook(self._evento('job.started', 'RUNNING'), instante=int(time.time()) - 301)
        self.assertEqual(resposta.status_code, 401)
        self.assertEqual(resposta.json()['erro'], 'assinatura vencida')

    def test_evento_duplicado_e_processado_uma_vez(self):
        evento = self._evento('job.started', 'RUNNING')
        self.assertEqual(self.enviar_webhook(evento).status_code, 202)
        resposta = self.enviar_webhook(evento)
        self.assertEqual(resposta.status_code, 200)
        self.assertTrue(resposta.json()['duplicado'])
        self.assertEqual(EventoWebhook.objects.count(), 1)
        self.assertEqual(Notificacao.objects.filter(mensagem__contains='começou').count(), 1)

    def test_sequence_fora_de_ordem_nao_sobrescreve(self):
        iniciado = self._evento('job.started', 'RUNNING')
        concluido = self._evento('job.completed', 'COMPLETED')
        self.contech.jobs[self.sol.job_id]['result'] = {'readings': {}, 'divergences': []}
        self.assertEqual(self.enviar_webhook(concluido).status_code, 202)
        self.assertEqual(self.enviar_webhook(iniciado).status_code, 202)
        self.sol.refresh_from_db()
        self.assertEqual(self.sol.status, estados.COMPLETED)
        self.assertEqual(EventoWebhook.objects.get(event_id=iniciado['id']).status, 'ignorado')

    def test_tarefa_desconhecida_ou_referencia_trocada_e_ignorada(self):
        evento = self._evento('job.started', 'RUNNING')
        evento['externalReference'] = 'outra-referencia'
        self.assertEqual(self.enviar_webhook(evento).status_code, 202)
        self.sol.refresh_from_db()
        self.assertEqual(self.sol.status, estados.QUEUED)
        self.assertEqual(EventoWebhook.objects.get().motivo, 'externalReference não confere')

        evento = dict(evento, id='ev-x', jobId='job-inexistente')
        self.assertEqual(self.enviar_webhook(evento).status_code, 202)
        self.assertEqual(EventoWebhook.objects.get(event_id='ev-x').status, 'ignorado')

    def test_id_do_cabecalho_deve_conferir_com_o_corpo(self):
        evento = self._evento('job.started', 'RUNNING')
        self.assertEqual(self.enviar_webhook(evento, event_id='outro-id').status_code, 400)


class ReconciliacaoTests(AutomacoesTestCase):
    def test_sem_webhook_a_reconciliacao_recupera_o_estado_e_o_resultado(self):
        sol = self.solicitacao(self.solicitar_auditoria())
        self.contech.emitir(sol.job_id, 'job.waiting_session', 'WAITING_SESSION')
        self.contech.emitir(sol.job_id, 'job.started', 'RUNNING')
        self.contech.emitir(sol.job_id, 'job.progress', 'RUNNING', {'progress': 10, 'message': 'lendo'})
        self.contech.emitir(sol.job_id, 'job.progress', 'RUNNING', {'progress': 60, 'message': 'lendo'})
        self.contech.concluir(sol.job_id, {'company': {'dominioCode': '10001'}, 'readings': {'a': {}},
                                           'divergences': [{'parameter': 'a', 'expected': '80', 'found': '70'}]})
        servico.reconciliar()
        sol.refresh_from_db()
        self.assertEqual(sol.status, estados.COMPLETED)
        self.assertTrue(sol.resultado_obtido)
        self.assertEqual(sol.divergencias, 1)
        self.assertTrue(sol.progresso_variou)
        self.vinculo.refresh_from_db()
        self.assertIsNotNone(self.vinculo.ultima_validacao)
        self.assertEqual(self.vinculo.validado_por_solicitacao_id, sol.pk)

    def test_aguardando_conexao_notifica_uma_vez(self):
        sol = self.solicitacao(self.solicitar_auditoria())
        self.contech.emitir(sol.job_id, 'job.waiting_session', 'WAITING_SESSION')
        self.contech.emitir(sol.job_id, 'job.queued', 'QUEUED')
        self.contech.emitir(sol.job_id, 'job.authentication_required', 'WAITING_AUTHENTICATION',
                            {'reason': 'tela de autenticação visível'})
        servico.sincronizar_solicitacao(sol, forcar=True)
        sol.refresh_from_db()
        self.assertEqual(Notificacao.objects.filter(destinatario=self.fiscal,
                                                    mensagem__contains='aguarda a conexão').count(), 1)
        self.assertEqual(sol.mensagem, '')  # não expõe "login" ao funcionário
        detalhe = self.cliente(self.fiscal).get(f'/api/automacoes/solicitacoes/{sol.pk}/').json()
        self.assertEqual(detalhe['status_rotulo'], 'Aguardando conexão com o Domínio')
        self.assertIsNone(detalhe['progresso'])

    def test_falha_traduz_o_codigo(self):
        sol = self.solicitacao(self.solicitar_auditoria())
        self.contech.falhar_job(sol.job_id, 'WRONG_COMPANY')
        servico.sincronizar_solicitacao(sol, forcar=True)
        sol.refresh_from_db()
        self.assertEqual(sol.status, estados.FAILED)
        self.assertIn('empresa aberta no Domínio', sol.erro_mensagem)
        self.assertTrue(Notificacao.objects.filter(mensagem__contains='falhou').exists())


class AprovacaoTests(AutomacoesTestCase):
    def setUp(self):
        super().setUp()
        self.aprovador = self.conceder(self.fiscal, 'solicitar_escrita', 'aprovar_alteracoes')
        self.sol = self.solicitacao(self.solicitar_alteracao(self.aprovador))
        self.contech.emitir(self.sol.job_id, 'job.started', 'RUNNING')
        self.contech.propor(self.sol.job_id)
        servico.sincronizar_solicitacao(self.sol, forcar=True)
        self.sol.refresh_from_db()

    def _decidir(self, acao='aprovar', usuario=None, **corpo):
        dados = {'approval_id': self.sol.approval_id, 'proposal_hash': self.sol.proposal_hash, **corpo}
        return self.cliente(usuario or self.aprovador).post(
            f'/api/automacoes/solicitacoes/{self.sol.pk}/{acao}/', dados, format='json')

    def test_proposta_fica_disponivel_e_notifica(self):
        self.assertTrue(self.sol.aprovacao_pendente)
        lista = self.cliente(self.aprovador).get('/api/automacoes/solicitacoes/?grupo=aprovacao').json()['results']
        proposta = lista[0]['proposta']
        self.assertEqual(proposta['alteracoes'], [{'parametro': 'simplesRevenueLimitWarningPercentage',
                                                   'rotulo': 'Percentual de aviso', 'de': '80', 'para': '85'}])
        self.assertEqual(proposta['periodo_exibido'], '01/2022')
        self.assertEqual(proposta['evidencia_antes'], 'evd-antes')
        self.assertTrue(Notificacao.objects.filter(destinatario=self.admin, mensagem__contains='aguarda aprovação').exists())

    def test_aprovar_envia_exatamente_o_hash_exibido(self):
        resposta = self._decidir()
        self.assertEqual(resposta.status_code, 200, resposta.content)
        chamada = self.contech.chamadas_de('POST', f'/jobs/{self.sol.job_id}/approve')[0]
        self.assertEqual(chamada['json']['proposalHash'], self.sol.proposal_hash)
        self.assertEqual(chamada['json']['approvalId'], self.sol.approval_id)
        self.assertEqual(chamada['json']['decidedBy'], 'fiscal-a')
        decisao = DecisaoAprovacao.objects.get()
        self.assertEqual((decisao.decisao, decisao.resultado), ('aprovar', 'aceita'))
        self.assertEqual(decisao.alteracoes[0]['to'], '85')

    def test_hash_diferente_nao_chega_ao_contech(self):
        resposta = self._decidir(proposal_hash='hash-antigo')
        self.assertEqual(resposta.status_code, 409)
        self.assertTrue(resposta.json()['proposta_atualizada'])
        self.assertEqual(self.contech.chamadas_de('POST', f'/jobs/{self.sol.job_id}/approve'), [])

    def test_troca_de_proposta_invalida_a_decisao_antiga(self):
        antiga = (self.sol.approval_id, self.sol.proposal_hash)
        self.contech.propor(self.sol.job_id, de='82', para='85')  # valor mudou no Domínio
        resposta = self._decidir()  # tela ainda mostra a proposta antiga
        self.assertEqual(resposta.status_code, 409)
        self.assertTrue(resposta.json()['proposta_atualizada'])
        self.assertEqual(self.contech.chamadas_de('POST', f'/jobs/{self.sol.job_id}/approve'), [])
        self.sol.refresh_from_db()
        self.assertNotEqual((self.sol.approval_id, self.sol.proposal_hash), antiga)
        self.assertEqual(resposta.json()['solicitacao']['proposta']['alteracoes'][0]['de'], '82')
        # a nova proposta pode ser aprovada
        self.assertEqual(self._decidir().status_code, 200)

    def test_rejeitar(self):
        resposta = self._decidir('rejeitar', motivo='valor errado')
        self.assertEqual(resposta.status_code, 200)
        chamada = self.contech.chamadas_de('POST', f'/jobs/{self.sol.job_id}/reject')[0]
        self.assertEqual(chamada['json']['reason'], 'valor errado')
        self.sol.refresh_from_db()
        self.assertEqual(self.sol.status, estados.CANCELLED)

    def test_sem_permissao_de_aprovar(self):
        admin_cria = self.cliente(self.admin)
        self.assertEqual(admin_cria.get(f'/api/automacoes/solicitacoes/{self.sol.pk}/').status_code, 200)
        fiscal_b = self.outro
        fiscal_b.empresas_gerenciadas.set([self.empresa])
        self.assertEqual(self._decidir(usuario=fiscal_b).status_code, 403)

    def test_resultado_verified(self):
        self._decidir()
        self.contech.emitir(self.sol.job_id, 'job.progress', 'VERIFYING')
        self.contech.concluir(self.sol.job_id, {'changed': True, 'from': '80', 'to': '85'}, write_state='VERIFIED')
        servico.sincronizar_solicitacao(self.sol, forcar=True)
        detalhe = self.cliente(self.aprovador).get(f'/api/automacoes/solicitacoes/{self.sol.pk}/').json()
        self.assertEqual(detalhe['status'], 'COMPLETED')
        self.assertEqual(detalhe['write_state'], 'VERIFIED')
        self.assertIn('conferido no Domínio', detalhe['resumo_resultado'])


class ControleTests(AutomacoesTestCase):
    def setUp(self):
        super().setUp()
        self.controlador = self.conceder(self.fiscal, 'controlar_execucao')
        self.sol = self.solicitacao(self.solicitar_auditoria(self.controlador))

    def test_cancelar(self):
        resposta = self.cliente(self.controlador).post(f'/api/automacoes/solicitacoes/{self.sol.pk}/cancelar/',
                                                       {'motivo': 'pedido errado'}, format='json')
        self.assertEqual(resposta.status_code, 200, resposta.content)
        self.assertEqual(resposta.json()['status'], 'CANCELLED')
        self.assertTrue(Notificacao.objects.filter(mensagem__contains='cancelada').exists())
        # tarefa finalizada não cancela de novo
        resposta = self.cliente(self.controlador).post(f'/api/automacoes/solicitacoes/{self.sol.pk}/cancelar/')
        self.assertEqual(resposta.status_code, 409)

    def test_cancelar_exige_permissao(self):
        sol = self.solicitacao(self.solicitar_auditoria(self.outro.__class__.objects.get(pk=self.admin.pk)))
        resposta = self.cliente(self.outro).post(f'/api/automacoes/solicitacoes/{sol.pk}/cancelar/')
        self.assertEqual(resposta.status_code, 404)  # nem enxerga
        self.outro.empresas_gerenciadas.set([self.empresa])
        resposta = self.cliente(self.outro).post(f'/api/automacoes/solicitacoes/{sol.pk}/cancelar/')
        self.assertEqual(resposta.status_code, 403)

    def test_pausar_e_retomar(self):
        api = self.cliente(self.controlador)
        self.assertEqual(api.post(f'/api/automacoes/solicitacoes/{self.sol.pk}/pausar/').json()['status'], 'PAUSED')
        self.assertEqual(api.post(f'/api/automacoes/solicitacoes/{self.sol.pk}/retomar/').json()['status'], 'QUEUED')


class RevisaoTests(AutomacoesTestCase):
    def test_requires_review_nao_oferece_tentar_novamente(self):
        admin = self.admin
        sol = self.solicitacao(self.solicitar_alteracao(admin))
        self.contech.concluir(sol.job_id, {'changed': None}, write_state='SAVE_ATTEMPTED', status='REQUIRES_REVIEW',
                              tipo='job.requires_review')
        servico.sincronizar_solicitacao(sol, forcar=True)
        detalhe = self.cliente(admin).get(f'/api/automacoes/solicitacoes/{sol.pk}/').json()
        self.assertEqual(detalhe['status_rotulo'], 'Requer conferência manual no Domínio')
        self.assertTrue(detalhe['requer_conferencia'])
        self.assertFalse(detalhe['pode_repetir'])
        self.assertFalse(detalhe['acoes']['repetir'])
        resposta = self.cliente(admin).post(f'/api/automacoes/solicitacoes/{sol.pk}/repetir/')
        self.assertEqual(resposta.status_code, 409)
        self.assertIn('Confira no Domínio', resposta.json()['erro'])
        self.assertEqual(SolicitacaoAutomacao.objects.count(), 1)
        self.assertTrue(Notificacao.objects.filter(mensagem__contains='conferência manual').exists())

    def test_falha_sem_gravacao_pode_repetir(self):
        sol = self.solicitacao(self.solicitar_auditoria())
        self.contech.falhar_job(sol.job_id)
        servico.sincronizar_solicitacao(sol, forcar=True)
        resposta = self.cliente(self.fiscal).post(f'/api/automacoes/solicitacoes/{sol.pk}/repetir/')
        self.assertEqual(resposta.status_code, 201, resposta.content)
        self.assertEqual(resposta.json()['repete_id'], sol.pk)

    def test_falha_com_gravacao_incerta_nao_repete(self):
        sol = self.solicitacao(self.solicitar_alteracao(self.admin))
        self.contech.jobs[sol.job_id]['writeState'] = 'SAVE_ATTEMPTED'
        self.contech.falhar_job(sol.job_id)
        servico.sincronizar_solicitacao(sol, forcar=True)
        self.assertEqual(self.cliente(self.admin).post(
            f'/api/automacoes/solicitacoes/{sol.pk}/repetir/').status_code, 409)
