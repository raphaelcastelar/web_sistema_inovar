import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { CheckBadgeIcon, ChevronRightIcon } from '@heroicons/react/24/outline';
import axiosInstance from '../../api/axiosInstance';
import { secondaryButtonClass } from '../centralShared';
import PainelAprovacao from './PainelAprovacao';
import { API, CabecalhoSecao, Carregando, Observacao, Vazio, erroApi, useAutomacoes, usePolling } from './shared';

/* Central de aprovações: propostas pendentes das empresas que o funcionário acompanha. */
const Aprovacoes = () => {
    const { pode } = useAutomacoes();
    const [itens, setItens] = useState(null);
    const [erro, setErro] = useState('');

    const carregar = useCallback(() => axiosInstance.get(`${API}/solicitacoes/`, { params: { grupo: 'aprovacao', page_size: 50 } })
        .then(({ data }) => { setItens(data.results); setErro(''); })
        .catch((e) => setErro(erroApi(e))), []);

    useEffect(() => { carregar(); }, [carregar]);
    usePolling(carregar, true, 15000);

    return (
        <div className="space-y-4">
            <CabecalhoSecao titulo="Aprovações pendentes"
                descricao="Confira o valor atual e o proposto antes de decidir. Nada é aprovado automaticamente." />
            {erro && <Observacao tom="vermelho">{erro}</Observacao>}
            {!itens && !erro && <Carregando />}
            {itens && !itens.length && (
                <Vazio icone={CheckBadgeIcon} titulo="Nenhuma aprovação pendente" texto="As propostas de alteração aparecem aqui quando a automação lê o valor atual no Domínio." />
            )}
            {(itens || []).map((item) => (
                <div key={item.id} className="space-y-2">
                    <div className="flex items-center justify-between gap-2">
                        <p className="text-sm font-semibold">{item.titulo} · {item.empresa?.nome}</p>
                        <Link to={`/automacoes/tarefas/${item.id}`} className={secondaryButtonClass}>Detalhes <ChevronRightIcon className="h-4 w-4" /></Link>
                    </div>
                    <PainelAprovacao solicitacao={item} podeDecidir={pode('aprovar_alteracoes')} podeVerEvidencias={pode('ver_evidencias')}
                        onAtualizada={carregar} />
                </div>
            ))}
        </div>
    );
};

export default Aprovacoes;
