"""Nomes de domínio reservados, que não existem na internet (ADR-0028, adendo).

A RFC 2606 e a RFC 6761 separam estes nomes para teste e documentação: ninguém pode registrá-los,
e nenhuma base de reputação tem o que dizer deles. Perguntar por um deles não é "base fora do
ar": é "sem dados". Por isso não são consultados, e a análise sai sem o aviso de indisponível.

É uma lista fechada, de um padrão da internet, e não peso nem padrão de golpe: por isso mora
aqui, e não no `regras.yaml`.
"""

# Finais de primeiro nível (RFC 2606, seção 2; RFC 6761, seção 6).
_FINAIS_RESERVADOS = ("test", "example", "invalid", "localhost")
# Domínios de exemplo (RFC 2606, seção 3; RFC 6761, seção 6.5).
_DOMINIOS_DE_EXEMPLO = ("example.com", "example.net", "example.org")

RESERVADOS = _FINAIS_RESERVADOS + _DOMINIOS_DE_EXEMPLO


def e_reservado(host: str) -> bool:
    """O host É um nome reservado ou termina em `.` + ele. `ficticioexample.com` não é: só
    termina com as mesmas letras."""
    return any(host == nome or host.endswith("." + nome) for nome in RESERVADOS)
