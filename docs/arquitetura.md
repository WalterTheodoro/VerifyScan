# Arquitetura

Como o VerifyScan está construído e implantado, em três diagramas no modelo C4: o contexto, os
contêineres e a implantação na Azure. Eles mostram o que existe hoje. Os diagramas do
[RFC](RFC-VerifyScan-v1.1.pdf) (§5.1 e §5.3) são o desenho inicial, e a última seção desta
página diz o que mudou.

Os porquês de cada escolha estão nos [ADRs](adr/); a operação, em [`deploy.md`](deploy.md).

**Notação.** Os diagramas são escritos em Mermaid, que o GitHub desenha na própria página, e
seguem as convenções do C4: cada caixa diz o nome, o tipo entre colchetes e o que faz; cada seta
diz o que passa por ela e, entre colchetes, como. Azul-escuro arredondado é pessoa; azul é o
que faz parte do VerifyScan; cinza é sistema de fora; verde, no último diagrama, é serviço da
Azure. Eles usam o tipo de diagrama `flowchart`, e não a sintaxe C4 própria do Mermaid: ela é
experimental e, nos três casos, desenhou rótulos por cima das caixas e setas atravessando
caixas.

## Nível 1 — Contexto

Quem usa o sistema e com que outros sistemas ele fala.

```mermaid
flowchart TB
    pessoa(["<b>Pessoa</b><br/>[Pessoa]<br/>Recebeu uma mensagem suspeita<br/>e quer saber se é golpe"]):::pessoa
    mantenedor(["<b>Quem mantém</b><br/>[Pessoa]<br/>Escreve o código e<br/>acompanha o sistema"]):::pessoa

    vs["<b>VerifyScan</b><br/>[Sistema]<br/>Recebe texto, link ou print e devolve<br/>o nível de risco, os motivos e o que fazer"]:::sistema

    anthropic["<b>Anthropic (Claude)</b><br/>[Sistema externo]<br/>Lê o print e escreve a explicação"]:::externo
    gsb["<b>Google Safe Browsing</b><br/>[Sistema externo]<br/>Lista de sites perigosos"]:::externo
    vt["<b>VirusTotal</b><br/>[Sistema externo]<br/>Reputação de domínios"]:::externo
    sentry["<b>Sentry</b><br/>[Sistema externo]<br/>Recebe os avisos de erro"]:::externo
    github["<b>GitHub</b><br/>[Sistema externo]<br/>Código, testes, imagens e deploy"]:::externo
    sonar["<b>SonarQube Cloud</b><br/>[Sistema externo]<br/>Análise estática e cobertura"]:::externo

    pessoa -->|"Envia a mensagem e lê o resultado<br/>[HTTPS]"| vs
    mantenedor -->|"Envia o código"| github
    github -->|"Publica a versão aprovada"| vs
    github -->|"Envia código e cobertura"| sonar
    vs -->|"Mensagem e print, só como dado<br/>[HTTPS]"| anthropic
    vs -->|"Só o domínio do link<br/>[HTTPS]"| gsb
    vs -->|"Só o domínio do link<br/>[HTTPS]"| vt
    vs -->|"Erros, só com metadado<br/>[HTTPS]"| sentry

    classDef pessoa fill:#08427b,stroke:#052e56,color:#ffffff
    classDef sistema fill:#1168bd,stroke:#0b4884,color:#ffffff
    classDef externo fill:#666666,stroke:#444444,color:#ffffff
```

**Como ler.** A pessoa só fala com o VerifyScan, pelo navegador. O VerifyScan fala com quatro
serviços de fora, e em nenhum deles a análise depende da resposta: sem a Anthropic, o resultado
sai só das regras próprias; sem o Google e o VirusTotal, sai sem a consulta de reputação, com
aviso na tela; o Sentry só recebe. O que sai para cada um está escrito na seta, e é o mínimo: a
Anthropic recebe a mensagem como dado, nunca como instrução; as duas bases de reputação recebem
só o nome do site, nunca o link inteiro; o Sentry recebe o tipo do erro, sem o conteúdo de quem
usou. O GitHub está no desenho porque é ele que testa e publica cada versão; o SonarQube Cloud
só analisa o código e não toca na produção.

## Nível 2 — Contêineres

As partes que rodam, e como conversam.

```mermaid
flowchart TB
    pessoa(["<b>Pessoa</b><br/>[Pessoa]<br/>Usa o site pelo navegador"]):::pessoa

    subgraph vs["VerifyScan [Sistema]"]
        direction TB
        caddy["<b>Caddy</b><br/>[Contêiner: proxy reverso]<br/>HTTPS, certificado e HSTS.<br/>Único com porta aberta"]:::conteiner
        next["<b>Frontend</b><br/>[Contêiner: Next.js, TypeScript]<br/>Telas. Repassa /api ao backend,<br/>com o IP de quem pediu"]:::conteiner
        api["<b>Backend</b><br/>[Contêiner: Python, FastAPI]<br/>Regras de risco, leitura do print, IA,<br/>reputação, contas e histórico"]:::conteiner
        pg[("<b>Banco de dados</b><br/>[Contêiner: PostgreSQL 16]<br/>Contas, sessões, análises, cota de uso<br/>e cache da reputação")]:::conteiner
    end

    anthropic["<b>Anthropic (Claude)</b><br/>[Sistema externo]<br/>Leitura do print e explicação"]:::externo
    gsb["<b>Google Safe Browsing</b><br/>[Sistema externo]<br/>Sites perigosos"]:::externo
    vt["<b>VirusTotal</b><br/>[Sistema externo]<br/>Reputação de domínios"]:::externo
    sentry["<b>Sentry</b><br/>[Sistema externo]<br/>Avisos de erro"]:::externo

    pessoa -->|"Usa o site<br/>[HTTPS]"| caddy
    caddy -->|"Repassa tudo<br/>[HTTP, rede interna]"| next
    next -->|"Repassa /api e /health<br/>[HTTP, rede interna]"| api
    api -->|"Lê e grava<br/>[SQL]"| pg
    api -->|"Mensagem e print<br/>[HTTPS, até 15 s]"| anthropic
    api -->|"Domínio do link<br/>[HTTPS, até 3 s]"| gsb
    api -->|"Domínio do link<br/>[HTTPS, até 3 s]"| vt
    api -->|"Erros do servidor<br/>[HTTPS]"| sentry
    next -->|"Erros do navegador, sem o IP<br/>[HTTPS]"| sentry

    classDef pessoa fill:#08427b,stroke:#052e56,color:#ffffff
    classDef conteiner fill:#2b6cb0,stroke:#1e4e80,color:#ffffff
    classDef externo fill:#666666,stroke:#444444,color:#ffffff
```

**Como ler.** São quatro contêineres, em fila. O **Caddy** é o único com porta aberta para a
internet: recebe o HTTPS, cuida do certificado e repassa tudo ao frontend. O **frontend**
(Next.js) entrega as telas e repassa as chamadas de `/api` ao backend. O navegador nunca fala
direto com o backend, e é isso que deixa o cookie de sessão no mesmo site das telas (ADR-0014).
O **backend** (FastAPI) é onde a análise acontece: as regras de risco rodam primeiro, sozinhas,
e só depois vêm a consulta de reputação e a IA, cada uma com um tempo limite. O **banco** guarda
contas, sessões, análises, a cota de uso e o cache da reputação; nunca a imagem, e o texto só de
quem tem conta. Do Caddy para dentro, o tráfego é HTTP numa rede que não sai da máquina.

Dentro do backend, o caminho de uma análise é: extrair os links (`URLExtractor`) → regras de
texto (`TextAnalyzer`) e de endereço (`DomainAnalyzer`) → pontuação (`ScoringEngine`) → em
paralelo, reputação (`URLChecker`) e cota → IA → o nível final é o maior entre o das regras e o
sugerido pela IA → registro. No print, a leitura da imagem vem antes de tudo.

## Implantação na Azure

Onde cada parte roda, e por onde uma versão chega à produção.

```mermaid
flowchart TB
    pessoa(["<b>Pessoa</b><br/>[Pessoa]<br/>Navegador"]):::pessoa

    subgraph gh["GitHub [repositório público]"]
        direction LR
        actions["<b>GitHub Actions</b><br/>[CI e Deploy]<br/>Testa cada push; na master, constrói<br/>as imagens e manda publicar"]:::externo
        ghcr["<b>GHCR</b><br/>[Registro de imagens]<br/>Imagens do frontend e do backend,<br/>com o SHA do commit"]:::externo
    end

    subgraph azure["Microsoft Azure [Chile Central, grupo rg-verifyscan]"]
        direction TB
        subgraph vm["vm-verifyscan [Ubuntu 24.04, Docker Compose, sem SSH]"]
            direction TB
            caddy["<b>Caddy</b><br/>[Contêiner]<br/>Portas 80 e 443"]:::conteiner
            next["<b>Frontend</b><br/>[Contêiner]<br/>Next.js"]:::conteiner
            api["<b>Backend</b><br/>[Contêiner]<br/>FastAPI"]:::conteiner
            pg[("<b>PostgreSQL 16</b><br/>[Contêiner]<br/>Dados num volume<br/>do disco da VM")]:::conteiner
            scripts["<b>Scripts da VM</b><br/>[Python]<br/>Deploy com volta automática,<br/>backup, restauração e logs"]:::conteiner
        end
        kv["<b>Key Vault</b><br/>[Cofre]<br/>Os segredos da produção"]:::azure
        blob["<b>Blob Storage</b><br/>[Container backups]<br/>Cópia diária do banco,<br/>por 7 dias"]:::azure
    end

    pessoa -->|"Usa o site<br/>[HTTPS, 443]"| caddy
    caddy -->|"Repassa<br/>[HTTP]"| next
    next -->|"Repassa /api<br/>[HTTP]"| api
    api -->|"Lê e grava<br/>[SQL]"| pg
    actions -->|"Publica as imagens"| ghcr
    actions -->|"Manda publicar o commit<br/>[run-command, sem SSH]"| scripts
    ghcr -->|"Imagens que a VM baixa"| scripts
    scripts -->|"Lê os segredos<br/>[identidade da VM]"| kv
    scripts -->|"Grava e lê o backup<br/>[identidade da VM]"| blob

    classDef pessoa fill:#08427b,stroke:#052e56,color:#ffffff
    classDef conteiner fill:#2b6cb0,stroke:#1e4e80,color:#ffffff
    classDef azure fill:#0f766e,stroke:#0a524c,color:#ffffff
    classDef externo fill:#666666,stroke:#444444,color:#ffffff
```

**Como ler.** Tudo o que atende a pessoa roda numa única máquina virtual na Azure, no Chile, com
Docker Compose. Só as portas 80 e 443 estão abertas; não há SSH. Uma versão chega assim: o
GitHub Actions testa o push e, se for na `master` e tudo passar, constrói as duas imagens,
guarda-as no registro (GHCR) e manda a VM publicar aquele commit, pelo *run-command* da Azure. Na
VM, os scripts leem os segredos do cofre com a identidade da própria máquina, baixam as imagens,
sobem os contêineres e conferem a saúde; se a versão nova não responde, voltam para a anterior.
Os mesmos scripts gravam a cópia diária do banco no armazenamento, onde ela fica por 7 dias. A
infraestrutura inteira está descrita em código, em `infra/main.bicep`. O limite deste desenho é
ter uma máquina só: se ela cai, o site cai, e o que protege os dados é a cópia diária
(ADR-0029).

## O que mudou em relação ao RFC

| No RFC (§5.1, §5.3) | Como ficou | Onde está o porquê |
|---|---|---|
| Módulo OCR (Tesseract) | o print é lido por um modelo com visão, no backend | errata 19, ADR-0023 |
| Cache no Redis | o cache da reputação fica no PostgreSQL; o Redis não roda em produção | errata 16, ADR-0028 |
| Frontend chama o backend direto | o navegador fala só com o Next, que repassa | errata 27, ADR-0014 |
| sem proxy | o Caddy na frente, com HTTPS automático | errata 27, ADR-0029 |
| EmailAnalyzer | não existe; o e-mail colado é analisado como texto | errata 1 |
| três sistemas externos | entram o Sentry, o SonarQube Cloud e o GitHub | errata 27, ADR-0026, ADR-0027 |
| a IA recebe só o resultado estruturado | a IA lê a mensagem, e só pode subir o nível | errata 13, ADR-0020 |

O nível 3 do RFC (os componentes do backend) continua valendo no desenho geral: os módulos
existem com os mesmos nomes, menos os dois da tabela acima. A estrutura de pastas atual está na
errata, item 5.
