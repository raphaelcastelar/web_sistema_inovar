import shutil
import tempfile
from datetime import date
from unittest.mock import patch

from django.core.cache import cache
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from rest_framework.test import APITestCase

from .document_catalog import infer_document_type_code, recognize_personnel_document
from .document_storage import save_generated_das
from .folder_structure import FOLDER_DEFINITIONS
from .models import (
    DocumentoEmpresa,
    Empresa,
    Funcionario,
    SimplesApiUsage,
    SimplesInstallmentSnapshot,
    TipoDocumento,
)


TEST_MEDIA_ROOT = tempfile.mkdtemp(prefix='inovar-mobile-tests-')


@override_settings(MEDIA_ROOT=TEST_MEDIA_ROOT)
class MobileApiTests(APITestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEST_MEDIA_ROOT, ignore_errors=True)

    def setUp(self):
        self.company = Empresa.objects.create(nome='Empresa Cliente', cnpj='11.111.111/0001-11')
        self.other_company = Empresa.objects.create(nome='Outra Empresa', cnpj='22.222.222/0001-22')
        self.client_user = Funcionario.objects.create_user(
            username='11111111000111', password='senha-segura', cargo='cliente',
        )
        self.company.usuarios.add(self.client_user)
        self.internal_user = Funcionario.objects.create_user(
            username='interno', password='senha-segura', cargo='fiscal',
        )
        cache.delete(f'mobile:parcelas-simples:{self.company.pk}')

    def authenticate_client(self):
        self.client.force_authenticate(self.client_user)

    def create_document(self, company=None, name='CONTRATO_SOCIAL.pdf', folder='constitutivos_societario'):
        company = company or self.company
        document = DocumentoEmpresa(
            empresa=company, folder_key=folder, nome_arquivo=name, ano='2026', mes='11',
        )
        document.caminho_arquivo.save(name, ContentFile(b'%PDF-1.4\nteste'), save=True)
        return document

    def test_mobile_token_rejects_internal_user(self):
        response = self.client.post('/api/mobile/token/', {
            'username': 'interno', 'password': 'senha-segura',
        })
        self.assertEqual(response.status_code, 403)

    def test_client_only_sees_and_downloads_own_documents(self):
        own = self.create_document()
        foreign = self.create_document(self.other_company, 'CONTRATO_OUTRA.pdf')
        self.authenticate_client()

        response = self.client.get('/api/mobile/documentos-constitutivos/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual([item['id'] for item in response.json()], [own.pk])
        self.assertEqual(self.client.get(f'/api/mobile/files/{own.pk}/').status_code, 200)
        self.assertEqual(self.client.get(f'/api/mobile/files/{foreign.pk}/').status_code, 404)

    def test_document_type_comes_from_metadata_not_filename(self):
        document = DocumentoEmpresa(
            empresa=self.company,
            tipo_documento=TipoDocumento.objects.get(codigo='contrato_social'),
            folder_key='constitutivos_societario',
            nome_arquivo='arquivo_sem_nome_identificavel.pdf',
        )
        document.caminho_arquivo.save(document.nome_arquivo, ContentFile(b'%PDF-1.4\nteste'), save=True)
        self.authenticate_client()

        response = self.client.get('/api/mobile/documentos-constitutivos/')
        item = next(item for item in response.json() if item['id'] == document.pk)
        self.assertEqual(item['tipo_codigo'], 'contrato_social')
        self.assertEqual(item['tipo_documento'], 'Contrato social')
        self.assertEqual(item['categoria'], 'constitutivo')

    def test_hidden_document_is_not_listed_or_downloadable(self):
        document = self.create_document()
        document.visivel_no_app = False
        document.save(update_fields=['visivel_no_app'])
        self.authenticate_client()

        response = self.client.get('/api/mobile/documentos-constitutivos/')
        self.assertNotIn(document.pk, [item['id'] for item in response.json()])
        self.assertEqual(self.client.get(f'/api/mobile/files/{document.pk}/').status_code, 404)

    def test_web_multipart_upload_uses_document_type_visibility_default(self):
        self.client.force_authenticate(self.internal_user)
        document_type = TipoDocumento.objects.get(codigo='inscricao_estadual')
        response = self.client.post('/api/documentos-empresa/', {
            'empresa': self.company.pk,
            'tipo_documento': document_type.pk,
            'folder_key': 'constitutivos_inscricoes',
            'nome_arquivo': 'inscricao.pdf',
            'caminho_arquivo': SimpleUploadedFile('inscricao.pdf', b'%PDF-1.4\nteste', content_type='application/pdf'),
        }, format='multipart')
        self.assertEqual(response.status_code, 201, response.data)
        document = DocumentoEmpresa.objects.get(pk=response.data['id'])
        self.assertTrue(document.visivel_no_app)

        replacement = self.client.post('/api/documentos-empresa/', {
            'empresa': self.company.pk,
            'tipo_documento': document_type.pk,
            'folder_key': 'constitutivos_inscricoes',
            'nome_arquivo': 'inscricao_atualizada.pdf',
            'caminho_arquivo': SimpleUploadedFile(
                'inscricao_atualizada.pdf', b'%PDF-1.4\natualizado', content_type='application/pdf',
            ),
        }, format='multipart')
        self.assertEqual(replacement.status_code, 201, replacement.data)
        document.refresh_from_db()
        current = DocumentoEmpresa.objects.get(pk=replacement.data['id'])
        self.assertEqual(document.status, 'substituido')
        self.assertFalse(document.visivel_no_app)
        self.assertIn(f'_V1_{document.pk}.pdf', document.nome_arquivo)
        self.assertEqual(current.status, 'disponivel')
        self.assertEqual(current.versao, 2)
        self.assertEqual(current.documento_anterior, document)

        listing = self.client.get('/api/documentos-empresa/', {
            'empresa_id': self.company.pk, 'folder_key': 'constitutivos_inscricoes',
        })
        self.assertEqual([item['id'] for item in listing.data], [current.pk])

    @patch('empresas.serializers.timezone.localdate', return_value=date(2026, 11, 16))
    def test_contract_change_keeps_dated_history_and_only_publishes_latest_in_app(self, _localdate):
        self.client.force_authenticate(self.internal_user)
        document_type = TipoDocumento.objects.get(codigo='ultima_alteracao')

        first_response = self.client.post('/api/documentos-empresa/', {
            'empresa': self.company.pk,
            'tipo_documento': document_type.pk,
            'folder_key': 'constitutivos_societario',
            'nome_arquivo': 'ALTERACAO_CONTRATUAL.pdf',
            'caminho_arquivo': SimpleUploadedFile(
                'ALTERACAO_CONTRATUAL.pdf', b'%PDF-1.4\nprimeira', content_type='application/pdf',
            ),
        }, format='multipart')
        self.assertEqual(first_response.status_code, 201, first_response.data)

        replacement_response = self.client.post('/api/documentos-empresa/', {
            'empresa': self.company.pk,
            'tipo_documento': document_type.pk,
            'folder_key': 'constitutivos_societario',
            'nome_arquivo': 'ALTERACAO_CONTRATUAL_ATUAL.pdf',
            'caminho_arquivo': SimpleUploadedFile(
                'ALTERACAO_CONTRATUAL_ATUAL.pdf', b'%PDF-1.4\natual', content_type='application/pdf',
            ),
            'visivel_no_app': False,
        }, format='multipart')
        self.assertEqual(replacement_response.status_code, 201, replacement_response.data)

        previous = DocumentoEmpresa.objects.get(pk=first_response.data['id'])
        current = DocumentoEmpresa.objects.get(pk=replacement_response.data['id'])
        self.assertEqual(previous.status, 'substituido')
        self.assertFalse(previous.visivel_no_app)
        self.assertIn(
            f'_SUBSTITUIDO_EM_16_11_2026_V1_{previous.pk}.pdf',
            previous.nome_arquivo,
        )
        self.assertTrue(previous.caminho_arquivo.storage.exists(previous.caminho_arquivo.name))
        self.assertEqual(current.status, 'disponivel')
        self.assertTrue(current.visivel_no_app)

        web_listing = self.client.get('/api/documentos-empresa/', {
            'empresa_id': self.company.pk,
            'folder_key': 'constitutivos_societario',
        })
        self.assertEqual(
            {item['id'] for item in web_listing.data},
            {previous.pk, current.pk},
        )

        self.authenticate_client()
        app_listing = self.client.get('/api/mobile/documentos-constitutivos/')
        self.assertEqual(app_listing.status_code, 200)
        listed_ids = {item['id'] for item in app_listing.json()}
        self.assertIn(current.pk, listed_ids)
        self.assertNotIn(previous.pk, listed_ids)

    def test_other_uploads_are_independent_and_use_their_filenames_in_the_app(self):
        self.client.force_authenticate(self.internal_user)
        uploaded_ids = []
        for filename in ('CERTIDAO_NEGATIVA.pdf', 'COMPROVANTE_BANCARIO.pdf'):
            response = self.client.post('/api/documentos-empresa/', {
                'empresa': self.company.pk,
                'folder_key': 'outros',
                'nome_arquivo': filename,
                'caminho_arquivo': SimpleUploadedFile(
                    filename, b'%PDF-1.4\nteste', content_type='application/pdf',
                ),
            }, format='multipart')
            self.assertEqual(response.status_code, 201, response.data)
            uploaded_ids.append(response.data['id'])

        documents = DocumentoEmpresa.objects.filter(pk__in=uploaded_ids)
        self.assertEqual(documents.count(), 2)
        self.assertEqual(set(documents.values_list('status', flat=True)), {'disponivel'})
        self.assertEqual(set(documents.values_list('tipo_documento__codigo', flat=True)), {'outro'})

        self.authenticate_client()
        response = self.client.get('/api/mobile/outros/')
        self.assertEqual(response.status_code, 200)
        items = [item for item in response.json() if item['id'] in uploaded_ids]
        self.assertEqual(
            {item['tipo_documento'] for item in items},
            {'CERTIDAO_NEGATIVA.pdf', 'COMPROVANTE_BANCARIO.pdf'},
        )
        self.assertEqual({item['tipo_codigo'] for item in items}, {None})

    def test_free_other_type_in_folder_is_unlimited_and_uses_current_filename(self):
        free_type = TipoDocumento.objects.get(codigo='outro_constitutivos_societario')
        self.assertEqual(free_type.nome, 'Outro')
        self.client.force_authenticate(self.internal_user)
        uploaded_ids = []
        for filename in ('ATA_ASSEMBLEIA.pdf', 'PROCURACAO.pdf'):
            response = self.client.post('/api/documentos-empresa/', {
                'empresa': self.company.pk,
                'folder_key': 'constitutivos_societario',
                'tipo_documento': free_type.pk,
                'nome_arquivo': filename,
                'caminho_arquivo': SimpleUploadedFile(
                    filename, b'%PDF-1.4\nteste', content_type='application/pdf',
                ),
            }, format='multipart')
            self.assertEqual(response.status_code, 201, response.data)
            uploaded_ids.append(response.data['id'])

        documents = DocumentoEmpresa.objects.filter(pk__in=uploaded_ids)
        self.assertEqual(set(documents.values_list('status', flat=True)), {'disponivel'})

        renamed = self.client.patch(
            f'/api/documentos-empresa/{uploaded_ids[1]}/renomear/',
            {'nome_arquivo': 'PROCURACAO_SOCIO.pdf'}, format='json',
        )
        self.assertEqual(renamed.status_code, 200, renamed.data)
        expected_names = {'ATA_ASSEMBLEIA.pdf', 'PROCURACAO_SOCIO.pdf'}

        self.authenticate_client()
        response = self.client.get('/api/mobile/documentos-constitutivos/')
        self.assertEqual(response.status_code, 200)
        items = [item for item in response.json() if item['id'] in uploaded_ids]
        self.assertEqual({item['tipo_documento'] for item in items}, expected_names)
        self.assertEqual({item['tipo_codigo'] for item in items}, {None})
        self.assertEqual({item['arquivo_avulso'] for item in items}, {True})
        self.assertEqual({item['categoria'] for item in items}, {'constitutivo'})
        outros_ids = {item['id'] for item in self.client.get('/api/mobile/outros/').json()}
        self.assertFalse(outros_ids & set(uploaded_ids))

    def test_free_other_type_without_app_area_goes_to_outros(self):
        free_type = TipoDocumento.objects.get(codigo='outro_fiscal_extratos')
        self.client.force_authenticate(self.internal_user)
        response = self.client.post('/api/documentos-empresa/', {
            'empresa': self.company.pk,
            'folder_key': 'fiscal_extratos',
            'tipo_documento': free_type.pk,
            'nome_arquivo': 'CERTIDAO_FEDERAL.pdf',
            'ano': '2026',
            'mes': '10',
            'caminho_arquivo': SimpleUploadedFile(
                'CERTIDAO_FEDERAL.pdf', b'%PDF-1.4\nteste', content_type='application/pdf',
            ),
        }, format='multipart')
        self.assertEqual(response.status_code, 201, response.data)

        self.authenticate_client()
        items = [
            item for item in self.client.get('/api/mobile/outros/').json()
            if item['id'] == response.data['id']
        ]
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]['tipo_documento'], 'CERTIDAO_FEDERAL.pdf')
        self.assertEqual(items[0]['categoria'], 'outros')

    def test_only_one_generic_other_type_per_folder(self):
        self.assertFalse(TipoDocumento.objects.filter(codigo__in=(
            'documento_constitutivo', 'documento_pessoal', 'documento_fiscal', 'documento_contabil',
        )).exists())
        generic = TipoDocumento.objects.filter(ativo=True, nome__istartswith='outro')
        self.assertEqual(set(generic.values_list('nome', flat=True)), {'Outro'})
        folders = list(generic.values_list('folder_key', flat=True))
        self.assertEqual(len(folders), len(set(folders)))
        self.assertEqual(set(folders), set(FOLDER_DEFINITIONS))

    def test_recognizes_standard_personnel_files_by_name(self):
        cnpj = '11111111000111'
        cases = {
            'CutePDF Writer (from DESKTOP-EQRSRGP) - Job #164.pdf': ('folha_pagamento', '', ''),
            'CutePDF Writer (from OUTRO-PC) - Job #7 (1).pdf': ('folha_pagamento', '', ''),
            '0126112675117015-4.pdf': ('guia_fgts', '', ''),
            f'GUIA_DCTFWEB_{cnpj}_202611.pdf': ('guia_inss', '2026', '11'),
        }
        for name, (code, year, month) in cases.items():
            result = recognize_personnel_document(name)
            self.assertIsNotNone(result, name)
            self.assertEqual((result['codigo'], result['ano'], result['mes']), (code, year, month))

        for name in (
            '012611267511701-4.pdf',       # 15 dígitos
            '01261126751170155-4.pdf',     # 17 dígitos
            '0126112675117015-45.pdf',     # dois dígitos verificadores
            '0126112675117015.pdf',        # sem dígito verificador
            '0126112675117015-4.xml',
            f'GUIA_DCTFWEB_{cnpj}_202613.pdf',
            'CutePDF Writer - Job #164.pdf',
            'folha agosto.pdf',
        ):
            self.assertIsNone(recognize_personnel_document(name), name)

    def test_recognition_endpoint_checks_company_cnpj(self):
        self.client.force_authenticate(self.internal_user)
        names = [
            '0126112675117015-4.pdf',
            'GUIA_DCTFWEB_11111111000111_202611.pdf',
            'GUIA_DCTFWEB_22222222000122_202611.pdf',
            'qualquer.pdf',
        ]
        response = self.client.post('/api/documentos-empresa/reconhecer-pessoal/', {
            'empresa_id': self.company.pk, 'nomes': names,
        }, format='json')
        self.assertEqual(response.status_code, 200, response.data)
        fgts, inss, other_company, unknown = response.data
        self.assertEqual((fgts['codigo'], fgts['folder_key']), ('guia_fgts', 'pessoal_guias'))
        self.assertEqual((inss['codigo'], inss['ano'], inss['mes']), ('guia_inss', '2026', '11'))
        self.assertIsNone(other_company['tipo_documento'])
        self.assertIn('outra empresa', other_company['motivo'])
        self.assertIsNone(unknown['tipo_documento'])

    def test_duplicate_upload_explains_where_the_file_already_is(self):
        self.client.force_authenticate(self.internal_user)
        # "Outro" nunca substitui: o mesmo nome no mesmo mês é duplicata.
        fgts = TipoDocumento.objects.get(codigo='outro_pessoal_guias')

        def upload():
            return self.client.post('/api/documentos-empresa/', {
                'empresa': self.company.pk,
                'folder_key': 'pessoal_guias',
                'tipo_documento': fgts.pk,
                'nome_arquivo': '0126112675117015-4.pdf',
                'ano': '2026',
                'mes': '11',
                'caminho_arquivo': SimpleUploadedFile(
                    '0126112675117015-4.pdf', b'%PDF-1.4\nteste', content_type='application/pdf',
                ),
            }, format='multipart')

        self.assertEqual(upload().status_code, 201)
        response = upload()
        self.assertEqual(response.status_code, 400)
        message = str(response.data['non_field_errors'][0])
        self.assertIn('Já existe um arquivo chamado "0126112675117015-4.pdf"', message)
        self.assertIn('Pessoal › Guias (11/2026)', message)
        self.assertNotIn('unique set', message)
        self.assertEqual(
            DocumentoEmpresa.objects.filter(
                empresa=self.company, nome_arquivo='0126112675117015-4.pdf',
            ).count(),
            1,
        )

    def test_recognized_file_with_fixed_name_replaces_current_version(self):
        self.client.force_authenticate(self.internal_user)
        fgts = TipoDocumento.objects.get(codigo='guia_fgts')

        def upload(content):
            return self.client.post('/api/documentos-empresa/', {
                'empresa': self.company.pk,
                'folder_key': 'pessoal_guias',
                'tipo_documento': fgts.pk,
                'nome_arquivo': 'Guia FGTS - 11-2026.pdf',
                'ano': '2026',
                'mes': '11',
                'caminho_arquivo': SimpleUploadedFile(
                    'Guia FGTS - 11-2026.pdf', content, content_type='application/pdf',
                ),
            }, format='multipart')

        self.assertEqual(upload(b'%PDF-1.4\nprimeira').status_code, 201)
        self.assertEqual(upload(b'%PDF-1.4\nsegunda').status_code, 201)
        documents = DocumentoEmpresa.objects.filter(empresa=self.company, tipo_documento=fgts)
        current = documents.get(status='disponivel')
        self.assertEqual(current.nome_arquivo, 'Guia FGTS - 11-2026.pdf')
        self.assertEqual(current.versao, 2)
        archived = documents.get(status='substituido')
        self.assertTrue(archived.nome_arquivo.startswith('Guia_FGTS_11_2026_V1_'), archived.nome_arquivo)

    def test_sync_classifies_standard_personnel_files(self):
        self.assertEqual(
            infer_document_type_code('pessoal_guias', '0126112675117015-4.pdf'), 'guia_fgts',
        )
        self.assertEqual(
            infer_document_type_code(
                'pessoal_folha_pagamento', 'CutePDF Writer (from DESKTOP-EQRSRGP) - Job #164.pdf',
            ),
            'folha_pagamento',
        )

    @patch('empresas.mobile_api.consultar_parcelas_parcsn_serpro')
    def test_client_consults_available_simples_installments(self, consult):
        consult.return_value = {
            'sucesso': True,
            'parcelas': [
                {'parcela': '202612', 'valor': 321.45},
                {'parcela': '202611', 'valor': 298.10},
            ],
        }
        self.authenticate_client()

        response = self.client.post('/api/mobile/parcelamentos-simples/')

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(
            [item['parcela'] for item in response.data['parcelas']],
            ['202611', '202612'],
        )
        self.assertTrue(all(item['arquivo'] is None for item in response.data['parcelas']))
        self.assertTrue(response.data['consultado'])
        self.assertFalse(response.data['ja_gerado'])
        self.assertEqual(SimplesInstallmentSnapshot.objects.filter(empresa=self.company).count(), 1)

        repeated = self.client.post('/api/mobile/parcelamentos-simples/')
        self.assertEqual(repeated.status_code, 200, repeated.data)
        self.assertTrue(repeated.data['ja_gerado'])
        self.assertEqual(repeated.data['mensagem'], 'A consulta já foi gerada para este mês.')

        restored = self.client.get('/api/mobile/parcelamentos-simples/')
        self.assertEqual(restored.status_code, 200, restored.data)
        self.assertTrue(restored.data['consultado'])
        self.assertEqual(len(restored.data['parcelas']), 2)
        consult.assert_called_once_with(self.company.cnpj)

    @patch('empresas.mobile_api.consultar_parcelas_parcsn_serpro')
    def test_no_simples_installment_is_a_successful_empty_result(self, consult):
        consult.return_value = {
            'sucesso': False,
            'erro': 'Não há parcelamento ativo para o contribuinte.',
        }
        self.authenticate_client()

        response = self.client.post('/api/mobile/parcelamentos-simples/')

        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data['consultado'])
        self.assertEqual(response.data['parcelas'], [])
        self.assertTrue(
            SimplesInstallmentSnapshot.objects.filter(empresa=self.company).exists(),
        )

    @patch('empresas.mobile_api.consultar_parcelas_parcsn_serpro')
    def test_installment_consultation_reuses_a_saved_guide(self, consult):
        document_type = TipoDocumento.objects.get(codigo='guia_parcelamento_simples')
        document = DocumentoEmpresa(
            empresa=self.company,
            tipo_documento=document_type,
            folder_key='fiscal_guias',
            nome_arquivo='GUIA_PARCELAMENTO_SN_11111111000111_202611.pdf',
            ano='2026',
            mes='11',
            competencia='202611',
        )
        document.caminho_arquivo.save(
            document.nome_arquivo,
            ContentFile(b'%PDF-1.4\nguia salva'),
            save=True,
        )
        consult.return_value = {
            'sucesso': True,
            'parcelas': [{'parcela': '202611', 'valor': 298.10}],
        }
        self.authenticate_client()

        response = self.client.post('/api/mobile/parcelamentos-simples/')

        item = response.data['parcelas'][0]
        self.assertTrue(item['arquivo'].endswith(f'/api/mobile/files/{document.pk}/'))
        self.assertEqual(item['nome_arquivo'], document.nome_arquivo)

    @patch('empresas.mobile_api.gerar_das_parcsn_serpro')
    def test_installment_download_returns_saved_guide_without_external_call(self, generate):
        document_type = TipoDocumento.objects.get(codigo='guia_parcelamento_simples')
        document = DocumentoEmpresa(
            empresa=self.company,
            tipo_documento=document_type,
            folder_key='fiscal_guias',
            nome_arquivo='GUIA_PARCELAMENTO_SN_11111111000111_202611.pdf',
            ano='2026',
            mes='11',
            competencia='202611',
        )
        document.caminho_arquivo.save(
            document.nome_arquivo,
            ContentFile(b'%PDF-1.4\nguia salva'),
            save=True,
        )
        self.authenticate_client()

        response = self.client.post(
            '/api/mobile/parcelamentos-simples/202611/guia/',
        )

        self.assertEqual(response.status_code, 200)
        generate.assert_not_called()

    def test_client_request_is_bound_to_authenticated_company(self):
        self.authenticate_client()
        response = self.client.post('/api/mobile/solicitacoes-clientes/', {
            'tipo': 'documento', 'assunto': 'Certidão', 'mensagem': 'Preciso da certidão.',
            'empresa': self.other_company.pk,
        })
        self.assertEqual(response.status_code, 201)
        request_id = response.json()['id']
        item = self.company.solicitacoes_clientes.get(pk=request_id)
        self.assertEqual(item.usuario, self.client_user)
        self.assertFalse(self.other_company.solicitacoes_clientes.filter(pk=request_id).exists())

    @patch('empresas.mobile_api.gerar_das_serpro')
    def test_existing_das_is_reused_and_does_not_consume_api_limit(self, generate):
        document = self.create_document(name='DAS_11111111000111_202611.pdf', folder='fiscal_guias')
        self.authenticate_client()
        response = self.client.post('/api/mobile/serpro/gerar-das/', {'periodo': '202611'})
        self.assertEqual(response.status_code, 200)
        generate.assert_not_called()
        self.assertFalse(SimplesApiUsage.objects.exists())
        self.assertEqual(document.empresa, self.company)

    @patch('empresas.mobile_api.gerar_das_serpro')
    def test_monthly_generation_limit_is_enforced(self, generate):
        generate.return_value = {'sucesso': True, 'pdf_content': b'%PDF-1.4\ngerado'}
        self.authenticate_client()
        first = self.client.post('/api/mobile/serpro/gerar-das/', {'periodo': '202610'})
        second = self.client.post('/api/mobile/serpro/gerar-das/', {'periodo': '202609'})
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 429)
        self.assertEqual(generate.call_count, 1)

    @patch('empresas.mobile_api.orquestrar_consulta_extrato')
    def test_existing_statement_is_reused_without_external_call_or_quota(self, statement):
        self.create_document(
            name='EXTRATO_SIMPLES_11111111000111_202611.pdf', folder='fiscal_extratos',
        )
        self.authenticate_client()
        response = self.client.post('/api/mobile/serpro/consultar-extrato/', {'periodo': '202611'})
        self.assertEqual(response.status_code, 200)
        statement.assert_not_called()
        self.assertFalse(SimplesApiUsage.objects.filter(action='gerar_extrato').exists())

    def test_recalculation_requires_saved_das(self):
        self.authenticate_client()
        response = self.client.post('/api/mobile/serpro/recalcular-das/', {'periodo': '202611'})
        self.assertEqual(response.status_code, 400)

    def test_recalculation_preserves_previous_version(self):
        original = self.create_document(
            name='DAS_11111111000111_202611.pdf', folder='fiscal_guias',
        )
        recalculated = save_generated_das(
            self.company.cnpj, '202611', b'%PDF-1.4\nrecalculado', force_new_version=True,
        )
        original.refresh_from_db()

        self.assertEqual(original.status, 'substituido')
        self.assertIn('_V1.pdf', original.nome_arquivo)
        self.assertEqual(recalculated.status, 'disponivel')
        self.assertEqual(recalculated.versao, 2)
        self.assertEqual(recalculated.documento_anterior, original)
