from monitor_fiscal import constantes as c
from monitor_fiscal.auditoria import ambientes_da_empresa, auditar_empresa
from monitor_fiscal.models import DocumentoFiscal, OcorrenciaAuditoria

from . import utils
from .base import MonitorFiscalTestCase


class AuditoriaAmbientesTests(MonitorFiscalTestCase):
    def _cancelado(self, numero, ambiente):
        return DocumentoFiscal.objects.create(
            empresa=self.empresa, tipo_documento=c.TIPO_NFE, chave=utils.chave(numero=numero), numero=str(numero),
            ambiente=ambiente, situacao_fiscal='cancelado', situacao_manifestacao='nao_aplicavel',
            classificacao='entrada', emitente_documento='99888777000100',
        )

    def _cancelados(self):
        return OcorrenciaAuditoria.objects.filter(regra='documento_cancelado')

    def test_sem_ambiente_audita_homologacao_e_producao(self):
        homologacao = self._cancelado(10, c.HOMOLOGACAO)
        producao = self._cancelado(11, c.PRODUCAO)
        auditar_empresa(self.empresa)
        documentos = set(self._cancelados().values_list('documento_id', flat=True))
        self.assertEqual(documentos, {homologacao.pk, producao.pk})
        self.assertIn(c.HOMOLOGACAO, ambientes_da_empresa(self.empresa))

    def test_ambiente_explicito_continua_restrito(self):
        self._cancelado(12, c.HOMOLOGACAO)
        auditar_empresa(self.empresa, c.PRODUCAO)
        self.assertEqual(self._cancelados().count(), 0)
        auditar_empresa(self.empresa, c.HOMOLOGACAO)
        self.assertEqual(self._cancelados().count(), 1)

    def test_reexecucao_nao_duplica(self):
        self._cancelado(13, c.HOMOLOGACAO)
        auditar_empresa(self.empresa)
        self.assertEqual(auditar_empresa(self.empresa), 0)
