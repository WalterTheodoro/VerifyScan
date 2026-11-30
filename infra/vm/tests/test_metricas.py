"""Ler o /metrics da VM pelo run-command, com o Docker e o backend falsos.

Duas metades: `ler_metricas` é o roteiro que roda DENTRO do contêiner do backend, onde o token
existe; `metricas` roda na VM, manda o roteiro e resume a resposta. O que os testes guardam, acima
de tudo: o token nunca aparece no que é impresso, nem no comando.
"""

from collections.abc import Mapping

import pytest

from vm import ler_metricas, metricas
from vm.sistema import ComandoFalhou

# Um valor marcado no lugar do token: se aparecer em qualquer saída, o teste reprova.
TOKEN = "TOKEN-MARCADO-DO-TESTE-0123456789abcdef"

CORPO = """\
# HELP verifyscan_analises_total Análises concluídas, por tipo e nível final.
# TYPE verifyscan_analises_total counter
verifyscan_analises_total{nivel_final="ALTO",tipo="texto"} 3.0
verifyscan_analises_total{nivel_final="BAIXO",tipo="print"} 1.0
# HELP verifyscan_analises_created Análises concluídas, por tipo e nível final.
# TYPE verifyscan_analises_created gauge
verifyscan_analises_created{nivel_final="ALTO",tipo="texto"} 1.7960094018615818e+09
verifyscan_analise_duracao_segundos_bucket{le="0.05",tipo="texto"} 0.0
verifyscan_analise_duracao_segundos_bucket{le="+Inf",tipo="texto"} 3.0
verifyscan_analise_duracao_segundos_count{tipo="texto"} 3.0
verifyscan_analise_duracao_segundos_sum{tipo="texto"} 4.5
verifyscan_gasto_ia_dolares_hoje 0.0123
http_requisicoes_total{metodo="POST",rota="/api/analises",status="200"} 3.0
http_duracao_segundos_bucket{le="0.05",rota="/api/analises"} 0.0
"""


# ─── dentro do contêiner: ler_metricas ────────────────────────────────────────────────────


class Backend:
    """O `/metrics` de mentira: guarda o token que recebeu e devolve o que o teste mandar."""

    def __init__(self, status: int = 200, corpo: str = CORPO, erro: Exception | None = None):
        self.tokens: list[str] = []
        self.status = status
        self.corpo = corpo
        self.erro = erro

    def __call__(self, token: str) -> tuple[int, str]:
        self.tokens.append(token)
        if self.erro is not None:
            raise self.erro
        return self.status, self.corpo


def test_com_o_token_do_ambiente_devolve_o_corpo_depois_da_palavra_de_ok() -> None:
    backend = Backend()

    saida = ler_metricas.ler({"METRICS_TOKEN": TOKEN}, backend)

    assert backend.tokens == [TOKEN]
    assert saida == f"{ler_metricas.OK}\n{CORPO}"
    assert TOKEN not in saida


@pytest.mark.parametrize("ambiente", [{}, {"METRICS_TOKEN": ""}, {"METRICS_TOKEN": "   "}])
def test_sem_token_no_ambiente_diz_que_esta_desligado_e_nao_pede_nada(
    ambiente: dict[str, str],
) -> None:
    """Sem o token o backend responde 404 a qualquer pedido: nem vale a pena pedir."""
    backend = Backend()

    assert ler_metricas.ler(ambiente, backend) == ler_metricas.DESLIGADAS
    assert backend.tokens == []


@pytest.mark.parametrize("status", [401, 404, 500])
def test_status_que_nao_e_200_vira_falha_com_o_numero_e_sem_o_corpo(status: int) -> None:
    saida = ler_metricas.ler({"METRICS_TOKEN": TOKEN}, Backend(status, corpo="corpo do erro"))

    assert saida == f"{ler_metricas.FALHOU}: o backend respondeu {status}"


def test_erro_ao_pedir_mostra_so_o_tipo_nunca_a_mensagem() -> None:
    """A mensagem de um erro pode citar o pedido. Aqui ela cita o token, de propósito."""
    erro = ConnectionError(f"falhou com Authorization: Bearer {TOKEN}")

    saida = ler_metricas.ler({"METRICS_TOKEN": TOKEN}, Backend(erro=erro))

    assert saida == f"{ler_metricas.FALHOU}: ConnectionError"
    assert TOKEN not in saida


# ─── na VM: metricas ──────────────────────────────────────────────────────────────────────


class Sistema:
    """O Docker de mentira: guarda o que foi pedido e devolve a saída do roteiro."""

    def __init__(self, saida: str = "", quebra: bool = False) -> None:
        self.comandos: list[list[str]] = []
        self.ambientes: list[Mapping[str, str]] = []
        self.entradas: list[bytes | None] = []
        self.saida = saida
        self.quebra = quebra

    def __call__(
        self, comando: list[str], ambiente: Mapping[str, str], entrada: bytes | None
    ) -> bytes:
        self.comandos.append(comando)
        self.ambientes.append(ambiente)
        self.entradas.append(entrada)
        if self.quebra:
            raise ComandoFalhou(1, f"No such container (e o token {TOKEN})")
        return self.saida.encode()


def _ok(corpo: str = CORPO) -> Sistema:
    return Sistema(f"{ler_metricas.OK}\n{corpo}")


def test_o_roteiro_roda_dentro_do_conteiner_do_backend_e_entra_pela_entrada_padrao() -> None:
    sistema = _ok()

    metricas.mostrar(None, executar=sistema)

    assert sistema.comandos == [
        ["docker", "exec", "-i", "verifyscan-producao-backend-1", "python", "-I", "-"]
    ]
    # O token mora no ambiente do contêiner: a VM não passa variável nenhuma, nem o lê.
    assert sistema.ambientes == [{}]
    assert sistema.entradas == [metricas.ROTEIRO.read_bytes()]


def test_o_roteiro_enviado_e_o_arquivo_que_os_testes_de_cima_exercitam() -> None:
    assert metricas.ROTEIRO.name == "ler_metricas.py"
    assert metricas.ROTEIRO.resolve().samefile(ler_metricas.__file__)


def test_sem_filtro_saem_so_as_nossas_metricas_resumidas(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Sem comentário, sem as faixas do histograma, sem a hora de criação e sem as de HTTP: a
    saída inteira não cabe nos 4 KB do run-command."""
    codigo = metricas.mostrar(None, executar=_ok())

    assert codigo == 0
    assert capsys.readouterr().out.splitlines() == [
        'verifyscan_analises_total{nivel_final="ALTO",tipo="texto"} 3.0',
        'verifyscan_analises_total{nivel_final="BAIXO",tipo="print"} 1.0',
        'verifyscan_analise_duracao_segundos_count{tipo="texto"} 3.0',
        'verifyscan_analise_duracao_segundos_sum{tipo="texto"} 4.5',
        "verifyscan_gasto_ia_dolares_hoje 0.0123",
        "METRICAS_OK: 5 linhas.",
    ]


def test_com_filtro_sai_toda_linha_que_contem_o_texto(capsys: pytest.CaptureFixture[str]) -> None:
    """É como se chega às faixas do histograma e às métricas de HTTP."""
    sistema = _ok()

    metricas.mostrar("_bucket", executar=sistema)

    saida = capsys.readouterr().out.splitlines()
    assert saida == [
        'verifyscan_analise_duracao_segundos_bucket{le="0.05",tipo="texto"} 0.0',
        'verifyscan_analise_duracao_segundos_bucket{le="+Inf",tipo="texto"} 3.0',
        'http_duracao_segundos_bucket{le="0.05",rota="/api/analises"} 0.0',
        "METRICAS_OK: 3 linhas.",
    ]
    # O filtro nunca entra no comando: é texto comparado aqui, não trecho de shell.
    assert all("_bucket" not in parte for parte in sistema.comandos[0])


def test_filtro_nunca_traz_comentario_nem_a_hora_de_criacao(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """`_created` é a hora em que cada série nasceu: dobra a saída e não responde nada."""
    metricas.mostrar("analises", executar=_ok())

    assert capsys.readouterr().out.splitlines() == [
        'verifyscan_analises_total{nivel_final="ALTO",tipo="texto"} 3.0',
        'verifyscan_analises_total{nivel_final="BAIXO",tipo="print"} 1.0',
        'http_requisicoes_total{metodo="POST",rota="/api/analises",status="200"} 3.0',
        'http_duracao_segundos_bucket{le="0.05",rota="/api/analises"} 0.0',
        "METRICAS_OK: 4 linhas.",
    ]


def test_filtro_sem_nenhuma_linha_diz_isso(capsys: pytest.CaptureFixture[str]) -> None:
    codigo = metricas.mostrar("nao-existe", executar=_ok())

    assert codigo == 0
    assert capsys.readouterr().out.splitlines() == ["METRICAS_OK: nenhuma linha com esse texto."]


def test_saida_grande_e_cortada_em_linhas_inteiras_e_avisa_quantas_faltaram(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """O run-command devolve só os últimos 4 KB: a palavra final tem de caber sempre."""
    linhas = [f'verifyscan_exemplo_total{{n="{numero:04d}"}} 1.0' for numero in range(300)]

    metricas.mostrar(None, executar=_ok("\n".join(linhas) + "\n"))

    saida = capsys.readouterr().out
    assert len(saida.encode()) <= metricas.LIMITE_DE_BYTES
    mostradas = saida.splitlines()
    assert mostradas[:-1] == linhas[: len(mostradas) - 1]
    assert 0 < len(mostradas) - 1 < 300
    assert mostradas[-1] == (
        f"METRICAS_OK: {len(mostradas) - 1} de 300 linhas. Para ver o resto, filtre com um texto."
    )


def test_metricas_desligadas_diz_o_que_falta(capsys: pytest.CaptureFixture[str]) -> None:
    codigo = metricas.mostrar(None, executar=Sistema(f"{ler_metricas.DESLIGADAS}\n"))

    saida = capsys.readouterr().out
    assert codigo != 0
    assert saida.startswith("METRICAS_DESLIGADAS: ")
    assert "METRICS-TOKEN" in saida


def test_falha_do_roteiro_e_repassada_como_veio(capsys: pytest.CaptureFixture[str]) -> None:
    sistema = Sistema(f"{ler_metricas.FALHOU}: o backend respondeu 401\n")

    codigo = metricas.mostrar(None, executar=sistema)

    assert codigo != 0
    assert capsys.readouterr().out.splitlines() == ["METRICAS_FALHOU: o backend respondeu 401"]


def test_resposta_que_nao_e_do_roteiro_nao_e_impressa(capsys: pytest.CaptureFixture[str]) -> None:
    """Se o que voltou não começa por uma das três palavras, não se sabe o que é: não sai."""
    sistema = Sistema(f"Traceback (most recent call last): Bearer {TOKEN}\n")

    codigo = metricas.mostrar(None, executar=sistema)

    saida = capsys.readouterr().out
    assert codigo != 0
    assert saida.startswith("METRICAS_FALHOU: ")
    assert TOKEN not in saida


def test_conteiner_que_nao_responde_vira_falha_sem_a_saida_de_erro(
    capsys: pytest.CaptureFixture[str],
) -> None:
    codigo = metricas.mostrar(None, executar=Sistema(quebra=True))

    saida = capsys.readouterr().out
    assert codigo != 0
    assert saida.startswith("METRICAS_FALHOU: ")
    assert TOKEN not in saida
    assert "No such container" not in saida


def test_o_entrar_sh_aceita_a_acao() -> None:
    """Sem isto, o módulo existiria e o run-command o recusaria como ação desconhecida."""
    entrar = (metricas.ROTEIRO.parent / "entrar.sh").read_text(encoding="utf-8")
    acoes = next(linha for linha in entrar.splitlines() if linha.strip().endswith(") ;;"))

    assert "metricas" in [acao.strip() for acao in acoes.strip().removesuffix(") ;;").split("|")]
