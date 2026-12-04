"""Reconciliação periódica com o Contech Agent (cobre webhooks perdidos e pedidos não enviados)."""
from django.core.management.base import BaseCommand

from automacoes import servico


class Command(BaseCommand):
    help = 'Processa webhooks pendentes, reenvia pedidos e sincroniza as tarefas ativas com o Contech Agent.'

    def handle(self, *args, **options):
        resumo = servico.reconciliar()
        if not resumo.get('configurado'):
            self.stdout.write('Automações: integração com o Contech desativada ou sem chave; nada a fazer.')
            return
        self.stdout.write(f'Automações: {resumo}')
