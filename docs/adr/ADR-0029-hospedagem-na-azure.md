# ADR-0029 — Hospedagem na Azure: uma VM com Docker Compose e deploy sem SSH

**Data:** 2026-11-26 · **Status:** aceito; a infraestrutura está criada, e a produção só troca de
endereço no corte (ver "Não verificado") · **Fase:** fatia 15 · substitui o ADR-0011 depois do corte

## Contexto

O Portfolio Playbook não aceita o Render como ambiente produtivo, e proíbe deploy por SSH ou FTP.
Até aqui a produção era o plano gratuito do Render (frontend e backend) com o banco no Neon, nos
Estados Unidos (ADR-0011); o backend dormia depois de 15 min sem uso (ADR-0017).

O que existe para pagar a troca é a assinatura **Azure for Students** da Católica SC, conferida em
26/11/2026 só com comandos de leitura:

- **US$ 100 de crédito no total**, não por mês. A cobrança sai em reais (≈ R$ 538). O limite de
  gasto está ligado: quando o crédito acaba, a assinatura é desativada e o site cai.
- Uma política da instituição libera só cinco regiões: `brazilsouth`, `chilecentral`,
  `italynorth`, `southafricanorth` e `belgiumcentral`.
- Os tamanhos de VM mais baratos (B1ms, B1s, B2s) estão bloqueados nas cinco, e em `brazilsouth`
  a série B inteira.
- Toda alteração de recurso exige autenticação em dois fatores.

## Opções consideradas

- **Ficar no Render:** recusada pelo Playbook.
- **VM em `brazilsouth`:** o tamanho liberado mais barato (F1als_v7, 2 GB) custa ≈ US$ 79 por mês
  com disco e IP. O crédito duraria ≈ 1,3 mês, menos que o tempo até a banca.
- **Serviços gerenciados da Azure** (aplicação em contêiner e Postgres gerenciado): cada peça é
  cobrada à parte. Não foi orçada em detalhe; a arquitetura de uma VM veio definida no pedido da
  fatia, e o custo dela é um número só, conhecido antes de criar.
- **Uma VM em `chilecentral` com Docker Compose** (escolhida).

## Decisão

**Região e tamanho.** `chilecentral` é a região liberada mais próxima do Brasil em que a série B
existe. Preços de tabela, 730 horas por mês, com disco SSD padrão de 32 GB e IP fixo:

| Tamanho | Memória | VM | Total por mês | Por dia |
|---|---|---|---|---|
| `Standard_B2als_v2` (até o Demo Day, 16/12) | 4 GB | US$ 38,40 | ≈ US$ 45,50 | ≈ US$ 1,50 |
| `Standard_B2ats_v2` (depois) | 1 GB | US$ 9,64 | ≈ US$ 16,75 | ≈ US$ 0,55 |

O tamanho é um parâmetro do Bicep: baixar é reaplicar, com uns 2 minutos de parada. Cofre,
armazenamento dos backups e tráfego somam centavos. O gasto começou em 26/11/2026.

**O que roda na VM** (`infra/compose.yml`): Caddy, frontend, backend e Postgres 16, cada um num
contêiner. Só o Caddy publica porta. O grupo de segurança de rede libera só 80 e 443; o Postgres
não tem porta nem na própria VM. Os logs dos contêineres giram (5 arquivos de 10 MB). O Ubuntu
aplica as atualizações de segurança sozinho e, quando uma pede, reinicia às 07:30 UTC (04:30 de
Brasília). O Redis fica de fora: o código não o usa em produção.

**HTTPS.** O Caddy pede e renova o certificado sozinho, e manda HSTS de um ano. O endereço é o
rótulo DNS da própria Azure, `verifyscan.chilecentral.cloudapp.azure.com`. Como
`cloudapp.azure.com` **não está na Public Suffix List** (conferido na lista oficial), o limite
semanal do Let's Encrypt é contado sobre `azure.com` inteiro, e pode esgotar por uso de terceiros.
A saída é o Caddy cair para o ZeroSSL, e isso **só acontece com um e-mail configurado** (notas da
versão 2.8.0 do Caddy). O e-mail vem do cofre (`EMAIL-ACME`), como os outros valores, e não está
em nenhum arquivo versionado.

**Cookie de sessão `__Host-vs_sessao`.** Pelo mesmo motivo da lista, outro site hospedado em
`*.cloudapp.azure.com` poderia gravar um cookie `vs_sessao` para o nosso endereço e fixar a sessão
de alguém. O prefixo `__Host-` faz o navegador aceitar o cookie só do próprio host, com `Secure` e
`Path=/`. Vale quando `COOKIE_SECURE=true`; em desenvolvimento o nome segue sem o prefixo. **As
sessões abertas caem no corte:** muda o endereço e muda o nome do cookie.

**O IP de quem pede (ADR-0024).** A cota de quem não tem conta é pelo HMAC do IP, e o `proxy.ts`
usa a entrada mais à direita do `X-Forwarded-For`. O Caddy escreve nesse cabeçalho o IP da conexão
e descarta o que o visitante mandou. O Caddy já faz isso sem configuração; a linha está no
`Caddyfile` para ficar visível. Um job do CI sobe a pilha inteira e confere de fora: seis
cadastros com seis `X-Forwarded-For` forjados esbarram no limite de 5 por IP, e um segundo cliente,
com outro IP, passa.

**O log do Caddy não leva dado do pedido (invariante 2).** Não há log de acesso. O log de erro, que
o Caddy escreve quando o frontend não responde, traz por padrão o IP, a URL com a query e os
cabeçalhos: um filtro apaga o pedido inteiro dessa linha, e o CI provoca o erro e confere. O
mesmo filtro apaga o campo `remote`, o endereço de quem conectou, que o Caddy escreve nas linhas
da validação do certificado. Esse só apareceu no primeiro deploy: era o endereço dos servidores do
emissor, não o de um visitante.

**Segredos.** Ficam num Key Vault. A VM os lê com a identidade dela, sem senha nem arquivo de
credencial, a cada deploy, e os escreve num arquivo que só o root lê. Os **nomes** são criados por
script, com o valor `PREENCHER`; os **valores** quem coloca é o Walter, pelo portal. Os segredos
não estão no Bicep porque reaplicá-lo sobrescreveria os valores. O `IP_HMAC_SEGREDO` é o mesmo do
Render: trocá-lo zeraria as cotas do dia.

**Imagens.** Construídas no GitHub Actions e publicadas no registro do GitHub com o SHA do commit
como tag. São públicas, para a VM baixar sem credencial, e por isso não levam segredo: no frontend
entram só as `NEXT_PUBLIC_*`, que o Next grava no JavaScript do navegador de qualquer jeito; o
`PROXY_SEGREDO` é lido em execução.

**Deploy sem SSH** (`.github/workflows/deploy.yml`, `infra/vm/`). Depois do CI verde num push na
`master`:

1. o GitHub prova quem é à Azure por um token curto (OIDC). Não há senha guardada. A identidade
   do deploy só aceita o ambiente `producao` do GitHub, restrito à `master`, e só pode uma coisa:
   rodar comando naquela VM (papel próprio, `infra/main.bicep`);
2. o workflow manda o `entrar.sh` à VM pelo *run-command*. A VM baixa do repositório, que é
   público, os arquivos de `infra/` daquele commit, lê o cofre, baixa as imagens, sobe o banco,
   roda as migrações e sobe o resto;
3. a VM pergunta ao próprio site, pelo endereço público, se o `/health` responde. Se não
   responder, **volta sozinha para a versão anterior**;
4. o workflow só passa se a saída trouxer `DEPLOY_OK`, e confere o `/health` de fora.

O passo 4 existe porque o `az vm run-command invoke` responde "succeeded" mesmo quando o script
sai com erro (visto em 26/11/2026). Um deploy por vez: `concurrency` no workflow e uma trava de
arquivo na VM.

A porta 22 está fechada no grupo de segurança, o login por senha está desligado, e cada deploy
desliga e mascara o serviço de SSH dentro da VM. A Azure exige uma chave SSH na criação: foi
gerada, e a parte privada, apagada. O acesso de emergência é o run-command.

**Voltar uma versão.** Sozinha, quando o deploy falha; ou à mão, rodando o workflow com o SHA de
um commit anterior da `master`. A volta troca as imagens e os arquivos; **não desfaz migração**.
Por isso toda migração segue aditiva: a versão anterior tem de rodar com o banco já migrado.

**Backup.** Todo dia às 06:00 UTC (03:00 de Brasília), um temporizador do systemd roda o
`pg_dump`. A cópia vai do contêiner para a memória e daí para o armazenamento da Azure, com a
identidade da VM; nunca vira arquivo na VM. Ficam 7 dias: depois de gravar a cópia nova, o script
apaga as de 7 dias ou mais, e uma regra do próprio armazenamento faz o mesmo, como rede de
segurança. É o que o aviso de privacidade promete: o que a pessoa apagou some das cópias em até 7
dias. A conta de armazenamento não aceita chave de conta nem acesso público, e não guarda versão
apagada. Se o backup ou uma restauração falha, a VM manda um evento ao Sentry do backend, que já
avisa por e-mail: só o que falhou e um motivo curto, sem IP, sem nome de máquina e sem a saída de
erro do Postgres.

**Migração dos dados do Neon.** Um script que a própria VM roda. A string do Neon fica num segredo
temporário do cofre, que o Walter cria e apaga; ela vai só no ambiente do processo, e uma mensagem
de erro sai sem host, usuário, senha, banco nem IP. O script conta as linhas de cada tabela na
origem, para o site, copia numa transação só, conta de novo dos dois lados e só passa se a origem
não mudou durante a cópia e o destino tem as mesmas contagens e a mesma versão do Alembic. São
duas rodadas: uma para validar e outra logo antes do corte, porque o Render segue no ar até lá.

**Infraestrutura como código** (`infra/main.bicep`, aplicada com `az deployment group create`).
Dezessete recursos declarados, no grupo `rg-verifyscan`. O que prepara a VM (Docker, atualizações, swap) roda
uma vez, na criação; o que muda com o tempo (compose, Caddyfile, scripts, agendamento do backup)
chega pelo deploy.

**Privacidade (LGPD, art. 33).** Os dados passam dos Estados Unidos para o Chile: continua sendo
transferência internacional, e o aviso de privacidade diz o país, o provedor e os 7 dias das
cópias. Enquanto os dois ambientes existem, a imagem da VM mostra o texto da Azure e o Render
mostra o antigo.

**Orçamento.** Um orçamento de R$ 538 na assinatura, com aviso por e-mail em 60% e em 85%. A
Azure aceitou criá-lo, mas não há como saber antes se o aviso dispara nesta oferta (a API de
custos recusa a consulta). Por isso o saldo é conferido à mão no portal: em 03/12, 10/12 e 17/12
(depois de baixar o tamanho), e no dia 1º de cada mês.

## Consequências

- **O serviço não dorme mais** (RNF07, errata 18). A espera do ADR-0017 continua no código e
  deixa de aparecer; sai na limpeza depois do corte.
- **Um ponto único de falha.** Uma VM, um disco, uma zona. Se a VM cair, o site cai. O que sobra
  fora dela são as cópias diárias: perder a VM custa, no pior caso, um dia de dados.
- **Pequenas paradas previstas:** alguns segundos de erro a cada deploy, enquanto os contêineres
  trocam, e um reinício de madrugada quando uma atualização de segurança pede.
- **O crédito é finito.** Com 4 GB até 16/12 e 1 GB depois, a conta de tabela leva até por volta
  de abril de 2027. Sem crédito, a assinatura é desativada.
- **O tamanho de 1 GB pode sair de graça.** A página do Azure for Students lista 750 horas por
  mês do B2ats_v2 por 12 meses. Não foi confirmado nesta assinatura: confere-se no portal
  ("Serviços gratuitos") ou pelo saldo depois da troca.
- **`/metrics` deixou de ser alcançável de fora.** O backend não é mais público, e o Caddy só
  repassa o que o frontend atende. Consultar as métricas na VM fica pendente.
- **O run-command é a única porta.** Um comando por vez, e só os últimos 4 KB da saída. Ver log
  é por ele (`docs/deploy.md`), aos pedaços.
- **O log do deploy é público.** O repositório é público, e a saída da VM aparece no Actions. Os
  scripts não imprimem segredo, e há teste com valor marcado para cada saída.
- **Aviso de falha do backup, com um limite.** Falhas com o mesmo motivo viram uma ocorrência só
  no Sentry; a regra de e-mail avisa na primeira, quando ela volta depois de resolvida ou quando
  escala. Duas noites seguidas com o mesmo erro podem render um e-mail só.
- **O teste da cadeia de IP não cobre tudo.** No CI os clientes estão na mesma rede do Docker. Na
  VM o IP passa pela publicação de porta do Docker, o que só se confere no ar, com dois IPs reais.
- **Memória.** Parada, a pilha ocupa ≈ 310 MB. Com 1 GB há swap de 2 GB como folga; o
  comportamento sob uso só se conhece depois da troca de tamanho.
- **Para reaplicar o Bicep** é preciso passar a mesma chave SSH pública, e o preparo da VM não
  roda de novo numa VM que já existe.
- **Criptografia em repouso é a padrão da Azure.** O disco da VM e a conta dos backups são
  cifrados com chave da plataforma. Não há chave gerenciada por nós nem `encryptionAtHost`; a
  análise estática apontou os dois, e o porquê de aceitar está na triagem do PR #34, no ADR-0027.
- **Depois do corte, sai:** o texto do Render no aviso de privacidade e a variável
  `NEXT_PUBLIC_HOSPEDAGEM`, o `RENDER_GIT_COMMIT`, o `NEXT_PUBLIC_URL_DESPERTAR` e os passos do
  Render no README.

## Não verificado, em 26/11/2026

O workflow de deploy só existe para o GitHub depois do merge na `master`. Até lá, nada disto
rodou de verdade:

- o primeiro deploy, a emissão do certificado e o login da Azure a partir do Actions;
- as chamadas ao armazenamento, o backup, a restauração e a migração (testados só com falsos);
- o aviso do orçamento por e-mail e a gratuidade do B2ats_v2.

Rodou na VM: o preparo (Docker, atualizações, swap), a leitura do cofre com a identidade, o SSH
desligado, a recusa do deploy com o cofre vazio e o evento de teste do aviso, aceito pelo Sentry.
O que o primeiro deploy e o corte mostrarem entra aqui como adendo.

## Adendo — 27/11/2026: o primeiro deploy e o corte

A produção passou a ser a VM neste dia. Os horários são UTC; o detalhe está no diário.

**O que a lista acima dizia não ter rodado, e rodou:**

- **Primeiro deploy** (02:33 a 02:36): uma execução só, com o login da Azure a partir do Actions
  e o certificado emitido de primeira. Os pacotes das imagens nasceram públicos, porque herdam a
  visibilidade do repositório; a falha que o guia previa não aconteceu.
- **Backup automático** (06:00:28): `BACKUP_OK`, com o arquivo no armazenamento.
- **Restauração** (10:41), com esse backup: `RESTAURACAO_OK`, e o `/health` fora por cerca de
  5 s, medido de fora.
- **Migração**, três rodadas (03:44, 14:51 e 15:22): `MIGRACAO_OK` em todas, 8 tabelas iguais
  dos dois lados (300 análises, 242 indicadores, 7 contas) e Alembic em `0008`. A origem tinha
  as mesmas contagens nas três.

**O corte foi às 15:23.** O Walter testou o site novo (página inicial, HTTPS, `/health`, aviso de
privacidade, texto e print sem conta, entrar, histórico, texto com conta, sair) e tudo passou.
A rodada das 14:51 era para ser a final, mas, conferidos de fora às 14:59, os dois endereços do
Render ainda respondiam 200. Depois de suspensos de novo, passaram a devolver 503 "Service
Suspended" (15:22:40), e a rodada das 15:22:49 a 15:23:55 é a que vale: foi feita com a origem
parada. O endereço oficial passou a ser o da VM no README e nos documentos.

**O que o primeiro deploy mudou na decisão:**

- O filtro do log do Caddy apaga também o campo `remote` (acima, em "O log do Caddy não leva dado do pedido").
- O frontend sobe com um tipo de aviso do Node desligado: em cada pedido repassado ao backend a
  resposta tem 11 ouvintes legítimos, 1 acima do limite que dispara o aviso, e o log ficava só
  com isso. O custo é um vazamento de ouvintes de verdade deixar de avisar.
- A restauração mostra as contagens no fim, com a mesma consulta da migração.

**Continua não verificado:**

- **Uma conta antiga entrando no site novo.** O teste usou uma conta nova. As 7 contas vieram,
  pela contagem; ninguém entrou com uma delas ainda.
- **A cota por IP com dois IPs reais**, que o teste do CI não cobre: o relatório do teste do site
  novo não traz essa conferência, nem o nome do cookie.
- **A reputação de links na VM.** As três análises do teste avisaram que as bases externas não
  foram consultadas, e o log do backend não tem nenhuma linha de falha delas. É o que se espera
  quando as duas chaves não estão no cofre; os valores do cofre não foram lidos para confirmar.
- **As correções do PR do corte na VM** (filtro do Caddy, aviso do frontend, contagens da
  restauração): rodaram em casa e entram no deploy deste PR.
- O aviso do orçamento por e-mail e a gratuidade do B2ats_v2, como antes.

**Pendente:** apagar o segredo `NEON-DATABASE-URL` (enquanto ele existir, a ação de migrar troca
o banco de produção pelos dados antigos), apagar os serviços do Render e o projeto do Neon
depois de alguns dias, e a limpeza do código listada em "Depois do corte, sai", à qual se soma o
próprio `migrar_neon.py`.

## Adendo — 29/11/2026: os cabeçalhos de segurança

**O que a produção devolvia.** Uma bateria de testes no site no ar mostrou só o
`Strict-Transport-Security`. Faltavam `X-Content-Type-Options`, `Referrer-Policy`,
`X-Frame-Options` e `Permissions-Policy`, e as respostas diziam qual programa as escreveu:
`X-Powered-By: Next.js` nas páginas e `Server: uvicorn` no que vem do backend. Conferido com
`curl` no mesmo dia, havia também `Via: 1.1 Caddy` em toda resposta repassada.

**Decisão.** Os cabeçalhos entram no Caddy (`infra/Caddyfile`), que é a única porta do site:
valem para página, API e erro, sem depender do frontend nem do backend.

| Cabeçalho | Valor | Para quê |
|---|---|---|
| `X-Content-Type-Options` | `nosniff` | o navegador não troca o tipo declarado por um adivinhado |
| `Referrer-Policy` | `strict-origin-when-cross-origin` | para outro site vai só o endereço, sem o caminho; é o padrão dos navegadores atuais, agora escrito |
| `X-Frame-Options` | `DENY` | nenhum site exibe o nosso dentro de uma moldura |
| `Permissions-Policy` | câmera, microfone, localização, pagamento e USB desligados | o site não usa nenhum deles; o print entra por arquivo, colar ou soltar |

O Caddy apaga `Server`, `X-Powered-By` e `Via` das respostas repassadas, e o Next deixou de
escrever o `X-Powered-By` (`poweredByHeader: false`).

**Dois blocos no Caddyfile, e não um.** Um bloco que apaga cabeçalho só é aplicado na hora de
responder, e o erro que o próprio Caddy escreve (o 502 de quando o frontend não responde) não
passa por ele. Na primeira versão, com tudo num bloco só, o 502 saiu sem nenhum dos cabeçalhos,
inclusive sem o HSTS que ele já levava. Quem mostrou foi o teste. Por isso os que entram ficam
num bloco e os que saem em outro.

**Opção descartada: tratar o erro à mão (`handle_errors`)** para tirar também o `Server: Caddy`
do 502. No experimento, a linha de erro do 502 deixou de aparecer no log do Caddy. Ela é o que
mostra por que o site caiu, e é ela que o teste do log confere (invariante 2).

**Sem `Content-Security-Policy` por enquanto.** O Next escreve scripts dentro da própria página,
e uma política que os aceite com segurança pede um código novo a cada resposta, o que muda como
as páginas são geradas. Há ainda o envio de erros ao Sentry a conferir. Às vésperas da
apresentação, o risco de quebrar a tela não compensa. Fica como pendência, a começar pelo modo
que só relata (`Content-Security-Policy-Report-Only`).

**Como chega à VM.** O deploy não recarrega o Caddy: ele o recria. O compose roda de dentro da
pasta do commit (`versoes/<sha>/`), o volume do `Caddyfile` passa a apontar para a pasta nova e,
com a origem do volume diferente, o contêiner é refeito. Conferido em casa, com duas pastas do
mesmo projeto; a volta de versão traz o `Caddyfile` anterior do mesmo jeito.

**Teste.** `infra/teste-ip/cabecalhos.py`, no job `cadeia-de-ip` do CI, contra a pilha inteira
com o `Caddyfile` de verdade: uma página, o `/health`, uma página que não existe e o 502 do
Caddy. Cada cabeçalho tem de sair uma vez só, com o valor esperado.

**Pendente:**

- a `Content-Security-Policy`;
- `Server: Caddy` nas duas respostas que o próprio Caddy escreve: o 502 e o redirecionamento da
  porta 80 para HTTPS;
- os cabeçalhos `X-Nextjs-*`, que continuam saindo: tirar o `X-Powered-By` não esconde que o
  site é feito em Next.

**Não verificado:** os cabeçalhos em produção depois do deploy desta mudança, e a bateria
rodada de novo. A recriação do Caddy foi vista em casa, não na VM.

## Adendo — 30/11/2026: política de conteúdo, só relatando

A primeira das pendências do adendo de 29/11 entra pela metade: a política de conteúdo passa a
sair em toda resposta, no modo que **só relata** (`Content-Security-Policy-Report-Only`). O
navegador não bloqueia nada; ele escreve no console o que a política bloquearia. A que bloqueia
(`Content-Security-Policy`) continua de fora.

**Para que serve agora.** Conferir a política nas telas de verdade, sem risco de quebrar a tela
nem o envio de erros, antes de um dia ligar a que bloqueia.

**A política** (`infra/Caddyfile`, no bloco dos cabeçalhos que entram, para valer também no 502):

| Diretiva | Valor | Por quê |
|---|---|---|
| `default-src` | `'self'` | tudo vem do nosso endereço; não há conteúdo de terceiros |
| `script-src` | `'self' 'unsafe-inline'` | o Next escreve scripts dentro da própria página |
| `style-src` | `'self' 'unsafe-inline'` | a marca e o logo têm estilo escrito no próprio elemento |
| `img-src` | `'self' blob: data:` | `blob:` é a miniatura do print, criada no navegador; `data:` são desenhos embutidos no CSS |
| `font-src` | `'self'` | as fontes são servidas pelo próprio site |
| `connect-src` | `'self'` | a API e o envio de erros ao Sentry (`/monitoramento`) passam pelo nosso servidor |
| `object-src` | `'none'` | nenhum plugin |
| `base-uri`, `form-action` | `'self'` | endereço base e destino de formulário só no próprio site |
| `frame-ancestors` | `'none'` | nenhuma moldura, como o `X-Frame-Options: DENY` |

**O ponto fraco, escrito.** Com `'unsafe-inline'` em `script-src`, esta política barra script
vindo de outro endereço, mas não um script injetado dentro da página. Aceitar só os scripts
marcados pede um código novo a cada resposta, o que muda como as páginas são geradas. É a parte
que continua pendente.

**Para onde vão os relatórios: para lugar nenhum além do console.** Não há `report-uri`. Opções
descartadas:

- **mandar direto ao Sentry:** o navegador falaria com o Sentry, que veria o IP do visitante. O
  ADR-0026 existe para isso não acontecer;
- **um endereço nosso que recebe os relatórios:** código novo, aberto à internet, que qualquer um
  pode encher.

Sem conteúdo de terceiros, o que a política barraria depende da página, e não de quem a abre:
percorrer as telas com o console aberto mostra o mesmo que uma coleta mostraria.

**Teste.** `infra/teste-ip/cabecalhos.py`, no job `cadeia-de-ip` do CI: o cabeçalho que relata
tem de sair uma vez, com o valor exato, em toda resposta (página, `/health`, 404 e o 502 do
Caddy), e o que bloqueia não pode sair em nenhuma. Rodou vermelho antes da mudança e verde depois.

**Conferência nas telas**, em casa, na pilha do CI, com o Edge sem janela:

- nas 10 rotas abertas (início, entrar, cadastro, privacidade, status, as páginas da conta e uma
  que não existe): nenhuma violação;
- em 9 passos com clique (analisar texto, escolher um print e ver a miniatura, enviar o print,
  criar conta, analisar com a conta, as três páginas da conta e o histórico com a análise
  guardada): nenhuma violação;
- **controle:** a mesma pilha atrás de uma política apertada de propósito (sem `'unsafe-inline'`,
  `blob:` nem `data:`) relatou 21 violações nos três primeiros passos: estilo no elemento, script
  na página, imagem em `data:` e a miniatura em `blob:`. O método enxerga o que procura.

Os dois roteiros da conferência não foram versionados: eram de uso único.

**Não verificado:**

- **o envio de erros ao Sentry sob a política.** A imagem do teste é construída sem o Sentry. Em
  produção, confere-se pelo console, depois do deploy;
- outros navegadores (Firefox, Safari) e o site no ar, com HTTPS;
- a leitura de um print de verdade: na pilha do teste a IA fica desligada, e o envio parou no
  aviso de leitura indisponível. A parte que a política alcança (miniatura e envio) rodou.

**Pendente:** a política que bloqueia, com os scripts marcados; e decidir, nesse dia, se os
relatórios passam a ser coletados.

## Adendo — 30/11/2026: as métricas, lidas de dentro da VM

Fecha a pendência das consequências ("`/metrics` deixou de ser alcançável de fora. … Consultar
as métricas na VM fica pendente").

**Decisão.** O `/metrics` continua fechado para a internet. Uma ação nova do run-command,
`metricas`, lê as métricas de dentro da VM:

1. `infra/vm/metricas.py` roda na VM e manda um roteiro, pela entrada padrão, para o Python do
   contêiner do backend (`docker exec -i … python -I -`);
2. o roteiro, `infra/vm/ler_metricas.py`, roda lá dentro: lê o `METRICS_TOKEN` do ambiente do
   contêiner, pede `127.0.0.1:8000/metrics` e devolve uma palavra (`METRICAS_OK`,
   `METRICAS_DESLIGADAS` ou `METRICAS_FALHOU`) e, se deu certo, o corpo;
3. a VM filtra, corta no que cabe e imprime.

**Por que o roteiro roda dentro do contêiner.** É onde o token já está. Lido na VM, ele teria de
sair do arquivo de ambiente do deploy e entrar num comando ou numa variável; assim ele não passa
pela linha de comando (que aparece na lista de processos), pelo script da VM nem pela saída. De
um erro ao pedir sai só o tipo, nunca a mensagem, que poderia citar o pedido.

**Opções descartadas:**

- **abrir o `/metrics` no Caddy, com o token:** reabre na internet uma porta que a mudança para a
  VM fechou. O volume de uso e o gasto do dia voltariam a ter o token como única proteção;
- **`curl` na VM com o token lido do arquivo de ambiente:** o token passaria pela linha de
  comando, e a porta do backend não é publicada nem na própria VM.

**A saída vem resumida,** porque o run-command devolve só os últimos 4 KB e o `/metrics` inteiro
passa disso com uma análise só (medido: 4 635 bytes). Sem filtro, saem as métricas `verifyscan_`,
sem as faixas dos histogramas; com um texto, toda linha que o contém. A hora de criação de cada
série (`_created`) nunca sai. A última linha diz o resultado e quantas linhas ficaram de fora.

**Consequências:**

- sem o `METRICS-TOKEN` no cofre a ação responde `METRICAS_DESLIGADAS`; preenchido, vale a partir
  do deploy seguinte;
- os contadores vivem na memória do backend e zeram a cada deploy: a ação mostra o que aconteceu
  desde a última subida, não um histórico;
- a saída mostra o volume de uso e o gasto do dia. Nenhum workflow chama a ação, porque o log do
  Actions é público; quem roda é o Walter, pelo `az`;
- continua sem painel e sem coleta: é uma leitura a pedido.

**Testes.** `infra/vm/tests/test_metricas.py`, com o Docker e o backend falsos e um token
marcado: ele não aparece no comando, na saída nem na falha, mesmo quando a mensagem do erro o
cita. Em casa, a ação rodou de verdade contra o backend da pilha do CI (só o nome do contêiner
trocado): sem token, `METRICAS_DESLIGADAS`; com um token de mentira e três análises, as contagens
certas, com e sem filtro, e o `/metrics` pedido de fora, pelo Caddy, respondeu 404.

**Não verificado:** a ação na VM de produção, pelo run-command de verdade. Depende de o
`METRICS-TOKEN` estar no cofre, o que não foi conferido (os valores do cofre não são lidos).
