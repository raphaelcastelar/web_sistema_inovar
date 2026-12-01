"""Envio periódico dos XMLs à Domínio: fila automática, envio e confirmação dos lotes."""
from django.core.management.base import BaseCommand

from monitor_fiscal import integracao_dominio


class Command(BaseCommand):
    help = 'Envia à Domínio os documentos na fila e confirma os lotes enviados.'

    def handle(self, *args, **options):
        resultado = integracao_dominio.executar_rotina()
        if not resultado.get('configurado'):
            self.stdout.write('Domínio: credenciais de parceiro não configuradas; nada a fazer.')
            return
        self.stdout.write(f'Domínio: {resultado}')
