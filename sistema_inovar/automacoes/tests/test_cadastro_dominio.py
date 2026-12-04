"""Cadastro de empresa nova no Domínio: sem vínculo, dados do Inovar, vínculo criado ao concluir."""
from datetime import date

from automacoes import cadastro_dominio, estados, servico
from automacoes.models import ConfiguracaoIntegracao, VinculoDominio
from empresas.models import Empresa

from .base import AutomacoesTestCase


class CadastroDominioTests(AutomacoesTestCase):
    def setUp(self):
        super().setUp()
        ConfiguracaoIntegracao.objects.update_or_create(pk=1, defaults={
            'tipos_experimentais_liberados': ['COMPANY_REGISTRATION']})
        self.nova = Empresa.objects.create(
            nome='L H C DOS SANTOS INTERMEDIACOES', razao_social='L H C DOS SANTOS INTERMEDIACOES',
            cnpj='67.726.674/0001-49', email='Contato@Exemplo.com', telefone='5533999642108',
            endereco='Rua Américo Gomes Pereira', numero='145', bairro='Novo Horizonte', cidade='Ibatiba',
            uf='ES', cep='29395000', natureza_juridica='EI', inicio_atividade=date(2026, 1, 15))

    def pedir(self, empresa=None, usuario=None):
        return self.cliente(usuario or self.admin).post('/api/automacoes/solicitacoes/', {
            'tipo': 'COMPANY_REGISTRATION', 'empresa_id': (empresa or self.nova).pk, 'parametros': {}},
            format='json')

    def test_parametros_montados_do_cadastro(self):
        parametros, faltando, avisos = cadastro_dominio.montar_parametros(self.nova)
        self.assertEqual(faltando, [])
        self.assertEqual(avisos, [])
        self.assertEqual(parametros, {
            'cnpj': '67726674000149', 'legalName': 'L H C DOS SANTOS INTERMEDIACOES',
            'address': {'street': 'Rua Américo Gomes Pereira', 'number': '145', 'district': 'Novo Horizonte',
                        'city': 'Ibatiba', 'uf': 'ES', 'zip': '29395000'},
            'ddd': '33', 'phone': '999642108', 'email': 'contato@exemplo.com', 'legalNature': '213-5',
            'activityStart': '2026-01-15'})

    def test_telefone_e_natureza(self):
        self.assertEqual(cadastro_dominio.telefone('552833334444'), ('28', '33334444'))
        self.assertEqual(cadastro_dominio.telefone('(27) 99999-8888'), ('27', '999998888'))
        self.assertEqual(cadastro_dominio.telefone('123'), (None, None))
        self.assertEqual(cadastro_dominio.natureza(' ltda '), '206-2')
        self.assertIsNone(cadastro_dominio.natureza('SA'))

    def test_empresa_sem_vinculo_pode_pedir_cadastro(self):
        resposta = self.pedir()
        self.assertEqual(resposta.status_code, 201, resposta.content)
        corpo = self.contech.chamadas_de('POST', '/jobs')[0]['json']
        self.assertEqual(corpo['company'], {'externalId': str(self.nova.pk), 'cnpj': '67726674000149'})
        self.assertEqual(corpo['executionMode'], 'APPROVAL_REQUIRED')
        self.assertEqual(corpo['parameters']['legalNature'], '213-5')

    def test_empresa_com_vinculo_nao_pede_cadastro(self):
        resposta = self.pedir(self.empresa)
        self.assertEqual(resposta.status_code, 422)
        self.assertIn('já tem vínculo', resposta.json()['erro'])
        self.assertEqual(self.contech.chamadas_de('POST', '/jobs'), [])

    def test_cadastro_incompleto_e_recusado(self):
        self.nova.endereco = ''
        self.nova.save()
        resposta = self.pedir()
        self.assertEqual(resposta.status_code, 400)
        self.assertIn('Endereço', resposta.json()['erro'])

    def test_pedido_em_andamento_nao_duplica(self):
        self.assertEqual(self.pedir().status_code, 201)
        self.assertEqual(self.pedir().status_code, 409)

    def test_concluido_cria_vinculo_com_codigo_do_dominio(self):
        sol = self.solicitacao(self.pedir())
        self.contech.concluir(sol.job_id, {'created': True, 'dominioCode': '269', 'cnpj': '67.726.674/0001-49'},
                              write_state='VERIFIED')
        servico.reconciliar()
        sol.refresh_from_db()
        self.assertEqual(sol.status, estados.COMPLETED)
        self.assertIn('código 269', sol.resumo_resultado)
        vinculo = VinculoDominio.objects.get(empresa=self.nova)
        self.assertTrue(vinculo.valido)
        self.assertEqual((vinculo.codigo_dominio, vinculo.cnpj), ('269', '67726674000149'))
        self.assertEqual(vinculo.validado_por_solicitacao_id, sol.pk)

    def test_ja_cadastrada_informa_o_codigo_sem_criar_vinculo(self):
        sol = self.solicitacao(self.pedir())
        self.contech.falhar_job(sol.job_id, 'ALREADY_REGISTERED', {'dominioCode': '268'})
        servico.reconciliar()
        sol.refresh_from_db()
        self.assertEqual(sol.status, estados.FAILED)
        self.assertIn('código 268', sol.erro_mensagem)
        self.assertFalse(VinculoDominio.objects.filter(empresa=self.nova).exists())

    def test_previa(self):
        dados = self.cliente(self.admin).get(f'/api/automacoes/empresas/{self.nova.pk}/cadastro-dominio/').json()
        self.assertEqual(dados['faltando'], [])
        self.assertEqual(dados['parametros']['cnpj'], '67726674000149')
