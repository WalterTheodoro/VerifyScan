"""O teste de carga local do RNF02 (`tools/teste_de_carga.py`).

A carga de verdade não roda aqui: ela sobe um servidor e fala com o Postgres de teste. Estes
testes conferem o que a ferramenta promete antes de medir e depois de medir:

- só aceita um banco local que termine em `_teste`, e só fala com `127.0.0.1`;
- o servidor que ela sobe nasce com a IA desligada e sem chave nenhuma, diga o ambiente o que
  disser, e uma resposta que mostre o contrário interrompe a medição;
- o critério de "sem degradação" é o que foi fixado antes de medir, e o veredito diz o número
  que falhou;
- nenhum pedido sai para a rede nos testes (`httpx.MockTransport`).
"""

import asyncio
from datetime import datetime
from urllib.parse import urlsplit

import httpx
import pytest

from tools import teste_de_carga
from tools.teste_de_carga import (
    Carimbo,
    Fase,
    Medida,
    Recusado,
    ambiente_do_servidor,
    conferir_isolamento,
    montar_relatorio,
    percentil,
    resumir,
    rodar_fase,
    validar_banco_de_teste,
    veredito,
)

SENHA = "SENHA-MARCADA-DO-TESTE"


# ── Nunca contra produção ────────────────────────────────────────────────────────────────────


def test_aceita_o_banco_de_teste_local_e_poe_o_driver_do_projeto() -> None:
    url = validar_banco_de_teste("postgresql://verifyscan:x@localhost:5432/verifyscan_teste")
    assert url == "postgresql+psycopg://verifyscan:x@localhost:5432/verifyscan_teste"


@pytest.mark.parametrize(
    "url",
    [
        # O banco de desenvolvimento: a ferramenta apaga as linhas de `analises` no fim.
        f"postgresql://verifyscan:{SENHA}@localhost:5432/verifyscan",
        # Fora desta máquina, mesmo com o nome certo.
        f"postgresql://verifyscan:{SENHA}@ep-exemplo.neon.tech/verifyscan_teste",
        f"postgresql://verifyscan:{SENHA}@10.0.0.4:5432/verifyscan_teste",
        f"postgresql://verifyscan:{SENHA}@verifyscan.chilecentral.cloudapp.azure.com/verifyscan_teste",
    ],
)
def test_recusa_banco_que_nao_e_o_de_teste_local_sem_mostrar_a_senha(url: str) -> None:
    with pytest.raises(Recusado) as erro:
        validar_banco_de_teste(url)
    assert SENHA not in str(erro.value)


def test_sem_a_variavel_do_banco_de_teste_recusa() -> None:
    with pytest.raises(Recusado):
        validar_banco_de_teste(None)


def test_o_servidor_medido_e_sempre_o_desta_maquina() -> None:
    # O endereço é uma constante: não há opção de linha de comando que o troque.
    assert urlsplit(teste_de_carga.SERVIDOR).hostname == "127.0.0.1"
    with pytest.raises(SystemExit):
        teste_de_carga.ler_argumentos(["--url", "https://verifyscan.example"])


# ── Nunca a Anthropic nem as bases de reputação ──────────────────────────────────────────────


def test_o_ambiente_do_servidor_desliga_a_ia_e_apaga_as_chaves() -> None:
    do_terminal = {
        "PATH": "/usr/bin",
        "IA_ATIVADA": "true",
        "ANTHROPIC_API_KEY": "chave-da-anthropic",
        "SAFE_BROWSING_API_KEY": "chave-do-google",
        "VIRUSTOTAL_API_KEY": "chave-do-virustotal",
        "SENTRY_DSN": "https://exemplo@sentry.example/1",
        "DATABASE_URL": "postgresql://verifyscan:x@localhost:5432/verifyscan",
    }
    banco = "postgresql+psycopg://verifyscan:x@localhost:5432/verifyscan_teste"

    ambiente = ambiente_do_servidor(banco, do_terminal)

    assert ambiente["IA_ATIVADA"] == "false"
    # Vazia, e não ausente: a variável vazia vence o que estiver no `.env`.
    assert ambiente["ANTHROPIC_API_KEY"] == ""
    assert ambiente["SAFE_BROWSING_API_KEY"] == ""
    assert ambiente["VIRUSTOTAL_API_KEY"] == ""
    assert ambiente["SENTRY_DSN"] == ""
    assert ambiente["DATABASE_URL"] == banco
    # O resto do ambiente segue: sem o PATH o processo nem sobe.
    assert ambiente["PATH"] == "/usr/bin"
    # E o dicionário recebido não muda.
    assert do_terminal["IA_ATIVADA"] == "true"


def _resposta_de_sondagem(**mudancas: object) -> dict[str, object]:
    return {
        "nivel_risco": "BAIXO",
        "nivel_ia": None,
        "explicacao_ia": None,
        "explicacao_indisponivel": True,
        "verificacao_externa_indisponivel": True,
    } | mudancas


def test_sondagem_sem_ia_e_sem_bases_passa() -> None:
    conferir_isolamento(_resposta_de_sondagem())


@pytest.mark.parametrize(
    "mudanca",
    [
        {"nivel_ia": "ALTO"},
        {"explicacao_ia": {"tipo": "golpe"}},
        {"explicacao_indisponivel": False},
        # O link da sondagem não é de nome reservado: com chave, a base teria sido consultada.
        {"verificacao_externa_indisponivel": False},
    ],
)
def test_sondagem_que_mostra_ia_ou_base_ligada_interrompe(mudanca: dict[str, object]) -> None:
    with pytest.raises(Recusado):
        conferir_isolamento(_resposta_de_sondagem(**mudanca))


# ── A medida ─────────────────────────────────────────────────────────────────────────────────


def test_percentil_por_posicao() -> None:
    valores = [float(v) for v in range(1, 101)]
    assert percentil(valores, 0.50) == 50
    assert percentil(valores, 0.95) == 95
    assert percentil(valores, 0.99) == 99
    assert percentil([7.5], 0.95) == 7.5


def test_resumo_conta_as_respostas_e_os_tempos() -> None:
    medidas = [Medida(200, float(ms)) for ms in range(1, 99)]
    medidas += [Medida(503, 500.0), Medida(None, 900.0, "ReadTimeout")]

    resumo = resumir(medidas, duracao_s=4.0)

    assert resumo.pedidas == 100
    assert resumo.com_200 == 98
    assert resumo.outras == {"503": 1, "sem resposta (ReadTimeout)": 1}
    assert resumo.p50_ms == 50
    assert resumo.p95_ms == 95
    assert resumo.maxima_ms == 900
    assert resumo.por_segundo == 25


def _fase(com_200: int = 2000, p95_ms: float = 800.0, registradas: int = 2000) -> Fase:
    medidas = [Medida(200, p95_ms)] * com_200 + [Medida(500, 10.0)] * (2000 - com_200)
    return Fase(usuarios=100, resumo=resumir(medidas, duracao_s=10.0), registradas=registradas)


def test_veredito_passa_com_tudo_200_tudo_registrado_e_p95_abaixo_de_30_s() -> None:
    assert veredito(_fase()) == []


def test_veredito_reprova_resposta_que_nao_e_200_e_diz_quantas() -> None:
    falhas = veredito(_fase(com_200=1997))
    assert len(falhas) == 1
    assert "1997 de 2000" in falhas[0]


def test_veredito_reprova_analise_sem_registro_mesmo_com_200() -> None:
    # A falha de registro é descartada em silêncio (ADR-0012): o status HTTP não a mostra.
    falhas = veredito(_fase(registradas=1990))
    assert len(falhas) == 1
    assert "1990 de 2000" in falhas[0]


def test_veredito_reprova_p95_de_30_s_ou_mais() -> None:
    assert veredito(_fase(p95_ms=29_999.0)) == []
    falhas = veredito(_fase(p95_ms=30_000.0))
    assert len(falhas) == 1
    assert "30000 ms" in falhas[0]


# ── A carga, com a rede de mentira ───────────────────────────────────────────────────────────


def test_cada_usuario_manda_as_suas_analises_e_erro_de_rede_vira_medida() -> None:
    textos_recebidos: list[str] = []

    def servidor(requisicao: httpx.Request) -> httpx.Response:
        assert requisicao.url.path == "/api/analises"
        texto = requisicao.read().decode()
        textos_recebidos.append(texto)
        if len(textos_recebidos) == 4:
            raise httpx.ConnectError("sem servidor")
        return httpx.Response(200, json={"nivel_risco": "BAIXO"})

    async def rodar() -> tuple[list[Medida], float]:
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(servidor), base_url=teste_de_carga.SERVIDOR
        ) as cliente:
            return await rodar_fase(cliente, ["um", "dois", "tres"], usuarios=3, por_usuario=2)

    medidas, duracao_s = asyncio.run(rodar())

    assert len(medidas) == 6
    assert sorted(m.status or 0 for m in medidas) == [0, 200, 200, 200, 200, 200]
    assert [m.erro for m in medidas if m.status is None] == ["ConnectError"]
    assert duracao_s > 0
    # Os textos se revezam: a carga não repete uma mensagem só.
    assert len(set(textos_recebidos)) == 3


# ── O relatório ──────────────────────────────────────────────────────────────────────────────


def _carimbo() -> Carimbo:
    return Carimbo(
        quando=datetime(2026, 11, 29, 22, 30),
        commit="`abc1234`",
        maquina="processador de teste, 8 núcleos lógicos",
        sistema="Windows-11",
        python="3.12.0",
        postgres="PostgreSQL 16.4",
        textos=176,
        aquecimento=20,
    )


def test_relatorio_mostra_as_duas_fases_o_criterio_e_as_limitacoes() -> None:
    referencia = Fase(1, resumir([Medida(200, 10.0)] * 200, duracao_s=2.0), registradas=200)

    relatorio = montar_relatorio(_carimbo(), referencia, _fase())

    assert "# Teste de carga local — RNF02 (2026-11-29 22:30)" in relatorio
    assert "| Análises registradas no banco | 200 de 200 | 2000 de 2000 |" in relatorio
    assert "**Dentro do critério.**" in relatorio
    # A razão é informativa: 800 ms contra 10 ms.
    assert "80,0 vezes" in relatorio
    for limitacao in ("máquina local", "sem a IA", "VM de produção"):
        assert limitacao in relatorio


def test_relatorio_fora_do_criterio_diz_o_numero_que_falhou() -> None:
    referencia = Fase(1, resumir([Medida(200, 10.0)] * 200, duracao_s=2.0), registradas=200)

    relatorio = montar_relatorio(_carimbo(), referencia, _fase(registradas=1990))

    assert "**Fora do critério.**" in relatorio
    assert "1990 de 2000" in relatorio
    assert "**Dentro do critério.**" not in relatorio
