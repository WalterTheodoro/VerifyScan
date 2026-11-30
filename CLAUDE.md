# CLAUDE.md — VerifyScan

> Arquivo de contexto permanente do projeto. O Claude Code lê isto em toda sessão.
> Mantenha curto e denso. Detalhe vai em `docs/`, não aqui.

## 1. O que é

VerifyScan é o TCC de Walter Theodoro Butenes Alves (Engenharia de Software — Católica SC).
Plataforma web que recebe uma mensagem suspeita (texto, link, print ou e-mail) e devolve
**nível de risco (BAIXO / MÉDIO / ALTO) + fatores identificados + recomendação**, em português
acessível a usuários com baixo letramento digital.

O coração do produto é um **pipeline heurístico próprio**. A IA **não decide risco sozinha**:
ela lê a mensagem, sugere um nível e escreve a explicação, e uma regra fixa deixa o nível final
no maior dos dois — ela pode subir, nunca baixar (ADR-0020).

Especificação completa: `docs/RFC-VerifyScan-v1.1.pdf`, com a errata final em
`docs/errata-rfc-v1.1.md`. Plano de execução: `docs/plano-de-execucao.md`. Situação de cada
requisito: `docs/requisitos.md`; user stories: `docs/user-stories.md`; diagramas C4:
`docs/arquitetura.md`. A Wiki do GitHub resume esses documentos e é mantida à parte.
Decisões: `docs/adr/`. Logs, métricas e erros: `docs/observabilidade.md`. Análise estática:
SonarQube Cloud, pelo CI (ADR-0027). Produção, deploy, backup e logs da VM: `docs/deploy.md`
(ADR-0029).

## 2. Stack (fixa — não trocar sem ADR)

| Camada | Tecnologia |
|---|---|
| Frontend | Next.js (App Router) + TypeScript + Tailwind |
| Backend | Python 3.12 + FastAPI + Pydantic v2 |
| Pacotes Python | `uv` (não usar pip/poetry direto) |
| ORM / migrações | SQLAlchemy 2.0 (async) + Alembic |
| Banco | PostgreSQL 16 |
| Cache | Redis 7 (TTL 24h) |
| Leitura de print | Claude com visão (mesmo modelo da IA) + Pillow em memória (ADR-0023; o Tesseract saiu) |
| LLM | Anthropic API — `claude-haiku-5-5`, SDK `anthropic`, saída estruturada (ADR-0020) |
| Testes | pytest + pytest-asyncio + httpx.AsyncClient |
| Lint/format | ruff (lint + format) + mypy no backend |
| Infra local | Docker Compose (Postgres + Redis) |
| Produção | Uma VM na Azure (Chile) com Docker Compose: Caddy, frontend, backend e Postgres. Deploy pelo GitHub Actions, sem SSH; infraestrutura em Bicep (ADR-0029) |

Ambiente de desenvolvimento: **Windows**. Não gerar `Makefile`. Comandos devem funcionar em
PowerShell. Nada de `&&` encadeado em scripts do `package.json` sem alternativa cross-platform.

## 3. Comandos

```powershell
# subir dependências de infra
docker compose up -d

# backend (o .env precisa de IP_HMAC_SEGREDO e PROXY_SEGREDO, sem default: ADR-0024)
cd backend
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --port 8000 --loop none --reload   # --loop none: ver ADR-0007

# qualidade (rodar sempre antes de commitar)
uv run ruff format .
uv run ruff check . --fix
uv run mypy app
uv run pytest -q                       # integração pulada sem TEST_DATABASE_URL
uv run pytest -q -m integracao         # só os que falam com o Postgres de teste
uv run pytest -q -m "not integracao"   # só unitários, sem banco
uv run pytest -q --cov=app --cov-report=term-missing   # cobertura; reprova abaixo de 75% (ADR-0025)

# banco de teste (uma vez) e conferência de esquema
docker compose exec postgres createdb -U verifyscan verifyscan_teste
uv run alembic check                   # falha se modelo e migração divergirem

# avaliação contra o corpus rotulado (ADR-0021); relatório novo em docs/avaliacoes/
uv run python -m tools.avaliar_corpus                            # motor, offline, as duas divisões
uv run python -m tools.avaliar_corpus --com-ia --divisao teste   # motor + IA real (fora do CI)
uv run python -m tools.avaliar_corpus --gravar-linha-de-base     # só se o corpus ou o motor mudou
uv run python -m tools.sortear_divisao                           # divide só os casos novos

# análise com IA contra a API real, 26 amostras sintéticas (fora do CI; usa a chave do .env)
uv run python -m tools.testar_ia

# as duas bases de reputação de verdade (fora do CI). A chave do Google só vale no IP da VM:
# roda no contêiner de produção, pelo comando do adendo do ADR-0028
uv run python -m tools.testar_reputacao

# teste de carga do RNF02 (ADR-0003), só LOCAL e fora do CI: sobe o próprio backend em
# 127.0.0.1:8010, com a IA desligada e sem chaves, no banco de teste; relatório novo em docs/avaliacoes/
uv run python -m tools.teste_de_carga

# prints sintéticos (ADR-0023): PNGs em corpus/prints-gerados/ (ignorada pelo git), via Edge
uv run python -m tools.gerar_prints                    # calibração (p01…p45)
uv run python -m tools.avaliar_prints                  # leitura + análise, API real, fora do CI
uv run python -m tools.gerar_prints --divisao teste    # a medida limpa: gerar e medir UMA vez

# scripts da VM (infra/vm/, só biblioteca padrão), de dentro de backend/
uv run ruff format ../infra
uv run ruff check ../infra
uv run mypy --strict --platform linux --explicit-package-bases ../infra/vm
uv run pytest ../infra -q -p no:cacheprovider

# frontend
cd frontend
npm install
npm install <pacote> --before=AAAA-MM-DD   # instalar ou atualizar: sempre com a data de 14 dias atrás (ADR-0022)
npm run dev        # http://localhost:3000
npm run lint
npm test           # Vitest + cobertura de app/** e do código da raiz; reprova abaixo de 25% (ADR-0025)
```

## 4. Estrutura

```
verifyscan/
├─ CLAUDE.md
├─ docker-compose.yml
├─ sonar-project.properties   # análise estática (ADR-0027): escopo, cobertura importada e
│                            #   cada questão aceita, com o motivo; roda só no job `sonar` do CI
├─ .github/workflows/      # ci.yml (testes, cadeia de IP, Bicep, scripts da VM, sonar) e
│                          #   deploy.yml (depois do CI verde na master: imagens e VM; ADR-0029)
├─ infra/                  # a produção (ADR-0029, docs/deploy.md)
│  ├─ main.bicep           # tudo o que existe na Azure, menos o valor dos segredos;
│  │                       #   producao.bicepparam, cloud-init.yaml, orcamento.bicep
│  ├─ compose.yml          # a pilha da VM; Caddyfile (HTTPS, HSTS e os outros cabeçalhos de
│  │                       #   segurança, política de conteúdo só relatando, IP da conexão, log
│  │                       #   sem o pedido)
│  ├─ teste-ip/            # os testes do CI na pilha inteira: X-Forwarded-For forjado não muda
│  │                       #   a chave da cota; toda resposta leva os cabeçalhos de segurança, e
│  │                       #   a política de conteúdo que bloqueia não sai
│  └─ vm/                  # o que roda DENTRO da VM, em Python só com a biblioteca padrão:
│                          #   entrar.sh (a porta do run-command), deploy.py (com volta
│                          #   automática), backup.py, restaurar.py, migrar_neon.py, alerta.py
│                          #   (falha do backup → Sentry), logs.py, metricas.py (lê o /metrics
│                          #   por dentro, resumido) e ler_metricas.py (o roteiro que roda no
│                          #   contêiner do backend, onde o token mora), contagem.py (linhas por
│                          #   tabela, na migração e na restauração), azure.py (cofre e blobs
│                          #   com a identidade da VM), systemd/ (backup diário); testes em
│                          #   vm/tests/, com o Docker e a Azure falsos
├─ docs/
│  ├─ RFC-VerifyScan-v1.1.pdf
│  ├─ errata-rfc-v1.1.md   # final: cada desvio do RFC, com o porquê (28 itens)
│  ├─ requisitos.md        # matriz RF/RNF: situação e evidência; mudou requisito, muda aqui
│  ├─ user-stories.md      # histórias dos três fluxos, com critérios e o teste de cada uma
│  ├─ arquitetura.md       # C4 em Mermaid: contexto, contêineres e implantação na Azure
│  ├─ plano-de-execucao.md
│  ├─ diario.md            # log de sessões — vira capítulo da monografia
│  ├─ deploy.md            # produção: deploy, voltar versão, backup, restauração, logs sem SSH
│  ├─ avaliacoes/          # relatórios do avaliar_corpus, do avaliar_prints e do teste_de_carga
│  │                       #   (AAAA-MM-DD-<modo>.md), nunca sobrescritos
│  └─ adr/                 # ADR-000N-titulo.md
├─ corpus/
│  ├─ casos/               # NNNN-slug.yaml: sintético, rotulado, anonimizado, divisão fixa
│  ├─ prints-gerados/      # PNGs do gerar_prints — ignorada pelo git, nunca versionar
│  ├─ para-o-walter.md     # modelo dos casos escritos à mão (autor: walter)
│  └─ README.md            # proveniência, formato, placeholders e critério de rotulagem
├─ backend/
│  └─ app/
│     ├─ api/              # rotas FastAPI (finas, sem regra de negócio)
│     ├─ services/         # a regra de negócio mora aqui — é o destino do que api/ não pode ter;
│     │                    #   cota da IA e teto de gasto (cota.py), senhas erradas em memória
│     │                    #   (tentativas.py), uso diário no banco (repositorio_uso.py; ADR-0024)
│     ├─ analyzers/        # TextAnalyzer, URLExtractor, DomainAnalyzer (léxico, PSL embutida,
│     │                    #   ADR-0022). Não há EmailAnalyzer: saiu do escopo (errata, item 8)
│     ├─ ocr/              # o print: imagem.py (bytes iniciais, Pillow, sem metadados) e
│     │                    #   leitura.py (LeitorDePrint: Claude com visão, conjunto fechado; ADR-0023)
│     ├─ reputation/       # reputação de links, só pelo domínio (ADR-0028): verificador.py (o
│     │                    #   URLChecker: cache, cota do VirusTotal, teto de 3 s),
│     │                    #   safe_browsing.py, virustotal.py, fatores.py, reservados.py (nomes
│     │                    #   das RFC 2606 e 6761, que não são consultados); nos testes, o
│     │                    #   transporte HTTP é falso (httpx.MockTransport)
│     ├─ scoring/          # ScoringEngine, regras.yaml, respostas.yaml (plano B), combinar()
│     ├─ formulator/       # análise com IA: cliente, prompt, saída e limpeza (ADR-0020)
│     ├─ models/           # SQLAlchemy: Analise, IndicadorRisco, Usuario, SessaoUsuario,
│     │                    #   UsoDiario, GastoDiarioIA, ReputacaoCache, ReputacaoUso
│     ├─ schemas/          # Pydantic (contrato da API)
│     └─ core/             # config, segurança (hash Argon2id com semáforo), cache, logs, timeouts,
│                          #   IP do visitante e HMAC (ip.py), dia de São Paulo (relogio.py);
│                          #   observabilidade (ADR-0026): logs JSON e eventos (logs.py), id e log
│                          #   da requisição (requisicao.py), métricas (metricas.py, em
│                          #   GET /metrics com METRICS_TOKEN), Sentry só com DSN (sentry.py)
│  ├─ alembic/versions/    # migrações (0001 análise, 0002 usuários e sessões, 0003 vínculo
│  │                       #   análise→conta, 0004 texto só com dono, 0005 níveis do motor e da
│  │                       #   IA + explicação só com dono, 0006 tipo imagem + contexto do print só
│  │                       #   com dono, 0007 uso diário e gasto da IA, 0008 cache e contador
│  │                       #   da reputação de links); esquema só por aqui
│  ├─ tools/               # avaliar_corpus + linha_de_base_motor.json (gate do CI, só calibração),
│  │                       #   sortear_divisao, pii, testar_ia + amostras_ia.yaml, gerar_prints +
│  │                       #   avaliar_prints + prints_sinteticos.yaml (só ids e variações),
│  │                       #   teste_de_carga (RNF02: só local, sem IA e sem chaves, banco de teste)
│  └─ tests/
│     └─ integracao/       # únicos testes com banco: Postgres de TEST_DATABASE_URL (§6)
└─ frontend/
   ├─ next.config.ts       # proxy /api/* e /health → API_URL_INTERNA (ADR-0014)
   ├─ proxy.ts             # repassa o IP do visitante com o PROXY_SEGREDO (ADR-0024) e gera o
   │                       #   X-Request-ID (ADR-0026)
   ├─ instrumentation.ts   # Sentry no servidor do Next e, em instrumentation-client.ts, no
   │                       #   navegador: só com NEXT_PUBLIC_SENTRY_DSN, sem Replay (ADR-0026)
   ├─ vitest.config.ts     # testes e cobertura: app/** + proxy.ts e instrumentation*.ts, threshold
   │                       #   25% (ADR-0025); a mesma lista vale no Sonar (ADR-0027)
   └─ app/
      ├─ page.tsx          # análise e resultado na mesma página (ADR-0010); texto ou print
      │                    #   (botão, Ctrl+V, soltar; ADR-0023)
      ├─ entrar/ cadastro/ # telas de conta (página de servidor + formulario.tsx cliente)
      ├─ conta/            # "Minha conta": layout com menu + historico/ dados/ privacidade/
      │                    #   (rotas aninhadas, ADR-0016)
      ├─ privacidade/      # aviso de privacidade público (mesmo componente da conta)
      ├─ status/           # diagnóstico de infraestrutura, não é tela de usuário
      ├─ _componentes/     # cabeçalho, área de sessão, rodapé, campo de senha, avisos do envio,
      │                    #   raiz-da-pagina (elemento único na raiz; rolagem do Next 16),
      │                    #   nivel-risco (palavra + ícone), aviso-privacidade,
      │                    #   resultado (placa do resultado: home e histórico, ADR-0018; com IA,
      │                    #   tipo, sinais e passos dela, ADR-0020; links só pelo domínio,
      │                    #   ADR-0022; "O que lemos no print", ADR-0023)
      └─ _lib/             # chamadas ao backend (conta.ts, historico.ts, gestao-conta.ts), aviso de
                           #   conta excluída (sessionStorage), os hooks de envio e carga, imagem.ts
                           #   (canvas, tamanho da Anthropic, sem EXIF/XMP, 5 MB, lado ≥ 200 px),
                           #   print.ts, ip.ts (IP do visitante para o proxy), cota.ts ("Restam N"),
                           #   falha-da-analise.ts (a frase de cada falha) e
                           #   tela-da-analise.ts (reducer da tela: quando o erro sai), sentry.ts (o
                           #   que vai ao Sentry e o que nunca vai) e request-id.ts; fora de _lib:
                           #   global-error.tsx (erro global, em pt-BR) e sentry-tunnel/ (reenvia
                           #   os eventos ao Sentry sem o IP; público em /monitoramento); testes em
                           #   Vitest ao lado do arquivo (*.test.ts, *.test.tsx); componentes e
                           #   hooks em jsdom com Testing Library (ADR-0025)
```

## 5. Invariantes — nunca violar

Estas regras vêm do RFC e são o que sustenta a defesa do trabalho. Se uma tarefa parecer exigir
quebrar uma delas, **pare e pergunte**.

1. **A LLM lê a mensagem só como dado e nunca decide sozinha** (RF13 pela errata 13, ADR-0020).
   A mensagem vai entre delimitadores, escapada, e o prompt diz que ela nunca é instrução. O nível
   final é o **maior** entre o do motor e o sugerido pela IA — ela pode subir, nunca baixar —,
   garantido em `combinar()`, no `RegistroAnalise` e no CHECK `ck_analises_nivel_e_o_maior`. O que
   ela escreve só chega à tela depois de limpo (sem link, e-mail, telefone nem HTML, sem
   afirmação positiva de segurança e sem item que fale do motor, do algoritmo, dos fatores ou das
   pistas). As descrições dos fatores do motor seguem sendo só templates do `regras.yaml`, sem
   trecho da mensagem; as de link usam só `{marca}`, nunca o domínio (ADR-0022). Os links chegam
   à IA como pista do que se achou deles, nunca como endereço. No print, o texto da imagem é
   dado nas duas chamadas (leitura e análise); a leitura não classifica risco; o contexto do print
   pode subir o nível ou mudar o conselho, nunca baixar; e o motor analisa só o que a pessoa
   recebeu (ADR-0023). Existe teste para cada parte.
2. **Nenhuma imagem é persistida além do ciclo de vida da requisição** (RNF06): nunca em banco,
   arquivo, cache nem log — nem temporário: o print chega em JSON (base64), vive só em memória e o
   Pillow o reencoda sem metadados (ADR-0023; multipart gravaria em disco acima de 1 MB). O teste
   verifica que nada foi escrito na árvore do projeto, que nenhum arquivo foi aberto para escrita e
   que nenhum temporário foi criado. Do print, fica só a transcrição e o contexto, com dono, pelas
   regras do texto (0004) e da explicação da IA (0005). O IP de quem pediu também nunca é gravado
   nem logado (nem pelo log de acesso do uvicorn, desligado no código): na cota e no limite de
   login vai só o HMAC dele, com segredo (ADR-0024). **Log, métrica e Sentry levam só metadado**
   (tipo, nível, duração, status, motivo, template da rota): nunca o texto, a transcrição, a
   imagem, link ou domínio analisado, e-mail, senha, IP ou HMAC dele, id de usuário, corpo, query
   string, cookie, cabeçalho de autenticação ou do proxy, nem segredo. De uma exceção saem o tipo e
   a pilha, nunca a mensagem. O evento do navegador vai ao Sentry pelo nosso servidor, sem o IP
   (ADR-0026). Existe teste com conteúdo marcado para cada saída.
3. **O sistema funciona sem a LLM** (RNF08). Desligada (`IA_ATIVADA=false`), fora do ar, acima de
   15 s, recusando, cortada ou com resposta inválida: a resposta sai só do motor, com o plano B do
   nível (`scoring/respostas.yaml`) e `explicacao_indisponivel: true`. A análise nunca falha por
   causa da IA. A saída da IA e a mensagem nunca vão para log. Cota do dia esgotada ou teto de
   gasto atingido: o texto sai só do motor, com `motivo_sem_ia: "cota"`; banco da cota fora, o
   plano B comum (ADR-0024).
4. **O sistema funciona sem as APIs externas.** VirusTotal e Safe Browsing são *enriquecimento*.
   Timeout curto, falha silenciosa, flag `verificacao_externa_indisponivel: true`. E **o sistema
   nunca abre o link da mensagem**: nem GET, nem HEAD, nem DNS, nem seguir redirecionamento
   (aviso ao golpista, conteúdo malicioso, SSRF). O DomainAnalyzer é só léxico (ADR-0022). A tela
   nunca mostra o link inteiro: só o domínio registrável, como texto. **Às bases de reputação
   vai só o domínio** (o host ao Google, o domínio registrável ao VirusTotal), de no máximo 3
   links: nunca caminho, query nem fragmento. Nome reservado para teste (`.test`, `.example`,
   `example.com`…) não é consultado nem vira aviso. O que elas apontam só soma ao score; não apontar
   não baixa nada nem vira frase de segurança. O limite do VirusTotal (4/min, 500/dia) é contado
   no banco e nunca contornado. A chave do Google vai na query: nunca em log, exceção nem Sentry.
   O aviso do Google leva "possivelmente" e a atribuição, só ao vivo (ADR-0028).
5. **Pesos e padrões vivem em `scoring/regras.yaml`**, versionado — nunca espalhados como números
   mágicos no código. Mudar peso não pode exigir mudar código. As respostas do plano B, uma por
   nível, vivem em `scoring/respostas.yaml`; o sistema nunca diz "não é golpe".
6. **Toda análise registrada grava todos os seus `IndicadorRisco` na mesma transação** (tipo,
   descrição, peso): nunca análise sem indicador nem conjunto parcial. Sem isso não há auditoria
   nem recalibração. Falha ao registrar não derruba a análise: a transação inteira é descartada,
   vira WARNING sem conteúdo da mensagem e a resposta sai igual (ADR-0012).
7. **Nada de segredo no repositório.** Chaves só via `.env` (com `.env.example` versionado). Em
   produção, só no cofre da Azure: a VM as lê com a identidade dela, e nenhuma imagem leva
   segredo (ADR-0029). O que a VM imprime aparece no log público do deploy: nunca valor de
   segredo, string de conexão nem a saída de erro do Postgres.
8. **Orçamento de tempo** (KPI < 30s): janela da cota ≤ 1,5 s **em série** antes de qualquer
   chamada à IA (sessão + reserva; no texto, depois do motor; ADR-0024) · leitura do print ≤ 10 s
   **em série** (a transcrição é a entrada das heurísticas; ocupa o lugar do OCR) · heurísticas
   locais ≤ 300ms · reputação externa ≤ 3 s, ao mesmo tempo que a janela da cota (no print, em
   série depois da leitura; ADR-0028) · por fim LLM, uma
   chamada, sem nova tentativa: ≤ 15 s no texto e ≤ 10 s no print (ADR-0020, ADR-0023) · registro
   ≤ 2 s, em série, por último, com o gasto da IA em paralelo no mesmo teto (ADR-0012, ADR-0024).
   Pior caso: texto ≈ 20,3 s; print ≈ 27 s. O proxy do
   Next corta em 90 s (ADR-0014). Os tetos só podem baixar (o `Settings` recusa valor maior), com
   uma exceção: `TIMEOUT_COTA_S` aceita até 5 s; no texto, acima de 3 s é ela que passa a mandar
   na etapa que divide com a reputação (ADR-0024, ADR-0028). Todo I/O externo tem timeout
   explícito (ADR-0002).

## 6. Convenções de código

- Português nos nomes de domínio (`nivel_risco`, `IndicadorRisco`, `fatores`), inglês em
  termos técnicos consagrados (`cache`, `token`, `handler`). Não misturar dentro do mesmo conceito.
- Type hints obrigatórios no backend; `mypy` limpo.
- Rotas FastAPI são finas: validam entrada, chamam um *service*, devolvem schema. Zero regra de
  negócio em `api/`.
- Analisadores são funções/classes puras: entram dados, saem `list[Fator]`. Sem I/O direto, sem
  acesso a banco. Isso é o que os torna testáveis e é o que será medido contra o corpus.
- **Extrator não é analisador.** Quem só encontra e normaliza — `URLExtractor`, `OCRProcessor` —
  devolve o próprio tipo (`list[URLExtraida]`, texto), não `list[Fator]`: extrair não pontua, e
  o peso do que foi extraído pertence a quem analisa depois. Mesma pureza, saída diferente.
- Todo acesso a rede fica atrás de uma interface com uma implementação *fake* determinística
  usada nos testes. Teste não faz chamada de rede — nunca. **Única exceção:** testes marcados
  `integracao` (em `tests/integracao/`) falam com um Postgres de teste — o do docker compose ou o
  serviço do CI, via `TEST_DATABASE_URL` —, **nunca com o banco de produção**. Esquema só pelo Alembic, nenhuma
  linha deixada para trás. Motivo: o bug do ADR-0007 só apareceu contra Postgres real.
- Commits em português, imperativo, escopo curto: `feat(scoring): agrega pesos por categoria`.
  Um commit por unidade lógica. Nada de commit gigante de fim de sessão.
- Mensagem de commit curta, dizendo **o que** mudou: sem detalhe de implementação, sem o nome
  "Claude" e sem nome de biblioteca. Ex.: `fix(ocr): corrige falha ao processar imagens grandes`.
- As mensagens sugeridas nunca levam a linha `Co-Authored-By` nem qualquer menção ao Claude:
  quem faz os commits é o Walter, no nome dele.
- Mensagens ao usuário final em pt-BR, tom direto e não alarmista, sem jargão técnico.

## 7. Como trabalhar comigo (regras para o agente)

- **Planeje antes de escrever.** Em qualquer tarefa que toque mais de 2 arquivos, apresente o
  plano e espere aprovação.
- **Uma tarefa por vez.** Não adiantar fases do plano. Não "aproveitar para arrumar" coisas fora
  do escopo pedido — anote em `docs/diario.md` e siga.
- **Em rodada de correção, corrija UM item por vez**, na ordem em que foi listado. Confirme antes
  de passar ao próximo.
- **Teste antes do código** sempre que houver comportamento verificável. Escreva o teste que
  falha, depois implemente.
- **Não instale dependência nova sem perguntar.** Justifique por que a biblioteca padrão ou o que
  já existe não resolve.
- **Não gere código que eu não consiga explicar numa banca.** Prefira o óbvio ao esperto. Se uma
  solução exigir um truque, comente o porquê em uma linha.
- Ao terminar uma tarefa: rode `ruff`, `mypy`, `pytest`, mostre o resultado e o diff resumido.
- Se algo no RFC estiver ambíguo ou errado, diga — não invente e não finja que está resolvido.
- **Na Azure, leitura é livre; o resto, só com ok.** Comando que cria, altera ou apaga recurso:
  mostre antes e espere, comando a comando. Nunca leia o `.env` nem imprima segredo. Os valores
  do cofre quem coloca é o Walter. Toda migração é aditiva: a volta de versão não a desfaz.

## 8. Definition of Done (por tarefa)

- [ ] Testes novos passam e a suíte inteira continua verde
- [ ] `ruff check` e `mypy` limpos
- [ ] Nenhuma invariante da Seção 5 violada
- [ ] Se mudou comportamento do motor de risco: `avaliar_corpus` rodado, métricas anotadas em
      `docs/diario.md` (antes → depois)
- [ ] Se foi uma decisão de arquitetura: ADR criado em `docs/adr/`
- [ ] Uma linha em `docs/diario.md` com o que foi feito e o que ficou pendente
- [ ] Commit feito

## 9. Contexto acadêmico

Isto é um TCC. A banca vai perguntar **por quê**, não só **o quê**. Portanto:

- Toda escolha não óbvia vira um ADR de 15 linhas (contexto, opções, decisão, consequência).
- O `docs/diario.md` é matéria-prima do capítulo de metodologia — mantenha-o honesto, incluindo
  o que deu errado.
- Números de precisão só valem se vierem do script de avaliação sobre o corpus. Nunca afirme
  precisão sem medição.

