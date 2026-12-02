import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import axiosInstance from '../api/axiosInstance';
import {
    ArrowPathIcon,
    BuildingOffice2Icon,
    ChartBarIcon,
    CheckCircleIcon,
    ClipboardDocumentCheckIcon,
    ClipboardDocumentIcon,
    ClockIcon,
    DocumentTextIcon,
    ExclamationTriangleIcon,
    FunnelIcon,
    InformationCircleIcon,
    MagnifyingGlassIcon,
    PaperAirplaneIcon,
    XCircleIcon,
} from '@heroicons/react/24/outline';

const monthNames = [
    'Janeiro', 'Fevereiro', 'Março', 'Abril', 'Maio', 'Junho',
    'Julho', 'Agosto', 'Setembro', 'Outubro', 'Novembro', 'Dezembro',
];

const generateMonthOptions = () => {
    const options = [];
    const date = new Date();

    for (let i = 0; i < 12; i += 1) {
        date.setDate(1);
        const year = date.getFullYear();
        const month = String(date.getMonth() + 1).padStart(2, '0');

        options.push({
            value: `${year}-${month}`,
            label: `${monthNames[Number(month) - 1]} de ${year}`,
        });
        date.setMonth(date.getMonth() - 1);
    }

    return options;
};

const normalizeRows = (data) => {
    if (Array.isArray(data)) return data;
    if (Array.isArray(data?.results)) return data.results;
    return [];
};

const normalizeStatus = (status) => String(status || '').trim().toLowerCase();

const getEventDate = (item) => item.data_envio || item.data_hora;

const formatDateTime = (value) => {
    if (!value) return '-';
    const parsed = new Date(value);
    if (Number.isNaN(parsed.getTime())) return '-';
    return parsed.toLocaleString('pt-BR', {
        day: '2-digit',
        month: '2-digit',
        year: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
    });
};

const formatDayLabel = (key) => {
    if (key === 'sem-data') return 'Sem data';
    const [year, month, day] = key.split('-');
    const parsed = new Date(Number(year), Number(month) - 1, Number(day));
    return parsed.toLocaleDateString('pt-BR', {
        weekday: 'long',
        day: '2-digit',
        month: 'long',
    });
};

const formatPhone = (value) => {
    const digits = String(value || '').replace(/\D/g, '');
    if (!digits) return '-';
    if (digits.length === 13) return `+${digits.slice(0, 2)} (${digits.slice(2, 4)}) ${digits.slice(4, 9)}-${digits.slice(9)}`;
    if (digits.length === 12) return `+${digits.slice(0, 2)} (${digits.slice(2, 4)}) ${digits.slice(4, 8)}-${digits.slice(8)}`;
    if (digits.length === 11) return `(${digits.slice(0, 2)}) ${digits.slice(2, 7)}-${digits.slice(7)}`;
    if (digits.length === 10) return `(${digits.slice(0, 2)}) ${digits.slice(2, 6)}-${digits.slice(6)}`;
    return value || '-';
};

const getFileKind = (filename) => {
    const value = String(filename || '').toLowerCase();
    if (value.includes('boleto') || value.includes('honorario') || value.includes('honorário')) return 'Boleto';
    if (value.includes('das') || value.includes('simples')) return 'Simples';
    if (value.includes('dp') || value.includes('folha') || value.includes('prolabore') || value.includes('pro-labore')) return 'DP';
    return 'Documento';
};

const pct = (part, total) => (total ? Math.round((part / total) * 100) : 0);

const StatTile = ({ icon: Icon, label, value, detail, tone = 'slate' }) => {
    const toneClass = {
        slate: 'bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-200',
        green: 'bg-emerald-100 text-emerald-700 dark:bg-emerald-950/50 dark:text-emerald-300',
        red: 'bg-rose-100 text-rose-700 dark:bg-rose-950/50 dark:text-rose-300',
        amber: 'bg-amber-100 text-amber-700 dark:bg-amber-950/50 dark:text-amber-300',
    }[tone];

    return (
        <div className="rounded-lg border border-gray-200 bg-white p-4 shadow-sm dark:border-gray-800 dark:bg-gray-900">
            <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                    <p className="text-xs font-bold text-gray-500 dark:text-gray-400">{label}</p>
                    <p className="mt-3 text-2xl font-bold text-gray-950 dark:text-white">{value}</p>
                </div>
                <div className={`rounded-md p-2.5 ${toneClass}`}>
                    <Icon className="h-5 w-5" />
                </div>
            </div>
            {detail && <p className="mt-3 text-xs text-gray-500 dark:text-gray-400">{detail}</p>}
        </div>
    );
};

const StatusBadge = ({ status }) => {
    const success = normalizeStatus(status) === 'sucesso';
    return (
        <span className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-bold ${
            success
                ? 'bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200 dark:bg-emerald-950/40 dark:text-emerald-300 dark:ring-emerald-900'
                : 'bg-rose-50 text-rose-700 ring-1 ring-rose-200 dark:bg-rose-950/40 dark:text-rose-300 dark:ring-rose-900'
        }`}>
            {success ? <CheckCircleIcon className="h-4 w-4" /> : <XCircleIcon className="h-4 w-4" />}
            {success ? 'Sucesso' : 'Falha'}
        </span>
    );
};

const PAGE_SIZE = 50;

const EMPTY_RESUMO = {
    total: 0,
    sucesso: 0,
    falha: 0,
    empresas: 0,
    arquivos: 0,
    tipos: [],
    dias: [],
    ultimo: null,
    falhas_recentes: [],
};

// O backend devolve a URL completa do próximo lote; usamos só o cursor para manter
// a chamada relativa ao host atual (evita depender do Host visto pelo proxy).
const extractCursor = (nextUrl) => {
    if (!nextUrl) return null;
    try {
        return new URL(nextUrl, window.location.origin).searchParams.get('cursor');
    } catch {
        return null;
    }
};

const useDebouncedValue = (value, delay) => {
    const [debounced, setDebounced] = useState(value);
    useEffect(() => {
        const timeoutId = window.setTimeout(() => setDebounced(value), delay);
        return () => window.clearTimeout(timeoutId);
    }, [value, delay]);
    return debounced;
};

const HistoricoWhatsApp = ({ companyName: companyNameProp = null }) => {
    const [rows, setRows] = useState([]);
    const [nextCursor, setNextCursor] = useState(null);
    const [resumo, setResumo] = useState(EMPTY_RESUMO);
    const [loadingRows, setLoadingRows] = useState(true);
    const [loadingResumo, setLoadingResumo] = useState(true);
    const [loadingMore, setLoadingMore] = useState(false);
    const [error, setError] = useState(null);
    const [copiedId, setCopiedId] = useState(null);
    const [searchTerm, setSearchTerm] = useState(companyNameProp || '');
    const [filter, setFilter] = useState({ year: '', month: '', status: '' });
    const [activeQuickFilter, setActiveQuickFilter] = useState('all');
    const requestIdRef = useRef(0);
    const sentinelRef = useRef(null);

    const debouncedSearch = useDebouncedValue(searchTerm.trim(), 350);
    const monthOptions = useMemo(() => generateMonthOptions(), []);
    const selectedMonthValue = filter.year && filter.month ? `${filter.year}-${String(filter.month).padStart(2, '0')}` : '';

    const queryParams = useMemo(() => {
        const params = {};
        if (filter.year) params.year = filter.year;
        if (filter.month) params.month = filter.month;
        if (filter.status) params.status = filter.status;
        if (debouncedSearch) params.search = debouncedSearch;
        return params;
    }, [filter, debouncedSearch]);

    // Indicadores e primeiro lote saem em paralelo; respostas de filtros antigos são descartadas.
    const loadHistorico = useCallback(() => {
        const requestId = requestIdRef.current + 1;
        requestIdRef.current = requestId;
        const isCurrent = () => requestIdRef.current === requestId;

        setLoadingRows(true);
        setLoadingResumo(true);
        setLoadingMore(false);
        setError(null);

        axiosInstance.get('/api/historico-envios/', { params: { ...queryParams, paginated: 'true', page_size: PAGE_SIZE } })
            .then((response) => {
                if (!isCurrent()) return;
                setRows(normalizeRows(response.data));
                setNextCursor(extractCursor(response.data?.next));
            })
            .catch((err) => {
                if (!isCurrent()) return;
                console.error('Erro ao buscar histórico:', err);
                setRows([]);
                setNextCursor(null);
                setError('Não foi possível carregar o histórico de envios. Tente atualizar a página.');
            })
            .finally(() => {
                if (isCurrent()) setLoadingRows(false);
            });

        axiosInstance.get('/api/historico-envios/resumo/', { params: queryParams })
            .then((response) => {
                if (isCurrent()) setResumo({ ...EMPTY_RESUMO, ...response.data });
            })
            .catch((err) => {
                if (!isCurrent()) return;
                console.error('Erro ao buscar o resumo do histórico:', err);
                setResumo(EMPTY_RESUMO);
            })
            .finally(() => {
                if (isCurrent()) setLoadingResumo(false);
            });
    }, [queryParams]);

    useEffect(() => {
        loadHistorico();
    }, [loadHistorico]);

    const loadMore = useCallback(() => {
        if (!nextCursor || loadingMore || loadingRows) return;
        const requestId = requestIdRef.current;
        setLoadingMore(true);
        axiosInstance.get('/api/historico-envios/', {
            params: { ...queryParams, paginated: 'true', page_size: PAGE_SIZE, cursor: nextCursor },
        })
            .then((response) => {
                if (requestIdRef.current !== requestId) return;
                const novos = normalizeRows(response.data);
                setRows((current) => {
                    const ids = new Set(current.map((item) => item.id));
                    return [...current, ...novos.filter((item) => !ids.has(item.id))];
                });
                setNextCursor(extractCursor(response.data?.next));
            })
            .catch((err) => {
                if (requestIdRef.current !== requestId) return;
                console.error('Erro ao carregar mais envios:', err);
                setError('Não foi possível carregar mais envios. Use "Carregar mais" para tentar de novo.');
            })
            .finally(() => {
                if (requestIdRef.current === requestId) setLoadingMore(false);
            });
    }, [nextCursor, loadingMore, loadingRows, queryParams]);

    // Carrega o próximo lote quando o fim da lista se aproxima da tela.
    useEffect(() => {
        const sentinel = sentinelRef.current;
        if (!sentinel || !nextCursor || typeof IntersectionObserver === 'undefined') return undefined;
        const observer = new IntersectionObserver((entries) => {
            if (entries.some((entry) => entry.isIntersecting)) loadMore();
        }, { rootMargin: '600px 0px' });
        observer.observe(sentinel);
        return () => observer.disconnect();
    }, [loadMore, nextCursor]);

    const summary = useMemo(() => ({
        total: resumo.total,
        success: resumo.sucesso,
        failure: resumo.falha,
        empresas: resumo.empresas,
        files: resumo.arquivos,
        rate: pct(resumo.sucesso, resumo.total),
        last: resumo.ultimo,
    }), [resumo]);

    const groupedByDay = useMemo(() => resumo.dias.map((dia) => {
        const key = dia.dia || 'sem-data';
        return { key, label: formatDayLabel(key), total: dia.total, success: dia.sucesso, failure: dia.falha };
    }), [resumo]);

    const kindSummary = useMemo(
        () => resumo.tipos.map((item) => ({ label: item.tipo, count: item.quantidade })),
        [resumo]
    );

    const visibleFailures = resumo.falhas_recentes;
    const loading = loadingRows || loadingResumo;
    const showNumber = (value) => (loadingResumo ? '–' : value);

    const copyToClipboard = (text, id) => {
        navigator.clipboard.writeText(text).then(() => {
            setCopiedId(id);
            setTimeout(() => setCopiedId(null), 2000);
        }, () => {
            alert('Falha ao copiar o ID.');
        });
    };

    const setQuickFilter = (status) => {
        setActiveQuickFilter(status || 'all');
        setFilter((prev) => ({ ...prev, status: status || '' }));
    };

    const handleMonthFilterChange = (value) => {
        setActiveQuickFilter('');
        if (!value) {
            setFilter((prev) => ({ ...prev, year: '', month: '' }));
            return;
        }

        const [year, month] = value.split('-');
        setFilter((prev) => ({ ...prev, year, month }));
    };

    const clearFilters = () => {
        setFilter({ year: '', month: '', status: '' });
        setActiveQuickFilter('all');
        setSearchTerm(companyNameProp || '');
    };

    const healthTone = summary.rate >= 90 ? 'text-emerald-600 dark:text-emerald-300' : summary.rate >= 70 ? 'text-amber-600 dark:text-amber-300' : 'text-rose-600 dark:text-rose-300';

    return (
        <div className="w-full max-w-none space-y-5 px-0 py-2 text-gray-900 dark:text-gray-100 sm:space-y-6 sm:py-4">
            <div className="flex flex-col gap-4 xl:flex-row xl:items-end xl:justify-between">
                <div className="min-w-0">
                    <p className="text-xs font-bold text-emerald-600 dark:text-emerald-300">Comunicação</p>
                    <h1 className="mt-2 text-3xl tracking-tight font-semibold text-gray-950 dark:text-white sm:text-4xl">Histórico de envios</h1>
                    <p className="mt-2 max-w-3xl text-sm text-gray-600 dark:text-gray-400">
                        Leitura rápida dos envios, falhas, empresas acionadas e documentos disparados.
                    </p>
                </div>

                <button
                    type="button"
                    onClick={loadHistorico}
                    disabled={loading}
                    className="inline-flex h-10 items-center justify-center gap-2 rounded-md border border-gray-200 bg-white px-4 text-sm font-semibold text-gray-700 transition hover:bg-gray-50 disabled:opacity-60 dark:border-gray-700 dark:bg-gray-900 dark:text-gray-100 dark:hover:bg-gray-800"
                >
                    <ArrowPathIcon className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} />
                    Atualizar
                </button>
            </div>

            <section className="overflow-hidden rounded-lg border border-gray-200 bg-white shadow-sm dark:border-gray-800 dark:bg-gray-900">
                <div className="grid gap-0 lg:grid-cols-[minmax(0,1.1fr)_minmax(320px,0.9fr)]">
                    <div className="border-b border-gray-200 p-5 dark:border-gray-800 lg:border-b-0 lg:border-r">
                        <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
                            <div>
                                <p className="text-xs font-bold text-gray-500 dark:text-gray-400">Saúde dos envios</p>
                                <p className={`mt-2 text-5xl font-bold tabular-nums ${healthTone}`}>{loadingResumo ? '–' : `${summary.rate}%`}</p>
                            </div>
                            <div className="text-sm text-gray-500 dark:text-gray-400">
                                <p><span className="font-bold text-emerald-600 dark:text-emerald-300">{showNumber(summary.success)}</span> sucesso(s)</p>
                                <p><span className="font-bold text-rose-600 dark:text-rose-300">{showNumber(summary.failure)}</span> falha(s)</p>
                            </div>
                        </div>

                        <div className="mt-5 flex h-3 overflow-hidden rounded-full bg-gray-100 dark:bg-gray-800">
                            <div className="bg-emerald-500" style={{ width: `${pct(summary.success, summary.total)}%` }} />
                            <div className="bg-rose-500" style={{ width: `${pct(summary.failure, summary.total)}%` }} />
                        </div>

                        <div className="mt-4 flex flex-wrap gap-2">
                            {kindSummary.length ? kindSummary.map((kind) => (
                                <span key={kind.label} className="rounded-full bg-gray-100 px-3 py-1 text-xs font-bold text-gray-600 dark:bg-gray-800 dark:text-gray-300">
                                    {kind.label}: {kind.count}
                                </span>
                            )) : (
                                <span className="rounded-full bg-gray-100 px-3 py-1 text-xs font-bold text-gray-500 dark:bg-gray-800 dark:text-gray-400">{loadingResumo ? 'Calculando…' : 'Sem documentos no filtro'}</span>
                            )}
                        </div>
                    </div>

                    <div className="p-5">
                        <p className="text-xs font-bold text-gray-500 dark:text-gray-400">Último movimento</p>
                        {summary.last ? (
                            <div className="mt-3">
                                <div className="flex items-start justify-between gap-3">
                                    <div className="min-w-0">
                                        <p className="truncate text-base font-bold text-gray-950 dark:text-white">{summary.last.nome_empresa || 'Empresa não associada'}</p>
                                        <p className="mt-1 truncate text-sm text-gray-500 dark:text-gray-400">{summary.last.arquivo || 'Documento sem nome'}</p>
                                    </div>
                                    <StatusBadge status={summary.last.status} />
                                </div>
                                <p className="mt-3 text-sm text-gray-600 dark:text-gray-300">{formatDateTime(getEventDate(summary.last))}</p>
                                {summary.last.erro && (
                                    <p className="mt-3 rounded-md bg-rose-50 px-3 py-2 text-xs font-semibold text-rose-700 dark:bg-rose-950/30 dark:text-rose-300">
                                        {summary.last.erro}
                                    </p>
                                )}
                            </div>
                        ) : loadingResumo ? (
                            <div className="mt-3 animate-pulse space-y-2" aria-hidden="true">
                                <span className="block h-4 w-2/3 rounded bg-gray-200 dark:bg-gray-800" />
                                <span className="block h-3 w-1/2 rounded bg-gray-200 dark:bg-gray-800" />
                            </div>
                        ) : (
                            <p className="mt-3 text-sm text-gray-500 dark:text-gray-400">Nenhum envio encontrado para os filtros atuais.</p>
                        )}
                    </div>
                </div>
            </section>

            <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
                <StatTile icon={PaperAirplaneIcon} label="Envios no filtro" value={showNumber(summary.total)} detail="Total após filtros e busca" tone="slate" />
                <StatTile icon={BuildingOffice2Icon} label="Empresas acionadas" value={showNumber(summary.empresas)} detail="Empresas ou números distintos" tone="green" />
                <StatTile icon={DocumentTextIcon} label="Arquivos únicos" value={showNumber(summary.files)} detail="Documentos diferentes no período" tone="amber" />
                <StatTile icon={ExclamationTriangleIcon} label="Falhas abertas" value={showNumber(summary.failure)} detail={summary.failure ? 'Verifique o painel de atenção abaixo' : 'Nenhuma falha no filtro'} tone={summary.failure ? 'red' : 'green'} />
            </div>

            <section className="rounded-lg border border-gray-200 bg-white p-4 shadow-sm dark:border-gray-800 dark:bg-gray-900">
                <div className="flex flex-col gap-3 xl:flex-row xl:items-center">
                    <div className="flex items-center gap-2">
                        <FunnelIcon className="h-5 w-5 text-gray-400" />
                        <button
                            type="button"
                            onClick={() => setQuickFilter('')}
                            className={`h-9 rounded-md px-3 text-sm font-bold transition ${activeQuickFilter === 'all' ? 'bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-950' : 'bg-gray-100 text-gray-700 hover:bg-gray-200 dark:bg-gray-800 dark:text-gray-200 dark:hover:bg-gray-700'}`}
                        >
                            Todos
                        </button>
                        <button
                            type="button"
                            onClick={() => setQuickFilter('sucesso')}
                            className={`h-9 rounded-md px-3 text-sm font-bold transition ${activeQuickFilter === 'sucesso' ? 'bg-emerald-600 text-white' : 'bg-gray-100 text-gray-700 hover:bg-gray-200 dark:bg-gray-800 dark:text-gray-200 dark:hover:bg-gray-700'}`}
                        >
                            Sucesso
                        </button>
                        <button
                            type="button"
                            onClick={() => setQuickFilter('falha')}
                            className={`h-9 rounded-md px-3 text-sm font-bold transition ${activeQuickFilter === 'falha' ? 'bg-rose-600 text-white' : 'bg-gray-100 text-gray-700 hover:bg-gray-200 dark:bg-gray-800 dark:text-gray-200 dark:hover:bg-gray-700'}`}
                        >
                            Falha
                        </button>
                    </div>

                    <select
                        value={selectedMonthValue}
                        onChange={(event) => handleMonthFilterChange(event.target.value)}
                        className="h-10 rounded-md border border-gray-200 bg-white px-3 text-sm font-semibold text-gray-700 dark:border-gray-700 dark:bg-gray-950 dark:text-gray-100"
                    >
                        <option value="">Todos os meses</option>
                        {monthOptions.map((option) => (
                            <option key={option.value} value={option.value}>{option.label}</option>
                        ))}
                    </select>

                    <div className="relative min-w-0 flex-1">
                        <MagnifyingGlassIcon className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-gray-400" />
                        <input
                            type="text"
                            value={searchTerm}
                            onChange={(event) => setSearchTerm(event.target.value)}
                            placeholder="Buscar empresa, telefone, arquivo, erro ou ID"
                            className="h-10 w-full rounded-md border border-gray-200 bg-white pl-9 pr-3 text-sm text-gray-900 outline-none transition placeholder:text-gray-400 focus:border-emerald-300 focus:ring-2 focus:ring-emerald-100 dark:border-gray-700 dark:bg-gray-950 dark:text-gray-100 dark:focus:ring-emerald-950/40"
                        />
                    </div>

                    {(filter.year || filter.month || filter.status || searchTerm) && (
                        <button
                            type="button"
                            onClick={clearFilters}
                            className="h-10 rounded-md border border-gray-200 px-3 text-sm font-bold text-gray-600 transition hover:bg-gray-50 dark:border-gray-700 dark:text-gray-200 dark:hover:bg-gray-800"
                        >
                            Limpar
                        </button>
                    )}
                </div>
            </section>

            {error && (
                <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm font-semibold text-rose-700 dark:border-rose-900/70 dark:bg-rose-950/30 dark:text-rose-300">
                    {error}
                </div>
            )}

            {!loadingResumo && visibleFailures.length > 0 && (
                <section className="rounded-lg border border-rose-200 bg-rose-50 p-4 dark:border-rose-900/70 dark:bg-rose-950/20">
                    <div className="flex items-center gap-2 text-rose-800 dark:text-rose-200">
                        <ExclamationTriangleIcon className="h-5 w-5" />
                        <h2 className="text-sm font-bold ">Atenção</h2>
                    </div>
                    <div className="mt-3 grid gap-2 lg:grid-cols-3">
                        {visibleFailures.map((item) => (
                            <div key={item.id} className="rounded-md border border-rose-200 bg-white p-3 text-sm dark:border-rose-900/70 dark:bg-gray-900">
                                <p className="truncate font-bold text-gray-950 dark:text-white">{item.nome_empresa || formatPhone(item.remetente)}</p>
                                <p className="mt-1 line-clamp-2 text-xs text-rose-700 dark:text-rose-300">{item.erro || 'Falha sem detalhe registrado.'}</p>
                            </div>
                        ))}
                    </div>
                </section>
            )}

            <div className="grid gap-4 xl:grid-cols-[320px_minmax(0,1fr)]">
                    <aside className="self-start rounded-lg border border-gray-200 bg-white p-4 shadow-sm dark:border-gray-800 dark:bg-gray-900 xl:sticky xl:top-6">
                        <div className="flex items-center justify-between gap-3">
                            <div>
                                <p className="text-xs font-bold text-gray-500 dark:text-gray-400">Radar diário</p>
                                <h2 className="mt-1 text-lg font-bold text-gray-950 dark:text-white">Movimento</h2>
                            </div>
                            <ChartBarIcon className="h-6 w-6 text-emerald-500" />
                        </div>

                        <div className="mt-4 space-y-3">
                            {loadingResumo ? Array.from({ length: 4 }).map((_, index) => (
                                <div key={`dia-${index}`} className="h-[74px] animate-pulse rounded-md border border-gray-200 bg-gray-50 dark:border-gray-800 dark:bg-gray-950" aria-hidden="true" />
                            )) : groupedByDay.length === 0 ? (
                                <p className="rounded-md bg-gray-50 px-3 py-6 text-center text-sm text-gray-500 dark:bg-gray-950 dark:text-gray-400">Sem movimento no filtro.</p>
                            ) : groupedByDay.map((group) => {
                                const { total } = group;
                                return (
                                    <div key={group.key} className="rounded-md border border-gray-200 p-3 dark:border-gray-800">
                                        <div className="flex items-start justify-between gap-3">
                                            <p className="text-sm font-bold capitalize text-gray-950 dark:text-white">{group.label}</p>
                                            <span className="rounded-full bg-gray-100 px-2 py-0.5 text-xs font-bold text-gray-600 dark:bg-gray-800 dark:text-gray-300">{total}</span>
                                        </div>
                                        <div className="mt-3 flex h-2 overflow-hidden rounded-full bg-gray-100 dark:bg-gray-800">
                                            <div className="bg-emerald-500" style={{ width: `${pct(group.success, total)}%` }} />
                                            <div className="bg-rose-500" style={{ width: `${pct(group.failure, total)}%` }} />
                                        </div>
                                        <p className="mt-2 text-xs text-gray-500 dark:text-gray-400">{group.success} sucesso(s), {group.failure} falha(s)</p>
                                    </div>
                                );
                            })}
                        </div>
                    </aside>

                    <section className="rounded-lg border border-gray-200 bg-white shadow-sm dark:border-gray-800 dark:bg-gray-900">
                        <div className="flex flex-col gap-1 border-b border-gray-200 p-4 dark:border-gray-800 sm:flex-row sm:items-end sm:justify-between">
                            <div>
                                <p className="text-xs font-bold text-gray-500 dark:text-gray-400">Linha de envios</p>
                                <h2 className="mt-1 text-lg font-bold text-gray-950 dark:text-white">{loadingResumo ? 'Contando registros…' : `${summary.total} registro(s)`}</h2>
                            </div>
                            <p className="text-xs text-gray-500 dark:text-gray-400">
                                {!loadingRows && rows.length > 0 && !loadingResumo
                                    ? `Exibindo ${rows.length} de ${summary.total}, do mais recente para o mais antigo`
                                    : 'Do mais recente para o mais antigo'}
                            </p>
                        </div>

                        {loadingRows ? (
                            <div className="divide-y divide-gray-200 dark:divide-gray-800" aria-busy="true">
                                {Array.from({ length: 6 }).map((_, index) => (
                                    <div key={`linha-${index}`} className="grid animate-pulse gap-3 p-4 lg:grid-cols-[minmax(0,1fr)_170px_130px]" aria-hidden="true">
                                        <div className="space-y-2">
                                            <span className="block h-5 w-40 rounded-full bg-gray-200 dark:bg-gray-800" />
                                            <span className="block h-4 w-2/3 rounded bg-gray-200 dark:bg-gray-800" />
                                            <span className="block h-3 w-1/2 rounded bg-gray-200 dark:bg-gray-800" />
                                        </div>
                                        <span className="block h-4 w-32 rounded bg-gray-200 dark:bg-gray-800" />
                                        <span className="block h-4 w-28 rounded bg-gray-200 dark:bg-gray-800 lg:ml-auto" />
                                    </div>
                                ))}
                            </div>
                        ) : rows.length === 0 ? (
                            <div className="px-4 py-16 text-center">
                                <InformationCircleIcon className="mx-auto h-10 w-10 text-gray-400" />
                                <h3 className="mt-3 text-base font-bold text-gray-900 dark:text-white">Nenhum registro encontrado</h3>
                                <p className="mt-1 text-sm text-gray-500 dark:text-gray-400">Ajuste os filtros para ampliar a busca.</p>
                            </div>
                        ) : (
                            <div className="divide-y divide-gray-200 dark:divide-gray-800">
                                {rows.map((item) => (
                                    <div
                                        key={item.id}
                                        className="grid gap-3 p-4 transition-colors hover:bg-gray-50 dark:hover:bg-gray-800/50 lg:grid-cols-[minmax(0,1fr)_170px_130px]"
                                    >
                                        <div className="min-w-0">
                                            <div className="flex flex-wrap items-center gap-2">
                                                <StatusBadge status={item.status} />
                                                <span className="inline-flex items-center gap-1 rounded-full bg-gray-100 px-2.5 py-1 text-xs font-bold text-gray-600 dark:bg-gray-800 dark:text-gray-300">
                                                    <DocumentTextIcon className="h-4 w-4" />
                                                    {getFileKind(item.arquivo)}
                                                </span>
                                                {!item.empresa && (
                                                    <span className="rounded-full bg-amber-50 px-2.5 py-1 text-xs font-bold text-amber-700 ring-1 ring-amber-200 dark:bg-amber-950/30 dark:text-amber-300 dark:ring-amber-900">
                                                        Sem empresa
                                                    </span>
                                                )}
                                            </div>

                                            <p className="mt-3 truncate text-base font-bold text-gray-950 dark:text-white">{item.nome_empresa || 'Empresa não associada'}</p>
                                            <p className="mt-1 break-words text-sm text-gray-600 dark:text-gray-300">{item.arquivo || 'Documento sem nome'}</p>

                                            {item.erro && (
                                                <p className="mt-2 rounded-md bg-rose-50 px-3 py-2 text-xs font-semibold text-rose-700 dark:bg-rose-950/30 dark:text-rose-300">
                                                    {item.erro}
                                                </p>
                                            )}

                                            {item.message_id && (
                                                <div className="mt-2 flex max-w-full items-center gap-2 text-xs text-gray-500 dark:text-gray-400">
                                                    <span className="truncate font-mono">ID: {item.message_id}</span>
                                                    <button
                                                        type="button"
                                                        onClick={() => copyToClipboard(item.message_id, item.id)}
                                                        title="Copiar ID da mensagem"
                                                        className="shrink-0 rounded p-1 text-gray-500 transition hover:bg-gray-100 hover:text-gray-950 dark:text-gray-400 dark:hover:bg-gray-800 dark:hover:text-white"
                                                    >
                                                        {copiedId === item.id ? <ClipboardDocumentCheckIcon className="h-4 w-4 text-emerald-500" /> : <ClipboardDocumentIcon className="h-4 w-4" />}
                                                    </button>
                                                </div>
                                            )}
                                        </div>

                                        <div className="flex items-center gap-2 text-sm text-gray-600 dark:text-gray-300 lg:block">
                                            <BuildingOffice2Icon className="h-4 w-4 text-gray-400 lg:mb-2" />
                                            <p className="font-semibold">{formatPhone(item.remetente)}</p>
                                        </div>

                                        <div className="flex items-center gap-2 text-sm text-gray-600 dark:text-gray-300 lg:block lg:text-right">
                                            <ClockIcon className="h-4 w-4 text-gray-400 lg:ml-auto lg:mb-2" />
                                            <p className="font-semibold">{formatDateTime(getEventDate(item))}</p>
                                        </div>
                                    </div>
                                ))}
                                <div ref={sentinelRef} className="flex justify-center p-4">
                                    {nextCursor ? (
                                        <button
                                            type="button"
                                            onClick={loadMore}
                                            disabled={loadingMore}
                                            className="inline-flex h-9 items-center gap-2 rounded-md border border-gray-200 bg-white px-4 text-sm font-semibold text-gray-700 transition-colors hover:bg-gray-50 disabled:opacity-60 dark:border-gray-700 dark:bg-gray-900 dark:text-gray-200 dark:hover:bg-gray-800"
                                        >
                                            {loadingMore && <ArrowPathIcon className="h-4 w-4 animate-spin" />}
                                            {loadingMore ? 'Carregando mais envios…' : 'Carregar mais'}
                                        </button>
                                    ) : (
                                        <p className="text-xs text-gray-500 dark:text-gray-400">Todos os envios do filtro foram exibidos.</p>
                                    )}
                                </div>
                            </div>
                        )}
                    </section>
                </div>
        </div>
    );
};

export default HistoricoWhatsApp;
