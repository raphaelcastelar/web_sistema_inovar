import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { createPortal } from 'react-dom';
import {
  ArrowPathIcon, ArrowRightIcon, BuildingOffice2Icon, CalendarDaysIcon,
  CheckCircleIcon, ClockIcon, ExclamationTriangleIcon, LockClosedIcon,
  PencilSquareIcon, PlusIcon, XMarkIcon,
} from '@heroicons/react/24/outline';
import axiosInstance from '../api/axiosInstance';
import './InicioOverview.css';
import './OperationalScale.css';
import './OperationalLoading.css';

const STATES = { a_fazer: 'A fazer', em_andamento: 'Em andamento', aguardando_terceiros: 'Aguardando terceiros', concluida: 'Concluída', cancelada: 'Cancelada' };
const PRIORITIES = { urgente: 'Urgente', alta: 'Alta', normal: 'Normal', baixa: 'Baixa' };
const EMPTY_FORM = { titulo: '', descricao: '', tipo: 'tarefa', empresaId: '', responsavelId: '', dataPlanejada: '', prazo: '', inicio: '', termino: '', duracaoEstimada: '', prioridade: 'normal', estado: 'a_fazer', privada: false, frequencia: 'nenhuma' };
const EMPTY_CONTEXT = { usuario: { id: null, nome: '', papel: '', acesso: '' }, usuarios: [], empresas: [] };
const dateKey = (date = new Date()) => [date.getFullYear(), String(date.getMonth() + 1).padStart(2, '0'), String(date.getDate()).padStart(2, '0')].join('-');
const formatDate = (value) => value ? value.slice(0, 10).split('-').reverse().join('/') : 'Sem data';
const formatTime = (value) => value?.slice(11, 16) || '--:--';
export const isAdmin = (user) => user?.papel === 'admin' || user?.acesso === 'administrador';
const activityName = (activity) => activity?.mascarada ? 'Atividade privada' : activity?.titulo || 'Atividade sem título';
const errorMessage = (error, fallback) => {
  const data = error?.response?.data;
  if (typeof data === 'string') return data;
  if (data?.detail) return data.detail;
  if (data && typeof data === 'object') {
    const first = Object.values(data).flat().find(Boolean);
    if (first) return String(first);
  }
  return fallback;
};

function Status({ state }) { return <span className={`io-status io-status--${state}`}>{STATES[state] || state}</span>; }
function Priority({ priority }) { return <span className={`io-priority io-priority--${priority}`}><i />{PRIORITIES[priority] || 'Normal'}</span>; }

function SummaryCard({ icon: Icon, title, value, detail, badge, warning, onClick, loading }) {
  return <button type="button" className={`io-summary ${warning ? 'io-summary--warning' : ''}`} onClick={onClick} disabled={loading}>
    <span className="io-summary__head"><span className="io-summary__icon"><Icon /></span><span>{title}</span>{badge && <b>{badge}</b>}</span>
    {loading ? <><strong className="io-skeleton io-skeleton--number" aria-hidden="true" /><small className="io-skeleton io-skeleton--text" aria-hidden="true" /></> : <><strong>{value}</strong><small>{detail}</small></>}<span className="io-summary__line"><i /></span>
  </button>;
}

export function ActivityForm({ activity, initial, context, saving, blocks, onClose, onSave, onCreateBlock, onUpdateBlock, onDeleteBlock }) {
  const [form, setForm] = useState(() => ({ ...EMPTY_FORM, ...(activity || initial || {}), empresaId: activity?.empresaId || initial?.empresaId || '', responsavelId: activity?.responsavelId || initial?.responsavelId || context.usuario.id, inicio: activity?.inicio?.slice(0, 16) || initial?.inicio || '', termino: activity?.termino?.slice(0, 16) || initial?.termino || '', privada: Boolean(activity?.privada) }));
  const [error, setError] = useState('');
  const [blockForm, setBlockForm] = useState({ inicio: '', termino: '' });
  const users = isAdmin(context.usuario) ? context.usuarios : context.usuarios.filter((user) => user.id === context.usuario.id);
  const isAutomatic = activity?.origem === 'automatica';
  const change = (key, value) => setForm((current) => ({ ...current, [key]: value }));
  useEffect(() => { const close = (event) => event.key === 'Escape' && !saving && onClose(); window.addEventListener('keydown', close); return () => window.removeEventListener('keydown', close); }, [onClose, saving]);
  const submit = async (event) => {
    event.preventDefault(); setError('');
    if (!form.titulo.trim()) return setError('Informe um título.');
    if (form.tipo === 'tarefa' && !form.dataPlanejada) return setError('Informe a data planejada.');
    if (form.tipo === 'compromisso' && (!form.inicio || !form.termino || form.termino <= form.inicio)) return setError('Informe um período válido para o compromisso.');
    if (!isAutomatic && form.prazo && form.dataPlanejada && form.prazo < form.dataPlanejada) return setError('O prazo deve ser igual ou posterior à data planejada.');
    try {
      const payload = { ...form, titulo: form.titulo.trim(), descricao: form.descricao.trim(), empresaId: form.empresaId || null, responsavelId: form.responsavelId || null, dataPlanejada: form.tipo === 'tarefa' ? form.dataPlanejada : null, prazo: form.tipo === 'tarefa' ? form.prazo || null : null, inicio: form.tipo === 'compromisso' ? form.inicio : null, termino: form.tipo === 'compromisso' ? form.termino : null, duracaoEstimada: form.duracaoEstimada ? Number(form.duracaoEstimada) : null, frequencia: form.tipo === 'tarefa' ? form.frequencia : 'nenhuma' };
      await onSave(isAutomatic ? {
        responsavelId: payload.responsavelId,
        dataPlanejada: payload.dataPlanejada,
        duracaoEstimada: payload.duracaoEstimada,
        prioridade: payload.prioridade,
        estado: payload.estado,
      } : payload);
    }
    catch (err) { setError(errorMessage(err, 'Não foi possível salvar a atividade.')); }
  };
  return createPortal(<div className="io-overlay" onMouseDown={(event) => event.target === event.currentTarget && !saving && onClose()}>
    <section className="io-modal" role="dialog" aria-modal="true" aria-labelledby="io-form-title"><header><div><span>{activity ? 'Editar atividade' : 'Planejamento'}</span><h2 id="io-form-title">{activity ? 'Editar atividade' : 'Nova atividade'}</h2></div><button type="button" onClick={onClose} disabled={saving} aria-label="Fechar"><XMarkIcon /></button></header>
      <form onSubmit={submit}><div className="io-form-scroll">{error && <p className="io-error">{String(error)}</p>}<div className="io-form-grid">
        {isAutomatic && <p className="wide io-error">Esta tarefa foi gerada pelo cadastro da empresa. Obrigação, empresa, competência e prazo permanecem protegidos.</p>}
        <label className="wide"><span>Título *</span><input autoFocus={!isAutomatic} disabled={isAutomatic} value={form.titulo} onChange={(e) => change('titulo', e.target.value)} /></label>
        <label><span>Tipo</span><select value={form.tipo} disabled={isAutomatic} onChange={(e) => change('tipo', e.target.value)}><option value="tarefa">Tarefa</option><option value="compromisso">Compromisso</option></select></label>
        <label><span>Responsável</span><select value={form.responsavelId} onChange={(e) => change('responsavelId', Number(e.target.value) || '')}><option value="">Sem responsável</option>{users.map((user) => <option key={user.id} value={user.id}>{user.nome}</option>)}</select></label>
        <label className="wide"><span>Descrição</span><textarea rows="3" disabled={isAutomatic} value={form.descricao} onChange={(e) => change('descricao', e.target.value)} /></label>
        <label><span>Empresa</span><select value={form.empresaId} disabled={isAutomatic} onChange={(e) => change('empresaId', Number(e.target.value) || '')}><option value="">Sem empresa</option>{context.empresas.map((company) => <option key={company.id} value={company.id}>{company.nome}</option>)}</select></label>
        <label><span>Prioridade</span><select value={form.prioridade} onChange={(e) => change('prioridade', e.target.value)}>{Object.entries(PRIORITIES).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></label>
        <fieldset className="wide io-status-field">
          <legend>Estado</legend>
          <div className="io-status-picker" role="radiogroup" aria-label="Estado da atividade">
            {Object.entries(STATES).map(([key, label]) => (
              <button
                key={key}
                type="button"
                role="radio"
                aria-checked={form.estado === key}
                className={form.estado === key ? 'active' : ''}
                data-state={key}
                onClick={() => change('estado', key)}
              >
                <i aria-hidden="true" />
                <span>{label}</span>
                {form.estado === key && <CheckCircleIcon aria-hidden="true" />}
              </button>
            ))}
          </div>
        </fieldset>
        <label><span>Privacidade</span><select value={form.privada ? 'private' : 'team'} disabled={isAutomatic || (activity && activity.responsavelId !== context.usuario.id)} onChange={(e) => change('privada', e.target.value === 'private')}><option value="team">Pública</option><option value="private">Privada</option></select></label>
        {form.tipo === 'tarefa' ? <><label><span>Data planejada *</span><input type="date" value={form.dataPlanejada || ''} onChange={(e) => change('dataPlanejada', e.target.value)} /></label><label><span>Prazo</span><input type="date" value={form.prazo || ''} disabled={isAutomatic} onChange={(e) => change('prazo', e.target.value)} /></label><label><span>Duração estimada (min)</span><input type="number" min="1" value={form.duracaoEstimada || ''} onChange={(e) => change('duracaoEstimada', e.target.value)} /></label><label><span>Frequência</span><select value={form.frequencia} disabled={isAutomatic || Boolean(activity?.recorrenciaOrigemId)} onChange={(e) => change('frequencia', e.target.value)}><option value="nenhuma">Não repetir</option><option value="diaria">Diária</option><option value="dias_uteis">Dias úteis</option><option value="semanal">Semanal</option><option value="mensal">Mensal</option></select></label></> : <><label><span>Início *</span><input type="datetime-local" value={form.inicio} onChange={(e) => change('inicio', e.target.value)} /></label><label><span>Término *</span><input type="datetime-local" value={form.termino} onChange={(e) => change('termino', e.target.value)} /></label></>}
      </div>{activity && <section className="io-blocks"><div><div><h3>Blocos de execução</h3><p>Reserve períodos de trabalho para esta atividade.</p></div><span>{blocks.length} bloco(s)</span></div><div className="io-block-form"><input aria-label="Início do bloco" type="datetime-local" value={blockForm.inicio} onChange={(e) => setBlockForm({ ...blockForm, inicio: e.target.value })} /><input aria-label="Término do bloco" type="datetime-local" value={blockForm.termino} onChange={(e) => setBlockForm({ ...blockForm, termino: e.target.value })} /><button type="button" onClick={async () => { if (!blockForm.inicio || blockForm.termino <= blockForm.inicio) return setError('Informe um período válido para o bloco.'); await onCreateBlock(blockForm); setBlockForm({ inicio: '', termino: '' }); }}>Reservar</button></div>{blocks.map((block) => <div className="io-block" key={block.id}><span>{formatDate(block.inicio)} · {formatTime(block.inicio)}–{formatTime(block.termino)}</span><span><button type="button" onClick={() => { const inicio = window.prompt('Novo início (AAAA-MM-DDTHH:MM)', block.inicio.slice(0, 16)); const termino = inicio && window.prompt('Novo término (AAAA-MM-DDTHH:MM)', block.termino.slice(0, 16)); if (inicio && termino) onUpdateBlock(block.id, { inicio, termino }); }}>Editar</button><button type="button" onClick={() => onDeleteBlock(block.id)}>Excluir</button></span></div>)}</section>}</div><footer><button type="button" className="secondary" onClick={onClose} disabled={saving}>Cancelar</button><button type="submit" className="primary" disabled={saving}>{saving ? 'Salvando...' : 'Salvar atividade'}</button></footer></form>
    </section></div>, document.body);
}

/* Ação "Executar automação": abre o pedido já com a empresa e a tarefa vinculadas.
   A tarefa nunca é concluída automaticamente pela automação. */
function AutomacoesDaTarefa({ activity }) {
  const [permissoes, setPermissoes] = useState([]);
  const [automacoes, setAutomacoes] = useState([]);
  useEffect(() => {
    if (!activity.id || activity.mascarada) return undefined;
    let ativo = true;
    axiosInstance.get('/api/automacoes/permissoes/').then(({ data }) => {
      if (!ativo) return;
      const lista = data?.permissoes || [];
      setPermissoes(lista);
      if (lista.includes('visualizar_automacoes')) {
        axiosInstance.get('/api/automacoes/solicitacoes/', { params: { atividade: activity.id, page_size: 5 } })
          .then((resposta) => ativo && setAutomacoes(resposta.data?.results || [])).catch(() => {});
      }
    }).catch(() => {});
    return () => { ativo = false; };
  }, [activity.id, activity.mascarada]);
  const podeSolicitar = permissoes.includes('solicitar_leitura') || permissoes.includes('solicitar_escrita');
  if (!activity.empresaId || activity.mascarada || (!podeSolicitar && !automacoes.length)) return null;
  const destino = `/automacoes/nova?empresa=${activity.empresaId}&atividade=${activity.id}`;
  // Navegação do SPA sem depender do roteador aqui (o BrowserRouter escuta o popstate).
  const Destino = ({ to, children }) => <a href={to} onClick={(event) => { if (event.metaKey || event.ctrlKey) return; event.preventDefault(); window.history.pushState({}, '', to); window.dispatchEvent(new PopStateEvent('popstate')); }}>{children}</a>;
  return <div className="io-details__automacoes"><dt>Automações</dt>{automacoes.map((item) => <dd key={item.id}><Destino to={`/automacoes/tarefas/${item.id}`}>{item.titulo}</Destino> · {item.status_rotulo}</dd>)}{podeSolicitar && <dd><Destino to={destino}>Executar automação</Destino></dd>}</div>;
}

export function Details({ activity, context, canEdit, onClose, onEdit }) {
  const company = context.empresas.find((item) => item.id === activity.empresaId);
  return <div className="io-overlay io-overlay--side" onMouseDown={(event) => event.target === event.currentTarget && onClose()}><aside className="io-details"><header><div><span>{activity.origem === 'automatica' ? 'Tarefa automática' : activity.tipo === 'compromisso' ? 'Compromisso' : 'Tarefa'}</span><h2>Detalhes da atividade</h2></div><button onClick={onClose} aria-label="Fechar"><XMarkIcon /></button></header><div className="io-details__body"><div className="io-details__title"><h3>{activityName(activity)}</h3>{activity.privada && <LockClosedIcon />}</div>{activity.mascarada ? <p>Os detalhes desta atividade são privados. O período permanece visível para indicar que o funcionário está ocupado.</p> : activity.descricao && <p>{activity.descricao}</p>}<dl><div><dt>Responsável</dt><dd>{activity.responsavelNome || 'Sem responsável'}</dd></div><div><dt>Data</dt><dd>{activity.tipo === 'compromisso' ? `${formatDate(activity.inicio)} · ${formatTime(activity.inicio)}–${formatTime(activity.termino)}` : formatDate(activity.dataPlanejada)}</dd></div>{!activity.mascarada && <><div><dt>Empresa</dt><dd>{company?.nome || 'Sem empresa'}</dd></div>{activity.competencia && <div><dt>Competência</dt><dd>{activity.competencia}</dd></div>}<div><dt>Prazo</dt><dd>{formatDate(activity.prazo)}</dd></div><div><dt>Prioridade</dt><dd>{PRIORITIES[activity.prioridade]}</dd></div><div><dt>Estado</dt><dd>{STATES[activity.estado]}</dd></div></>}</dl><AutomacoesDaTarefa activity={activity} /></div><footer><button className="secondary" onClick={onClose}>Fechar</button>{canEdit && !activity.mascarada && <button className="primary" onClick={onEdit}><PencilSquareIcon /> Editar</button>}</footer></aside></div>;
}

function ActivityList({ title, items, empty, onOpen, loading }) {
  return <section className="io-panel io-list"><header><h2>{title}</h2>{loading ? <b className="io-skeleton io-skeleton--badge" aria-hidden="true" /> : <b>{items.length}</b>}</header>{loading ? <div className="io-list-skeleton" aria-hidden="true">{[0, 1, 2].map((item) => <span key={item}><i /><span><b /><small /></span><em /></span>)}</div> : items.length ? <div>{items.slice(0, 8).map((item) => <button key={item.id} onClick={() => onOpen(item)}><i className={`priority-${item.prioridade}`} /><span><strong>{activityName(item)}</strong><small>{item.prazo ? `Prazo ${formatDate(item.prazo)}` : item.responsavelNome || 'Sem responsável'}</small></span><Status state={item.estado} /></button>)}</div> : <p className="io-list__empty">{empty}</p>}</section>;
}

export default function InicioOverview() {
  const [context, setContext] = useState(null), [activities, setActivities] = useState([]), [loading, setLoading] = useState(true), [error, setError] = useState('');
  const [selectedDate, setSelectedDate] = useState(dateKey()), [employeeId, setEmployeeId] = useState('mine'), [taskFilter, setTaskFilter] = useState('all'), [attention, setAttention] = useState('');
  const [modal, setModal] = useState(null), [details, setDetails] = useState(null), [saving, setSaving] = useState(false), [blocks, setBlocks] = useState([]);
  const load = useCallback(async () => { setLoading(true); setError(''); try { const [contextResponse, activitiesResponse] = await Promise.all([axiosInstance.get('/api/atividades/contexto/'), axiosInstance.get('/api/atividades/')]); setContext(contextResponse.data); setActivities(activitiesResponse.data); } catch (err) { setError(err.response?.data?.detail || 'Não foi possível carregar a página inicial.'); } finally { setLoading(false); } }, []);
  useEffect(() => { load(); }, [load]);
  const pageContext = context || EMPTY_CONTEXT;
  const selectedEmployee = employeeId === 'team' ? null : Number(employeeId === 'mine' ? context?.usuario.id : employeeId);
  const visible = useMemo(() => selectedEmployee ? activities.filter((item) => item.responsavelId === selectedEmployee) : activities, [activities, selectedEmployee]);
  const dayTasks = visible.filter((item) => item.tipo === 'tarefa' && item.estado !== 'cancelada' && (item.dataPlanejada?.slice(0, 10) === selectedDate || (item.dataPlanejada?.slice(0, 10) < selectedDate && !['concluida', 'cancelada'].includes(item.estado) && (!item.prazo || item.prazo >= selectedDate))));
  const commitments = visible.filter((item) => item.tipo === 'compromisso' && item.estado !== 'cancelada' && item.inicio?.slice(0, 10) <= selectedDate && item.termino?.slice(0, 10) >= selectedDate).sort((a, b) => a.inicio.localeCompare(b.inicio));
  const late = visible.filter((item) => item.tipo === 'tarefa' && !['concluida', 'cancelada'].includes(item.estado) && item.prazo && item.prazo < selectedDate).sort((a, b) => a.prazo.localeCompare(b.prazo));
  const upcoming = visible.filter((item) => item.tipo === 'tarefa' && !['concluida', 'cancelada'].includes(item.estado) && item.prazo > selectedDate).sort((a, b) => a.prazo.localeCompare(b.prazo));
  const completed = dayTasks.filter((item) => item.estado === 'concluida').length;
  const nextSeven = upcoming.filter((item) => item.prazo <= dateKey(new Date(new Date(`${selectedDate}T12:00:00`).getTime() + 7 * 86400000)));
  const unassigned = visible.filter((item) => !item.responsavelId && !['concluida', 'cancelada'].includes(item.estado));
  const waiting = visible.filter((item) => item.estado === 'aguardando_terceiros');
  const focus = commitments.find((item) => item.estado !== 'concluida') || commitments[0];
  const allocated = commitments.reduce((sum, item) => sum + Math.max(0, (new Date(item.termino) - new Date(item.inicio)) / 60000), 0);
  const concludedMinutes = commitments.filter((item) => item.estado === 'concluida').reduce((sum, item) => sum + Math.max(0, (new Date(item.termino) - new Date(item.inicio)) / 60000), 0);
  const rows = dayTasks.filter((item) => taskFilter === 'all' || item.estado === taskFilter);
  const patchActivity = async (id, payload) => { const previous = activities; setActivities((current) => current.map((item) => item.id === id ? { ...item, ...payload } : item)); try { const { data } = await axiosInstance.patch(`/api/atividades/${id}/`, payload); setActivities((current) => current.map((item) => item.id === id ? data : item)); } catch (err) { setActivities(previous); setError(err.response?.data?.detail || 'Não foi possível atualizar a atividade.'); } };
  const openEdit = async (activity) => { setDetails(null); setBlocks([]); if (activity?.id) { try { setBlocks((await axiosInstance.get(`/api/atividades/${activity.id}/blocos/`)).data); } catch {} } setModal({ activity }); };
  const saveActivity = async (payload) => { setSaving(true); try { if (modal.activity) await axiosInstance.patch(`/api/atividades/${modal.activity.id}/`, payload); else await axiosInstance.post('/api/atividades/', payload); setActivities((await axiosInstance.get('/api/atividades/')).data); setModal(null); } finally { setSaving(false); } };
  const createBlock = async (payload) => { const { data } = await axiosInstance.post(`/api/atividades/${modal.activity.id}/blocos/`, payload); setBlocks((current) => [...current, data]); };
  const updateBlock = async (id, payload) => { const { data } = await axiosInstance.patch(`/api/blocos-execucao/${id}/`, payload); setBlocks((current) => current.map((item) => item.id === id ? data : item)); };
  const deleteBlock = async (id) => { await axiosInstance.delete(`/api/blocos-execucao/${id}/`); setBlocks((current) => current.filter((item) => item.id !== id)); };
  const scrollTo = (id) => document.getElementById(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  const teamView = isAdmin(pageContext.usuario) && employeeId === 'team';

  return <div className={`io-page ${loading ? 'is-loading' : ''}`} aria-busy={loading}><header className="io-hero"><div><span className="io-hero__icon"><CalendarDaysIcon /></span><div><p>{teamView ? 'Visão da equipe' : context ? `Olá, ${pageContext.usuario.nome.split(' ')[0]}!` : 'Sua rotina'}</p><h1>{teamView ? 'Acompanhe o trabalho do escritório' : 'Organize o seu dia'}</h1></div></div><div className="io-hero__actions"><time>{new Intl.DateTimeFormat('pt-BR', { weekday: 'long', day: '2-digit', month: 'long', year: 'numeric' }).format(new Date(`${selectedDate}T12:00:00`))}</time><button disabled={!context || loading} onClick={() => setModal({ initial: { tipo: 'tarefa', dataPlanejada: selectedDate } })}><PlusIcon /> Nova atividade</button></div></header>
    <div className="io-filters">{isAdmin(pageContext.usuario) && <label><span>Funcionário</span><select value={employeeId} onChange={(e) => setEmployeeId(e.target.value)}><option value="mine">Minhas atividades</option><option value="team">Toda a equipe</option>{pageContext.usuarios.filter((user) => user.id !== pageContext.usuario.id).map((user) => <option key={user.id} value={user.id}>{user.nome}</option>)}</select></label>}<label><span>Data de análise</span><input type="date" value={selectedDate} onChange={(e) => setSelectedDate(e.target.value)} /></label><button onClick={() => setSelectedDate(dateKey())}>Hoje</button><button className="icon" onClick={load} aria-label="Atualizar"><ArrowPathIcon className={loading ? 'animate-spin' : ''} /></button></div>
    {error && <div className="io-alert">{error}<button onClick={context ? () => setError('') : load}>{context ? <XMarkIcon /> : 'Tentar novamente'}</button></div>}
    <section className="io-summaries"><SummaryCard loading={loading} icon={CheckCircleIcon} title="Tarefas do dia" value={dayTasks.length} detail="Previstas e pendentes" onClick={() => scrollTo('io-tasks')} /><SummaryCard loading={loading} icon={CheckCircleIcon} title="Tarefas executadas" value={`${completed}/${dayTasks.length}`} detail="Concluídas no dia" badge={!loading && `${dayTasks.length ? Math.round(completed / dayTasks.length * 100) : 0}%`} onClick={() => scrollTo('io-tasks')} /><SummaryCard loading={loading} icon={ClockIcon} title="Compromissos" value={commitments.length} detail="Na agenda do dia" onClick={() => scrollTo('io-agenda')} /><SummaryCard loading={loading} icon={ExclamationTriangleIcon} title="Tarefas atrasadas" value={late.length} detail="Com prazo vencido" badge={!loading && (late.length ? 'Pendente' : 'Em dia')} warning={late.length > 0} onClick={() => scrollTo('io-pending')} /><SummaryCard loading={loading} icon={BuildingOffice2Icon} title="Carteira" value={pageContext.empresas.length} detail="Empresas disponíveis" onClick={() => window.location.assign('/carteira-empresas')} /></section>
    {(loading || isAdmin(pageContext.usuario)) && <section className="io-attention"><div><h2>Pontos de atenção</h2><p>Conforme o funcionário e a data selecionados.</p></div><div className="io-attention__cards">{[['due', 'Vencem em até 7 dias', nextSeven], ['owner', 'Sem responsável', unassigned], ['waiting', 'Aguardando terceiros', waiting]].map(([key, label, items]) => <button key={key} disabled={loading} className={attention === key ? 'active' : ''} onClick={() => setAttention(attention === key ? '' : key)}><span>{label}</span>{loading ? <strong className="io-skeleton io-skeleton--attention" aria-hidden="true" /> : <strong>{items.length}</strong>}</button>)}</div>{attention && <div className="io-attention__list">{({ due: nextSeven, owner: unassigned, waiting })[attention].slice(0, 8).map((item) => <button key={item.id} onClick={() => setDetails(item)}><span><strong>{activityName(item)}</strong><small>{item.empresaNome || item.responsavelNome || 'Atividade interna'}</small></span><ArrowRightIcon /></button>)}</div>}</section>}
    <section className="io-panel io-tasks" id="io-tasks"><header><div><span className="io-dot" /><div><h2>{teamView ? 'Lista de tarefas do dia' : 'Minhas tarefas do dia'} {loading ? <b className="io-skeleton io-skeleton--task-count" aria-hidden="true" /> : <b>{rows.length} tarefas</b>}</h2><p>Tarefas planejadas e pendências trazidas de dias anteriores.</p></div></div><select value={taskFilter} onChange={(e) => setTaskFilter(e.target.value)}><option value="all">Todas</option>{Object.entries(STATES).filter(([key]) => key !== 'cancelada').map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></header><div className="io-table"><table><thead><tr><th>Tarefa</th><th>Início</th><th>Prazo</th><th>Prioridade</th><th>Status</th><th>Privacidade</th><th>Finalizado</th><th /></tr></thead><tbody>{rows.map((item) => <tr key={item.id} className={item.estado === 'concluida' ? 'completed' : ''}><td><button className="io-task-link" onClick={() => setDetails(item)}>{activityName(item)}</button><small>{item.mascarada ? 'Detalhes privados' : item.descricao || item.empresaNome || 'Atividade interna'}</small></td><td>{formatDate(item.dataPlanejada)}</td><td>{item.mascarada ? '—' : formatDate(item.prazo)}</td><td>{item.mascarada ? '—' : <Priority priority={item.prioridade} />}</td><td><Status state={item.estado} /></td><td><button className={`io-switch-label ${item.privada ? 'active' : ''}`} disabled={item.responsavelId !== pageContext.usuario.id || item.mascarada} onClick={() => patchActivity(item.id, { privada: !item.privada })}><span><i /></span>{item.privada ? 'Privada' : 'Pública'}</button></td><td><button className={`io-switch ${item.estado === 'concluida' ? 'active' : ''}`} disabled={item.mascarada} onClick={() => patchActivity(item.id, { estado: item.estado === 'concluida' ? 'a_fazer' : 'concluida' })}><i /></button></td><td><button className="io-row-action" onClick={() => setDetails(item)}><ArrowRightIcon /></button></td></tr>)}</tbody></table>{loading && <div className="io-table-skeleton" aria-hidden="true">{[0, 1, 2].map((item) => <span key={item}><b /><i /><i /><i /><em /></span>)}</div>}{!loading && !rows.length && <div className="io-empty"><CheckCircleIcon /><strong>Nenhuma tarefa para este dia</strong><p>Crie uma atividade ou selecione outra data.</p></div>}</div></section>
    <div className="io-pending" id="io-pending"><ActivityList loading={loading} title="Atrasadas" items={late} empty="Nenhuma tarefa atrasada." onOpen={setDetails} /><ActivityList loading={loading} title="Próximas entregas" items={upcoming.slice(0, 10)} empty="Nenhuma entrega futura." onOpen={setDetails} /></div>
    <div className="io-agenda-grid" id="io-agenda"><section className="io-panel io-agenda"><header><div><span className="io-dot" /><div><h2>Atividades do dia {loading ? <b className="io-skeleton io-skeleton--task-count" aria-hidden="true" /> : <b>{commitments.length} compromissos</b>}</h2><p>Visão de horários e compromissos.</p></div></div><button className="io-new" disabled={!context || loading} onClick={() => setModal({ initial: { tipo: 'compromisso', inicio: `${selectedDate}T09:00`, termino: `${selectedDate}T10:00` } })}><PlusIcon /> Nova atividade</button></header><div className={`io-timeline ${loading ? 'io-timeline--loading' : ''}`}>{Array.from({ length: 14 }, (_, i) => i + 7).map((hour) => <div className="io-hour" key={hour}><span>{String(hour).padStart(2, '0')}:00</span><i /></div>)}{commitments.map((item) => { const hour = Number(formatTime(item.inicio).slice(0, 2)) + Number(formatTime(item.inicio).slice(3)) / 60; const minutes = Math.max(30, (new Date(item.termino) - new Date(item.inicio)) / 60000); return <button key={item.id} className={`io-event io-event--${item.estado}`} style={{ top: Math.max(0, (hour - 7) * 58), height: Math.max(34, minutes / 60 * 58) }} onClick={() => setDetails(item)}><small>{formatTime(item.inicio)}–{formatTime(item.termino)}</small><strong>{activityName(item)}</strong></button>; })}{!loading && !commitments.length && <p className="io-timeline-empty">Nenhum compromisso agendado.</p>}</div></section><aside className={`io-focus ${loading ? 'io-focus--loading' : ''}`}><p><span className="io-dot" /> Painel de foco</p><section>{loading ? <div className="io-focus-skeleton" aria-hidden="true"><i /><b /><span /><span /></div> : focus ? <><span>{focus.estado === 'em_andamento' ? 'Em andamento' : 'Próximo compromisso'}</span><h2>{activityName(focus)}</h2><p>{focus.descricao || 'Confira os detalhes e prepare-se para o próximo compromisso.'}</p><footer><strong>{formatTime(focus.inicio)}–{formatTime(focus.termino)}</strong><button onClick={() => focus.estado === 'em_andamento' ? setDetails(focus) : patchActivity(focus.id, { estado: 'em_andamento' })}>{focus.estado === 'em_andamento' ? 'Abrir atividade' : 'Iniciar atividade'}</button></footer></> : <><h2>Seu próximo compromisso aparece aqui</h2><p>Nenhum compromisso nesta data.</p></>}</section><section className="io-load"><div><h3>Resumo de carga horária</h3>{loading ? <strong className="io-skeleton io-skeleton--load" aria-hidden="true" /> : <strong>{Math.round(allocated / 60)}h alocadas</strong>}</div><span><i style={{ width: `${loading ? 35 : allocated ? concludedMinutes / allocated * 100 : 0}%` }} /></span><p>{loading ? 'Atualizando a distribuição do dia' : `${Math.round(concludedMinutes / 60)}h concluídas de ${Math.round(allocated / 60)}h em compromissos.`}</p></section></aside></div>
    {teamView && <section className="io-panel io-team"><header><div><span className="io-dot" /><div><p>Equipe</p><h2>Distribuição do dia</h2></div></div><b>{pageContext.usuarios.length} pessoas</b></header><div>{pageContext.usuarios.map((user) => { const count = activities.filter((item) => item.responsavelId === user.id && (item.dataPlanejada?.slice(0, 10) === selectedDate || item.inicio?.slice(0, 10) === selectedDate)).length; return <button key={user.id} onClick={() => setEmployeeId(String(user.id))}><span>{user.nome.charAt(0).toUpperCase()}</span><div><strong>{user.nome}</strong><small>{count} atividades no dia</small></div></button>; })}</div></section>}
    {modal && context && <ActivityForm activity={modal.activity} initial={modal.initial} context={context} saving={saving} blocks={blocks} onClose={() => setModal(null)} onSave={saveActivity} onCreateBlock={createBlock} onUpdateBlock={updateBlock} onDeleteBlock={deleteBlock} />}
    {details && context && <Details activity={details} context={context} canEdit={details.responsavelId === context.usuario.id || (isAdmin(context.usuario) && !details.privada)} onClose={() => setDetails(null)} onEdit={() => openEdit(details)} />}
  </div>;
}
