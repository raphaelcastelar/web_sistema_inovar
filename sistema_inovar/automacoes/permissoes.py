"""Permissões do módulo Automações, no mesmo modelo do Monitor Fiscal.

Administradores (is_staff, superusuário ou cargo "admin") têm todas as permissões.
Os cargos fiscal e contábil recebem visualização, pedidos de leitura e evidências.
Escrita, aprovação, controle de execução, custos e configuração exigem a permissão
Django explícita "automacoes.<codigo>", concedida no admin do Django.

Isolamento: o Contech enxerga todas as tarefas do Inovar com uma única chave. Por isso
toda consulta parte dos registros locais filtrados pelas empresas do funcionário.
"""
from django.db.models import Q
from rest_framework.permissions import BasePermission

from empresas.models import Empresa

PERMISSOES = (
    'visualizar_automacoes', 'solicitar_leitura', 'solicitar_escrita', 'aprovar_alteracoes',
    'controlar_execucao', 'ver_evidencias', 'ver_custos', 'configurar_integracao',
)

PADRAO_POR_CARGO = {
    'fiscal': {'visualizar_automacoes', 'solicitar_leitura', 'ver_evidencias'},
    'contabil': {'visualizar_automacoes', 'solicitar_leitura', 'ver_evidencias'},
}


def eh_administrador(usuario):
    return bool(usuario and usuario.is_authenticated and (
        usuario.is_superuser or usuario.is_staff or getattr(usuario, 'cargo', '') == 'admin'
    ))


def tem_permissao(usuario, codigo):
    if not usuario or not usuario.is_authenticated or getattr(usuario, 'cargo', '') == 'cliente':
        return False
    if eh_administrador(usuario):
        return True
    if usuario.has_perm(f'automacoes.{codigo}'):
        return True
    return codigo in PADRAO_POR_CARGO.get(getattr(usuario, 'cargo', ''), set())


def permissoes_do_usuario(usuario):
    return sorted(codigo for codigo in PERMISSOES if tem_permissao(usuario, codigo))


def ve_detalhes_tecnicos(usuario):
    """Código de erro, X-Correlation-Id e id da tarefa no Contech: só administradores."""
    return eh_administrador(usuario) or tem_permissao(usuario, 'configurar_integracao')


def empresas_acessiveis(usuario):
    if not usuario or not usuario.is_authenticated or getattr(usuario, 'cargo', '') == 'cliente':
        return Empresa.objects.none()
    if eh_administrador(usuario):
        return Empresa.objects.all()
    return usuario.empresas_gerenciadas.all()


def solicitacoes_visiveis(usuario):
    """Pedidos que o funcionário pode ver: das empresas dele, ou os próprios sem empresa."""
    from .models import SolicitacaoAutomacao

    if not tem_permissao(usuario, 'visualizar_automacoes'):
        return SolicitacaoAutomacao.objects.none()
    qs = SolicitacaoAutomacao.objects.select_related('empresa', 'solicitante')
    if eh_administrador(usuario):
        return qs
    return qs.filter(
        Q(empresa__in=empresas_acessiveis(usuario)) | Q(empresa__isnull=True, solicitante=usuario)
    )


def pode_acessar_solicitacao(usuario, solicitacao):
    return solicitacoes_visiveis(usuario).filter(pk=solicitacao.pk).exists()


def requer(codigo):
    class _Permissao(BasePermission):
        message = 'Você não possui permissão para esta operação de Automações.'

        def has_permission(self, request, view):
            return tem_permissao(request.user, codigo)

    _Permissao.__name__ = f'Requer_{codigo}'
    return _Permissao
