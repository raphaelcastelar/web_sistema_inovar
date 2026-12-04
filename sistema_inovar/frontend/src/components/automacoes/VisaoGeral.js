import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
    CheckBadgeIcon, CheckCircleIcon, ClockIcon, CurrencyDollarIcon, ExclamationTriangleIcon, PlayCircleIcon,
    PlusCircleIcon, RectangleStackIcon, SignalIcon, SignalSlashIcon, XCircleIcon,
} from '@heroicons/react/24/outline';
import axiosInstance from '../../api/axiosInstance';
import { cardClass, primaryButtonClass } from '../centralShared';
import { Filtros, TabelaSolicitacoes, useOpcoesFiltro } from './Listas';
import {
    API, CabecalhoSecao, Carregando, Indicador, Observacao, Vazio, erroApi, formatarDuracao, useAutomacoes,
} from './shared';

const limpar = (filtros) => Object.fromEntries(Object.entries(filtros).filter(([, v]) => v !== '' && v !== undefined));

const Custos = ({ filtros }) => {
    const [custo, setCusto] = useState(null);
    const [erro, setErro] = useState('');
    useEffect(() => {
        axiosInstance.get(`${API}/custos/`, { params: limpar({ inicio: filtros.inicio, fim: filtros.fim }) })
            .then(({ data }) => { setCusto(data); setErro(''); })
            .catch((e) => setErro(erroApi(e, 'Custo indisponível.')));
    }, [filtros.inicio, filtros.fim]);
    return (
        <div className={`${cardClass} p-4`}>
            <div className="flex items-start justify-between gap-3">
                <p className="text-[11px] font-semibold text-gray-500 dark:text-gray-400">Custo estimado no período</p>
                <CurrencyDollarIcon className="h-5 w-5 text-slate-500" />
            </div>
            {erro ? <p className="mt-2 text-xs text-gray-500">{erro}</p> : (
                <>
                    <p className="mt-2 text-2xl font-semibold tabular-nums">{custo ? `US$ ${Number(custo.estimado_usd || 0).toFixed(2)}` : '…'}</p>
                    <p className="mt-1 text-xs text-gray-500 dark:text-gray-400">
                        Estimativa em dólares feita pelo serviço de automação. {custo?.abrangencia}
                    </p>
                </>
            )}
        </div>
    );
};

const VisaoGeral = () => {
    const { pode, situacao } = useAutomacoes();
    const [filtros, setFiltros] = useState({});
    const [painel, setPainel] = useState(null);
    const [erro, setErro] = useState('');
    const { opcoes, empresas } = useOpcoesFiltro();

    useEffect(() => {
        axiosInstance.get(`${API}/painel/`, { params: limpar(filtros) })
            .then(({ data }) => { setPainel(data); setErro(''); })
            .catch((e) => setErro(erroApi(e)));
    }, [filtros]);

    const podeSolicitar = pode('solicitar_leitura') || pode('solicitar_escrita');
    const ind = painel?.indicadores;
    const servico = painel?.servico || situacao;

    return (
        <div className="space-y-6">
            <CabecalhoSecao titulo="Visão geral" descricao="Indicadores calculados a partir das automações das empresas que você acompanha.">
                {podeSolicitar && (
                    <Link to="/automacoes/nova" className={primaryButtonClass}><PlusCircleIcon className="h-4 w-4" /> Nova automação</Link>
                )}
            </CabecalhoSecao>
            <Filtros filtros={filtros} setFiltros={setFiltros} opcoes={opcoes} empresas={empresas} />
            {erro && <Observacao tom="vermelho">{erro}</Observacao>}
            {!painel && !erro && <Carregando texto="Carregando indicadores..." />}
            {painel && (
                <>
                    <div className="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-8">
                        <Indicador titulo="Total" valor={ind.total} icone={RectangleStackIcon} />
                        <Indicador titulo="Em execução" valor={ind.em_execucao} icone={PlayCircleIcon}
                            detalhe={ind.aguardando_conexao ? `${ind.aguardando_conexao} aguardando conexão com o Domínio` : null} />
                        <Indicador titulo="Aguardando aprovação" valor={ind.aguardando_aprovacao} icone={CheckBadgeIcon} />
                        <Indicador titulo="Concluídas" valor={ind.concluidas} icone={CheckCircleIcon} />
                        <Indicador titulo="Com falha" valor={ind.com_falha} icone={XCircleIcon} alerta={ind.com_falha > 0} />
                        <Indicador titulo="Requer conferência" valor={ind.requer_conferencia} icone={ExclamationTriangleIcon}
                            alerta={ind.requer_conferencia > 0} />
                        <Indicador titulo="Taxa de sucesso" valor={ind.taxa_sucesso === null ? '—' : `${ind.taxa_sucesso}%`}
                            detalhe="Concluídas sobre finalizadas (sem canceladas)" />
                        <Indicador titulo="Tempo médio" valor={formatarDuracao(ind.tempo_medio_segundos)} icone={ClockIcon}
                            detalhe={ind.amostra_tempo_medio ? `${ind.amostra_tempo_medio} concluída(s)` : 'Sem execuções concluídas'} />
                    </div>

                    <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
                        <div className={`${cardClass} flex items-start gap-3 p-4`}>
                            {servico?.disponivel ? <SignalIcon className="h-6 w-6 text-emerald-600" /> : <SignalSlashIcon className="h-6 w-6 text-amber-600" />}
                            <div>
                                <p className="text-sm font-semibold">
                                    {servico?.disponivel ? 'Serviço de automação disponível' : servico?.situacao === 'desativada'
                                        ? 'Integração aguardando liberação' : 'Serviço de automação indisponível'}
                                </p>
                                <p className="mt-1 text-xs text-gray-500 dark:text-gray-400">
                                    {servico?.mensagem || 'Os pedidos são executados um de cada vez; a conexão com o Domínio é mantida pela equipe responsável.'}
                                </p>
                            </div>
                        </div>
                        {pode('ver_custos') && <Custos filtros={filtros} />}
                    </div>

                    <p className="text-xs text-gray-500 dark:text-gray-400">
                        Economia de tempo não é exibida: ainda não há medição real do tempo gasto na tarefa manual equivalente.
                    </p>

                    <div className="space-y-3">
                        <h3 className="text-sm font-semibold">Últimas atividades</h3>
                        <TabelaSolicitacoes itens={painel.ultimas}
                            vazio={<Vazio icone={RectangleStackIcon} titulo="Nenhuma automação ainda" texto="Os pedidos feitos aparecem aqui." />} />
                    </div>
                </>
            )}
        </div>
    );
};

export default VisaoGeral;
