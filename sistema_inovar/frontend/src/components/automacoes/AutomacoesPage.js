import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { NavLink, Route, Routes } from 'react-router-dom';
import { motion } from 'framer-motion';
import {
    ChartBarIcon, CheckBadgeIcon, ClockIcon, Cog6ToothIcon, PlayCircleIcon, PlusCircleIcon, RectangleStackIcon,
    SignalIcon, SignalSlashIcon,
} from '@heroicons/react/24/outline';
import axiosInstance from '../../api/axiosInstance';
import { chipClass, chipOff, chipOn } from '../centralShared';
import { API, AutomacoesContexto, Carregando, Observacao } from './shared';
import VisaoGeral from './VisaoGeral';
import NovaAutomacao from './NovaAutomacao';
import { EmExecucao, Historico } from './Listas';
import Aprovacoes from './Aprovacoes';
import Detalhe from './Detalhe';
import Modelos from './Modelos';
import Configuracoes from './Configuracoes';

/* Itens do menu "Automações" (o navbar usa a mesma lista). */
export const SECOES_AUTOMACOES = [
    { rota: '', titulo: 'Visão geral', icone: ChartBarIcon, permissao: 'visualizar_automacoes' },
    { rota: 'nova', titulo: 'Nova automação', icone: PlusCircleIcon, permissao: ['solicitar_leitura', 'solicitar_escrita'] },
    { rota: 'em-execucao', titulo: 'Em execução', icone: PlayCircleIcon, permissao: 'visualizar_automacoes' },
    { rota: 'aprovacoes', titulo: 'Aprovações pendentes', icone: CheckBadgeIcon, permissao: 'aprovar_alteracoes' },
    { rota: 'historico', titulo: 'Histórico', icone: ClockIcon, permissao: 'visualizar_automacoes' },
    { rota: 'modelos', titulo: 'Modelos de configuração', icone: RectangleStackIcon, permissao: 'visualizar_automacoes' },
    { rota: 'configuracoes', titulo: 'Configurações da integração', icone: Cog6ToothIcon, permissao: 'configurar_integracao' },
];

export const podeVerSecao = (secao, pode) => (
    Array.isArray(secao.permissao) ? secao.permissao.some(pode) : pode(secao.permissao)
);

const SemPermissao = () => <Observacao tom="ambar">Você não possui permissão para esta seção de Automações.</Observacao>;

const AutomacoesPage = () => {
    const [contexto, setContexto] = useState(null);
    const [situacao, setSituacao] = useState(null);
    const [erro, setErro] = useState('');

    useEffect(() => {
        axiosInstance.get(`${API}/permissoes/`)
            .then(({ data }) => setContexto(data))
            .catch(() => setErro('Não foi possível carregar as permissões de Automações.'));
    }, []);

    const pode = useCallback((codigo) => (contexto?.permissoes || []).includes(codigo), [contexto]);

    useEffect(() => {
        if (!pode('visualizar_automacoes')) return undefined;
        const carregar = () => axiosInstance.get(`${API}/situacao/`).then(({ data }) => setSituacao(data)).catch(() => {});
        carregar();
        const id = window.setInterval(carregar, 60000);
        return () => window.clearInterval(id);
    }, [pode]);

    const valor = useMemo(() => ({
        permissoes: contexto?.permissoes || [], pode, integracao: contexto?.integracao || {},
        detalhesTecnicos: Boolean(contexto?.detalhes_tecnicos), administrador: Boolean(contexto?.administrador), situacao,
    }), [contexto, pode, situacao]);

    const secoes = SECOES_AUTOMACOES.filter((secao) => podeVerSecao(secao, pode));
    const protegida = (rota, elemento) => {
        const secao = SECOES_AUTOMACOES.find((s) => s.rota === rota);
        return secao && !podeVerSecao(secao, pode) ? <SemPermissao /> : elemento;
    };

    return (
        <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="w-full max-w-none space-y-5 px-0 py-2 text-gray-900 dark:text-gray-100 sm:space-y-6 sm:py-4">
            <div className="flex flex-col gap-4 xl:flex-row xl:items-end xl:justify-between">
                <div>
                    <p className="text-xs font-bold text-brass-600 dark:text-brass-400">Automações</p>
                    <h1 className="mt-2 text-3xl tracking-tight font-semibold text-gray-950 dark:text-white sm:text-4xl">Automações no Domínio</h1>
                    <p className="mt-2 max-w-2xl text-sm text-gray-600 dark:text-gray-400">
                        Peça conferências e alterações na Escrita Fiscal do Domínio sem instalar nada. A execução acontece no servidor; acompanhe aqui e aprove quando for pedido.
                    </p>
                </div>
                {situacao && (
                    <span className={`inline-flex items-center gap-2 self-start rounded-full px-3 py-1.5 text-xs font-semibold ring-1 xl:self-auto ${situacao.disponivel
                        ? 'bg-emerald-50 text-emerald-700 ring-emerald-200 dark:bg-emerald-950/40 dark:text-emerald-300 dark:ring-emerald-900'
                        : 'bg-amber-50 text-amber-700 ring-amber-200 dark:bg-amber-950/40 dark:text-amber-300 dark:ring-amber-900'}`}>
                        {situacao.disponivel ? <SignalIcon className="h-4 w-4" /> : <SignalSlashIcon className="h-4 w-4" />}
                        {situacao.disponivel ? 'Serviço de automação disponível'
                            : situacao.situacao === 'desativada' ? 'Integração aguardando liberação' : 'Serviço de automação indisponível'}
                    </span>
                )}
            </div>

            {erro && <Observacao tom="vermelho">{erro}</Observacao>}
            {!contexto && !erro && <Carregando texto="Carregando Automações..." />}

            {contexto && !pode('visualizar_automacoes') && <SemPermissao />}

            {contexto && pode('visualizar_automacoes') && (
                <AutomacoesContexto.Provider value={valor}>
                    {contexto.integracao && !contexto.integracao.configurada && (
                        <Observacao tom="ambar">
                            A integração com o serviço de automação ainda está aguardando liberação. O histórico e os vínculos com o Domínio podem ser consultados; novos pedidos ficam disponíveis quando a integração for liberada.
                        </Observacao>
                    )}
                    <nav className="flex flex-wrap gap-2" aria-label="Seções de Automações">
                        {secoes.map((secao) => {
                            const Icone = secao.icone;
                            return (
                                <NavLink key={secao.rota} to={secao.rota ? `/automacoes/${secao.rota}` : '/automacoes'} end
                                    className={({ isActive }) => `${chipClass} ${isActive ? chipOn : chipOff}`}>
                                    <Icone className="h-4 w-4" />
                                    {secao.titulo}
                                </NavLink>
                            );
                        })}
                    </nav>
                    <Routes>
                        <Route index element={<VisaoGeral />} />
                        <Route path="nova" element={protegida('nova', <NovaAutomacao />)} />
                        <Route path="em-execucao" element={<EmExecucao />} />
                        <Route path="aprovacoes" element={protegida('aprovacoes', <Aprovacoes />)} />
                        <Route path="historico" element={<Historico />} />
                        <Route path="modelos" element={<Modelos />} />
                        <Route path="configuracoes" element={protegida('configuracoes', <Configuracoes />)} />
                        <Route path="tarefas/:solicitacaoId" element={<Detalhe />} />
                        <Route path="*" element={<Observacao>Seção não encontrada.</Observacao>} />
                    </Routes>
                </AutomacoesContexto.Provider>
            )}
        </motion.div>
    );
};

export default AutomacoesPage;
