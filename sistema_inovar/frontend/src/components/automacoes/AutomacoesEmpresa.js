import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { CpuChipIcon, LinkIcon, PlusCircleIcon } from '@heroicons/react/24/outline';
import axiosInstance from '../../api/axiosInstance';
import { secondaryButtonClass } from '../centralShared';
import { FormularioVinculo } from './Configuracoes';
import { TabelaSolicitacoes } from './Listas';
import { SeloVinculo } from './NovaAutomacao';
import { API, formatarData } from './shared';

/*
 * Bloco "Automações" no cadastro da empresa: vínculo com o Domínio, automações feitas e em
 * andamento, aprovações pendentes, divergências de auditoria e atalho para nova automação.
 * Aparece só para quem tem a permissão de visualizar automações.
 */
const AutomacoesEmpresa = ({ empresaId }) => {
    const [permissoes, setPermissoes] = useState(null);
    const [empresa, setEmpresa] = useState(null);
    const [itens, setItens] = useState([]);
    const [editando, setEditando] = useState(false);

    const carregar = useCallback(() => {
        axiosInstance.get(`${API}/empresas/${empresaId}/vinculo/`).then(({ data }) => setEmpresa(data)).catch(() => setEmpresa(null));
        axiosInstance.get(`${API}/solicitacoes/`, { params: { empresa: empresaId, page_size: 10 } })
            .then(({ data }) => setItens(data.results)).catch(() => setItens([]));
    }, [empresaId]);

    useEffect(() => {
        axiosInstance.get(`${API}/permissoes/`).then(({ data }) => setPermissoes(data.permissoes || [])).catch(() => setPermissoes([]));
    }, []);
    useEffect(() => {
        if (permissoes?.includes('visualizar_automacoes')) carregar();
    }, [permissoes, carregar]);

    if (!permissoes?.includes('visualizar_automacoes') || !empresa) return null;
    const pode = (codigo) => permissoes.includes(codigo);
    const emAndamento = itens.filter((i) => i.ativa).length;
    const aprovacoes = itens.filter((i) => i.aprovacao_pendente).length;
    const divergencias = itens.filter((i) => i.status === 'COMPLETED' && i.divergencias > 0);

    return (
        <section className="mt-8 rounded-2xl border border-gray-200 bg-white p-6 shadow-sm dark:border-gray-700 dark:bg-gray-800">
            <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                    <h2 className="flex items-center gap-2 text-lg font-semibold text-gray-900 dark:text-white"><CpuChipIcon className="h-5 w-5" /> Automações</h2>
                    <p className="mt-1 text-sm text-gray-500 dark:text-gray-400">
                        Domínio: {empresa.vinculo?.codigo_dominio ? `código ${empresa.vinculo.codigo_dominio}` : 'sem vínculo'} · <SeloVinculo vinculo={empresa.vinculo} />
                        {empresa.vinculo?.ultima_validacao && <span className="ml-2 text-xs">última confirmação {formatarData(empresa.vinculo.ultima_validacao, true)}</span>}
                    </p>
                </div>
                <div className="flex flex-wrap gap-2">
                    {pode('configurar_integracao') && (
                        <button type="button" className={secondaryButtonClass} onClick={() => setEditando(true)}>
                            <LinkIcon className="h-4 w-4" /> {empresa.vinculo ? 'Editar vínculo' : 'Vincular ao Domínio'}
                        </button>
                    )}
                    {(pode('solicitar_leitura') || pode('solicitar_escrita')) && empresa.vinculo?.valido && (
                        <Link to={`/automacoes/nova?empresa=${empresaId}`} className={secondaryButtonClass}>
                            <PlusCircleIcon className="h-4 w-4" /> Nova automação
                        </Link>
                    )}
                </div>
            </div>
            <div className="mt-4 flex flex-wrap gap-4 text-sm">
                <span><strong className="tabular-nums">{emAndamento}</strong> em andamento</span>
                <span><strong className="tabular-nums">{aprovacoes}</strong> aguardando aprovação</span>
                <span><strong className="tabular-nums">{divergencias.length}</strong> auditoria(s) com divergência</span>
            </div>
            {divergencias.length > 0 && (
                <ul className="mt-2 list-disc pl-5 text-xs text-amber-700 dark:text-amber-300">
                    {divergencias.map((i) => <li key={i.id}><Link className="underline" to={`/automacoes/tarefas/${i.id}`}>{i.resumo_resultado}</Link></li>)}
                </ul>
            )}
            <div className="mt-4">
                <TabelaSolicitacoes itens={itens} mostrarSolicitante
                    vazio={<p className="px-4 py-6 text-center text-sm text-gray-500">Nenhuma automação para esta empresa.</p>} />
            </div>
            <FormularioVinculo empresa={empresa} aberto={editando} onFechar={() => setEditando(false)} onSalvo={carregar} />
        </section>
    );
};

export default AutomacoesEmpresa;
