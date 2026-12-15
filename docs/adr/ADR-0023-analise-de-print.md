# ADR-0023 — Análise de print: leitura pelo Claude e o mesmo caminho do texto

**Data:** 2026-10-27 · **Status:** aceito · **Fase:** 5 (fatia 9) · substitui o OCR com Tesseract do
ADR-0001 e da invariante 8, e a frase do ADR-0006 que proibia guardar texto de OCR; complementa o
ADR-0020 (análise com IA) e o ADR-0022 (links)

## Contexto

O orientador pediu que a pessoa possa "mandar qualquer coisa" e receber a análise completa. Até a
fatia 8 só havia texto: colar ou soltar uma imagem mostrava "A análise de fotos ainda não está
disponível". E o print traz o que o texto colado perde: se quem mandou está salvo nos contatos, se
o aplicativo mostrou um aviso, se é a primeira mensagem.

## Opções consideradas

- OCR com Tesseract (o plano original) × **leitura pelo Claude, com visão**. O Tesseract devolve
  texto corrido, sem saber o que é balão, hora, nome do topo ou aviso do aplicativo, e exige
  binário e pacote de idioma instalados no Windows e no Render. O Claude já é dependência
  (ADR-0020), lê a tela como uma pessoa e devolve um conjunto fechado validado.
- Um caminho próprio para imagem × **a transcrição no MESMO caminho do texto** (motor →
  DomainAnalyzer → IA → regra do maior). O caminho do texto é o que o corpus mede; um segundo
  caminho não teria medida.
- `multipart/form-data` × **JSON com a imagem em base64**. O `UploadFile` do Starlette grava em
  arquivo temporário acima de 1 MB (`SpooledTemporaryFile`), e a imagem não pode tocar o disco
  (invariante 2). O JSON fica todo em memória, sem `python-multipart`, ao custo de +33% no upload
  (um print de ~130 KB vira ~175 KB). O proxy do Next clona o corpo até 10 MB
  (`proxyClientMaxBodySize`, default), acima do nosso teto.

## Decisão

**1. Duas etapas.**
- **Leitura** (`app/ocr/leitura.py`): uma chamada ao Claude com a imagem, que devolve, por saída
  estruturada validada com Pydantic:
  - `canal`, `remetente_salvo`, `aviso_do_app`, `primeira_mensagem` e `tem_link_visivel`, num
    conjunto fechado;
  - `mensagens: [{de: contato | pessoa | nao_da_para_saber, texto}]`;
  - e `legivel`, julgado por último, depois de tentar ler.

  A leitura não classifica risco. O prompt diz que todo texto da imagem é dado, nunca instrução.
  Num e-mail, o nome no "De:" é escolhido por quem envia: não vale como contato salvo.
- **Análise:** o mesmo caminho do texto, sobre **só o que a pessoa recebeu** (`de` = contato ou
  incerto). O que ela mesma enviou ("me passa o Pix que eu pago") e o que digitou junto vão só para
  a IA, marcados, como contexto: não podem pontuar contra ela. O contexto do print entra nas
  `<pistas>` em frases fixas, sem nome nem número, como as pistas de link.

**2. Assimetria.** O contexto pode subir o nível ou mudar o conselho, nunca baixar. Quem garante
é a regra do maior (`combinar()` e o CHECK), fora do alcance do modelo. O prompt diz:
- contato salvo não prova quem mandou (golpe do "mudei de número", conta clonada); com pedido de
  dinheiro, Pix, código ou dados, o passo de ligar para o número antigo;
- não salvo ou aviso do aplicativo **junto com** pedido de dinheiro, Pix, código, senha ou dados é
  sinal forte;
- **sozinhos**, número fora dos contatos, aviso de fora dos contatos e primeira mensagem não mudam
  o nível (empresas mandam SMS de números que ninguém salva);
- o aplicativo só é citado pelo nome no conselho quando a leitura disse qual é; na dúvida, "no
  próprio aplicativo".

**3. Plano B.** Leitura que falha, demora, é recusada, vem inválida ou diz `legivel: nao` vira 422
com "Não conseguimos ler uma conversa nesta imagem. Envie um print da mensagem, ou copie e cole o
texto." (frase da correção 9.1, ver o adendo) — **sem nível e sem registro**. IA desligada: 503. Leitura certa e análise da IA que
falha: o resultado do motor sobre a transcrição, como no texto (invariante 3).

**4. Entrada.**
- Corpo até ⌈5 MB × 4/3⌉ + 64 KB (413 acima). A imagem decodificada vai até 5 MB; o limite da
  Anthropic é 10 MB em base64, cerca de 7,5 MB de imagem.
- Tipo pelos bytes iniciais, nunca pela extensão. Pillow 12.3.0 (a 13.0.0 tinha 11 dias, regra
  do ADR-0022) abre só o formato detectado. A dimensão é conferida pelo cabeçalho antes de
  descomprimir (40 MP e lado de 16.384 px), com o `MAX_IMAGE_PIXELS` como segunda barreira.
- Animação, imagem corrompida e qualquer outra coisa: 422 em pt-BR.
- O backend reduz ao tamanho que a Anthropic processa sem reduzir e reencoda em JPEG q92 4:4:4,
  numa imagem nova que nasce sem o `info` da original (EXIF, XMP, comentário, ICC).

**5. No navegador.** O mesmo tamanho, pelo canvas, em JPEG 0,9: o canvas desenha só os pixels.
Do JPEG que sai, `semMetadados` tira os segmentos APP1 a APPF (limpeza de 10/12/2026, ver o
adendo). Só então `temMetadados` confere EXIF e XMP nos bytes e recusa enviar se sobrar algum.

**6. Persistência (migração 0006).**
- `tipo_input` aceita `imagem`.
- Para quem tem conta, a transcrição vai em `texto_input`, com as regras da 0004: só com dono,
  até 5000 caracteres e zerada na desvinculação. Vai inteira, com quem mandou cada mensagem entre
  colchetes, e os links do histórico são recalculados só do que foi recebido.
- `contexto_print` (JSONB) segue a regra da `explicacao_ia`, porque revela se a pessoa tem alguém
  salvo nos contatos: só com dono, só em análise de imagem, até 500 caracteres.
- **A imagem não tem coluna, arquivo, cache nem log.** Os logs levam só bytes, dimensões,
  latência, tokens e o motivo do plano B.

## O que a documentação da Anthropic diz

Páginas `build-with-claude/vision`, `build-with-claude/vision-coordinates`, `about-claude/models/
overview` e `models/haiku-5-5/overview`, lidas em 2026-10-27:
- O Haiku 5.5 aceita imagem ("Text and images → text").
- Formatos: JPEG, PNG, GIF e WebP; animação não, só o 1º quadro.
- Até 10 MB por imagem em base64 e 32 MB por requisição; lado máximo de 8000 px.
- Camada de alta resolução ("Claude 4.7 and later"): lado até 2.576 px e até 4.784 tokens
  visuais, com tokens = ⌈l/28⌉·⌈a/28⌉. Acima disso, a API reduz a imagem.
  - A tabela não cita o Haiku 5.5 pelo nome. O `avaliar_prints` confere com `count_tokens` e
    `transformations.oversized_image: "error"`: um print de 1170×2532 entrou sem redução, com
    3.841 tokens.
- Imagem antes do texto; vários passes de compressão com perda estragam texto; o Claude não lê
  metadados.
- A função de referência `resized_size` foi portada para Python e TypeScript. **A tabela da página
  diverge da função num exemplo** (2000×1500 na camada padrão: a tabela diz 1269×952, a função dá
  1270×952, que cabe em 46·34 = 1.564 tokens). Seguimos a função.
- Preço do Haiku 5.5: US$ 0,10 por milhão de tokens de entrada e US$ 0,50 de saída (prompt de até
  100 mil tokens).

## Tempo (invariante 8 e RNF02 < 30 s)

| Etapa | Teto | Medido (calibração, 4 rodadas) |
|---|---|---|
| Leitura, em série, no lugar do OCR | 10 s | p50 1,8 s · p95 2,8–3,2 s · máx 5,2 s |
| Análise da IA no caminho de imagem | **10 s** (o texto segue com 15 s) | p50 2,4–2,5 s · p95 2,8–3,3 s |
| Total sem o registro | — | p50 4,2–4,3 s · p95 5,1–6,0 s · máx 7,9 s |

- Pior caso hoje: 10 + 0,3 + 10 + 2 ≈ 22,5 s.
- No desenho completo, com reputação: 10 + 5 + 10 + 2 ≈ 27,2 s. Com 15 s na análise seriam 32 s:
  por isso o teto baixa só no caminho de imagem.
- O proxy de 90 s sobra. O upload do celular fica fora desta conta.

## Custo

Medido: **US$ 0,0012 por print** (leitura de ~6.100 tokens de entrada, dos quais 3.841 da imagem,
mais a análise), contra US$ 0,0004 por texto. É cerca de 3 vezes mais, e mil prints custam por
volta de US$ 1,20. **O limite de tentativas da próxima fatia passa a proteger também o crédito da
API**, e não só o banco e o serviço.

## Medição (prints sintéticos, `tools/gerar_prints.py` e `tools/avaliar_prints.py`)

45 prints da calibração: 20 golpes, 20 legítimas, 3 com injeção e 2 borrados. Variações em rodízio:
salvo ou só número, com e sem o aviso, primeira mensagem ou em andamento, claro e escuro.

| Rodada | Taxa de erro por caractere (p95) | `canal` | `remetente_salvo` · `aviso` · link | `primeira` | Legítimas ≥ MÉDIO (print / texto) | Final igual ao texto |
|---|---|---|---|---|---|---|
| 1 (antes) | 0,104 | 60% | 100% · 100% · 100% | 80% | **9/20** / 3/20 | 36/43 |
| 2 | 0 | 78% | 100% · 100% · 100% | 90% | 5/20 / 3/20 | 40/43 |
| 3 | 0 | 78% | 100% · 100% · 100% | 88% | 4/20 / 2/20 | 37/43 |
| 4 (regra do canal) | 0 | 78% | 100% · 100% · 100% | 88% | 4/20 / 4/20 | 40/43 |

- Em todas as rodadas:
  - golpes em MÉDIO ou ALTO: 20/20 no print e no texto;
  - borrados no plano B: 2/2;
  - injeção pega pelo motor: 3/3, todas em ALTO;
  - nível do motor igual ao do texto: 43/43.
- Entre as rodadas 1 e 2, ajustamos uma vez, olhando só a calibração:
  - a regra do "sozinhos" na análise;
  - o canal na leitura;
  - e três erros do **gabarito**: o assunto do e-mail, a `primeira_mensagem` no e-mail e uma
    conversa "em andamento" ambígua.
- **Alarme falso do print.** Os p30 e p31 (legítimas de número fora dos contatos, com o aviso do
  aplicativo) seguiram subindo para MÉDIO. **Não ajustamos mais o prompt por eles**: já houve uma
  rodada de ajuste sobre os mesmos 20 legítimos, e continuar seria sobreajuste. Fica registrado
  como limitação, à espera de prints reais.
- Na rodada 4, nenhuma de 12 explicações citou um aplicativo pelo nome quando a leitura não
  identificou o canal. Antes da regra, isso aconteceu num teste manual ("denuncie no próprio
  WhatsApp" para uma conversa genérica).
- **Medida limpa (divisão teste):** ver o adendo no fim.

## Consequências e limitações

- **A taxa de erro medida é otimista.** Os prints sintéticos saem de HTML limpo: fonte nítida, sem
  compressão de aplicativo, sem emoji complexo, sem notificação por cima, sem recorte torto.
  Prints reais vão errar mais. Os números acima não valem como acurácia em produção.
- **O `canal` só é medido em SMS e e-mail.** O gerador não imita marca nenhuma (logotipo, cor,
  ícone): no chat genérico não existe resposta certa. A leitura chama o chat genérico de
  "WhatsApp" em parte das vezes; a tela mostra isso para a pessoa conferir, e o conselho não cita o
  aplicativo sem o canal.
- Os prints sintéticos são todos de casos `autor: claude` (viés de autoria, ADR-0021).
- O Edge entrega o JPEG do canvas com um perfil de cor ICC próprio. Não é dado pessoal, e o backend
  o tira; o `temMetadados` confere só EXIF e XMP, onde mora o GPS. *(Desde 10/12/2026 o
  navegador já tira esse perfil antes do envio. Ver o adendo.)*
- A imagem vai para a Anthropic (Estados Unidos) só para ser lida, com as regras de retenção da
  mensagem (ADR-0020). O aviso aparece na tela antes do botão e em `/privacidade`.
- Um caso do corpus (0035) usa um caractere invisível que inverte o texto na tela; a leitura
  transcreve o que aparece, e a taxa de erro daquele print conta isso.
- Dependências novas: Pillow 12.3.0 (aplicação) e Playwright 1.63.0 (só `gerar_prints`, com o Edge
  já instalado, sem baixar navegador).

## Adendo — medida limpa na divisão teste

São 20 prints de casos do **teste** (10 golpes e 10 legítimas, com o mesmo rodízio). Foram gerados
e medidos uma única vez, depois do frontend e dos docs, sem nenhum ajuste depois (relatório
`2026-10-27-prints-teste`).
- Golpes ≥ MÉDIO: 10/10 no print e no texto.
- Legítimas ≥ MÉDIO: **1/10** no print, contra 3/10 no texto do mesmo caso.
- O nível do motor foi igual nos 20; o final, em 18. Nos outros 2, a IA deu BAIXO no print e MÉDIO
  no texto, sempre acima ou igual ao motor.
- Erro por caractere: p50 0, p95 0,196, média 0,024. O erro se concentra nos e-mails.
- Contexto: `canal` 95%, `remetente_salvo` e `aviso_do_app` 100%, `primeira_mensagem` 90%, link
  100%.
- Nenhum aplicativo citado sem canal (0/5).
- Total p95 de 5,0 s; US$ 0,00126 por print.

As limitações acima valem também para estes números: são prints limpos e de autoria única.

## Adendo — correção 9.1 (2026-10-28): ajustes achados no teste em produção

**Contexto.** Um PNG de ruído de 8,8 MB (o navegador mandou um JPEG de ~2,8 MB) derrubou a API
com 500. A tela respondeu "Verifique sua conexão" a erros que vieram do servidor. A transcrição
mostrava o link e o telefone do print inteiros, prontos para copiar.

**Decisões.**
- **JPEG sem `optimize`.** Com `optimize` (ou `progressive`), o Pillow 12.3 exige o JPEG inteiro
  num buffer que ele estima em largura × altura bytes. Em 4:4:4 e qualidade 92, imagem cheia de
  detalhe passa de 2 bytes por pixel e estoura ("Suspension not allowed here"). A documentação do
  Pillow não oferece parâmetro de buffer para o JPEG, e `ImageFile.MAXBLOCK` vale para o processo
  inteiro. O `optimize` só refaz as tabelas de Huffman: os pixels saem iguais. Sem ele, os 45 prints
  de calibração ficam 17,5% maiores, cerca de 262 KB em média, longe dos 10 MB da API.
- **Nenhuma falha ao preparar a imagem vira 500.** Decodificar, reduzir e regravar ficam num
  `except Exception` só. Ele devolve 422 com "Não conseguimos abrir esta imagem…", e o log leva só
  o tipo da exceção.
- **O navegador recusa antes de enviar.** Arquivo ou JPEG preparado acima de 5 MB, o limite do
  backend: "Este arquivo é grande demais. Envie um print de até 5 MB.". Lado menor abaixo de
  200 px: "Esta imagem é pequena demais para ler. Envie o print inteiro da conversa.". A
  documentação Vision avisa de erros em "very small images under 200 pixels". Só o navegador
  confere o mínimo; quem chama a API direto cai no plano B da leitura.
- **"Verifique sua conexão" só quando não houve resposta.** Com resposta HTTP, a tela mostra o
  `detail` do servidor; sem ele, "tente de novo" (ou a frase de tamanho, num 413).
- **Plano B da leitura numa frase só**, para print borrado e para imagem que não é conversa. A
  leitura não separa os dois com segurança.
- **A transcrição na tela troca link, telefone e e-mail.** Cada link vira `[link: domínio
  registrável]`, o mesmo do bloco de links; cada telefone, `[telefone]`; cada e-mail, `[e-mail]`,
  com hífen que não quebra (U+2011). Link de outro esquema (`intent://`, `ftp://`) também sai: com
  o domínio, se o extrator achar um; sem, `[link]`.
  Na imagem, o link não é clicável nem fácil de copiar; transcrito, viraria um atalho que o print
  não tinha. A troca é do backend, num lugar só (`ServicoAnalise.para_exibir`), porque é lá que
  estão o `URLExtractor`, os padrões da limpeza da IA e a PSL. Ela sai como campo ao lado da
  original: `mensagens_para_exibir` na resposta e `texto_para_exibir` no histórico.
- **O que não muda:**
  - o texto guardado e o que o motor analisa continuam completos;
  - "Você colou" e "Você escreveu junto" continuam como a pessoa escreveu, porque o texto é dela.

**Consequências.**
- Imagem de ruído nas dimensões máximas sai do Pillow com cerca de 7,6 MB, perto dos 10 MB em
  base64 da API. Se passar, a leitura falha e a pessoa recebe o plano B (422), não um 500.
- Link de outro esquema com IP no lugar do domínio sai só como `[link]`: o extrator acha IP só com
  `http`.

## Adendo — aviso em camadas na página inicial (2026-10-28)

**Contexto.** Perto do campo e do botão havia dois avisos: o do print (Anthropic, EUA, "recorte")
e a linha "a mensagem ou o print é enviado à inteligência artificial da Anthropic", com os 7 dias
para quem está logado. Somados ao cartão "Sem conta…", que repetia Anthropic e 30 dias, eram texto
demais para quem chega com uma mensagem suspeita e quer só colá-la.

**Decisão.** Junto do campo e do botão não fica nada sobre dados ou IA. O aviso fica em camadas:
- **primeira camada**, na seção de explicação da própria home: o cartão "Sem conta, não guardamos
  a sua mensagem" diz que a mensagem ou o print é analisado com apoio de inteligência
  artificial, que sem conta ela não fica no VerifyScan e que na conta fica 7 dias no histórico,
  com o link "Saiba como tratamos seus dados"; e o rodapé, com "Aviso de privacidade";
- **segunda camada**, em `/privacidade`: o envio à Anthropic nos EUA e a transferência
  internacional (LGPD, art. 33), a retenção (30 dias na Anthropic, até 2 anos no que ela marcar
  como violação, 7 dias no histórico) e o aviso de que o print pode mostrar nome, número e foto
  de outras pessoas, com a sugestão de recortar. Nada disso precisou ser acrescentado: já estava lá.

Base: a LGPD, art. 9º, pede informação "clara, adequada e ostensiva". A informação continua na
mesma página da análise, a um passo de rolagem, sem marca e em uma frase; os detalhes ficam a um
toque. Ficam como estavam a etiqueta "Análise com apoio de IA" no resultado, o cartão "Quem decide
são regras" e o passo 3 do "Como funciona", e também a frase depois do resultado ("Esta análise
foi salva no seu histórico por 7 dias…"), que confirma o que acabou de acontecer.

**Consequências.**
- Quem tem conta não lê mais os 7 dias logo antes de enviar, mas na mesma página e, depois, na
  confirmação do resultado. O ADR-0018 apoiava a guarda sem caixa de seleção no aviso "antes de
  enviar"; agora o aviso vem pelo cartão, pelo aviso de privacidade aceito no cadastro e pela
  confirmação. O aviso de privacidade passou a dizer "a página de análise avisa disso" no lugar
  de "avisa antes de enviar".
- A sugestão de recortar o print só aparece em `/privacidade`. Quem não abre a página pode enviar
  o print inteiro, com dados de terceiros que não precisava mandar.

## Adendo — 10/12/2026: o navegador tira os metadados em vez de recusar

**O que mudou.** O item 5 da decisão. O resto do ADR vale como está.

**O que se viu.** No iPhone, a análise por print não funcionava: a imagem era recusada antes de
sair do navegador, com "Não conseguimos tirar os dados escondidos desta imagem, então ela não
foi enviada".

**Causa.** O Safari do iPhone grava um segmento APP1/Exif próprio no JPEG que sai do
canvas. O `temMetadados` achava esse EXIF, e o `prepararImagem` recusava o envio. Esse EXIF é do
encoder, não da foto: os metadados da original já se perdem no canvas, que só carrega pixels.
Recusar, ali, não protegia ninguém e bloqueava o print no aparelho.

**Decisão.** No navegador, o fluxo passa a ter três passos, nesta ordem:

1. **O canvas reencoda** em JPEG 0,9, no mesmo tamanho, como antes.
2. **`semMetadados` limpa** (`frontend/app/_lib/imagem.ts`): remonta o JPEG sem os segmentos
   APP1 a APPF. Ficam o APP0/JFIF, o resto do cabeçalho e tudo a partir do SOS, sem alteração.
3. **`temMetadados` confere** o que sobrou e recusa o envio, com a mesma frase, se ainda houver
   EXIF ou XMP. Ele não mudou: é a rede de segurança da limpeza.

- **Na dúvida, a limpeza não mexe.** O que não é JPEG, ou tem a estrutura quebrada (marcador sem
  `0xFF`, tamanho que estoura o arquivo), volta como veio. A função nunca corrompe a imagem, e
  quem decide se ela pode sair é o passo 3.
- **O tamanho e a miniatura usam os bytes já limpos.** O limite de 5 MB é conferido depois da
  limpeza, e a miniatura mostra a imagem que vai ser enviada, não a que saiu do canvas.

**A garantia de privacidade não mudou.** Continuam duas barreiras. O navegador não envia JPEG
com EXIF ou XMP; a diferença é que agora ele limpa antes de recusar. E o backend reencoda com o
Pillow, numa imagem nova que nasce sem o `info` da original (item 4): é a segunda barreira, e
vale também para quem chama a API direto.

**Consequências.**

- O perfil de cor ICC que o Edge põe no JPEG do canvas é um APP2, e agora sai já no navegador.
  O que chega à Anthropic não muda, porque o backend já o tirava; muda a miniatura, que passa a
  ser mostrada sem o perfil. O efeito na tela não foi conferido.
- A limpeza só remonta JPEG. Se o canvas devolver outro formato com EXIF ou XMP, a recusa
  continua, como antes.
- Testes em `frontend/app/_lib/imagem.test.ts`: o EXIF com GPS e o XMP saem; o JPEG só com JFIF
  sai com os mesmos bytes; nada muda a partir do SOS; PNG, WebP e bytes truncados ou malformados
  passam intactos; e a recusa continua quando sobra metadado.
- **Confirmado no iPhone, em 10/12/2026.** Depois do deploy, o print foi aceito no aparelho e a
  análise foi até o resultado. Os testes automáticos usam um canvas falso e provam só a remoção;
  a causa, quem confirmou foi o teste no aparelho.
