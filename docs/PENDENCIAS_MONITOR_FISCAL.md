# Sistema Inovar — Pendências e testes

Atualizado em 01/12/2026.

## Resumo

O Monitor Fiscal funciona na homologação para NF-e, CT-e, NFS-e e MDF-e. Faltam testes com notas reais e o deploy em produção. A Situação Fiscal (SITFIS) está publicada na homologação, mas ainda não foi feita nenhuma emissão real.

| Frente | Situação | Próximo passo |
| --- | --- | --- |
| Monitor Fiscal | Comunicação validada nas 4 fontes; 1 NFS-e real capturada; sincronização automática ligada | Importar XMLs reais, NF-e de teste, empresa piloto em produção |
| NFS-e por procuração | Validada no ADN; implementada e publicada na homologação | Confirmar com os clientes e vincular em lote |
| Situação Fiscal (SITFIS) | Publicada na homologação | Primeira emissão real (é cobrada) |
| Produção | Nada do Monitor Fiscal nem do SITFIS foi publicado | Só depois dos testes acima |

## Monitor Fiscal — o que já foi validado

Todas as fontes já responderam com sucesso na homologação. Só a NFS-e trouxe uma nota real até agora.

| Parte | Resultado real | Data |
| --- | --- | --- |
| NF-e (distribuição) | cStat 137 para INOVAR e Terceira Drogaria, depois da troca para `hom1.nfe` | 01/12/2026 |
| CT-e (distribuição) | cStat 137 para as duas empresas | 01/12/2026 |
| MDF-e (distribuição) | cStat 137 para a INOVAR, depois do pacote de CAs ICP-Brasil | 01/12/2026 |
| NFS-e (ADN) | NFS-e 14615 da UNIMED para a Terceira Drogaria: lida, classificada como serviço tomado, com ISS, PIS/COFINS e IBS/CBS | 01/12/2026 |
| NFS-e por procuração | Certificado da INOVAR aceito para 5 clientes; 1 sem procuração (E2245) | 01/12/2026 |
| Certificados | 2 A1 cadastrados e validados (INOVAR, Terceira Drogaria), cadeia ICP-Brasil reconhecida | 26/11 e 01/12/2026 |
| Trilha de auditoria | Upload de certificado, configuração e sincronizações registrados | 26/11/2026 |
| Auditoria fiscal | A rotina diária gerou a ocorrência "fornecedor novo" (UNIMED) | 01/12/2026 |
| Alertas | Alerta "Nova NFS-e capturada" gerado automaticamente | 01/12/2026 |
| Sincronização automática | Timers ligados; respeitam a espera de 1 hora | 01/12/2026 |

O 403 que a SEFAZ de homologação deu em 26/11 foi instabilidade do servidor dela. O mesmo certificado foi aceito em 01/12.

## Monitor Fiscal — testes pendentes

Todos na homologação (`http://homologacao.sistema.inovar/monitor-fiscal`, pelo ZeroTier). Depois de cada teste, peça ao Claude para analisar as respostas no servidor.

- [ ] **Importação manual de XMLs reais.** Na aba Importação, enviar um ZIP com NF-e, NFS-e e CT-e de um cliente.
    - Esperado: as notas aparecem na aba Documentos. Use o filtro de ambiente Produção, porque o XML real tem tpAmb 1. Notas duplicadas são ignoradas e os erros aparecem por arquivo.
- [ ] **Central de documentos, exportação e relatórios.** Com as notas importadas: filtrar, abrir o detalhe, baixar o XML, exportar ZIP e planilha e abrir Relatórios.
    - Esperado: os totais não incluem notas canceladas, e downloads e exportações ficam registrados na trilha de auditoria.
- [ ] **Auditoria fiscal.** Na aba Alertas e auditoria, clicar em Executar verificações.
    - Esperado: ocorrências (NCM, CFOP, divergência de valores, fornecedor novo, duplicidade) para notas de homologação e de produção. Marcar uma como Justificada e outra como Resolvida.
- [ ] **NF-e de teste em homologação.** Conseguir, com um fornecedor ou com um emissor próprio, uma NF-e emitida em homologação cujo destinatário seja a Terceira Drogaria (13.769.329/0001-63) ou a INOVAR (37.448.847/0001-43).
    - Esperado: ela chega como resumo na próxima sincronização.
- [ ] **Manifestação do destinatário.** Com essa NF-e, dar Ciência da Operação e depois Confirmação.
    - Esperado: cStat 135/136 com protocolo. Na sincronização seguinte (depois de 1 h), o XML completo substitui o resumo.
- [ ] **NFS-e por procuração na tela.** Ver a seção abaixo.
- [ ] **Sincronização automática por alguns dias.** Em Empresas monitoradas, conferir que as fontes ficam "Sincronizado" e que não há bloqueio 656.
    - Esperado: alerta só a partir do 2º erro seguido, e nenhuma consulta antes do horário permitido.
- [ ] **Alertas de certificado.** A rotina das 06:30 avisa 30, 15, 7 e 1 dia antes do vencimento. O certificado da Terceira Drogaria vence em 10/03/2027 e o da INOVAR em 22/10/2027.

## NFS-e por procuração

O certificado da INOVAR consulta no ADN a NFS-e dos clientes que deram procuração eletrônica no e-CAC. Isso vale só para NFS-e: NF-e, CT-e e MDF-e exigem o certificado da própria empresa.

Consultas diretas feitas no ADN de homologação em 01/12/2026. Foi uma consulta de leitura por empresa, e nada foi gravado no sistema.

| Empresa | CNPJ | Resposta do ADN |
| --- | --- | --- |
| Terceira Drogaria Pague Fácil | 13.769.329/0001-63 | Procuração · 1 NFS-e |
| Drogaria Pague Fácil | 07.202.361/0001-60 | Procuração · 3 NFS-e |
| Drogaria Avenida de Ibatiba | 39.321.930/0001-82 | Procuração · 1 NFS-e |
| A&E Terraplanagem | 46.773.098/0001-10 | Procuração · sem NFS-e |
| BR Transportes | 46.986.292/0001-84 | Procuração · sem NFS-e |
| Agro Maxx Insumos | 57.371.930/0001-79 | E2245 · sem procuração |

- [ ] **Confirmar com cada cliente** que ele autoriza o monitoramento contínuo das notas. A procuração é a autorização técnica da Receita; o acordo de monitoramento é entre o cliente e o escritório.
- [ ] **Vincular em lote só os autorizados.** Em Empresas monitoradas, selecionar as empresas, ir em "NFS-e por procuração", escolher o certificado da INOVAR e clicar em Vincular e ativar NFS-e.
- [ ] **Sincronizar e conferir.**
    - Esperado: Drogaria Pague Fácil com 3 NFS-e e Drogaria Avenida com 1.
    - Empresa sem procuração: mostra "Sem procuração eletrônica" e o sistema tenta de novo a cada 24 h.

Hoje nenhum cliente é consultado automaticamente: só a INOVAR e a Terceira Drogaria estão com monitoramento ativo.

No ADN, o limite adotado é de 1 hora de espera quando não há documentos novos, com bloqueio em HTTP 429. O ADN não publica limite oficial.

## Monitor Fiscal — caminho para produção

Só depois dos testes acima e de alguns dias de sincronização automática estável na homologação.

- [ ] **Escolher a empresa piloto.** De preferência uma que não tenha outro sistema consultando o mesmo CNPJ na SEFAZ, porque os dois disputariam a sequência de NSU.
- [ ] **Juntar o código.** Fazer o merge de `XmlHub` em `deploy-do` (produção), e também do SITFIS (`sitfis`), se aprovado.
- [ ] **Banco.** A migration `monitor_fiscal.0001` já está aplicada no banco compartilhado. O backup feito antes dela está em `/srv/sistema-inovar/backup-database/pre_monitor_fiscal_20261125_115926.dump`.
- [ ] **`.env` de produção.**
    - `MONITOR_FISCAL_CHAVE_CRIPTOGRAFIA`: usar **a mesma chave da homologação**, porque os certificados do banco compartilhado foram cifrados com ela.
    - `MONITOR_FISCAL_AMBIENTE_PADRAO=1`.
    - `MONITOR_FISCAL_AMBIENTES_PERMITIDOS=1`.
    - `MONITOR_FISCAL_CA_BUNDLE`: apontar para um pacote com o certifi e as raízes ICP-Brasil v5, v10 e v11. O modelo está em `/opt/apps/web_sistema_inovar_homologacao/certs/monitor-fiscal-ca.pem`.
- [ ] **Frontend.** Fazer o build e publicar no diretório de produção.
- [ ] **Timers de produção.** Instalar as units de `deploy/systemd` (sincronização a cada 10 min, rotinas às 06:30) apontando para `/opt/apps/web_sistema_inovar`.
- [ ] **Certificados.** Cadastrar o A1 da empresa piloto e ativar só ela.
- [ ] **Acompanhar** a primeira semana pelos alertas e pelo histórico de sincronização.

Atenção: homologação e produção usam o **mesmo banco**. Cada empresa tem uma única configuração do Monitor Fiscal. Quando uma empresa passa para o ambiente de produção, a homologação deixa de consultá-la.

## Monitor Fiscal — melhorias futuras e limitações

| Item | Por que importa | Esforço |
| --- | --- | --- |
| Notas emitidas pelo próprio cliente | A SEFAZ não devolve as notas que a empresa emitiu; hoje elas só entram por importação | Médio (integrar o emissor ou as pastas) |
| Fonte "escritório" via autXML | Capturar as notas em que o escritório aparece como autorizado a baixar o XML | Médio |
| Validação pelos schemas oficiais (XSD) | Hoje a validação é só estrutural | Pequeno |
| Tabela completa de CFOP | Hoje só a estrutura do código é conferida | Pequeno |
| DANFE, DACTE e DANFSe no layout oficial | Hoje o PDF é simplificado e identificado como tal | Médio |
| Limite de consumo do ADN | A regra de 1 hora foi adotada sem base oficial; ajustar se o SERPRO ou o ADN publicar um limite | Pequeno |
| NFS-e de municípios fora do padrão nacional | O ADN só tem os municípios integrados ao padrão nacional | Grande (uma integração por prefeitura) |

Os detalhes técnicos de cada serviço, os endpoints e as regras estão em [`MONITOR_FISCAL.md`](../MONITOR_FISCAL.md).

## Situação Fiscal (SITFIS)

A emissão do Relatório de Situação Fiscal pelo Integra Contador está publicada na homologação em `/situacao-fiscal`. Ainda não houve nenhuma emissão real, e cada emissão é cobrada pelo SERPRO.

Como funciona:

1. `SOLICITARPROTOCOLO91` (/Apoiar) pede o relatório e devolve um protocolo e um tempo de espera.
2. `RELATORIOSITFIS92` (/Emitir) baixa o PDF.

- O protocolo fica guardado até o fim do dia.
- O relatório do dia é reaproveitado, sem nova consulta.
- O PDF é salvo em `FISCAL/EXTRATOS/AAAA/MM/` e fica oculto no app do cliente.

- [ ] **Liberar a página** "Situação Fiscal" em Gerenciar páginas para quem não é administrador.
- [ ] **Fazer a primeira emissão real**, de preferência da própria INOVAR, e pedir ao Claude para conferir a resposta no servidor. Ela confirma os endereços `/Apoiar` e `/Emitir`, que não estão escritos nas páginas do SERPRO que foram lidas.
- [ ] **Testar a emissão em lote** com 2 ou 3 empresas.
- [ ] **Decidir** se o relatório deve aparecer no app do cliente (hoje está oculto).
- [ ] **Produção:** fazer o merge da branch `sitfis` em `deploy-do` e o deploy. Não há migration; o tipo de documento é criado na primeira emissão.

## Integração com a Domínio

Detalhes, checklist da especificação e roteiro de testes em [INTEGRACAO_DOMINIO.md](INTEGRACAO_DOMINIO.md).
Fase 1 pronta no branch `dominio` (não commitada nem publicada). Aguardando a aprovação da Contech como parceira da Domínio.

## Ambiente de homologação

O servidor é o Droplet `167.71.24.230`. A homologação fica em `/opt/apps/web_sistema_inovar_homologacao` (serviço `sistema-inovar-homologacao`), com acesso pelo ZeroTier. Ela compartilha o banco e os arquivos com a produção.

**Alterações feitas no servidor** (os backups do `.env` estão em `/root/env-homologacao.bak-*`):

| O que | Onde | Por quê |
| --- | --- | --- |
| Ambiente fiscal só de homologação | `.env`: `MONITOR_FISCAL_AMBIENTE_PADRAO=2`, `MONITOR_FISCAL_AMBIENTES_PERMITIDOS=2` | Nunca consultar a SEFAZ de produção a partir da homologação |
| Chave de criptografia dos certificados | `.env`: `MONITOR_FISCAL_CHAVE_CRIPTOGRAFIA` | A produção precisa usar a mesma chave |
| Pacote de CAs (certifi + ICP-Brasil v5/v10/v11) | `/opt/apps/web_sistema_inovar_homologacao/certs/monitor-fiscal-ca.pem` e `MONITOR_FISCAL_CA_BUNDLE` | O MDF-e (SVRS) usa a raiz v10. Regerar se o certifi for atualizado |
| Certificado do SERPRO | O `.env` aponta para `/etc/sistema-inovar/serpro/`, o mesmo da produção | O caminho antigo (`/mnt/servidor-inovar`) estava fora do ar |
| Timers do Monitor Fiscal | `sistema-inovar-homologacao-monitor-fiscal.timer` e `sistema-inovar-homologacao-monitor-fiscal-rotinas.timer` | Ligados em 01/12/2026 |

O `.env` da homologação está no git e foi modificado no servidor. Se ele mudar no repositório, o próximo `git pull` vai dar conflito; ao resolver, mantenha as linhas acima.

**Branches**

| Branch | Conteúdo |
| --- | --- |
| `deploy-do` | Produção (sem Monitor Fiscal e sem SITFIS) |
| `XmlHub` | Monitor Fiscal (último commit: `2f40c92`, NFS-e por procuração) |
| `sitfis` | Situação Fiscal, criada a partir de `deploy-do` |
| `homologacao` | Tudo o que está na homologação (último commit: `21cee00`) |
| `demo-capital` | Marca da Capital Consultoria para demonstração (revertida na homologação) |

O frontend da homologação é compilado localmente a partir de `homologacao` e enviado por rsync. O backend é atualizado com `git pull` no servidor e reinício do serviço.
