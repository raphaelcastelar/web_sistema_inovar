import React, { createContext, useContext, useEffect, useRef, useState } from 'react';
import { ArrowPathIcon, PhotoIcon } from '@heroicons/react/24/outline';
import axiosInstance from '../../api/axiosInstance';
import { Selo } from '../monitorFiscal/shared';

export {
    CabecalhoSecao, Carregando, Feedback, Indicador, Modal, Observacao, Selo, Tabela, Vazio, checkboxClass,
    formatarData, formatarDocumento, tdClass,
} from '../monitorFiscal/shared';

export const API = '/api/automacoes';

/* Contexto do módulo: permissões do funcionário e situação da integração. */
export const AutomacoesContexto = createContext({ permissoes: [], pode: () => false, integracao: {} });
export const useAutomacoes = () => useContext(AutomacoesContexto);

export const erroApi = (error, fallback = 'Não foi possível concluir a operação.') => {
    const dados = error?.response?.data;
    if (!error?.response) return 'Sem resposta do Inovar. Verifique a conexão.';
    if (!dados) return fallback;
    if (typeof dados.erro === 'string') return dados.erro;
    if (typeof dados.detail === 'string') return dados.detail;
    return fallback;
};

/* Detalhes técnicos só chegam do backend para administradores. */
export const Tecnico = ({ dados }) => {
    if (!dados || !Object.keys(dados).length) return null;
    return (
        <details className="mt-2 text-[11px] text-gray-500 dark:text-gray-400">
            <summary className="cursor-pointer select-none">Detalhes técnicos (administrador)</summary>
            <pre className="mt-1 overflow-x-auto whitespace-pre-wrap rounded bg-gray-50 p-2 dark:bg-gray-800">{JSON.stringify(dados, null, 2)}</pre>
        </details>
    );
};

export const SeloStatus = ({ item }) => <Selo texto={item.status_rotulo} tom={item.status_tom} />;

export const formatarDuracao = (segundos) => {
    if (segundos === null || segundos === undefined) return '—';
    if (segundos < 60) return `${segundos} s`;
    const minutos = Math.floor(segundos / 60);
    if (minutos < 60) return `${minutos} min ${segundos % 60 ? `${segundos % 60} s` : ''}`.trim();
    const horas = Math.floor(minutos / 60);
    return `${horas} h ${minutos % 60} min`;
};

export const ROTULOS_ACESSO = { leitura: 'Leitura', escrita: 'Alteração' };

/* Polling do backend do Inovar a cada 7 s, só enquanto `ativo` for verdadeiro. */
export const usePolling = (funcao, ativo, intervalo = 7000) => {
    const ref = useRef(funcao);
    useEffect(() => { ref.current = funcao; }, [funcao]);
    useEffect(() => {
        if (!ativo) return undefined;
        const id = window.setInterval(() => {
            if (document.visibilityState === 'visible') ref.current();
        }, intervalo);
        return () => window.clearInterval(id);
    }, [ativo, intervalo]);
};

/* Evidência (captura de tela) carregada pelo proxy do Inovar, com o token do usuário. */
export const Evidencia = ({ solicitacaoId, evidenciaId, rotulo }) => {
    const [url, setUrl] = useState('');
    const [erro, setErro] = useState('');
    useEffect(() => {
        let objeto = '';
        let ativo = true;
        axiosInstance.get(`${API}/solicitacoes/${solicitacaoId}/evidencias/${evidenciaId}/`, { responseType: 'blob' })
            .then(({ data }) => {
                if (!ativo) return;
                objeto = URL.createObjectURL(data);
                setUrl(objeto);
            })
            .catch(() => ativo && setErro('Captura indisponível ou expirada.'));
        return () => { ativo = false; if (objeto) URL.revokeObjectURL(objeto); };
    }, [solicitacaoId, evidenciaId]);

    if (erro) {
        return (
            <div className="flex h-32 items-center justify-center gap-2 rounded-md border border-dashed border-gray-300 text-xs text-gray-500 dark:border-gray-700">
                <PhotoIcon className="h-5 w-5" /> {erro}
            </div>
        );
    }
    if (!url) {
        return (
            <div className="flex h-32 items-center justify-center gap-2 rounded-md border border-dashed border-gray-300 text-xs text-gray-500 dark:border-gray-700">
                <ArrowPathIcon className="h-4 w-4 animate-spin" /> Carregando captura...
            </div>
        );
    }
    return (
        <a href={url} target="_blank" rel="noreferrer" className="block">
            <img src={url} alt={rotulo || 'Captura de tela do Domínio'} className="max-h-96 w-full rounded-md border border-gray-200 object-contain dark:border-gray-700" />
        </a>
    );
};
