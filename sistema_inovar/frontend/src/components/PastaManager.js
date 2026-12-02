import React, { useState, useEffect, useCallback, useMemo, useRef } from 'react';
import { useNavigate, useParams, useSearchParams } from 'react-router-dom';
import axiosInstance from '../api/axiosInstance';
import { motion, AnimatePresence } from 'framer-motion';
import { useDropzone } from 'react-dropzone';
import whatsappLogo from '../assets/whatsapp.png';
import { 
    DocumentTextIcon, 
    EnvelopeIcon, 
    ChatBubbleBottomCenterTextIcon, 
    ArrowPathIcon,
    FolderIcon,
    ArrowUpOnSquareIcon,
    XMarkIcon,
    CheckCircleIcon,
    BuildingOffice2Icon,
    ChevronUpDownIcon,
    MagnifyingGlassIcon,
    PencilSquareIcon,
    TrashIcon,
    ChevronRightIcon,
    HomeIcon,
    ArrowLeftIcon
} from '@heroicons/react/24/outline';

const SERVER_FILE_URL_BASE = process.env.REACT_APP_API_URL || '';

const normalizeSearchText = (value = '') => String(value)
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLocaleLowerCase('pt-BR')
    .trim();

const formatCnpj = (value = '') => {
    const digits = String(value).replace(/\D/g, '');
    if (digits.length !== 14) return value || 'CNPJ não informado';
    return digits.replace(/^(\d{2})(\d{3})(\d{3})(\d{4})(\d{2})$/, '$1.$2.$3/$4-$5');
};

// --- CONFIGURAÇÕES E FUNÇÕES AUXILIARES (DO SEU CÓDIGO ORIGINAL) ---

const pastaConfig = {
    constitutivos_societario: { group: 'Constitutivos', label: 'Societário', period: 'none' },
    constitutivos_inscricoes: { group: 'Constitutivos', label: 'Inscrições', period: 'none' },
    constitutivos_outros: { group: 'Constitutivos', label: 'Outros', period: 'none' },
    pessoal_guias: { group: 'Pessoal', label: 'Guias', period: 'monthly' },
    pessoal_folha_pagamento: { group: 'Pessoal', label: 'Folha de Pagamento', period: 'monthly' },
    pessoal_relatorios: { group: 'Pessoal', label: 'Relatórios', period: 'monthly' },
    fiscal_xml: { group: 'Fiscal', label: 'XML', period: 'monthly' },
    fiscal_guias: { group: 'Fiscal', label: 'Guias', period: 'monthly' },
    fiscal_extratos: { group: 'Fiscal', label: 'Extratos', period: 'monthly' },
    fiscal_declaracoes: { group: 'Fiscal', label: 'Declarações', period: 'annual' },
    contabil_balanco_anual: { group: 'Contábil', label: 'Balanço Anual', period: 'annual' },
    contabil_documentos: { group: 'Contábil', label: 'Documentos', period: 'monthly' },
    financeiro_honorarios_mensais: { group: 'Financeiro', label: 'Honorários Mensais', period: 'monthly' },
    outros: { group: 'Outros', label: 'Outros', period: 'none' },
};
const pastaTypes = Object.keys(pastaConfig);
const periodFolderTypes = pastaTypes.filter(tipo => pastaConfig[tipo].period === 'monthly');
const annualFolderTypes = pastaTypes.filter(tipo => pastaConfig[tipo].period === 'annual');
const pastaGroups = pastaTypes.reduce((groups, tipo) => {
    const group = pastaConfig[tipo].group;
    if (!groups[group]) groups[group] = [];
    groups[group].push(tipo);
    return groups;
}, {});
const monthOrder = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"];
const buildFileViewUrl = (tipoPasta, arquivoId) => `${SERVER_FILE_URL_BASE}/api/arquivos/${tipoPasta}/${arquivoId}/visualizar/`;
const getBrazilianLocalPhoneDigits = (value = '') => {
    let digits = String(value).replace(/\D/g, '');
    if (digits.startsWith('55') && digits.length > 11) digits = digits.slice(2);
    return digits.slice(0, 11);
};
const formatBrazilianPhone = (value = '') => {
    const digits = getBrazilianLocalPhoneDigits(value);
    if (digits.length <= 2) return digits ? `(${digits}` : '';
    const subscriberNumber = digits.slice(2);
    if (subscriberNumber.length <= 4) return `(${digits.slice(0, 2)}) ${subscriberNumber}`;
    const prefixLength = digits.length === 11 ? 5 : 4;
    return `(${digits.slice(0, 2)}) ${subscriberNumber.slice(0, prefixLength)}-${subscriberNumber.slice(prefixLength)}`;
};

const UPLOAD_FIELD_LABELS = {
    ano: 'Ano',
    mes: 'Mês',
    tipo_documento: 'Tipo do documento',
    caminho_arquivo: 'Arquivo',
    nome_arquivo: 'Nome do arquivo',
    folder_key: 'Pasta',
    empresa: 'Empresa',
};

// Traduz a falha de um envio em uma frase que diga ao usuário o que houve.
const describeUploadError = err => {
    const status = err?.response?.status;
    const data = err?.response?.data;
    if (!err?.response) return 'sem conexão com o servidor. Verifique a internet e tente de novo.';
    if (status === 413) return 'o arquivo é grande demais para o servidor aceitar.';
    if (status === 401 || status === 403) return 'sua sessão expirou ou você não tem permissão para enviar arquivos. Entre de novo no sistema.';
    if (status >= 500) return 'erro interno no servidor ao salvar o arquivo. Tente de novo; se continuar, avise o suporte.';
    const messages = [];
    const collect = (value, label = '') => {
        if (value == null) return;
        if (Array.isArray(value)) { value.forEach(item => collect(item, label)); return; }
        if (typeof value === 'object') {
            Object.entries(value).forEach(([key, item]) => collect(
                item,
                key === 'detail' || key === 'non_field_errors' ? label : (UPLOAD_FIELD_LABELS[key] || key),
            ));
            return;
        }
        messages.push(label ? `${label}: ${value}` : String(value));
    };
    collect(typeof data === 'string' && data.trim().startsWith('<') ? null : data);
    return messages.join(' ') || `o servidor recusou o arquivo (código ${status}).`;
};

const getPreviousUploadPeriod = () => {
    const date = new Date();
    date.setMonth(date.getMonth() - 1);
    return {
        month: String(date.getMonth() + 1).padStart(2, '0'),
        year: date.getFullYear().toString(),
    };
};

const MONTH_LABELS = monthOrder.map(month => month.charAt(0).toUpperCase() + month.slice(1));
const UNDATED = 'sem-periodo';
const ALL_COMPANY_FOLDERS = 'pastas_empresa';
const groupNames = Object.keys(pastaGroups);
const monthlyFoldersOf = group => (pastaGroups[group] || []).filter(tipo => pastaConfig[tipo].period === 'monthly');
const annualFoldersOf = group => (pastaGroups[group] || []).filter(tipo => pastaConfig[tipo].period === 'annual');
const isPeriodicGroup = group => (pastaGroups[group] || []).some(tipo => pastaConfig[tipo].period !== 'none');
const padMonth = value => String(value || '').padStart(2, '0');

// Nome padrão: tipo sem espaços/acentos + competência. Ex.: "GUIAINSS112026.pdf".
// "Outro", XML e a pasta Outros mantêm o nome original (podem ter vários por mês).
const standardFileName = (type, ano, mes, originalName) => {
    if (!type || type.ilimitado || ['fiscal_xml', 'outros'].includes(type.folder_key)) return null;
    const base = String(type.nome || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '')
        .toUpperCase().replace(/[^A-Z0-9]/g, '');
    if (!base) return null;
    const period = pastaConfig[type.folder_key]?.period;
    let competence = '';
    if (period === 'monthly') {
        if (!ano || !mes) return null;
        competence = `${padMonth(mes)}${ano}`;
    } else if (period === 'annual') {
        if (!ano) return null;
        competence = String(ano);
    }
    const extension = (String(originalName || '').match(/\.[^.]+$/)?.[0] || '').toLowerCase();
    return `${base}${competence}${extension}`;
};

// Subpastas que recebem arquivos no nível aberto do explorador.
const foldersForTarget = target => {
    if (!target) return [];
    if (target.level === 'month') return monthlyFoldersOf(target.group);
    if (target.level === 'year') return annualFoldersOf(target.group);
    return pastaGroups[target.group] || [];
};

const describeTarget = target => {
    if (!target) return '';
    if (target.level === 'month') return `${target.group} › ${MONTH_LABELS[Number(target.month) - 1]}/${target.year}`;
    if (target.level === 'year') return `${target.group} › ${target.year}`;
    return target.group;
};

const isUndatedFile = file => {
    const period = pastaConfig[file.folder_key]?.period;
    if (period === 'monthly') return !file.ano || !file.mes;
    if (period === 'annual') return !file.ano;
    return false;
};

const fileLocationLabel = file => {
    const config = pastaConfig[file.folder_key];
    if (!config) return file.folder_key;
    let label = config.label === config.group ? config.group : `${config.group} › ${config.label}`;
    if (config.period === 'monthly' && file.ano && file.mes) label += ` · ${MONTH_LABELS[Number(file.mes) - 1]}/${file.ano}`;
    if (config.period === 'annual' && file.ano) label += ` · ${file.ano}`;
    return label;
};

const fileLocationParams = file => {
    const config = pastaConfig[file.folder_key];
    if (!config) return {};
    if (config.period === 'none') return { group: config.group };
    if (isUndatedFile(file)) return { group: config.group, year: UNDATED };
    if (config.period === 'annual') return { group: config.group, year: String(file.ano) };
    return { group: config.group, year: String(file.ano), month: padMonth(file.mes) };
};

const FileActions = ({ file, onRename, onDelete, busy }) => (
    <div className="flex flex-shrink-0 items-center gap-1">
        <a href={buildFileViewUrl(file.folder_key, file.id)} target="_blank" rel="noopener noreferrer" className="rounded-md px-2 py-1 text-sm font-medium text-indigo-600 hover:bg-indigo-50 dark:text-indigo-400 dark:hover:bg-indigo-950/30">Ver</a>
        <button type="button" onClick={() => onRename(file)} disabled={busy} className="rounded-md p-1.5 text-gray-500 hover:bg-amber-50 hover:text-amber-700 disabled:opacity-40 dark:text-gray-400 dark:hover:bg-amber-950/30 dark:hover:text-amber-300" title={`Renomear ${file.nome_arquivo}`} aria-label={`Renomear ${file.nome_arquivo}`}>
            <PencilSquareIcon className="h-4 w-4" />
        </button>
        <button type="button" onClick={() => onDelete(file)} disabled={busy} className="rounded-md p-1.5 text-gray-500 hover:bg-rose-50 hover:text-rose-700 disabled:opacity-40 dark:text-gray-400 dark:hover:bg-rose-950/30 dark:hover:text-rose-300" title={`Excluir ${file.nome_arquivo}`} aria-label={`Excluir ${file.nome_arquivo}`}>
            <TrashIcon className="h-4 w-4" />
        </button>
    </div>
);

const FileRow = ({ file, selected, onToggle, onRename, onDelete, busy, showLocation, onOpenLocation }) => (
    <li className="flex items-center gap-3 rounded-md px-3 py-2.5 text-gray-800 hover:bg-gray-50 dark:text-gray-200 dark:hover:bg-gray-800/60">
        <input type="checkbox" checked={selected} onChange={() => onToggle(file.id)} aria-label={`Selecionar ${file.nome_arquivo}`} className="form-checkbox h-4 w-4 shrink-0 rounded border-gray-300 bg-gray-200 text-indigo-600 focus:ring-indigo-500 dark:border-gray-500 dark:bg-gray-600" />
        <DocumentTextIcon className="h-6 w-6 shrink-0 text-gray-400 dark:text-gray-500" />
        <div className="min-w-0 flex-1">
            <p className="break-words text-sm font-medium">{file.nome_arquivo}</p>
            <p className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs text-gray-500 dark:text-gray-400">
                {file.tipo_nome && <span>{file.tipo_nome}</span>}
                {showLocation && (
                    <button type="button" onClick={() => onOpenLocation(file)} className="font-semibold text-brass-600 hover:underline dark:text-brass-400">
                        {fileLocationLabel(file)}
                    </button>
                )}
            </p>
        </div>
        {file.status === 'substituido' && <span className="shrink-0 rounded-full bg-slate-100 px-2 py-0.5 text-xs font-semibold text-slate-600 dark:bg-slate-800 dark:text-slate-300">Histórico</span>}
        {['pessoal_guias', 'fiscal_guias'].includes(file.folder_key) && (
            <span className={`shrink-0 rounded-full px-2 py-0.5 text-xs font-semibold ${file.entregue ? 'bg-green-100 text-green-800 dark:bg-green-800/60 dark:text-green-200' : 'bg-yellow-100 text-yellow-800 dark:bg-yellow-800/60 dark:text-yellow-200'}`}>{file.entregue ? 'Entregue' : 'Pendente'}</span>
        )}
        <FileActions file={file} onRename={onRename} onDelete={onDelete} busy={busy} />
    </li>
);

// Pasta clicável do explorador (só navega; o envio é feito dentro da pasta).
const ExplorerTile = ({ title, subtitle, count, onClick, highlight, note }) => {
    return (
        <button
            type="button"
            onClick={onClick}
            className={`group flex min-h-[4.5rem] w-full items-center gap-3 rounded-lg border px-3 py-3 text-left transition ${highlight
                    ? 'border-brass-500 bg-brass-50 ring-1 ring-brass-500/40 hover:bg-brass-100/60 dark:bg-brass-900/20'
                    : 'border-gray-200 bg-white hover:border-brass-500 dark:border-gray-700 dark:bg-gray-900'}`}
        >
            <FolderIcon className={`h-8 w-8 shrink-0 ${count ? 'text-brass-500' : 'text-gray-300 dark:text-gray-600'}`} />
            <span className="min-w-0 flex-1">
                <span className="block break-words text-sm font-semibold text-gray-900 dark:text-white">{title}</span>
                <span className="mt-0.5 block text-xs text-gray-500 dark:text-gray-400">
                    {subtitle ?? `${count || 0} arquivo(s)`}
                </span>
                {note && <span className="mt-1 inline-block rounded-full bg-brass-50 px-2 py-0.5 text-[11px] font-semibold text-brass-700 dark:bg-brass-900/40 dark:text-brass-300">{note}</span>}
            </span>
            <ChevronRightIcon className="h-4 w-4 shrink-0 text-gray-300 transition group-hover:translate-x-0.5 group-hover:text-brass-500 dark:text-gray-600" />
        </button>
    );
};

// --- COMPONENTE PRINCIPAL DA PÁGINA ---
const PastaManager = () => {
    // --- ESTADO DO COMPONENTE ---
    const { empresaId } = useParams();
    const navigate = useNavigate();
    const [searchParams, setSearchParams] = useSearchParams();
    const companySwitcherRef = useRef(null);
    const [empresaNome, setEmpresaNome] = useState('');
    const [empresaCnpj, setEmpresaCnpj] = useState('');
    const [empresaEmail, setEmpresaEmail] = useState('');
    const [empresaTelefone, setEmpresaTelefone] = useState('');
    const [arquivos, setArquivos] = useState({});
    const [selectedFiles, setSelectedFiles] = useState([]);
    const [loading, setLoading] = useState(true);
    const [uploading, setUploading] = useState(false);
    const [error, setError] = useState(null);
    const [isSyncing, setIsSyncing] = useState(false);
    const [documentTypes, setDocumentTypes] = useState([]);
    const [selectedDocumentType, setSelectedDocumentType] = useState('');
    const [pendingUploadFiles, setPendingUploadFiles] = useState([]);
    const [pendingUploadReasons, setPendingUploadReasons] = useState({});
    const [pendingTarget, setPendingTarget] = useState(null);
    const [uploadNotice, setUploadNotice] = useState('');
    const [showDocumentTypeModal, setShowDocumentTypeModal] = useState(false);
    const [showEmailModal, setShowEmailModal] = useState(false);
    const [emailDestinatario, setEmailDestinatario] = useState('');
    const [sendingEmail, setSendingEmail] = useState(false);
    const [showWhatsAppModal, setShowWhatsAppModal] = useState(false);
    const [whatsAppDestinatario, setWhatsAppDestinatario] = useState('');
    const [sendingWhatsApp, setSendingWhatsApp] = useState(false);
    const [fileOperationId, setFileOperationId] = useState(null);
    const [empresasDisponiveis, setEmpresasDisponiveis] = useState([]);
    const [companySearch, setCompanySearch] = useState('');
    const [showCompanySwitcher, setShowCompanySwitcher] = useState(false);
    const [loadingCompanies, setLoadingCompanies] = useState(true);
    const [activeCompanyIndex, setActiveCompanyIndex] = useState(0);
    const [fileSearch, setFileSearch] = useState('');

    // --- POSIÇÃO NO EXPLORADOR (fica na URL: ?pasta=Pessoal&ano=2026&mes=11) ---
    const rawGroup = searchParams.get('pasta');
    const group = groupNames.includes(rawGroup) ? rawGroup : null;
    const rawYear = searchParams.get('ano') || '';
    const periodicGroup = Boolean(group) && isPeriodicGroup(group);
    const year = periodicGroup && (rawYear === UNDATED || /^\d{4}$/.test(rawYear)) ? rawYear : null;
    const rawMonth = searchParams.get('mes') || '';
    const month = year && year !== UNDATED && /^(0[1-9]|1[0-2])$/.test(rawMonth) ? rawMonth : null;
    const level = !group ? 'root'
        : !periodicGroup ? 'plain'
            : year === UNDATED ? 'undated'
                : month ? 'month'
                    : year ? 'year' : 'years';
    const currentTarget = useMemo(() => {
        if (level === 'month') return { group, level, year, month };
        if (level === 'year' && annualFoldersOf(group).length) return { group, level, year };
        if (level === 'plain') return { group, level };
        return null;
    }, [level, group, year, month]);
    const workPeriod = useMemo(() => getPreviousUploadPeriod(), []);

    const openLocation = useCallback(({ group: nextGroup = null, year: nextYear = null, month: nextMonth = null } = {}) => {
        const params = {};
        if (nextGroup) params.pasta = nextGroup;
        if (nextGroup && nextYear) params.ano = nextYear;
        if (nextGroup && nextYear && nextMonth) params.mes = nextMonth;
        setSearchParams(params);
        setSelectedFiles([]);
        setError(null);
        setUploadNotice('');
        setFileSearch('');
    }, [setSearchParams]);

    const companyResults = useMemo(() => {
        const term = normalizeSearchText(companySearch);
        const digits = companySearch.replace(/\D/g, '');

        return empresasDisponiveis
            .filter(empresa => String(empresa.id) !== String(empresaId))
            .filter(empresa => {
                if (!term && !digits) return true;
                return normalizeSearchText(empresa.nome).includes(term)
                    || (digits && String(empresa.cnpj || '').replace(/\D/g, '').includes(digits));
            })
            .sort((left, right) => String(left.nome || '').localeCompare(String(right.nome || ''), 'pt-BR', { sensitivity: 'base' }))
            .slice(0, 8);
    }, [companySearch, empresasDisponiveis, empresaId]);

    const allFiles = useMemo(() => pastaTypes.flatMap(tipo => arquivos[tipo] || []), [arquivos]);
    const groupFiles = useMemo(
        () => (group ? (pastaGroups[group] || []).flatMap(tipo => arquivos[tipo] || []) : []),
        [arquivos, group],
    );
    const groupCount = useCallback(name => (pastaGroups[name] || []).reduce((total, tipo) => total + (arquivos[tipo]?.length || 0), 0), [arquivos]);
    const yearsOfGroup = useMemo(() => {
        if (!periodicGroup) return [];
        const years = new Set([String(new Date().getFullYear()), workPeriod.year]);
        groupFiles.forEach(file => {
            if (pastaConfig[file.folder_key]?.period !== 'none' && /^\d{4}$/.test(String(file.ano || ''))) years.add(String(file.ano));
        });
        if (year && year !== UNDATED) years.add(year);
        return [...years].sort((left, right) => Number(right) - Number(left));
    }, [groupFiles, periodicGroup, workPeriod.year, year]);
    const undatedFiles = useMemo(() => groupFiles.filter(isUndatedFile), [groupFiles]);
    const countForYear = useCallback(
        value => groupFiles.filter(file => pastaConfig[file.folder_key]?.period !== 'none' && String(file.ano) === value).length,
        [groupFiles],
    );
    const countForMonth = useCallback(
        (value, monthValue) => groupFiles.filter(file => pastaConfig[file.folder_key]?.period === 'monthly'
            && String(file.ano) === value && padMonth(file.mes) === monthValue).length,
        [groupFiles],
    );
    const sections = useMemo(() => {
        if (level === 'month') {
            return monthlyFoldersOf(group).map(tipo => ({
                tipo,
                files: (arquivos[tipo] || []).filter(file => String(file.ano) === year && padMonth(file.mes) === month),
            }));
        }
        if (level === 'year') {
            return annualFoldersOf(group).map(tipo => ({
                tipo,
                files: (arquivos[tipo] || []).filter(file => String(file.ano) === year),
            }));
        }
        if (level === 'plain') return (pastaGroups[group] || []).map(tipo => ({ tipo, files: arquivos[tipo] || [] }));
        if (level === 'undated') {
            return (pastaGroups[group] || []).map(tipo => ({ tipo, files: (arquivos[tipo] || []).filter(isUndatedFile) }))
                .filter(section => section.files.length);
        }
        return [];
    }, [arquivos, group, level, month, year]);
    const searchResults = useMemo(() => {
        const term = normalizeSearchText(fileSearch);
        if (!term) return [];
        return allFiles.filter(file => normalizeSearchText(file.nome_arquivo).includes(term)).slice(0, 100);
    }, [allFiles, fileSearch]);
    const selectedHasXml = useMemo(
        () => allFiles.some(file => selectedFiles.includes(file.id) && file.folder_key === 'fiscal_xml'),
        [allFiles, selectedFiles],
    );

    // Tipos oferecidos na janela de classificação, agrupados por subpasta.
    const uploadTypeGroups = useMemo(
        () => foldersForTarget(pendingTarget).map(tipo => ({
            tipo,
            label: pastaConfig[tipo].label,
            types: documentTypes
                .filter(type => type.folder_key === tipo)
                .sort((left, right) => Number(Boolean(left.ilimitado)) - Number(Boolean(right.ilimitado))),
        })).filter(entry => entry.types.length),
        [documentTypes, pendingTarget],
    );
    const selectedUploadType = useMemo(
        () => documentTypes.find(type => String(type.id) === String(selectedDocumentType)),
        [documentTypes, selectedDocumentType],
    );
    const selectedTypeIsUnlimited = Boolean(selectedUploadType?.ilimitado);
    const replacementDocument = useMemo(() => {
        if (!selectedUploadType || selectedTypeIsUnlimited || selectedUploadType.folder_key === 'fiscal_xml' || !pendingTarget) return undefined;
        return (arquivos[selectedUploadType.folder_key] || []).find(file => file.status === 'disponivel'
            && String(file.tipo_documento) === String(selectedUploadType.id)
            && (pendingTarget.level === 'plain' || (String(file.ano) === pendingTarget.year
                && (pendingTarget.level !== 'month' || padMonth(file.mes) === pendingTarget.month))));
    }, [arquivos, pendingTarget, selectedTypeIsUnlimited, selectedUploadType]);

    // --- LÓGICA DE DADOS E API ---
    const fetchData = useCallback(() => {
        setLoading(true);
        axiosInstance.get(`/api/empresas/${empresaId}/`).then(response => {
            setEmpresaNome(response.data.nome);
            setEmpresaCnpj(response.data.cnpj);
            setEmpresaEmail(response.data.email || '');
            setEmpresaTelefone(response.data.telefone || '');
        });
        const promises = pastaTypes.map(tipo => {
            return axiosInstance.get('/api/documentos-empresa/', { params: { empresa_id: empresaId, folder_key: tipo } })
                .then(response => ({ tipo, data: response.data }))
                .catch(() => ({ tipo, data: [] }));
        });
        Promise.all(promises).then(results => {
            const arquivosData = {};
            results.forEach(({ tipo, data }) => { arquivosData[tipo] = data; });
            setArquivos(arquivosData);
            setLoading(false);
        });
    }, [empresaId]);

    useEffect(() => {
        let isMounted = true;

        axiosInstance.get('/api/empresas/', { params: { compact: 'true' } })
            .then(response => {
                if (isMounted) {
                    setEmpresasDisponiveis(Array.isArray(response.data) ? response.data : response.data?.results || []);
                }
            })
            .catch(() => {
                if (isMounted) setEmpresasDisponiveis([]);
            })
            .finally(() => {
                if (isMounted) setLoadingCompanies(false);
            });

        return () => { isMounted = false; };
    }, []);

    useEffect(() => {
        const handleOutsideClick = event => {
            if (companySwitcherRef.current && !companySwitcherRef.current.contains(event.target)) {
                setShowCompanySwitcher(false);
            }
        };

        document.addEventListener('mousedown', handleOutsideClick);
        return () => document.removeEventListener('mousedown', handleOutsideClick);
    }, []);

    useEffect(() => {
        setActiveCompanyIndex(0);
    }, [companyResults.length, companySearch]);

    const handleCompanyChange = empresa => {
        setShowCompanySwitcher(false);
        setCompanySearch('');
        setSelectedFiles([]);
        setArquivos({});
        setError(null);
        setUploadNotice('');
        setEmpresaNome(empresa.nome || '');
        setEmpresaCnpj(empresa.cnpj || '');
        setEmpresaEmail('');
        setEmpresaTelefone('');
        navigate(`/empresas/${empresa.id}/pastas`);
    };

    const handleCompanySearchKeyDown = event => {
        if (event.key === 'ArrowDown' && companyResults.length > 0) {
            event.preventDefault();
            setActiveCompanyIndex(current => Math.min(current + 1, companyResults.length - 1));
        } else if (event.key === 'ArrowUp' && companyResults.length > 0) {
            event.preventDefault();
            setActiveCompanyIndex(current => Math.max(current - 1, 0));
        } else if (event.key === 'Enter' && companyResults[activeCompanyIndex]) {
            event.preventDefault();
            handleCompanyChange(companyResults[activeCompanyIndex]);
        } else if (event.key === 'Escape') {
            setShowCompanySwitcher(false);
        }
    };

    useEffect(() => {
        axiosInstance.get('/api/documentos-empresa/tipos/')
            .then(response => setDocumentTypes(Array.isArray(response.data) ? response.data : []))
            .catch(() => setDocumentTypes([]));
        fetchData();
    }, [fetchData]);

    // Envia um arquivo por vez: dois envios simultâneos do mesmo tipo e
    // competência disputariam a substituição da versão atual.
    // Cada item: { file, typeId, folderKey, ano?, mes? }.
    const uploadItems = useCallback(async (items) => {
        if (!empresaNome || !empresaCnpj) { alert('Aguarde os dados da empresa carregarem.'); return null; }
        setUploading(true);
        setError(null);
        const sent = [];
        const failed = [];
        try {
            for (const item of items) {
                const formData = new FormData();
                // Arquivos reconhecidos são guardados com nome de tipo e competência.
                const storedName = item.storedName || item.file.name;
                formData.append('caminho_arquivo', item.file, storedName);
                formData.append('nome_arquivo', storedName);
                formData.append('empresa', empresaId);
                formData.append('folder_key', item.folderKey);
                formData.append('tipo_documento', item.typeId);
                if (periodFolderTypes.includes(item.folderKey)) {
                    formData.append('mes', item.mes || '');
                    formData.append('ano', item.ano || '');
                }
                if (annualFolderTypes.includes(item.folderKey)) {
                    formData.append('ano', item.ano || '');
                }
                try {
                    await axiosInstance.post('/api/documentos-empresa/', formData, { headers: { 'Content-Type': 'multipart/form-data' } });
                    sent.push(item);
                } catch (err) {
                    failed.push({ item, message: `${item.file.name}: ${describeUploadError(err)}` });
                }
            }
            if (sent.length) fetchData();
            if (failed.length) {
                const intro = failed.length === 1 ? 'Não foi possível enviar 1 arquivo:' : `Não foi possível enviar ${failed.length} arquivos:`;
                const sentNote = sent.length ? `\n${sent.length} ${sent.length === 1 ? 'arquivo foi armazenado' : 'arquivos foram armazenados'} normalmente.` : '';
                setError(`${intro}\n${failed.map(entry => `• ${entry.message}`).join('\n')}${sentNote}`);
            }
            return { sent, failed };
        } finally {
            setUploading(false);
        }
    }, [empresaNome, empresaCnpj, empresaId, fetchData]);

    const openDocumentTypeModal = (files, target, reasons = {}) => {
        setPendingUploadFiles(files);
        setPendingUploadReasons(reasons);
        setPendingTarget(target);
        setSelectedDocumentType('');
        setShowDocumentTypeModal(true);
    };

    // Pessoal: Folha (CutePDF), FGTS (só números) e INSS (GUIA_DCTFWEB) são
    // reconhecidos pelo nome e enviados direto para o mês aberto; o resto pede o tipo.
    const uploadPersonnelFiles = useCallback(async (files, target) => {
        let recognition;
        try {
            const response = await axiosInstance.post('/api/documentos-empresa/reconhecer-pessoal/', {
                empresa_id: empresaId,
                nomes: files.map(file => file.name),
            });
            recognition = Array.isArray(response.data) ? response.data : [];
        } catch {
            recognition = [];
        }
        const recognized = [];
        const unrecognized = [];
        const reasons = {};
        files.forEach((file, index) => {
            const result = recognition[index];
            if (result?.tipo_documento) {
                recognized.push({ file, result });
            } else {
                unrecognized.push(file);
                if (result?.motivo) reasons[file.name] = result.motivo;
            }
        });

        if (recognized.length) {
            const items = recognized.map(({ file, result }) => {
                // A guia DCTFWeb traz a competência no nome; ela prevalece.
                const ano = result.ano || target.year;
                const mes = result.mes || target.month;
                return {
                    file,
                    typeId: String(result.tipo_documento),
                    folderKey: result.folder_key,
                    ano,
                    mes,
                    typeName: result.tipo_nome,
                    storedName: standardFileName(
                        { nome: result.tipo_nome, folder_key: result.folder_key }, ano, mes, file.name,
                    ) || undefined,
                };
            });
            const outcome = await uploadItems(items);
            if (outcome?.sent.length) {
                const byType = outcome.sent.reduce((acc, item) => {
                    acc[item.typeName] = (acc[item.typeName] || 0) + 1;
                    return acc;
                }, {});
                const summary = Object.entries(byType).map(([name, count]) => `${name} (${count})`).join(', ');
                setUploadNotice(`Reconhecidos e armazenados: ${summary}.`);
            }
        }
        if (unrecognized.length) openDocumentTypeModal(unrecognized, target, reasons);
    }, [empresaId, uploadItems]);

    // Recebe arquivos soltos na área de envio ou sobre uma pasta do explorador.
    const handleIncomingFiles = useCallback(async (files, target) => {
        if (!files.length || !target) return;
        setUploadNotice('');
        setError(null);
        if (target.group === 'Outros') {
            const internalOtherType = documentTypes.find(type => type.codigo === 'outro' && type.folder_key === 'outros');
            if (!internalOtherType) {
                setError('A configuração da pasta Outros não está disponível. Atualize a página e tente novamente.');
                return;
            }
            await uploadItems([{ file: files[0], typeId: String(internalOtherType.id), folderKey: 'outros' }]);
            return;
        }
        if (target.group === 'Pessoal' && target.level === 'month') {
            await uploadPersonnelFiles(files, target);
            return;
        }
        openDocumentTypeModal([files[0]], target);
    }, [documentTypes, uploadItems, uploadPersonnelFiles]);

    const resetDocumentTypeModal = () => {
        setShowDocumentTypeModal(false);
        setPendingUploadFiles([]);
        setPendingUploadReasons({});
        setPendingTarget(null);
        setSelectedDocumentType('');
    };

    const handleDocumentTypeSubmit = async event => {
        event.preventDefault();
        if (!selectedUploadType || !pendingUploadFiles.length || !pendingTarget) return;
        const outcome = await uploadItems(pendingUploadFiles.map(file => ({
            file,
            typeId: String(selectedUploadType.id),
            folderKey: selectedUploadType.folder_key,
            storedName: standardFileName(selectedUploadType, pendingTarget.year, pendingTarget.month, file.name) || undefined,
            ano: pendingTarget.year,
            mes: pendingTarget.month,
        })));
        if (!outcome) return;
        if (!outcome.failed.length) {
            resetDocumentTypeModal();
        } else {
            // Mantém na janela só o que falhou, para não reenviar o que já subiu.
            setPendingUploadFiles(outcome.failed.map(entry => entry.item.file));
        }
    };

    const closeDocumentTypeModal = () => {
        if (uploading) return;
        resetDocumentTypeModal();
    };

    const { getRootProps, getInputProps, isDragActive } = useDropzone({
        onDrop: files => handleIncomingFiles(files, currentTarget),
        noKeyboard: true,
        // Como antes: só as pastas de Pessoal recebem vários arquivos de uma vez.
        multiple: currentTarget?.group === 'Pessoal' && currentTarget?.level === 'month',
        disabled: !currentTarget || uploading,
    });

    // --- HANDLERS DE INTERAÇÃO ---
    const toggleFileSelection = (fileId) => setSelectedFiles(prev => prev.includes(fileId) ? prev.filter(id => id !== fileId) : [...prev, fileId]);
    const goUp = () => {
        if (level === 'month') openLocation({ group, year });
        else if (level === 'year' || level === 'undated') openLocation({ group });
        else openLocation();
    };

    // Sincroniza com a pasta de rede todas as subpastas da área aberta.
    const handleSyncGroup = async () => {
        if (!group) return;
        setIsSyncing(true);
        setError(null);
        setUploadNotice('');
        const messages = [];
        const failures = [];
        for (const tipo of pastaGroups[group]) {
            try {
                const response = await axiosInstance.post('/api/documentos-empresa/sincronizar/', { empresa_id: empresaId, folder_key: tipo });
                if (response.data?.message) messages.push(`${pastaConfig[tipo].label}: ${response.data.message}`);
            } catch (err) {
                failures.push(`• ${pastaConfig[tipo].label}: ${err.response?.data?.error || describeUploadError(err)}`);
            }
        }
        if (messages.length) alert(messages.join('\n'));
        if (failures.length) alert(`Falha ao sincronizar a pasta.\n${failures.join('\n')}`);
        fetchData();
        setIsSyncing(false);
    };

    const handleRenameFile = async (file) => {
        const requestedName = window.prompt('Digite o novo nome do arquivo:', file.nome_arquivo);
        if (requestedName === null || requestedName.trim() === '' || requestedName.trim() === file.nome_arquivo) return;

        setFileOperationId(file.id);
        setError(null);
        try {
            const response = await axiosInstance.patch(`/api/documentos-empresa/${file.id}/renomear/`, {
                nome_arquivo: requestedName.trim(),
            });
            setArquivos(prev => ({
                ...prev,
                [file.folder_key]: (prev[file.folder_key] || []).map(item => item.id === file.id ? response.data : item),
            }));
        } catch (err) {
            setError(`Não foi possível renomear "${file.nome_arquivo}": ${err.response?.data?.error || describeUploadError(err)}`);
        } finally {
            setFileOperationId(null);
        }
    };

    const handleDeleteFile = async (file) => {
        if (!window.confirm(`Excluir permanentemente o arquivo "${file.nome_arquivo}"?`)) return;

        setFileOperationId(file.id);
        setError(null);
        try {
            await axiosInstance.delete(`/api/documentos-empresa/${file.id}/`);
            setArquivos(prev => ({
                ...prev,
                [file.folder_key]: (prev[file.folder_key] || []).filter(item => item.id !== file.id),
            }));
            setSelectedFiles(prev => prev.filter(id => id !== file.id));
        } catch (err) {
            setError(`Não foi possível excluir "${file.nome_arquivo}": ${err.response?.data?.error || describeUploadError(err)}`);
        } finally {
            setFileOperationId(null);
        }
    };

    const handleEmailClick = () => {
        if (selectedFiles.length === 0) { alert('Selecione ao menos um arquivo.'); return; }
        setEmailDestinatario(empresaEmail);
        setShowEmailModal(true);
    };

    const handleEmailSubmit = (event) => {
        event.preventDefault();
        const destinatario = emailDestinatario.trim();
        if (!destinatario) return;
        setSendingEmail(true);
        axiosInstance.post(`/api/enviar-email/`, {
            empresa_id: empresaId,
            tipo_pasta: ALL_COMPANY_FOLDERS,
            file_ids: selectedFiles,
            email_destinatario: destinatario,
        })
            .then(res => {
                alert(res.data.message);
                setSelectedFiles([]);
                setShowEmailModal(false);
            })
            .catch(err => alert(`Erro: ${err.response?.data?.error || 'Falha ao enviar email.'}`))
            .finally(() => setSendingEmail(false));
    };

    const handleWhatsAppClick = () => {
        if (selectedFiles.length === 0) { alert('Selecione ao menos um arquivo.'); return; }
        setWhatsAppDestinatario(formatBrazilianPhone(empresaTelefone));
        setShowWhatsAppModal(true);
    };

    const handleWhatsAppSubmit = (event) => {
        event.preventDefault();
        const phoneDigits = getBrazilianLocalPhoneDigits(whatsAppDestinatario);
        if (![10, 11].includes(phoneDigits.length)) return;
        setSendingWhatsApp(true);
        axiosInstance.post(`/api/enviar-documentos-whatsapp/`, {
            empresa_id: empresaId,
            file_ids: selectedFiles,
            tipo_pasta: ALL_COMPANY_FOLDERS,
            telefone_destinatario: `55${phoneDigits}`,
        })
            .then(res => {
                let message = `Relatório de Envio:\n${res.data.message || ''}`;
                if (res.data.successful_sends?.length > 0) message += `\nSucessos: ${res.data.successful_sends.map(s => s.filename).join(', ')}`;
                if (res.data.failed_sends?.length > 0) message += `\nFalhas: ${res.data.failed_sends.map(f => f.filename).join(', ')}`;
                alert(message);
                setSelectedFiles([]);
                setShowWhatsAppModal(false);
            })
            .catch(err => alert(`Erro: ${err.response?.data?.error || 'Falha ao enviar por WhatsApp.'}`))
            .finally(() => setSendingWhatsApp(false));
    };

    const renderFileList = (files, { showLocation = false, emptyMessage = 'Nenhum arquivo.' } = {}) => (
        files.length === 0
            ? <p className="px-3 py-3 text-sm text-gray-500 dark:text-gray-400">{emptyMessage}</p>
            : (
                <ul className="space-y-0.5">
                    {files.map(file => (
                        <FileRow
                            key={file.id}
                            file={file}
                            selected={selectedFiles.includes(file.id)}
                            onToggle={toggleFileSelection}
                            onRename={handleRenameFile}
                            onDelete={handleDeleteFile}
                            busy={fileOperationId === file.id}
                            showLocation={showLocation}
                            onOpenLocation={item => openLocation(fileLocationParams(item))}
                        />
                    ))}
                </ul>
            )
    );

    const renderSections = () => sections.map(section => (
        <div key={section.tipo} className="rounded-lg border border-gray-200 dark:border-gray-800">
            <div className="flex items-center justify-between border-b border-gray-200 bg-gray-50 px-4 py-2.5 dark:border-gray-800 dark:bg-gray-900/60">
                <h4 className="flex items-center gap-2 text-sm font-semibold text-gray-800 dark:text-gray-200">
                    <FolderIcon className="h-4 w-4 text-brass-600 dark:text-brass-400" />
                    {pastaConfig[section.tipo].label === group ? 'Arquivos' : pastaConfig[section.tipo].label}
                </h4>
                <span className="rounded-full bg-gray-200/70 px-2 py-0.5 text-xs font-semibold text-gray-600 dark:bg-gray-800 dark:text-gray-300">{section.files.length}</span>
            </div>
            <div className="p-1.5">{renderFileList(section.files, { emptyMessage: 'Pasta vazia.' })}</div>
        </div>
    ));

    const breadcrumb = [
        { label: 'Pastas', onClick: () => openLocation() },
        ...(group ? [{ label: group, onClick: () => openLocation({ group }) }] : []),
        ...(year ? [{ label: year === UNDATED ? 'Sem período' : year, onClick: () => openLocation({ group, year }) }] : []),
        ...(month ? [{ label: MONTH_LABELS[Number(month) - 1], onClick: () => openLocation({ group, year, month }) }] : []),
    ];
    // Cards de ano: os mesmos anos que a lista "Abrir outro ano" oferecia
    // (próximo ano até 10 anos atrás) mais qualquer ano que tenha arquivos.
    const currentYear = String(new Date().getFullYear());
    const yearCards = useMemo(() => {
        const current = Number(currentYear);
        const years = new Set([...yearsOfGroup, ...Array.from({ length: 12 }, (_, index) => String(current + 1 - index))]);
        return [...years].sort((left, right) => Number(right) - Number(left));
    }, [currentYear, yearsOfGroup]);

    // --- RENDERIZAÇÃO DO COMPONENTE ---
    return (
        <div className="w-full max-w-none space-y-5 px-0 py-2 text-gray-900 dark:text-gray-100 sm:space-y-6 sm:py-4">
            <div className="flex flex-col gap-4 xl:flex-row xl:items-end xl:justify-between">
                {loading && !empresaNome ? (
                    <div className="space-y-2"><div className="h-9 w-3/4 bg-gray-200 dark:bg-gray-700 rounded-md animate-pulse"></div><div className="h-6 w-1/2 bg-gray-200 dark:bg-gray-700 rounded-md animate-pulse"></div></div>
                ) : (
                    <div className="min-w-0">
                        <p className="text-xs font-bold text-brass-600 dark:text-brass-400">Documentos</p>
                        <h1 className="mt-2 break-words text-3xl tracking-tight font-semibold text-gray-950 dark:text-white sm:text-4xl">{empresaNome}</h1>
                        <p className="mt-2 text-sm text-gray-600 dark:text-gray-400">Gerencie arquivos e compartilhe documentos · CNPJ: {empresaCnpj}</p>
                    </div>
                )}
            </div>

            <section ref={companySwitcherRef} className="relative z-30 rounded-lg border border-gray-200 bg-white p-4 shadow-sm dark:border-gray-800 dark:bg-gray-900">
                <div className="flex flex-col gap-3 lg:flex-row lg:items-center">
                    <div className="flex shrink-0 items-center gap-3 lg:w-64">
                        <span className="flex h-10 w-10 items-center justify-center rounded-lg bg-sky-50 text-sky-700 dark:bg-sky-950/50 dark:text-sky-300">
                            <BuildingOffice2Icon className="h-5 w-5" />
                        </span>
                        <div className="min-w-0">
                            <p className="text-xs font-bold text-gray-500 dark:text-gray-400">Trocar de empresa</p>
                            <p className="mt-0.5 truncate text-sm text-gray-600 dark:text-gray-300">Acesse outra pasta rapidamente</p>
                        </div>
                    </div>

                    <div className="relative min-w-0 flex-1">
                        <MagnifyingGlassIcon className="pointer-events-none absolute left-3 top-1/2 h-5 w-5 -translate-y-1/2 text-gray-400" />
                        <input
                            type="text"
                            role="combobox"
                            aria-expanded={showCompanySwitcher}
                            aria-controls="company-switcher-results"
                            aria-autocomplete="list"
                            value={companySearch}
                            onChange={event => {
                                setCompanySearch(event.target.value);
                                setShowCompanySwitcher(true);
                            }}
                            onFocus={() => setShowCompanySwitcher(true)}
                            onKeyDown={handleCompanySearchKeyDown}
                            placeholder="Pesquise pelo nome ou CNPJ da empresa"
                            className="h-11 w-full rounded-lg border border-gray-200 bg-gray-50 pl-10 pr-11 text-sm text-gray-950 outline-none transition focus:border-sky-500 focus:bg-white focus:ring-2 focus:ring-sky-500/15 dark:border-gray-700 dark:bg-gray-950 dark:text-white dark:focus:border-sky-400 dark:focus:bg-gray-900"
                        />
                        {companySearch ? (
                            <button
                                type="button"
                                onClick={() => setCompanySearch('')}
                                aria-label="Limpar pesquisa de empresa"
                                className="absolute right-2 top-1/2 -translate-y-1/2 rounded-md p-1.5 text-gray-400 hover:bg-gray-200 hover:text-gray-700 dark:hover:bg-gray-800 dark:hover:text-gray-200"
                            >
                                <XMarkIcon className="h-4 w-4" />
                            </button>
                        ) : (
                            <ChevronUpDownIcon className="pointer-events-none absolute right-3 top-1/2 h-5 w-5 -translate-y-1/2 text-gray-400" />
                        )}

                        {showCompanySwitcher && (
                            <div id="company-switcher-results" role="listbox" className="absolute left-0 right-0 top-full z-40 mt-2 max-h-80 overflow-y-auto rounded-lg border border-gray-200 bg-white p-1.5 shadow-xl dark:border-gray-700 dark:bg-gray-900">
                                {loadingCompanies ? (
                                    <div className="flex items-center justify-center gap-2 px-4 py-6 text-sm text-gray-500 dark:text-gray-400">
                                        <ArrowPathIcon className="h-4 w-4 animate-spin" /> Carregando empresas…
                                    </div>
                                ) : companyResults.length === 0 ? (
                                    <div className="px-4 py-6 text-center text-sm text-gray-500 dark:text-gray-400">
                                        {empresasDisponiveis.length <= 1 ? 'Nenhuma outra empresa disponível.' : 'Nenhuma empresa encontrada.'}
                                    </div>
                                ) : (
                                    companyResults.map((empresa, index) => (
                                        <button
                                            key={empresa.id}
                                            type="button"
                                            role="option"
                                            aria-selected={index === activeCompanyIndex}
                                            onMouseEnter={() => setActiveCompanyIndex(index)}
                                            onClick={() => handleCompanyChange(empresa)}
                                            className={`flex w-full min-w-0 items-center gap-3 rounded-md px-3 py-2.5 text-left transition ${index === activeCompanyIndex ? 'bg-sky-50 text-sky-900 dark:bg-sky-950/50 dark:text-sky-100' : 'text-gray-800 hover:bg-gray-50 dark:text-gray-200 dark:hover:bg-gray-800'}`}
                                        >
                                            <FolderIcon className="h-5 w-5 shrink-0 text-brass-600 dark:text-brass-400" />
                                            <span className="min-w-0 flex-1">
                                                <span className="block truncate text-sm font-semibold">{empresa.nome}</span>
                                                <span className="mt-0.5 block text-xs text-gray-500 dark:text-gray-400">{formatCnpj(empresa.cnpj)}</span>
                                            </span>
                                            {!empresa.ativo && <span className="shrink-0 rounded-full bg-amber-100 px-2 py-0.5 text-[10px] font-semibold text-amber-800 dark:bg-amber-950/50 dark:text-amber-300">Não ativada</span>}
                                        </button>
                                    ))
                                )}
                                {companyResults.length === 8 && (
                                    <p className="border-t border-gray-100 px-3 py-2 text-center text-[11px] text-gray-500 dark:border-gray-800 dark:text-gray-400">Continue digitando para refinar a pesquisa.</p>
                                )}
                            </div>
                        )}
                    </div>
                </div>
            </section>

            <section className="grid gap-4 lg:grid-cols-[15rem_minmax(0,1fr)]">
                {/* Árvore lateral: áreas e, na área aberta, seus anos. */}
                <nav aria-label="Pastas da empresa" className="h-fit rounded-lg border border-gray-200 bg-white p-2 shadow-sm dark:border-gray-800 dark:bg-gray-900">
                    <button type="button" onClick={() => openLocation()} className={`flex w-full items-center gap-2 rounded-md px-3 py-2 text-left text-sm font-semibold transition ${level === 'root' ? 'bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-950' : 'text-gray-700 hover:bg-gray-100 dark:text-gray-200 dark:hover:bg-gray-800'}`}>
                        <HomeIcon className="h-4 w-4" /> Todas as pastas
                    </button>
                    <ul className="mt-1 space-y-0.5">
                        {groupNames.map(name => {
                            const active = group === name;
                            return (
                                <li key={name}>
                                    <button type="button" onClick={() => openLocation({ group: name })} className={`flex w-full items-center gap-2 rounded-md px-3 py-2 text-left text-sm transition ${active ? 'bg-brass-50 font-semibold text-brass-900 dark:bg-brass-900/30 dark:text-brass-100' : 'text-gray-700 hover:bg-gray-100 dark:text-gray-200 dark:hover:bg-gray-800'}`}>
                                        <FolderIcon className="h-4 w-4 shrink-0 text-brass-600 dark:text-brass-400" />
                                        <span className="min-w-0 flex-1 truncate">{name}</span>
                                        <span className="text-xs text-gray-500 dark:text-gray-400">{groupCount(name)}</span>
                                    </button>
                                    {active && periodicGroup && (
                                        <ul className="ml-5 mt-0.5 space-y-0.5 border-l border-gray-200 pl-2 dark:border-gray-700">
                                            {yearsOfGroup.map(value => (
                                                <li key={value}>
                                                    <button type="button" onClick={() => openLocation({ group: name, year: value })} className={`flex w-full items-center justify-between rounded-md px-2 py-1.5 text-left text-sm transition ${year === value ? 'font-semibold text-brass-700 dark:text-brass-300' : 'text-gray-600 hover:bg-gray-100 dark:text-gray-300 dark:hover:bg-gray-800'}`}>
                                                        <span>{value}</span>
                                                        <span className="text-xs text-gray-400">{countForYear(value) || ''}</span>
                                                    </button>
                                                </li>
                                            ))}
                                        </ul>
                                    )}
                                </li>
                            );
                        })}
                    </ul>
                </nav>

                <div className="min-w-0 overflow-hidden rounded-lg border border-gray-200 bg-white shadow-sm dark:border-gray-800 dark:bg-gray-900">
                    {/* Barra de endereço do explorador */}
                    <div className="flex flex-col gap-3 border-b border-gray-200 p-3 dark:border-gray-800 sm:flex-row sm:items-center">
                        <div className="flex min-w-0 flex-1 items-center gap-1">
                            <button type="button" onClick={goUp} disabled={level === 'root'} title="Voltar um nível" aria-label="Voltar um nível" className="rounded-md p-2 text-gray-500 hover:bg-gray-100 disabled:opacity-30 dark:text-gray-400 dark:hover:bg-gray-800">
                                <ArrowLeftIcon className="h-4 w-4" />
                            </button>
                            <ol className="flex min-w-0 flex-wrap items-center gap-0.5 text-sm">
                                {breadcrumb.map((crumb, index) => (
                                    <li key={crumb.label} className="flex items-center gap-0.5">
                                        {index > 0 && <ChevronRightIcon className="h-3.5 w-3.5 text-gray-400" />}
                                        <button type="button" onClick={crumb.onClick} className={`rounded px-1.5 py-1 ${index === breadcrumb.length - 1 ? 'font-semibold text-gray-950 dark:text-white' : 'text-gray-500 hover:bg-gray-100 hover:text-gray-900 dark:text-gray-400 dark:hover:bg-gray-800 dark:hover:text-white'}`}>
                                            {crumb.label}
                                        </button>
                                    </li>
                                ))}
                            </ol>
                        </div>
                        <div className="flex items-center gap-2">
                            <div className="relative sm:w-64">
                                <MagnifyingGlassIcon className="pointer-events-none absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-gray-400" />
                                <input type="search" value={fileSearch} onChange={event => setFileSearch(event.target.value)} placeholder="Buscar arquivo na empresa" aria-label="Buscar arquivo na empresa" className="h-9 w-full rounded-md border border-gray-200 bg-gray-50 pl-8 pr-2 text-sm outline-none focus:border-brass-500 focus:bg-white focus:ring-2 focus:ring-amber-100 dark:border-gray-700 dark:bg-gray-950 dark:text-white" />
                            </div>
                            {group && (
                                <button type="button" onClick={handleSyncGroup} disabled={isSyncing} title={`Sincronizar ${group} com a pasta de rede`} aria-label={`Sincronizar ${group} com a pasta de rede`} className="rounded-md p-2 text-gray-500 hover:bg-gray-100 disabled:opacity-50 dark:text-gray-400 dark:hover:bg-gray-800">
                                    <ArrowPathIcon className={`h-5 w-5 ${isSyncing ? 'animate-spin' : ''}`} />
                                </button>
                            )}
                        </div>
                    </div>

                    <div className="space-y-4 p-4 sm:p-5">
                        {error && (
                            <div role="alert" className="whitespace-pre-line break-words rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm font-semibold text-rose-700 dark:border-rose-900/70 dark:bg-rose-950/30 dark:text-rose-300">
                                {error}
                            </div>
                        )}
                        {uploadNotice && (
                            <div role="status" className="whitespace-pre-line break-words rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm font-semibold text-emerald-800 dark:border-emerald-900/70 dark:bg-emerald-950/30 dark:text-emerald-300">
                                {uploadNotice}
                            </div>
                        )}

                        {selectedFiles.length > 0 && (
                            <div className="flex flex-wrap items-center gap-2 rounded-lg border border-gray-200 bg-gray-50 p-3 dark:border-gray-700 dark:bg-gray-900/50">
                                <span className="text-sm font-medium text-gray-700 dark:text-gray-300">{selectedFiles.length} arquivo(s) selecionado(s)</span>
                                <button type="button" onClick={() => setSelectedFiles([])} className="text-xs font-semibold text-gray-500 hover:underline dark:text-gray-400">Limpar</button>
                                <div className="flex-grow"></div>
                                <button
                                    type="button"
                                    onClick={handleEmailClick}
                                    disabled={loading || uploading}
                                    className="group inline-flex h-11 items-center gap-2.5 rounded-full bg-slate-900 pl-1.5 pr-5 text-sm font-semibold text-white shadow-sm transition hover:bg-slate-800 hover:shadow-md active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-50 dark:bg-slate-100 dark:text-slate-950 dark:hover:bg-white"
                                >
                                    <span className="flex h-8 w-8 items-center justify-center rounded-full bg-brass-500 text-white transition group-hover:scale-105">
                                        <EnvelopeIcon className="h-4 w-4" />
                                    </span>
                                    Enviar por e-mail
                                </button>
                                <button
                                    type="button"
                                    onClick={handleWhatsAppClick}
                                    disabled={loading || uploading || selectedHasXml}
                                    title={selectedHasXml ? 'Arquivos XML não podem ser enviados por WhatsApp' : 'Enviar por WhatsApp'}
                                    aria-label="Enviar por WhatsApp"
                                    className="flex h-11 w-11 items-center justify-center rounded-full border border-gray-200 bg-white shadow-sm transition hover:scale-105 hover:border-green-500 hover:shadow-md active:scale-95 disabled:cursor-not-allowed disabled:opacity-40 disabled:grayscale disabled:hover:scale-100 dark:border-gray-700 dark:bg-white"
                                >
                                    <img src={whatsappLogo} alt="" className="h-8 w-8" draggable="false" />
                                </button>
                            </div>
                        )}

                        {loading && allFiles.length === 0 ? (
                            <div className="grid grid-cols-2 gap-3 md:grid-cols-3">
                                {[...Array(6)].map((_, index) => <div key={index} className="h-[4.5rem] animate-pulse rounded-lg bg-gray-100 dark:bg-gray-800" />)}
                            </div>
                        ) : fileSearch.trim() ? (
                            <div>
                                <h3 className="mb-2 text-sm font-semibold text-gray-700 dark:text-gray-200">
                                    {searchResults.length === 100 ? 'Primeiros 100 resultados' : `${searchResults.length} resultado(s)`} para “{fileSearch.trim()}”
                                </h3>
                                {renderFileList(searchResults, { showLocation: true, emptyMessage: 'Nenhum arquivo encontrado nesta empresa.' })}
                            </div>
                        ) : (
                            <>
                                {level === 'root' && (
                                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
                                        {groupNames.map(name => (
                                            <ExplorerTile key={name} title={name} count={groupCount(name)} onClick={() => openLocation({ group: name })} />
                                        ))}
                                    </div>
                                )}

                                {level === 'years' && (
                                    <>
                                        <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-4">
                                            {yearCards.map(value => (
                                                <ExplorerTile
                                                    key={value}
                                                    title={value}
                                                    count={countForYear(value)}
                                                    highlight={value === currentYear}
                                                    note={value === currentYear ? 'Ano atual' : undefined}
                                                    onClick={() => openLocation({ group, year: value })}
                                                />
                                            ))}
                                            {undatedFiles.length > 0 && (
                                                <ExplorerTile title="Sem período" subtitle={`${undatedFiles.length} arquivo(s) sem mês/ano`} count={undatedFiles.length} onClick={() => openLocation({ group, year: UNDATED })} />
                                            )}
                                        </div>
                                    </>
                                )}

                                {level === 'year' && (
                                    <>
                                        <div>
                                            <p className="mb-2 text-xs text-gray-500 dark:text-gray-400">Abra um mês para ver e enviar arquivos.</p>
                                            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-4">
                                                {MONTH_LABELS.map((label, index) => {
                                                    const value = padMonth(index + 1);
                                                    const isWorkMonth = year === workPeriod.year && value === workPeriod.month;
                                                    return (
                                                        <ExplorerTile
                                                            key={value}
                                                            title={label}
                                                            count={countForMonth(year, value)}
                                                            highlight={isWorkMonth}
                                                            note={isWorkMonth ? 'Mês de trabalho' : undefined}
                                                            onClick={() => openLocation({ group, year, month: value })}
                                                        />
                                                    );
                                                })}
                                            </div>
                                        </div>
                                        {annualFoldersOf(group).length > 0 && (
                                            <div className="space-y-3 border-t border-gray-200 pt-4 dark:border-gray-800">
                                                <h3 className="text-sm font-semibold text-gray-900 dark:text-white">Arquivos anuais de {year}</h3>
                                            </div>
                                        )}
                                    </>
                                )}

                                {currentTarget && (
                                    <div {...getRootProps()} className={`cursor-pointer rounded-lg border border-dashed p-6 text-center transition-all ${isDragActive ? 'border-brass-500 bg-brass-50 dark:bg-brass-900/20' : 'border-gray-300 hover:border-brass-500 dark:border-gray-700'}`}>
                                        <input {...getInputProps()} />
                                        <div className="flex flex-col items-center text-gray-500 dark:text-gray-400">
                                            <ArrowUpOnSquareIcon className="mb-2 h-9 w-9" />
                                            <p className="font-semibold">
                                                {uploading ? 'Enviando...' : isDragActive ? `Solte para salvar em ${describeTarget(currentTarget)}` : `Arraste ou clique para enviar para ${describeTarget(currentTarget)}`}
                                            </p>
                                            <p className="mt-1 text-xs">
                                                {currentTarget.group === 'Pessoal' && currentTarget.level === 'month'
                                                    ? 'Vários arquivos de uma vez. Folha (CutePDF), FGTS e guia DCTFWeb (INSS) são reconhecidos automaticamente.'
                                                    : 'Um arquivo por vez; o tipo é perguntado antes de salvar.'}
                                            </p>
                                        </div>
                                    </div>
                                )}

                                {['month', 'year', 'plain', 'undated'].includes(level) && (
                                    <div className="space-y-3">
                                        {level === 'undated' && (
                                            <p className="text-sm text-gray-600 dark:text-gray-300">Estes arquivos estão em pastas mensais ou anuais, mas não têm mês/ano registrado.</p>
                                        )}
                                        {renderSections()}
                                    </div>
                                )}
                            </>
                        )}
                    </div>
                </div>
            </section>

            <AnimatePresence>
                {showDocumentTypeModal && (
                    <motion.div
                        initial={{ opacity: 0 }}
                        animate={{ opacity: 1 }}
                        exit={{ opacity: 0 }}
                        className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/55 p-4 backdrop-blur-sm"
                        onMouseDown={closeDocumentTypeModal}
                    >
                        <motion.form
                            initial={{ opacity: 0, y: 16, scale: 0.98 }}
                            animate={{ opacity: 1, y: 0, scale: 1 }}
                            exit={{ opacity: 0, y: 12, scale: 0.98 }}
                            onMouseDown={event => event.stopPropagation()}
                            onSubmit={handleDocumentTypeSubmit}
                            className="w-full max-w-lg rounded-lg border border-gray-200 bg-white shadow-2xl dark:border-gray-700 dark:bg-gray-900"
                        >
                            <div className="flex items-start justify-between border-b border-gray-200 p-5 dark:border-gray-800">
                                <div>
                                    <p className="text-xs font-bold text-brass-600 dark:text-brass-400">Enviar para {describeTarget(pendingTarget)}</p>
                                    <h2 className="mt-1 text-xl font-semibold text-gray-950 dark:text-white">
                                        {pendingUploadFiles.length > 1 ? `Qual é o tipo destes ${pendingUploadFiles.length} arquivos?` : 'Qual é o tipo deste arquivo?'}
                                    </h2>
                                    {pendingUploadFiles.length > 1 || Object.keys(pendingUploadReasons).length ? (
                                        <ul className="mt-2 max-h-40 max-w-md space-y-1 overflow-y-auto text-sm text-gray-500 dark:text-gray-400">
                                            {pendingUploadFiles.map(file => (
                                                <li key={file.name} className="break-words">
                                                    {file.name}
                                                    {pendingUploadReasons[file.name] && <span className="text-amber-700 dark:text-amber-300"> — {pendingUploadReasons[file.name]}</span>}
                                                </li>
                                            ))}
                                        </ul>
                                    ) : (
                                        <p className="mt-1 max-w-md break-words text-sm text-gray-500 dark:text-gray-400">{pendingUploadFiles[0]?.name}</p>
                                    )}
                                </div>
                                <button type="button" onClick={closeDocumentTypeModal} disabled={uploading} className="rounded-md p-2 text-gray-400 hover:bg-gray-100 hover:text-gray-700 disabled:opacity-50 dark:hover:bg-gray-800 dark:hover:text-gray-200">
                                    <XMarkIcon className="h-5 w-5" />
                                </button>
                            </div>
                            <div className="space-y-4 p-5">
                                {error && (
                                    <div role="alert" className="whitespace-pre-line break-words rounded-md border border-rose-200 bg-rose-50 px-4 py-3 text-sm font-semibold text-rose-700 dark:border-rose-900/70 dark:bg-rose-950/30 dark:text-rose-300">
                                        {error}
                                    </div>
                                )}
                                <div>
                                    <label htmlFor="upload-document-type" className="mb-2 block text-sm font-semibold text-gray-700 dark:text-gray-200">Tipo do documento</label>
                                    <select
                                        id="upload-document-type"
                                        autoFocus
                                        required
                                        value={selectedDocumentType}
                                        onChange={event => setSelectedDocumentType(event.target.value)}
                                        className="w-full rounded-md border border-gray-300 bg-white p-3 text-gray-900 outline-none focus:border-brass-500 focus:ring-2 focus:ring-amber-100 dark:border-gray-600 dark:bg-gray-800 dark:text-white"
                                    >
                                        <option value="">Selecione o tipo correto</option>
                                        {uploadTypeGroups.length > 1
                                            ? uploadTypeGroups.map(entry => (
                                                <optgroup key={entry.tipo} label={entry.label}>
                                                    {entry.types.map(type => <option key={type.id} value={type.id}>{type.nome}</option>)}
                                                </optgroup>
                                            ))
                                            : uploadTypeGroups.flatMap(entry => entry.types).map(type => <option key={type.id} value={type.id}>{type.nome}</option>)}
                                    </select>
                                </div>
                                <p className="text-xs text-gray-500 dark:text-gray-400">
                                    {selectedTypeIsUnlimited
                                        ? `Documentos do tipo "Outro" não substituem nenhum arquivo${selectedUploadType ? ` e ficam em ${pastaConfig[selectedUploadType.folder_key]?.label}` : ''}; no aplicativo aparecem com o nome do arquivo.`
                                        : 'O aplicativo usará esta classificação; o nome do arquivo não será usado para descobrir o tipo.'}
                                </p>
                                {selectedUploadType && pendingUploadFiles.length > 0 && (() => {
                                    const newName = standardFileName(selectedUploadType, pendingTarget?.year, pendingTarget?.month, pendingUploadFiles[0].name);
                                    return newName ? (
                                        <div className="rounded-md border border-gray-200 bg-gray-50 px-4 py-3 text-sm text-gray-700 dark:border-gray-700 dark:bg-gray-800/60 dark:text-gray-200">
                                            Será salvo como <strong className="break-all">{newName}</strong>
                                        </div>
                                    ) : null;
                                })()}
                                {replacementDocument && (
                                    <div className="rounded-md border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900 dark:border-amber-900/70 dark:bg-amber-950/30 dark:text-amber-200">
                                        Já existe um documento deste tipo. Ao confirmar, <strong>{replacementDocument.nome_arquivo}</strong> será substituído pela nova versão.
                                    </div>
                                )}
                            </div>
                            <div className="flex flex-col-reverse gap-2 border-t border-gray-200 bg-gray-50 p-4 dark:border-gray-800 dark:bg-gray-900/70 sm:flex-row sm:justify-end">
                                <button type="button" onClick={closeDocumentTypeModal} disabled={uploading} className="h-10 rounded-md border border-gray-200 px-4 text-sm font-semibold text-gray-700 hover:bg-white disabled:opacity-50 dark:border-gray-700 dark:text-gray-200 dark:hover:bg-gray-800">Cancelar</button>
                                <button type="submit" disabled={uploading || !selectedDocumentType} className="inline-flex h-10 items-center justify-center gap-2 rounded-md bg-slate-900 px-4 text-sm font-semibold text-white hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-50 dark:bg-slate-100 dark:text-slate-950">
                                    {uploading ? <ArrowPathIcon className="h-4 w-4 animate-spin" /> : <CheckCircleIcon className="h-4 w-4" />}
                                    {uploading ? 'Enviando...' : replacementDocument ? 'Substituir documento' : 'Salvar documento'}
                                </button>
                            </div>
                        </motion.form>
                    </motion.div>
                )}
            </AnimatePresence>

            <AnimatePresence>
                {showEmailModal && (
                    <motion.div
                        initial={{ opacity: 0 }}
                        animate={{ opacity: 1 }}
                        exit={{ opacity: 0 }}
                        className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/55 p-4 backdrop-blur-sm"
                        onMouseDown={() => !sendingEmail && setShowEmailModal(false)}
                    >
                        <motion.form
                            initial={{ opacity: 0, y: 16, scale: 0.98 }}
                            animate={{ opacity: 1, y: 0, scale: 1 }}
                            exit={{ opacity: 0, y: 12, scale: 0.98 }}
                            onMouseDown={(event) => event.stopPropagation()}
                            onSubmit={handleEmailSubmit}
                            className="w-full max-w-lg rounded-lg border border-gray-200 bg-white shadow-2xl dark:border-gray-700 dark:bg-gray-900"
                        >
                            <div className="flex items-start justify-between border-b border-gray-200 p-5 dark:border-gray-800">
                                <div>
                                    <p className="text-xs font-bold text-brass-600 dark:text-brass-400">Envio avulso</p>
                                    <h2 className="mt-1 text-xl font-semibold text-gray-950 dark:text-white">Enviar arquivos por e-mail</h2>
                                    <p className="mt-1 text-sm text-gray-500 dark:text-gray-400">{selectedFiles.length} arquivo(s) selecionado(s)</p>
                                </div>
                                <button type="button" onClick={() => setShowEmailModal(false)} disabled={sendingEmail} className="rounded-md p-2 text-gray-400 hover:bg-gray-100 hover:text-gray-700 dark:hover:bg-gray-800 dark:hover:text-gray-200">
                                    <XMarkIcon className="h-5 w-5" />
                                </button>
                            </div>
                            <div className="p-5">
                                <label htmlFor="email-destinatario" className="text-xs font-bold text-gray-500 dark:text-gray-400">E-mail do destinatário</label>
                                <div className="relative mt-2">
                                    <EnvelopeIcon className="pointer-events-none absolute left-3 top-1/2 h-5 w-5 -translate-y-1/2 text-gray-400" />
                                    <input id="email-destinatario" type="email" required autoFocus value={emailDestinatario} onChange={(event) => setEmailDestinatario(event.target.value)} placeholder="destinatario@exemplo.com" className="h-11 w-full rounded-md border border-gray-200 bg-white pl-10 pr-3 text-sm text-gray-950 outline-none transition focus:border-brass-500 focus:ring-2 focus:ring-amber-100 dark:border-gray-700 dark:bg-gray-950 dark:text-white dark:focus:ring-amber-950/40" />
                                </div>
                                <p className="mt-2 text-xs text-gray-500 dark:text-gray-400">Você pode usar o e-mail cadastrado ou informar qualquer outro destinatário.</p>
                            </div>
                            <div className="flex flex-col-reverse gap-2 border-t border-gray-200 bg-gray-50 p-4 dark:border-gray-800 dark:bg-gray-900/70 sm:flex-row sm:justify-end">
                                <button type="button" onClick={() => setShowEmailModal(false)} disabled={sendingEmail} className="h-10 rounded-md border border-gray-200 px-4 text-sm font-semibold text-gray-700 hover:bg-white disabled:opacity-50 dark:border-gray-700 dark:text-gray-200 dark:hover:bg-gray-800">Cancelar</button>
                                <button type="submit" disabled={sendingEmail || !emailDestinatario.trim()} className="inline-flex h-10 items-center justify-center gap-2 rounded-md bg-slate-900 px-4 text-sm font-semibold text-white hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-50 dark:bg-slate-100 dark:text-slate-950">
                                    {sendingEmail ? <ArrowPathIcon className="h-4 w-4 animate-spin" /> : <CheckCircleIcon className="h-4 w-4" />}
                                    {sendingEmail ? 'Enviando...' : 'Confirmar envio'}
                                </button>
                            </div>
                        </motion.form>
                    </motion.div>
                )}
            </AnimatePresence>

            <AnimatePresence>
                {showWhatsAppModal && (
                    <motion.div
                        initial={{ opacity: 0 }}
                        animate={{ opacity: 1 }}
                        exit={{ opacity: 0 }}
                        className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/55 p-4 backdrop-blur-sm"
                        onMouseDown={() => !sendingWhatsApp && setShowWhatsAppModal(false)}
                    >
                        <motion.form
                            initial={{ opacity: 0, y: 16, scale: 0.98 }}
                            animate={{ opacity: 1, y: 0, scale: 1 }}
                            exit={{ opacity: 0, y: 12, scale: 0.98 }}
                            onMouseDown={(event) => event.stopPropagation()}
                            onSubmit={handleWhatsAppSubmit}
                            className="w-full max-w-lg rounded-lg border border-gray-200 bg-white shadow-2xl dark:border-gray-700 dark:bg-gray-900"
                        >
                            <div className="flex items-start justify-between border-b border-gray-200 p-5 dark:border-gray-800">
                                <div>
                                    <p className="text-xs font-bold text-emerald-600 dark:text-emerald-400">Envio avulso</p>
                                    <h2 className="mt-1 text-xl font-semibold text-gray-950 dark:text-white">Enviar arquivos por WhatsApp</h2>
                                    <p className="mt-1 text-sm text-gray-500 dark:text-gray-400">{selectedFiles.length} arquivo(s) selecionado(s)</p>
                                </div>
                                <button type="button" onClick={() => setShowWhatsAppModal(false)} disabled={sendingWhatsApp} className="rounded-md p-2 text-gray-400 hover:bg-gray-100 hover:text-gray-700 dark:hover:bg-gray-800 dark:hover:text-gray-200">
                                    <XMarkIcon className="h-5 w-5" />
                                </button>
                            </div>
                            <div className="p-5">
                                <label htmlFor="whatsapp-destinatario" className="text-xs font-bold text-gray-500 dark:text-gray-400">WhatsApp do destinatário</label>
                                <div className="mt-2 flex h-11 overflow-hidden rounded-md border border-gray-200 bg-white focus-within:border-emerald-500 focus-within:ring-2 focus-within:ring-emerald-100 dark:border-gray-700 dark:bg-gray-950 dark:focus-within:ring-emerald-950/40">
                                    <span className="flex items-center border-r border-gray-200 bg-gray-50 px-3 text-sm font-bold text-gray-700 dark:border-gray-700 dark:bg-gray-800 dark:text-gray-200">+55</span>
                                    <input
                                        id="whatsapp-destinatario"
                                        type="tel"
                                        inputMode="numeric"
                                        required
                                        autoFocus
                                        value={whatsAppDestinatario}
                                        onChange={(event) => setWhatsAppDestinatario(formatBrazilianPhone(event.target.value))}
                                        placeholder="(28) 99999-9999 ou (28) 9999-9999"
                                        pattern="[(][0-9]{2}[)] [0-9]{4,5}-[0-9]{4}"
                                        title="Digite o número no formato (DD) 99999-9999 ou (DD) 9999-9999"
                                        className="min-w-0 flex-1 bg-transparent px-3 text-sm text-gray-950 outline-none dark:text-white"
                                    />
                                </div>
                                <div className={`mt-3 rounded-md px-3 py-2 text-xs font-semibold ${[10, 11].includes(getBrazilianLocalPhoneDigits(whatsAppDestinatario).length) ? 'bg-emerald-50 text-emerald-700 dark:bg-emerald-950/30 dark:text-emerald-300' : 'bg-amber-50 text-amber-800 dark:bg-amber-950/30 dark:text-amber-300'}`}>
                                    Formatos aceitos: +55 (DD) 99999-9999 ou +55 (DD) 9999-9999
                                </div>
                                <p className="mt-2 text-xs text-gray-500 dark:text-gray-400">O código do Brasil (+55) já será incluído automaticamente.</p>
                            </div>
                            <div className="flex flex-col-reverse gap-2 border-t border-gray-200 bg-gray-50 p-4 dark:border-gray-800 dark:bg-gray-900/70 sm:flex-row sm:justify-end">
                                <button type="button" onClick={() => setShowWhatsAppModal(false)} disabled={sendingWhatsApp} className="h-10 rounded-md border border-gray-200 px-4 text-sm font-semibold text-gray-700 hover:bg-white disabled:opacity-50 dark:border-gray-700 dark:text-gray-200 dark:hover:bg-gray-800">Cancelar</button>
                                <button type="submit" disabled={sendingWhatsApp || ![10, 11].includes(getBrazilianLocalPhoneDigits(whatsAppDestinatario).length)} className="inline-flex h-10 items-center justify-center gap-2 rounded-md bg-emerald-600 px-4 text-sm font-semibold text-white hover:bg-emerald-700 disabled:cursor-not-allowed disabled:opacity-50">
                                    {sendingWhatsApp ? <ArrowPathIcon className="h-4 w-4 animate-spin" /> : <ChatBubbleBottomCenterTextIcon className="h-4 w-4" />}
                                    {sendingWhatsApp ? 'Enviando...' : 'Confirmar envio'}
                                </button>
                            </div>
                        </motion.form>
                    </motion.div>
                )}
            </AnimatePresence>
        </div>
    );
};

export default PastaManager;
