"""A ferramenta que chama as bases de reputação de verdade (`tools/testar_reputacao.py`).

Aqui as bases são de mentira (`httpx.MockTransport`): nenhum teste sai para a rede. O que se
confere é o que a ferramenta promete: o relatório mostra o status e o resultado de cada pergunta,
nunca leva chave, nem quando a chamada falha, e não passa de três consultas ao VirusTotal.

Na VM de produção o arquivo roda pela entrada padrão do Python do contêiner, que não tem a pasta
`tools/`: por isso há um teste de que ele só importa de `app/` e da biblioteca padrão.
"""

import ast
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import httpx

from app.scoring.regras import carregar_regras
from tools import testar_reputacao
from tools.testar_reputacao import Linha, consultar_tudo, montar_relatorio

CHAVE_GOOGLE = "CHAVE-SECRETA-DO-GOOGLE"
CHAVE_VT = "CHAVE-SECRETA-DO-VIRUSTOTAL"
LIMIARES = carregar_regras().reputacao.virustotal
AGORA = datetime(2026, 11, 29, 20, 0, tzinfo=UTC)


class Bases:
    """O Google aponta só o endereço de teste com o caminho; o VirusTotal conhece `google.com`,
    recusa `google.test` e não conhece o resto. O corpo do 400 é inventado para o teste."""

    def __init__(self) -> None:
        self.requisicoes: list[httpx.Request] = []

    def __call__(self, requisicao: httpx.Request) -> httpx.Response:
        self.requisicoes.append(requisicao)
        if requisicao.url.host == "safebrowsing.googleapis.com":
            entradas = json.loads(requisicao.content)["threatInfo"]["threatEntries"]
            achados = [
                {"threatType": "MALWARE", "threat": {"url": e["url"]}, "cacheDuration": "300s"}
                for e in entradas
                if e["url"].endswith("/testing/malware/")
            ]
            return httpx.Response(200, json={"matches": achados} if achados else {})
        dominio = requisicao.url.path.rsplit("/", 1)[-1]
        if dominio == "google.com":
            estatisticas = {"malicious": 0, "suspicious": 0, "harmless": 60}
            return httpx.Response(
                200, json={"data": {"attributes": {"last_analysis_stats": estatisticas}}}
            )
        if dominio == "google.test":
            erro = {"code": "ErroInventadoNoTeste", "message": "nome recusado"}
            return httpx.Response(400, json={"error": erro})
        return httpx.Response(404, json={"error": {"code": "NotFoundError", "message": "x"}})

    def do_virustotal(self) -> list[httpx.Request]:
        return [r for r in self.requisicoes if r.url.host == "www.virustotal.com"]


async def _rodar(
    bases: httpx.MockTransport, *, google: bool = True, vt: bool = True
) -> list[Linha]:
    return await consultar_tudo(
        CHAVE_GOOGLE if google else None,
        CHAVE_VT if vt else None,
        LIMIARES,
        timeout_s=3,
        transporte=bases,
    )


async def test_relatorio_traz_status_e_resultado_de_cada_pergunta() -> None:
    linhas = await _rodar(httpx.MockTransport(Bases()))

    vistos = [(linha.base, linha.status, linha.resultado) for linha in linhas]
    assert vistos == [
        ("Google Safe Browsing", 200, "não apontado"),
        ("Google Safe Browsing", 200, "não apontado"),
        ("Google Safe Browsing", 200, "apontado"),
        ("VirusTotal", 200, "limpo"),
        ("VirusTotal", 400, "indisponível (http)"),
        ("VirusTotal", 404, "limpo"),
    ]
    relatorio = montar_relatorio(linhas, AGORA, onde="ambiente de teste")
    assert "ErroInventadoNoTeste: nome recusado" in relatorio
    assert "2026-11-29 20:00 UTC" in relatorio


async def test_relatorio_nunca_leva_chave() -> None:
    relatorio = montar_relatorio(
        await _rodar(httpx.MockTransport(Bases())), AGORA, onde="ambiente de teste"
    )

    assert CHAVE_GOOGLE not in relatorio
    assert CHAVE_VT not in relatorio
    assert "key=" not in relatorio


async def test_falha_de_rede_vira_linha_sem_a_chave() -> None:
    """A exceção traz a URL, e a do Google tem a chave na query: da falha sai só o tipo, até de
    um erro que ninguém previu. E se uma base devolver a chave na mensagem de erro, ela também
    não chega ao relatório."""
    chamadas = 0

    def estoura(requisicao: httpx.Request) -> httpx.Response:
        nonlocal chamadas
        chamadas += 1
        if requisicao.url.host == "www.virustotal.com":
            erro = {"code": "X", "message": f"chave {CHAVE_VT} recusada"}
            return httpx.Response(401, json={"error": erro})
        if chamadas == 1:
            raise RuntimeError(f"erro imprevisto em {requisicao.url}")
        raise httpx.ConnectError(f"sem rede em {requisicao.url}", request=requisicao)

    linhas = await _rodar(httpx.MockTransport(estoura))
    relatorio = montar_relatorio(linhas, AGORA, onde="ambiente de teste")

    assert [linha.resultado for linha in linhas] == [
        "falhou (RuntimeError)",
        "indisponível (erro)",
        "indisponível (erro)",
        "indisponível (http)",
        "indisponível (http)",
        "indisponível (http)",
    ]
    assert "X: chave [chave] recusada" in relatorio
    assert CHAVE_GOOGLE not in relatorio
    assert CHAVE_VT not in relatorio
    assert "key=" not in relatorio


async def test_nao_passa_de_tres_consultas_ao_virustotal() -> None:
    """O limite de 4 por minuto é da chave, e ela é a mesma da produção."""
    bases = Bases()

    await _rodar(httpx.MockTransport(bases))

    assert len(bases.do_virustotal()) == 3


async def test_base_sem_chave_nao_e_chamada() -> None:
    bases = Bases()

    linhas = await _rodar(httpx.MockTransport(bases), vt=False)

    assert bases.do_virustotal() == []
    assert [linha.resultado for linha in linhas if linha.base == "VirusTotal"] == ["sem chave"] * 3


def test_a_ferramenta_so_importa_de_app_e_do_que_a_imagem_tem() -> None:
    """A imagem do backend leva `app/` e as dependências de execução, sem `tools/` nem `tests/`."""
    arvore = ast.parse(Path(testar_reputacao.__file__).read_text(encoding="utf-8"))
    raizes: set[str] = set()
    for no in ast.walk(arvore):
        if isinstance(no, ast.Import):
            raizes.update(nome.name.split(".")[0] for nome in no.names)
        elif isinstance(no, ast.ImportFrom) and no.module is not None:
            raizes.add(no.module.split(".")[0])

    assert raizes - set(sys.stdlib_module_names) == {"app", "httpx"}
