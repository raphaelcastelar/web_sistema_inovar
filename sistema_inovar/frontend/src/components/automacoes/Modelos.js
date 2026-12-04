import React, { useEffect, useState } from 'react';
import { RectangleStackIcon } from '@heroicons/react/24/outline';
import axiosInstance from '../../api/axiosInstance';
import { API, CabecalhoSecao, Carregando, Observacao, Selo, Tabela, Vazio, erroApi, formatarData, tdClass } from './shared';

/* Somente leitura nesta fase: criar e editar modelos fica com a equipe Contech. */
const Modelos = () => {
    const [itens, setItens] = useState(null);
    const [erro, setErro] = useState('');
    useEffect(() => {
        axiosInstance.get(`${API}/modelos/`).then(({ data }) => setItens(data.itens)).catch((e) => setErro(erroApi(e)));
    }, []);
    return (
        <div className="space-y-4">
            <CabecalhoSecao titulo="Modelos de configuração"
                descricao="Padrões aprovados pelo contador responsável, usados na auditoria de parâmetros fiscais. Cada modelo é versionado." />
            <Observacao>
                Nesta fase os modelos são somente consulta: a criação e a edição são feitas pela equipe responsável pelo serviço de automação.
                Empresas do mesmo regime podem ter configurações diferentes; escolha o modelo caso a caso.
            </Observacao>
            {erro && <Observacao tom="vermelho">{erro}</Observacao>}
            {!itens && !erro && <Carregando />}
            {itens && (
                <Tabela colunas={[{ titulo: 'Modelo' }, { titulo: 'Versão' }, { titulo: 'Parâmetros' }, { titulo: 'Aprovação' }, { titulo: 'Situação' }]}
                    vazio={!itens.length ? <Vazio icone={RectangleStackIcon} titulo="Nenhum modelo cadastrado" /> : null}>
                    {itens.map((m) => (
                        <tr key={m.id}>
                            <td className={`${tdClass} font-medium`}>{m.nome}</td>
                            <td className={`${tdClass} tabular-nums`}>{m.versao}</td>
                            <td className={`${tdClass} text-xs`}>
                                {Object.entries(m.parametros || {}).map(([k, v]) => <span key={k} className="block">{k}: <strong>{String(v)}</strong></span>)}
                            </td>
                            <td className={`${tdClass} text-xs`}>{m.aprovado_por || '—'}<span className="block text-gray-500">{formatarData(m.aprovado_em)}</span></td>
                            <td className={tdClass}><Selo texto={m.ativo ? 'Ativo' : 'Versão anterior'} tom={m.ativo ? 'verde' : 'cinza'} /></td>
                        </tr>
                    ))}
                </Tabela>
            )}
        </div>
    );
};

export default Modelos;
