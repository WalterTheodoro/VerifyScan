"""Configuração da aplicação, lida do `.env` da raiz do repositório."""

from decimal import Decimal
from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, ValidationInfo, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Esquemas que o Neon (e a maioria dos provedores) entrega sem o driver. O SQLAlchemy lê
# `postgresql://` como psycopg2, que não está instalado; o driver do projeto é o psycopg3
# (ADR-0001). `postgres://` é o apelido aceito pelo libpq, mas o SQLAlchemy não o reconhece.
_ESQUEMAS_SEM_DRIVER = ("postgresql://", "postgres://")
_ESQUEMA_DO_PROJETO = "postgresql+psycopg://"


def normalizar_database_url(url: str) -> str:
    """Troca só o esquema; usuário, host, banco e query (`sslmode`, ...) passam intactos."""
    for esquema in _ESQUEMAS_SEM_DRIVER:
        if url.startswith(esquema):
            return _ESQUEMA_DO_PROJETO + url.removeprefix(esquema)
    return url


class Settings(BaseSettings):
    """Variáveis de ambiente do backend.

    Só entram aqui as variáveis que a fase atual realmente usa. As demais estão
    documentadas em `.env.example` e passam a ser lidas na fase em que forem necessárias.
    """

    # O `.env` fica na raiz do monorepo, mas o backend costuma ser executado de dentro de
    # `backend/`. A tupla cobre os dois casos sem depender do diretório atual.
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        # Erro de validação sem o valor recebido: um segredo curto demais ou um campo faltando
        # imprimiriam o valor (ou todas as variáveis lidas, com a senha do `DATABASE_URL`) no log
        # da subida.
        hide_input_in_errors=True,
    )

    app_env: str = "local"
    log_level: str = "INFO"
    # `json`: uma linha por log, para a plataforma indexar. `texto`: legível, para o terminal de
    # desenvolvimento (ADR-0026).
    log_format: Literal["json", "texto"] = "json"

    # Token de `GET /metrics` (ADR-0026). Sem ele a rota responde 404. O mínimo de 32 caracteres
    # é contra um token adivinhável: a rota fica exposta na internet.
    metrics_token: SecretStr | None = Field(default=None, min_length=32)

    # Rastreamento de erros (ADR-0026). Sem DSN o Sentry nem é inicializado: é o estado do CI,
    # dos testes e de quem roda localmente.
    sentry_dsn: str | None = None
    # Vazio: usa o `APP_ENV`.
    sentry_environment: str | None = None
    # Fração das requisições que viram transação de desempenho.
    sentry_traces_sample_rate: float = Field(default=0.1, ge=0, le=1)
    # A versão que aparece em cada erro. Sem `APP_VERSION`, o commit que o Render publicou.
    app_version: str | None = None
    render_git_commit: str | None = None

    # Origens autorizadas no CORS, separadas por vírgula.
    cors_origins: str = "http://localhost:3000"

    database_url: str = "postgresql+psycopg://verifyscan:verifyscan@localhost:5432/verifyscan"
    # Ausente ou vazia: Redis desativado — o estado de produção (nada o usa: ADR-0028). O /health
    # reporta "desativado" sem tocar a rede.
    redis_url: str | None = None

    # Teto da mensagem analisada. Acima disso a análise é recusada, nunca truncada — ver
    # `ServicoAnalise._validar`. Pode baixar; subir de 5000 exige migração junto: o CHECK
    # `ck_analises_texto_ate_5000` (0004) recusaria o texto de quem está logado e o registro
    # seria descartado em silêncio. Por isso o processo nem sobe com valor maior (ADR-0018).
    texto_max_caracteres: int = Field(default=5000, gt=0, le=5000)

    # Timeout das checagens de /health. Todo I/O externo tem timeout explícito (ADR-0002).
    timeout_health_s: float = 2.0

    # Teto do registro da análise no banco. Estourar não derruba a análise (ADR-0012).
    timeout_persistencia_s: float = 2.0

    # Teto do I/O de banco da autenticação — consultas e commit, nunca o hash do Argon2.
    # Separado do de cima porque os dois falham de jeitos opostos: estourar a persistência
    # descarta o registro em silêncio; estourar este devolve 503 ao usuário (ADR-0013).
    timeout_autenticacao_s: float = 5.0

    # Validade absoluta da sessão, em dias. É também o Max-Age do cookie.
    sessao_dias: int = Field(default=7, gt=0)

    # Por quantos dias a análise feita logado fica ligada à conta (ADR-0015). Depois disso ela é
    # desvinculada e vira idêntica a uma anônima. A listagem nunca mostra nada fora da janela.
    historico_dias: int = Field(default=7, gt=0)

    # Atributo Secure do cookie de sessão. O default é o de produção: esquecer a variável no
    # Render não manda a sessão por HTTP. Só o `.env` local desliga (HTTP em localhost).
    cookie_secure: bool = True

    # Análise com o Claude (ADR-0020). Desligada por padrão: o CI e os testes nunca chamam a
    # rede, e quem liga é o `.env` local ou o Render. A ordem importa: o validador da chave lê
    # `ia_ativada`, que precisa ter sido validada antes.
    ia_ativada: bool = False
    # SecretStr: o `repr` e o `str` do Settings mostram asteriscos, nunca a chave.
    anthropic_api_key: SecretStr | None = Field(default=None, validate_default=True)
    ia_modelo: str = "claude-haiku-5-5"
    # A invariante 8 conta com 15 s para a IA. Pode baixar; subir exige rever o orçamento, por
    # isso o processo nem sobe com valor maior (mesmo raciocínio do `texto_max_caracteres`).
    ia_timeout_s: float = Field(default=15, gt=0, le=15)
    # Baixo de propósito: a saída é um JSON curto. Com o pensamento desligado (ADR-0020), o teto
    # é todo da resposta.
    ia_max_tokens: int = Field(default=700, gt=0, le=2000)

    # Print da conversa (fatia 9, ADR-0023). A leitura roda em série, antes de tudo, e ocupa o
    # lugar do OCR na invariante 8. Com a análise em 10 s no caminho de imagem, o desenho completo
    # fica em ≈ 27 s (leitura 10 + reputação 5 + análise 10 + registro 2): por isso os dois tetos
    # só podem baixar. A análise de texto continua com `ia_timeout_s`.
    ia_timeout_leitura_s: float = Field(default=10, gt=0, le=10)
    ia_timeout_analise_imagem_s: float = Field(default=10, gt=0, le=10)
    # A transcrição pode ter alguns milhares de caracteres; o JSON do contexto é curto.
    ia_max_tokens_leitura: int = Field(default=2500, gt=0, le=4000)
    # Teto da imagem recebida, em bytes. O limite da Anthropic é 10 MB em base64 (≈ 7,5 MB de
    # imagem); o frontend manda JPEG nas dimensões da API, em geral bem abaixo de 2 MB.
    imagem_max_bytes: int = Field(default=5 * 1024 * 1024, gt=0, le=7_500_000)

    # Cota diária da IA: análises por dia, texto ou print, cada uma valendo 1 (fatia 10, ADR-0024;
    # os números são do adendo de 30/11/2026: eram 5 e 25, com o print valendo 3). O dia vira à
    # meia-noite de São Paulo. Aqui o `le=` barra um valor absurdo digitado por engano, e não
    # congela a operação: num evento, a sala inteira sai por um IP só, e a cota sem conta precisa
    # poder subir naquela data. Quem segura o dinheiro é o teto global logo abaixo.
    ia_cota_sem_conta: int = Field(default=3, gt=0, le=200)
    ia_cota_com_conta: int = Field(default=10, gt=0, le=500)
    # Soma de todo mundo, pelo usage que a API devolveu. Atingido, todos ficam sem IA até a
    # meia-noite. Ajustável para eventos, com o mesmo `le=` de trava contra engano.
    ia_teto_gasto_diario_usd: Decimal = Field(default=Decimal("1.00"), gt=0, le=20)
    # Preço de tabela do Haiku 5.5 por milhão de tokens (ADR-0023). Mudou o preço ou o modelo,
    # muda aqui: o teto é calculado com estes números.
    ia_preco_entrada_usd_por_milhao: Decimal = Field(default=Decimal("0.10"), gt=0)
    ia_preco_saida_usd_por_milhao: Decimal = Field(default=Decimal("0.50"), gt=0)
    # Janela da cota: resolver a sessão e reservar as unidades, em série, antes da IA. É a única
    # etapa nova da invariante 8: com 1,5 s, o desenho completo do print fica em ≈ 28,7 s. Exceção
    # ao "os tetos só podem baixar": o `le=5` deixa folga para um banco lento, mas acima de ≈ 2,8 s
    # o desenho completo do print passa dos 30 s (ADR-0024).
    timeout_cota_s: float = Field(default=1.5, gt=0, le=5)

    # Reputação de links (ADR-0028). As duas chaves são opcionais: sem uma delas, aquela base
    # não é consultada e a resposta diz que a verificação externa não foi possível.
    # SecretStr: nunca aparece em `repr`, log nem erro.
    safe_browsing_api_key: SecretStr | None = None
    virustotal_api_key: SecretStr | None = None
    # Teto da etapa inteira (ler o cache e consultar as duas bases, em paralelo). Só pode
    # baixar: com 3 s, o pior caso do print vai a ≈ 27 s (invariante 8).
    reputacao_timeout_s: float = Field(default=3, gt=0, le=3)
    # Limites da API pública do VirusTotal: 4 por minuto e 500 por dia. O `le` é o limite dos
    # termos de uso, e não uma folga: só dá para baixar.
    virustotal_por_minuto: int = Field(default=4, ge=1, le=4)
    virustotal_por_dia: int = Field(default=500, ge=1, le=500)

    # Segredos sem default (ADR-0024). Com um default conhecido, o HMAC de um IPv4 se desfaz
    # percorrendo os 2³² endereços; sem o segredo do proxy, todo visitante sem conta cairia no IP
    # do frontend e dividiria uma cota só. Faltar qualquer um derruba a subida, nunca a cota.
    ip_hmac_segredo: SecretStr = Field(min_length=32)
    proxy_segredo: SecretStr = Field(min_length=32)

    # Tentativas de senha errada, em memória, numa janela deslizante (ADR-0024; NIST SP 800-63B-4
    # §3.2.2). A janela não passa de 15 min, o tempo que o Render gratuito leva para dormir
    # parado: um reinício por ociosidade só apaga o que já venceu. Aqui os tetos só baixam.
    login_falhas_por_conta: int = Field(default=10, gt=0, le=10)
    login_falhas_por_ip: int = Field(default=30, gt=0, le=30)
    login_janela_minutos: int = Field(default=15, gt=0, le=15)
    # Contas novas por IP e por dia, no Postgres (um contador em memória zeraria a cada sono).
    cadastros_por_ip_por_dia: int = Field(default=5, gt=0, le=5)
    # Argon2id ocupa ~19 MiB por cálculo; no Render, 512 MB. As demais esperam pela vaga.
    argon2_simultaneos: int = Field(default=2, gt=0, le=2)

    @field_validator("anthropic_api_key")
    @classmethod
    def _chave_obrigatoria_com_ia_ligada(
        cls, valor: SecretStr | None, info: ValidationInfo
    ) -> SecretStr | None:
        """Num validador do próprio campo, e não do modelo: o erro de um `model_validator`
        imprime todas as variáveis lidas, com a senha do `DATABASE_URL` junto."""
        if valor is not None and not valor.get_secret_value().strip():
            valor = None
        if valor is None and info.data.get("ia_ativada"):
            raise ValueError(
                "IA_ATIVADA=true exige ANTHROPIC_API_KEY. Defina a chave ou desligue a IA "
                "com IA_ATIVADA=false."
            )
        return valor

    @field_validator("database_url")
    @classmethod
    def _normalizar_database_url(cls, valor: str) -> str:
        return normalizar_database_url(valor)

    @field_validator("safe_browsing_api_key", "virustotal_api_key", mode="before")
    @classmethod
    def _chave_vazia_e_ausente(cls, valor: object) -> object:
        """`CHAVE=` no `.env` é o mesmo que não ter a chave."""
        if isinstance(valor, str) and not valor.strip():
            return None
        return valor

    @field_validator("redis_url")
    @classmethod
    def _redis_vazio_e_desativado(cls, valor: str | None) -> str | None:
        return valor or None

    @field_validator(
        "metrics_token",
        "sentry_dsn",
        "sentry_environment",
        "app_version",
        "render_git_commit",
        mode="before",
    )
    @classmethod
    def _vazio_e_ausente(cls, valor: object) -> object:
        """`METRICS_TOKEN=` ou `SENTRY_DSN=` no `.env` é o recurso desligado, não um valor de
        tamanho zero."""
        return valor or None

    @property
    def origens_cors(self) -> list[str]:
        return [origem.strip() for origem in self.cors_origins.split(",") if origem.strip()]


@lru_cache
def get_settings() -> Settings:
    """Instância única — evita reler o `.env` a cada requisição."""
    # Os segredos sem default vêm do ambiente ou do `.env`, que o mypy não enxerga.
    return Settings()  # type: ignore[call-arg]
