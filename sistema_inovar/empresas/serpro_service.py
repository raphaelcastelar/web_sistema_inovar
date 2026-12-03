import requests
import base64
import json
import os
import tempfile
import locale
import io
import re
import zipfile
import time
from datetime import datetime
from dateutil.relativedelta import relativedelta
from django.conf import settings
from django.core.cache import cache
from empresas.models import Empresa, HistoricoEnvios
from empresas.whatsapp_utils import upload_media_to_whatsapp, send_whatsapp_document_template_message
import logging
from empresas.models import Empresa, Notificacao, UserCompanyAccess
from empresas.whatsapp_utils import upload_media_to_whatsapp, send_whatsapp_document_template_message
from django.contrib.auth import get_user_model
from rest_framework.response import Response
from rest_framework import status
from datetime import datetime
from django.utils import timezone
from django.core.exceptions import ObjectDoesNotExist
from PyPDF2 import PdfReader


logger = logging.getLogger(__name__)
Funcionario = get_user_model()

AUTH_URL = getattr(settings, 'SERPRO_AUTH_URL', 'https://autenticacao.sapi.serpro.gov.br/authenticate')
GATEWAY_URL = getattr(settings, 'SERPRO_GATEWAY_URL', 'https://gateway.apiserpro.serpro.gov.br/integra-contador/v1')
SERPRO_TOKEN_CACHE_KEY = 'serpro_api_tokens_dict'
SERPRO_AUTH_ERROR_CACHE_KEY = 'serpro_api_auth_error'
SERPRO_TIMEOUT = 30
SERPRO_RETRYABLE_STATUS = {429, 500, 502, 503, 504}
SERPRO_MAX_ATTEMPTS = 3


def _periodo_legivel(periodo_apuracao):
    periodo = re.sub(r'\D', '', str(periodo_apuracao or ''))
    if len(periodo) == 6:
        return f'{periodo[4:]}/{periodo[:4]}'
    return str(periodo_apuracao or '')


def _mensagem_serpro(resposta):
    """Extrai mensagens funcionais sem expor o envelope técnico ao usuário."""
    if not isinstance(resposta, dict):
        return None
    textos = []
    for mensagem in resposta.get('mensagens') or []:
        texto = str(mensagem.get('texto') or '').strip()
        if texto and texto not in textos:
            textos.append(texto)
    return ' '.join(textos) or None


def _erro_http_serpro(response, acao, periodo_apuracao=None):
    """Converte status HTTP do gateway em uma orientação compreensível."""
    try:
        resposta = response.json()
    except (ValueError, TypeError):
        resposta = None

    mensagem_funcional = _mensagem_serpro(resposta)
    if mensagem_funcional:
        return mensagem_funcional

    competencia = _periodo_legivel(periodo_apuracao)
    sufixo = f' para {competencia}' if competencia else ''
    if response.status_code in (401, 403):
        return 'Não foi possível autenticar a solicitação no SERPRO. Tente novamente; se persistir, contate o suporte.'
    if response.status_code == 404:
        return f'O SERPRO não encontrou os dados necessários para {acao}{sufixo}.'
    if response.status_code == 429:
        return 'O limite temporário de consultas do SERPRO foi atingido. Aguarde alguns minutos e tente novamente.'
    if response.status_code in (500, 502, 503, 504):
        return f'O SERPRO está temporariamente indisponível para {acao}{sufixo}. Tente novamente em alguns minutos.'
    return f'O SERPRO não conseguiu concluir {acao}{sufixo}. Tente novamente ou contate o suporte.'


def _post_serpro_com_retry(url, payload, headers, acao, periodo_apuracao=None):
    """Repete somente falhas transitórias e registra dados úteis para suporte."""
    ultima_resposta = None
    for tentativa in range(1, SERPRO_MAX_ATTEMPTS + 1):
        try:
            response = requests.post(url, json=payload, headers=headers, timeout=SERPRO_TIMEOUT)
            ultima_resposta = response
        except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as exc:
            logger.warning(
                'Falha transitória ao acessar SERPRO (%s), tentativa %s/%s: %s',
                acao, tentativa, SERPRO_MAX_ATTEMPTS, exc,
            )
            if tentativa == SERPRO_MAX_ATTEMPTS:
                raise
            time.sleep(tentativa)
            continue

        if response.status_code not in SERPRO_RETRYABLE_STATUS or tentativa == SERPRO_MAX_ATTEMPTS:
            return response

        try:
            corpo = response.json()
        except ValueError:
            corpo = response.text[:1000]
        response_id = corpo.get('responseId') if isinstance(corpo, dict) else None
        logger.warning(
            'SERPRO retornou HTTP %s em %s, tentativa %s/%s, responseId=%s, resposta=%s',
            response.status_code, acao, tentativa, SERPRO_MAX_ATTEMPTS, response_id, corpo,
        )
        time.sleep(tentativa)
    return ultima_resposta


def _documentos_base64_consdecrec(dados):
    """Localiza os arquivos retornados pelo CONSDECREC15, mesmo quando aninhados."""
    documentos = []

    def visitar(valor, caminho="documento"):
        if isinstance(valor, dict):
            for chave, item in valor.items():
                chave_normalizada = str(chave).lower()
                chave_tem_documento = (
                    chave_normalizada in {"pdf", "arquivo", "conteudo", "base64"}
                    or "pdf" in chave_normalizada
                    or "base64" in chave_normalizada
                )
                if chave_tem_documento and isinstance(item, str):
                    try:
                        base64_limpo = item.split(',', 1)[-1] if item.startswith('data:') else item
                        conteudo = base64.b64decode(base64_limpo, validate=True)
                    except (ValueError, TypeError):
                        continue
                    if conteudo.startswith(b"%PDF"):
                        nome = valor.get("nomeArquivo") or valor.get("nome") or f"{caminho}.pdf"
                        nome = re.sub(r'[^A-Za-z0-9._-]+', '_', str(nome)).strip('._') or "documento.pdf"
                        if not nome.lower().endswith('.pdf'):
                            nome += '.pdf'
                        documentos.append((nome, conteudo))
                else:
                    visitar(item, str(chave))
        elif isinstance(valor, list):
            for indice, item in enumerate(valor, 1):
                visitar(item, f"{caminho}_{indice}")

    visitar(dados)
    # Algumas respostas repetem o mesmo PDF em estruturas distintas.
    unicos = []
    hashes = set()
    for nome, conteudo in documentos:
        assinatura = hash(conteudo)
        if assinatura not in hashes:
            hashes.add(assinatura)
            unicos.append((nome, conteudo))
    return unicos


def consultar_declaracao_recibo_serpro(cnpj_empresa, periodo_apuracao):
    """Localiza a última declaração do mês e consulta seu PDF/recibo."""
    tokens = get_serpro_token()
    if not tokens:
        return {"sucesso": False, **_get_serpro_auth_error()}

    cnpj_empresa = re.sub(r'\D', '', str(cnpj_empresa or ''))
    periodo_apuracao = re.sub(r'\D', '', str(periodo_apuracao or ''))
    cnpj_contratante = re.sub(r'\D', '', str(settings.MEU_ESCRITORIO_CNPJ))

    try:
        numero_declaracao, erro_declaracao = obter_numero_declaracao_periodo(
            tokens, cnpj_empresa, periodo_apuracao
        )
    except requests.exceptions.RequestException as e:
        detalhes = e.response.text if getattr(e, 'response', None) is not None else str(e)
        return {"sucesso": False, "erro": "Erro ao localizar a declaração do período no SERPRO.", "detalhes": detalhes}
    except (ValueError, TypeError, json.JSONDecodeError) as e:
        return {"sucesso": False, "erro": "A API retornou dados inválidos ao localizar a declaração.", "detalhes": str(e)}

    if not numero_declaracao:
        return {"sucesso": False, "erro": erro_declaracao}

    payload = {
        "contratante": {"numero": cnpj_contratante, "tipo": 2},
        "autorPedidoDados": {"numero": cnpj_contratante, "tipo": 2},
        "contribuinte": {"numero": cnpj_empresa, "tipo": 2},
        "pedidoDados": {
            "idSistema": "PGDASD",
            "idServico": "CONSDECREC15",
            "versaoSistema": "1.0",
            "dados": json.dumps({"numeroDeclaracao": numero_declaracao}),
        },
    }
    headers = {
        "Authorization": f"Bearer {tokens['access_token']}",
        "jwt_token": tokens['jwt_token'],
        "Content-Type": "application/json",
    }
    url = f"{GATEWAY_URL}/Consultar"

    try:
        response = requests.post(url, json=payload, headers=headers, timeout=SERPRO_TIMEOUT)
        if response.status_code == 401:
            cache.delete(SERPRO_TOKEN_CACHE_KEY)
            tokens = get_serpro_token()
            if not tokens:
                return {"sucesso": False, **_get_serpro_auth_error("Falha ao renovar token.")}
            headers["Authorization"] = f"Bearer {tokens['access_token']}"
            headers["jwt_token"] = tokens['jwt_token']
            response = requests.post(url, json=payload, headers=headers, timeout=SERPRO_TIMEOUT)
        response.raise_for_status()
        resposta = response.json()

        mensagens = resposta.get('mensagens') or []
        dados_str = resposta.get('dados')
        if not dados_str:
            erro = mensagens[0].get('texto') if mensagens else "A API não retornou a declaração ou o recibo."
            return {"sucesso": False, "erro": erro, "detalhes": resposta}

        dados = json.loads(dados_str) if isinstance(dados_str, str) else dados_str
        documentos = _documentos_base64_consdecrec(dados)
        if not documentos:
            erro = mensagens[0].get('texto') if mensagens else "Nenhum PDF foi encontrado na resposta da API."
            return {"sucesso": False, "erro": erro, "detalhes": resposta}

        if len(documentos) == 1:
            nome, conteudo = documentos[0]
            return {"sucesso": True, "file_content": conteudo, "filename": nome, "content_type": "application/pdf"}

        arquivo_zip = io.BytesIO()
        with zipfile.ZipFile(arquivo_zip, 'w', zipfile.ZIP_DEFLATED) as pacote:
            nomes_usados = set()
            for indice, (nome, conteudo) in enumerate(documentos, 1):
                if nome in nomes_usados:
                    raiz, extensao = os.path.splitext(nome)
                    nome = f"{raiz}_{indice}{extensao}"
                nomes_usados.add(nome)
                pacote.writestr(nome, conteudo)
        return {
            "sucesso": True,
            "file_content": arquivo_zip.getvalue(),
            "filename": f"Declaracao_Recibo_{numero_declaracao}.zip",
            "content_type": "application/zip",
        }
    except requests.exceptions.RequestException as e:
        detalhes = e.response.text if getattr(e, 'response', None) is not None else str(e)
        logger.error("Erro ao consultar declaração/recibo no SERPRO: %s", detalhes)
        return {"sucesso": False, "erro": "Erro de comunicação com a API Serpro.", "detalhes": detalhes}
    except (ValueError, TypeError, json.JSONDecodeError) as e:
        logger.error("Resposta inválida do CONSDECREC15: %s", e)
        return {"sucesso": False, "erro": "A API Serpro retornou dados em formato inválido."}


def obter_numero_declaracao_periodo(tokens, cnpj_empresa, periodo_apuracao):
    """Consulta o CONSDECLARACAO13 e retorna a declaração mais recente do mês."""
    cnpj_contratante = re.sub(r'\D', '', str(settings.MEU_ESCRITORIO_CNPJ))
    payload = {
        "contratante": {"numero": cnpj_contratante, "tipo": 2},
        "autorPedidoDados": {"numero": cnpj_contratante, "tipo": 2},
        "contribuinte": {"numero": cnpj_empresa, "tipo": 2},
        "pedidoDados": {
            "idSistema": "PGDASD",
            "idServico": "CONSDECLARACAO13",
            "versaoSistema": "1.0",
            "dados": json.dumps({"anoCalendario": periodo_apuracao[:4]}),
        },
    }
    headers = {
        "Authorization": f"Bearer {tokens['access_token']}",
        "jwt_token": tokens['jwt_token'],
        "Content-Type": "application/json",
    }
    response = requests.post(f"{GATEWAY_URL}/Consultar", json=payload, headers=headers, timeout=SERPRO_TIMEOUT)
    response.raise_for_status()
    resposta = response.json()
    dados_str = resposta.get('dados')
    if not dados_str:
        mensagens = resposta.get('mensagens') or []
        erro = mensagens[0].get('texto') if mensagens else "Nenhuma declaração encontrada para o período."
        return None, erro

    dados = json.loads(dados_str) if isinstance(dados_str, str) else dados_str
    for periodo in dados.get('periodos', []):
        if str(periodo.get('periodoApuracao')) != periodo_apuracao:
            continue
        # A última operação é a declaração vigente quando existem retificadoras.
        for operacao in reversed(periodo.get('operacoes') or []):
            indice = operacao.get('indiceDeclaracao') or {}
            numero = indice.get('numeroDeclaracao')
            if numero:
                return str(numero), None
        break
    return None, f"Nenhuma declaração encontrada para {periodo_apuracao[4:]}/{periodo_apuracao[:4]}."


DCTFWEB_SERVICOS_DOCUMENTO = {
    "GERARGUIA31": {"endpoint": "Emitir", "categoria": "GERAL_MENSAL", "nome": "DARF_DCTFWeb"},
    "CONSRECIBO32": {"endpoint": "Consultar", "categoria": 40, "nome": "Recibo_DCTFWeb"},
    "CONSDECCOMPLETA33": {"endpoint": "Consultar", "categoria": "GERAL_MENSAL", "nome": "Declaracao_Completa_DCTFWeb"},
}


# Competência "AAAA13" identifica a DCTFWeb anual do 13º salário (categoria
# GERAL_13o_SALARIO = 41). Para ela o SERPRO exige só o anoPA: o mesPA não pode
# ser enviado. Dezembro ("AAAA12") continua sendo a declaração mensal (40).
DCTFWEB_MES_DECIMO_TERCEIRO = '13'
DCTFWEB_CATEGORIA_MENSAL = 40
DCTFWEB_CATEGORIA_DECIMO_TERCEIRO = 41


def is_periodo_decimo_terceiro(periodo_apuracao):
    periodo = re.sub(r'\D', '', str(periodo_apuracao or ''))
    return len(periodo) == 6 and periodo[4:] == DCTFWEB_MES_DECIMO_TERCEIRO


def _dados_periodo_dctfweb(periodo_apuracao, categoria_mensal):
    """Monta categoria/anoPA/mesPA conforme a competência ser mensal ou o 13º."""
    if is_periodo_decimo_terceiro(periodo_apuracao):
        return {"categoria": DCTFWEB_CATEGORIA_DECIMO_TERCEIRO, "anoPA": periodo_apuracao[:4]}
    return {"categoria": categoria_mensal, "anoPA": periodo_apuracao[:4], "mesPA": periodo_apuracao[4:]}


def _mensagem_erro_dctfweb(resposta, padrao):
    """Prioriza erros/avisos de negócio e ignora a mensagem protocolar de sucesso."""
    mensagens = (resposta or {}).get('mensagens') or []
    textos = []
    for mensagem in mensagens:
        codigo = str(mensagem.get('codigo', '')).lower()
        texto = str(mensagem.get('texto', '')).strip()
        if not texto or 'sucesso' in codigo:
            continue
        if 'favor verificar as demais mensagens' in texto.lower():
            continue
        if texto not in textos:
            textos.append(texto)
    return ' '.join(textos) or padrao


def _encontrar_campo_recursivo(valor, nome_campo):
    if isinstance(valor, dict):
        for chave, item in valor.items():
            if str(chave).lower() == nome_campo.lower() and item not in (None, ''):
                return item
            encontrado = _encontrar_campo_recursivo(item, nome_campo)
            if encontrado not in (None, ''):
                return encontrado
    elif isinstance(valor, list):
        for item in reversed(valor):
            encontrado = _encontrar_campo_recursivo(item, nome_campo)
            if encontrado not in (None, ''):
                return encontrado
    return None


def _extrair_numero_recibo_pdf(dados_internos):
    """Extrai o recibo impresso no PDF retornado pelo CONSRECIBO32."""
    documentos = _documentos_base64_consdecrec(dados_internos)
    for _, conteudo in documentos:
        try:
            leitor = PdfReader(io.BytesIO(conteudo))
            texto = '\n'.join(pagina.extract_text() or '' for pagina in leitor.pages)
        except Exception as e:
            logger.warning("Não foi possível ler o PDF do recibo DCTFWeb: %s", e)
            continue
        correspondencia = re.search(
            r'n[º°o.]?\s*do\s*recibo\s*de\s*entrega\s*[:\-]?\s*([0-9][0-9.\-/\s]{4,})',
            texto,
            flags=re.IGNORECASE,
        )
        if correspondencia:
            numero = re.sub(r'\D', '', correspondencia.group(1))
            if numero:
                return numero
    return None


def _consultar_ultimo_recibo_dctfweb(tokens, cnpj_empresa, periodo_apuracao, cnpj_contratante):
    """Obtém os dados da declaração DCTFWeb mais recente sem informar recibo."""
    dados = _dados_periodo_dctfweb(periodo_apuracao, DCTFWEB_CATEGORIA_MENSAL)
    payload = {
        "contratante": {"numero": cnpj_contratante, "tipo": 2},
        "autorPedidoDados": {"numero": cnpj_contratante, "tipo": 2},
        "contribuinte": {"numero": cnpj_empresa, "tipo": 2},
        "pedidoDados": {
            "idSistema": "DCTFWEB", "idServico": "CONSRECIBO32",
            "versaoSistema": "1.0", "dados": json.dumps(dados),
        },
    }
    headers = {
        "Authorization": f"Bearer {tokens['access_token']}",
        "jwt_token": tokens['jwt_token'], "Content-Type": "application/json",
    }
    response = requests.post(f"{GATEWAY_URL}/Consultar", json=payload, headers=headers, timeout=SERPRO_TIMEOUT)
    try:
        resposta = response.json()
    except ValueError:
        resposta = None
    if not response.ok:
        erro = _mensagem_erro_dctfweb(resposta, "Erro ao localizar a última declaração DCTFWeb.")
        return None, erro, resposta or response.text
    dados_resposta = (resposta or {}).get('dados')
    if not dados_resposta:
        erro = _mensagem_erro_dctfweb(resposta, "Nenhuma declaração DCTFWeb foi encontrada para a competência.")
        return None, erro, resposta
    dados_internos = json.loads(dados_resposta) if isinstance(dados_resposta, str) else dados_resposta
    numero = _encontrar_campo_recursivo(dados_internos, 'numeroReciboEntrega')
    if numero in (None, ''):
        numero = _encontrar_campo_recursivo(dados_internos, 'numeroRecibo')
    if numero in (None, ''):
        numero = _encontrar_campo_recursivo(resposta, 'numeroReciboEntrega')
    if numero in (None, ''):
        numero = _encontrar_campo_recursivo(resposta, 'numeroRecibo')
    if numero in (None, ''):
        numero = _extrair_numero_recibo_pdf(dados_internos)
    if numero in (None, ''):
        return None, "O SERPRO não informou o número do recibo da última declaração.", resposta
    return re.sub(r'\D', '', str(numero)), None, None


def obter_documento_dctfweb_serpro(cnpj_empresa, periodo_apuracao, id_servico, numero_recibo=None):
    """Executa um dos três serviços documentais DCTFWeb autorizados pela aplicação."""
    configuracao = DCTFWEB_SERVICOS_DOCUMENTO.get(id_servico)
    if not configuracao:
        return {"sucesso": False, "erro": "Serviço DCTFWeb não permitido."}

    tokens = get_serpro_token()
    if not tokens:
        return {"sucesso": False, **_get_serpro_auth_error()}

    cnpj_empresa = re.sub(r'\D', '', str(cnpj_empresa or ''))
    periodo_apuracao = re.sub(r'\D', '', str(periodo_apuracao or ''))
    numero_recibo = re.sub(r'\D', '', str(numero_recibo or ''))
    cnpj_contratante = re.sub(r'\D', '', str(settings.MEU_ESCRITORIO_CNPJ))

    # GERARGUIA31 exige o recibo. A aplicação o descobre pela consulta da
    # declaração mais recente da competência antes de solicitar a guia.
    if id_servico == 'GERARGUIA31' and not numero_recibo:
        try:
            numero_recibo, erro, detalhes = _consultar_ultimo_recibo_dctfweb(
                tokens, cnpj_empresa, periodo_apuracao, cnpj_contratante
            )
        except (requests.exceptions.RequestException, ValueError, TypeError, json.JSONDecodeError) as e:
            return {"sucesso": False, "erro": "Erro ao localizar a última declaração DCTFWeb.", "detalhes": str(e)}
        if not numero_recibo:
            return {"sucesso": False, "erro": erro, "detalhes": detalhes}

    dados = _dados_periodo_dctfweb(periodo_apuracao, configuracao["categoria"])
    if numero_recibo:
        dados["numeroReciboEntrega"] = int(numero_recibo)
    payload = {
        "contratante": {"numero": cnpj_contratante, "tipo": 2},
        "autorPedidoDados": {"numero": cnpj_contratante, "tipo": 2},
        "contribuinte": {"numero": cnpj_empresa, "tipo": 2},
        "pedidoDados": {
            "idSistema": "DCTFWEB",
            "idServico": id_servico,
            "versaoSistema": "1.0",
            "dados": json.dumps(dados),
        },
    }
    headers = {
        "Authorization": f"Bearer {tokens['access_token']}",
        "jwt_token": tokens['jwt_token'],
        "Content-Type": "application/json",
    }
    url = f"{GATEWAY_URL}/{configuracao['endpoint']}"

    try:
        logger.info("Consultando serviço DCTFWeb %s para a competência %s", id_servico, periodo_apuracao)
        response = requests.post(url, json=payload, headers=headers, timeout=SERPRO_TIMEOUT)
        if response.status_code == 401:
            cache.delete(SERPRO_TOKEN_CACHE_KEY)
            tokens = get_serpro_token()
            if not tokens:
                return {"sucesso": False, **_get_serpro_auth_error("Falha ao renovar token.")}
            headers["Authorization"] = f"Bearer {tokens['access_token']}"
            headers["jwt_token"] = tokens['jwt_token']
            response = requests.post(url, json=payload, headers=headers, timeout=SERPRO_TIMEOUT)

        # O Integra Contador também envia erros funcionais em JSON com status HTTP 4xx.
        try:
            resposta = response.json()
        except ValueError:
            resposta = None
        if not response.ok:
            erro = _mensagem_erro_dctfweb(resposta, "Erro retornado pela API Serpro.")
            return {"sucesso": False, "erro": erro, "detalhes": resposta or response.text}

        dados_resposta = resposta.get('dados') if resposta else None
        if not dados_resposta:
            erro = _mensagem_erro_dctfweb(resposta, "A API não retornou o documento solicitado.")
            return {"sucesso": False, "erro": erro, "detalhes": resposta}

        dados_internos = json.loads(dados_resposta) if isinstance(dados_resposta, str) else dados_resposta
        documentos = _documentos_base64_consdecrec(dados_internos)
        if not documentos:
            return {
                "sucesso": False,
                "erro": "Nenhum PDF foi encontrado na resposta da API Serpro.",
                "detalhes": resposta,
            }

        nome, conteudo = documentos[0]
        nome_padrao = f"{configuracao['nome']}_{cnpj_empresa}_{periodo_apuracao}.pdf"
        # Nomes genéricos inferidos da estrutura são substituídos por um nome útil.
        if nome.lower() in {'pdf.pdf', 'documento.pdf', 'arquivo.pdf', 'conteudo.pdf', 'base64.pdf'}:
            nome = nome_padrao
        return {
            "sucesso": True,
            "file_content": conteudo,
            "filename": nome or nome_padrao,
            "content_type": "application/pdf",
        }
    except requests.exceptions.RequestException as e:
        detalhes = e.response.text if getattr(e, 'response', None) is not None else str(e)
        logger.error("Erro de comunicação no serviço DCTFWeb %s: %s", id_servico, detalhes)
        return {"sucesso": False, "erro": "Erro de comunicação com a API Serpro.", "detalhes": detalhes}
    except (ValueError, TypeError, json.JSONDecodeError) as e:
        logger.error("Resposta inválida do serviço DCTFWeb %s: %s", id_servico, e)
        return {"sucesso": False, "erro": "A API Serpro retornou dados em formato inválido."}


def _requisicao_parcsn(cnpj_empresa, id_servico, endpoint, dados):
    tokens = get_serpro_token()
    if not tokens:
        return None, {"sucesso": False, **_get_serpro_auth_error()}

    cnpj_empresa = re.sub(r'\D', '', str(cnpj_empresa or ''))
    cnpj_contratante = re.sub(r'\D', '', str(settings.MEU_ESCRITORIO_CNPJ))
    payload = {
        "contratante": {"numero": cnpj_contratante, "tipo": 2},
        "autorPedidoDados": {"numero": cnpj_contratante, "tipo": 2},
        "contribuinte": {"numero": cnpj_empresa, "tipo": 2},
        "pedidoDados": {
            "idSistema": "PARCSN", "idServico": id_servico,
            "versaoSistema": "1.0", "dados": dados,
        },
    }
    headers = {
        "Authorization": f"Bearer {tokens['access_token']}",
        "jwt_token": tokens['jwt_token'], "Content-Type": "application/json",
    }
    try:
        response = requests.post(f"{GATEWAY_URL}/{endpoint}", json=payload, headers=headers, timeout=SERPRO_TIMEOUT)
        if response.status_code == 401:
            cache.delete(SERPRO_TOKEN_CACHE_KEY)
            tokens = get_serpro_token()
            if not tokens:
                return None, {"sucesso": False, **_get_serpro_auth_error("Falha ao renovar token.")}
            headers["Authorization"] = f"Bearer {tokens['access_token']}"
            headers["jwt_token"] = tokens['jwt_token']
            response = requests.post(f"{GATEWAY_URL}/{endpoint}", json=payload, headers=headers, timeout=SERPRO_TIMEOUT)
        try:
            resposta = response.json()
        except ValueError:
            resposta = None
        if not response.ok:
            erro = _mensagem_erro_dctfweb(resposta, "Erro retornado pela API Serpro.")
            return None, {"sucesso": False, "erro": erro, "detalhes": resposta or response.text}
        return resposta, None
    except requests.exceptions.RequestException as e:
        detalhes = e.response.text if getattr(e, 'response', None) is not None else str(e)
        return None, {"sucesso": False, "erro": "Erro de comunicação com a API Serpro.", "detalhes": detalhes}


def consultar_parcelas_parcsn_serpro(cnpj_empresa):
    """Consulta parcelas do parcelamento ordinário disponíveis para emissão."""
    resposta, erro = _requisicao_parcsn(cnpj_empresa, 'PARCELASPARAGERAR162', 'Consultar', '')
    if erro:
        return erro
    dados_resposta = (resposta or {}).get('dados')
    if not dados_resposta:
        mensagem = _mensagem_erro_dctfweb(resposta, "Nenhuma parcela disponível para emissão.")
        return {"sucesso": False, "erro": mensagem, "detalhes": resposta}
    try:
        dados = json.loads(dados_resposta) if isinstance(dados_resposta, str) else dados_resposta
        parcelas = dados.get('listaParcelas') or dados.get('listaParcela') or []
        return {"sucesso": True, "parcelas": parcelas}
    except (ValueError, TypeError, json.JSONDecodeError) as e:
        return {"sucesso": False, "erro": "A API retornou a lista de parcelas em formato inválido.", "detalhes": str(e)}


def gerar_das_parcsn_serpro(cnpj_empresa, parcela_para_emitir):
    """Emite o DAS de uma parcela ordinária pelo GERARDAS161."""
    dados = json.dumps({"parcelaParaEmitir": int(parcela_para_emitir)})
    resposta, erro = _requisicao_parcsn(cnpj_empresa, 'GERARDAS161', 'Emitir', dados)
    if erro:
        return erro
    dados_resposta = (resposta or {}).get('dados')
    if not dados_resposta:
        mensagem = _mensagem_erro_dctfweb(resposta, "A API não retornou o DAS da parcela.")
        return {"sucesso": False, "erro": mensagem, "detalhes": resposta}
    try:
        dados_internos = json.loads(dados_resposta) if isinstance(dados_resposta, str) else dados_resposta
        documentos = _documentos_base64_consdecrec(dados_internos)
        if not documentos:
            return {"sucesso": False, "erro": "Nenhum PDF foi encontrado na resposta da API.", "detalhes": resposta}
        _, conteudo = documentos[0]
        return {
            "sucesso": True, "file_content": conteudo,
            "filename": f"DAS_Parcelamento_{cnpj_empresa}_{parcela_para_emitir}.pdf",
            "content_type": "application/pdf",
        }
    except (ValueError, TypeError, json.JSONDecodeError) as e:
        return {"sucesso": False, "erro": "A API retornou o DAS em formato inválido.", "detalhes": str(e)}


def _set_serpro_auth_error(erro, detalhes=None):
    error_data = {"erro": erro, "detalhes": detalhes}
    cache.set(SERPRO_AUTH_ERROR_CACHE_KEY, error_data, timeout=300)
    return error_data


def _get_serpro_auth_error(default_message="Falha na autenticação com a API Serpro."):
    return cache.get(SERPRO_AUTH_ERROR_CACHE_KEY) or {"erro": default_message, "detalhes": None}


def _resolve_serpro_cert_info():
    cert_public_path = os.path.expandvars(os.path.expanduser(getattr(settings, 'SERPRO_CERT_PUBLIC_PATH', '') or ''))
    cert_private_key_path = os.path.expandvars(os.path.expanduser(getattr(settings, 'SERPRO_CERT_PRIVATE_KEY_PATH', '') or ''))

    missing_config = []
    if not getattr(settings, 'SERPRO_CONSUMER_KEY', ''):
        missing_config.append('SERPRO_CONSUMER_KEY')
    if not getattr(settings, 'SERPRO_CONSUMER_SECRET', ''):
        missing_config.append('SERPRO_CONSUMER_SECRET')
    if not cert_public_path:
        missing_config.append('SERPRO_CERT_PUBLIC_PATH')
    if not cert_private_key_path:
        missing_config.append('SERPRO_CERT_PRIVATE_KEY_PATH')
    if missing_config:
        return None, _set_serpro_auth_error(
            "Configuração SERPRO incompleta.",
            f"Variáveis ausentes: {', '.join(missing_config)}."
        )

    missing_files = [path for path in (cert_public_path, cert_private_key_path) if not os.path.exists(path)]
    if missing_files:
        return None, _set_serpro_auth_error(
            "Certificado SERPRO não encontrado.",
            "Confira os caminhos em SERPRO_CERT_PUBLIC_PATH e SERPRO_CERT_PRIVATE_KEY_PATH: "
            + "; ".join(missing_files)
        )

    return (cert_public_path, cert_private_key_path), None

def get_serpro_token():
    """Obtém e gerencia os tokens de autenticação da API Serpro."""
    tokens = cache.get(SERPRO_TOKEN_CACHE_KEY)
    if tokens:
        logger.info("Tokens da API Serpro encontrados no cache.")
        return tokens
    logger.info("Tokens não encontrados ou expirados. Solicitando novos tokens...")
    try:
        cert_info, cert_error = _resolve_serpro_cert_info()
        if cert_error:
            logger.error(f"{cert_error['erro']} {cert_error.get('detalhes') or ''}")
            return None

        credentials = f"{settings.SERPRO_CONSUMER_KEY}:{settings.SERPRO_CONSUMER_SECRET}"
        encoded_credentials = base64.b64encode(credentials.encode()).decode()
        headers = { "Authorization": f"Basic {encoded_credentials}", "Content-Type": "application/x-www-form-urlencoded", "Role-Type": "TERCEIROS" }
        data = {"grant_type": "client_credentials"}
        response = requests.post(AUTH_URL, headers=headers, data=data, cert=cert_info, timeout=SERPRO_TIMEOUT)
        response.raise_for_status()
        token_data = response.json()
        tokens = {'access_token': token_data.get('access_token'), 'jwt_token': token_data.get('jwt_token')}
        if not all(tokens.values()):
            logger.error(f"Falha ao extrair tokens da resposta: {token_data}")
            _set_serpro_auth_error("Falha ao extrair tokens da resposta do SERPRO.", token_data)
            return None
        expires_in = token_data.get('expires_in', 3600)
        cache.delete(SERPRO_AUTH_ERROR_CACHE_KEY)
        cache.set(SERPRO_TOKEN_CACHE_KEY, tokens, timeout=(expires_in - 60))
        logger.info("Novos tokens da API Serpro obtidos com sucesso.")
        return tokens
    except requests.exceptions.HTTPError as e:
        status_code = e.response.status_code if e.response is not None else None
        response_text = e.response.text if e.response is not None else str(e)
        if status_code == 495:
            error = _set_serpro_auth_error(
                "Certificado digital recusado pelo SERPRO.",
                "O endpoint de autenticação retornou 495 SSL Certificate Error. "
                "Verifique se o certificado A1 está válido, pertence ao contratante/autorizado, "
                "e se o PEM público corresponde exatamente à chave privada configurada."
            )
        else:
            error = _set_serpro_auth_error("Erro HTTP ao solicitar token SERPRO.", response_text)
        logger.error(f"Erro ao solicitar token: {error['erro']} {error.get('detalhes') or ''}")
        return None
    except requests.exceptions.SSLError as e:
        error = _set_serpro_auth_error(
            "Erro SSL ao conectar no SERPRO.",
            "Confira o certificado cliente e a chave privada configurados. "
            f"Detalhes técnicos: {e}"
        )
        logger.error(f"Erro ao solicitar token: {error['erro']} {error.get('detalhes') or ''}")
        return None
    except requests.exceptions.RequestException as e:
        detalhes = e.response.text if hasattr(e, 'response') and e.response is not None else str(e)
        error = _set_serpro_auth_error("Erro de comunicação ao solicitar token SERPRO.", detalhes)
        logger.error(f"Erro ao solicitar token: {error['erro']} {error.get('detalhes') or ''}")
        return None
    except Exception as e:
        error = _set_serpro_auth_error("Erro inesperado ao solicitar token SERPRO.", str(e))
        logger.error(f"Erro ao solicitar token: {error['erro']} {error.get('detalhes') or ''}")
        return None

def orquestrar_consulta_extrato(cnpj_empresa, periodo_apuracao):
    """
    Orquestra o novo fluxo de 2 passos para obter o extrato de um mês específico.
    1. Usa CONSDECLARACAO13 para obter a lista de DAS do ano.
    2. Encontra o DAS do mês desejado.
    3. Usa CONSEXTRATO16 para obter o PDF do extrato daquele DAS.
    """
    cnpj_empresa = re.sub(r'\D', '', str(cnpj_empresa or ''))
    periodo_apuracao = re.sub(r'\D', '', str(periodo_apuracao or ''))
    if len(cnpj_empresa) != 14:
        return {"sucesso": False, "erro": "Informe um CNPJ válido com 14 dígitos."}
    if not re.fullmatch(r'\d{4}(0[1-9]|1[0-2])', periodo_apuracao):
        return {"sucesso": False, "erro": "Informe uma competência válida no formato MM/AAAA."}

    tokens = get_serpro_token()
    if not tokens:
        return {"sucesso": False, **_get_serpro_auth_error()}
    
    # --- PASSO A: Buscar a lista de declarações do ano ---
    ano_calendario = periodo_apuracao[:4] # Extrai o ano "YYYY" de "YYYYMM"
    
    url_consulta_ano = f"{GATEWAY_URL}/Consultar"
    headers = {
        "Authorization": f"Bearer {tokens['access_token']}",
        "jwt_token": tokens['jwt_token'],
        "Content-Type": "application/json"
    }
    cnpj_contratante = settings.MEU_ESCRITORIO_CNPJ
    payload_lista_declaracoes = {
        "contratante": {"numero": cnpj_contratante, "tipo": 2},
        "autorPedidoDados": {"numero": cnpj_contratante, "tipo": 2},
        "contribuinte": {"numero": cnpj_empresa, "tipo": 2},
        "pedidoDados": {
            "idSistema": "PGDASD",
            "idServico": "CONSDECLARACAO13",
            "versaoSistema": "1.0",
            "dados": json.dumps({"anoCalendario": ano_calendario})
        }
    }

    try:
        logger.info(f"Passo A - Buscando lista de declarações para o ano {ano_calendario}")
        response_lista = _post_serpro_com_retry(
            url_consulta_ano, payload_lista_declaracoes, headers,
            'consultar as declarações', periodo_apuracao,
        )
        if not response_lista.ok:
            erro = _erro_http_serpro(response_lista, 'consultar as declarações', periodo_apuracao)
            logger.error('Falha no CONSDECLARACAO13: HTTP %s - %s', response_lista.status_code, response_lista.text[:2000])
            return {"sucesso": False, "erro": erro}
        response_data_lista = response_lista.json()
        logger.info(f"Resposta do Passo A (Lista): {response_data_lista}")

        # --- PASSO B: Encontrar o numeroDas para o mês desejado ---
        numero_das_alvo = None
        dados_lista_str = response_data_lista.get('dados')
        if dados_lista_str:
            dados_lista = json.loads(dados_lista_str)
            periodos = dados_lista.get('periodos', [])
            for periodo in periodos:
                if str(periodo.get('periodoApuracao')) == periodo_apuracao:
                    # Encontramos o mês correto, agora procuramos o último DAS gerado
                    operacoes = periodo.get('operacoes', [])
                    for op in reversed(operacoes): # Começa do final para pegar a última geração
                        if op.get('tipoOperacao') == 'Geração de DAS' and op.get('indiceDas'):
                            numero_das_alvo = op['indiceDas'].get('numeroDas')
                            if numero_das_alvo:
                                logger.info(f"Encontrado numeroDas '{numero_das_alvo}' para o período {periodo_apuracao}")
                                break # Para o loop interno
                    break # Para o loop externo

        if not numero_das_alvo:
            return {
                "sucesso": False,
                "erro": (
                    f"Não existe DAS gerado para a competência {_periodo_legivel(periodo_apuracao)}. "
                    "Verifique se a declaração do período já foi transmitida e se houve imposto a pagar."
                ),
            }

        # --- PASSO C: Usar o numeroDas para obter o PDF do extrato ---
        url_extrato = f"{GATEWAY_URL}/Consultar"
        payload_extrato = {
            "contratante": {"numero": cnpj_contratante, "tipo": 2},
            "autorPedidoDados": {"numero": cnpj_contratante, "tipo": 2},
            "contribuinte": {"numero": cnpj_empresa, "tipo": 2},
            "pedidoDados": { "idSistema": "PGDASD", "idServico": "CONSEXTRATO16", "versaoSistema": "1.0", "dados": json.dumps({"numeroDas": numero_das_alvo}) }
        }

        logger.info(f"Passo C - Buscando PDF do extrato para o DAS '{numero_das_alvo}'")
        response_pdf = _post_serpro_com_retry(
            url_extrato, payload_extrato, headers,
            'consultar o extrato do DAS', periodo_apuracao,
        )
        if not response_pdf.ok:
            erro = _erro_http_serpro(response_pdf, 'consultar o extrato do DAS', periodo_apuracao)
            logger.error(
                'Falha no CONSEXTRATO16 para DAS %s: HTTP %s - %s',
                numero_das_alvo, response_pdf.status_code, response_pdf.text[:2000],
            )
            return {"sucesso": False, "erro": erro}
        
        # O serviço CONSEXTRATO16 retorna um JSON com o PDF em Base64
        response_pdf_data = response_pdf.json()
        dados_pdf_str = response_pdf_data.get('dados')
        if not dados_pdf_str:
            return {
                "sucesso": False,
                "erro": _mensagem_serpro(response_pdf_data) or (
                    f"O SERPRO localizou o DAS de {_periodo_legivel(periodo_apuracao)}, "
                    "mas não disponibilizou o PDF do extrato. Tente novamente mais tarde."
                ),
            }

        dados_pdf = json.loads(dados_pdf_str)
        pdf_base64 = dados_pdf.get('extrato', {}).get('pdf')
        if not pdf_base64:
            return {"sucesso": False, "erro": "O SERPRO respondeu à consulta, mas não enviou o PDF do extrato."}
        
        pdf_content = base64.b64decode(pdf_base64)
        filename = dados_pdf.get('extrato', {}).get('nomeArquivo', f"Extrato_{cnpj_empresa}_{periodo_apuracao}.pdf")
        
        return {"sucesso": True, "pdf_content": pdf_content, "filename": filename}

    except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as e:
        logger.error("SERPRO inacessível durante consulta do extrato: %s", e)
        return {"sucesso": False, "erro": "Não foi possível conectar ao SERPRO. Verifique a conexão e tente novamente em alguns minutos."}
    except (ValueError, TypeError, json.JSONDecodeError, base64.binascii.Error) as e:
        logger.error("Resposta inválida durante consulta do extrato: %s", e)
        return {"sucesso": False, "erro": "O SERPRO retornou uma resposta incompleta ou inválida. Tente novamente mais tarde."}
    except Exception as e:
        logger.exception("Erro inesperado no fluxo de consulta de extrato: %s", e)
        return {"sucesso": False, "erro": "Não foi possível concluir a consulta do extrato. Tente novamente; se persistir, contate o suporte."}

def gerar_das_serpro(cnpj_empresa, periodo_apuracao):
    """
    Chama a API Serpro usando o serviço GERARDAS12 para gerar o DAS de um período específico,
    retornando o PDF quando houver guia e uma mensagem funcional quando não houver débito.
    """
    cnpj_empresa = re.sub(r'\D', '', str(cnpj_empresa or ''))
    periodo_apuracao = re.sub(r'\D', '', str(periodo_apuracao or ''))
    if len(cnpj_empresa) != 14:
        return {"sucesso": False, "erro": "Informe um CNPJ válido com 14 dígitos."}
    if not re.fullmatch(r'\d{4}(0[1-9]|1[0-2])', periodo_apuracao):
        return {"sucesso": False, "erro": "Informe uma competência válida no formato MM/AAAA."}

    tokens = get_serpro_token()
    if not tokens:
        return {"sucesso": False, **_get_serpro_auth_error()}

    url = f"{GATEWAY_URL}/Emitir"
    headers = {
        "Authorization": f"Bearer {tokens['access_token']}",
        "jwt_token": tokens['jwt_token'],
        "Content-Type": "application/json"
    }
    
    cnpj_contratante = settings.MEU_ESCRITORIO_CNPJ
    
    payload = {
        "contratante": {"numero": cnpj_contratante, "tipo": 2},
        "autorPedidoDados": {"numero": cnpj_contratante, "tipo": 2},
        "contribuinte": {"numero": cnpj_empresa, "tipo": 2},
        "pedidoDados": {
            "idSistema": "PGDASD",
            "idServico": "GERARDAS12",
            "versaoSistema": "1.0",
            "dados": json.dumps({"periodoApuracao": periodo_apuracao})
        }
    }

    logger.info(f"Enviando payload para GERAR DAS: {json.dumps(payload, indent=2)}")

    try:
        response = _post_serpro_com_retry(
            url, payload, headers, 'gerar o DAS', periodo_apuracao,
        )
        
        if response.status_code == 401:
            logger.warning("Token expirado (401). Renovando e tentando novamente.")
            cache.delete(SERPRO_TOKEN_CACHE_KEY)
            tokens = get_serpro_token()
            if not tokens:
                return {"sucesso": False, **_get_serpro_auth_error("Falha ao renovar token.")}
            headers["Authorization"] = f"Bearer {tokens['access_token']}"
            headers["jwt_token"] = tokens['jwt_token']
            response = _post_serpro_com_retry(
                url, payload, headers, 'gerar o DAS', periodo_apuracao,
            )

        if not response.ok:
            erro = _erro_http_serpro(response, 'gerar o DAS', periodo_apuracao)
            logger.error('Falha no GERARDAS12: HTTP %s - %s', response.status_code, response.text[:2000])
            return {"sucesso": False, "erro": erro}

        response_data = response.json()
        logger.info(f"Resposta da API Serpro: {json.dumps(response_data, indent=2)}")

        mensagens = response_data.get('mensagens', [])
        dados_str = response_data.get('dados')

        # MSG_E0139 é uma conclusão válida do serviço e não contém PDF.
        if any('MSG_E0139' in msg.get('codigo', '') for msg in mensagens):
            return {
                "sucesso": False,
                "erro": (
                    f"Não há DAS a emitir para a competência {_periodo_legivel(periodo_apuracao)}, "
                    "pois o SERPRO informou que não existe valor devido."
                ),
            }

        # Verifica se há sucesso na resposta
        if not any('sucesso' in msg.get('texto', '').lower() for msg in mensagens):
            error_message = _mensagem_serpro(response_data) or "O SERPRO não informou por que o DAS não pôde ser gerado."
            return {"sucesso": False, "erro": error_message}

        # Caso de sucesso com débitos
        if not dados_str:
            return {"sucesso": False, "erro": "O SERPRO confirmou a solicitação, mas não enviou o PDF do DAS. Tente novamente mais tarde."}
        
        dados = json.loads(dados_str)
        if isinstance(dados, list) and len(dados) > 0:
            dados_item = dados[0]  # Extrai o primeiro item da lista
            pdf_base64 = dados_item.get('pdf') or dados_item.get('extrato', {}).get('pdf')
            if not pdf_base64:
                return {"sucesso": False, "erro": "O SERPRO retornou os dados da guia, mas o PDF não estava presente."}
            
            pdf_content = base64.b64decode(pdf_base64)
            filename = dados_item.get('nomeArquivo', f"DAS_{cnpj_empresa}_{periodo_apuracao}.pdf")
            logger.info(f"PDF do DAS gerado com sucesso para {cnpj_empresa}/{periodo_apuracao}.")
            return {"sucesso": True, "pdf_content": pdf_content, "filename": filename}
        else:
            return {"sucesso": False, "erro": "O SERPRO retornou a guia em um formato inesperado. Tente novamente mais tarde."}

    except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as e:
        logger.error("SERPRO inacessível durante geração do DAS: %s", e)
        return {"sucesso": False, "erro": "Não foi possível conectar ao SERPRO. Verifique a conexão e tente novamente em alguns minutos."}
    except (ValueError, TypeError, json.JSONDecodeError, base64.binascii.Error) as e:
        logger.error("Resposta inválida durante geração do DAS: %s", e)
        return {"sucesso": False, "erro": "O SERPRO retornou uma resposta incompleta ou inválida. Tente novamente mais tarde."}
    except requests.exceptions.RequestException as e:
        logger.error("Erro HTTP inesperado durante geração do DAS: %s", e)
        return {"sucesso": False, "erro": "Não foi possível concluir a comunicação com o SERPRO. Tente novamente mais tarde."}
    except Exception as e:
        logger.exception("Erro inesperado ao gerar DAS: %s", e)
        return {"sucesso": False, "erro": "Não foi possível concluir a geração do DAS. Tente novamente; se persistir, contate o suporte."}
    
def obter_dados_extrato_serpro(cnpj_empresa, periodo_apuracao):
    """
    Faz uma ÚNICA chamada à API com o serviço GERARDAS12 para obter
    os dados do extrato de um período de apuração.
    Trata tanto respostas com dados quanto respostas de aviso (ex: sem valor devido).
    """
    tokens = get_serpro_token()
    if not tokens:
        return {"sucesso": False, **_get_serpro_auth_error()}

    url = f"{GATEWAY_URL}/Emitir" # O serviço GERARDAS12 usa o endpoint /Emitir
    headers = {
        "Authorization": f"Bearer {tokens['access_token']}",
        "jwt_token": tokens['jwt_token'],
        "Content-Type": "application/json"
    }
    cnpj_contratante = settings.MEU_ESCRITORIO_CNPJ
    
    payload = {
      "contratante": {"numero": cnpj_contratante, "tipo": 2},
      "autorPedidoDados": {"numero": cnpj_contratante, "tipo": 2},
      "contribuinte": {"numero": cnpj_empresa, "tipo": 2},
      "pedidoDados": {
        "idSistema": "PGDASD",
        "idServico": "GERARDAS12", # Usamos este serviço que retorna todos os dados
        "versaoSistema": "1.0",
        "dados": json.dumps({"periodoApuracao": periodo_apuracao})
      }
    }

    logger.info(f"Enviando payload para obter dados de extrato: {json.dumps(payload, indent=2)}")

    try:
        response = requests.post(url, json=payload, headers=headers, timeout=SERPRO_TIMEOUT)
        
        if response.status_code == 401:
            logger.warning("Token expirado (401). Renovando...")
            cache.delete(SERPRO_TOKEN_CACHE_KEY)
            tokens = get_serpro_token()
            if not tokens: return {"sucesso": False, **_get_serpro_auth_error("Falha ao renovar token.")}
            headers["Authorization"] = f"Bearer {tokens['access_token']}"
            headers["jwt_token"] = tokens['jwt_token']
            response = requests.post(url, json=payload, headers=headers, timeout=SERPRO_TIMEOUT)

        response.raise_for_status()
        
        response_data = response.json()
        logger.info(f"Resposta da consulta de extrato recebida: {response_data}")

        mensagens = response_data.get('mensagens', [])
        
        # Primeiro, verifica se há uma mensagem de aviso de "sem valor devido"
        if any('MSG_E0139' in msg.get('codigo', '') for msg in mensagens):
            texto_aviso = mensagens[0].get('texto', 'Não foi gerado DAS por não haver valor devido.')
            return {"sucesso": False, "erro": texto_aviso}

        # Se não, verifica se há uma mensagem genérica de sucesso
        if not any('sucesso' in msg.get('texto', '').lower() for msg in mensagens):
             error_message = mensagens[0].get('texto') if mensagens else "A API Serpro retornou um erro não especificado."
             return {"sucesso": False, "erro": error_message}

        # Se houve sucesso, esperamos que o campo 'dados' contenha o extrato
        dados_str = response_data.get('dados')
        if not dados_str or dados_str == '[]':
            return {"sucesso": False, "erro": "A API retornou sucesso, mas não há dados de extrato para este período."}
        
        dados_internos = json.loads(dados_str)
        
        if isinstance(dados_internos, list) and len(dados_internos) > 0:
            return {"sucesso": True, "extrato_data": dados_internos[0]}
        else:
            return {"sucesso": False, "erro": "Formato de dados do extrato inesperado."}

    except requests.exceptions.RequestException as e:
        logger.error(f"Erro na requisição para obter extrato: {e}")
        detalhes_erro = e.response.text if hasattr(e, 'response') and e.response is not None else str(e)
        return {"sucesso": False, "erro": "Erro de comunicação com a API Serpro.", "detalhes": detalhes_erro}
    except Exception as e:
        logger.error(f"Erro ao processar resposta do extrato: {e}")
        return {"sucesso": False, "erro": "Erro ao ler a resposta da API Serpro."}
    
def obter_numero_declaracao_original(tokens, cnpj_empresa, periodo_apuracao):
    """
    PASSO A: Usa o serviço CONSDECLARACAO13 para encontrar o número da declaração original de um período.
    """
    url = f"{GATEWAY_URL}/Consultar"
    headers = {"Authorization": f"Bearer {tokens['access_token']}", "jwt_token": tokens['jwt_token'], "Content-Type": "application/json"}
    cnpj_contratante = settings.MEU_ESCRITORIO_CNPJ
    payload = {
      "contratante": {"numero": cnpj_contratante, "tipo": 2},
      "autorPedidoDados": {"numero": cnpj_contratante, "tipo": 2},
      "contribuinte": {"numero": cnpj_empresa, "tipo": 2},
      "pedidoDados": {
        "idSistema": "PGDASD",
        "idServico": "CONSDECLARACAO13",
        "versaoSistema": "1.0",
        "dados": json.dumps({"periodoApuracao": periodo_apuracao})
      }
    }
    logger.info(f"Passo A - Buscando número da declaração original para {periodo_apuracao}")
    response = requests.post(url, json=payload, headers=headers, timeout=SERPRO_TIMEOUT)
    response.raise_for_status()
    response_data = response.json()

    if not any('sucesso' in msg.get('texto', '').lower() for msg in response_data.get('mensagens', [])):
        return None, response_data.get('mensagens', [{}])[0].get('texto')

    dados = json.loads(response_data.get('dados', '{}'))
    operacoes = dados.get('periodos', [{}])[0].get('operacoes', [])
    
    for op in operacoes:
        if op.get('tipoOperacao') == 'Original' and op.get('indiceDeclaracao'):
            numero_declaracao = op['indiceDeclaracao'].get('numeroDeclaracao')
            if numero_declaracao:
                logger.info(f"Número da declaração original encontrado: {numero_declaracao}")
                return numero_declaracao, None
    return None, "Declaração original não encontrada para este período."

def obter_extrato_pdf_serpro(cnpj_empresa, numero_das):
    """
    Chama o serviço CONSEXTRATO16 para obter o PDF de um extrato de DAS existente.
    Agora, esta função é responsável por obter o token.
    """
    # CHAMA A FUNÇÃO DE OBTER TOKEN INTERNAMENTE
    tokens = get_serpro_token()
    if not tokens:
        # A get_serpro_token já loga o erro, aqui apenas retornamos o resultado
        return {"sucesso": False, **_get_serpro_auth_error("Falha na autenticação com a API Serpro ao buscar extrato.")}

    url = f"{GATEWAY_URL}/Consultar"
    headers = {
        "Authorization": f"Bearer {tokens['access_token']}",
        "jwt_token": tokens['jwt_token'],
        "Content-Type": "application/json"
    }
    
    cnpj_contratante = settings.MEU_ESCRITORIO_CNPJ

    payload = {
        "contratante": { "numero": cnpj_contratante, "tipo": 2 },
        "autorPedidoDados": { "numero": cnpj_contratante, "tipo": 2 },
        "contribuinte": { "numero": cnpj_empresa, "tipo": 2 },
        "pedidoDados": {
            "idSistema": "PGDASD",
            "idServico": "CONSEXTRATO16",
            "versaoSistema": "1.0",
            "dados": json.dumps({ "numeroDas": numero_das })
        }
    }
    logger.info(f"Enviando payload para obter PDF do EXTRATO: {json.dumps(payload, indent=2)}")

    try:
        # ... O restante da lógica desta função (o bloco try/except) permanece EXATAMENTE O MESMO ...
        response = requests.post(url, json=payload, headers=headers, timeout=SERPRO_TIMEOUT)
        response.raise_for_status()

        response_data = response.json()
        logger.info(f"Resposta da consulta de PDF do extrato recebida.")
        
        if not any(msg.get('codigo') == '[Sucesso-PGDASD]' for msg in response_data.get('mensagens', [])):
            return {"sucesso": False, "erro": "API Serpro indicou falha ao consultar o extrato em PDF.", "detalhes": response_data}

        dados_str = response_data.get('dados')
        if not dados_str:
            return {"sucesso": False, "erro": "Campo 'dados' não encontrado na resposta da consulta do PDF.", "detalhes": response_data}
        
        dados = json.loads(dados_str)
        extrato_data = dados.get('extrato', {})
        pdf_base64_string = extrato_data.get('pdf')
        nome_do_arquivo = extrato_data.get('nomeArquivo', f"Extrato_{cnpj_empresa}_{numero_das}.pdf")

        if not pdf_base64_string:
            return {"sucesso": False, "erro": "Campo 'pdf' com o PDF em Base64 não foi encontrado na resposta.", "detalhes": dados}

        pdf_content_bytes = base64.b64decode(pdf_base64_string)
        logger.info(f"PDF do Extrato {numero_das} decodificado com sucesso.")
        
        return {"sucesso": True, "pdf_content": pdf_content_bytes, "filename": nome_do_arquivo}
    
    except Exception as e:
        logger.error(f"Erro no processo de obtenção do PDF do extrato: {e}")
        detalhes_erro = e.response.text if hasattr(e, 'response') and e.response is not None else str(e)
        return {"sucesso": False, "erro": "Erro de comunicação ou resposta inválida da API Serpro ao buscar PDF.", "detalhes": detalhes_erro}

def gerar_e_enviar_das(cnpj_empresa, periodo_apuracao=None, request=None, template_name="enviar_sn"):
    """
    Gera o DAS para o mês anterior ao atual, envia automaticamente via WhatsApp,
    marca o campo simples_nacional da empresa como True, cria notificações e registra no histórico.
    """
    # Configurar locale para português do Brasil
    locale.setlocale(locale.LC_TIME, 'pt_BR.UTF-8')

    try:
        # Validar CNPJ
        if not cnpj_empresa:
            logger.error("CNPJ não fornecido.")
            return {"sucesso": False, "erro": "CNPJ é obrigatório."}

        # Normalizar CNPJ
        from .utils import normalize_cnpj
        cnpj_empresa_clean = normalize_cnpj(cnpj_empresa)
        if len(cnpj_empresa_clean) != 14:
            logger.error(f"CNPJ inválido: {cnpj_empresa_clean}")
            return {"sucesso": False, "erro": "CNPJ inválido. Deve conter 14 caracteres."}
        
        cnpj_empresa_formatted = (
            f"{cnpj_empresa_clean[:2]}.{cnpj_empresa_clean[2:5]}.{cnpj_empresa_clean[5:8]}/"
            f"{cnpj_empresa_clean[8:12]}-{cnpj_empresa_clean[12:]}"
        )
        logger.info(f"Buscando empresa com CNPJ: {cnpj_empresa_formatted}")

        # Buscar empresa
        try:
            empresa = Empresa.objects.get(cnpj=cnpj_empresa_formatted)
        except ObjectDoesNotExist:
            logger.error(f"Empresa com CNPJ {cnpj_empresa_formatted} não encontrada.")
            return {"sucesso": False, "erro": f"Empresa com CNPJ {cnpj_empresa_formatted} não encontrada."}

        # Validar telefone
        if not empresa.telefone:
            logger.error(f"A empresa {empresa.nome} não possui número de telefone cadastrado.")
            return {"sucesso": False, "erro": f"A empresa {empresa.nome} não possui número de telefone cadastrado."}

        telefone = empresa.telefone
        if not telefone.startswith('+'):
            telefone = f'+{telefone}'
        logger.info(f"Número de telefone normalizado: {telefone}")

        # Definir período de apuração (mês anterior)
        if not periodo_apuracao:
            data_mes_atual = datetime.now().replace(day=1)
            data_mes_anterior = data_mes_atual - relativedelta(months=1)
            periodo_apuracao = data_mes_anterior.strftime('%m/%Y')  # Formato MM/YYYY
            periodo_apuracao_alt = data_mes_anterior.strftime('%Y%m')  # Formato YYYYMM para compatibilidade
            mes_passado = data_mes_anterior.strftime('%B/%Y')  # Ex.: "Agosto/2025" em português
            logger.info(f"Período de apuração definido como mês anterior: {periodo_apuracao}")
        else:
            periodo_apuracao_alt = ''.join(filter(str.isdigit, periodo_apuracao))  # Para compatibilidade com YYYYMM
            logger.info(f"Período de apuração fornecido: {periodo_apuracao}")
            # Calcular mês anterior a partir de periodo_apuracao
            mes_ano = periodo_apuracao.split('/')
            if len(mes_ano) == 2:
                data = datetime.strptime(periodo_apuracao, '%m/%Y')
                data_mes_anterior = data.replace(day=1) - relativedelta(months=1)
                mes_passado = data_mes_anterior.strftime('%B/%Y')  # Em português
            else:
                data_mes_anterior = datetime.now().replace(day=1) - relativedelta(months=1)
                mes_passado = data_mes_anterior.strftime('%B/%Y')  # Fallback para mês anterior atual

        # Tentar gerar DAS com formato MM/YYYY, depois com YYYYMM se necessário
        das_result = gerar_das_serpro(cnpj_empresa_clean, periodo_apuracao)
        if not das_result["sucesso"]:
            logger.info(f"Tentando formato alternativo de período: {periodo_apuracao_alt}")
            das_result = gerar_das_serpro(cnpj_empresa_clean, periodo_apuracao_alt)
            if not das_result["sucesso"]:
                logger.error(f"Falha ao gerar DAS: {das_result['erro']}")
                return das_result

        pdf_content = das_result["pdf_content"]
        filename = das_result["filename"]

        # Processar o arquivo PDF
        with tempfile.NamedTemporaryFile(delete=False, suffix='.pdf') as temp_file:
            temp_file.write(pdf_content)
            temp_file_path = temp_file.name

        try:
            media_id, _ = upload_media_to_whatsapp(temp_file_path, filename)
            if not media_id:
                logger.error("Falha ao fazer upload do PDF para o WhatsApp.")
                HistoricoEnvios.objects.create(
                    remetente=telefone,
                    arquivo=filename,
                    status='falha',
                    data_envio=timezone.now(),
                    usuario=None,
                    erro="Falha ao fazer upload do PDF para o WhatsApp.",
                    empresa=empresa,
                )
                return {"sucesso": False, "erro": "Falha ao fazer upload do PDF para o WhatsApp."}

            # Envia o template com parâmetros dinâmicos
            template_params = {
                "period_month": mes_passado  # Para enviar_sn e enviar_dp
            }
            message_id, error = send_whatsapp_document_template_message(
                recipient_number=telefone,
                document_media_id=media_id,
                document_filename=filename,
                template_params=template_params,
                template_name=template_name,
                company_name=empresa.nome,
            )

            if not message_id:
                logger.error(f"Falha ao enviar o DAS via WhatsApp: {error}")
                HistoricoEnvios.objects.create(
                    remetente=telefone,
                    arquivo=filename,
                    status='falha',
                    data_envio=timezone.now(),
                    usuario=None,
                    erro=f"Falha ao enviar o DAS via WhatsApp: {error}",
                    empresa=empresa,
                )
                return {"sucesso": False, "erro": f"Falha ao enviar o DAS via WhatsApp: {error}"}

            # Marcar simples_nacional como True
            empresa.simples_nacional = True
            empresa.save()
            logger.info(f"Campo simples_nacional marcado como True para a empresa {empresa.nome}.")

            # Criar notificação para todos os funcionários associados
            users_to_notify = Funcionario.objects.filter(usercompanyaccess__empresa=empresa)
            logger.info(f"Enviando DAS para '{empresa.nome}'. Usuários a notificar: {[user.username for user in users_to_notify]}")
            for user in users_to_notify:
                Notificacao.objects.create(
                    destinatario=user,
                    mensagem=f"DAS de {periodo_apuracao} enviado para a empresa '{empresa.nome}'."
                )
            logger.info(f"Notificações criadas para envio do DAS da empresa '{empresa.nome}'.")

            # Registrar no histórico com o usuário autenticado
            usuario = None
            if request and hasattr(request, 'user') and not request.user.is_anonymous:
                try:
                    usuario = Funcionario.objects.get(id=request.user.id)
                except ObjectDoesNotExist:
                    logger.warning(f"Usuário {request.user} não encontrado como Funcionario.")
            HistoricoEnvios.objects.create(
                remetente=telefone,
                arquivo=filename,
                status='sucesso',
                message_id=message_id,
                data_envio=timezone.now(),
                usuario=usuario
            )
            logger.info(f"DAS enviado com sucesso para {empresa.nome} ({cnpj_empresa_formatted}) via WhatsApp. Registro no histórico criado.")

            return {
                "sucesso": True,
                "mensagem": f"DAS de {periodo_apuracao} enviado com sucesso para {empresa.nome}.",
                "filename": filename,
                "message_id": message_id
            }
        finally:
            if os.path.exists(temp_file_path):
                os.unlink(temp_file_path)
    except Exception as e:
        logger.error(f"Erro ao gerar e enviar DAS: {e}")
        HistoricoEnvios.objects.create(
            remetente=telefone if 'telefone' in locals() else None,
            arquivo=filename if 'filename' in locals() else None,
            status='falha',
            data_envio=timezone.now(),
            usuario=None,
            erro=f"Erro ao processar a geração e envio do DAS via WhatsApp: {str(e)}"
        )
        return {"sucesso": False, "erro": "Erro ao processar a geração e envio do DAS via WhatsApp."}


    
