"""NFS-e por procuração eletrônica: certificado do escritório consultando clientes no ADN."""
import json
from datetime import timedelta

from django.utils import timezone
from rest_framework.test import APIClient

from empresas.models import Empresa
from monitor_fiscal import constantes as c
from monitor_fiscal import sincronizacao
from monitor_fiscal.certificados import analisar_certificado, compatibilidade_fonte, eh_procuracao
from monitor_fiscal.models import AlertaFiscal, ConfiguracaoMonitorFiscal, ControleSincronizacao, DocumentoFiscal

from . import utils
from .base import MonitorFiscalTestCase, salvar_certificado
from .test_nfse_cte import resposta_adn

ESCRITORIO = '37448847000143'
CLIENTE = '13769329000163'
CH = '32012092232440968000125000000001461526118291927903'


class ProcuracaoTests(MonitorFiscalTestCase):
    def setUp(self):
        super().setUp()
        pfx, _ = utils.gerar_pfx(ESCRITORIO, nome='ESCRITORIO CONTABIL LTDA')
        self.pfx_escritorio = pfx
        self.cert_escritorio = salvar_certificado(pfx)
        self.cliente = Empresa.objects.create(nome='CLIENTE DROGARIA', cnpj='13.769.329/0001-63', uf='ES')
        self.api = APIClient()
        self.api.force_authenticate(self.admin)

    def _configurar(self, dados):
        return self.api.patch(f'/api/monitor-fiscal/empresas/{self.cliente.pk}/configuracao/', dados, format='json')

    def test_regra_por_fonte(self):
        info = analisar_certificado(self.pfx_escritorio, '1234')
        self.assertTrue(eh_procuracao(ESCRITORIO, CLIENTE))
        self.assertFalse(eh_procuracao(ESCRITORIO, '37448847000224'))  # mesma raiz: não é procuração
        self.assertTrue(compatibilidade_fonte(info, CLIENTE, c.FONTE_ADN_NFSE)[0])
        for fonte in (c.FONTE_AN_NFE, c.FONTE_AN_CTE, c.FONTE_AN_MDFE):
            self.assertFalse(compatibilidade_fonte(info, CLIENTE, fonte)[0])

    def test_vincular_certificado_do_escritorio_deixa_somente_nfse(self):
        resposta = self._configurar({'ativo': True, 'certificado': self.cert_escritorio.pk, 'monitorar_nfse': True})
        self.assertEqual(resposta.status_code, 200, resposta.data)
        cfg = resposta.data['configuracao']
        self.assertTrue(cfg['certificado_info']['procuracao'])
        self.assertEqual((cfg['monitorar_nfe'], cfg['monitorar_cte'], cfg['monitorar_mdfe'], cfg['monitorar_nfse']),
                         (False, False, False, True))
        situacoes = {ct['fonte']: ct['situacao'] for ct in resposta.data['controles']}
        self.assertEqual(situacoes[c.FONTE_AN_NFE], ControleSincronizacao.SITUACAO_DESATIVADO)
        self.assertNotEqual(situacoes[c.FONTE_ADN_NFSE], ControleSincronizacao.SITUACAO_DESATIVADO)

    def test_nao_permite_nfe_com_certificado_de_procuracao(self):
        self._configurar({'ativo': True, 'certificado': self.cert_escritorio.pk, 'monitorar_nfse': True})
        resposta = self._configurar({'monitorar_nfe': True})
        self.assertEqual(resposta.status_code, 400)
        self.assertIn('NF-e', str(resposta.data))

    def test_vinculo_em_lote(self):
        outro = Empresa.objects.create(nome='OUTRO CLIENTE', cnpj='07.202.361/0001-60', uf='ES')
        resposta = self.api.post('/api/monitor-fiscal/empresas/lote/', {
            'empresa_ids': [self.cliente.pk, outro.pk],
            'configuracao': {'ativo': True, 'certificado': self.cert_escritorio.pk, 'monitorar_nfse': True},
        }, format='json')
        self.assertTrue(all(r['sucesso'] for r in resposta.data['resultados']), resposta.data)
        for empresa in (self.cliente, outro):
            cfg = ConfiguracaoMonitorFiscal.objects.get(empresa=empresa)
            self.assertEqual(cfg.certificado_id, self.cert_escritorio.pk)
            self.assertFalse(cfg.monitorar_nfe)

    def _controle_adn(self):
        self._configurar({'ativo': True, 'certificado': self.cert_escritorio.pk, 'monitorar_nfse': True})
        return ControleSincronizacao.objects.get(empresa=self.cliente, fonte=c.FONTE_ADN_NFSE)

    def test_sincroniza_nfse_do_cliente_pela_procuracao(self):
        controle = self._controle_adn()
        xml = utils.nfse(CH, prestador='32440968000125', tomador=CLIENTE)
        corpo = json.loads(resposta_adn([('1', CH, 'NFSE', xml)]))
        corpo['TipoConsulta'] = 'Procuracao'
        transporte = utils.TransporteFalso([json.dumps(corpo), (404, json.dumps({
            'TipoConsulta': 'Procuracao', 'StatusProcessamento': 'NENHUM_DOCUMENTO_LOCALIZADO',
            'Erros': [{'Codigo': 'E2220', 'Descricao': 'Nenhum documento localizado'}]}))])
        execucao = sincronizacao.sincronizar(controle, transporte=transporte)
        self.assertTrue(execucao.sucesso)
        self.assertEqual(transporte.requisicoes[0]['params']['cnpjConsulta'], CLIENTE)
        doc = DocumentoFiscal.objects.get(chave=CH)
        self.assertEqual(doc.empresa, self.cliente)
        self.assertEqual(doc.classificacao, 'servico_tomado')

    def test_sem_procuracao_e2245(self):
        controle = self._controle_adn()
        erro = {'TipoConsulta': 'InscricaoCertificado', 'StatusProcessamento': 'REJEICAO', 'Erros': [
            {'Codigo': 'E2245', 'Descricao': f'Não há procuração da inscrição {ESCRITORIO} para a inscrição {CLIENTE}.'}]}
        sincronizacao.sincronizar(controle, transporte=utils.TransporteFalso([(400, json.dumps(erro))]))
        controle.refresh_from_db()
        self.assertEqual(controle.situacao, ControleSincronizacao.SITUACAO_CERTIFICADO)
        self.assertEqual(controle.ultimo_cstat, 'E2245')
        self.assertIn('e-CAC', controle.ultima_mensagem)
        self.assertIn('E2245: Não há procuração', controle.ultima_mensagem)
        self.assertGreater(controle.proxima_consulta_em, timezone.now() + timedelta(hours=23))
        self.assertTrue(AlertaFiscal.objects.filter(empresa=self.cliente, tipo='falha_sincronizacao').exists())
