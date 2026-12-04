import React, { useCallback, useEffect, useState } from 'react';
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom';
import {
    ArrowLeftIcon, ArrowPathIcon, ExclamationTriangleIcon, PauseIcon, PlayIcon, StopIcon,
} from '@heroicons/react/24/outline';
import axiosInstance from '../../api/axiosInstance';
import { cardClass, controlClass, labelClass, primaryButtonClass, secondaryButtonClass } from '../centralShared';
import PainelAprovacao from './PainelAprovacao';
import {
    API, CabecalhoSecao, Carregando, Evidencia, Feedback, Modal, Observacao, ROTULOS_ACESSO, Selo, SeloStatus,
    Tecnico, erroApi, formatarData, formatarDuracao, useAutomacoes, usePolling,
} from './shared';
import { rotuloCampo } from './FormularioSchema';

const Item = ({ titulo, children }) => (
    <div>
        <dt className="text-xs text-gray-500 dark:text-gray-400">{titulo}</dt>
        <dd className="mt-0.5 text-sm font-medium text-gray-900 dark:text-gray-100">{children || '—'}</dd>
    </div>
);

const Valor = ({ valor }) => {
    if (Array.isArray(valor)) return valor.join(', ');
    if (valor && typeof valor === 'object') return Object.entries(valor).map(([k, v]) => `${k}: ${v}`).join('; ');
    return valor === null || valor === undefined || valor === '' ? '—' : String(valor);
};

/* Resultado legível para as automações conhecidas; o restante aparece como dados. */
const Resultado = ({ item }) => {
    const r = item.resultado;
    if (!r || typeof r !== 'object') return null;
    const leituras = r.readings && typeof r.readings === 'object' ? Object.entries(r.readings) : [];
    return (
        <div className={`${cardClass} space-y-3 p-5`}>
            <h3 className="text-sm font-semibold">Resultado</h3>
            {leituras.length > 0 && (
                <ul className="divide-y divide-gray-100 text-sm dark:divide-gray-800">
                    {leituras.map(([chave, leitura]) => (
                        <li key={chave} className="flex flex-wrap items-center justify-between gap-2 py-2">
                            <span>{leitura?.label || chave}</span>
                            <span className="tabular-nums font-semibold">{leitura?.value ?? leitura?.raw ?? '—'}</span>
                        </li>
                    ))}
                </ul>
            )}
            {Array.isArray(r.divergences) && (
                r.divergences.length ? (
                    <div>
                        <p className="text-xs font-semibold text-amber-700 dark:text-amber-300">Divergências em relação ao esperado</p>
                        <ul className="mt-1 list-disc pl-5 text-sm">
                            {r.divergences.map((d) => <li key={d.parameter}>{d.parameter}: esperado {d.expected}, encontrado {d.found}</li>)}
                        </ul>
                    </div>
                ) : <p className="text-sm text-emerald-700 dark:text-emerald-300">Sem divergências.</p>
            )}
            {r.changed !== undefined && r.from !== undefined && (
                <p className="text-sm">{r.parameter}: {r.from} → {r.to}</p>
            )}
            {r.probe && (
                <dl className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <Item titulo="Domínio visível">{r.probe.dominio_visible ? 'Sim' : 'Não'}</Item>
                    <Item titulo="Empresa ativa">{[r.probe.active_company_code, r.probe.active_company_name].filter(Boolean).join(' · ')}</Item>
                    <Item titulo="Período exibido">{r.probe.period_displayed}</Item>
                    <Item titulo="Módulo">{r.probe.module_name}</Item>
                </dl>
            )}
            {r.validatedOnDominio === false && (
                <p className="text-xs text-gray-500">Automação ainda não validada no Domínio real: confira o resultado no Domínio.</p>
            )}
        </div>
    );
};

const Detalhe = () => {
    const { solicitacaoId } = useParams();
    const location = useLocation();
    const navigate = useNavigate();
    const { pode } = useAutomacoes();
    const [item, setItem] = useState(null);
    const [erro, setErro] = useState('');
    const [feedback, setFeedback] = useState(location.state?.aviso ? { tipo: 'ok', texto: location.state.aviso } : null);
    const [acao, setAcao] = useState(null);
    const [motivo, setMotivo] = useState('');
    const [ocupado, setOcupado] = useState(false);

    const carregar = useCallback(() => axiosInstance.get(`${API}/solicitacoes/${solicitacaoId}/`)
        .then(({ data }) => { setItem(data); setErro(''); })
        .catch((e) => setErro(erroApi(e, 'Automação não encontrada.'))), [solicitacaoId]);

    useEffect(() => { carregar(); }, [carregar]);
    usePolling(carregar, Boolean(item?.ativa));

    const executar = async (nome) => {
        setOcupado(true);
        try {
            if (nome === 'repetir') {
                const { data } = await axiosInstance.post(`${API}/solicitacoes/${solicitacaoId}/repetir/`);
                navigate(`/automacoes/tarefas/${data.id}`);
                return;
            }
            const { data } = await axiosInstance.post(`${API}/solicitacoes/${solicitacaoId}/${nome}/`, { motivo });
            setItem((atual) => ({ ...atual, ...data }));
            setFeedback({ tipo: 'ok', texto: { cancelar: 'Cancelamento solicitado.', pausar: 'Pausa solicitada.', retomar: 'Execução retomada.' }[nome] });
            carregar();
        } catch (e) {
            setFeedback({ tipo: 'erro', texto: erroApi(e), tecnico: e?.response?.data?.tecnico });
        } finally {
            setOcupado(false);
            setAcao(null);
            setMotivo('');
        }
    };

    if (erro) return <Observacao tom="vermelho">{erro}</Observacao>;
    if (!item) return <Carregando texto="Carregando automação..." />;
    const acoes = item.acoes || {};

    return (
        <div className="space-y-5">
            <CabecalhoSecao titulo={item.titulo}
                descricao={`${item.empresa ? `${item.empresa.nome} · Domínio ${item.codigo_dominio}` : 'Sem empresa'} · ${ROTULOS_ACESSO[item.acesso]}`}>
                <Link to="/automacoes/historico" className={secondaryButtonClass}><ArrowLeftIcon className="h-4 w-4" /> Histórico</Link>
                <button type="button" className={secondaryButtonClass} onClick={carregar}><ArrowPathIcon className="h-4 w-4" /> Atualizar</button>
                {acoes.pausar && <button type="button" className={secondaryButtonClass} disabled={ocupado} onClick={() => executar('pausar')}><PauseIcon className="h-4 w-4" /> Pausar</button>}
                {acoes.retomar && <button type="button" className={secondaryButtonClass} disabled={ocupado} onClick={() => executar('retomar')}><PlayIcon className="h-4 w-4" /> Retomar</button>}
                {acoes.cancelar && <button type="button" className={secondaryButtonClass} disabled={ocupado} onClick={() => setAcao('cancelar')}><StopIcon className="h-4 w-4" /> Cancelar</button>}
                {acoes.repetir && <button type="button" className={primaryButtonClass} disabled={ocupado} onClick={() => executar('repetir')}><ArrowPathIcon className="h-4 w-4" /> Tentar novamente</button>}
            </CabecalhoSecao>

            <Feedback feedback={feedback} onFechar={() => setFeedback(null)} />
            {feedback?.tecnico && <Tecnico dados={feedback.tecnico} />}
            {item.aviso && <Observacao tom="ambar">{item.aviso}</Observacao>}
            {item.requer_conferencia && (
                <Observacao tom="ambar">
                    <strong>Requer conferência manual no Domínio.</strong> Não foi possível confirmar se a gravação aconteceu.
                    Confira no Domínio antes de solicitar de novo.
                </Observacao>
            )}
            {item.aguardando_conexao && (
                <Observacao>Aguardando conexão com o Domínio. O pedido segue automaticamente quando a conexão for restabelecida.</Observacao>
            )}
            {item.experimental && <Observacao tom="ambar">Automação experimental: ainda não validada no Domínio real.</Observacao>}

            <div className={`${cardClass} p-5`}>
                <dl className="grid grid-cols-2 gap-4 md:grid-cols-4">
                    <Item titulo="Situação"><SeloStatus item={item} /></Item>
                    <Item titulo="Solicitante">{item.solicitante?.nome}</Item>
                    <Item titulo="Solicitada em">{formatarData(item.solicitada_em, true)}</Item>
                    <Item titulo="Início">{formatarData(item.iniciada_em, true)}</Item>
                    <Item titulo={item.ativa ? 'Tempo decorrido' : 'Duração'}>{formatarDuracao(item.duracao_segundos)}</Item>
                    <Item titulo="Conclusão">{formatarData(item.concluida_em, true)}</Item>
                    <Item titulo="Gravação no Domínio">{item.write_state_rotulo || (item.acesso === 'leitura' ? 'Somente leitura' : '—')}</Item>
                    {item.progresso !== null && item.progresso !== undefined && item.ativa && (
                        <Item titulo="Progresso">
                            <span className="flex items-center gap-2">
                                <span className="h-2 w-24 overflow-hidden rounded-full bg-gray-200 dark:bg-gray-700">
                                    <span className="block h-full bg-slate-700 dark:bg-slate-300" style={{ width: `${item.progresso}%` }} />
                                </span>
                                <span className="tabular-nums">{item.progresso}%</span>
                            </span>
                        </Item>
                    )}
                </dl>
                {(item.resumo_resultado || item.erro_mensagem || (item.ativa && item.mensagem)) && (
                    <p className="mt-4 text-sm text-gray-700 dark:text-gray-300">
                        {item.status === 'FAILED' && <ExclamationTriangleIcon className="mr-1 inline h-4 w-4 text-rose-500" />}
                        {item.resumo_resultado || item.erro_mensagem || item.mensagem}
                    </p>
                )}
                {item.atividade_id && <p className="mt-2 text-xs text-gray-500">Vinculada à tarefa #{item.atividade_id}.</p>}
                {item.repete_id && <p className="mt-1 text-xs text-gray-500">Repetição do pedido <Link className="underline" to={`/automacoes/tarefas/${item.repete_id}`}>#{item.repete_id}</Link>.</p>}
                <Tecnico dados={item.tecnico} />
            </div>

            {item.proposta && (
                <PainelAprovacao solicitacao={item} podeDecidir={acoes.aprovar} podeVerEvidencias={acoes.ver_evidencias}
                    onAtualizada={(dados) => { setItem((atual) => ({ ...atual, ...dados })); carregar(); }} />
            )}

            <Resultado item={item} />

            <div className="grid grid-cols-1 gap-5 xl:grid-cols-2">
                <div className={`${cardClass} p-5`}>
                    <h3 className="text-sm font-semibold">Parâmetros</h3>
                    <ul className="mt-2 space-y-1 text-sm">
                        {Object.entries(item.parametros || {}).map(([nome, valor]) => (
                            <li key={nome}><span className="text-gray-500">{rotuloCampo(nome)}:</span> <Valor valor={valor} /></li>
                        ))}
                        {!Object.keys(item.parametros || {}).length && <li className="text-gray-500">Sem parâmetros.</li>}
                    </ul>
                </div>
                <div className={`${cardClass} p-5`}>
                    <h3 className="text-sm font-semibold">Andamento</h3>
                    {!item.contech_disponivel && <p className="mt-2 text-xs text-gray-500">Etapas indisponíveis no momento: o serviço de automação não respondeu.</p>}
                    <ol className="mt-2 space-y-2 text-sm">
                        {(item.eventos || []).map((evento) => (
                            <li key={evento.seq} className="flex flex-wrap items-baseline justify-between gap-2">
                                <span>{evento.status_rotulo}{evento.mensagem ? ` — ${evento.mensagem}` : ''}</span>
                                <span className="text-xs text-gray-500">{formatarData(evento.criado_em, true)}</span>
                            </li>
                        ))}
                        {item.contech_disponivel && !(item.eventos || []).length && <li className="text-gray-500">Sem eventos ainda.</li>}
                    </ol>
                    {(item.passos || []).length > 0 && (
                        <details className="mt-3 text-xs text-gray-500">
                            <summary className="cursor-pointer">Etapas executadas ({item.passos.length})</summary>
                            <ol className="mt-2 space-y-1">
                                {item.passos.map((passo) => <li key={passo.seq}>{passo.nome} <Selo texto={passo.status} /></li>)}
                            </ol>
                        </details>
                    )}
                </div>
            </div>

            {(item.decisoes || []).length > 0 && (
                <div className={`${cardClass} p-5`}>
                    <h3 className="text-sm font-semibold">Aprovações</h3>
                    <ul className="mt-2 divide-y divide-gray-100 text-sm dark:divide-gray-800">
                        {item.decisoes.map((d) => (
                            <li key={d.id} className="py-2">
                                <span className="font-medium">{d.usuario}</span> {d.decisao === 'aprovar' ? 'aprovou' : 'rejeitou'} em {formatarData(d.decidida_em, true)}
                                {' '}<Selo texto={{ aceita: 'Registrada', recusada: 'Não aceita', desatualizada: 'Proposta desatualizada' }[d.resultado]}
                                    tom={d.resultado === 'aceita' ? 'verde' : 'ambar'} />
                                {(d.alteracoes || []).map((a) => <span key={a.parameter} className="block text-xs text-gray-500">{a.label || a.parameter}: {a.from} → {a.to}</span>)}
                                {d.motivo && <span className="block text-xs text-gray-500">Observação: {d.motivo}</span>}
                            </li>
                        ))}
                    </ul>
                </div>
            )}

            {acoes.ver_evidencias && (item.evidencias || []).filter((ev) => (ev.mime || '').startsWith('image/')).length > 0 && (
                <div className={`${cardClass} space-y-3 p-5`}>
                    <h3 className="text-sm font-semibold">Evidências (capturas de tela)</h3>
                    <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                        {item.evidencias.filter((ev) => (ev.mime || '').startsWith('image/')).map((ev) => (
                            <figure key={ev.id}>
                                <Evidencia solicitacaoId={item.id} evidenciaId={ev.id} rotulo={ev.rotulo} />
                                <figcaption className="mt-1 text-xs text-gray-500">{ev.rotulo} · {formatarData(ev.criado_em, true)}{ev.expira_em ? ` · disponível até ${formatarData(ev.expira_em)}` : ''}</figcaption>
                            </figure>
                        ))}
                    </div>
                </div>
            )}

            {item.custo && pode('ver_custos') && (
                <p className="text-xs text-gray-500">Custo estimado desta automação: US$ {Number(item.custo.estimado_usd || 0).toFixed(4)} — {item.custo.aviso}</p>
            )}

            <Modal aberto={acao === 'cancelar'} onFechar={() => setAcao(null)} sobretitulo="Confirmação" titulo="Cancelar a automação?"
                rodape={(
                    <>
                        <button type="button" className={secondaryButtonClass} onClick={() => setAcao(null)}>Voltar</button>
                        <button type="button" className={primaryButtonClass} disabled={ocupado} onClick={() => executar('cancelar')}>Confirmar cancelamento</button>
                    </>
                )}>
                <div className="space-y-3 text-sm">
                    <p>A execução será interrompida no próximo ponto seguro.</p>
                    <label className={labelClass} htmlFor="motivo-cancelamento">Motivo (opcional)</label>
                    <textarea id="motivo-cancelamento" value={motivo} onChange={(e) => setMotivo(e.target.value)} maxLength={500} className={`${controlClass} h-20 py-2`} />
                </div>
            </Modal>
        </div>
    );
};

export default Detalhe;
