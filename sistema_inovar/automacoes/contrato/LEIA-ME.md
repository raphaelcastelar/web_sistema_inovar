# Contrato do Contech Agent

`openapi.json` é uma cópia versionada do contrato real da API do Contech Agent
(`GET http://127.0.0.1:8010/api/v1/openapi.json`, na Droplet). Os testes de contrato
(`automacoes/tests/test_contrato.py`) conferem o cliente do Inovar contra esta cópia.

Cópia atual: lida em 03/12/2026, API "Contech Agent API" versão 0.1.0.

## Como atualizar

Na sua máquina, com acesso SSH à Droplet:

```bash
ssh root@<droplet> 'curl -s http://127.0.0.1:8010/api/v1/openapi.json' > sistema_inovar/automacoes/contrato/openapi.json
cd sistema_inovar
python manage.py test automacoes.tests.test_contrato --settings=sistema_inovar.test_settings
```

Se o teste falhar, o contrato mudou: ajuste `automacoes/contech/cliente.py` (e o Contech
simulado em `automacoes/tests/contech_simulado.py`) antes de publicar. Atualize a data acima.

Observação: algumas respostas não têm schema no OpenAPI (`/automations`, `/jobs/{id}/result`,
`/usage`, `/templates`, `/approve`, `/reject`, `/pause`, `/resume`, `/cancel`). O formato usado
pelo Inovar foi conferido no código-fonte do Contech (somente leitura) e está descrito em
`docs/INTEGRACAO_CONTECH_AGENT.md`.
