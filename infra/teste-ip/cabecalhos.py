"""Teste dos cabeçalhos de segurança, de ponta a ponta (ADR-0029, adendo de 29/11/2026).

Roda DENTRO de um contêiner cliente, na rede do compose, contra a pilha de verdade, com o
`Caddyfile` de produção. O que ele confere em cada resposta:

- os cabeçalhos de segurança estão lá, uma vez só e com o valor esperado;
- os que dizem qual programa respondeu (`Server`, `X-Powered-By`, `Via`) não estão;
- a política de conteúdo sai só no modo que relata (`Content-Security-Policy-Report-Only`). A que
  bloqueia (`Content-Security-Policy`) não pode sair: ligada por engano, quebraria a tela.

Duas partes, porque a segunda precisa do frontend parado:

1. `no-ar`: uma página do Next, o `/health` (que vem do backend, repassado pelo Next) e uma
   página que não existe. São os três jeitos de uma resposta nascer com a pilha de pé.
2. `sem-frontend`: o 502 que o próprio Caddy escreve quando o frontend não responde. Sem esta
   parte, uma resposta de erro poderia sair sem os cabeçalhos e ninguém veria (aconteceu na
   primeira versão da mudança). Aqui o `Server` não é conferido: essa resposta ainda sai com
   `Server: Caddy`, pendência registrada no ADR-0029.

Só biblioteca padrão.

    python cabecalhos.py no-ar
    python cabecalhos.py sem-frontend
"""

import os
import sys
import urllib.error
import urllib.request
from email.message import Message

# O Caddy, pelo nome do serviço no compose. Trocar o alvo serve para ver o teste falhar: direto
# no frontend (http://frontend:3000) ninguém põe nem tira cabeçalho.
ALVO = os.environ.get("ALVO", "http://caddy")

# Os mesmos valores do infra/Caddyfile, escritos de novo de propósito: mudar um lado sem o outro
# quebra o teste.
EXIGIDOS = {
    "Strict-Transport-Security": "max-age=31536000",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "X-Frame-Options": "DENY",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=(), usb=()",
    "Content-Security-Policy-Report-Only": (
        "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' blob: data:; font-src 'self'; connect-src 'self'; object-src 'none'; "
        "base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
    ),
}
# A política que bloqueia fica proibida enquanto a de cima estiver só relatando (ADR-0029).
POLITICA_QUE_BLOQUEIA = "Content-Security-Policy"
PROIBIDOS = ("Server", "X-Powered-By", "Via", POLITICA_QUE_BLOQUEIA)
# No erro escrito pelo próprio Caddy, o `Server: Caddy` ainda sai (docstring, parte 2).
PROIBIDOS_NO_ERRO_DO_CADDY = ("X-Powered-By", "Via", POLITICA_QUE_BLOQUEIA)

OK = 200
NAO_ENCONTRADA = 404
SEM_FRONTEND = 502


def pedir(caminho: str) -> tuple[int, Message]:
    """O status e os cabeçalhos da resposta, venha ela com sucesso ou com erro."""
    try:
        with urllib.request.urlopen(f"{ALVO}{caminho}", timeout=30) as resposta:
            return int(resposta.status), resposta.headers
    except urllib.error.HTTPError as erro:
        return erro.code, erro.headers


def problemas(cabecalhos: Message, proibidos: tuple[str, ...]) -> list[str]:
    achados = []
    for nome, esperado in EXIGIDOS.items():
        # `get_all` e não `get`: o cabeçalho repetido (um do Caddy, outro de quem respondeu
        # atrás dele) também é erro.
        valores = cabecalhos.get_all(nome) or []
        if valores != [esperado]:
            achados.append(f"{nome}: esperava uma vez {esperado!r}, veio {valores}")
    for nome in proibidos:
        valores = cabecalhos.get_all(nome) or []
        if valores:
            achados.append(f"{nome}: não devia sair, veio {valores}")
    return achados


def conferir(
    descricao: str,
    caminho: str,
    status_esperado: int,
    proibidos: tuple[str, ...] = PROIBIDOS,
) -> bool:
    status, cabecalhos = pedir(caminho)
    achados = problemas(cabecalhos, proibidos)
    # O status entra na conferência para o teste não passar sem ter visto o caso que descreve.
    if status != status_esperado:
        achados.insert(0, f"status: esperava {status_esperado}, veio {status}")
    if achados:
        print(f"FALHOU: {descricao} ({caminho})")
        for achado in achados:
            print(f"  - {achado}")
        return False
    print(f"ok: {descricao} ({caminho}, {status})")
    return True


def no_ar() -> bool:
    resultados = [
        conferir("página do site", "/", OK),
        conferir("resposta do backend, repassada pelo frontend", "/health", OK),
        conferir("página que não existe", "/pagina-que-nao-existe", NAO_ENCONTRADA),
    ]
    return all(resultados)


def sem_frontend() -> bool:
    return conferir(
        "erro escrito pelo próprio Caddy", "/", SEM_FRONTEND, PROIBIDOS_NO_ERRO_DO_CADDY
    )


PARTES = {"no-ar": no_ar, "sem-frontend": sem_frontend}

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in PARTES:
        print(f"uso: python cabecalhos.py {' | '.join(PARTES)}")
        sys.exit(2)
    sys.exit(0 if PARTES[sys.argv[1]]() else 1)
