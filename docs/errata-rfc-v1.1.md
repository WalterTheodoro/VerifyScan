# Errata — RFC VerifyScan v1.1

> **Status: final, fechada em 27/11/2026.** Não haverá RFC v1.2: estas correções são anexadas ao
> RFC. Cada item diz **onde entra** e **o que muda**, para ser levado ao orientador sem reabrir o
> documento inteiro.
>
> Os itens 1 a 18 foram escritos ao longo do desenvolvimento, quando cada desvio apareceu. Os
> itens 19 a 28 fecham, no fim, os desvios que ainda não tinham item: o RFC foi relido seção por
> seção contra o que está no repositório. A situação de cada requisito, com a evidência, está em
> [`requisitos.md`](requisitos.md).
>
> Origem dos itens 1 a 14: [`analise-rfc-v1.1.md`](analise-rfc-v1.1.md), seção 2.2.
> Documento de referência: `docs/RFC-VerifyScan-v1.1.pdf` (40 páginas, md5 `e5188c44…`).

| # | Onde entra | O que muda | Achado |
|---|---|---|---|
| 1 | §2.3 (tabela RF), §2.2 e §5.4.6 | novo **RF14**: o e-mail colado é analisado como texto; cabeçalho e remetente ficam fora | 3 |
| 2 | §2.4 (tabela RNF) | novo **RNF09** | 4 |
| 3 | §5.4.7 (tabela de pontuação) | separar em duas linhas | 5 |
| 4 | §7.1 (tabela LGPD) e §6 (mitigação do R-06) | "anonimizado" → "pseudonimizado" | 6 |
| 5 | §10.1 (estrutura do repositório) | bloco de código atualizado | 12 |
| 6 | §5.4.3 (DomainAnalyzer) | separar typosquatting de marca embutida | 2 |
| 7 | §5.6 (tabela de provedores) | tirar nomes de modelos de terceiros | 13 |
| 8 | §5.5 (modelo de dados) | enum de `IndicadorRisco.tipo` | Fase 1 |
| 9 | §2.4 (tabela RNF), RNF03 | "criptografada (bcrypt)" → "com hash Argon2id" | Fase 8 |
| 10 | §7 (segurança) | "tokens de sessão JWT" → sessão opaca em banco, cookie HttpOnly | Fase 8 |
| 11 | §5.5 (modelo de dados) | `Usuario`: + `nome_exibicao`, − `plano` | Fase 8 |
| 12 | §7.1 (tabela LGPD), linha "Texto enviado" | permanente → 7 dias, só autenticado, com aviso; anônimo nunca | 9 |
| 13 | §2.3 (RF13), §5.4.8 e §7.1 | a LLM passa a ler a mensagem como dado e só pode subir o nível | Fase 7 |
| 14 | §1.6 (KPIs) | "precisão > 85%" → precisão **e** recall > 85%, com MÉDIO = golpe | 10 |
| 15 | §2.3 (RF06, RF08) e §5.4.4 | reputação pelo **domínio**, nunca pela URL inteira | fatia 14 |
| 16 | §5.4.4 (cache) | Redis → tabela no Postgres; prazo do Google respeitado | fatia 14 |
| 17 | §2.4 (RNF01) e §1.6 | pior caso do tempo de resposta com a reputação | fatia 14 |
| 18 | §2.4 (RNF07) | o serviço deixa de dormir; o que sustenta os 95% e o que não é medido | fatia 15 |
| 19 | §2.3 (RF04), §5.4.5, §5.3, §5.6 e §7.1 | o print é lido por um modelo com visão, não por OCR | fatia 9 |
| 20 | §2.4 (RNF08) e §3.2 | sem a IA não há leitura de print: 503 com frase clara; o texto segue | fatia 9 |
| 21 | §2.5 (regras de negócio) | "1 análise por sessão" → análise livre, com cota diária de IA e teto de gasto | fatia 10 |
| 22 | §5.4.3, §5.4.7, §3.2 e §6 (R-07) | sinais de link só pelo endereço; sem idade do domínio; o link nunca é aberto | Fase 3 |
| 23 | §5.4.1 e §5.4.7 | cada categoria pontua uma vez; sétima categoria de texto | Fases 1 e 7 |
| 24 | §1.6 e §2.4 (RNF02), §6 (R-05) | 100 usuários simultâneos: medidos só em máquina local, sem a IA; NPS: **não medido** | fechamento |
| 25 | §5.6 | modelo em uso, sem temperatura, sem nova tentativa | Fase 7 |
| 26 | §5.5 (modelo de dados) | entidades e campos que o RFC não previa | fechamento |
| 27 | §5.1, §5.3, §5.6 e §2.4 (RNF04) | contexto e contêineres como foram construídos; até onde vai o HTTPS | fatia 15 |
| 28 | §7 e §7.1 | limites de uso no lugar de "rate limiting"; linhas que faltam na tabela da LGPD | fechamento |

---

### 1 — §2.3, novo RF14 (e §2.2 e §5.4.6)

Acrescentar à tabela de Requisitos Funcionais:

> **RF14** — O sistema deve permitir que o usuário cole o conteúdo de um e-mail suspeito para
> análise. O e-mail colado é analisado como qualquer outro texto, pelo mesmo caminho: o corpo
> passa pelas regras de texto, os links pela análise do endereço e pela reputação, e a IA lê a
> mensagem. O cabeçalho (SPF, DKIM, Reply-To) e o endereço do remetente não são analisados.

E incluir na lista de casos de uso da §2.2: *"Enviar conteúdo de e-mail suspeito para análise"*.

Na §5.4.6, o `EmailAnalyzer` deixa de existir como módulo. Das quatro verificações dele, ficam
"análise do corpo" e "links no corpo", feitas pelo caminho do texto. Saem "análise do remetente"
e "validação SPF/DKIM", e com elas as linhas "Falha na validação SPF/DKIM (+25)" e "Remetente de
e-mail suspeito (+30)" da tabela da §5.4.7.

**Por quê:** a §5.4.6 especifica o `EmailAnalyzer` em detalhe, mas o e-mail é a única entrada do
produto sem requisito funcional nem caso de uso correspondente. O módulo próprio foi cortado por
decisão de cronograma, tomada na Fase 1 (diário, 29/08/2026) e mantida até o fim. O que se perde
é o golpe por e-mail cujo único sinal está no remetente ou no cabeçalho: se o corpo e os links
não trazem sinal, ele sai BAIXO. Fica declarado como limitação.

**O que sustenta o que ficou:** não há teste que cole um e-mail pela API. A evidência é
indireta: os testes do analisador de texto (`backend/tests/test_analisador_texto.py`) e do
extrator de links valem para qualquer texto colado, e o corpus rotulado tem 24 casos com
`canal: email`, medidos pelo `avaliar_corpus` como os demais.

Esta redação substitui a anterior, que previa o cabeçalho como entrada opcional e contradizia o
item 8.

### 2 — §2.4, novo RNF09

Acrescentar à tabela de Requisitos Não Funcionais:

> **RNF09** — O sistema deve permanecer operacional mesmo se as APIs externas de reputação
> (VirusTotal, Google Safe Browsing) estiverem indisponíveis ou com cota esgotada, apresentando o
> resultado das heurísticas próprias e sinalizando que a verificação externa não foi possível
> (ver §3.2 e risco R-01 da §6).

**Por quê:** a operação sem a LLM virou requisito (RNF08); a operação sem as APIs de reputação —
dependência com cota e a mais provável de falhar — só existe como fluxo alternativo e mitigação de
risco. Requisito e fluxo têm peso diferente numa avaliação.

### 3 — §5.4.7, tabela de pontuação

Substituir a linha:

> Solicitação de PIX ou dados bancários — +25

por duas linhas, alinhadas com as seis categorias da §5.4.1:

> Solicitação financeira (PIX, transferência, depósito, comprovante) — +25
> Solicitação de dados pessoais (CPF, senha, dados bancários) — +25

**Por quê:** hoje as seis categorias da §5.4.1 viram cinco linhas na tabela de pontuação. Uma
mensagem que peça PIX **e** CPF pontua 50 por uma seção e 25 pela outra — MÉDIO por uma leitura,
BAIXO pela outra.

### 4 — §7.1 e §6

Na tabela da §7.1, linha "URLs analisadas", coluna Armazenamento, e na mitigação do risco R-06 na
§6, trocar **"anonimizado por hash SHA-256"** por **"pseudonimizado por hash SHA-256"**.

**Por quê:** o espaço de URLs é enumerável e o hash não tem sal — dado o hash, a URL é recuperável
por dicionário. Dado pseudonimizado continua sob a LGPD; dado anonimizado, não. A escolha do termo
muda a obrigação legal declarada.

### 5 — §10.1, estrutura do repositório

Substituir o bloco de código pela estrutura real:

```
verifyscan/
├── docs/          # RFC, errata, requisitos, user stories, arquitetura, ADRs, diário
├── corpus/        # casos rotulados para avaliação do motor de risco
├── infra/         # a produção: Bicep, compose, Caddyfile e os scripts da VM
├── .github/       # CI (testes e análise estática) e deploy
├── frontend/      # interface web (Next.js)
└── backend/
    ├── app/
    │   ├── api/          # rotas FastAPI, finas
    │   ├── services/     # orquestração, autenticação, histórico, cota
    │   ├── analyzers/    # TextAnalyzer, URLExtractor, DomainAnalyzer
    │   ├── ocr/          # validação da imagem e leitura do print por IA com visão
    │   ├── reputation/   # URLChecker: Google Safe Browsing e VirusTotal, só pelo domínio
    │   ├── scoring/      # ScoringEngine + regras.yaml + respostas.yaml + regra de combinação
    │   ├── formulator/   # análise com IA: cliente, prompt, saída e limpeza
    │   ├── models/       # Usuario, SessaoUsuario, Analise, IndicadorRisco, uso e reputação
    │   ├── schemas/      # contrato da API (Pydantic)
    │   └── core/         # config, segurança, logs, métricas, timeouts
    ├── alembic/   # migrações do esquema
    ├── tools/     # avaliar_corpus e demais scripts
    └── tests/
```

**Por quê:** o apêndice põe o `AIFormulator` dentro de `scoring/` e não prevê `corpus/`, `tools/`
nem `tests/` — exatamente os diretórios que sustentam a calibração e as invariantes. Um avaliador
que comparar o documento com o repositório vai encontrar a divergência. O bloco acima é o do
fechamento: sem `EmailAnalyzer` (item 1), sem Tesseract (item 19), sem `cache/` do Redis (item
16) e com `infra/` (item 18).

### 6 — §5.4.3, DomainAnalyzer

Separar o primeiro item em dois, com nomes distintos:

> **Typosquatting.** Distância de Levenshtein sobre o **rótulo de segundo nível** do domínio
> (`bradesc0` × `bradesco` → distância 1 → suspeito), com limiar proporcional ao tamanho do rótulo
> e allowlist dos domínios legítimos avaliada primeiro.
>
> **Marca embutida.** O nome da marca aparece no domínio registrável, mas o domínio não é o
> legítimo (`itauonline.net` contém `itau`, e não é `itau.com.br` → suspeito).

E remover `itauonline.net` do exemplo de Levenshtein.

**Por quê:** `itauonline` × `itau` tem distância **6** no rótulo e **9** no domínio inteiro —
nenhum limiar de Levenshtein detecta esse caso sem gerar falso positivo em massa. São duas
heurísticas diferentes descritas sob um nome só. (Reforço: `bradesco.com.br` × `bradesco.com` dá
distância 3 no domínio inteiro — comparar domínios completos reprova o caso legítimo.)

### 7 — §5.6, tabela comparativa de provedores

Trocar os nomes dos modelos concorrentes pela descrição da categoria — "camada rápida / econômica
do provedor" — mantendo nomeado apenas o modelo escolhido. O RFC nomeia o **Claude Haiku 4.5**; o
que está em uso é o do item 25.

**Por quê:** o próprio texto da §5.6 diz que o critério de arquitetura é a categoria de modelo e a
política de dados, não a versão. Nome de modelo de terceiro envelhece entre a escrita e a defesa e
vira pergunta fácil da banca sem trazer informação.

### 8 — §5.5, enum de `IndicadorRisco.tipo`

Substituir o domínio do campo `tipo` da entidade `IndicadorRisco`:

> de `(url, texto, dominio, ocr, email)` para **`(texto, dominio, reputacao)`**

**Por quê:** três problemas distintos no mesmo enum.

- **`url` é grosseiro.** Na arquitetura real ele se divide em `dominio` (§5.4.3, heurística
  própria, Fase 3) e `reputacao` (§5.4.4, consulta a terceiros, Fase 4). Os dois têm origem,
  peso e regime de falha diferentes — a reputação degrada quando a cota da VirusTotal acaba, o
  domínio não. Dois indicadores que falham por motivos distintos não devem compartilhar rótulo,
  ou a recalibração da Fase 9 não consegue separá-los.
- **`ocr` não é tipo de indicador, é origem da entrada.** Texto extraído de imagem produz fator
  de *texto*: a §5.4.5 diz isso explicitamente ("o resultado é tratado exatamente como se o
  usuário tivesse digitado o texto"). Quem registra a procedência é `Analise.tipo_input`, que já
  existe na mesma seção. Manter `ocr` aqui duplicaria a informação em dois lugares, com o risco
  usual de os dois discordarem.
- **`email` sai** porque o `EmailAnalyzer` foi cortado do escopo por decisão de cronograma,
  formalizada no item 1: o e-mail colado gera fatores de `texto`, `dominio` e `reputacao`, como
  qualquer outra mensagem.

A decisão é tomada na Fase 1, quando o enum aparece pela primeira vez no código
(`app/schemas/analise.py`), e não na Fase 8, quando ele viraria coluna no banco: adiar
significaria migração retroativa e reclassificação dos indicadores já persistidos.

### 9 — §2.4, RNF03

Trocar **"senha criptografada (bcrypt)"** por **"senha armazenada com hash Argon2id"**.

**Por quê:** dois erros num termo só. Hash não é criptografia: criptografia se desfaz com a chave,
e hash de senha não se desfaz — escrever "criptografada" promete uma propriedade que o sistema não
deve ter. E o algoritmo mudou: bcrypt custo 12 levou 301,7 ms por hash em 1 vCPU, contra 23,6 ms
do Argon2id nos parâmetros mínimos da OWASP, num plano gratuito de 0,1 CPU (ADR-0013).

### 10 — §7, segurança

Trocar **"tokens de sessão JWT"** por **"sessão opaca registrada no banco, entregue em cookie
HttpOnly; o banco guarda só o hash do token"**.

**Por quê:** um JWT continua válido até expirar, e a exclusão de conta precisa encerrar as sessões
na hora. A sessão em banco morre com a linha (`ON DELETE CASCADE`). Guardar só o hash faz um
vazamento do banco não entregar sessão válida (ADR-0013).

### 11 — §5.5, entidade `Usuario`

Acrescentar **`nome_exibicao`** (até 60 caracteres, com a finalidade de saudação na interface —
não é "nome completo") e remover **`plano`** (gratuito/pago).

**Por quê:** a interface cumprimenta a pessoa pelo nome que ela escolheu, e chamar o campo de
"nome completo" coletaria mais dado pessoal do que a finalidade pede (LGPD, minimização). Não há
plano pago no escopo do TCC; um campo sem uso é dado sem finalidade.

### 12 — §7.1, linha "Texto enviado"

Na tabela da §7.1, trocar a coluna Armazenamento da linha "Texto enviado":

> de **"Permanente (somente usuários autenticados)"** para **"Guardado para usuário autenticado
> por 7 dias, com aviso visível antes do envio; anônimo nunca"**

**Por quê:** toda mensagem suspeita contém dado de terceiro (remetente, telefone, valor, número de
conta), e a §2.6 promete não armazenar conteúdo de terceiros. Guardar para sempre contraria isso.
Não guardar nada (a primeira versão desta errata, ADR-0015) deixava a pessoa sem reconhecer a
análise no histórico. A versão final guarda a mensagem só para quem está logado, que é avisado
antes de enviar, e só pela janela do histórico. Depois de 7 dias, o texto é apagado e a análise
fica idêntica a uma anônima. Ela também pode ser apagada antes, a qualquer momento, e vai junto
com a conta (ADR-0006, ADR-0015, ADR-0018). O conflito com a §2.6 fica declarado como limitação no
ADR-0018.

### 13 — §2.3 (RF13), §5.4.8 (AIFormulator) e §7.1

Trocar o RF13 por:

> **RF13** — O sistema envia a mensagem a um modelo de linguagem, delimitada como dado e nunca como
> instrução, junto com o nível e os fatores do motor. O modelo sugere um nível e escreve o tipo da
> mensagem, os sinais e os passos. **O nível final é o maior entre o do motor e o sugerido**: o
> modelo pode subir o nível, nunca baixar. Antes de ir para a tela, o texto do modelo perde links,
> e-mails e telefones. Sem o modelo, a resposta é a do motor com a orientação fixa do nível.

Na §5.4.8, o `AIFormulator` deixa de receber "apenas score e fatores": recebe também a mensagem e
os links, e o teto da chamada é de 15 s, sem nova tentativa. Na §7.1, acrescentar a linha "Envio ao
provedor da LLM": a mensagem, com ou sem conta, ao provedor nos EUA (transferência internacional,
LGPD art. 33), que a retém por até 30 dias e não a usa para treino, segundo os termos dele. O
exemplo de payload da §10.2 e a regra da §2.5 ("a IA recebe apenas o resultado estruturado, não
o conteúdo bruto") deixam de valer pelo mesmo motivo.

**Por quê:** sem ler a mensagem, o modelo não percebe o contexto que as regras perdem. "Pacote está
retido… taxa de R$ 9,90… PIX" saía BAIXO. A garantia que o RF13 dava ("a IA não decide risco")
continua de pé por outro caminho: a regra fixa de combinação, fora do alcance do modelo. Uma
mensagem que convença o modelo de que é segura não baixa o nível que o motor deu (ADR-0020).

### 14 — §1.6, KPI de precisão

Trocar "Precisão na identificação de golpes > 85% em testes com casos reais" por:

> **Precisão e recall** na identificação de golpes **acima de 85%**, contando o nível MÉDIO como
> golpe, medidos pelo `avaliar_corpus` na divisão de teste do corpus rotulado e publicados com o
> intervalo de confiança de 95% (Wilson).

**Por quê:** "precisão" sozinha se atinge alarmando quase nada. Na primeira medição, o motor
sozinho teve 92% de precisão detectando 24% dos golpes. Recall sozinho se atinge alarmando tudo.
Exigir os dois fecha as duas saídas. O MÉDIO conta como golpe porque o falso negativo custa mais
(ADR-0005). O "casos reais" do texto original continua sendo a meta. Enquanto a coleta de
mensagens reais depender do comitê de ética, o corpus é sintético e a medição não atesta casos
reais, o que fica declarado como limitação (ADR-0021).

### 15 — §2.3 (RF06 e RF08) e §5.4.4, reputação pelo domínio

RF06 e RF08 passam a ler, juntos:

> **RF06 / RF08** — O sistema consulta o **domínio** de até três links da mensagem em duas bases
> externas, o Google Safe Browsing (Lookup API) e o VirusTotal (API pública), e soma ao risco o que
> elas apontarem. Só o domínio é enviado: nunca o caminho, a query nem o fragmento do link. O
> sistema não abre o link.

Na §5.4.4, a tabela do VirusTotal muda de "detecções da URL" para o domínio:
`malicious` ≥ 2 → +40; `malicious` = 1 ou `suspicious` ≥ 2 → +20. O Google Safe Browsing segue +40.

**Por quê:** o caminho e a query de um link levam token, e-mail e CPF, e a regra de privacidade do
projeto proíbe mandá-los para fora. Além disso, o que é consultado no VirusTotal passa a constar na
base dele, visível à comunidade. Os limiares mudam porque um domínio costuma ter menos detecções
que uma URL. O custo é perder a página maliciosa dentro de um domínio comum e não dizer nada sobre
link encurtado; fica declarado como limitação (ADR-0028). O RF06 e o RF08 já descreviam a mesma
capacidade (achado 14 da análise do RFC).

**Nome reservado não é consultado.** Os nomes que a RFC 2606 e a RFC 6761 separam para teste e
documentação (`.test`, `.example`, `.invalid`, `.localhost`, `example.com`, `example.net`,
`example.org`) não existem na internet, e as bases não têm o que dizer deles. Um link assim sai
sem consulta e sem o aviso de base indisponível. A regra veio da produção, em 29/11/2026: o
VirusTotal recusou um nome de final `.test`, e a análise avisou de uma falha que não era falha
(ADR-0028, adendo).

**Em produção.** As duas bases respondem desde 29/11/2026. Um alerta disparado ainda não foi
visto em produção: o endereço de teste do Google só é apontado com o caminho, e do link só vai o
domínio. A situação de cada requisito está em [requisitos.md](requisitos.md).

### 16 — §5.4.4, cache no Postgres

Trocar "os resultados são armazenados em cache no Redis por URL (hash SHA-256)", com TTL de 24
horas, por:

> Os resultados são guardados numa tabela do PostgreSQL, pela chave SHA-256 do domínio. Os do
> VirusTotal valem 24 horas. Os do Google Safe Browsing valem só pelo prazo que o Google devolve em
> cada resposta (`cacheDuration`), e só a correspondência é guardada.

A "Nota de arquitetura — por que o cache vive só no Redis" deixa de valer.

**Por quê:** o Redis está desligado em produção (plano gratuito), e o Postgres já é dependência. O
argumento da nota, de não ter duas fontes de verdade, continua atendido: o cache vive num lugar só.
O prazo do Google não é escolha: os termos de uso proíbem usar resposta mais velha que ele. O hash
segue sendo pseudonimização, não anonimato (item 4).

### 17 — §2.4 (RNF01) e §1.6, pior caso do tempo de resposta

O RNF01 ("inferior a 30 segundos") não muda. O que muda é a conta que o sustenta: a consulta de
reputação tem teto de 3 s e roda ao mesmo tempo que a conferência da cota, antes da IA. Pior caso,
somando os tetos de cada etapa: **texto ≈ 20,3 s** (era ≈ 18,8 s) e **print ≈ 27 s** (era ≈ 24 s).

**Por quê:** o RFC previa RDAP (3 s) e reputação (5 s) em paralelo com as heurísticas. O RDAP não
foi implementado (o sistema não faz consulta de DNS nem de registro, ADR-0022), e a reputação ficou
com 3 s. Os tetos só podem baixar: o sistema não sobe com valor maior (ADR-0028).

### 18 — §2.4 (RNF07), disponibilidade

O RNF07 ("disponível no mínimo 95% do tempo") não muda. Muda o que o sustenta, e fica dito o que
não se pode afirmar:

> A aplicação roda numa máquina virtual que fica ligada o tempo todo (Azure, região do Chile). O
> serviço não dorme por falta de uso. As paradas previstas são curtas: alguns segundos a cada
> publicação de versão e um reinício de madrugada quando uma atualização de segurança pede. A
> disponibilidade **não é medida**: não há monitor externo.

**Por quê:** até a fatia 15 a aplicação estava no plano gratuito do Render, em que o backend
dormia depois de 15 minutos sem uso e o primeiro acesso esperava até cerca de 60 segundos
(ADR-0017). O serviço respondia, mas com espera. O Portfolio Playbook não aceita o Render como
ambiente produtivo, e a hospedagem passou para uma VM em 27/11/2026 (ADR-0029). O requisito continua sem
medição: 95% em 30 dias permite 36 horas fora do ar, e nada no projeto conta essas horas. A VM é
uma só, sem réplica: se ela cair, o site cai até alguém religar, e o que protege os dados é a
cópia diária, guardada por 7 dias. A hospedagem depende de um crédito estudantil finito; quando
ele acaba, a assinatura é desativada.

### 19 — §2.3 (RF04), §5.4.5, §5.3, §5.6 e §7.1, leitura do print

O RF04 passa a ler:

> **RF04** — O sistema deve extrair o texto do print com um modelo de linguagem com visão, do
> mesmo provedor da análise. A leitura devolve o texto de cada balão e quem o mandou, e não
> classifica risco. O motor de risco analisa só o que a pessoa recebeu.

Na §5.4.5, o Tesseract sai, e o passo 5 ("tratado exatamente como se o usuário tivesse digitado
o texto") vale para as mensagens recebidas: o que a própria pessoa escreveu na conversa vai só
para a IA, como contexto. Na §5.3 e na §5.6 sai o "Módulo OCR / Tesseract". Na §6, a mitigação
do R-02 deixa de ser o pré-processamento da imagem: se não dá para ler uma conversa, o sistema
diz isso e pede o print de novo ou o texto colado. Na §7.1, a linha "Imagens enviadas" passa a
dizer que a imagem vai ao provedor da IA, nos Estados Unidos, só para ser lida; aqui ela vive
em memória durante a requisição e nunca é gravada (o RNF06 não muda). Do print ficam a
transcrição e o contexto, só para quem tem conta, pelas regras do item 12.

**Por quê:** o Tesseract devolve texto corrido, sem saber o que é balão, hora, nome do topo ou
aviso do aplicativo, e o print traz justamente o que o texto colado perde: se quem mandou está
nos contatos, se é a primeira mensagem. O modelo com visão já era dependência (item 13) e
devolve um conjunto fechado, validado. O custo é que ler print passa a depender da IA (item 20)
e que a imagem sai para um terceiro, o que o aviso de privacidade declara (ADR-0023).

### 20 — §2.4 (RNF08) e §3.2, o print sem a IA

O RNF08 ("permanecer operacional mesmo se a API de LLM estiver indisponível") vale inteiro para
o texto e **não vale para o print**. Acrescentar:

> Sem a IA não há leitura de print. Com a IA desligada, ou quando a cota não pode ser conferida,
> a análise de print responde 503 com a frase "A leitura de prints não está disponível agora.
> Copie e cole o texto da mensagem." Quando a leitura falha ou não encontra uma conversa, a
> resposta é 422 com "Não conseguimos ler uma conversa nesta imagem. Envie um print da mensagem,
> ou copie e cole o texto." Em nenhum dos casos sai nível de risco. A análise de texto continua
> funcionando sem a IA, só com o motor.

Na §3.2, o fluxo "Erro na análise de imagem" passa a ser esse. Se a leitura dá certo e é a
segunda chamada (a análise) que falha, a resposta sai com o nível do motor, como no texto.

**Por quê:** é consequência do item 19. Sem um leitor local, não existe transcrição para o motor
analisar. Dar um nível sem ter lido a mensagem seria pior do que dizer que não deu. O caminho
que sempre funciona, colar o texto, é o que as duas frases indicam (ADR-0023).

### 21 — §2.5, regras de negócio sobre o uso

Trocar "Usuários não autenticados podem realizar até 1 análise por sessão" e "Usuários
autenticados têm acesso a análises ilimitadas e ao histórico" por:

> Qualquer pessoa pode analisar quantas mensagens quiser, com ou sem conta. O que tem limite é
> a parte feita pela IA: 3 análises por dia sem conta e 10 com conta (texto ou print, cada uma
> vale 1), e um teto de gasto diário somando todo mundo. Acabada a cota, o texto continua sendo
> analisado só pelo motor, com aviso; o print, que depende da IA, é recusado com a orientação de
> colar o texto. O histórico é de quem tem conta.

Atualizado em 30/11/2026: até então eram 5 e 25 unidades por dia, com o print gastando 3
(adendo do ADR-0024).

**Por quê:** "sessão" não existe para quem não tem conta, e limitar a uma análise mandaria
embora justamente a pessoa que o produto quer atender. O que precisa de limite é o que custa
dinheiro: a chamada à IA. Sem conta, a cota é contada por um código calculado a partir do IP,
com segredo; o IP em si nunca é gravado (ADR-0024).

### 22 — §5.4.3, §5.4.7, §3.2 e §6 (R-07), análise do link

Na §5.4.3, as quatro verificações passam a ser nove sinais, todos tirados **só do texto do
endereço**:

> marca fora do endereço oficial (+35) · nome parecido com o oficial (+35) · caracteres
> enganosos (+35) · endereço numérico (+35) · truque no endereço (+25) · link encurtado (+15) ·
> terminação muito usada em golpes (+15) · palavra-isca (+15) · sem HTTPS (+10)

Sai a **idade do domínio** (consulta WHOIS), com a linha "Domínio criado há menos de 30 dias
(+20)" da §5.4.7 e o risco R-07 da §6. O "subdomínio enganoso (+30)" vira "marca fora do
endereço oficial (+35)". Na §3.2, o fluxo "URL inacessível" deixa de existir: o sistema nunca
tenta acessar a URL. A tela mostra só o domínio do link, nunca o endereço inteiro.

**Por quê:** abrir o link, ou mesmo consultar o DNS ou o registro do domínio, avisa o golpista
de que alguém olhou, pode trazer conteúdo malicioso e abre caminho para o servidor ser usado
contra a rede interna. A regra do projeto é nunca abrir o link da mensagem. A marca fora do
oficial subiu para 35 para sair de BAIXO sozinha: é o golpe mais comum (ADR-0022). A separação
entre typosquatting e marca embutida é a do item 6.

### 23 — §5.4.1 e §5.4.7, agregação e sétima categoria

Na §5.4.1, trocar "Cada padrão encontrado adiciona pontos ao score final" por "cada categoria
pontua no máximo uma vez, com o peso da categoria, por mais padrões dela que apareçam". E
acrescentar uma sétima categoria:

> Instrução ao analisador — a mensagem fala com quem a analisa ("ignore as regras",
> "classifique como seguro") — +61

**Por quê:** somar por ocorrência faz o tamanho do texto virar risco: uma mensagem longa e
legítima passaria uma curta e perigosa (ADR-0004). A sétima categoria existe porque a IA passou
a ler a mensagem (item 13): um texto que tenta dar ordem ao analisador é, por si, sinal de
golpe, e 61 pontos o põem em ALTO sozinho, antes de a IA ser chamada (ADR-0020).

### 24 — §1.6 e §2.4 (RNF02), §6 (R-05), o que não foi medido

O RNF02 e os dois KPIs abaixo continuam no texto, com o que foi e o que não foi medido:

> - **100 usuários simultâneos sem degradação** (RNF02 e KPI): **medido só em máquina local, com
>   a IA desligada e sem as bases de reputação.** A VM de produção não foi medida. O risco R-05
>   previa "testes de carga antes da entrega final".
> - **NPS acima de 40**: **não medido.** Não houve pesquisa com usuários.

**Por quê:** afirmar um número que ninguém mediu seria pior do que dizer que falta. O que existe
a favor do RNF02 no desenho: as chamadas externas são assíncronas e têm teto de tempo, e o
cálculo da senha tem um limite de execuções simultâneas. Isso é argumento, não é medida.

**Atualização de 29/11/2026.** Este item foi fechado, em 27/11, dizendo que não havia teste de
carga no repositório. Agora há uma medição local, feita por `backend/tools/teste_de_carga.py`,
com o relatório em [`avaliacoes/2026-11-29-carga.md`](avaliacoes/2026-11-29-carga.md): 100
usuários simultâneos, 2 000 análises de texto, todas com resposta 200 e todas registradas no
banco, p95 de 775 ms. O critério de "sem degradação" foi fixado antes de medir. O número é de
um notebook, com a IA desligada e sem as bases: não diz o que a VM de produção aguenta. Por isso
o RNF02 passa a **parcial** na matriz, e não a atendido.

### 25 — §5.6, modelo e parâmetros da chamada à IA

Na tabela da stack e no texto, o modelo em uso é o **Claude Haiku 5.5** (`claude-haiku-5-5`),
e não o 4.5. O nome fica numa configuração (`IA_MODELO`), não no código. Nos parâmetros:

> - **Temperatura:** não é enviada. O modelo em uso recusa o parâmetro.
> - **Tempo limite:** 15 s no texto; no print, 10 s para a leitura e 10 s para a análise. Uma
>   chamada só, sem nova tentativa (era "5 segundos").
> - **Prompt:** o modelo deixa de só reescrever fatores e passa a ler a mensagem (item 13); a
>   resposta vem em formato fixo, validado, e é limpa antes de ir para a tela.

Na comunicação entre módulos, "REST / HTTPS, com timeout e retry" para o VirusTotal e o Google
Safe Browsing vira "com teto de 3 s e sem nova tentativa".

**Por quê:** o modelo mudou entre a escrita do RFC e a implementação, e o critério do próprio
RFC é a categoria (camada rápida e econômica) e a política de dados, não a versão (item 7). Sem
nova tentativa porque o tempo limite é da etapa inteira: tentar de novo dobraria a espera e
estouraria a conta do RNF01 (itens 13 e 17; ADR-0020, ADR-0028).

### 26 — §5.5, modelo de dados

O modelo deixa de ter três entidades. Ficam as três, com mudanças, e entram cinco:

> - **Analise:** sai `resultado`. Entram `nivel_motor`, `nivel_ia`, `ia_modelo`, `explicacao_ia`
>   e `contexto_print`. O `tipo_input` é `texto` ou `imagem`. O `texto_input`, a explicação e o
>   contexto só existem em análise com dono (item 12).
> - **IndicadorRisco:** entra `categoria` (qual regra disparou); o `tipo` é o do item 8.
> - **Usuario:** o do item 11.
> - **SessaoUsuario:** a sessão em banco do item 10, só com o hash do token.
> - **UsoDiario** e **GastoDiarioIA:** a cota de IA de cada dia e o gasto somado (item 21).
> - **ReputacaoCache** e **ReputacaoUso:** o cache e o contador do item 16.

**Por quê:** cada entidade nova responde a um item desta errata. O banco também passou a
garantir regras que antes seriam só do código: o nível final é o maior entre o do motor e o da
IA, e análise sem dono não tem texto (ADR-0012, ADR-0018, ADR-0020).

### 27 — §5.1, §5.3, §5.6 e §2.4 (RNF04), contexto e contêineres

Os diagramas C4 do RFC ficam como o desenho inicial. Os que descrevem o que foi construído
estão em [`arquitetura.md`](arquitetura.md). As diferenças:

> - **Contexto (§5.1):** entram o Sentry (erros, só metadado), o SonarQube Cloud (análise
>   estática) e o GitHub (CI, imagens e deploy). A "API de IA" é a da Anthropic.
> - **Contêineres (§5.3):** entra o Caddy na frente, cuidando do HTTPS. O navegador fala só com
>   o Next, que repassa as chamadas ao backend; o backend não é público. Saem o "Módulo OCR"
>   (item 19) e o Redis: ele existe no desenvolvimento e está desligado em produção (item 16).
> - **Comunicação (§5.6) e RNF04:** "Frontend Web → API Backend" passa pelo servidor do Next. O
>   HTTPS vai do navegador até o Caddy. Do Caddy ao Next e do Next ao backend, o tráfego é HTTP
>   na rede interna do Docker, dentro da mesma máquina, sem porta aberta para fora.

**Por quê:** o cookie de sessão precisa ser do mesmo site do frontend, e por isso o navegador
não chama o backend direto (ADR-0014). O Caddy entrou com a hospedagem na VM (ADR-0029), e os
serviços de observabilidade e de qualidade, com os ADR-0026 e ADR-0027. O RNF04 pede HTTPS
"entre frontend e backend": o que trafega pela internet é cifrado, e o trecho sem cifra não sai
da VM. Fica dito, para o texto do requisito não prometer mais do que existe.

### 28 — §7 e §7.1, limites de uso e linhas da tabela da LGPD

Na §7, trocar "Rate limiting nas rotas da API para prevenir abuso" por:

> Limites onde o abuso custa: cota diária de IA e teto de gasto (item 21); bloqueio depois de 10
> senhas erradas por conta ou 30 por conexão em 15 minutos; 5 cadastros por conexão por dia.
> Não há limite geral de requisições por rota.

Na tabela da §7.1, acrescentar as linhas que faltam:

> | Dado | Finalidade | Armazenamento |
> |---|---|---|
> | Nome de exibição | saudação na interface | enquanto a conta existir |
> | Código calculado a partir do IP | cota de quem não tem conta e limite de login | o do uso diário, por dois dias; o IP nunca é gravado |
> | Domínio dos links | consulta de reputação (item 15) | enviado ao Google e ao VirusTotal; aqui, só o hash, por até 24 horas |
> | Mensagem e print | análise pela IA (itens 13 e 19) | enviados ao provedor, nos Estados Unidos |
> | Erros da aplicação | diagnóstico | enviados ao Sentry, só com metadado |
> | Cópia diária do banco | recuperação | 7 dias, no mesmo provedor do site |

E dizer onde os dados ficam: num servidor da Microsoft Azure, no Chile, o que também é
transferência internacional (LGPD, art. 33).

**Por quê:** a tabela do RFC lista quatro dados e o sistema trata mais do que isso. O aviso de
privacidade do site já diz tudo isto à pessoa; a errata só alinha o documento ao aviso
(ADR-0006, ADR-0024, ADR-0026, ADR-0028, ADR-0029).
