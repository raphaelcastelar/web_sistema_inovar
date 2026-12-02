from django.db import migrations


# Os tipos genéricos antigos ("Outro documento constitutivo/pessoal/fiscal" e
# "Documento contábil")
# dão lugar ao tipo "Outro" de cada pasta. Os documentos que já usavam esses
# tipos passam para o "Outro" da pasta onde estão gravados.
LEGACY_CODES = ('documento_constitutivo', 'documento_pessoal', 'documento_fiscal', 'documento_contabil')


def free_code(folder_key):
    return 'outro' if folder_key == 'outros' else f'outro_{folder_key}'


def replace_legacy_types(apps, schema_editor):
    TipoDocumento = apps.get_model('empresas', 'TipoDocumento')
    DocumentoEmpresa = apps.get_model('empresas', 'DocumentoEmpresa')

    TipoDocumento.objects.filter(codigo='outro').update(nome='Outro')

    free_types = {item.folder_key: item for item in TipoDocumento.objects.filter(codigo__startswith='outro')}
    legacy_documents = DocumentoEmpresa.objects.filter(tipo_documento__codigo__in=LEGACY_CODES)
    for folder_key in legacy_documents.values_list('folder_key', flat=True).distinct():
        target = free_types.get(folder_key)
        if target is None or target.codigo != free_code(folder_key):
            continue
        legacy_documents.filter(folder_key=folder_key).update(tipo_documento=target)

    # Exclui os tipos antigos; se algum documento ainda os usar (pasta fora do
    # catálogo), o tipo só é desativado para não perder o registro.
    TipoDocumento.objects.filter(codigo__in=LEGACY_CODES, documentos__isnull=False).update(ativo=False)
    TipoDocumento.objects.filter(codigo__in=LEGACY_CODES, documentos__isnull=True).delete()


class Migration(migrations.Migration):
    dependencies = [('empresas', '0039_tipo_outro_por_pasta')]
    operations = [migrations.RunPython(replace_legacy_types, migrations.RunPython.noop)]
