"""Lê o `/metrics` de DENTRO do contêiner do backend (ADR-0029, docs/observabilidade.md).

Este arquivo não roda na VM: o `vm.metricas` o manda, pela entrada padrão, para o Python do
contêiner do backend (`docker exec -i … python -I -`). É lá que o `METRICS_TOKEN` existe, no
ambiente do processo, e é de lá que o backend responde em 127.0.0.1. Assim o token não sai do
contêiner: não passa pela linha de comando, nem pelo script da VM, nem pela saída.

Por rodar em outro lugar, não importa nada de `vm`: só a biblioteca padrão.

A primeira linha da saída é sempre uma destas três palavras; depois de `METRICAS_OK` vem o corpo.
O programa sai sempre com código 0: quem diz o que houve é a palavra.
"""

import os
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping

ENDERECO = "http://127.0.0.1:8000/metrics"
# Todo I/O externo tem tempo limite explícito (ADR-0002). O backend responde isto em milissegundos.
TEMPO_LIMITE_S = 5
RESPONDEU = 200

OK = "METRICAS_OK"
DESLIGADAS = "METRICAS_DESLIGADAS"
FALHOU = "METRICAS_FALHOU"

# Recebe o token e devolve o status e o corpo. Um tipo, para o teste trocar por um falso.
Pedir = Callable[[str], tuple[int, str]]


def pedir_de_verdade(token: str) -> tuple[int, str]:
    pedido = urllib.request.Request(ENDERECO, headers={"Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(pedido, timeout=TEMPO_LIMITE_S) as resposta:
            return int(resposta.status), resposta.read().decode()
    except urllib.error.HTTPError as erro:
        # 401 ou 404: o backend respondeu, só não com as métricas. O corpo do erro não interessa.
        return erro.code, ""


def ler(ambiente: Mapping[str, str], pedir: Pedir) -> str:
    """O que este programa imprime. Nunca traz o token.

    O `except Exception` largo é intencional: qualquer falha ao pedir tem o mesmo destino, e da
    exceção sai só o tipo. A mensagem dela pode citar o pedido, que leva o token.
    """
    token = ambiente.get("METRICS_TOKEN", "").strip()
    if not token:
        # Sem o token o backend responde 404 a qualquer pedido (`app/api/metricas.py`).
        return DESLIGADAS
    try:
        status, corpo = pedir(token)
    except Exception as erro:
        return f"{FALHOU}: {type(erro).__name__}"
    if status != RESPONDEU:
        return f"{FALHOU}: o backend respondeu {status}"
    return f"{OK}\n{corpo}"


if __name__ == "__main__":
    print(ler(os.environ, pedir_de_verdade))
