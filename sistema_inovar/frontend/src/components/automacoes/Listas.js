import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowPathIcon, ChevronRightIcon, ClockIcon, ExclamationTriangleIcon, PlayCircleIcon } from '@heroicons/react/24/outline';
import axiosInstance from '../../api/axiosInstance';
import { controlClass, labelClass, secondaryButtonClass } from '../centralShared';
import {
    API, CabecalhoSecao, Carregando, Observacao, ROTULOS_ACESSO, SeloStatus, Tabela, Vazio, erroApi, formatarData,
    formatarDuracao, tdClass, usePolling,
} from './shared';

export const OPCOES_STATUS = [
    ['QUEUED,PENDING,ENVIANDO', 'Na fila'],
    ['WAITING_SESSION,WAITING_AUTHENTICATION', 'Aguardando conexão com o Domínio'],
    ['RUNNING,VERIFYING', 'Em execução'],
    ['WAITING_APPROVAL', 'Aguardando aprovação'],
    ['PAUSED', 'Pausada'],
    ['COMPLETED', 'Concluída'],
    ['PARTIAL_COMPLETION', 'Concluída parcialmente'],
    ['REQUIRES_REVIEW', 'Requer conferência manual'],
    ['FAILED,ERRO_ENVIO', 'Falhou'],
    ['CANCELLED', 'Cancelada'],
];

/* Filtros comuns (período, empresa, funcionário, tipo e status). */
export const Filtros = ({ filtros, setFiltros, opcoes, empresas, semStatus }) => {
    const campo = (nome) => ({
        value: filtros[nome] || '',
        onChange: (e) => setFiltros((atual) => ({ ...atual, [nome]: e.target.value })),
        className: controlClass,
    });
    return (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-6">
            <div><label className={labelClass}>De</label><input type="date" {...campo('inicio')} /></div>
            <div><label className={labelClass}>Até</label><input type="date" {...campo('fim')} /></div>
            <div>
                <label className={labelClass}>Empresa</label>
                <select {...campo('empresa')}>
                    <option value="">Todas</option>
                    {(empresas || []).map((e) => <option key={e.id} value={e.id}>{e.nome}</option>)}
                </select>
            </div>
            <div>
                <label className={labelClass}>Funcionário</label>
                <select {...campo('solicitante')}>
                    <option value="">Todos</option>
                    {(opcoes?.solicitantes || []).map((u) => <option key={u.id} value={u.id}>{u.nome}</option>)}
                </select>
            </div>
            <div>
                <label className={labelClass}>Operação</label>
                <select {...campo('tipo')}>
                    <option value="">Todas</option>
                    {(opcoes?.tipos || []).map((t) => <option key={t} value={t}>{opcoes?.titulos?.[t] || t}</option>)}
                </select>
            </div>
            {!semStatus && (
                <div>
                    <label className={labelClass}>Situação</label>
                    <select {...campo('status')}>
                        <option value="">Todas</option>
                        {OPCOES_STATUS.map(([valor, rotulo]) => <option key={valor} value={valor}>{rotulo}</option>)}
                    </select>
                </div>
            )}
        </div>
    );
};

export const useOpcoesFiltro = () => {
    const [opcoes, setOpcoes] = useState(null);
    const [empresas, setEmpresas] = useState([]);
    useEffect(() => {
        axiosInstance.get(`${API}/painel/`).then(({ data }) => setOpcoes(data.filtros)).catch(() => {});
        axiosInstance.get(`${API}/empresas/`, { params: { limite: 500 } }).then(({ data }) => setEmpresas(data.itens)).catch(() => {});
    }, []);
    return { opcoes, empresas };
};

export const TabelaSolicitacoes = ({ itens, vazio, rodape, mostrarSolicitante = true }) => (
    <Tabela
        colunas={[
            { titulo: 'Empresa' }, { titulo: 'Operação' }, ...(mostrarSolicitante ? [{ titulo: 'Solicitante' }] : []),
            { titulo: 'Solicitada em' }, { titulo: 'Duração' }, { titulo: 'Situação' }, { titulo: 'Resultado' }, { titulo: '' },
        ]}
        rodape={rodape}
        vazio={!itens.length ? vazio : null}
    >
        {itens.map((item) => (
            <tr key={item.id} className="hover:bg-gray-50 dark:hover:bg-gray-800/40">
                <td className={tdClass}>
                    <span className="block font-medium text-gray-900 dark:text-gray-100">{item.empresa?.nome || 'Sem empresa'}</span>
                    {item.codigo_dominio && <span className="text-xs text-gray-500">Domínio {item.codigo_dominio}</span>}
                </td>
                <td className={tdClass}>
                    <span className="block">{item.titulo}</span>
                    <span className="text-xs text-gray-500">{ROTULOS_ACESSO[item.acesso]}{item.experimental ? ' · experimental' : ''}</span>
                </td>
                {mostrarSolicitante && <td className={tdClass}>{item.solicitante?.nome}</td>}
                <td className={`${tdClass} whitespace-nowrap`}>{formatarData(item.solicitada_em, true)}</td>
                <td className={`${tdClass} whitespace-nowrap tabular-nums`}>{formatarDuracao(item.duracao_segundos)}</td>
                <td className={tdClass}>
                    <SeloStatus item={item} />
                    {item.progresso !== null && item.progresso !== undefined && item.ativa && (
                        <span className="ml-2 text-xs tabular-nums text-gray-500">{item.progresso}%</span>
                    )}
                </td>
                <td className={`${tdClass} max-w-xs text-xs text-gray-600 dark:text-gray-300`}>
                    {item.requer_conferencia && <ExclamationTriangleIcon className="mr-1 inline h-4 w-4 text-amber-500" />}
                    {item.resumo_resultado || item.erro_mensagem || (item.ativa ? item.mensagem : '') || '—'}
                </td>
                <td className={`${tdClass} text-right`}>
                    <Link to={`/automacoes/tarefas/${item.id}`} className={secondaryButtonClass}>
                        Abrir <ChevronRightIcon className="h-4 w-4" />
                    </Link>
                </td>
            </tr>
        ))}
    </Tabela>
);

const useLista = (parametros, polling) => {
    const [dados, setDados] = useState(null);
    const [erro, setErro] = useState('');
    const [pagina, setPagina] = useState(1);
    const chave = JSON.stringify(parametros);

    const carregar = useCallback(() => {
        const params = { ...JSON.parse(chave), page: pagina };
        Object.keys(params).forEach((k) => (params[k] === '' || params[k] === undefined) && delete params[k]);
        return axiosInstance.get(`${API}/solicitacoes/`, { params })
            .then(({ data }) => { setDados(data); setErro(''); })
            .catch((e) => setErro(erroApi(e, 'Não foi possível carregar as automações.')));
    }, [chave, pagina]);

    useEffect(() => { carregar(); }, [carregar]);
    useEffect(() => { setPagina(1); }, [chave]);
    const temAtivas = Boolean(dados?.results?.some((item) => item.ativa));
    usePolling(carregar, polling && temAtivas);
    return { dados, erro, pagina, setPagina, carregar };
};

const Paginacao = ({ dados, pagina, setPagina }) => (
    <>
        <span>{dados.count} automação(ões)</span>
        <span className="flex gap-2">
            <button type="button" className={secondaryButtonClass} disabled={!dados.previous} onClick={() => setPagina(pagina - 1)}>Anterior</button>
            <button type="button" className={secondaryButtonClass} disabled={!dados.next} onClick={() => setPagina(pagina + 1)}>Próxima</button>
        </span>
    </>
);

export const EmExecucao = () => {
    const { dados, erro, pagina, setPagina, carregar } = useLista({ grupo: 'ativas' }, true);
    return (
        <div className="space-y-4">
            <CabecalhoSecao titulo="Em execução"
                descricao="Pedidos ainda não finalizados. A execução é feita uma de cada vez: esperar na fila ou pela conexão com o Domínio é normal. A lista se atualiza sozinha.">
                <button type="button" className={secondaryButtonClass} onClick={carregar}><ArrowPathIcon className="h-4 w-4" /> Atualizar</button>
            </CabecalhoSecao>
            {erro && <Observacao tom="vermelho">{erro}</Observacao>}
            {!dados && !erro && <Carregando />}
            {dados && (
                <TabelaSolicitacoes itens={dados.results}
                    rodape={<Paginacao dados={dados} pagina={pagina} setPagina={setPagina} />}
                    vazio={<Vazio icone={PlayCircleIcon} titulo="Nenhuma automação em andamento" texto="Os pedidos em fila, em execução ou aguardando aprovação aparecem aqui." />} />
            )}
        </div>
    );
};

export const Historico = () => {
    const [filtros, setFiltros] = useState({});
    const { opcoes, empresas } = useOpcoesFiltro();
    const { dados, erro, pagina, setPagina } = useLista(filtros, true);
    return (
        <div className="space-y-4">
            <CabecalhoSecao titulo="Histórico" descricao="Automações das empresas que você acompanha." />
            <Filtros filtros={filtros} setFiltros={setFiltros} opcoes={opcoes} empresas={empresas} />
            {erro && <Observacao tom="vermelho">{erro}</Observacao>}
            {!dados && !erro && <Carregando />}
            {dados && (
                <TabelaSolicitacoes itens={dados.results}
                    rodape={<Paginacao dados={dados} pagina={pagina} setPagina={setPagina} />}
                    vazio={<Vazio icone={ClockIcon} titulo="Nenhuma automação encontrada" texto="Ajuste os filtros ou faça um novo pedido." />} />
            )}
        </div>
    );
};
