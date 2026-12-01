# Integração com a Domínio (envio de XMLs à Escrita Fiscal)

Envio dos documentos capturados pelo Monitor Fiscal direto para a Escrita Fiscal da
Domínio (Thomson Reuters / Onvio), com confirmação de armazenamento nota a nota.

Situação em 01/12/2026: **Fase 1 implementada no branch `dominio`**. Ainda não conectada
à Domínio: aguardando a aprovação como parceiro.

## Modelo da parceria

| Quem | O que faz |
| --- | --- |
| **Contech** (dona do sistema, CNPJ 65.231.131/0001-25) | Parceira da Domínio. Recebe o Client ID/Secret do sistema, a especificação técnica e a chave de homologação. |
| **Cada escritório contábil** | Gera, no Onvio, uma chave de API por empresa (API › Chave › Nova habilitação, funcionalidade “Notas fiscais e Baixas de parcelas – Envio e consulta”) e cadastra no sistema. |
| **Sistema** | Usa as credenciais do parceiro e a chave de cada empresa para enviar os XMLs ao Onvio do escritório certo. |

- Pedido de parceria enviado em 01/12/2026 pelo formulário “Quero ser parceiro”. A Domínio entra em contato por WhatsApp ou ligação.
- Site institucional usado no cadastro: https://raphaelcastelar.github.io/contech/ (repositório `raphaelcastelar/contech`).

## Como funciona

```
Monitor Fiscal (SEFAZ / ADN / importação)
        │ documento elegível
        ▼
EnvioDominio "pendente" ──► token do parceiro (1 por dia, cifrado no banco)
        │                    chave da empresa ──► chave de integração (cifrada)
        ▼
envio do XML ──► "enviado" ──► consulta do lote ──► "armazenado" | "erro"
```

**Quando um documento pode ir** (`integracao_dominio.motivo_inelegivel`):
- a empresa tem chave cadastrada e a integração está ativa;
- o documento é de produção (`DOMINIO_AMBIENTES_DOCUMENTO`, padrão `1`); documentos de homologação nunca vão;
- é NF-e, NFS-e ou CT-e (MDF-e não é aceito pela Domínio);
- o XML está completo (resumos esperam a manifestação);
- a classificação está marcada para envio (padrão: entrada, serviço tomado e transporte contratado);
- a data de emissão é igual ou posterior à data inicial da empresa;
- não está denegado.

**Falhas:**
- *Rede, timeout, HTTP 5xx ou 429:* volta para a fila com espera crescente (5 min, dobrando, até 6 h). Desiste depois de 8 tentativas.
- *HTTP 401 no envio:* o token é descartado e renovado na próxima tentativa.
- *Chave da empresa recusada:* a integração fica “com erro”, a fila da empresa espera 6 h e um alerta pede para gerar uma nova chave no Onvio.
- *XML recusado:* o envio fica “erro” com o motivo e gera um alerta `falha_dominio`. A tela permite reenviar.

## Onde está no código

| Parte | Arquivo |
| --- | --- |
| Cliente da API (token, ativação, envio, consulta) | `sistema_inovar/monitor_fiscal/clientes/dominio.py` |
| Regras, fila, envio, confirmação, conciliação | `sistema_inovar/monitor_fiscal/integracao_dominio.py` |
| API REST (`/api/monitor-fiscal/dominio/...`) | `sistema_inovar/monitor_fiscal/views_dominio.py` |
| Modelos `IntegracaoDominio`, `EnvioDominio`, `TokenDominio` | `monitor_fiscal/models.py`, migração `0002_integracao_dominio` |
| Rotina periódica | `python manage.py monitor_fiscal_dominio` |
| Tela | aba **Domínio** do Monitor Fiscal (`frontend/src/components/monitorFiscal/Dominio.js`); botão **Enviar à Domínio** e filtro “Envio à Domínio” em Documentos fiscais |
| Testes | `monitor_fiscal/tests/test_dominio.py` (14 testes, API simulada) |

Permissões:
- cadastrar ou trocar chaves: `configurar_integracoes`;
- enviar e reenviar: `solicitar_sincronizacao`;
- ver: `view_documentofiscal`.

As chaves nunca voltam para a tela; só os 4 últimos caracteres.

## Configuração no servidor (.env)

```
DOMINIO_CLIENT_ID=...            # recebido no programa de parceiros
DOMINIO_CLIENT_SECRET=...
DOMINIO_AUDIENCE=409f91f6-dc17-44c8-a5d8-e0a1bafd8b67   # padrão; consta do suporte 8476
DOMINIO_TOKEN_BASIC_AUTH=False   # True envia o Client ID/Secret também em Basic Auth
DOMINIO_URL_TOKEN=https://auth.thomsonreuters.com/oauth/token
DOMINIO_URL_INFO_CHAVE=https://api.onvio.com.br/dominio/integration/v1/activation/info
DOMINIO_URL_ATIVACAO=https://api.onvio.com.br/dominio/integration/v1/activation/enable
DOMINIO_URL_ENVIO=https://api.onvio.com.br/dominio/invoice/v3/batches
DOMINIO_URL_CONSULTA=https://api.onvio.com.br/dominio/invoice/v3/batches/{id}
DOMINIO_AMBIENTES_DOCUMENTO=1
DOMINIO_ENVIOS_POR_EXECUCAO=200
```

Sem `DOMINIO_CLIENT_ID` e `DOMINIO_CLIENT_SECRET`, a rotina não faz nada. A tela continua funcionando: dá para cadastrar chaves e montar a fila.

## O que o suporte da Domínio já confirma

Fonte: [solução 8476](https://suporte.dominioatendimento.com/central/faces/solucao.html?codigo=8476). A página é quase toda em imagens; a leitura foi parcial.

- **Token:** `POST https://auth.thomsonreuters.com/oauth/token`, `x-www-form-urlencoded`, com `grant_type=client_credentials`, `client_id`, `client_secret` e `audience=409f91f6-dc17-44c8-a5d8-e0a1bafd8b67`. O passo a passo também mostra Basic Auth, por isso o `DOMINIO_TOKEN_BASIC_AUTH`.
- **Validade do token:** 24 h. Gerar **uma vez por dia**, um único token para todos os clientes. Requisições excessivas (mais de 40) bloqueiam e podem desativar a integração.
- **Confirmar a chave:** `GET .../activation/info` devolve o escritório, o nome e o CNPJ do cliente. O sistema recusa a chave se o CNPJ raiz for diferente do da empresa.
- **Ativar a chave:** `POST .../activation/enable` devolve a `integrationKey`.
- **Cabeçalhos:** `Authorization: Bearer <token>` e `x-integration-key: <chave>`.
- **Chaves:** são de uso exclusivo do ERP e não vencem.
- **TLS:** só TLS 1.2 ou 1.3 com suítes ECDHE/AES-GCM/CHACHA20. As bibliotecas padrão do servidor já atendem.

## Ainda falta confirmar (Postman do programa de parceiros)

- [ ] Endereços de envio e de consulta do lote. Ajustar no `.env`.
- [ ] Se o token vai no corpo, em Basic Auth ou nos dois.
- [ ] Nomes dos campos da resposta de `activation/info` (escritório, cliente, CNPJ).
- [ ] Formato do envio: nome do campo de arquivo (`file[]`), o campo `query` (`{"boxeFile": false}`), e se aceita vários XMLs por lote.
- [ ] Formato da consulta do lote e os valores de status. Ajustar `interpretar_situacao` em `clientes/dominio.py`.
- [ ] Se 401 na ativação significa chave inválida ou token expirado. Hoje é tratado como chave inválida.
- [ ] Limites de envio (por minuto ou por dia).
- [ ] Se a Domínio descarta duplicadas pela chave de acesso.
- [ ] Como informar o cancelamento de uma nota já armazenada.

## Testes com a chave de homologação

1. Configurar as credenciais no `.env` da homologação e reiniciar.
2. Cadastrar a chave de teste numa empresa e clicar em **Validar**.
3. Enviar manualmente 1 NF-e de entrada de produção (importada) e acompanhar em **Envios** até “Armazenado”.
4. Conferir a nota na Escrita Fiscal da Domínio.
5. Reenviar a mesma nota e ver se a Domínio duplica.
6. Testar NFS-e tomada e CT-e.
7. Ligar o envio automático numa empresa e criar o timer (`monitor_fiscal_dominio` a cada 10 min, como o da sincronização).

## Próximas fases

- **Fase 2:** timer da rotina no servidor, envio automático em piloto e um alerta diário com o resumo da conciliação.
- **Fase 3:** cancelamentos (avisar a Domínio quando uma nota armazenada for cancelada), reenvio em massa por competência, notas de saída e piloto com 2 ou 3 empresas reais.

## Decisões em aberto

- Quais empresas já usam os buscadores de XML da própria Domínio. Nessas, usar uma única origem.
- Se notas de saída também vão. Hoje estão desmarcadas por padrão e podem ser ligadas por empresa.
- Quando ligar o envio automático. Começa desligado: o envio é manual, com conferência.
