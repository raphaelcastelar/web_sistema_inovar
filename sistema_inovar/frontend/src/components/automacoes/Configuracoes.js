import React, { useCallback, useEffect, useState } from 'react';
import { BeakerIcon, LinkIcon, MagnifyingGlassIcon } from '@heroicons/react/24/outline';
import axiosInstance from '../../api/axiosInstance';
import { cardClass, controlClass, labelClass, primaryButtonClass, secondaryButtonClass } from '../centralShared';
import { SeloVinculo } from './NovaAutomacao';
import {
    API, CabecalhoSecao, Carregando, Feedback, Modal, Observacao, Selo, Tabela, Tecnico, erroApi, formatarData,
    formatarDocumento, tdClass, useAutomacoes,
} from './shared';

/* Edição do vínculo empresa ↔ Domínio (reutilizada no cadastro da empresa). */
export const FormularioVinculo = ({ empresa, aberto, onFechar, onSalvo }) => {
    const [codigo, setCodigo] = useState('');
    const [status, setStatus] = useState('ativo');
    const [erro, setErro] = useState(null);
    const [salvando, setSalvando] = useState(false);

    useEffect(() => {
        setCodigo(empresa?.vinculo?.codigo_dominio || '');
        setStatus(empresa?.vinculo?.status || 'ativo');
        setErro(null);
    }, [empresa]);

    const salvar = async () => {
        setSalvando(true);
        try {
            const { data } = await axiosInstance.put(`${API}/empresas/${empresa.id}/vinculo/`, {
                codigo_dominio: codigo.trim(), cnpj: empresa.cnpj, status,
            });
            onSalvo?.(data);
            onFechar();
        } catch (e) {
            setErro({ texto: erroApi(e), campos: e?.response?.data?.campos || {} });
        } finally {
            setSalvando(false);
        }
    };

    return (
        <Modal aberto={aberto} onFechar={onFechar} sobretitulo="Vínculo com o Domínio" titulo={empresa?.razao_social || empresa?.nome || ''}
            subtitulo={formatarDocumento(empresa?.cnpj)}
            rodape={(
                <>
                    <button type="button" className={secondaryButtonClass} onClick={onFechar}>Cancelar</button>
                    <button type="button" className={primaryButtonClass} disabled={salvando} onClick={salvar}>Salvar vínculo</button>
                </>
            )}>
            <div className="space-y-4">
                <div>
                    <label className={labelClass} htmlFor="codigo-dominio">Código da empresa no Domínio</label>
                    <input id="codigo-dominio" value={codigo} inputMode="numeric" maxLength={10}
                        onChange={(e) => setCodigo(e.target.value.replace(/\D/g, ''))} className={controlClass} placeholder="Ex.: 10001" />
                    {erro?.campos?.codigo_dominio && <p className="mt-1 text-xs text-rose-600">{erro.campos.codigo_dominio}</p>}
                </div>
                <div>
                    <label className={labelClass} htmlFor="situacao-vinculo">Situação</label>
                    <select id="situacao-vinculo" value={status} onChange={(e) => setStatus(e.target.value)} className={controlClass}>
                        <option value="ativo">Ativo</option>
                        <option value="inativo">Inativo (bloqueia novos pedidos)</option>
                    </select>
                </div>
                <Observacao>
                    O CNPJ enviado é o do cadastro da empresa. Hoje a automação confere na tela do Domínio o <strong>código</strong> da empresa aberta.
                    A confirmação do vínculo é registrada quando uma leitura dessa empresa termina com sucesso.
                </Observacao>
                {erro && !Object.keys(erro.campos).length && <Observacao tom="vermelho">{erro.texto}</Observacao>}
                {erro?.campos?.cnpj && <Observacao tom="vermelho">{erro.campos.cnpj}</Observacao>}
            </div>
        </Modal>
    );
};

const Vinculos = () => {
    const [termo, setTermo] = useState('');
    const [empresas, setEmpresas] = useState(null);
    const [editando, setEditando] = useState(null);

    const carregar = useCallback(() => axiosInstance.get(`${API}/empresas/`, { params: { busca: termo, limite: 100 } })
        .then(({ data }) => setEmpresas(data.itens)).catch(() => setEmpresas([])), [termo]);

    useEffect(() => {
        const id = window.setTimeout(carregar, 250);
        return () => window.clearTimeout(id);
    }, [carregar]);

    return (
        <div className="space-y-3">
            <div className="flex items-end justify-between gap-3">
                <div>
                    <h3 className="text-sm font-semibold">Vínculos empresa ↔ Domínio</h3>
                    <p className="text-xs text-gray-500">Usa o cadastro de empresas do Inovar; aqui fica só o código no Domínio.</p>
                </div>
                <div className="relative w-full max-w-xs">
                    <MagnifyingGlassIcon className="pointer-events-none absolute left-3 top-2.5 h-5 w-5 text-gray-400" />
                    <input value={termo} onChange={(e) => setTermo(e.target.value)} className={`${controlClass} pl-10`} placeholder="Buscar empresa" />
                </div>
            </div>
            {!empresas && <Carregando />}
            {empresas && (
                <Tabela colunas={[{ titulo: 'Empresa' }, { titulo: 'CNPJ' }, { titulo: 'Código no Domínio' }, { titulo: 'Situação' }, { titulo: '' }]}>
                    {empresas.map((e) => (
                        <tr key={e.id}>
                            <td className={`${tdClass} font-medium`}>{e.razao_social || e.nome}</td>
                            <td className={`${tdClass} tabular-nums`}>{formatarDocumento(e.cnpj)}</td>
                            <td className={`${tdClass} tabular-nums`}>{e.vinculo?.codigo_dominio || '—'}</td>
                            <td className={tdClass}><SeloVinculo vinculo={e.vinculo} /></td>
                            <td className={`${tdClass} text-right`}>
                                <button type="button" className={secondaryButtonClass} onClick={() => setEditando(e)}>
                                    <LinkIcon className="h-4 w-4" /> {e.vinculo ? 'Editar' : 'Vincular'}
                                </button>
                            </td>
                        </tr>
                    ))}
                </Tabela>
            )}
            <FormularioVinculo empresa={editando} aberto={Boolean(editando)} onFechar={() => setEditando(null)} onSalvo={carregar} />
        </div>
    );
};

const Configuracoes = () => {
    const { administrador } = useAutomacoes();
    const [dados, setDados] = useState(null);
    const [catalogo, setCatalogo] = useState([]);
    const [erro, setErro] = useState('');
    const [feedback, setFeedback] = useState(null);

    const carregar = useCallback(() => {
        axiosInstance.get(`${API}/configuracao/`).then(({ data }) => setDados(data)).catch((e) => setErro(erroApi(e)));
        axiosInstance.get(`${API}/catalogo/`).then(({ data }) => setCatalogo(data.itens)).catch(() => {});
    }, []);
    useEffect(() => { carregar(); }, [carregar]);

    const alternar = async (tipo, liberar) => {
        const atuais = new Set(dados.tipos_experimentais_liberados);
        if (liberar) atuais.add(tipo); else atuais.delete(tipo);
        try {
            await axiosInstance.put(`${API}/configuracao/`, { tipos_experimentais_liberados: [...atuais] });
            setFeedback({ tipo: 'ok', texto: liberar ? 'Automação liberada para teste.' : 'Liberação removida.' });
            carregar();
        } catch (e) {
            setFeedback({ tipo: 'erro', texto: erroApi(e) });
        }
    };

    if (erro) return <Observacao tom="vermelho">{erro}</Observacao>;
    if (!dados) return <Carregando />;
    const integracao = dados.integracao;
    const naoValidadas = catalogo.filter((item) => item.status_contech !== 'PLANNED' && !item.validada_no_dominio);

    return (
        <div className="space-y-6">
            <CabecalhoSecao titulo="Configurações da integração" descricao="Situação da conexão com o serviço de automação, liberações e vínculos." />
            <Feedback feedback={feedback} onFechar={() => setFeedback(null)} />

            <div className={`${cardClass} grid grid-cols-1 gap-4 p-5 md:grid-cols-2 xl:grid-cols-4`}>
                <div><p className={labelClass}>Integração</p>{integracao.configurada ? <Selo texto="Liberada" tom="verde" /> : <Selo texto={integracao.habilitada ? 'Sem chave de acesso' : 'Desativada'} tom="ambar" />}</div>
                <div><p className={labelClass}>Serviço de automação</p><Selo texto={dados.servico?.disponivel ? 'Disponível' : 'Indisponível'} tom={dados.servico?.disponivel ? 'verde' : 'ambar'} /></div>
                <div>
                    <p className={labelClass}>Atualizações automáticas (webhook)</p>
                    {integracao.webhook_configurado ? <Selo texto="Configurado" tom="verde" /> : <Selo texto="Não configurado — usando consulta periódica" tom="cinza" />}
                    <p className="mt-1 text-xs text-gray-500">Endereço no Inovar: <code>{integracao.endereco_webhook}</code></p>
                </div>
                <div><p className={labelClass}>Último evento recebido</p><p className="text-sm">{formatarData(integracao.ultimo_evento_recebido, true)}</p></div>
                {dados.capacidades && !dados.capacidades.erro && (
                    <div className="md:col-span-2 xl:col-span-4">
                        <p className={labelClass}>Escopos da chave</p>
                        <p className="text-xs text-gray-600 dark:text-gray-300">{(dados.capacidades.escopos || []).join(', ') || '—'}</p>
                    </div>
                )}
                {dados.capacidades?.erro && <p className="text-xs text-gray-500 md:col-span-2">{dados.capacidades.erro}</p>}
                <div className="md:col-span-2 xl:col-span-4"><Tecnico dados={dados.servico?.disponivel ? null : dados.servico} /></div>
            </div>

            <div className={`${cardClass} space-y-3 p-5`}>
                <h3 className="flex items-center gap-2 text-sm font-semibold"><BeakerIcon className="h-4 w-4" /> Automações ainda não validadas no Domínio real</h3>
                <p className="text-xs text-gray-500">
                    Ficam como “Em desenvolvimento”. Um administrador pode liberá-las para teste: os funcionários verão o aviso de experimental.
                    Automações desligadas no serviço de automação continuam indisponíveis mesmo liberadas.
                </p>
                {!naoValidadas.length && <p className="text-sm text-gray-500">Nenhuma.</p>}
                <ul className="divide-y divide-gray-100 dark:divide-gray-800">
                    {naoValidadas.map((item) => {
                        const liberada = dados.tipos_experimentais_liberados.includes(item.tipo);
                        return (
                            <li key={item.tipo} className="flex flex-wrap items-center justify-between gap-3 py-3">
                                <span>
                                    <span className="block text-sm font-medium">{item.titulo}</span>
                                    <span className="text-xs text-gray-500">{item.acesso === 'escrita' ? 'Alteração' : 'Leitura'} · {item.habilitada ? 'ligada no serviço' : 'desligada no serviço'}</span>
                                </span>
                                {administrador ? (
                                    <button type="button" className={liberada ? secondaryButtonClass : primaryButtonClass} onClick={() => alternar(item.tipo, !liberada)}>
                                        {liberada ? 'Remover liberação' : 'Liberar para teste'}
                                    </button>
                                ) : <Selo texto={liberada ? 'Liberada para teste' : 'Não liberada'} tom={liberada ? 'ambar' : 'cinza'} />}
                            </li>
                        );
                    })}
                </ul>
            </div>

            <Vinculos />
        </div>
    );
};

export default Configuracoes;
