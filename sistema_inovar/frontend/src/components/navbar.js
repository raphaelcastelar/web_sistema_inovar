import React, { useEffect, useMemo, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import {
    HomeIcon,
    UserGroupIcon,
    ClockIcon,
    ArrowLeftOnRectangleIcon,
    BuildingOfficeIcon,
    Cog6ToothIcon,
    DocumentChartBarIcon,
    ExclamationTriangleIcon,
    ClipboardDocumentCheckIcon,
    DocumentMagnifyingGlassIcon,
    DocumentTextIcon,
    CalculatorIcon,
    Bars3Icon,
    XMarkIcon,
    Squares2X2Icon,
    FolderOpenIcon,
    ShieldCheckIcon,
    CurrencyDollarIcon,
    BanknotesIcon,
    ChevronDownIcon,
    TableCellsIcon,
    CalendarDaysIcon,
    CpuChipIcon,
    PlusCircleIcon,
    PlayCircleIcon,
    CheckBadgeIcon,
    RectangleStackIcon,
    ChartBarIcon,
} from '@heroicons/react/24/outline';
import LogoContabilidade from '../assets/logo_contabilidade2.png';
import ThemeToggle from './ThemeToggle';
import axiosInstance from '../api/axiosInstance';
import { usePageAccess } from '../context/PageAccessContext';

const navigationCategories = [
    { title: 'Principal', icon: HomeIcon },
    { title: 'Cadastros', icon: BuildingOfficeIcon },
    { title: 'Arquivo', icon: FolderOpenIcon },
    { title: 'Fiscal', icon: ShieldCheckIcon },
    { title: 'Automações', icon: CpuChipIcon },
    { title: 'Pessoal', icon: UserGroupIcon },
    { title: 'Financeiro', icon: BanknotesIcon },
    { title: 'Documentos', icon: DocumentTextIcon },
    { title: 'Controle', icon: Cog6ToothIcon },
];

const navigationItems = [
    { pageKey: 'inicio', to: '/inicio', icon: HomeIcon, text: 'Início', keywords: 'inicio tarefas atividades agenda compromissos' },
    { pageKey: 'calendario', to: '/calendario', icon: CalendarDaysIcon, text: 'Calendário', keywords: 'calendario agenda tarefas atividades compromissos' },
    { pageKey: 'tarefas', to: '/tarefas', icon: ClipboardDocumentCheckIcon, text: 'Tarefas', keywords: 'tarefas atividades equipe prazos prioridades' },
    { pageKey: 'empresas', to: '/empresas', icon: BuildingOfficeIcon, text: 'Empresas', match: ['/empresas'], keywords: 'clientes cadastro pastas documentos' },
    { pageKey: 'usuarios', to: '/gerenciar-usuarios', icon: UserGroupIcon, text: 'Usuários', match: ['/gerenciar-usuarios'], keywords: 'funcionarios equipe colaboradores' },
    { pageKey: 'carteira', to: '/carteira-empresas', icon: FolderOpenIcon, text: 'Pastas', keywords: 'pastas arquivos empresas documentos' },
    { pageKey: 'historico_whatsapp', to: '/historico-whatsapp', icon: ClockIcon, text: 'Histórico de envios', keywords: 'historico mensagens whatsapp envios' },
    { pageKey: 'monitor_fiscal', to: '/monitor-fiscal', icon: ShieldCheckIcon, text: 'Monitor Fiscal', keywords: 'monitor fiscal nfe nfse cte mdfe xml notas manifestacao sefaz captura' },
    // Menu "Automações": todos usam a página "automacoes"; cada item depende de uma permissão do módulo.
    { pageKey: 'automacoes', to: '/automacoes', exact: true, icon: ChartBarIcon, text: 'Visão geral', automacao: ['visualizar_automacoes'], keywords: 'automacoes automacao dominio escrita fiscal robo visao geral' },
    { pageKey: 'automacoes', to: '/automacoes/nova', icon: PlusCircleIcon, text: 'Nova automação', automacao: ['solicitar_leitura', 'solicitar_escrita'], keywords: 'automacoes nova solicitar dominio auditoria parametro' },
    { pageKey: 'automacoes', to: '/automacoes/em-execucao', icon: PlayCircleIcon, text: 'Em execução', automacao: ['visualizar_automacoes'], match: ['/automacoes/em-execucao'], keywords: 'automacoes execucao fila andamento' },
    { pageKey: 'automacoes', to: '/automacoes/aprovacoes', icon: CheckBadgeIcon, text: 'Aprovações pendentes', automacao: ['aprovar_alteracoes'], keywords: 'automacoes aprovacoes aprovar alteracao proposta' },
    { pageKey: 'automacoes', to: '/automacoes/historico', icon: ClockIcon, text: 'Histórico', automacao: ['visualizar_automacoes'], match: ['/automacoes/historico', '/automacoes/tarefas'], keywords: 'automacoes historico resultado' },
    { pageKey: 'automacoes', to: '/automacoes/modelos', icon: RectangleStackIcon, text: 'Modelos de configuração', automacao: ['visualizar_automacoes'], keywords: 'automacoes modelos padroes configuracao' },
    { pageKey: 'automacoes', to: '/automacoes/configuracoes', icon: Cog6ToothIcon, text: 'Configurações da integração', automacao: ['configurar_integracao'], keywords: 'automacoes configuracoes integracao vinculo dominio' },
    { pageKey: 'central_das', to: '/central-simples', icon: DocumentChartBarIcon, text: 'Central DAS', keywords: 'simples nacional central das apuracao' },
    { pageKey: 'parcelamento_simples', to: '/parcelamento-simples', icon: BanknotesIcon, text: 'Central Parcelamento SN', keywords: 'central parcelamento simples nacional parcelas das parcsn' },
    { pageKey: 'situacao_fiscal', to: '/situacao-fiscal', icon: DocumentMagnifyingGlassIcon, text: 'Situação Fiscal', keywords: 'situacao fiscal sitfis ecac relatorio receita pendencias certidao' },
    { pageKey: 'central_dctfweb', to: '/central-dctfweb', icon: DocumentTextIcon, text: 'Central DCTF-Web', keywords: 'dctfweb darf guia recibo declaracao completa' },
    { pageKey: 'honorarios', to: '/gerenciamento-integrado', icon: Squares2X2Icon, text: 'Honorários', keywords: 'honorarios boletos gestao gerenciamento integrado empresas' },
    { pageKey: 'boletos_empresa', to: '/boletos-por-empresa', icon: FolderOpenIcon, text: 'Boletos por empresa', keywords: 'cliente empresa boletos' },
    { pageKey: 'monitor_boletos', to: '/monitor-boletos', icon: ClipboardDocumentCheckIcon, text: 'Monitor de boletos', keywords: 'monitor acompanhar cobrancas pagamentos' },
    { pageKey: 'inadimplencia', to: '/inadimplencia-boletos', icon: ExclamationTriangleIcon, text: 'Inadimplência', keywords: 'inadimplencia boletos vencidos cobrancas' },
    { pageKey: 'calculadora_honorarios', to: '/calculadora-honorarios', icon: CalculatorIcon, text: 'Proposta Comercial', keywords: 'proposta comercial calculadora calculo honorarios mensalidade' },
    { pageKey: 'relatorios', to: '/relatorios', icon: TableCellsIcon, text: 'Relatórios Excel', keywords: 'relatorios excel planilhas exportar banco dados' },
    { pageKey: 'pro_labore', to: '/gerar-pro-labore', icon: DocumentTextIcon, text: 'Pró-labore', keywords: 'pro labore documento pdf socios' },
    { pageKey: 'faturamento', to: '/relacao-faturamento', icon: CurrencyDollarIcon, text: 'Relação de faturamento', keywords: 'relacao faturamento receita' },
    { pageKey: 'atribuicoes', to: '/gerenciar-atribuicoes', icon: Cog6ToothIcon, text: 'Atribuições', keywords: 'responsaveis tarefas distribuicao' },
    { pageKey: 'gerenciar_paginas', to: '/gerenciar-paginas', icon: ShieldCheckIcon, text: 'Gerenciar páginas', keywords: 'paginas acessos permissoes disponibilidade' },
    { pageKey: 'dashboard', to: '/dashboard', icon: Squares2X2Icon, text: 'Dashboard', keywords: 'dashboard painel resumo indicadores' },
    { pageKey: 'pendencias', to: '/pendencias', icon: ExclamationTriangleIcon, text: 'Pendências', keywords: 'alertas vencimentos tarefas' },
    { pageKey: 'gerenciamento_simples', to: '/gerenciamento/simples-nacional', icon: Cog6ToothIcon, text: 'Gerenciamento do Simples', keywords: 'gerenciamento monitoramento simples nacional' },
];

const Navbar = () => {
    const location = useLocation();
    const navigate = useNavigate();
    const [isMobileOpen, setIsMobileOpen] = useState(false);
    const [currentUser, setCurrentUser] = useState(null);
    const { canAccess, pagesByKey } = usePageAccess();
    const [automacaoPermissoes, setAutomacaoPermissoes] = useState(null);
    const podeAutomacoes = canAccess('automacoes');

    useEffect(() => {
        if (!podeAutomacoes) return;
        axiosInstance.get('/api/automacoes/permissoes/')
            .then((response) => setAutomacaoPermissoes(response.data?.permissoes || []))
            .catch(() => setAutomacaoPermissoes([]));
    }, [podeAutomacoes]);
    const [openSections, setOpenSections] = useState(() => (
        navigationCategories.reduce((acc, section) => ({ ...acc, [section.title]: true }), {})
    ));

    const userDisplayName = useMemo(() => {
        if (!currentUser) return 'Usuário';
        const fullName = `${currentUser.first_name || ''} ${currentUser.last_name || ''}`.trim();
        return fullName || currentUser.username || 'Usuário';
    }, [currentUser]);
    const userInitials = useMemo(() => (
        userDisplayName
            .split(' ')
            .filter(Boolean)
            .slice(0, 2)
            .map((part) => part[0])
            .join('')
            .toUpperCase() || 'U'
    ), [userDisplayName]);
    const visibleNavigationSections = useMemo(() => navigationCategories
        .map((category) => ({
            ...category,
            items: navigationItems
                .filter((item) => canAccess(item.pageKey) && pagesByKey[item.pageKey]?.secao === category.title)
                .filter((item) => !item.automacao || (automacaoPermissoes || []).some((codigo) => item.automacao.includes(codigo)))
                .sort((left, right) => (pagesByKey[left.pageKey]?.ordem || 0) - (pagesByKey[right.pageKey]?.ordem || 0)),
        }))
        .filter((section) => section.items.length > 0), [canAccess, pagesByKey, automacaoPermissoes]);

    useEffect(() => {
        let isMounted = true;

        axiosInstance.get('/api/current-user/')
            .then((response) => {
                if (isMounted) {
                    setCurrentUser(response.data);
                }
            })
            .catch((error) => {
                console.warn('Não foi possível carregar o usuário atual para a navegação.', error);
            });

        return () => {
            isMounted = false;
        };
    }, []);

    const handleLogout = () => {
        localStorage.removeItem('authTokens');
        navigate('/login');
    };

    const closeMobileMenu = () => setIsMobileOpen(false);

    const toggleSection = (sectionTitle) => {
        setOpenSections((current) => ({
            ...current,
            [sectionTitle]: !current[sectionTitle],
        }));
    };

    const NavLink = ({ item }) => {
        const Icon = item.icon;
        const isActive = isItemActive(location.pathname, item);

        return (
            <Link
                to={item.to}
                onClick={closeMobileMenu}
                aria-current={isActive ? 'page' : undefined}
                className={`group relative flex h-8 items-center gap-2.5 rounded-md pl-3 pr-2 text-[13px] transition-colors ${
                    isActive
                        ? 'bg-white/[0.07] font-semibold text-white'
                        : 'font-medium text-slate-200/75 hover:bg-white/[0.04] hover:text-white'
                }`}
            >
                {/* Filete de latão: a "luz" que marca onde o usuário está. */}
                <span
                    aria-hidden="true"
                    className={`absolute inset-y-1.5 left-0 w-[2px] rounded-full transition-opacity ${
                        isActive ? 'bg-brass-400 opacity-100 shadow-[0_0_10px_1px_rgba(196,154,76,0.55)]' : 'opacity-0'
                    }`}
                />
                <Icon className={`h-4 w-4 flex-shrink-0 ${isActive ? 'text-brass-300' : 'text-slate-300/60 group-hover:text-slate-100'}`} />
                <span className="min-w-0 flex-1 truncate">{item.text}</span>
            </Link>
        );
    };

    const sidebar = (
        <aside className="relative flex h-full w-64 flex-col overflow-hidden bg-slate-950 text-white">
            {/* Luz da cúpula: brilho quente que desce do topo e some antes do menu. */}
            <div
                aria-hidden="true"
                className="pointer-events-none absolute inset-x-0 top-0 h-56 bg-[radial-gradient(ellipse_70%_60%_at_30%_0%,rgba(196,154,76,0.16),transparent_70%)]"
            />
            <div aria-hidden="true" className="pointer-events-none absolute inset-y-0 right-0 w-px bg-white/[0.06]" />

            <div className="relative flex min-h-16 flex-shrink-0 items-center px-4 pb-2 pt-4">
                <img
                    src={LogoContabilidade}
                    alt="Inovar Contabilidade"
                    className="block h-auto max-h-16 w-[8.5rem] object-contain object-left"
                />
            </div>

            <nav aria-label="Menu principal" className="navbar-scroll relative flex-1 overflow-y-auto px-3 pb-3">
                {visibleNavigationSections.map((section) => {
                    const isOpen = openSections[section.title];
                    const hasActiveItem = section.items.some((item) => isItemActive(location.pathname, item));
                    const sectionId = `menu-secao-${section.title.toLowerCase()}`;

                    return (
                        <section key={section.title} className="border-t border-white/[0.06] py-2 first:border-t-0">
                            <button
                                type="button"
                                onClick={() => toggleSection(section.title)}
                                className={`flex h-7 w-full items-center gap-2 rounded-md px-3 text-left text-xs font-semibold transition-colors hover:text-white ${
                                    hasActiveItem ? 'text-brass-200' : 'text-slate-300/55'
                                }`}
                                aria-expanded={Boolean(isOpen)}
                                aria-controls={sectionId}
                            >
                                <span className="min-w-0 flex-1 truncate">{section.title}</span>
                                <ChevronDownIcon className={`h-3.5 w-3.5 flex-shrink-0 transition-transform ${isOpen ? '' : '-rotate-90'}`} />
                            </button>
                            {isOpen && (
                                <div id={sectionId} className="mt-0.5 space-y-px">
                                    {section.items.map((item) => (
                                        <NavLink key={item.to} item={item} />
                                    ))}
                                </div>
                            )}
                        </section>
                    );
                })}
            </nav>

            <div className="relative flex-shrink-0 border-t border-white/[0.07] px-3 py-3">
                <div className="flex items-center gap-3">
                    <div className="flex h-9 w-9 flex-shrink-0 items-center justify-center rounded-full bg-slate-800 text-xs font-bold text-brass-200 ring-1 ring-brass-400/40">
                        {userInitials}
                    </div>
                    <p className="min-w-0 flex-1 truncate text-sm font-semibold text-white" title={userDisplayName}>
                        {userDisplayName}
                    </p>
                    <ThemeToggle />
                    <button
                        type="button"
                        onClick={handleLogout}
                        className="flex h-7 w-7 items-center justify-center rounded-md text-slate-300/70 transition-colors hover:bg-white/10 hover:text-white"
                        title="Sair do sistema"
                        aria-label="Sair do sistema"
                    >
                        <ArrowLeftOnRectangleIcon className="h-4 w-4" />
                    </button>
                </div>
            </div>
        </aside>
    );

    return (
        <>
            <div className="fixed left-0 top-0 z-40 hidden h-screen lg:block">
                {sidebar}
            </div>

            <header className="fixed left-0 right-0 top-0 z-40 flex h-16 items-center justify-between gap-3 bg-slate-950 px-3 text-white lg:hidden">
                <button
                    type="button"
                    onClick={() => setIsMobileOpen(true)}
                    className="rounded-md p-2 text-slate-200 hover:bg-white/10"
                    aria-label="Abrir menu"
                >
                    <Bars3Icon className="h-6 w-6" />
                </button>
                <img src={LogoContabilidade} alt="Inovar Contabilidade" className="h-10 w-auto object-contain" />
                <ThemeToggle />
            </header>

            {isMobileOpen && (
                <div className="fixed inset-0 z-50 lg:hidden">
                    <button
                        type="button"
                        className="absolute inset-0 bg-gray-950/60"
                        onClick={closeMobileMenu}
                        aria-label="Fechar menu"
                    />
                    <div className="relative h-full w-72 max-w-[88vw]">
                        {sidebar}
                        <button
                            type="button"
                            onClick={closeMobileMenu}
                            className="absolute right-3 top-3 rounded-md bg-white/10 p-2 text-white hover:bg-white/20"
                            aria-label="Fechar menu"
                        >
                            <XMarkIcon className="h-5 w-5" />
                        </button>
                    </div>
                </div>
            )}
        </>
    );
};

const isItemActive = (pathname, item) => {
    const isCompanyFolderPath = /^\/empresas\/[^/]+\/pastas(?:\/|$)/.test(pathname);

    if (isCompanyFolderPath) {
        return item.pageKey === 'carteira';
    }

    if (item.to === '/' || item.exact) {
        return pathname === item.to;
    }

    const matches = item.match || [item.to];
    return matches.some((path) => pathname === path || pathname.startsWith(`${path}/`));
};

export default Navbar;
