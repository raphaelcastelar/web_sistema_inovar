"""Estados das tarefas do Contech Agent e os rótulos mostrados ao funcionário.

Os estados vêm da máquina de estados do Contech (fonte da verdade). O Inovar acrescenta
só dois estados locais, para o intervalo entre registrar o pedido e o Contech aceitá-lo:
ENVIANDO e ERRO_ENVIO.
"""

PENDING = 'PENDING'
QUEUED = 'QUEUED'
WAITING_SESSION = 'WAITING_SESSION'
RUNNING = 'RUNNING'
WAITING_AUTHENTICATION = 'WAITING_AUTHENTICATION'
WAITING_APPROVAL = 'WAITING_APPROVAL'
PAUSED = 'PAUSED'
VERIFYING = 'VERIFYING'
COMPLETED = 'COMPLETED'
FAILED = 'FAILED'
CANCELLED = 'CANCELLED'
PARTIAL_COMPLETION = 'PARTIAL_COMPLETION'
REQUIRES_REVIEW = 'REQUIRES_REVIEW'

# Estados locais do Inovar.
ENVIANDO = 'ENVIANDO'
ERRO_ENVIO = 'ERRO_ENVIO'

ROTULOS = {
    ENVIANDO: 'Enviando ao serviço de automação',
    ERRO_ENVIO: 'Não aceita pelo serviço de automação',
    PENDING: 'Recebida',
    QUEUED: 'Na fila',
    WAITING_SESSION: 'Aguardando conexão com o Domínio',
    WAITING_AUTHENTICATION: 'Aguardando conexão com o Domínio',
    RUNNING: 'Em execução',
    WAITING_APPROVAL: 'Aguardando aprovação',
    PAUSED: 'Pausada',
    VERIFYING: 'Conferindo a gravação',
    COMPLETED: 'Concluída',
    FAILED: 'Falhou',
    CANCELLED: 'Cancelada',
    PARTIAL_COMPLETION: 'Concluída parcialmente',
    REQUIRES_REVIEW: 'Requer conferência manual no Domínio',
}

TONS = {
    ENVIANDO: 'azul', PENDING: 'azul', QUEUED: 'azul', RUNNING: 'azul', VERIFYING: 'azul',
    WAITING_SESSION: 'ambar', WAITING_AUTHENTICATION: 'ambar', WAITING_APPROVAL: 'ambar', PAUSED: 'ambar',
    PARTIAL_COMPLETION: 'ambar', REQUIRES_REVIEW: 'ambar',
    COMPLETED: 'verde',
    FAILED: 'vermelho', ERRO_ENVIO: 'vermelho',
    CANCELLED: 'cinza',
}

TERMINAIS = frozenset({COMPLETED, FAILED, CANCELLED, PARTIAL_COMPLETION, REQUIRES_REVIEW, ERRO_ENVIO})
AGUARDANDO_CONEXAO = frozenset({WAITING_SESSION, WAITING_AUTHENTICATION})
# Estados em que a tarefa ainda não terminou (inclui o envio local pendente).
ATIVOS = frozenset(ROTULOS) - TERMINAIS
# "Em execução" na visão geral: ativas que não dependem de uma decisão humana.
EM_EXECUCAO = ATIVOS - {WAITING_APPROVAL}
# Ações de controle permitidas pelo Contech (app/jobs/state.py).
PAUSAVEIS = frozenset({QUEUED, WAITING_SESSION, RUNNING, VERIFYING})
RETOMAVEIS = frozenset({PAUSED})
CANCELAVEIS = frozenset({PENDING, QUEUED, WAITING_SESSION, RUNNING, WAITING_AUTHENTICATION, WAITING_APPROVAL,
                         PAUSED, VERIFYING})

# writeState do Contech.
WRITE_NONE = 'NONE'
WRITE_PREPARED = 'PREPARED'
WRITE_SAVE_ATTEMPTED = 'SAVE_ATTEMPTED'
WRITE_VERIFIED = 'VERIFIED'
WRITE_INSEGUROS = frozenset({WRITE_PREPARED, WRITE_SAVE_ATTEMPTED})

ROTULOS_GRAVACAO = {
    WRITE_NONE: 'Nenhuma gravação no Domínio',
    WRITE_PREPARED: 'Alteração preparada na tela, sem gravar',
    WRITE_SAVE_ATTEMPTED: 'Gravação tentada; resultado incerto',
    WRITE_VERIFIED: 'Gravação conferida após reabrir a tela',
}

# Eventos que geram notificação (o restante, como job.progress, não notifica).
NOTIFICACAO_POR_EVENTO = {
    'job.started': 'inicio',
    'job.waiting_session': 'aguardando_conexao',
    'job.authentication_required': 'aguardando_conexao',
    'job.approval_required': 'aprovacao',
    'job.completed': 'conclusao',
    'job.partial_completion': 'conclusao',
    'job.failed': 'falha',
    'job.requires_review': 'revisao',
    'job.cancelled': 'cancelamento',
}


def rotulo(status):
    return ROTULOS.get(status, status or '—')


def tom(status):
    return TONS.get(status, 'cinza')


def pode_repetir(status, write_state):
    """"Tentar novamente" só quando é certo que nada ficou gravado pela metade.

    REQUIRES_REVIEW nunca: o resultado da gravação é incerto e o funcionário precisa
    conferir no Domínio antes de pedir de novo.
    """
    return status in {FAILED, CANCELLED, ERRO_ENVIO} and (write_state or WRITE_NONE) not in WRITE_INSEGUROS
