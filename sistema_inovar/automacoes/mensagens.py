"""Mensagens ao funcionário para cada tipo de erro (seção 22 do escopo da integração).

O funcionário não precisa saber o que é Claude, tokens ou RPA. Detalhes técnicos
(código, X-Correlation-Id) só vão para administradores.
"""
from .contech import cliente

INDISPONIVEL = 'O serviço de automação está indisponível no momento. O restante do Inovar continua funcionando.'

POR_TIPO = {
    'nao_configurado': 'A integração com o serviço de automação ainda não foi liberada.',
    'comunicacao': INDISPONIVEL,
    'limite_requisicoes': 'O serviço de automação está recebendo muitos pedidos. Tente de novo em instantes.',
    'autenticacao': 'O Inovar não está autorizado no serviço de automação. Avise o administrador.',
    'nao_encontrado': 'A tarefa não foi encontrada no serviço de automação.',
    'conflito': 'A tarefa não permite esta ação no estado atual.',
    'validacao': 'O serviço de automação recusou os dados do pedido.',
    'resposta_invalida': 'O serviço de automação respondeu de forma inesperada. Tente de novo mais tarde.',
}

POR_CODIGO = {
    'SESSION_UNAVAILABLE': 'Aguardando conexão com o Domínio.',
    'BUDGET_EXCEEDED': 'O limite de consumo do serviço de automação foi atingido. Fale com o administrador.',
    'POLICY_VIOLATION': 'A ação foi bloqueada pelas regras de segurança da automação.',
    'INVALID_STATE_TRANSITION': 'A tarefa não permite esta ação no estado atual.',
    'IDEMPOTENCY_CONFLICT': 'Este pedido já foi enviado com outros dados. Faça um novo pedido.',
    'EXECUTOR_ERROR': 'Houve uma falha ao operar a tela do Domínio.',
    'JOB_TIMEOUT': 'A execução passou do tempo limite.',
    'JOB_INTERRUPTED': 'A execução foi interrompida.',
    'INTERNAL_ERROR': 'Erro interno do serviço de automação.',
    'WRONG_COMPANY': 'A empresa aberta no Domínio não era a solicitada. Nada foi alterado.',
    'TEMPLATE_NOT_FOUND': 'O modelo de configuração escolhido não está mais ativo.',
    'NOT_IMPLEMENTED': 'Esta automação ainda está em desenvolvimento.',
    'ALREADY_REGISTERED': 'Esta empresa já está cadastrada no Domínio. Nada foi gravado.',
    'CNPJ_MISMATCH': 'O CNPJ enviado não confere com o da empresa. Nada foi gravado.',
}


def do_erro(erro):
    """Mensagem amigável para uma exceção do cliente."""
    if isinstance(erro, cliente.ContechErro):
        if erro.codigo in POR_CODIGO:
            return POR_CODIGO[erro.codigo]
        return POR_TIPO.get(erro.tipo, 'Não foi possível concluir a operação no serviço de automação.')
    return 'Não foi possível concluir a operação.'


def do_codigo(codigo, padrao='A automação falhou.'):
    """Mensagem para o error.code de uma tarefa que terminou em FAILED."""
    if not codigo:
        return padrao
    if codigo in POR_CODIGO:
        return POR_CODIGO[codigo]
    if codigo.startswith('AGENT_'):
        return 'A automação não conseguiu concluir a leitura da tela do Domínio.'
    return padrao


def tecnico(erro):
    if not isinstance(erro, cliente.ContechErro):
        return {}
    return {
        'codigo': erro.codigo or erro.tipo,
        'http_status': erro.http_status,
        'correlation_id': erro.correlation_id,
        'mensagem': erro.mensagem,
        'detalhes': erro.detalhes,
    }
