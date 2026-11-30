"""Teste de carga LOCAL do RNF02: 100 usuários simultâneos analisando texto, sem degradação.

    cd backend
    uv run python -m tools.teste_de_carga       # grava docs/avaliacoes/AAAA-MM-DD-carga.md

NÃO roda no CI e NUNCA roda contra a produção. O que garante isso:

- o servidor medido é sempre o que esta ferramenta sobe, em `127.0.0.1`: o endereço é uma
  constante, e não há opção que o troque. Se a porta já estiver ocupada, ela para;
- o banco é o de `TEST_DATABASE_URL`, e só serve se for desta máquina e terminar em `_teste`
  (as mesmas travas dos testes de integração). No fim, as linhas criadas são apagadas;
- o servidor nasce com a IA desligada e sem chave nenhuma, diga o `.env` o que disser: a variável
  de ambiente vazia vence o arquivo. Antes de subir, a ferramenta pergunta ao mesmo `Settings` o
  que ele leu; depois, uma análise de sondagem confirma pela resposta. Nenhuma chamada sai para a
  Anthropic nem para as bases de reputação.

O que é medido (ADR-0003, primeira das duas medições): o caminho que não depende de API externa.
Primeiro 1 usuário, para ter a referência; depois 100 ao mesmo tempo, cada um mandando a análise
seguinte assim que a anterior responde, sem pausa. Os textos são os do corpus sintético.

O critério de "sem degradação" foi fixado ANTES de medir (decisão de 29/11/2026), com 100 usuários:

1. 100% das respostas com status 200;
2. 100% das análises registradas no banco. A falha de registro é descartada em silêncio e a
   resposta sai 200 do mesmo jeito (ADR-0012): só contando as linhas se vê;
3. p95 abaixo de 30 s, o único tempo que o RFC define (RNF01).

A razão entre o p95 com 100 usuários e com 1 vai para o relatório, mas não decide.
"""

import argparse
import asyncio
import math
import os
import platform
import socket
import subprocess
import sys
import tempfile
import time
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from time import perf_counter
from typing import IO

import httpx
from alembic.config import Config
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import Engine, create_engine, delete, func, select, text
from sqlalchemy.engine import make_url

from alembic import command
from app.core.config import normalizar_database_url
from app.models.analise import Analise
from app.models.base import Base
from tools.avaliar_corpus import RAIZ, _caminho_novo, _commit, carregar_corpus
from tools.sortear_divisao import PASTA_CASOS

BACKEND = RAIZ / "backend"
ALEMBIC_INI = BACKEND / "alembic.ini"

# O único servidor com que a ferramenta fala. Porta diferente da do desenvolvimento (8000), para
# nunca medir por engano um backend que já estava de pé, talvez com a IA ligada.
PORTA = 8010
SERVIDOR = f"http://127.0.0.1:{PORTA}"
HOSTS_LOCAIS = frozenset({"localhost", "127.0.0.1", "::1"})

USUARIOS = 100
ANALISES_POR_USUARIO = 20
ANALISES_DA_REFERENCIA = 200
AQUECIMENTO = 20

# O critério, fixado antes de medir. 30 s é o teto do RNF01.
TETO_DO_P95_MS = 30_000

ESPERA_PELA_SUBIDA_S = 30
TIMEOUT_DO_PEDIDO_S = 60

# O que o servidor medido lê, qualquer que seja o `.env`. Vazia, e não ausente: a variável de
# ambiente vazia vence o arquivo, e o `Settings` trata chave vazia como chave que não existe.
AMBIENTE_FORCADO = {
    "IA_ATIVADA": "false",
    "ANTHROPIC_API_KEY": "",
    "SAFE_BROWSING_API_KEY": "",
    "VIRUSTOTAL_API_KEY": "",
    "SENTRY_DSN": "",
    "REDIS_URL": "",
    "METRICS_TOKEN": "",
    # Como em produção: uma linha JSON por requisição.
    "APP_ENV": "carga-local",
    "LOG_LEVEL": "INFO",
    "LOG_FORMAT": "json",
    # O teto do registro no valor de produção, e não no que o `.env` local tiver.
    "TIMEOUT_PERSISTENCIA_S": "2.0",
    # Públicos de propósito, como os do CI: não protegem nada fora desta medição.
    "IP_HMAC_SEGREDO": "segredo-publico-do-teste-de-carga-0123456789",
    "PROXY_SEGREDO": "segredo-publico-do-teste-de-carga-9876543210",
}

# Pergunta ao `Settings` o que ele leu, no mesmo ambiente do servidor. Só sai verdadeiro ou falso.
_PERGUNTA_AO_SETTINGS = (
    "from app.core.config import get_settings; s = get_settings(); "
    "print(s.ia_ativada, s.anthropic_api_key is None, s.safe_browsing_api_key is None, "
    "s.virustotal_api_key is None)"
)
_RESPOSTA_ESPERADA = "False True True True"

# Um link que não é de nome reservado (`.example`, `.test`): com chave, a base seria consultada.
# Sem chave, a resposta tem de dizer que a verificação externa não foi possível.
SONDAGEM = (
    "Atualize o seu cadastro ainda hoje em https://dominio-ficticio-sem-registro-7q3x.com.br/conta"
)


class Recusado(Exception):  # noqa: N818 — nome de domínio em português, como em `app/`
    """A medição não pode começar, ou tem de parar. A mensagem vai para o terminal, sem segredo."""


# ── Nunca contra produção, nunca com a IA nem com as bases ───────────────────────────────────


class _ConfigDoBanco(BaseSettings):
    """Lê só TEST_DATABASE_URL, do ambiente ou do `.env`, como os testes de integração."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"), env_file_encoding="utf-8", extra="ignore"
    )

    test_database_url: str | None = None


def validar_banco_de_teste(url: str | None) -> str:
    """Só um banco desta máquina que termine em `_teste`. A mensagem de erro nunca leva a URL:
    ela tem a senha."""
    if not url:
        raise Recusado(
            "TEST_DATABASE_URL não definida. O teste de carga só roda no banco de teste local "
            "(README, seção 'Banco de teste')."
        )
    url = normalizar_database_url(url)
    partes = make_url(url)
    if partes.host not in HOSTS_LOCAIS:
        raise Recusado(
            "TEST_DATABASE_URL aponta para fora desta máquina. O teste de carga nunca fala com a "
            "produção."
        )
    if not (partes.database or "").endswith("_teste"):
        raise Recusado(
            f"O banco precisa terminar em '_teste' (recebido: '{partes.database}'). A ferramenta "
            "apaga as análises no fim."
        )
    return url


def ambiente_do_servidor(banco: str, base: Mapping[str, str]) -> dict[str, str]:
    """O ambiente do processo medido: o do terminal, com a IA desligada, sem chaves e no banco
    de teste."""
    return {**base, **AMBIENTE_FORCADO, "DATABASE_URL": banco}


def conferir_isolamento(resposta: Mapping[str, object]) -> None:
    """A resposta da sondagem tem de mostrar que não houve IA nem base externa."""
    if resposta.get("nivel_ia") is not None or resposta.get("explicacao_ia") is not None:
        raise Recusado("A sondagem voltou com resposta da IA. A medição parou.")
    if resposta.get("explicacao_indisponivel") is not True:
        raise Recusado("A sondagem não voltou com o plano B. A medição parou.")
    if resposta.get("verificacao_externa_indisponivel") is not True:
        raise Recusado(
            "A sondagem não diz que a verificação externa ficou indisponível: alguma base de "
            "reputação pode estar com chave. A medição parou."
        )


# ── A medida ─────────────────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Medida:
    """Um pedido: o status (ou `None`, sem resposta) e quanto demorou. Sem o texto."""

    status: int | None
    ms: float
    erro: str | None = None


@dataclass(frozen=True)
class Resumo:
    pedidas: int
    com_200: int
    outras: dict[str, int]
    p50_ms: float
    p95_ms: float
    p99_ms: float
    maxima_ms: float
    duracao_s: float
    por_segundo: float


@dataclass(frozen=True)
class Fase:
    usuarios: int
    resumo: Resumo
    registradas: int


def percentil(valores: list[float], fracao: float) -> float:
    """Por posição (nearest-rank), a mesma definição do `avaliar_corpus`."""
    ordenados = sorted(valores)
    return ordenados[max(0, math.ceil(fracao * len(ordenados)) - 1)]


def resumir(medidas: list[Medida], duracao_s: float) -> Resumo:
    """Os tempos são de todos os pedidos, inclusive os que falharam."""
    tempos = [m.ms for m in medidas]
    outras = Counter(
        str(m.status) if m.status is not None else f"sem resposta ({m.erro})"
        for m in medidas
        if m.status != 200
    )
    return Resumo(
        pedidas=len(medidas),
        com_200=sum(1 for m in medidas if m.status == 200),
        outras=dict(outras),
        p50_ms=percentil(tempos, 0.50),
        p95_ms=percentil(tempos, 0.95),
        p99_ms=percentil(tempos, 0.99),
        maxima_ms=max(tempos),
        duracao_s=duracao_s,
        por_segundo=len(medidas) / duracao_s,
    )


def veredito(carga: Fase) -> list[str]:
    """O critério fixado antes de medir. Lista vazia: dentro do critério. Senão, cada item diz
    o número que falhou."""
    resumo = carga.resumo
    falhas = []
    if resumo.com_200 != resumo.pedidas:
        falhas.append(f"Respostas com status 200: {resumo.com_200} de {resumo.pedidas}.")
    if carga.registradas != resumo.pedidas:
        falhas.append(f"Análises registradas no banco: {carga.registradas} de {resumo.pedidas}.")
    if resumo.p95_ms >= TETO_DO_P95_MS:
        falhas.append(f"p95 de {resumo.p95_ms:.0f} ms; o teto é {TETO_DO_P95_MS} ms (RNF01).")
    return falhas


# ── A carga ──────────────────────────────────────────────────────────────────────────────────


async def _usuario(
    cliente: httpx.AsyncClient, textos: list[str], numero: int, por_usuario: int
) -> list[Medida]:
    """Um usuário: manda a análise seguinte assim que a anterior responde."""
    medidas = []
    for vez in range(por_usuario):
        texto = textos[(numero * por_usuario + vez) % len(textos)]
        inicio = perf_counter()
        try:
            resposta = await cliente.post("/api/analises", json={"texto": texto})
        except httpx.HTTPError as erro:
            medidas.append(Medida(None, (perf_counter() - inicio) * 1000, type(erro).__name__))
        else:
            medidas.append(Medida(resposta.status_code, (perf_counter() - inicio) * 1000))
    return medidas


async def rodar_fase(
    cliente: httpx.AsyncClient, textos: list[str], usuarios: int, por_usuario: int
) -> tuple[list[Medida], float]:
    """Todos os usuários começam juntos. Devolve as medidas e a duração da fase."""
    inicio = perf_counter()
    por_usuario_medidas = await asyncio.gather(
        *(_usuario(cliente, textos, numero, por_usuario) for numero in range(usuarios))
    )
    duracao_s = perf_counter() - inicio
    return [medida for medidas in por_usuario_medidas for medida in medidas], duracao_s


# ── O relatório ──────────────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Carimbo:
    quando: datetime
    commit: str
    maquina: str
    sistema: str
    python: str
    postgres: str
    textos: int
    aquecimento: int


def _num(valor: float, casas: int = 1) -> str:
    return f"{valor:.{casas}f}".replace(".", ",")


def _ms(valor: float) -> str:
    return f"{_num(valor)} ms"


def _outras(resumo: Resumo) -> str:
    if not resumo.outras:
        return "nenhuma"
    return ", ".join(f"{qual}: {quantas}" for qual, quantas in sorted(resumo.outras.items()))


def _linha(nome: str, referencia: str, carga: str) -> str:
    return f"| {nome} | {referencia} | {carga} |"


def montar_relatorio(carimbo: Carimbo, referencia: Fase, carga: Fase) -> str:
    um, cem = referencia.resumo, carga.resumo
    falhas = veredito(carga)
    linhas = [
        f"# Teste de carga local — RNF02 ({carimbo.quando:%Y-%m-%d %H:%M})",
        "",
        "| Carimbo | |",
        "|---|---|",
        f"| Quando | {carimbo.quando:%Y-%m-%d %H:%M} |",
        f"| Commit | {carimbo.commit} |",
        f"| Máquina | {carimbo.maquina} |",
        f"| Sistema | {carimbo.sistema} · Python {carimbo.python} |",
        f"| Banco | {carimbo.postgres}, no Docker desta máquina (banco de teste) |",
        "| Servidor | um processo do uvicorn em `127.0.0.1`, como o da imagem de produção |",
        "| IA | desligada (`IA_ATIVADA=false`, sem chave) |",
        "| Bases de reputação | sem chave: nenhuma é consultada |",
        f"| Textos | {carimbo.textos} mensagens do corpus sintético, em rodízio |",
        "",
        "## Critério, fixado antes de medir",
        "",
        f'"Sem degradação", com {carga.usuarios} usuários simultâneos, quer dizer:',
        "",
        "1. 100% das respostas com status 200;",
        "2. 100% das análises registradas no banco (a falha de registro é descartada em "
        "silêncio e não aparece no status: ADR-0012);",
        f"3. p95 abaixo de {TETO_DO_P95_MS // 1000} s, o teto do RNF01.",
        "",
        "A razão entre o p95 com 100 usuários e com 1 é mostrada, mas não decide.",
        "",
        "## Resultado",
        "",
        f"| | {referencia.usuarios} usuário (referência) | {carga.usuarios} usuários simultâneos |",
        "|---|---|---|",
        _linha("Análises pedidas", str(um.pedidas), str(cem.pedidas)),
        _linha(
            "Respostas com status 200",
            f"{um.com_200} de {um.pedidas}",
            f"{cem.com_200} de {cem.pedidas}",
        ),
        _linha("Outras respostas", _outras(um), _outras(cem)),
        _linha(
            "Análises registradas no banco",
            f"{referencia.registradas} de {um.pedidas}",
            f"{carga.registradas} de {cem.pedidas}",
        ),
        _linha("p50", _ms(um.p50_ms), _ms(cem.p50_ms)),
        _linha("p95", _ms(um.p95_ms), _ms(cem.p95_ms)),
        _linha("p99", _ms(um.p99_ms), _ms(cem.p99_ms)),
        _linha("Máxima", _ms(um.maxima_ms), _ms(cem.maxima_ms)),
        _linha("Duração da fase", f"{_num(um.duracao_s)} s", f"{_num(cem.duracao_s)} s"),
        _linha("Análises por segundo", _num(um.por_segundo), _num(cem.por_segundo)),
        "",
        f"O p95 com {carga.usuarios} usuários é {_num(cem.p95_ms / um.p95_ms)} vezes o de "
        f"{referencia.usuarios} usuário. O tempo é o que o cliente esperou, com a fila do "
        "servidor dentro.",
        "",
    ]
    if falhas:
        linhas += ["**Fora do critério.**", "", *(f"- {falha}" for falha in falhas)]
    else:
        linhas += [
            "**Dentro do critério.** Todas as respostas com 200, todas as análises registradas "
            f"e p95 abaixo de {TETO_DO_P95_MS // 1000} s."
        ]
    linhas += [
        "",
        "## Como foi medido",
        "",
        f"- Antes: 1 análise de sondagem e {carimbo.aquecimento} de aquecimento, fora da conta.",
        f"- Referência: 1 usuário, {um.pedidas} análises, uma depois da outra.",
        f"- Carga: {carga.usuarios} usuários começando juntos, {cem.pedidas // carga.usuarios} "
        "análises cada, a seguinte assim que a anterior responde, sem pausa. É mais duro do "
        "que gente de verdade, que lê a resposta antes de mandar outra.",
        "- Cada usuário é um visitante sem conta, em `POST /api/analises`.",
        "- O registro é contado no banco depois de cada fase, e as linhas são apagadas no fim.",
        "- Antes de subir o servidor, a ferramenta confere no `Settings` que a IA está desligada "
        "e que não há chave; a sondagem confirma pela resposta.",
        "",
        "## Limitações",
        "",
        "- **Só em máquina local.** A VM de produção não foi medida, e é bem menor do que esta "
        "máquina: o número daqui não vale para lá.",
        "- **Cliente e servidor na mesma máquina**, disputando o mesmo processador.",
        "- **Só o backend.** Sem o Caddy e sem o servidor do Next, que em produção ficam na "
        "frente.",
        "- **Só o caminho sem a IA e sem as bases de reputação** (ADR-0003). Com a IA ligada, "
        "cada análise espera a resposta dela, e a cota do dia e o teto de gasto limitam quantas "
        "saem com IA.",
        "- **Só texto, de visitante sem conta.** O print não existe sem a IA; login, cadastro e "
        "histórico não foram medidos.",
        "- **Uma rodada**, de poucos segundos. Não mede horas de uso nem o banco cheio.",
        "",
    ]
    return "\n".join(linhas)


# ── Banco de teste ───────────────────────────────────────────────────────────────────────────


def _preparar_banco(banco: str) -> Engine:
    """Esquema pelo Alembic, e nenhuma linha de antes: assim, o que for contado é desta medição."""
    config = Config(str(ALEMBIC_INI))
    config.attributes["database_url"] = banco
    config.attributes["configure_logger"] = False
    command.upgrade(config, "head")
    engine = create_engine(banco, hide_parameters=True)
    cheias = _tabelas_com_linhas(engine)
    if cheias:
        engine.dispose()
        raise Recusado(
            f"O banco de teste já tem linhas ({', '.join(cheias)}). Esvazie-o antes de medir."
        )
    return engine


def _tabelas_com_linhas(engine: Engine) -> list[str]:
    with engine.connect() as conexao:
        return [
            tabela.name
            for tabela in Base.metadata.sorted_tables
            if conexao.scalar(select(func.count()).select_from(tabela))
        ]


def _analises_registradas(engine: Engine) -> int:
    with engine.connect() as conexao:
        return conexao.scalar(select(func.count()).select_from(Analise)) or 0


def _apagar_analises(engine: Engine) -> None:
    """Os indicadores vão junto: a chave estrangeira apaga em cascata."""
    with engine.begin() as conexao:
        conexao.execute(delete(Analise))


def _versao_do_postgres(engine: Engine) -> str:
    with engine.connect() as conexao:
        versao = str(conexao.scalar(text("select version()")))
    # "PostgreSQL 16.4 on x86_64-pc-linux-musl, compiled by ..." → "PostgreSQL 16.4"
    return " ".join(versao.split()[:2])


# ── Servidor ─────────────────────────────────────────────────────────────────────────────────


def _porta_ocupada() -> bool:
    try:
        with socket.create_connection(("127.0.0.1", PORTA), timeout=0.5):
            return True
    except OSError:
        return False


def _conferir_configuracao(ambiente: dict[str, str]) -> None:
    """Sem chamar nada: o mesmo `Settings`, no mesmo ambiente e na mesma pasta do servidor."""
    resposta = subprocess.run(
        [sys.executable, "-c", _PERGUNTA_AO_SETTINGS],
        cwd=BACKEND,
        env=ambiente,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    if resposta.stdout.strip() != _RESPOSTA_ESPERADA:
        raise Recusado(
            "O Settings não confirmou a IA desligada e as três chaves ausentes. Nada foi medido."
        )


def _subir_servidor(ambiente: dict[str, str], log: IO[bytes]) -> subprocess.Popen[bytes]:
    """Um processo só, com os mesmos argumentos do Dockerfile (`--loop none`: ADR-0007)."""
    processo = subprocess.Popen(
        [
            *[sys.executable, "-m", "uvicorn", "app.main:app"],
            *["--host", "127.0.0.1", "--port", str(PORTA), "--loop", "none"],
        ],
        cwd=BACKEND,
        env=ambiente,
        stdout=log,
        stderr=subprocess.STDOUT,
    )
    limite = time.monotonic() + ESPERA_PELA_SUBIDA_S
    while time.monotonic() < limite:
        if processo.poll() is not None:
            break
        try:
            # `trust_env=False`: nenhum proxy do sistema entra no caminho.
            if httpx.get(f"{SERVIDOR}/health", timeout=2, trust_env=False).status_code == 200:
                return processo
        except httpx.HTTPError:
            pass
        time.sleep(0.3)
    _parar_servidor(processo)
    raise Recusado(
        "O servidor não subiu com /health em 200. O Postgres do docker compose está de pé?"
    )


def _parar_servidor(processo: subprocess.Popen[bytes]) -> None:
    if processo.poll() is None:
        processo.terminate()
        processo.wait(timeout=10)


# ── A rodada ─────────────────────────────────────────────────────────────────────────────────


async def _medir(
    engine: Engine, processo: subprocess.Popen[bytes], textos: list[str]
) -> tuple[Fase, Fase]:
    """Sondagem → aquecimento → 1 usuário → 100 usuários. As contagens no banco ficam entre as
    fases, com nenhum pedido no ar."""
    limites = httpx.Limits(max_connections=USUARIOS, max_keepalive_connections=USUARIOS)
    async with httpx.AsyncClient(
        base_url=SERVIDOR, timeout=TIMEOUT_DO_PEDIDO_S, limits=limites, trust_env=False
    ) as cliente:
        sondagem = await cliente.post("/api/analises", json={"texto": SONDAGEM})
        if sondagem.status_code != 200:
            raise Recusado(f"A sondagem voltou com status {sondagem.status_code}.")
        conferir_isolamento(sondagem.json())
        if processo.poll() is not None:
            raise Recusado("O servidor que a ferramenta subiu não está mais de pé.")

        await rodar_fase(cliente, textos, usuarios=1, por_usuario=AQUECIMENTO)
        _apagar_analises(engine)

        print(f"Referência: 1 usuário, {ANALISES_DA_REFERENCIA} análises…")
        medidas, duracao_s = await rodar_fase(
            cliente, textos, usuarios=1, por_usuario=ANALISES_DA_REFERENCIA
        )
        referencia = Fase(1, resumir(medidas, duracao_s), _analises_registradas(engine))
        _apagar_analises(engine)

        print(f"Carga: {USUARIOS} usuários, {ANALISES_POR_USUARIO} análises cada…")
        medidas, duracao_s = await rodar_fase(
            cliente, textos, usuarios=USUARIOS, por_usuario=ANALISES_POR_USUARIO
        )
        carga = Fase(USUARIOS, resumir(medidas, duracao_s), _analises_registradas(engine))
    return referencia, carga


def _maquina() -> str:
    return f"{platform.processor() or platform.machine()}, {os.cpu_count()} núcleos lógicos"


def ler_argumentos(argumentos: list[str] | None = None) -> argparse.Namespace:
    """Não há opção de endereço nem de banco: o servidor é local e o banco é o de teste."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument(
        "--maquina",
        help="descrição da máquina para o relatório (ex.: 'Core i7-12700H, 32 GB de RAM')",
    )
    return parser.parse_args(argumentos)


def main(argumentos: list[str] | None = None) -> int:
    opcoes = ler_argumentos(argumentos)
    try:
        banco = validar_banco_de_teste(_ConfigDoBanco().test_database_url)
        if _porta_ocupada():
            raise Recusado(
                f"Já há um servidor na porta {PORTA}. A ferramenta só mede o que ela mesma sobe."
            )
        ambiente = ambiente_do_servidor(banco, os.environ)
        _conferir_configuracao(ambiente)
        engine = _preparar_banco(banco)
    except Recusado as erro:
        print(f"RECUSADO: {erro}")
        return 2

    textos = [caso.conteudo for caso in carregar_corpus(PASTA_CASOS)]
    try:
        # O log do servidor vai para um arquivo temporário, que some ao fechar: ninguém o lê, e
        # um cano cheio travaria o servidor no meio da medição.
        with tempfile.TemporaryFile() as log:
            processo = _subir_servidor(ambiente, log)
            try:
                referencia, carga = asyncio.run(_medir(engine, processo, textos))
            finally:
                _parar_servidor(processo)
        carimbo = Carimbo(
            quando=datetime.now(),
            commit=_commit(),
            maquina=opcoes.maquina or _maquina(),
            sistema=platform.platform(),
            python=platform.python_version(),
            postgres=_versao_do_postgres(engine),
            textos=len(textos),
            aquecimento=AQUECIMENTO,
        )
    except Recusado as erro:
        print(f"RECUSADO: {erro}")
        return 2
    finally:
        _apagar_analises(engine)
        sobras = _tabelas_com_linhas(engine)
        engine.dispose()
        if sobras:
            print(f"ATENÇÃO: o banco de teste ficou com linhas em {', '.join(sobras)}.")

    caminho = _caminho_novo("carga")
    caminho.write_text(montar_relatorio(carimbo, referencia, carga), encoding="utf-8")
    falhas = veredito(carga)
    print(f"Relatório: {caminho.relative_to(RAIZ)}")
    print(
        f"{USUARIOS} usuários: {carga.resumo.com_200}/{carga.resumo.pedidas} com 200, "
        f"{carga.registradas} registradas, p95 {carga.resumo.p95_ms:.0f} ms "
        f"(1 usuário: p95 {referencia.resumo.p95_ms:.0f} ms)."
    )
    for falha in falhas:
        print(f"FORA DO CRITÉRIO: {falha}")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
