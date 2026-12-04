import React, { useState } from 'react';
import { CheckIcon, XMarkIcon } from '@heroicons/react/24/outline';
import axiosInstance from '../../api/axiosInstance';
import { cardClass, controlClass, labelClass, primaryButtonClass, secondaryButtonClass, thClass } from '../centralShared';
import { API, Evidencia, Feedback, Modal, Observacao, Tecnico, erroApi, formatarData, tdClass } from './shared';

/*
 * Proposta de alteração exibida ao aprovador. A decisão vai com o approvalId e o
 * proposalHash exatos desta proposta; se o Contech trocar a proposta (valor mudou no
 * Domínio), o backend recusa e a tela passa a mostrar a nova.
 */
const PainelAprovacao = ({ solicitacao, podeDecidir, podeVerEvidencias, onAtualizada }) => {
    const proposta = solicitacao.proposta;
    const [confirmar, setConfirmar] = useState(null);
    const [motivo, setMotivo] = useState('');
    const [enviando, setEnviando] = useState(false);
    const [feedback, setFeedback] = useState(null);

    if (!proposta) return null;
    const expirada = proposta.expira_em && new Date(proposta.expira_em) < new Date();

    const decidir = async () => {
        setEnviando(true);
        try {
            const { data } = await axiosInstance.post(`${API}/solicitacoes/${solicitacao.id}/${confirmar}/`, {
                approval_id: proposta.approval_id, proposal_hash: proposta.proposal_hash, motivo,
            });
            setFeedback({ tipo: 'ok', texto: confirmar === 'aprovar' ? 'Alteração aprovada. A gravação será feita e conferida no Domínio.' : 'Proposta rejeitada.' });
            onAtualizada?.(data);
        } catch (e) {
            const dados = e?.response?.data || {};
            setFeedback({ tipo: 'erro', texto: erroApi(e), tecnico: dados.tecnico });
            if (dados.solicitacao) onAtualizada?.(dados.solicitacao);
        } finally {
            setEnviando(false);
            setConfirmar(null);
            setMotivo('');
        }
    };

    return (
        <div className={`${cardClass} space-y-4 p-5`}>
            <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                    <p className="text-xs font-bold text-brass-600 dark:text-brass-400">{proposta.pendente ? 'Aprovação pendente' : 'Última proposta'}</p>
                    <h3 className="mt-1 text-base font-semibold">
                        {proposta.empresa?.nameDisplayed || solicitacao.empresa?.nome} · código {proposta.empresa?.dominioCode || solicitacao.codigo_dominio}
                    </h3>
                    <p className="text-sm text-gray-500 dark:text-gray-400">
                        Vigência {proposta.periodo_exibido || proposta.vigencia} · solicitado por {solicitacao.solicitante?.nome}
                    </p>
                </div>
                {proposta.expira_em && (
                    <p className={`text-xs ${expirada ? 'text-rose-600' : 'text-gray-500'}`}>
                        {expirada ? 'Prazo expirado em' : 'Decida até'} {formatarData(proposta.expira_em, true)}
                    </p>
                )}
            </div>

            <div className="overflow-x-auto rounded-md border border-gray-200 dark:border-gray-800">
                <table className="min-w-full divide-y divide-gray-200 text-sm dark:divide-gray-800">
                    <thead className="bg-gray-50 dark:bg-gray-900/70">
                        <tr><th className={thClass}>Campo</th><th className={thClass}>Valor atual no Domínio</th><th className={thClass}>Valor proposto</th></tr>
                    </thead>
                    <tbody className="divide-y divide-gray-200 dark:divide-gray-800">
                        {proposta.alteracoes.map((alteracao) => (
                            <tr key={alteracao.parametro}>
                                <td className={tdClass}>{alteracao.rotulo}</td>
                                <td className={`${tdClass} tabular-nums`}>{alteracao.de}</td>
                                <td className={`${tdClass} font-semibold tabular-nums`}>{alteracao.para}</td>
                            </tr>
                        ))}
                    </tbody>
                </table>
            </div>

            {proposta.evidencia_antes && podeVerEvidencias && (
                <div>
                    <p className={labelClass}>Tela do Domínio antes da alteração</p>
                    <Evidencia solicitacaoId={solicitacao.id} evidenciaId={proposta.evidencia_antes} rotulo="Antes da alteração" />
                </div>
            )}

            <Feedback feedback={feedback} onFechar={() => setFeedback(null)} />
            {feedback?.tecnico && <Tecnico dados={feedback.tecnico} />}

            {proposta.pendente && podeDecidir && (
                <div className="flex flex-wrap justify-end gap-2">
                    <button type="button" className={secondaryButtonClass} disabled={enviando} onClick={() => setConfirmar('rejeitar')}>
                        <XMarkIcon className="h-4 w-4" /> Rejeitar
                    </button>
                    <button type="button" className={primaryButtonClass} disabled={enviando || expirada} onClick={() => setConfirmar('aprovar')}>
                        <CheckIcon className="h-4 w-4" /> Aprovar alteração
                    </button>
                </div>
            )}
            {proposta.pendente && !podeDecidir && (
                <Observacao>Aguardando um funcionário com permissão para aprovar alterações.</Observacao>
            )}

            <Modal aberto={Boolean(confirmar)} onFechar={() => setConfirmar(null)} sobretitulo="Confirmação"
                titulo={confirmar === 'aprovar' ? 'Aprovar a alteração?' : 'Rejeitar a proposta?'}
                rodape={(
                    <>
                        <button type="button" className={secondaryButtonClass} onClick={() => setConfirmar(null)}>Voltar</button>
                        <button type="button" className={primaryButtonClass} disabled={enviando} onClick={decidir}>
                            {confirmar === 'aprovar' ? 'Confirmar aprovação' : 'Confirmar rejeição'}
                        </button>
                    </>
                )}>
                <div className="space-y-3 text-sm">
                    {confirmar === 'aprovar' ? (
                        <p>O valor será gravado no Domínio e conferido reabrindo a tela. Se o valor atual mudar antes da gravação, uma nova proposta será exibida.</p>
                    ) : <p>A tarefa será encerrada sem alterar o Domínio.</p>}
                    <ul className="list-disc pl-5">
                        {proposta.alteracoes.map((a) => <li key={a.parametro}>{a.rotulo}: {a.de} → {a.para}</li>)}
                    </ul>
                    <div>
                        <label className={labelClass} htmlFor="motivo-decisao">Observação (opcional)</label>
                        <textarea id="motivo-decisao" value={motivo} onChange={(e) => setMotivo(e.target.value)} maxLength={500}
                            className={`${controlClass} h-20 py-2`} />
                    </div>
                </div>
            </Modal>
        </div>
    );
};

export default PainelAprovacao;
