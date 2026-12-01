import React, { useCallback, useEffect, useState } from 'react';
import {
    ArrowPathIcon, CheckBadgeIcon, ClockIcon, CloudArrowUpIcon, ExclamationTriangleIcon, KeyIcon, PlusIcon,
    QueueListIcon, ScaleIcon,
} from '@heroicons/react/24/outline';
import axiosInstance from '../../api/axiosInstance';
import {
    chipClass, chipOff, chipOn, controlClass, labelClass, primaryButtonClass, rowActionClass, secondaryButtonClass,
} from '../centralShared';
import {
    API, CabecalhoSecao, Feedback, Indicador, Modal, Observacao, Selo, Tabela, Vazio, checkboxClass, erroApi,
    formatarData, formatarDocumento, moeda, tdClass,
} from './shared';

const SITUACAO_ENVIO = { pendente: 'Na fila', enviado: 'Aguardando confirmação', armazenado: 'Armazenado', erro: 'Erro' };
const SITUACAO_CHAVE = { pendente: ['pendente', 'Não validada'], ativa: ['ativo', 'Validada'], erro: ['erro', 'Com erro'] };
const linhaCarregando = (colunas) => (
    <tr><td colSpan={colunas} className="px-4 py-10 text-center text-sm text-gray-500"><ArrowPathIcon className="mr-2 inline h-5 w-5 animate-spin" />Carregando...</td></tr>
);

/* ------------------------------------------------------------------ *
 * Cadastro da chave e regras de envio de uma empresa
 * ------------------------------------------------------------------ */
const ConfigurarEmpresa = ({ integracao, painel, onFechar, onSalvo }) => {
    const novo = !integracao;
    const [empresas, setEmpresas] = useState([]);
    const [form, setForm] = useState({
        empresa: integracao?.empresa || '',
        chave: '',
        ativo: integracao ? integracao.ativo : true,
        envio_automatico: integracao ? integracao.envio_automatico : false,
        classificacoes: integracao ? integracao.classificacoes : painel.classificacoes_padrao,
        data_inicial: integracao?.data_inicial || '',
    });
    const [salvando, setSalvando] = useState(false);
    const [erro, setErro] = useState('');

    useEffect(() => {
        if (!novo) return;
        const configuradas = new Set(painel.empresas.map((e) => e.empresa));
        axiosInstance.get(`${API}/empresas/`)
            .then(({ data }) => setEmpresas(data.filter((e) => !configuradas.has(e.id))))
            .catch((e) => setErro(erroApi(e)));
    }, [novo, painel.empresas]);

    const alternarTipo = (valor, marcado) => setForm((f) => ({
        ...f, classificacoes: marcado ? [...f.classificacoes, valor] : f.classificacoes.filter((v) => v !== valor),
    }));

    const salvar = async () => {
        setSalvando(true); setErro('');
        const corpo = { ...form };
        delete corpo.empresa;
        if (!corpo.chave) delete corpo.chave;
        try {
            const { data } = await axiosInstance.put(`${API}/dominio/empresas/${form.empresa}/`, corpo);
            onSalvo(data.validacao
                ? { tipo: data.validacao.ok ? 'ok' : 'erro', texto: data.validacao.mensagem }
                : { tipo: 'ok', texto: 'Configuração salva. A chave será validada no primeiro envio.' });
        } catch (e) { setErro(erroApi(e)); }
        setSalvando(false);
    };

    const podeSalvar = form.empresa && (!novo || form.chave.trim().length >= 8) && form.classificacoes.length > 0;

    return (
        <Modal aberto onFechar={onFechar} largura="max-w-3xl" sobretitulo="Integração com a Domínio"
            titulo={novo ? 'Cadastrar chave de API' : integracao.empresa_nome}
            subtitulo="A chave é gerada pelo escritório no Onvio: menu API › Chave › Nova habilitação, para o CNPJ da empresa, marcando “Notas fiscais e Baixas de parcelas – Envio e consulta”."
            rodape={<><button type="button" className={secondaryButtonClass} onClick={onFechar}>Cancelar</button>
                <button type="button" className={primaryButtonClass} onClick={salvar} disabled={!podeSalvar || salvando}>
                    {salvando && <ArrowPathIcon className="h-4 w-4 animate-spin" />} Salvar</button></>}>
            <div className="space-y-4">
                {erro && <Observacao tom="vermelho">{erro}</Observacao>}
                {novo && (
                    <label className="block"><span className={labelClass}>Empresa</span>
                        <select className={controlClass} value={form.empresa} onChange={(e) => setForm({ ...form, empresa: e.target.value })}>
                            <option value="">Selecione</option>
                            {empresas.map((e) => <option key={e.id} value={e.id}>{e.nome} · {formatarDocumento(e.cnpj)}</option>)}
                        </select></label>
                )}
                <label className="block"><span className={labelClass}>{novo ? 'Chave de API do Onvio' : `Trocar chave (atual termina em ${integracao.chave_final})`}</span>
                    <input type="password" autoComplete="off" className={controlClass} value={form.chave}
                        placeholder={novo ? 'Cole a chave gerada no Onvio' : 'Deixe em branco para manter a chave atual'}
                        onChange={(e) => setForm({ ...form, chave: e.target.value })} /></label>
                <div>
                    <span className={labelClass}>Documentos enviados</span>
                    <div className="grid gap-2 sm:grid-cols-2">
                        {painel.tipos_envio.map(({ valor, texto }) => (
                            <label key={valor} className="flex cursor-pointer items-center gap-2 rounded-md border border-gray-200 px-3 py-2 text-sm dark:border-gray-700">
                                <input type="checkbox" className={checkboxClass} checked={form.classificacoes.includes(valor)}
                                    onChange={(e) => alternarTipo(valor, e.target.checked)} /> {texto}
                            </label>
                        ))}
                    </div>
                </div>
                <div className="grid gap-3 sm:grid-cols-2">
                    <label className="block"><span className={labelClass}>Enviar notas emitidas a partir de</span>
                        <input type="date" className={controlClass} value={form.data_inicial || ''} onChange={(e) => setForm({ ...form, data_inicial: e.target.value })} /></label>
                    <div className="flex flex-col justify-end gap-2 text-sm">
                        <label className="flex items-center gap-2"><input type="checkbox" className={checkboxClass} checked={form.ativo} onChange={(e) => setForm({ ...form, ativo: e.target.checked })} /> Integração ativa</label>
                        <label className="flex items-center gap-2"><input type="checkbox" className={checkboxClass} checked={form.envio_automatico} onChange={(e) => setForm({ ...form, envio_automatico: e.target.checked })} /> Enviar automaticamente as notas novas</label>
                    </div>
                </div>
                <Observacao>
                    Use a data inicial para não reenviar períodos já lançados na Domínio. Se a empresa já usa os buscadores de XML da própria Domínio,
                    mantenha uma única origem para evitar notas duplicadas. Só vão XMLs completos de produção; resumos esperam o XML completo.
                </Observacao>
            </div>
        </Modal>
    );
};

/* ------------------------------------------------------------------ *
 * Empresas com chave cadastrada
 * ------------------------------------------------------------------ */
const Empresas = ({ painel, pode, onAtualizar, setFeedback }) => {
    const [editando, setEditando] = useState(null);
    const [validando, setValidando] = useState(null);
    const podeConfigurar = pode('configurar_integracoes');

    const validar = async (i) => {
        setValidando(i.empresa);
        try {
            const { data } = await axiosInstance.post(`${API}/dominio/empresas/${i.empresa}/validar/`);
            setFeedback({ tipo: 'ok', texto: data.mensagem });
        } catch (e) { setFeedback({ tipo: 'erro', texto: erroApi(e) }); }
        setValidando(null);
        onAtualizar();
    };

    return (
        <section className="space-y-3">
            {podeConfigurar && (
                <div className="flex justify-end">
                    <button type="button" className={primaryButtonClass} onClick={() => setEditando('novo')}><PlusIcon className="h-4 w-4" /> Cadastrar chave</button>
                </div>
            )}
            <Tabela
                colunas={[{ titulo: 'Empresa' }, { titulo: 'Chave' }, { titulo: 'Envio' }, { titulo: 'Na Domínio', className: 'hidden md:table-cell' }, { titulo: '', className: 'text-right' }]}
                vazio={painel.empresas.length === 0 && <Vazio icone={KeyIcon} titulo="Nenhuma empresa integrada" texto="Cadastre a chave de API gerada no Onvio para cada empresa que deve receber os XMLs na Domínio." />}
            >
                {painel.empresas.map((i) => {
                    const [tom, texto] = SITUACAO_CHAVE[i.situacao] || ['cinza', i.situacao];
                    return (
                        <tr key={i.id} className="hover:bg-gray-50 dark:hover:bg-gray-800/40">
                            <td className={tdClass}>
                                <p className="font-medium text-gray-900 dark:text-gray-100">{i.empresa_nome}</p>
                                <p className="text-xs text-gray-500">{formatarDocumento(i.empresa_cnpj)}</p>
                            </td>
                            <td className={tdClass}>
                                <div className="flex flex-wrap items-center gap-1.5">
                                    <span className="font-mono text-xs text-gray-500">••••{i.chave_final}</span>
                                    <Selo valor={tom} texto={texto} />
                                </div>
                                {i.ultimo_erro && <p className="mt-1 max-w-xs text-xs text-rose-600 dark:text-rose-400">{i.ultimo_erro}</p>}
                            </td>
                            <td className={tdClass}>
                                <div className="flex flex-wrap gap-1">
                                    {!i.ativo ? <Selo tom="cinza" texto="Desativada" />
                                        : <Selo tom={i.envio_automatico ? 'verde' : 'azul'} texto={i.envio_automatico ? 'Automático' : 'Manual'} />}
                                    {i.data_inicial && <Selo tom="cinza" texto={`desde ${formatarData(i.data_inicial)}`} />}
                                </div>
                            </td>
                            <td className={`${tdClass} hidden text-xs tabular-nums md:table-cell`}>
                                <span className="text-emerald-700 dark:text-emerald-400">{i.totais.armazenado || 0} armazenada(s)</span>
                                {(i.totais.pendente || i.totais.enviado) ? <span className="ml-2 text-gray-500">{(i.totais.pendente || 0) + (i.totais.enviado || 0)} em andamento</span> : null}
                                {i.totais.erro ? <span className="ml-2 text-rose-600">{i.totais.erro} com erro</span> : null}
                            </td>
                            <td className={tdClass}>
                                {podeConfigurar && (
                                    <div className="flex justify-end gap-2">
                                        <button type="button" className={rowActionClass} onClick={() => validar(i)} disabled={!painel.credenciais_configuradas || validando === i.empresa}
                                            title={painel.credenciais_configuradas ? 'Testar a chave na Domínio' : 'Disponível após configurar as credenciais de parceiro'}>
                                            {validando === i.empresa ? <ArrowPathIcon className="h-4 w-4 animate-spin" /> : <CheckBadgeIcon className="h-4 w-4" />} Validar
                                        </button>
                                        <button type="button" className={rowActionClass} onClick={() => setEditando(i)}>Editar</button>
                                    </div>
                                )}
                            </td>
                        </tr>
                    );
                })}
            </Tabela>
            {editando && (
                <ConfigurarEmpresa integracao={editando === 'novo' ? null : editando} painel={painel} onFechar={() => setEditando(null)}
                    onSalvo={(fb) => { setEditando(null); setFeedback(fb); onAtualizar(); }} />
            )}
        </section>
    );
};

/* ------------------------------------------------------------------ *
 * Fila e histórico de envios
 * ------------------------------------------------------------------ */
const Envios = ({ pode, setFeedback, onAtualizar }) => {
    const [situacao, setSituacao] = useState('pendente,enviado,erro');
    const [busca, setBusca] = useState('');
    const [pagina, setPagina] = useState(1);
    const [dados, setDados] = useState(null);

    const carregar = useCallback(() => {
        const params = { page: pagina };
        if (situacao) params.situacao = situacao;
        if (busca.trim()) params.busca = busca.trim();
        axiosInstance.get(`${API}/dominio/envios/`, { params }).then(({ data }) => setDados(data))
            .catch((e) => { setDados({ results: [], count: 0 }); setFeedback({ tipo: 'erro', texto: erroApi(e) }); });
    }, [situacao, busca, pagina, setFeedback]);
    useEffect(() => { carregar(); }, [carregar]);

    const reenviar = async (envio) => {
        try {
            await axiosInstance.post(`${API}/dominio/envios/${envio.id}/reenviar/`);
            setFeedback({ tipo: 'ok', texto: `${envio.documento_tipo} ${envio.documento_numero} voltou para a fila.` });
            carregar(); onAtualizar();
        } catch (e) { setFeedback({ tipo: 'erro', texto: erroApi(e) }); }
    };

    return (
        <section className="space-y-3">
            <div className="flex flex-wrap items-center gap-2">
                {[['pendente,enviado,erro', 'Em andamento e erros'], ['pendente', 'Na fila'], ['enviado', 'Aguardando confirmação'], ['erro', 'Com erro'], ['armazenado', 'Armazenados'], ['', 'Todos']].map(([v, t]) => (
                    <button key={t} type="button" className={`${chipClass} ${situacao === v ? chipOn : chipOff}`} onClick={() => { setSituacao(v); setPagina(1); }}>{t}</button>
                ))}
                <input className={`${controlClass} ml-auto w-64`} placeholder="Número, chave ou emitente" value={busca}
                    onChange={(e) => { setBusca(e.target.value); setPagina(1); }} aria-label="Buscar envio" />
            </div>
            <Tabela
                colunas={[{ titulo: 'Documento' }, { titulo: 'Empresa', className: 'hidden lg:table-cell' }, { titulo: 'Situação' }, { titulo: 'Atualizado', className: 'hidden md:table-cell' }, { titulo: '', className: 'text-right' }]}
                vazio={dados && dados.results.length === 0 && <Vazio icone={QueueListIcon} titulo="Nenhum envio" texto="Selecione documentos na aba Documentos fiscais e use “Enviar à Domínio”, ou ligue o envio automático da empresa." />}
                rodape={dados && dados.count > 50 && (
                    <div className="flex items-center gap-2">
                        <button type="button" className={rowActionClass} disabled={pagina === 1} onClick={() => setPagina(pagina - 1)}>Anterior</button>
                        <span>Página {pagina} de {Math.ceil(dados.count / 50)}</span>
                        <button type="button" className={rowActionClass} disabled={pagina >= Math.ceil(dados.count / 50)} onClick={() => setPagina(pagina + 1)}>Próxima</button>
                    </div>
                )}
            >
                {!dados ? linhaCarregando(5) : dados.results.map((e) => (
                    <tr key={e.id} className="hover:bg-gray-50 dark:hover:bg-gray-800/40">
                        <td className={tdClass}>
                            <p className="font-medium text-gray-900 dark:text-gray-100">{e.documento_tipo} {e.documento_numero} · {moeda(e.documento_valor)}</p>
                            <p className="text-xs text-gray-500">{e.documento_emitente} · emitida em {formatarData(e.documento_emissao)}</p>
                        </td>
                        <td className={`${tdClass} hidden text-xs lg:table-cell`}>{e.empresa_nome}</td>
                        <td className={tdClass}>
                            <Selo valor={e.situacao} texto={SITUACAO_ENVIO[e.situacao]} />
                            {e.origem === 'automatico' && <span className="ml-1 text-[11px] text-gray-500">automático</span>}
                            {e.mensagem && <p className={`mt-1 max-w-md text-xs ${e.situacao === 'erro' ? 'text-rose-600 dark:text-rose-400' : 'text-gray-500'}`}>{e.mensagem}</p>}
                            {e.situacao === 'pendente' && e.tentativas > 0 && e.proxima_tentativa && <p className="mt-1 text-xs text-gray-500">Nova tentativa em {formatarData(e.proxima_tentativa, true)} ({e.tentativas}ª falha)</p>}
                        </td>
                        <td className={`${tdClass} hidden whitespace-nowrap text-xs md:table-cell`}>{formatarData(e.confirmado_em || e.enviado_em || e.atualizado_em, true)}</td>
                        <td className={tdClass}>
                            {pode('solicitar_sincronizacao') && ['erro', 'armazenado'].includes(e.situacao) && (
                                <div className="flex justify-end"><button type="button" className={rowActionClass} onClick={() => reenviar(e)}><ArrowPathIcon className="h-4 w-4" /> Reenviar</button></div>
                            )}
                        </td>
                    </tr>
                ))}
            </Tabela>
        </section>
    );
};

/* ------------------------------------------------------------------ *
 * Conciliação por competência: capturado no Monitor x armazenado na Domínio
 * ------------------------------------------------------------------ */
const Conciliacao = ({ setFeedback }) => {
    const [competencia, setCompetencia] = useState(() => new Date().toISOString().slice(0, 7));
    const [linhas, setLinhas] = useState(null);

    useEffect(() => {
        setLinhas(null);
        axiosInstance.get(`${API}/dominio/conciliacao/`, { params: competencia ? { competencia } : {} })
            .then(({ data }) => setLinhas(data.linhas))
            .catch((e) => { setLinhas([]); setFeedback({ tipo: 'erro', texto: erroApi(e) }); });
    }, [competencia, setFeedback]);

    return (
        <section className="space-y-3">
            <div className="flex flex-wrap items-end gap-3">
                <label className="block"><span className={labelClass}>Competência (emissão)</span>
                    <input type="month" className={`${controlClass} w-48`} value={competencia} onChange={(e) => setCompetencia(e.target.value)} /></label>
                <Observacao>Considera os tipos de documento marcados para envio em cada empresa e a data inicial configurada.</Observacao>
            </div>
            <Tabela
                colunas={[{ titulo: 'Empresa' }, { titulo: 'Capturados', className: 'text-right' }, { titulo: 'Armazenados', className: 'text-right' }, { titulo: 'Em andamento', className: 'text-right' }, { titulo: 'Erros', className: 'text-right' }, { titulo: 'Não enviados', className: 'text-right' }, { titulo: 'Sem XML', className: 'hidden text-right md:table-cell' }]}
                vazio={linhas && linhas.length === 0 && <Vazio icone={ScaleIcon} titulo="Nada para conciliar" texto="Cadastre a chave da Domínio das empresas para acompanhar a conciliação." />}
            >
                {!linhas ? linhaCarregando(7) : linhas.map((l) => {
                    const completo = l.capturados > 0 && l.armazenados === l.capturados - l.sem_xml && !l.erros;
                    return (
                        <tr key={l.empresa} className="hover:bg-gray-50 dark:hover:bg-gray-800/40">
                            <td className={tdClass}>
                                <p className="font-medium text-gray-900 dark:text-gray-100">{l.empresa_nome}</p>
                                {completo && <Selo tom="verde" texto="Tudo na Domínio" />}
                                {l.cancelados_armazenados > 0 && <p className="mt-1 text-xs text-amber-700 dark:text-amber-300">{l.cancelados_armazenados} nota(s) cancelada(s) depois de armazenada(s): conferir na Domínio.</p>}
                            </td>
                            <td className={`${tdClass} text-right tabular-nums`}>{l.capturados}</td>
                            <td className={`${tdClass} text-right tabular-nums text-emerald-700 dark:text-emerald-400`}>{l.armazenados}</td>
                            <td className={`${tdClass} text-right tabular-nums`}>{l.na_fila + l.enviados}</td>
                            <td className={`${tdClass} text-right tabular-nums ${l.erros ? 'font-semibold text-rose-600' : ''}`}>{l.erros}</td>
                            <td className={`${tdClass} text-right tabular-nums ${l.nao_enviados ? 'font-semibold text-amber-700 dark:text-amber-300' : ''}`}>{l.nao_enviados}</td>
                            <td className={`${tdClass} hidden text-right tabular-nums md:table-cell`}>{l.sem_xml}</td>
                        </tr>
                    );
                })}
            </Tabela>
        </section>
    );
};

const Dominio = ({ pode }) => {
    const [painel, setPainel] = useState(null);
    const [visao, setVisao] = useState('empresas');
    const [feedback, setFeedback] = useState(null);

    const carregar = useCallback(() => {
        axiosInstance.get(`${API}/dominio/`).then(({ data }) => setPainel(data))
            .catch((e) => setFeedback({ tipo: 'erro', texto: erroApi(e) }));
    }, []);
    useEffect(() => { carregar(); }, [carregar]);

    const t = painel?.totais || {};
    return (
        <div className="space-y-4">
            <CabecalhoSecao titulo="Integração com a Domínio" descricao="Envio dos XMLs capturados direto para a Escrita Fiscal da Domínio, com confirmação de armazenamento por nota.">
                <div className="flex gap-2">
                    {[['empresas', 'Empresas', KeyIcon], ['envios', 'Envios', QueueListIcon], ['conciliacao', 'Conciliação', ScaleIcon]].map(([v, titulo, Icone]) => (
                        <button key={v} type="button" className={`${chipClass} ${visao === v ? chipOn : chipOff}`} onClick={() => setVisao(v)}><Icone className="h-4 w-4" /> {titulo}</button>
                    ))}
                </div>
            </CabecalhoSecao>
            {painel && !painel.credenciais_configuradas && (
                <Observacao tom="ambar">
                    Aguardando as credenciais de parceiro da Domínio. Já é possível cadastrar as chaves das empresas e montar a fila;
                    os envios começam assim que o Client ID e o Client Secret forem configurados no servidor.
                </Observacao>
            )}
            <Feedback feedback={feedback} onFechar={() => setFeedback(null)} />
            {painel && (
                <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
                    <Indicador titulo="Na fila" valor={t.pendente || 0} icone={CloudArrowUpIcon} />
                    <Indicador titulo="Aguardando confirmação" valor={t.enviado || 0} icone={ClockIcon} />
                    <Indicador titulo="Armazenados" valor={t.armazenado || 0} icone={CheckBadgeIcon} />
                    <Indicador titulo="Com erro" valor={t.erro || 0} icone={ExclamationTriangleIcon} alerta={!!t.erro} />
                </div>
            )}
            {!painel ? <p className="py-10 text-center text-sm text-gray-500"><ArrowPathIcon className="mr-2 inline h-5 w-5 animate-spin" />Carregando...</p> : <>
                {visao === 'empresas' && <Empresas painel={painel} pode={pode} onAtualizar={carregar} setFeedback={setFeedback} />}
                {visao === 'envios' && <Envios pode={pode} setFeedback={setFeedback} onAtualizar={carregar} />}
                {visao === 'conciliacao' && <Conciliacao setFeedback={setFeedback} />}
            </>}
        </div>
    );
};

export default Dominio;
