import React, { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import {
    ArrowLeftIcon, ArrowRightIcon, BeakerIcon, BuildingOffice2Icon, CheckCircleIcon, LockClosedIcon,
    MagnifyingGlassIcon, PaperAirplaneIcon, WrenchScrewdriverIcon,
} from '@heroicons/react/24/outline';
import axiosInstance from '../../api/axiosInstance';
import { cardClass, controlClass, primaryButtonClass, secondaryButtonClass } from '../centralShared';
import FormularioSchema, { limparParametros, rotuloCampo, valorInicial } from './FormularioSchema';
import {
    API, CabecalhoSecao, Carregando, Observacao, Selo, Tecnico, erroApi, formatarData, formatarDocumento, useAutomacoes,
} from './shared';

const ETAPAS = ['Empresa', 'Automação', 'Parâmetros', 'Revisão', 'Envio'];
const CADASTRO = 'COMPANY_REGISTRATION';
const ehCadastro = (item) => item?.tipo === CADASTRO;

const ROTULOS_CADASTRO = {
    cnpj: 'CNPJ', legalName: 'Razão social', tradeName: 'Nome fantasia', ddd: 'DDD', phone: 'Telefone',
    email: 'E-mail', legalNature: 'Natureza jurídica (código)', activityStart: 'Início das atividades',
    street: 'Endereço', number: 'Número', district: 'Bairro', city: 'Município', uf: 'UF', zip: 'CEP',
};

const PreviaCadastro = ({ previa }) => {
    if (!previa) return <Carregando texto="Lendo o cadastro da empresa no Inovar..." />;
    const { address = {}, ...resto } = previa.parametros || {};
    const linhas = Object.entries({ ...resto, ...address });
    return (
        <div className="space-y-3">
            <Observacao>Os dados abaixo vêm do cadastro da empresa no Inovar. Antes de gravar no Domínio, a automação procura o CNPJ (se já existir, para sem gravar) e pede a sua aprovação com os valores exatos.</Observacao>
            <dl className="grid grid-cols-1 gap-3 text-sm sm:grid-cols-2">
                {linhas.map(([nome, valor]) => (
                    <div key={nome}><dt className="text-xs text-gray-500">{ROTULOS_CADASTRO[nome] || nome}</dt><dd className="font-medium">{nome === 'cnpj' ? formatarDocumento(valor) : String(valor)}</dd></div>
                ))}
            </dl>
            {(previa.avisos || []).map((aviso) => <Observacao key={aviso} tom="ambar">{aviso}</Observacao>)}
            {!!(previa.faltando || []).length && (
                <Observacao tom="vermelho">Complete o cadastro da empresa no Inovar antes de pedir: {previa.faltando.join(', ')}.</Observacao>
            )}
        </div>
    );
};

const Etapas = ({ atual }) => (
    <ol className="flex flex-wrap items-center gap-2 text-xs font-semibold">
        {ETAPAS.map((nome, indice) => (
            <li key={nome} className={`flex items-center gap-2 rounded-full px-3 py-1.5 ${indice === atual
                ? 'bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-950'
                : indice < atual ? 'bg-emerald-50 text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-300'
                    : 'bg-slate-100 text-slate-500 dark:bg-slate-800 dark:text-slate-400'}`}>
                <span className="tabular-nums">{indice + 1}</span> {nome}
            </li>
        ))}
    </ol>
);

export const SeloVinculo = ({ vinculo }) => {
    if (!vinculo) return <Selo texto="Sem vínculo com o Domínio" tom="vermelho" />;
    if (!vinculo.valido) return <Selo texto="Vínculo inativo" tom="vermelho" />;
    if (!vinculo.ultima_validacao) return <Selo texto="Vínculo não confirmado" tom="ambar" />;
    return <Selo texto={`Confirmado em ${formatarData(vinculo.ultima_validacao)}`} tom="verde" />;
};

const CartaoAutomacao = ({ item, selecionada, onSelecionar }) => {
    const bloqueada = !item.pode_solicitar;
    return (
        <button type="button" disabled={bloqueada} onClick={() => onSelecionar(item)}
            className={`${cardClass} w-full p-4 text-left transition ${selecionada ? 'ring-2 ring-slate-900 dark:ring-slate-100' : ''} ${bloqueada ? 'cursor-not-allowed opacity-60' : 'hover:border-brass-500'}`}>
            <div className="flex items-start justify-between gap-3">
                <div>
                    <p className="text-sm font-semibold text-gray-950 dark:text-white">{item.titulo}</p>
                    <p className="mt-1 text-xs text-gray-500 dark:text-gray-400">{item.descricao}</p>
                </div>
                {item.situacao === 'em_desenvolvimento' && <Selo texto="Em desenvolvimento" tom="cinza" />}
                {item.situacao === 'experimental' && <Selo texto="Experimental" tom="ambar" />}
                {item.situacao === 'disponivel' && <Selo texto="Disponível" tom="verde" />}
            </div>
            <div className="mt-3 flex flex-wrap gap-2 text-[11px] text-gray-500 dark:text-gray-400">
                <span>{item.categoria === 'ESCRITA_FISCAL' ? 'Escrita Fiscal' : item.categoria}</span>
                <span>· {item.acesso === 'escrita' ? 'Altera dados no Domínio' : 'Somente leitura'}</span>
                {item.exige_aprovacao && <span>· Exige aprovação</span>}
                <span>· versão {item.versao}</span>
            </div>
            {item.situacao === 'experimental' && (
                <p className="mt-2 flex items-start gap-1 text-xs text-amber-700 dark:text-amber-300">
                    <BeakerIcon className="h-4 w-4 flex-shrink-0" /> {item.motivo}
                </p>
            )}
            {item.situacao !== 'em_desenvolvimento' && !item.permitida_ao_usuario && (
                <p className="mt-2 flex items-center gap-1 text-xs text-gray-500"><LockClosedIcon className="h-4 w-4" /> Sem permissão para este tipo de pedido.</p>
            )}
        </button>
    );
};

const ValorParametro = ({ valor }) => {
    if (Array.isArray(valor)) return valor.join(', ') || '—';
    if (valor && typeof valor === 'object') return Object.entries(valor).map(([k, v]) => `${k}: ${v}`).join('; ') || '—';
    if (valor === null || valor === undefined || valor === '') return '—';
    return String(valor);
};

const NovaAutomacao = () => {
    const { integracao } = useAutomacoes();
    const [busca] = useSearchParams();
    const navigate = useNavigate();
    const atividadeId = busca.get('atividade');
    const [etapa, setEtapa] = useState(0);
    const [catalogo, setCatalogo] = useState(null);
    const [erroCatalogo, setErroCatalogo] = useState('');
    const [modelos, setModelos] = useState([]);
    const [empresas, setEmpresas] = useState([]);
    const [termo, setTermo] = useState('');
    const [empresa, setEmpresa] = useState(null);
    const [semEmpresa, setSemEmpresa] = useState(false);
    const [automacao, setAutomacao] = useState(null);
    const [parametros, setParametros] = useState({});
    const [errosCampos, setErrosCampos] = useState({});
    const [enviando, setEnviando] = useState(false);
    const [erroEnvio, setErroEnvio] = useState(null);
    const [previa, setPrevia] = useState(null);

    useEffect(() => {
        axiosInstance.get(`${API}/catalogo/`).then(({ data }) => setCatalogo(data.itens))
            .catch((e) => setErroCatalogo(erroApi(e, 'Catálogo de automações indisponível.')));
        axiosInstance.get(`${API}/modelos/`).then(({ data }) => setModelos(data.itens)).catch(() => {});
    }, []);

    useEffect(() => {
        const id = window.setTimeout(() => {
            axiosInstance.get(`${API}/empresas/`, { params: { busca: termo, limite: 30 } })
                .then(({ data }) => setEmpresas(data.itens)).catch(() => {});
        }, 250);
        return () => window.clearTimeout(id);
    }, [termo]);

    useEffect(() => {
        const empresaId = busca.get('empresa');
        if (!empresaId) return;
        axiosInstance.get(`${API}/empresas/${empresaId}/vinculo/`).then(({ data }) => setEmpresa(data)).catch(() => {});
    }, [busca]);

    const sugestoes = useMemo(() => [...new Set(modelos.flatMap((m) => Object.keys(m.parametros || {})))], [modelos]);
    const cadastro = ehCadastro(automacao);
    const exigeEmpresa = automacao ? (automacao.exige_empresa || cadastro) : !semEmpresa;
    const vinculada = Boolean(empresa?.vinculo?.valido);
    // Sem vínculo, a única automação possível é cadastrar a empresa no Domínio; com vínculo, ela não aparece.
    const disponiveis = (catalogo || []).filter((item) => {
        if (semEmpresa) return !item.exige_empresa && !ehCadastro(item);
        if (empresa && !vinculada) return ehCadastro(item);
        return !ehCadastro(item);
    });

    useEffect(() => {
        setPrevia(null);
        if (!cadastro || !empresa?.id) return;
        axiosInstance.get(`${API}/empresas/${empresa.id}/cadastro-dominio/`).then(({ data }) => setPrevia(data))
            .catch((e) => setPrevia({ parametros: {}, faltando: [erroApi(e, 'cadastro indisponível')], avisos: [] }));
    }, [cadastro, empresa?.id]);

    const escolherAutomacao = (item) => {
        setAutomacao(item);
        setParametros(valorInicial(item.schema));
        setErrosCampos({});
    };

    const validarLocal = () => {
        const erros = {};
        (automacao?.schema?.required || []).forEach((nome) => {
            const valor = parametros[nome];
            if (valor === undefined || valor === '' || (Array.isArray(valor) && !valor.length)
                || (valor && typeof valor === 'object' && !Array.isArray(valor) && !Object.keys(valor).length)) {
                erros[nome] = 'Obrigatório.';
            }
        });
        setErrosCampos(erros);
        return !Object.keys(erros).length;
    };

    const enviar = async () => {
        setEnviando(true);
        setErroEnvio(null);
        try {
            const { data } = await axiosInstance.post(`${API}/solicitacoes/`, {
                tipo: automacao.tipo, empresa_id: exigeEmpresa ? empresa?.id : null,
                parametros: cadastro ? {} : limparParametros(automacao.schema, parametros), atividade_id: atividadeId || null,
            });
            navigate(`/automacoes/tarefas/${data.id}`, { state: { aviso: data.aviso } });
        } catch (e) {
            const dados = e?.response?.data || {};
            const campos = {};
            (dados.erros || []).forEach((item) => { campos[(item.campo || '').split(/[.[]/)[0]] = item.mensagem; });
            setErrosCampos(campos);
            setErroEnvio({ texto: erroApi(e, 'Não foi possível enviar o pedido.'), tecnico: dados.tecnico, solicitacao: dados.solicitacao });
            if (Object.keys(campos).length) setEtapa(2);
        } finally {
            setEnviando(false);
        }
    };

    if (integracao && !integracao.configurada) {
        return <Observacao tom="ambar">A integração com o serviço de automação ainda não foi liberada. Novos pedidos ficam disponíveis assim que ela for ativada.</Observacao>;
    }

    const podeAvancar = [
        semEmpresa || Boolean(empresa),
        Boolean(automacao?.pode_solicitar) && (cadastro ? Boolean(empresa) && !vinculada
            : (!automacao.exige_empresa || vinculada)),
        cadastro ? Boolean(previa) && !(previa.faltando || []).length : true,
        true, false,
    ][etapa];

    return (
        <div className="space-y-5">
            <CabecalhoSecao titulo="Nova automação" descricao="Escolha a empresa e a automação. Não é preciso deixar o computador ligado: o pedido roda no servidor." />
            {atividadeId && <Observacao>Pedido vinculado à tarefa #{atividadeId}. A tarefa não é concluída automaticamente.</Observacao>}
            <Etapas atual={etapa} />

            {etapa === 0 && (
                <div className={`${cardClass} space-y-4 p-5`}>
                    <div className="relative">
                        <MagnifyingGlassIcon className="pointer-events-none absolute left-3 top-2.5 h-5 w-5 text-gray-400" />
                        <input value={termo} onChange={(e) => setTermo(e.target.value)} className={`${controlClass} pl-10`}
                            placeholder="Buscar por nome, razão social, CNPJ ou código no Domínio" disabled={semEmpresa} />
                    </div>
                    {catalogo?.some((item) => !item.exige_empresa && item.pode_solicitar) && (
                        <label className="inline-flex items-center gap-2 text-sm">
                            <input type="checkbox" checked={semEmpresa} onChange={(e) => { setSemEmpresa(e.target.checked); setEmpresa(null); setAutomacao(null); }} />
                            Automação sem empresa (ex.: teste de conexão com o Domínio)
                        </label>
                    )}
                    {!semEmpresa && (
                        <ul className="max-h-96 divide-y divide-gray-100 overflow-y-auto dark:divide-gray-800">
                            {empresas.map((item) => (
                                <li key={item.id}>
                                    <button type="button" onClick={() => setEmpresa(item)}
                                        className={`flex w-full flex-wrap items-center justify-between gap-3 px-2 py-3 text-left hover:bg-gray-50 dark:hover:bg-gray-800/40 ${empresa?.id === item.id ? 'bg-slate-50 dark:bg-slate-800/60' : ''}`}>
                                        <span className="min-w-0">
                                            <span className="block font-medium">{item.razao_social || item.nome}</span>
                                            <span className="text-xs text-gray-500">{formatarDocumento(item.cnpj)}{item.vinculo?.codigo_dominio ? ` · Domínio ${item.vinculo.codigo_dominio}` : ''}</span>
                                        </span>
                                        <SeloVinculo vinculo={item.vinculo} />
                                    </button>
                                </li>
                            ))}
                            {!empresas.length && <li className="px-2 py-6 text-center text-sm text-gray-500">Nenhuma empresa encontrada entre as que você acompanha.</li>}
                        </ul>
                    )}
                    {empresa && !empresa.vinculo?.valido && (
                        <Observacao tom="ambar">
                            {empresa.nome} ainda não tem vínculo com o Domínio: dá para pedir o cadastro dela no Domínio
                            (o vínculo é criado ao concluir). Se ela já existe no Domínio, configure o vínculo com o código.
                            {' '}<Link className="font-semibold underline" to="/automacoes/configuracoes">Configurações da integração</Link>
                        </Observacao>
                    )}
                </div>
            )}

            {etapa === 1 && (
                <div className="space-y-3">
                    {erroCatalogo && <Observacao tom="vermelho">{erroCatalogo}</Observacao>}
                    {!catalogo && !erroCatalogo && <Carregando texto="Carregando automações..." />}
                    <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
                        {disponiveis.map((item) => (
                            <CartaoAutomacao key={item.tipo} item={item} selecionada={automacao?.tipo === item.tipo} onSelecionar={escolherAutomacao} />
                        ))}
                    </div>
                </div>
            )}

            {etapa === 2 && automacao && (
                <div className={`${cardClass} space-y-4 p-5`}>
                    <p className="text-sm font-semibold">{automacao.titulo}</p>
                    {cadastro ? <PreviaCadastro previa={previa} /> : (
                        <FormularioSchema schema={automacao.schema} valores={parametros} onChange={setParametros}
                            contexto={{ modelos, sugestoes }} erros={errosCampos} />
                    )}
                </div>
            )}

            {etapa >= 3 && automacao && (
                <div className={`${cardClass} space-y-4 p-5`}>
                    <dl className="grid grid-cols-1 gap-4 text-sm sm:grid-cols-2">
                        <div><dt className="text-xs text-gray-500">Empresa</dt><dd className="font-medium">{exigeEmpresa ? `${empresa?.razao_social || empresa?.nome} (${vinculada ? `Domínio ${empresa?.vinculo?.codigo_dominio}` : 'nova no Domínio'})` : 'Sem empresa'}</dd></div>
                        <div><dt className="text-xs text-gray-500">Operação</dt><dd className="font-medium">{automacao.titulo}</dd></div>
                        <div><dt className="text-xs text-gray-500">Tipo de acesso</dt><dd>{automacao.acesso === 'escrita' ? 'Altera dados no Domínio' : 'Somente leitura'}</dd></div>
                        <div><dt className="text-xs text-gray-500">Aprovação</dt><dd>{automacao.exige_aprovacao ? 'Exige aprovação antes de gravar' : 'Não exige'}</dd></div>
                    </dl>
                    {cadastro ? <PreviaCadastro previa={previa} /> : (
                    <div>
                        <p className="text-xs text-gray-500">Parâmetros</p>
                        <ul className="mt-1 space-y-1 text-sm">
                            {Object.entries(limparParametros(automacao.schema, parametros)).map(([nome, valor]) => (
                                <li key={nome}><span className="text-gray-500">{rotuloCampo(nome, automacao.schema.properties?.[nome])}:</span> <ValorParametro valor={valor} /></li>
                            ))}
                            {!Object.keys(limparParametros(automacao.schema, parametros)).length && <li className="text-gray-500">Sem parâmetros.</li>}
                        </ul>
                    </div>
                    )}
                    <Observacao>A execução pode aguardar na fila ou a conexão com o Domínio. Você será notificado no Inovar.</Observacao>
                    {automacao.situacao === 'experimental' && (
                        <Observacao tom="ambar">Automação experimental: ainda não foi validada no Domínio real. Confira o resultado no Domínio.</Observacao>
                    )}
                    {erroEnvio && (
                        <Observacao tom="vermelho">
                            {erroEnvio.texto}
                            {erroEnvio.solicitacao && <> {' '}<Link className="font-semibold underline" to={`/automacoes/tarefas/${erroEnvio.solicitacao.id}`}>Ver o pedido</Link></>}
                            <Tecnico dados={erroEnvio.tecnico} />
                        </Observacao>
                    )}
                </div>
            )}

            <div className="flex flex-wrap justify-between gap-2">
                <button type="button" className={secondaryButtonClass} disabled={etapa === 0 || enviando} onClick={() => setEtapa(etapa - 1)}>
                    <ArrowLeftIcon className="h-4 w-4" /> Voltar
                </button>
                {etapa < 3 && (
                    <button type="button" className={primaryButtonClass} disabled={!podeAvancar}
                        onClick={() => { if (etapa === 2 && !cadastro && !validarLocal()) return; setEtapa(etapa + 1); }}>
                        Continuar <ArrowRightIcon className="h-4 w-4" />
                    </button>
                )}
                {etapa === 3 && (
                    <button type="button" className={primaryButtonClass} disabled={enviando} onClick={() => { setEtapa(4); enviar(); }}>
                        <PaperAirplaneIcon className="h-4 w-4" /> Solicitar
                    </button>
                )}
                {etapa === 4 && enviando && <span className="inline-flex items-center gap-2 text-sm text-gray-500"><WrenchScrewdriverIcon className="h-4 w-4 animate-pulse" /> Enviando pedido...</span>}
                {etapa === 4 && !enviando && erroEnvio && (
                    <button type="button" className={primaryButtonClass} onClick={() => setEtapa(3)}>
                        <CheckCircleIcon className="h-4 w-4" /> Revisar e tentar de novo
                    </button>
                )}
            </div>
            {!semEmpresa && etapa === 0 && empresa && (
                <p className="flex items-center gap-2 text-xs text-gray-500"><BuildingOffice2Icon className="h-4 w-4" /> Selecionada: {empresa.razao_social || empresa.nome}</p>
            )}
        </div>
    );
};

export default NovaAutomacao;
