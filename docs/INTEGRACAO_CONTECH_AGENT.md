# Integração com o Contech Agent (Automações no Domínio)

O funcionário pede, acompanha e aprova automações na Escrita Fiscal do Domínio pelo próprio Inovar.
Ele não instala nada e não precisa deixar o computador ligado. A execução acontece no Contech Agent:
uma aplicação separada, na mesma Droplet, que este repositório **não** altera.

Situação em 03/12/2026: o módulo está implementado e testado com o Contech **simulado**. O uso real depende das pendências da seção 12.

## 1. Fluxo

```
Frontend Inovar ──► Backend Inovar (/api/automacoes/) ──► Contech Agent (http://127.0.0.1:8010/api/v1)
                         ▲                                        │
                         └──── webhook assinado / polling ◄───────┘
```

- O frontend nunca chama o Contech e nunca vê a chave de API.
- O backend autentica o funcionário e valida as permissões, o acesso à empresa, o vínculo e os parâmetros. Depois registra o pedido local e só então chama `POST /jobs`.
- O Contech é a fonte da verdade do estado da tarefa. O Inovar guarda o necessário para histórico, isolamento e relatórios. Capturas de tela e logs técnicos ficam no Contech: o Inovar faz proxy das evidências.

## 2. Onde está no código

| Parte | Arquivo |
| --- | --- |
| Cliente REST (timeouts, erros, retentativa de GET, 429, disjuntor) | `sistema_inovar/automacoes/contech/cliente.py` |
| Regras: pedido, eventos, aprovações, notificações, reconciliação | `sistema_inovar/automacoes/servico.py` |
| Catálogo e disponibilidade | `sistema_inovar/automacoes/catalogo.py` |
| Validação dos parâmetros pelo schema do catálogo | `sistema_inovar/automacoes/esquema.py` |
| Estados e rótulos | `sistema_inovar/automacoes/estados.py` |
| Mensagens de erro ao funcionário | `sistema_inovar/automacoes/mensagens.py` |
| Webhook (assinatura, deduplicação) | `sistema_inovar/automacoes/webhook.py` |
| API interna | `sistema_inovar/automacoes/views.py`, `urls.py` |
| Permissões | `sistema_inovar/automacoes/permissoes.py` |
| Modelos e migração | `automacoes/models.py`, `automacoes/migrations/0001_initial.py` |
| Rotina periódica | `python manage.py automacoes_reconciliar` + `deploy/systemd/sistema-inovar-automacoes.{service,timer}` |
| Contrato versionado | `sistema_inovar/automacoes/contrato/openapi.json` (+ `LEIA-ME.md`) |
| Testes (Contech simulado) | `sistema_inovar/automacoes/tests/` |
| Telas | `frontend/src/components/automacoes/` (rota `/automacoes/*`, menu **Automações**) |
| Cadastro da empresa | bloco **Automações** no fim de `EmpresaForm.js` (só na edição) |
| Tarefas | "Executar automação" no painel de detalhes da tarefa (`InicioOverview.js`) |

### Tabelas

| Modelo | Para quê |
| --- | --- |
| `VinculoDominio` | Empresa do Inovar ↔ código no Domínio, CNPJ, situação e última confirmação. Não duplica o cadastro. |
| `SolicitacaoAutomacao` | Referência local de cada pedido. `referencia` (UUID) é o `externalReference` e a `Idempotency-Key`. Guarda o `jobId`, a empresa, a carteira (escritório), o solicitante, o tipo, os parâmetros, o status, o `writeState`, a maior `sequence` processada, as datas, o resumo e o resultado, e o `approvalId`/`proposalHash`/proposta. |
| `DecisaoAprovacao` | Quem aprovou ou rejeitou, quando, as alterações, o `approvalId` e o resultado. |
| `EventoWebhook` | Eventos recebidos, únicos por `X-Contech-Event-Id` (deduplicação). |
| `ConfiguracaoIntegracao` | Automações experimentais liberadas por um administrador e o cursor do feed de eventos. |
| `RegistroAuditoria` | Trilha das ações: pedir, aprovar, rejeitar, cancelar, ver evidência, configurar vínculo. |

## 3. Configuração (`sistema_inovar/sistema_inovar/.env`)

```text
CONTECH_AGENT_ENABLED=false                         # true liga o módulo
CONTECH_AGENT_BASE_URL=http://127.0.0.1:8010/api/v1
CONTECH_AGENT_API_KEY=                              # ctk_<id>_<segredo>, fornecida pela equipe Contech
CONTECH_AGENT_WEBHOOK_SECRET=                       # whsec_..., devolvido uma única vez no registro do webhook
CONTECH_AGENT_TIMEOUT=15                            # segundos, em toda chamada
CONTECH_AGENT_GET_RETRIES=2                         # retentativas automáticas, só em GET
CONTECH_AGENT_MAX_RETRY_AFTER=5                     # espera máxima honrando Retry-After de um 429
```

- A chave fica só no ambiente: nunca no banco, nos logs ou no frontend.
- Sem `ENABLED=true` e sem a chave, o Inovar não chama o Contech. A tela mostra "Integração aguardando liberação". O histórico e os vínculos continuam acessíveis.
- Sem `WEBHOOK_SECRET`, o endpoint do webhook responde 503. O módulo funciona só com a reconciliação (seção 7).

## 4. Implantação

1. `git pull` e `pip install -r requirements.txt` (nenhuma dependência nova).
2. `python manage.py migrate` (cria as tabelas de `automacoes`).
3. Preencher as variáveis da seção 3 e reiniciar o gunicorn.
4. Ligar a rotina:
   ```bash
   cp deploy/systemd/sistema-inovar-automacoes.{service,timer} /etc/systemd/system/
   systemctl daemon-reload && systemctl enable --now sistema-inovar-automacoes.timer
   ```
5. `npm run build` no frontend.
6. A página **Automações** é registrada sozinha no catálogo de páginas, na seção de menu "Automações". O acesso por cargo é ajustado em **Gerenciar páginas**.
7. Em **Automações › Configurações da integração**, cadastrar o código no Domínio das empresas que serão usadas.

## 5. Permissões

Ficam no mesmo modelo do Monitor Fiscal. Administradores (`is_staff`, superusuário ou cargo "admin") têm todas. Os cargos fiscal e contábil recebem as permissões marcadas como padrão. As demais são concedidas no admin do Django, em Usuários › Permissões, como `automacoes | solicitação de automação | …`.

| Código | O que permite | Padrão fiscal/contábil |
| --- | --- | --- |
| `visualizar_automacoes` | Ver o módulo, o histórico e os detalhes | sim |
| `solicitar_leitura` | Pedir automações de leitura | sim |
| `solicitar_escrita` | Pedir automações que alteram o Domínio | não |
| `aprovar_alteracoes` | Aprovar ou rejeitar propostas | não |
| `controlar_execucao` | Cancelar, pausar e retomar | não |
| `ver_evidencias` | Ver capturas de tela (proxy) | sim |
| `ver_custos` | Ver o custo estimado em USD | não |
| `configurar_integracao` | Configurar vínculos, ver a situação da integração e os detalhes técnicos | não |

Regras:
- O funcionário só opera as empresas de `empresas_gerenciadas`. A chave do Contech enxerga as tarefas de **todo** o Inovar, por isso toda consulta parte dos registros locais filtrados.
- Pedidos sem empresa (ex.: `DOMINIO_PROBE`) são visíveis ao solicitante e aos administradores.
- Ids recebidos do frontend (tarefa, evidência, empresa, tarefa interna) são conferidos contra o registro local visível ao usuário. Uma evidência só é servida se constar da lista de evidências daquela tarefa.
- Liberar automações experimentais é exclusivo de administradores.
- Detalhes técnicos (código de erro, `X-Correlation-Id`, `jobId`) só aparecem para administradores e para quem tem `configurar_integracao`.
- Cargo "cliente" não tem acesso.

O Inovar não tem uma entidade "escritório": o isolamento é por empresa atribuída ao funcionário. O campo `carteira` (Inovar ES, Inovar MG, Novva) é gravado em cada pedido para filtros e relatórios.

## 6. Webhook

**Endpoint no Inovar:** `POST /api/webhook/contech-agent/`. Segue o padrão dos webhooks do Banco do Brasil e do Inter.

**Validação** (`automacoes/webhook.py`):
1. `HMAC-SHA256(segredo, "<t>." + corpo bruto)` comparado com `v1` em tempo constante.
2. Recusa com 401 se `|agora − t| > 300 s`.
3. Deduplica por `X-Contech-Event-Id`, que deve ser igual ao `id` do corpo. Um evento repetido recebe 200 com `duplicado: true`.
4. Exige que o `jobId` exista localmente **e** que o `externalReference` seja a referência daquele registro. Se não for, o evento é gravado como "ignorado" e recebe 202, para o Contech não insistir.
5. Ordena pela `sequence`: um evento com sequência já processada é ignorado e nunca sobrescreve um estado mais novo.
6. Responde 202 na hora e processa em outra thread, depois do commit. O que ficar pendente é processado pela rotina.

**URL de entrega** (combinar com a equipe Contech). O Contech roda em Docker na mesma Droplet, e o gunicorn escuta só em `127.0.0.1:8000`, que não é alcançável de dentro do container. Há duas opções, ambas descritas em `deploy/nginx/contech-agent-webhook.conf.example`:

- **A (recomendada):** HTTPS pelo host público de webhooks que já existe. URL: `https://bbhook.inovarcontabilidadeibatiba.com.br/api/webhook/contech-agent/`. No Contech: `WEBHOOK_ALLOWED_HOSTS=bbhook.inovarcontabilidadeibatiba.com.br`. Basta acrescentar o `location` ao bloco HTTPS do nginx.
- **B:** só pela rede do Docker, com nginx escutando no gateway da rede do Contech. Exige `WEBHOOK_ALLOW_HTTP=true` no Contech e o IP no `ALLOWED_HOSTS` do Inovar.

**Registro:** é feito pela equipe Contech, com o escopo `webhooks:admin`, que a chave do Inovar não tem. O segredo devolvido vai para `CONTECH_AGENT_WEBHOOK_SECRET`. Eventos sugeridos: todos (lista vazia).

## 7. Polling e reconciliação

- **Rotina** `automacoes_reconciliar`, a cada minuto. Ela:
  - processa webhooks pendentes;
  - consulta `/health`;
  - reenvia os pedidos que ficaram em "Enviando" por falha de comunicação, com a **mesma** `Idempotency-Key` (o Contech devolve a mesma tarefa). Depois de 30 minutos sem sucesso, o pedido vira "Não aceita";
  - lê o feed `GET /events?since=`, voltando 2 s no cursor, porque a sequência descarta repetidos;
  - consulta `GET /jobs/{id}/events?afterSeq=` das tarefas ativas sem atualização há mais de 2 minutos;
  - busca `GET /jobs/{id}/result` das finalizadas que ainda não têm resultado.
- **Telas:**
  - "Em execução", "Aprovações", o detalhe e o histórico consultam o backend a cada 7 s, só enquanto há tarefa ativa e a aba está visível;
  - a cada consulta, o backend lê o feed de eventos no máximo uma vez a cada 5 s;
  - o detalhe sincroniza a própria tarefa.
- **Disjuntor:** depois de uma falha de comunicação, as chamadas ao Contech falham na hora por 30 s, para nenhuma tela do Inovar ficar presa em timeout. O `/health` não passa por ele e o fecha quando o serviço volta.

## 8. Comportamentos importantes

- **Estados** (rótulos em `estados.py`):
  - `WAITING_SESSION` e `WAITING_AUTHENTICATION` aparecem como "Aguardando conexão com o Domínio", sem oferecer login. A mensagem técnica do Contech não é mostrada nesse estado;
  - `REQUIRES_REVIEW` aparece como "Requer conferência manual no Domínio";
  - estados locais: "Enviando" (registrado, ainda não aceito) e "Não aceita" (recusado pelo Contech).
- **Progresso:** a porcentagem só aparece se o `progress` mudar de fato durante a execução.
- **Aprovação:**
  - a decisão leva o `approvalId` e o `proposalHash` exatos da proposta exibida;
  - antes de decidir, o backend confere com `GET /result` se a proposta ainda é a pendente. Se mudou (ex.: o valor mudou no Domínio), responde 409, troca a proposta na tela e registra a tentativa como "desatualizada";
  - nunca há aprovação automática. "Solicitar revisão" não existe na API e não foi implementado.
- **Tentar novamente:** só para tarefas que falharam ou foram canceladas e cujo `writeState` não é `PREPARED` nem `SAVE_ATTEMPTED`. Em `REQUIRES_REVIEW`, nunca: a tela pede para conferir no Domínio antes.
- **Vínculo:** sem vínculo ativo, o pedido é bloqueado com "configure o vínculo com o Domínio". A "última confirmação" é registrada quando uma automação de **leitura** daquela empresa termina com sucesso e o código lido confere. A tela não promete que o CNPJ é conferido.
- **Notificações** (modelo `Notificacao` do Inovar):
  - vão ao solicitante e ao responsável da tarefa interna vinculada;
  - avisam início, aguardando conexão (uma vez), aprovação (uma vez por proposta, também aos aprovadores com acesso à empresa), conclusão, falha, requer revisão e cancelamento;
  - etapas intermediárias não notificam.
- **Tarefas internas:** "Executar automação" abre o pedido com a empresa e a tarefa já preenchidas. A tarefa passa de "A fazer" para "Em andamento", e o responsável é notificado do resultado. A tarefa **nunca** é concluída automaticamente.
- **Custos:** `GET /jobs/{id}/usage` e `GET /usage` só para `ver_custos`. São sempre exibidos como estimativa em USD. O `/usage` é do Inovar inteiro, e a tela avisa isso.
- **Economia de tempo:** não é exibida, porque não há medição real do tempo manual equivalente.
- **Parâmetros:**
  - o formulário é gerado a partir do `parametersSchema` do catálogo;
  - o backend revalida pelo mesmo schema e aplica limites próprios: nomes de campo são identificadores, textos têm até 200 caracteres sem caracteres de controle e o JSON tem até 4 KB;
  - não existe campo de texto livre que vire comando.

## 9. Formatos sem schema no OpenAPI

Conferidos no código do Contech, somente leitura, em 03/12/2026:

- `GET /automations` → `{"items": [{"type", "version", "title", "description", "module", "access", "status", "validatedOnDominio", "requiresCompany", "parametersSchema", "enabled"}]}`.
- `GET /jobs/{id}/result` → `{"jobId", "status", "result", "error", "writeState", "pendingApproval": ApprovalOut | null}`.
- `GET /usage` e `GET /jobs/{id}/usage` → `{"calls", "inputTokens", "outputTokens", ..., "estimatedCostUsd": "0.000000", "models"}`.
- `GET /templates` → `[{"id", "name", "version", "active", "content": {"parameters": {...}}, "approvedBy", "approvedAt"}]`.
- `POST /approve` e `/reject` (o corpo é `ApprovalDecision` nos dois) → `{"jobId", "status", "approvalId", "approvalStatus"}`.
- `POST /cancel` (corpo `Reason`) → `{"jobId", "status", "cancelRequested"}`.
- O evento `job.approval_required` traz em `data`: `approvalId`, `proposal`, `proposalHash`, `summary` e `expiresAt`.
- Os erros do Contech vêm como `{"error": {...}}`. Os erros de validação do FastAPI vêm como `{"detail": [...]}` (422). O cliente trata os dois formatos.

## 10. Testes

```bash
cd sistema_inovar
python manage.py test automacoes --settings=sistema_inovar.test_settings
```

São 65 testes, com o **Contech simulado** (`automacoes/tests/contech_simulado.py`, identificado como simulação). Cobrem:
- o cliente HTTP: timeout, retentativa só de GET, 429 com `Retry-After`, classificação de erros, resposta inválida, disjuntor e logs sem a chave;
- idempotência: a mesma chave devolve a mesma tarefa, conteúdo diferente com a mesma chave dá 409, e o reenvio depois de uma queda do Contech usa a mesma chave;
- permissões e isolamento entre funcionários e empresas, incluindo evidência de outra tarefa;
- vínculo e criação de tarefa;
- webhook: assinatura válida e inválida, timestamp vencido, evento duplicado, sequência fora de ordem e referência trocada;
- aprovação com o `proposalHash` correto, hash antigo e troca de proposta;
- cancelamento, pausa e retomada;
- `REQUIRES_REVIEW` sem "tentar novamente";
- indisponibilidade do Contech e reconciliação;
- tarefa interna que não é concluída sozinha;
- contrato contra o `openapi.json` versionado.

Como atualizar a cópia do contrato: `automacoes/contrato/LEIA-ME.md`.

## 11. Teste real (fase 5, quando a equipe Contech liberar)

1. `DOMINIO_PROBE`: em Configurações, um administrador libera para teste. Depois, Nova automação › "Automação sem empresa". Esperado: "Concluída" com a empresa ativa e o período exibido, ou "Aguardando conexão com o Domínio" se não houver sessão.
2. Auditoria do percentual de aviso de uma empresa de teste já vinculada. Usar `FISCAL_PARAMETER_AUDIT` com vigência AAAA-MM e o parâmetro `simplesRevenueLimitWarningPercentage`, com modelo ou valor esperado. Esperado: leitura com evidências e "Vínculo confirmado" na empresa.
3. Alteração controlada (`FISCAL_PARAMETER_UPDATE`) por um funcionário com `solicitar_escrita`. Esperado: proposta em Aprovações pendentes com a tabela "atual → proposto" e a captura "antes".
4. Aprovar. Esperado: "Concluída" com `writeState` "Gravação conferida após reabrir a tela" (`VERIFIED`), ou o aviso de conferência manual.
5. Repetir o passo 3 e **rejeitar**. Repetir o passo 3, mudar o valor no Domínio antes de aprovar e conferir que a tela troca a proposta.

## 12. Pendências que dependem da equipe Contech

- [ ] **Criar a chave de API do Inovar**, com os escopos `jobs:read`, `jobs:write`, `jobs:approve` e `usage:read`, e informá-la para `CONTECH_AGENT_API_KEY`.
- [ ] **Configurar a chave da Claude no Contech.** Sem ela, as tarefas que usam IA não executam: ficam na fila ou falham do lado do Contech.
- [ ] **Registrar o webhook** (seção 6): decidir a opção A ou B, incluir o host em `WEBHOOK_ALLOWED_HOSTS` (e `WEBHOOK_ALLOW_HTTP` na opção B) e enviar o segredo `whsec_...`. Até lá, o módulo funciona só com a reconciliação.
- [ ] **Validar no Domínio real** `DOMINIO_PROBE`, `FISCAL_PARAMETER_AUDIT` e `FISCAL_PARAMETER_UPDATE`, ligar as feature flags e marcar `validatedOnDominio`. Até lá, o Inovar as mostra como "Em desenvolvimento", e um administrador pode liberá-las para teste.
- [ ] **Publicar no `parametersSchema` os parâmetros suportados:** `enum` com as chaves, além de rótulo, unidade e mínimo/máximo, como em `simplesRevenueLimitWarningPercentage` (0 a 100). Hoje o schema traz `parameters: list[str]` e `changes: dict` sem a lista. O Inovar sugere as chaves a partir dos modelos e depende do 422 do Contech para recusar chaves desconhecidas.
- [ ] **Expor no catálogo um campo explícito** "exige aprovação" e uma categoria. Hoje o Inovar deriva a aprovação de `access = WRITE` (regra do MVP) e usa `module` como categoria.
- [ ] **Declarar no OpenAPI os schemas de resposta** de `/automations`, `/jobs/{id}/result`, `/usage`, `/templates` e das ações (`approve`, `reject`, `pause`, `resume`, `cancel`).
- [ ] **Paginação do feed `/events`** por cursor estável (ex.: id ou sequência global). Hoje é `createdAt > since` com `limit`. O Inovar compensa voltando 2 s e deduplicando pela sequência, mas eventos com o mesmo instante na borda de uma página de 500 podem exigir a consulta por tarefa.
- [ ] Confirmar a retenção das evidências (`expiresAt`), para a tela avisar quando a captura não estiver mais disponível.

## 13. Evoluções futuras (fora desta fase)

- Criar e editar modelos de configuração pelo Inovar. Hoje `POST /templates` exige o escopo `admin`; enquanto isso, a tela é só de consulta.
- "Acompanhar execução" ao vivo (`POST /sessions/{id}/access-token` exige `sessions:admin`). Não foi implementado, não há servidor VNC no Inovar e nenhum endereço interno é exposto.
- Indicador de economia de tempo, quando houver a medição do tempo manual por tipo de automação.
- Novas automações (`COMPANY_REGISTRATION`, `ACCUMULATOR_CONFIGURATION`, `CONFIGURATION_REPLICATION`, `REPORT_EXTRACTION`) aparecem sozinhas pelo catálogo quando o Contech as liberar. Pode ser preciso só ensinar a tela de detalhe a mostrar o resultado de cada uma; até lá, ele aparece de forma genérica.
