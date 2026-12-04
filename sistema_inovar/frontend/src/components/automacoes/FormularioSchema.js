import React from 'react';
import { PlusIcon, TrashIcon } from '@heroicons/react/24/outline';
import { controlClass, labelClass, secondaryButtonClass } from '../centralShared';

/*
 * Formulário gerado a partir do JSON Schema publicado no catálogo do Contech.
 * Subconjunto suportado: string (com pattern de mês AAAA-MM), number/integer, boolean,
 * enum, array de strings, objeto com propriedades livres (chave/valor) e anyOf com null.
 * Não há campo de texto livre que vire comando: o backend revalida tudo.
 */

const RE_MES = '^\\d{4}-(0[1-9]|1[0-2])$';
const RE_IDENTIFICADOR = /^[A-Za-z][A-Za-z0-9_]{0,63}$/;

const ROTULOS_CONHECIDOS = {
    effectiveDate: 'Vigência',
    parameters: 'Parâmetros a ler',
    templateId: 'Modelo de configuração',
    expected: 'Valores esperados',
    changes: 'Alteração',
};

export const rotuloCampo = (nome, schema) => ROTULOS_CONHECIDOS[nome] || schema?.title || nome;

/* Remove o "null" de anyOf: o campo vira opcional. */
const simplificar = (schema) => {
    if (!schema) return {};
    if (Array.isArray(schema.anyOf)) {
        const naoNulo = schema.anyOf.filter((opcao) => opcao.type !== 'null');
        if (naoNulo.length === 1) return { ...schema, ...naoNulo[0], anyOf: undefined, opcional: true };
        return { ...schema, tipos: naoNulo.map((o) => o.type) };
    }
    return schema;
};

export const valorInicial = (schema) => {
    const props = schema?.properties || {};
    return Object.fromEntries(Object.entries(props).flatMap(([nome, bruto]) => {
        const s = simplificar(bruto);
        if (s.default !== undefined && s.default !== null) return [[nome, s.default]];
        if (s.type === 'array') return [[nome, []]];
        if (s.type === 'object') return [[nome, {}]];
        return [];
    }));
};

/* Limpa valores vazios antes de enviar (opcionais vazios não vão). */
export const limparParametros = (schema, valores) => {
    const obrigatorios = new Set(schema?.required || []);
    return Object.fromEntries(Object.entries(valores || {}).filter(([nome, valor]) => {
        if (obrigatorios.has(nome)) return true;
        if (valor === '' || valor === null || valor === undefined) return false;
        if (Array.isArray(valor) && !valor.length) return false;
        if (typeof valor === 'object' && !Array.isArray(valor) && !Object.keys(valor).length) return false;
        return true;
    }));
};

const converterNumero = (texto) => {
    if (texto === '' || texto === null || texto === undefined) return '';
    const numero = Number(String(texto).replace(',', '.'));
    return Number.isFinite(numero) ? numero : texto;
};

const ListaTextos = ({ valor = [], onChange, sugestoes, maxItems, id }) => {
    const [novo, setNovo] = React.useState('');
    const adicionar = () => {
        const texto = novo.trim();
        if (!texto || valor.includes(texto)) return;
        onChange([...valor, texto]);
        setNovo('');
    };
    return (
        <div className="space-y-2">
            <div className="flex flex-wrap gap-2">
                {valor.map((item) => (
                    <span key={item} className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-700 dark:bg-slate-800 dark:text-slate-200">
                        {item}
                        <button type="button" onClick={() => onChange(valor.filter((v) => v !== item))} aria-label={`Remover ${item}`} className="opacity-60 hover:opacity-100">
                            <TrashIcon className="h-3.5 w-3.5" />
                        </button>
                    </span>
                ))}
            </div>
            {(!maxItems || valor.length < maxItems) && (
                <div className="flex gap-2">
                    <input id={id} list={`${id}-sugestoes`} value={novo} onChange={(e) => setNovo(e.target.value)}
                        onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); adicionar(); } }}
                        className={controlClass} placeholder="Nome técnico do parâmetro" maxLength={64} />
                    <datalist id={`${id}-sugestoes`}>{(sugestoes || []).map((s) => <option key={s} value={s} />)}</datalist>
                    <button type="button" className={secondaryButtonClass} onClick={adicionar}><PlusIcon className="h-4 w-4" /> Incluir</button>
                </div>
            )}
        </div>
    );
};

const ChaveValor = ({ valor = {}, onChange, schemaValor, sugestoes, maxProperties, id }) => {
    // Linhas locais: permitem linhas ainda sem nome; só as nomeadas vão para os parâmetros.
    const [linhas, setLinhas] = React.useState(() => Object.entries(valor || {}));
    const numerico = schemaValor && (schemaValor.type === 'number' || schemaValor.type === 'integer'
        || (Array.isArray(schemaValor.anyOf) && schemaValor.anyOf.some((o) => o.type === 'number')));
    const publicar = (novas) => {
        setLinhas(novas);
        onChange(Object.fromEntries(novas.filter(([chave]) => chave)));
    };
    const atualizar = (indice, chave, novoValor) => publicar(linhas.map((linha, i) => (i === indice ? [chave, novoValor] : linha)));
    return (
        <div className="space-y-2">
            {linhas.map(([chave, item], indice) => (
                <div key={indice} className="grid grid-cols-1 gap-2 sm:grid-cols-[1fr_10rem_auto]">
                    <input list={`${id}-sugestoes`} value={chave} maxLength={64} placeholder="Parâmetro"
                        onChange={(e) => atualizar(indice, e.target.value.trim(), item)}
                        className={`${controlClass} ${chave && !RE_IDENTIFICADOR.test(chave) ? 'border-rose-400' : ''}`} />
                    <input value={item ?? ''} placeholder="Valor" inputMode={numerico ? 'decimal' : 'text'} maxLength={60}
                        onChange={(e) => atualizar(indice, chave, numerico ? converterNumero(e.target.value) : e.target.value)}
                        className={controlClass} />
                    <button type="button" className={secondaryButtonClass} aria-label="Remover linha"
                        onClick={() => publicar(linhas.filter((_, i) => i !== indice))}>
                        <TrashIcon className="h-4 w-4" />
                    </button>
                </div>
            ))}
            <datalist id={`${id}-sugestoes`}>{(sugestoes || []).map((s) => <option key={s} value={s} />)}</datalist>
            {(!maxProperties || linhas.length < maxProperties) && (
                <button type="button" className={secondaryButtonClass} onClick={() => setLinhas([...linhas, ['', '']])}>
                    <PlusIcon className="h-4 w-4" /> Adicionar
                </button>
            )}
        </div>
    );
};

const Campo = ({ nome, schema: bruto, valor, onChange, obrigatorio, contexto, erro }) => {
    const schema = simplificar(bruto);
    const id = `param-${nome}`;
    const rotulo = rotuloCampo(nome, schema);
    let controle;

    if (nome === 'templateId' && contexto.modelos) {
        controle = (
            <select id={id} value={valor || ''} onChange={(e) => onChange(e.target.value || null)} className={controlClass}>
                <option value="">Sem modelo (informar valores esperados)</option>
                {contexto.modelos.filter((m) => m.ativo).map((m) => (
                    <option key={m.id} value={m.id}>{m.nome} — versão {m.versao}</option>
                ))}
            </select>
        );
    } else if (Array.isArray(schema.enum)) {
        controle = (
            <select id={id} value={valor ?? ''} onChange={(e) => onChange(e.target.value)} className={controlClass}>
                <option value="">Selecione</option>
                {schema.enum.map((opcao) => <option key={String(opcao)} value={opcao}>{String(opcao)}</option>)}
            </select>
        );
    } else if (schema.type === 'string' && schema.pattern === RE_MES) {
        controle = <input id={id} type="month" value={valor || ''} onChange={(e) => onChange(e.target.value)} className={controlClass} />;
    } else if (schema.type === 'number' || schema.type === 'integer') {
        controle = (
            <input id={id} type="number" value={valor ?? ''} min={schema.minimum} max={schema.maximum}
                step={schema.type === 'integer' ? 1 : 'any'} onChange={(e) => onChange(converterNumero(e.target.value))} className={controlClass} />
        );
    } else if (schema.type === 'boolean') {
        controle = (
            <label className="inline-flex items-center gap-2 text-sm">
                <input id={id} type="checkbox" checked={Boolean(valor)} onChange={(e) => onChange(e.target.checked)} /> Sim
            </label>
        );
    } else if (schema.type === 'array') {
        controle = <ListaTextos id={id} valor={valor} onChange={onChange} sugestoes={contexto.sugestoes} maxItems={schema.maxItems} />;
    } else if (schema.type === 'object') {
        const valorSchema = typeof schema.additionalProperties === 'object' ? schema.additionalProperties : null;
        controle = (
            <ChaveValor id={id} valor={valor} onChange={onChange} schemaValor={valorSchema}
                sugestoes={contexto.sugestoes} maxProperties={schema.maxProperties} />
        );
    } else {
        controle = (
            <input id={id} value={valor ?? ''} maxLength={Math.min(schema.maxLength || 200, 200)}
                onChange={(e) => onChange(e.target.value)} className={controlClass} />
        );
    }

    return (
        <div>
            <label htmlFor={id} className={labelClass}>
                {rotulo}{obrigatorio ? ' *' : ''}
                {rotulo !== nome && <span className="ml-1 font-normal text-gray-400">({nome})</span>}
            </label>
            {controle}
            {schema.description && <p className="mt-1 text-xs text-gray-500 dark:text-gray-400">{schema.description}</p>}
            {erro && <p className="mt-1 text-xs font-medium text-rose-600 dark:text-rose-400">{erro}</p>}
        </div>
    );
};

const FormularioSchema = ({ schema, valores, onChange, contexto = {}, erros = {} }) => {
    const propriedades = Object.entries(schema?.properties || {});
    const obrigatorios = new Set(schema?.required || []);
    if (!propriedades.length) {
        return <p className="text-sm text-gray-500 dark:text-gray-400">Esta automação não tem parâmetros.</p>;
    }
    return (
        <div className="grid gap-4">
            {propriedades.map(([nome, propriedade]) => (
                <Campo key={nome} nome={nome} schema={propriedade} valor={valores[nome]} obrigatorio={obrigatorios.has(nome)}
                    contexto={contexto} erro={erros[nome]}
                    onChange={(novo) => onChange({ ...valores, [nome]: novo })} />
            ))}
        </div>
    );
};

export default FormularioSchema;
