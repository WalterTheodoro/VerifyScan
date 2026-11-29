"""Chama as duas bases de reputação de verdade e mostra um relatório datado (ADR-0028).

NÃO roda no CI: chama a rede. As chaves vêm do ambiente, pelo mesmo `Settings` da aplicação, e
nunca são impressas nem gravadas: de uma falha sai só o tipo, e o que as bases escrevem passa por
um filtro antes de sair.

ONDE RODAR: na VM de produção. A chave do Google Safe Browsing só vale no IP da VM; de outra
máquina o Google recusa a chamada, e o relatório mostraria uma falha que não existe. A imagem do
backend não leva a pasta `tools/`, então o arquivo é entregue ao Python do contêiner pela entrada
padrão, com `--sem-arquivo` (o contêiner não escreve em disco). O comando está no adendo do
ADR-0028. Por isso este arquivo só importa de `app/` e da biblioteca padrão.

Numa máquina de desenvolvimento, com chaves próprias no `.env` da raiz:

    cd backend
    uv run python -m tools.testar_reputacao     # grava docs/avaliacoes/AAAA-MM-DD-reputacao.md

São seis perguntas, três a cada base, pelas mesmas classes que a aplicação usa
(`ClienteSafeBrowsing` e `ClienteVirusTotal`). A única chamada feita à mão é a do endereço de
teste do Google COM o caminho: a aplicação nunca envia caminho (ADR-0028), e esse endereço é
público, do próprio Google, não o link de ninguém.

O que isto prova: as chaves valem, as chamadas chegam e as respostas são lidas direito.
O que isto NÃO prova: que um link de uma mensagem dispara o alerta. Da mensagem vai só o
domínio, e o endereço de teste do Google está na lista com o caminho.

Não passa de três consultas ao VirusTotal por rodada: o limite de 4 por minuto é da chave, a
mesma da produção. Espere um minuto entre duas rodadas. Estas consultas não entram no contador
do banco (`reputacao_uso`).
"""

import argparse
import asyncio
import logging
import sys
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import httpx

from app.core.config import get_settings
from app.reputation.safe_browsing import (
    _TIPOS_DE_AMEACA,
    ENDERECO,
    ClienteSafeBrowsing,
    _apontados,
)
from app.reputation.tipos import FonteIndisponivel
from app.reputation.virustotal import ClienteVirusTotal
from app.scoring.regras import LimiaresVirusTotal, carregar_regras

# O endereço que o Google mantém na lista para quem testa a API. Com o caminho, é apontado.
HOST_DE_TESTE_DO_GOOGLE = "malware.testing.google.test"
ENDERECO_DE_TESTE_DO_GOOGLE = f"http://{HOST_DE_TESTE_DO_GOOGLE}/testing/malware/"
SITE_CONHECIDO = "www.google.com"
DOMINIO_CONHECIDO = "google.com"
# Final `.test`: reservado pela RFC 2606, não existe na internet. A aplicação não consulta nomes
# assim (`reputation/reservados.py`); aqui a pergunta é feita de propósito, para ver a resposta.
DOMINIO_RESERVADO = "google.test"
# Um nome com final de verdade, que ninguém registrou.
DOMINIO_SEM_REGISTRO = "dominio-ficticio-sem-registro-7q3x.com.br"

GOOGLE = "Google Safe Browsing"
VIRUSTOTAL = "VirusTotal"


@dataclass(frozen=True)
class Linha:
    """Uma pergunta a uma base e o que voltou. `erro` é o que a base escreveu no corpo quando o
    status não foi 200."""

    base: str
    pergunta: str
    esperado: str
    status: int | None
    resultado: str
    erro: str
    ms: int


class Anotador:
    """Guarda o status e o erro de cada resposta, sem a URL: a do Google leva a chave."""

    def __init__(self) -> None:
        self.vistos: list[tuple[int, str]] = []

    async def __call__(self, resposta: httpx.Response) -> None:
        await resposta.aread()
        self.vistos.append((resposta.status_code, _erro_da(resposta)))


def _erro_da(resposta: httpx.Response) -> str:
    """`code: message` do VirusTotal ou `status: message` do Google, quando há."""
    if resposta.status_code == 200:
        return ""
    try:
        erro = resposta.json()["error"]
        codigo = erro.get("status") or erro.get("code") or ""
        return f"{codigo}: {str(erro.get('message', ''))[:200]}"
    except (ValueError, TypeError, KeyError, AttributeError):
        return ""


async def consultar_tudo(
    chave_google: str | None,
    chave_virustotal: str | None,
    limiares: LimiaresVirusTotal,
    *,
    timeout_s: float,
    transporte: httpx.AsyncBaseTransport | None = None,
) -> list[Linha]:
    """As seis perguntas, uma depois da outra. `transporte` só nos testes."""
    anotador = Anotador()
    async with httpx.AsyncClient(
        follow_redirects=False, transport=transporte, event_hooks={"response": [anotador]}
    ) as http:

        async def medir(base: str, pergunta: str, esperado: str, chamada: Awaitable[str]) -> Linha:
            antes = len(anotador.vistos)
            inicio = time.perf_counter()
            try:
                resultado = await chamada
            except FonteIndisponivel as falha:
                resultado = f"indisponível ({falha.motivo})"
            except Exception as erro:
                # Só o tipo: a mensagem de uma exceção do httpx traz a URL, e a do Google tem a
                # chave na query.
                resultado = f"falhou ({type(erro).__name__})"
            ms = round((time.perf_counter() - inicio) * 1000)
            status, erro_da_base = (
                anotador.vistos[-1] if len(anotador.vistos) > antes else (None, "")
            )
            return Linha(base, pergunta, esperado, status, resultado, erro_da_base, ms)

        linhas: list[Linha] = []

        async def pelo_cliente(chave: str, host: str) -> str:
            apontados = await ClienteSafeBrowsing(http, chave, timeout_s).consultar([host])
            return "apontado" if apontados else "não apontado"

        perguntas_ao_google: list[tuple[str, str, Callable[[str], Awaitable[str]]]] = [
            (
                f"`{SITE_CONHECIDO}`, só o host",
                "responde e não aponta",
                lambda chave: pelo_cliente(chave, SITE_CONHECIDO),
            ),
            (
                f"`{HOST_DE_TESTE_DO_GOOGLE}`, só o host (o que a aplicação enviaria)",
                "responde e não aponta: a lista tem o endereço com o caminho",
                lambda chave: pelo_cliente(chave, HOST_DE_TESTE_DO_GOOGLE),
            ),
            (
                f"`{ENDERECO_DE_TESTE_DO_GOOGLE}`, com o caminho (só nesta ferramenta)",
                "aponta",
                lambda chave: _google_com_caminho(http, chave, timeout_s),
            ),
        ]
        for pergunta, esperado, perguntar in perguntas_ao_google:
            if chave_google is None:
                linhas.append(Linha(GOOGLE, pergunta, esperado, None, "sem chave", "", 0))
                continue
            linhas.append(await medir(GOOGLE, pergunta, esperado, perguntar(chave_google)))

        perguntas_ao_virustotal = [
            (DOMINIO_CONHECIDO, "200, limpo"),
            (DOMINIO_RESERVADO, "a descobrir: é o caso de produção de 29/11/2026"),
            (DOMINIO_SEM_REGISTRO, "404, lido como limpo"),
        ]
        for dominio, esperado in perguntas_ao_virustotal:
            pergunta = f"`{dominio}`"
            if chave_virustotal is None:
                linhas.append(Linha(VIRUSTOTAL, pergunta, esperado, None, "sem chave", "", 0))
                continue
            cliente = ClienteVirusTotal(http, chave_virustotal, timeout_s, limiares)
            linhas.append(await medir(VIRUSTOTAL, pergunta, esperado, cliente.consultar(dominio)))
    return [_sem_chaves_na_linha(linha, chave_google, chave_virustotal) for linha in linhas]


async def _google_com_caminho(http: httpx.AsyncClient, chave: str, timeout_s: float) -> str:
    """O endereço de teste do Google, inteiro. O `ClienteSafeBrowsing` só sabe montar
    `http://<host>/`, então o corpo é montado aqui; a leitura da resposta é a dele."""
    corpo = {
        "client": {"clientId": "verifyscan", "clientVersion": "1"},
        "threatInfo": {
            "threatTypes": _TIPOS_DE_AMEACA,
            "platformTypes": ["ANY_PLATFORM"],
            "threatEntryTypes": ["URL"],
            "threatEntries": [{"url": ENDERECO_DE_TESTE_DO_GOOGLE}],
        },
    }
    try:
        resposta = await http.post(ENDERECO, params={"key": chave}, json=corpo, timeout=timeout_s)
    except httpx.TimeoutException:
        raise FonteIndisponivel("timeout") from None
    except httpx.HTTPError:
        raise FonteIndisponivel("erro") from None
    if resposta.status_code != 200:
        raise FonteIndisponivel("http")
    try:
        apontados = _apontados(resposta.json(), {HOST_DE_TESTE_DO_GOOGLE})
    except (ValueError, TypeError, KeyError, AttributeError):
        raise FonteIndisponivel("resposta") from None
    return "apontado" if apontados else "não apontado"


def _sem_chaves_na_linha(linha: Linha, *chaves: str | None) -> Linha:
    """Última rede: se uma base devolver a chave na mensagem de erro, ela não segue adiante."""
    erro = linha.erro
    for chave in chaves:
        if chave:
            erro = erro.replace(chave, "[chave]")
    return Linha(
        linha.base, linha.pergunta, linha.esperado, linha.status, linha.resultado, erro, linha.ms
    )


def montar_relatorio(linhas: list[Linha], agora: datetime, *, onde: str) -> str:
    """`onde`: o ambiente e a versão de quem rodou, como o `Settings` os conhece."""
    texto = [
        f"# Teste das bases de reputação — {agora:%Y-%m-%d %H:%M} UTC",
        "",
        f"- **Onde rodou:** {onde}",
        "- **Ferramenta:** `tools/testar_reputacao.py`, fora do CI. Chamadas reais, com as chaves"
        " do ambiente de quem rodou. Nenhuma chave aparece aqui.",
        "- **Como:** pelas mesmas classes da aplicação. A única chamada feita à mão é a do"
        " endereço de teste do Google com o caminho, que a aplicação nunca envia (ADR-0028).",
        "",
        "| Base | O que foi perguntado | Esperado | Status HTTP | Resultado | Tempo |",
        "|---|---|---|---|---|---|",
    ]
    for linha in linhas:
        status = "—" if linha.status is None else str(linha.status)
        texto.append(
            f"| {linha.base} | {linha.pergunta} | {linha.esperado} | {status} | "
            f"{linha.resultado} | {linha.ms} ms |"
        )
    erros = [linha for linha in linhas if linha.erro]
    if erros:
        texto += ["", "## O que as bases escreveram quando o status não foi 200", ""]
        texto += [f"- {linha.base}, {linha.pergunta}: `{linha.erro}`" for linha in erros]
    texto += [
        "",
        "## O que isto prova",
        "",
        "- As chaves valem e as duas bases respondem às chamadas que a aplicação faz.",
        "- A resposta de cada base é lida direito: o que o Google aponta vira `apontado`, e a"
        " contagem do VirusTotal vira `limpo`, `suspeito` ou `malicioso`.",
        "",
        "## O que isto não prova",
        "",
        "- Que um link de uma mensagem dispara o alerta. Da mensagem vai só o domínio, e o"
        " endereço de teste do Google só é apontado com o caminho.",
        "- Que uma análise de verdade consulta as bases: as chamadas saem desta ferramenta, não"
        " do caminho da análise.",
        "- Fora da VM de produção, nada sobre a chave do Google: ela só vale no IP da VM.",
    ]
    return "\n".join(texto)


def _caminho_novo(agora: datetime) -> Path:
    """Nunca sobrescreve: o segundo relatório do dia ganha `-2`."""
    pasta = Path(__file__).resolve().parents[2] / "docs" / "avaliacoes"
    pasta.mkdir(parents=True, exist_ok=True)
    base = f"{agora:%Y-%m-%d}-reputacao"
    caminho = pasta / f"{base}.md"
    sufixo = 2
    while caminho.exists():
        caminho = pasta / f"{base}-{sufixo}.md"
        sufixo += 1
    return caminho


def main(argumentos: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument(
        "--sem-arquivo",
        action="store_true",
        help="só mostra o relatório; é como roda no contêiner de produção, que não escreve",
    )
    sem_arquivo = parser.parse_args(argumentos).sem_arquivo
    # O httpx escreve em INFO a URL de cada chamada; a do Safe Browsing leva a chave.
    logging.getLogger("httpx").disabled = True
    logging.getLogger("httpcore").disabled = True
    settings = get_settings()
    google = settings.safe_browsing_api_key
    virustotal = settings.virustotal_api_key
    if google is None and virustotal is None:
        print("Nenhuma chave no ambiente: SAFE_BROWSING_API_KEY e VIRUSTOTAL_API_KEY estão vazias.")
        return 2
    linhas = asyncio.run(
        consultar_tudo(
            google.get_secret_value() if google is not None else None,
            virustotal.get_secret_value() if virustotal is not None else None,
            carregar_regras().reputacao.virustotal,
            timeout_s=settings.reputacao_timeout_s,
        )
    )
    agora = datetime.now(UTC)
    onde = f"ambiente `{settings.app_env}`, versão `{settings.app_version or 'sem versão'}`"
    relatorio = montar_relatorio(linhas, agora, onde=onde)
    print(relatorio)
    if not sem_arquivo:
        caminho = _caminho_novo(agora)
        caminho.write_text(relatorio + "\n", encoding="utf-8", newline="\n")
        print(f"\nRelatório: docs/avaliacoes/{caminho.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
