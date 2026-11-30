"""Ver as métricas da produção sem abrir o `/metrics` na internet (ADR-0029). A pedido, pelo
run-command:

    python3 -m vm.metricas <sha> [texto]

O backend não é público, e o Caddy só repassa o que o frontend atende: de fora, o `/metrics` não
existe. Aqui a leitura é feita de dentro. Quem pede ao backend é o `ler_metricas.py`, que este
módulo manda rodar no contêiner do backend, onde o token mora. A VM nunca vê o token.

O run-command devolve só os últimos 4 KB da saída, e o `/metrics` inteiro passa disso. Por isso:

- sem o texto, saem só as métricas `verifyscan_`, sem as faixas dos histogramas (`_bucket`);
- com o texto, sai toda linha que o contém: é como se chega às faixas e às métricas de HTTP;
- a hora de criação de cada série (`_created`) e os comentários nunca saem.

As métricas levam só contagens e durações, com rótulos de conjunto fechado (ADR-0026): não há
conteúdo, endereço nem conta para aparecer aqui. Mostram o volume de uso e o gasto do dia, e por
isso esta ação não é chamada por nenhum workflow: o log do Actions é público.

Os contadores vivem na memória do backend. Zeram a cada deploy e a cada reinício.
"""

import sys
from pathlib import Path

from vm import ler_metricas
from vm.sistema import ComandoFalhou, Executar, dizer, executar_de_verdade

BACKEND = "verifyscan-producao-backend-1"
# O roteiro que roda dentro do contêiner. Vai pela entrada padrão: a imagem do backend não o tem.
ROTEIRO = Path(__file__).with_name("ler_metricas.py")
# `-i`: a entrada padrão chega ao contêiner. `-I`: o Python não lê variável `PYTHON*` nem põe a
# pasta atual no caminho dos módulos; roda só o que veio pela entrada. Nenhuma variável é passada
# (`-e`): o token já está no ambiente do contêiner.
COMANDO = ["docker", "exec", "-i", BACKEND, "python", "-I", "-"]

# Abaixo dos 4096 bytes do run-command, com folga para o que ele mesmo escreve em volta.
LIMITE_DE_BYTES = 3500
# Espaço guardado para a última linha, a que diz o resultado: ela tem de caber sempre.
_RESERVA_DA_ULTIMA_LINHA = 120
NOSSAS = "verifyscan_"


def _escolher(corpo: str, filtro: str | None) -> list[str]:
    # Nunca saem: os comentários e a hora de criação de cada série (`_created`), que dobra a
    # saída e não responde nada.
    linhas = [
        linha
        for linha in corpo.splitlines()
        if linha and not linha.startswith("#") and "_created" not in linha
    ]
    if filtro is not None:
        return [linha for linha in linhas if filtro in linha]
    return [linha for linha in linhas if linha.startswith(NOSSAS) and "_bucket{" not in linha]


def _as_que_cabem(linhas: list[str]) -> list[str]:
    """Do começo para o fim, linhas inteiras, enquanto couber."""
    cabem: list[str] = []
    ocupado = 0
    for linha in linhas:
        tamanho = len(linha.encode()) + 1
        if ocupado + tamanho > LIMITE_DE_BYTES - _RESERVA_DA_ULTIMA_LINHA:
            break
        cabem.append(linha)
        ocupado += tamanho
    return cabem


def mostrar(filtro: str | None, *, executar: Executar) -> int:
    try:
        saida = executar(COMANDO, {}, ROTEIRO.read_bytes()).decode(errors="replace")
    except ComandoFalhou as erro:
        # Só o código: a saída de erro do Docker não é impressa.
        dizer(f"METRICAS_FALHOU: não deu para rodar a leitura no backend (código {erro.codigo}).")
        return 1

    situacao, _, corpo = saida.partition("\n")
    situacao = situacao.strip()
    if situacao == ler_metricas.DESLIGADAS:
        dizer(
            "METRICAS_DESLIGADAS: o backend está sem o token. Preencha o segredo METRICS-TOKEN "
            "no cofre e faça um deploy."
        )
        return 1
    if situacao.startswith(f"{ler_metricas.FALHOU}: "):
        # Escrita pelo roteiro: traz só o status ou o tipo do erro.
        dizer(situacao)
        return 1
    if situacao != ler_metricas.OK:
        # Não veio do roteiro (um erro do Python, por exemplo): não se imprime o que não se conhece.
        dizer("METRICAS_FALHOU: a leitura respondeu de um jeito inesperado.")
        return 1

    escolhidas = _escolher(corpo, filtro)
    if not escolhidas:
        dizer(
            "METRICAS_OK: nenhuma linha com esse texto."
            if filtro is not None
            else "METRICAS_OK: nenhuma métrica ainda."
        )
        return 0
    mostradas = _as_que_cabem(escolhidas)
    for linha in mostradas:
        dizer(linha)
    if len(mostradas) < len(escolhidas):
        dizer(
            f"METRICAS_OK: {len(mostradas)} de {len(escolhidas)} linhas. Para ver o resto, "
            "filtre com um texto."
        )
    else:
        dizer(f"METRICAS_OK: {len(mostradas)} linhas.")
    return 0


def main() -> int:
    # O primeiro argumento é o SHA, que o `entrar.sh` sempre passa.
    if len(sys.argv) < 2:
        dizer("uso: python3 -m vm.metricas <sha> [texto]")
        return 2
    filtro = sys.argv[2] if len(sys.argv) > 2 else None
    return mostrar(filtro, executar=executar_de_verdade)


if __name__ == "__main__":
    sys.exit(main())
