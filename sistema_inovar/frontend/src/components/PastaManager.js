import React, { useState, useEffect, useCallback, useMemo, useRef } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import axiosInstance from '../api/axiosInstance';
import { motion, AnimatePresence } from 'framer-motion';
import { useDropzone } from 'react-dropzone';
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
    TrashIcon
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

const sortYearsForDisplay = (years) => {
    const currentYear = new Date().getFullYear().toString();
    return [...years].sort((a, b) => {
        if (a === currentYear && b !== currentYear) return -1;
        if (b === currentYear && a !== currentYear) return 1;

        const numericA = Number(a);
        const numericB = Number(b);
        if (!Number.isNaN(numericA) && !Number.isNaN(numericB)) {
            return numericB - numericA;
        }

        return b.localeCompare(a);
    });
};

const isPersonnelFolder = tipo => String(tipo || '').startsWith('pessoal_');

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

const groupFilesByYearAndMonth = (files) => {
    if (!files || files.length === 0) return {};
    const grouped = files.reduce((acc, file) => {
        if (!file.ano || !file.mes) return acc;
        const year = file.ano.toString();
        const monthNumber = parseInt(file.mes, 10);
        if (isNaN(monthNumber) || monthNumber < 1 || monthNumber > 12) return acc;
        const monthKey = `${file.mes.padStart(2, '0')}${year}`;
        const monthName = monthOrder[monthNumber - 1] || `Mês ${file.mes}`;
        if (!acc[year]) acc[year] = {};
        if (!acc[year][monthKey]) {
            acc[year][monthKey] = { monthNameDisplay: monthName.charAt(0).toUpperCase() + monthName.slice(1), monthSortKey: monthNumber, files: [] };
        }
        acc[year][monthKey].files.push(file);
        return acc;
    }, {});
    const sortedYears = sortYearsForDisplay(Object.keys(grouped));
    const result = {};
    for (const year of sortedYears) {
        const yearData = grouped[year];
        const sortedMonthKeys = Object.keys(yearData).sort((a, b) => yearData[b].monthSortKey - yearData[a].monthSortKey);
        result[year] = {};
        for (const monthKey of sortedMonthKeys) {
            result[year][monthKey] = yearData[monthKey];
        }
    }
    return result;
};

const FileActions = ({ file, folderType, onRename, onDelete, busy }) => (
    <div className="flex flex-shrink-0 items-center gap-1">
        <a href={buildFileViewUrl(folderType, file.id)} target="_blank" rel="noopener noreferrer" className="rounded-md px-2 py-1 text-sm font-medium text-indigo-600 hover:bg-indigo-50 dark:text-indigo-400 dark:hover:bg-indigo-950/30">Ver</a>
        <button type="button" onClick={() => onRename(file)} disabled={busy} className="rounded-md p-1.5 text-gray-500 hover:bg-amber-50 hover:text-amber-700 disabled:opacity-40 dark:text-gray-400 dark:hover:bg-amber-950/30 dark:hover:text-amber-300" title={`Renomear ${file.nome_arquivo}`} aria-label={`Renomear ${file.nome_arquivo}`}>
            <PencilSquareIcon className="h-4 w-4" />
        </button>
        <button type="button" onClick={() => onDelete(file)} disabled={busy} className="rounded-md p-1.5 text-gray-500 hover:bg-rose-50 hover:text-rose-700 disabled:opacity-40 dark:text-gray-400 dark:hover:bg-rose-950/30 dark:hover:text-rose-300" title={`Excluir ${file.nome_arquivo}`} aria-label={`Excluir ${file.nome_arquivo}`}>
            <TrashIcon className="h-4 w-4" />
        </button>
    </div>
);

// --- SUB-COMPONENTE ACORDEÃO ESTILIZADO ---
const YearMonthAccordion = ({ files, selectedFiles, toggleFileSelection, folderType, onRename, onDelete, fileOperationId }) => {
    const [activeYear, setActiveYear] = useState(null);
    const groupedData = useMemo(() => groupFilesByYearAndMonth(files), [files]);
    const sortedYears = useMemo(() => sortYearsForDisplay(Object.keys(groupedData)), [groupedData]);

    useEffect(() => {
        if (sortedYears.length > 0) {
            setActiveYear(sortedYears[0]);
        }
    }, [sortedYears]);

    if (!files || files.length === 0) return <div className="text-center py-10"><p className="text-gray-500 dark:text-gray-400 italic">Nenhum arquivo nesta pasta.</p></div>;
    if (sortedYears.length === 0) return <div className="text-center py-10"><p className="text-gray-500 dark:text-gray-400 italic">Não foi possível agrupar os arquivos por data.</p></div>;

    return (
        <div className="space-y-2">
            {sortedYears.map(year => (
                <div key={year} className="bg-gray-50 dark:bg-gray-800/50 rounded-lg border border-gray-200 dark:border-gray-700 overflow-hidden">
                    <button onClick={() => setActiveYear(activeYear === year ? null : year)} className="w-full flex justify-between items-center p-4">
                        <span className="font-semibold text-lg text-gray-700 dark:text-indigo-300">Ano: {year}</span>
                        <span className={`transform transition-transform duration-200 ${activeYear === year ? 'rotate-180' : ''}`}><svg className="h-5 w-5 text-gray-500 dark:text-gray-400" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20" fill="currentColor"><path fillRule="evenodd" d="M5.293 7.293a1 1 0 011.414 0L10 10.586l3.293-3.293a1 1 0 111.414 1.414l-4 4a1 1 0 01-1.414 0l-4-4a1 1 0 010-1.414z" clipRule="evenodd" /></svg></span>
                    </button>
                    {activeYear === year && (
                        <div className="border-t border-gray-200 dark:border-gray-700">
                            {Object.values(groupedData[year]).map(monthData => (
                                <div key={monthData.monthNameDisplay} className="border-b border-gray-200 dark:border-gray-700 last:border-b-0">
                                    <h4 className="p-3 px-6 bg-gray-100 dark:bg-gray-700/50 font-semibold text-gray-600 dark:text-gray-300">{monthData.monthNameDisplay}</h4>
                                    <ul className="space-y-1 p-4">
                                        {monthData.files.map(file => (
                                            <li key={file.id} className="flex items-center space-x-3 p-2 text-gray-800 dark:text-gray-200 hover:bg-gray-100 dark:hover:bg-gray-700/50 rounded-md">
                                                <input type="checkbox" checked={selectedFiles.includes(file.id)} onChange={() => toggleFileSelection(file.id)} className="form-checkbox h-4 w-4 rounded bg-gray-200 dark:bg-gray-600 border-gray-300 dark:border-gray-500 text-indigo-600 focus:ring-indigo-500"/>
                                                <DocumentTextIcon className="h-6 w-6 text-gray-400 dark:text-gray-500 flex-shrink-0" />
                                                <span className="flex-grow truncate" title={file.nome_arquivo}>{file.nome_arquivo}</span>
                                                <FileActions file={file} folderType={folderType} onRename={onRename} onDelete={onDelete} busy={fileOperationId === file.id} />
                                            </li>
                                        ))}
                                    </ul>
                                </div>
                            ))}
                        </div>
                    )}
                </div>
            ))}
        </div>
    );
};

// --- COMPONENTE PRINCIPAL DA PÁGINA ---
const PastaManager = () => {
    // --- ESTADO DO COMPONENTE ---
    const { empresaId } = useParams();
    const navigate = useNavigate();
    const companySwitcherRef = useRef(null);
    const [pastas, setPastas] = useState([]);
    const [activeFolderGroup, setActiveFolderGroup] = useState('Constitutivos');
    const [selectedPasta, setSelectedPasta] = useState(null);
    const [empresaNome, setEmpresaNome] = useState('');
    const [empresaCnpj, setEmpresaCnpj] = useState('');
    const [empresaEmail, setEmpresaEmail] = useState('');
    const [empresaTelefone, setEmpresaTelefone] = useState('');
    const [arquivos, setArquivos] = useState({});
    const [selectedFiles, setSelectedFiles] = useState([]);
    const [loading, setLoading] = useState(true);
    const [uploading, setUploading] = useState(false);
    const [error, setError] = useState(null);
    const [isRefreshingPasta, setIsRefreshingPasta] = useState(false);
    const [targetUploadYear, setTargetUploadYear] = useState('');
    const [targetUploadMonth, setTargetUploadMonth] = useState('');
    const [documentTypes, setDocumentTypes] = useState([]);
    const [selectedDocumentType, setSelectedDocumentType] = useState('');
    const [pendingUploadFiles, setPendingUploadFiles] = useState([]);
    const [pendingUploadReasons, setPendingUploadReasons] = useState({});
    const [uploadNotice, setUploadNotice] = useState('');
    const [pendingUploadFolder, setPendingUploadFolder] = useState('');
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

    const uploadDocumentTypes = useMemo(
        // O tipo "Outro" (ilimitado) fica sempre no fim da lista.
        () => documentTypes
            .filter(type => type.folder_key === pendingUploadFolder)
            .sort((left, right) => Number(Boolean(left.ilimitado)) - Number(Boolean(right.ilimitado))),
        [documentTypes, pendingUploadFolder],
    );
    const selectedTypeIsUnlimited = useMemo(
        () => Boolean(documentTypes.find(type => String(type.id) === String(selectedDocumentType))?.ilimitado),
        [documentTypes, selectedDocumentType],
    );
    const replacementDocument = useMemo(
        () => pendingUploadFolder === 'fiscal_xml' || selectedTypeIsUnlimited
            ? undefined
            : (arquivos[pendingUploadFolder] || []).find(
                file => file.status === 'disponivel'
                    && String(file.tipo_documento) === String(selectedDocumentType),
            ),
        [arquivos, pendingUploadFolder, selectedDocumentType, selectedTypeIsUnlimited],
    );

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
        setSelectedPasta(null);
        setSelectedFiles([]);
        setActiveFolderGroup('Constitutivos');
        setArquivos({});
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
        setPastas(pastaTypes.map(tipo => ({ tipo, id: tipo })));
        axiosInstance.get('/api/documentos-empresa/tipos/')
            .then(response => setDocumentTypes(Array.isArray(response.data) ? response.data : []))
            .catch(() => setDocumentTypes([]));
        fetchData();
    }, [fetchData]);

    // Envia um arquivo por vez: dois envios simultâneos do mesmo tipo e
    // competência disputariam a substituição da versão atual.
    // Cada item: { file, typeId, folderKey, ano?, mes? } (ano/mes vindos do nome).
    const uploadItems = useCallback(async (items) => {
        if (!empresaNome || !empresaCnpj) { alert('Aguarde os dados da empresa carregarem.'); return null; }
        setUploading(true);
        setError(null);
        const sent = [];
        const failed = [];
        try {
            for (const item of items) {
                const formData = new FormData();
                formData.append('caminho_arquivo', item.file);
                formData.append('nome_arquivo', item.file.name);
                formData.append('empresa', empresaId);
                formData.append('folder_key', item.folderKey);
                formData.append('tipo_documento', item.typeId);

                // Competência do nome do arquivo; senão o mês/ano selecionado ou o mês anterior.
                if (periodFolderTypes.includes(item.folderKey)) {
                    const previousUploadPeriod = getPreviousUploadPeriod();
                    formData.append('mes', item.mes || targetUploadMonth || previousUploadPeriod.month);
                    formData.append('ano', item.ano || targetUploadYear || previousUploadPeriod.year);
                }
                if (annualFolderTypes.includes(item.folderKey)) {
                    formData.append('ano', item.ano || targetUploadYear || new Date().getFullYear().toString());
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
                const sentNote = sent.length ? `\n${sent.length} ${sent.length === 1 ? 'arquivo foi enviado' : 'arquivos foram enviados'} normalmente.` : '';
                setError(`${intro}\n${failed.map(entry => `• ${entry.message}`).join('\n')}${sentNote}`);
            }
            return { sent, failed };
        } finally {
            setUploading(false);
        }
    }, [empresaNome, empresaCnpj, empresaId, targetUploadYear, targetUploadMonth, fetchData]);

    const openDocumentTypeModal = (files, pastaTipo, reasons = {}) => {
        setPendingUploadFiles(files);
        setPendingUploadReasons(reasons);
        setPendingUploadFolder(pastaTipo);
        setSelectedDocumentType('');
        setShowDocumentTypeModal(true);
    };

    // Pastas de Pessoal: Folha (CutePDF), FGTS (só números) e INSS (GUIA_DCTFWEB)
    // são reconhecidos pelo nome e enviados direto; o resto pede o tipo.
    const uploadPersonnelFiles = useCallback(async (acceptedFiles, pastaTipo) => {
        setError(null);
        setUploadNotice('');
        let recognition;
        try {
            const response = await axiosInstance.post('/api/documentos-empresa/reconhecer-pessoal/', {
                empresa_id: empresaId,
                nomes: acceptedFiles.map(file => file.name),
            });
            recognition = Array.isArray(response.data) ? response.data : [];
        } catch {
            recognition = [];
        }
        const recognized = [];
        const unrecognized = [];
        const reasons = {};
        acceptedFiles.forEach((file, index) => {
            const result = recognition[index];
            if (result?.tipo_documento) {
                recognized.push({ file, result });
            } else {
                unrecognized.push(file);
                if (result?.motivo) reasons[file.name] = result.motivo;
            }
        });

        if (recognized.length) {
            const outcome = await uploadItems(recognized.map(({ file, result }) => ({
                file,
                typeId: String(result.tipo_documento),
                folderKey: result.folder_key,
                ano: result.ano,
                mes: result.mes,
            })));
            if (outcome?.sent.length) {
                const byType = outcome.sent.reduce((acc, item) => {
                    const name = recognized.find(entry => entry.file === item.file)?.result.tipo_nome;
                    acc[name] = (acc[name] || 0) + 1;
                    return acc;
                }, {});
                const summary = Object.entries(byType).map(([name, count]) => `${name} (${count})`).join(', ');
                setUploadNotice(`Reconhecidos e enviados: ${summary}.`);
            }
        }
        if (unrecognized.length) openDocumentTypeModal(unrecognized, pastaTipo, reasons);
    }, [empresaId, uploadItems]);

    const requestDocumentType = useCallback(async (acceptedFiles, pastaTipo) => {
        if (!acceptedFiles.length) return;
        setUploadNotice('');
        setError(null);
        if (pastaTipo === 'outros') {
            const internalOtherType = documentTypes.find(
                type => type.codigo === 'outro' && type.folder_key === 'outros',
            );
            if (!internalOtherType) {
                setError('A configuração da pasta Outros não está disponível. Atualize a página e tente novamente.');
                return;
            }
            await uploadItems([{ file: acceptedFiles[0], typeId: String(internalOtherType.id), folderKey: pastaTipo }]);
            return;
        }
        if (isPersonnelFolder(pastaTipo)) {
            await uploadPersonnelFiles(acceptedFiles, pastaTipo);
            return;
        }
        openDocumentTypeModal([acceptedFiles[0]], pastaTipo);
    }, [documentTypes, uploadItems, uploadPersonnelFiles]);

    const resetDocumentTypeModal = () => {
        setShowDocumentTypeModal(false);
        setPendingUploadFiles([]);
        setPendingUploadReasons({});
        setPendingUploadFolder('');
        setSelectedDocumentType('');
    };

    const handleDocumentTypeSubmit = async event => {
        event.preventDefault();
        if (!selectedDocumentType || !pendingUploadFiles.length || !pendingUploadFolder) return;
        const selectedType = documentTypes.find(type => String(type.id) === String(selectedDocumentType));
        const outcome = await uploadItems(pendingUploadFiles.map(file => ({
            file,
            typeId: selectedDocumentType,
            folderKey: selectedType?.folder_key || pendingUploadFolder,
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

    // Hook do Dropzone funcional
    const { getRootProps, getInputProps, isDragActive } = useDropzone({
        onDrop: acceptedFiles => { if (selectedPasta) requestDocumentType(acceptedFiles, selectedPasta.tipo) },
        noKeyboard: true,
        // Nas pastas de Pessoal é possível enviar vários arquivos de uma vez.
        multiple: isPersonnelFolder(selectedPasta?.tipo),
    });
    
    // --- HANDLERS DE INTERAÇÃO COM LÓGICA COMPLETA ---
    const toggleFileSelection = (fileId) => setSelectedFiles(prev => prev.includes(fileId) ? prev.filter(id => id !== fileId) : [...prev, fileId]);
    const handlePastaClick = (pasta) => {
        setSelectedPasta(pasta); 
        setSelectedFiles([]); 
        setError(null);
        setTargetUploadYear('');
        setTargetUploadMonth('');
        setSelectedDocumentType('');
    };

    const handleFolderGroupClick = (group) => {
        setActiveFolderGroup(group);
        setSelectedPasta(null);
        setSelectedFiles([]);
        setError(null);
        setSelectedDocumentType('');
    };

    const handleRefreshSelectedPasta = async () => {
        if (!selectedPasta) return;
        setIsRefreshingPasta(true);
        setError(null);
        try {
            const response = await axiosInstance.post('/api/documentos-empresa/sincronizar/', { empresa_id: empresaId, folder_key: selectedPasta.tipo });
            alert(response.data.message || 'Pasta sincronizada com sucesso!');
            fetchData();
        } catch (err) {
            alert(err.response?.data?.error || `Falha ao sincronizar a pasta.`);
        } finally {
            setIsRefreshingPasta(false);
        }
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
                [selectedPasta.tipo]: (prev[selectedPasta.tipo] || []).map(item => item.id === file.id ? response.data : item),
            }));
        } catch (err) {
            setError(err.response?.data?.error || 'Não foi possível renomear o arquivo.');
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
                [selectedPasta.tipo]: (prev[selectedPasta.tipo] || []).filter(item => item.id !== file.id),
            }));
            setSelectedFiles(prev => prev.filter(id => id !== file.id));
        } catch (err) {
            setError(err.response?.data?.error || 'Não foi possível excluir o arquivo.');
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
            tipo_pasta: selectedPasta.tipo,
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
            tipo_pasta: selectedPasta.tipo,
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

            <section className="rounded-lg border border-gray-200 bg-white p-4 shadow-sm dark:border-gray-800 dark:bg-gray-900">
                <div className="flex items-center justify-between gap-3">
                    <div>
                        <h2 className="text-xs font-bold text-gray-500 dark:text-gray-400">Pastas gerais</h2>
                        <p className="mt-1 text-sm text-gray-500 dark:text-gray-400">Escolha uma área para visualizar suas subpastas.</p>
                    </div>
                </div>

                <div className="mt-4 grid grid-cols-2 gap-2 md:grid-cols-3 xl:grid-cols-6">
                    {Object.entries(pastaGroups).map(([group, tipos]) => {
                        const fileCount = tipos.reduce((total, tipo) => total + (arquivos[tipo]?.length || 0), 0);
                        const active = activeFolderGroup === group;
                        return (
                            <button key={group} onClick={() => handleFolderGroupClick(group)} className={`flex min-h-20 items-center gap-3 rounded-lg border px-3 py-3 text-left transition ${active ? 'border-slate-900 bg-slate-900 text-white shadow-sm dark:border-slate-100 dark:bg-slate-100 dark:text-slate-950' : 'border-gray-200 bg-gray-50 hover:border-brass-500 hover:bg-white dark:border-gray-700 dark:bg-gray-800/60 dark:hover:bg-gray-800'}`}>
                                <FolderIcon className={`h-7 w-7 shrink-0 ${active ? 'text-current' : 'text-brass-500'}`} />
                                <span className="min-w-0">
                                    <span className="block truncate text-sm font-semibold">{group}</span>
                                    <span className={`mt-0.5 block text-xs ${active ? 'opacity-70' : 'text-gray-500 dark:text-gray-400'}`}>{fileCount} arquivo(s)</span>
                                </span>
                            </button>
                        );
                    })}
                </div>

                <div className="mt-5 border-t border-gray-200 pt-4 dark:border-gray-800">
                    <h3 className="text-sm font-semibold text-gray-900 dark:text-white">Subpastas de {activeFolderGroup}</h3>
                    <div className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
                        {(pastaGroups[activeFolderGroup] || []).map(tipo => {
                            const pasta = pastas.find(item => item.tipo === tipo) || { tipo, id: tipo };
                            const active = selectedPasta?.id === pasta.id;
                            return (
                                <motion.button key={pasta.id} onClick={() => handlePastaClick(pasta)} whileHover={{ x: 2 }} className={`flex items-center justify-between rounded-lg border px-4 py-3 text-left transition ${active ? 'border-brass-500 bg-brass-50 text-brass-900 dark:bg-brass-900/30 dark:text-brass-100' : 'border-gray-200 bg-white hover:border-brass-500 dark:border-gray-700 dark:bg-gray-900'}`}>
                                    <span className="flex min-w-0 items-center gap-3">
                                        <FolderIcon className="h-5 w-5 shrink-0 text-brass-600 dark:text-brass-400" />
                                        <span className="truncate text-sm font-semibold">{pastaConfig[tipo].label}</span>
                                    </span>
                                    <span className="ml-3 rounded-full bg-gray-100 px-2 py-0.5 text-xs font-semibold text-gray-600 dark:bg-gray-800 dark:text-gray-300">{arquivos[tipo]?.length || 0}</span>
                                </motion.button>
                            );
                        })}
                    </div>
                </div>
            </section>

            <AnimatePresence mode="wait">
                {selectedPasta && (
                <motion.div key={selectedPasta.id} initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -20 }} transition={{ duration: 0.3 }}>
                    <div className="overflow-hidden rounded-lg border border-gray-200 bg-white shadow-sm dark:border-gray-800 dark:bg-gray-900">
                        <div className="p-4 sm:p-6 border-b border-gray-200 dark:border-gray-700 flex justify-between items-center">
                            <div><p className="text-xs font-bold text-brass-600 dark:text-brass-400">{pastaConfig[selectedPasta.tipo]?.group}</p><h3 className="mt-1 text-xl font-semibold text-gray-950 dark:text-white">{pastaConfig[selectedPasta.tipo]?.label || selectedPasta.tipo.replace(/_/g, ' ')}</h3></div>
                            <button onClick={handleRefreshSelectedPasta} disabled={isRefreshingPasta} className="p-2 text-gray-500 dark:text-gray-400 hover:bg-gray-100 dark:hover:bg-gray-700 rounded-full transition-colors" title="Sincronizar Pasta">
                                {isRefreshingPasta ? <svg className="animate-spin h-5 w-5" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24"><circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4"></circle><path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path></svg> : <ArrowPathIcon className="h-5 w-5" />}
                            </button>
                        </div>
                        
                        <div className="p-4 sm:p-6">
                            {error && (
                                <div role="alert" className="mb-4 whitespace-pre-line break-words rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm font-semibold text-rose-700 dark:border-rose-900/70 dark:bg-rose-950/30 dark:text-rose-300">
                                    {error}
                                </div>
                            )}
                            {uploadNotice && (
                                <div className="mb-4 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm font-semibold text-emerald-800 dark:border-emerald-900/70 dark:bg-emerald-950/30 dark:text-emerald-300">
                                    {uploadNotice}
                                </div>
                            )}
                            {([...periodFolderTypes, ...annualFolderTypes].includes(selectedPasta.tipo)) && (
                                <div className="mb-6 p-4 bg-gray-50 dark:bg-gray-900/50 rounded-lg border border-gray-200 dark:border-gray-700">
                                    <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">Período para Upload (Opcional)</label>
                                    <div className="grid grid-cols-2 gap-4">
                                        {periodFolderTypes.includes(selectedPasta.tipo) && <select value={targetUploadMonth} onChange={(e) => setTargetUploadMonth(e.target.value)} className="w-full p-3 bg-white dark:bg-gray-700 text-gray-900 dark:text-white rounded-md border-gray-300 dark:border-gray-600 focus:ring-2 focus:ring-indigo-500">
                                            <option value="">Mês Anterior</option>
                                            {monthOrder.map((month, index) => <option key={index} value={(index + 1).toString().padStart(2, '0')}>{month.charAt(0).toUpperCase() + month.slice(1)}</option>)}
                                        </select>}
                                        <select value={targetUploadYear} onChange={(e) => setTargetUploadYear(e.target.value)} className="w-full p-3 bg-white dark:bg-gray-700 text-gray-900 dark:text-white rounded-md border-gray-300 dark:border-gray-600 focus:ring-2 focus:ring-indigo-500">
                                            <option value="">Ano do Mês Anterior</option>
                                            {[...Array(5)].map((_, i) => <option key={i} value={new Date().getFullYear() - i}>{new Date().getFullYear() - i}</option>)}
                                        </select>
                                    </div>
                                </div>
                            )}
                            <div {...getRootProps()} className={`cursor-pointer rounded-lg border border-dashed p-8 text-center transition-all ${isDragActive ? 'border-brass-500 bg-brass-50 dark:bg-brass-900/20' : 'border-gray-300 hover:border-brass-500 dark:border-gray-700'}`}>
                                <input {...getInputProps()}/>
                                <div className="flex flex-col items-center text-gray-500 dark:text-gray-400">
                                    <ArrowUpOnSquareIcon className="mx-auto h-10 w-10 mb-2"/>
                                    <p className="font-semibold">{uploading ? 'Enviando...' : (isDragActive ? 'Solte os arquivos...' : 'Arraste ou clique para selecionar')}</p>
                                    {isPersonnelFolder(selectedPasta.tipo) && (
                                        <p className="mt-1 text-xs">Vários arquivos de uma vez. Folha (CutePDF), FGTS e guia DCTFWeb (INSS) são reconhecidos automaticamente.</p>
                                    )}
                                </div>
                            </div>
                        </div>

                        {selectedFiles.length > 0 && (
                            <div className="p-4 bg-gray-50 dark:bg-gray-900/50 border-y border-gray-200 dark:border-gray-700 flex items-center gap-2">
                                <span className="text-sm font-medium text-gray-700 dark:text-gray-300">{selectedFiles.length} arquivo(s) selecionado(s)</span>
                                <div className="flex-grow"></div>
                                <button onClick={handleEmailClick} disabled={loading || uploading} className="flex items-center gap-2 rounded-md bg-slate-900 px-3 py-2 text-sm font-semibold text-white hover:bg-slate-800 disabled:opacity-50 dark:bg-slate-100 dark:text-slate-950"><EnvelopeIcon className="h-4 w-4"/> Enviar por e-mail</button>
                                <button onClick={handleWhatsAppClick} disabled={loading || uploading || selectedPasta.tipo === 'fiscal_xml'} className="flex items-center gap-2 px-3 py-2 text-sm bg-green-600 text-white rounded-md hover:bg-green-700 disabled:opacity-50"><ChatBubbleBottomCenterTextIcon className="h-4 w-4"/> Enviar WhatsApp</button>
                            </div>
                        )}

                        <div className="p-2 sm:p-4">
                            {loading ? <p className="text-center py-10 text-gray-500 dark:text-gray-400">Carregando...</p> : 
                            <>
                                {(!arquivos[selectedPasta.tipo] || arquivos[selectedPasta.tipo].length === 0) ? 
                                    <p className="text-center py-10 text-gray-500 dark:text-gray-400">Nenhum arquivo nesta pasta.</p> :
                                    (periodFolderTypes.includes(selectedPasta.tipo)) ? (
                                        <YearMonthAccordion files={arquivos[selectedPasta.tipo]} selectedFiles={selectedFiles} toggleFileSelection={toggleFileSelection} folderType={selectedPasta.tipo} onRename={handleRenameFile} onDelete={handleDeleteFile} fileOperationId={fileOperationId} />
                                    ) : (
                                        <ul className="space-y-1">{(arquivos[selectedPasta.tipo]).map(file => (
                                            <li key={file.id} className="flex items-center space-x-3 p-3 text-gray-800 dark:text-gray-200 hover:bg-gray-50 dark:hover:bg-gray-700/50 rounded-md">
                                                <input type="checkbox" checked={selectedFiles.includes(file.id)} onChange={() => toggleFileSelection(file.id)} className="form-checkbox h-4 w-4 rounded bg-gray-200 dark:bg-gray-600 border-gray-300 dark:border-gray-500 text-indigo-600 focus:ring-indigo-500" />
                                                <DocumentTextIcon className="h-6 w-6 text-gray-400 dark:text-gray-500 flex-shrink-0" />
                                                <span className="flex-grow truncate" title={file.nome_arquivo}>{file.nome_arquivo}</span>
                                                {file.status === 'substituido' && (<span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs font-semibold text-slate-600 dark:bg-slate-800 dark:text-slate-300">Histórico</span>)}
                                                {['pessoal_guias', 'fiscal_guias'].includes(selectedPasta.tipo) && (<span className={`text-xs px-2 py-0.5 font-semibold rounded-full ${file.entregue ? 'bg-green-100 text-green-800 dark:bg-green-800/60 dark:text-green-200' : 'bg-yellow-100 text-yellow-800 dark:bg-yellow-800/60 dark:text-yellow-200'}`}>{file.entregue ? 'Entregue' : 'Pendente'}</span>)}
                                                <FileActions file={file} folderType={selectedPasta.tipo} onRename={handleRenameFile} onDelete={handleDeleteFile} busy={fileOperationId === file.id} />
                                            </li>
                                        ))}</ul>
                                    )
                                }
                            </>
                            }
                        </div>
                    </div>
                </motion.div>
                )}
            </AnimatePresence>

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
                                    <p className="text-xs font-bold text-brass-600 dark:text-brass-400">Classificar documento</p>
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
                                        {uploadDocumentTypes.map(type => <option key={type.id} value={type.id}>{type.nome}</option>)}
                                    </select>
                                </div>
                                <p className="text-xs text-gray-500 dark:text-gray-400">
                                    {selectedTypeIsUnlimited
                                        ? 'Documentos do tipo "Outro" não substituem nenhum arquivo e aparecem no aplicativo com o nome do arquivo nesta pasta.'
                                        : 'O aplicativo usará esta classificação; o nome do arquivo não será usado para descobrir o tipo.'}
                                </p>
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
