from django.db import migrations


# Um tipo "Outro" por pasta. Documentos desse tipo nunca substituem os
# anteriores e aparecem no aplicativo com o nome do próprio arquivo.
FREE_TYPES = (
    ('outro_constitutivos_societario', 'constitutivo', 'constitutivos_societario', 'eventual'),
    ('outro_constitutivos_inscricoes', 'constitutivo', 'constitutivos_inscricoes', 'eventual'),
    ('outro_constitutivos_outros', 'constitutivo', 'constitutivos_outros', 'eventual'),
    ('outro_pessoal_guias', 'pessoal', 'pessoal_guias', 'mensal'),
    ('outro_pessoal_folha_pagamento', 'pessoal', 'pessoal_folha_pagamento', 'mensal'),
    ('outro_pessoal_relatorios', 'pessoal', 'pessoal_relatorios', 'mensal'),
    ('outro_fiscal_xml', 'fiscal', 'fiscal_xml', 'mensal'),
    ('outro_fiscal_guias', 'fiscal', 'fiscal_guias', 'mensal'),
    ('outro_fiscal_extratos', 'fiscal', 'fiscal_extratos', 'mensal'),
    ('outro_fiscal_declaracoes', 'fiscal', 'fiscal_declaracoes', 'anual'),
    ('outro_contabil_balanco_anual', 'contabil', 'contabil_balanco_anual', 'anual'),
    ('outro_contabil_documentos', 'contabil', 'contabil_documentos', 'mensal'),
    ('outro_financeiro_honorarios_mensais', 'financeiro', 'financeiro_honorarios_mensais', 'mensal'),
)


def add_free_types(apps, schema_editor):
    TipoDocumento = apps.get_model('empresas', 'TipoDocumento')
    for code, category, folder_key, periodicity in FREE_TYPES:
        TipoDocumento.objects.update_or_create(
            codigo=code,
            defaults={
                'nome': 'Outro',
                'categoria': category,
                'folder_key': folder_key,
                'periodicidade': periodicity,
                'visivel_app_padrao': True,
                'ativo': True,
            },
        )


def remove_free_types(apps, schema_editor):
    TipoDocumento = apps.get_model('empresas', 'TipoDocumento')
    # Tipos já usados por documentos ficam (FK protegida); só desativa.
    TipoDocumento.objects.filter(
        codigo__in=[item[0] for item in FREE_TYPES], documentos__isnull=False,
    ).update(ativo=False)
    TipoDocumento.objects.filter(
        codigo__in=[item[0] for item in FREE_TYPES], documentos__isnull=True,
    ).delete()


class Migration(migrations.Migration):
    dependencies = [('empresas', '0038_empresa_banco_emissor_boleto')]
    operations = [migrations.RunPython(add_free_types, remove_free_types)]
