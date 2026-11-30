# User stories

As histórias de usuário do VerifyScan, agrupadas nos três fluxos de negócio (análise de texto e
link, análise de print, conta e histórico) e nas funções de apoio. Cada uma traz os critérios de
aceitação e o teste automatizado que a cobre. Os requisitos de onde vêm estão em
[`requisitos.md`](requisitos.md).

**Quem são as pessoas.** As três personas são as do RFC (§2.1):

- **Dona Maria, 67 anos**, aposentada. Usa o WhatsApp todo dia e recebe cobrança, promoção e
  pedido de PIX de quem não conhece. Não quer perder dinheiro nem passar vergonha.
- **Carlos, 34 anos**, analista de RH. Já recebeu e-mail se passando pelo banco. Quer conferir
  um link depressa, sem interpretar resultado técnico.
- **João, 45 anos**, dono de uma loja pequena. Já caiu em fraude de fornecedor e recebe proposta
  por e-mail e WhatsApp.

A quarta é **quem mantém o sistema** (o autor), nas histórias de operação.

**Como ler o teste.** `arquivo::teste` é um teste do repositório, que roda no CI. Nos testes do
frontend, o que vem depois de `::` é a frase do teste. Onde está escrito "sem teste
automatizado", a história foi conferida à mão, e o texto diz como.

---

## Fluxo 1 — Análise de texto e de link

### US-01 — Analisar uma mensagem colada

**Como** Dona Maria, **quero** colar a mensagem que recebi e ver se ela parece golpe, **para**
decidir o que fazer antes de responder ou pagar.

Critérios de aceitação:

- Colo o texto num campo só e envio; não preciso de conta.
- Recebo um nível, baixo, médio ou alto, dito com palavra e ícone, nunca só com cor.
- Recebo os motivos em português simples. Nenhum motivo repete trecho da minha mensagem.
- Recebo o que fazer em seguida.
- Texto vazio, só com pontuação ou com mais de 5 000 caracteres é recusado com uma frase que
  diz o que corrigir.

Testes: `backend/tests/test_api_analises.py::test_golpe_de_pix_da_alto_com_os_fatores`,
`::test_fator_nao_expoe_trecho_da_mensagem`, `::test_texto_vazio_e_recusado_com_mensagem_em_portugues`,
`::test_texto_acima_do_limite_e_recusado`;
`frontend/app/_componentes/nivel-risco.test.tsx::cada nível tem um ícone diferente: check, alerta e x`.
Requisitos: RF01, RF07, RF09.

### US-02 — Conferir um link sem abrir

**Como** Carlos, **quero** colar um link suspeito e saber o que há de estranho nele, **para**
não precisar clicar nem abrir outro site para descobrir.

Critérios de aceitação:

- O link vai no mesmo campo da mensagem, sozinho ou no meio do texto.
- O sistema nunca abre o link. Os sinais saem só do endereço: nome de empresa fora do site
  oficial, letra trocada, link encurtado, entre outros.
- A tela mostra só o nome do site, como texto. O link inteiro nunca aparece nem vira clicável.
- O nome do site é procurado em duas listas de sites perigosos (Google Safe Browsing e
  VirusTotal). Só o nome do site é enviado a elas, nunca o resto do link.
- Se as listas não puderem ser consultadas, o resultado sai mesmo assim e avisa.
- Um site que não está nas listas não é apresentado como seguro.

Testes: `backend/tests/test_api_analises.py::test_link_sozinho_com_marca_fora_do_oficial_da_medio`,
`::test_resposta_nunca_traz_o_link_inteiro`;
`backend/tests/test_reputacao.py::test_caminho_query_e_fragmento_nunca_saem_na_requisicao`,
`::test_api_com_as_bases_fora_responde_igual_e_avisa`,
`::test_dominio_limpo_nas_bases_nao_baixa_nem_muda_nada`;
`backend/tests/test_analisador_dominios.py::test_descrever_link_sem_sinal_nao_diz_que_e_seguro`;
`frontend/app/_componentes/resultado.test.tsx::avisa quando as bases externas não responderam, e só então`.
Requisitos: RF02, RF05, RF06, RF08, RNF09.

### US-03 — Entender o porquê

**Como** Dona Maria, **quero** uma explicação que eu entenda, **para** saber por que a mensagem
é suspeita e reconhecer a próxima.

Critérios de aceitação:

- A explicação diz que tipo de mensagem é, quais os sinais e quais os próximos passos.
- A explicação pode subir o nível que as regras deram, e nunca baixar. Uma mensagem que mande o
  sistema classificá-la como segura não consegue.
- O texto da explicação chega à tela sem link, e-mail nem telefone.
- Se a IA não responder, recebo o nível das regras com uma orientação fixa. A análise não
  falha por causa da IA.

Testes: `backend/tests/test_api_analise_com_ia.py::test_ia_sobe_o_nivel_que_o_motor_deixou_em_baixo`,
`::test_motor_medio_e_ia_baixo_fica_medio`,
`::test_injecao_que_manda_classificar_como_seguro_nao_baixa_o_nivel`,
`::test_o_link_que_a_ia_repetir_nao_chega_a_tela`, `::test_falha_da_ia_responde_com_o_motor`;
`backend/tests/test_combinacao.py::test_as_nove_combinacoes`.
Requisitos: RF10, RF13, RNF08.

### US-04 — Conferir um e-mail

**Como** João, **quero** colar o conteúdo de um e-mail que recebi, **para** saber se a proposta
ou a cobrança é confiável.

Critérios de aceitação:

- Colo o corpo do e-mail no mesmo campo, e ele é analisado como qualquer outra mensagem: texto,
  links e explicação.
- **Fora do escopo:** o cabeçalho do e-mail (SPF, DKIM, Reply-To) e o endereço do remetente não
  são analisados (errata, item 1).

Testes: **sem teste automatizado próprio.** Evidência indireta: os testes de US-01 e US-02
valem para qualquer texto colado, e o corpus tem 24 casos com `canal: email`
(`corpus/casos/`), medidos pelo `avaliar_corpus`.
Requisitos: RF14 (parcial).

---

## Fluxo 2 — Análise de print

### US-05 — Enviar o print da conversa

**Como** Dona Maria, **quero** mandar o print da conversa em vez de digitar, **para** não ter
de copiar a mensagem à mão.

Critérios de aceitação:

- Posso escolher o arquivo, colar com Ctrl+V ou soltar a imagem na página.
- Aceita PNG, JPEG e WebP de até 5 MB. O que não serve é recusado antes do envio, com a razão.
- A tela mostra "O que lemos no print", para eu conferir se a leitura está certa.
- O resultado segue o mesmo caminho do texto: nível, motivos e o que fazer.

Testes: `backend/tests/test_api_analise_imagem.py::test_print_lido_passa_pelo_mesmo_caminho_do_texto`,
`::test_a_tela_recebe_a_transcricao_sem_link_telefone_nem_email`,
`::test_o_que_nao_e_imagem_valida_recebe_422_em_portugues`;
`frontend/app/_lib/imagem.test.ts::prepararImagem recusa o que não é PNG, JPEG nem WebP`,
`::arquivo acima do limite é recusado antes de abrir, com o limite na frase`.
Requisitos: RF03, RF04, RF05.

### US-06 — O print não fica guardado

**Como** qualquer pessoa, **quero** que a imagem que mandei não seja guardada, **para** não
deixar no sistema uma conversa que pode ter dado meu e de outra pessoa.

Critérios de aceitação:

- A imagem vive só na memória, durante a análise. Não vai para disco, banco nem log.
- Antes de sair do navegador, a imagem é refeita sem os metadados (localização, aparelho).
- Do print, fica só o texto lido, e só para quem tem conta, por 7 dias.

Testes: `backend/tests/test_api_analise_imagem.py::test_a_imagem_nao_toca_o_disco`,
`::test_nada_do_print_vai_para_o_log`;
`frontend/app/_lib/imagem.test.ts::prepararImagem reduz ao tamanho da Anthropic e devolve o JPEG sem metadados`;
`backend/tests/test_registro_analise.py::test_transcricao_do_print_entra_com_dono`.
Requisitos: RNF06.

### US-07 — Saber o que fazer quando o print não pode ser lido

**Como** Dona Maria, **quero** uma frase clara quando o print não puder ser lido, **para** não
ficar sem resposta nem receber um resultado inventado.

Critérios de aceitação:

- Se a leitura de prints está fora do ar, a tela diz isso e manda colar o texto.
- Se a imagem não tem uma conversa legível, a tela diz isso e pede outro print ou o texto.
- Se as análises com IA do dia acabaram, a tela diz e lembra que o texto ainda pode ser analisado.
- Em nenhum desses casos aparece nível de risco.

Testes: `backend/tests/test_api_analise_imagem.py::test_ia_desligada_responde_503_sem_nivel`,
`::test_leitura_que_falha_responde_sem_nivel`;
`backend/tests/test_api_analise_cota.py::test_print_gasta_1_como_o_texto_e_sem_cota_e_recusado_com_429`;
`frontend/app/_lib/falha-da-analise.test.ts::429 da cota no print e 503 da leitura mostram a frase do backend (ADR-0024)`.
Requisitos: RNF08 (errata, item 20).

### US-08 — O que eu escrevi não conta contra mim

**Como** Dona Maria, **quero** que só a mensagem que recebi seja julgada, **para** uma resposta
minha na conversa não virar sinal de golpe.

Critérios de aceitação:

- A leitura separa o que eu recebi do que eu escrevi.
- As regras analisam só o que eu recebi. O que eu escrevi serve de contexto para a explicação.
- O contexto do print (quem mandou está nos contatos, é a primeira mensagem) pode subir o
  nível, e nunca baixar.

Testes: `backend/tests/test_api_analise_imagem.py::test_pix_pedido_pela_pessoa_nao_pontua_contra_ela`,
`::test_contexto_favoravel_e_ia_baixo_nao_baixam_o_motor_medio`,
`::test_contexto_de_risco_deixa_a_ia_subir`.
Requisitos: RF04, RF13.

---

## Fluxo 3 — Conta e histórico

### US-09 — Criar conta e entrar

**Como** Carlos, **quero** criar uma conta e entrar com e-mail e senha, **para** guardar as
análises que fiz.

Critérios de aceitação:

- Crio a conta com nome, e-mail e senha, e já saio logado.
- Entro e saio. Depois de sair, a sessão antiga não vale mais.
- Senha ou e-mail errado dão a mesma mensagem: ela não revela se o e-mail tem conta.
- Depois de 10 senhas erradas, a conta fica bloqueada por um tempo, mesmo com a senha certa.
- A senha é guardada só como hash; a sessão fica num cookie que o JavaScript não lê.

Testes: `backend/tests/test_api_autenticacao.py::test_cadastro_eu_logout_eu`,
`::test_login_errado_da_401_com_a_mesma_mensagem`, `::test_cookie_antigo_nao_vale_depois_do_logout`,
`::test_cookie_tem_os_atributos_do_adr`;
`backend/tests/test_api_limites_login.py::test_dez_senhas_erradas_bloqueiam_a_conta_mesmo_com_a_senha_certa`;
`backend/tests/test_seguranca.py::test_hash_usa_argon2id_com_os_parametros_da_owasp`.
Requisitos: RF11, RNF03.

### US-10 — Rever as análises dos últimos dias

**Como** João, **quero** ver as análises que fiz nos últimos dias, **para** lembrar o que já
conferi e mostrar a quem trabalha comigo.

Critérios de aceitação:

- Vejo só as minhas análises, dos últimos 7 dias, com a mensagem, o nível e a explicação.
- Antes de enviar, logado, sou avisado de que a mensagem será guardada.
- Depois de 7 dias, a mensagem e a explicação são apagadas e a análise deixa de ser minha.
- Sem conta, nada da mensagem é guardado.

Testes: `backend/tests/test_historico.py::test_lista_as_da_conta_no_formato_do_contrato`,
`::test_a_janela_segue_historico_dias`,
`::test_desvinculacao_apaga_texto_e_explicacao_e_guarda_o_nivel`;
`backend/tests/integracao/test_historico.py::test_lista_so_as_da_conta_e_so_dentro_da_janela`,
`::test_logado_grava_o_texto_e_anonimo_nao`.
Requisitos: RF12 (errata, item 12).

### US-11 — Apagar o que eu guardei

**Como** João, **quero** apagar uma análise ou o histórico inteiro, **para** não deixar guardada
uma mensagem que não quero mais lá.

Critérios de aceitação:

- Apago uma análise e ela some na hora.
- Apago todas de uma vez.
- Não consigo apagar nem descobrir a análise de outra pessoa: a resposta é a mesma de uma que
  não existe.

Testes: `backend/tests/test_historico.py::test_apagar_uma_da_204_e_ela_some`,
`::test_apagar_o_que_nao_e_seu_da_o_mesmo_404`, `::test_apagar_todas_so_apaga_as_da_conta`;
`backend/tests/integracao/test_historico.py::test_dona_apaga_uma_e_outra_pessoa_recebe_404`.
Requisitos: RF12.

### US-12 — Trocar a senha e excluir a conta

**Como** Carlos, **quero** trocar a senha e poder excluir a conta com tudo o que é meu,
**para** ter controle sobre os meus dados.

Critérios de aceitação:

- Troco a senha informando a atual. As outras sessões caem; a que estou usando continua.
- Excluo a conta informando a senha. Somem a conta, as sessões e as análises ligadas a ela.
- Com a senha errada, nada muda.

Testes: `backend/tests/test_conta.py::test_trocar_senha_derruba_as_outras_sessoes_e_mantem_esta`,
`::test_excluir_com_a_senha_certa_apaga_a_conta_e_limpa_o_cookie`,
`::test_excluir_com_a_senha_errada_da_400_e_nada_some`;
`backend/tests/integracao/test_historico.py::test_apagar_a_conta_apaga_as_analises_vinculadas`.
Requisitos: RF11; LGPD (RFC §7.1).

---

## Funções de apoio

### US-13 — Usar sem conta e saber quanto resta

**Como** Dona Maria, **quero** usar o site sem me cadastrar, **para** conferir uma mensagem na
hora em que ela chega.

Critérios de aceitação:

- Analiso sem conta, quantas vezes quiser.
- A explicação por IA tem cota diária: 3 análises sem conta, 10 com conta; texto e print contam
  igual. A tela diz quantas restam.
- Acabada a cota, o texto continua sendo analisado pelas regras, com um aviso que explica.
- A cota de um visitante não muda com o uso de outro.

Testes: `backend/tests/test_api_analise_cota.py::test_texto_sem_conta_tem_3_com_ia_e_depois_so_o_motor_com_o_aviso`,
`::test_cada_ip_tem_a_propria_cota`, `::test_conta_e_visitante_no_mesmo_ip_tem_cotas_separadas`;
`frontend/app/_lib/cota.test.ts::plural e singular`.
Requisitos: regras de negócio da §2.5 (errata, item 21).

### US-14 — Saber o que é feito com os meus dados

**Como** qualquer pessoa, **quero** ler, em linguagem simples, o que o site guarda e para onde
manda, **para** decidir se uso e se crio conta.

Critérios de aceitação:

- Há uma página pública de privacidade, alcançável do rodapé e do cadastro.
- Ela diz o que é guardado e por quanto tempo, o que vai para outras empresas e em que país
  ficam os dados.
- O endereço IP de quem usa nunca é gravado nem aparece em log.
- Logs, métricas e avisos de erro levam só dados técnicos: nunca a mensagem, o print, o link,
  o e-mail ou a senha.

Testes: `frontend/app/_componentes/aviso-privacidade.test.tsx::na Azure, diz que a conta e o histórico ficam no Chile e o que isso significa`;
`backend/tests/test_privacidade_ip.py::test_o_ip_nao_aparece_em_nenhum_log`;
`backend/tests/test_privacidade_observabilidade.py::test_analise_de_texto_nao_vaza`,
`::test_analise_de_print_nao_vaza`, `::test_conta_e_login_nao_vazam`.
Requisitos: RNF06; LGPD (RFC §7.1; errata, item 28).

### US-15 — Publicar uma versão sem derrubar o site

**Como** quem mantém o sistema, **quero** que a versão aprovada nos testes vá para o ar
sozinha, **para** publicar sem acesso manual ao servidor.

Critérios de aceitação:

- Só o que passou no CI na `master` é publicado.
- Se a versão nova não responder, o servidor volta sozinho para a anterior.
- O servidor não tem SSH, e nenhum segredo aparece na saída do deploy.
- Faltando um segredo obrigatório, o deploy é recusado antes de tocar em qualquer coisa.

Testes: `infra/vm/tests/test_deploy.py::test_falhou_volta_sozinho_para_a_versao_anterior`,
`::test_o_ssh_e_desligado_a_cada_deploy`,
`::test_segredo_nunca_vai_para_a_linha_de_comando_nem_para_a_saida`,
`::test_falta_segredo_obrigatorio_recusa_antes_do_docker`. No ar: `docs/deploy.md`.
Requisitos: RNF07 (o que o sustenta; errata, item 18).

### US-16 — Não perder os dados

**Como** quem mantém o sistema, **quero** uma cópia diária do banco e um jeito testado de
restaurá-la, **para** que a queda do servidor custe no máximo um dia de dados.

Critérios de aceitação:

- Todo dia é feita uma cópia, guardada fora do servidor por 7 dias.
- Se a cópia falhar, chega um aviso, sem a mensagem de erro do banco.
- A restauração para o site, repõe a cópia, religa o site e mostra quantas linhas voltaram.

Testes: `infra/vm/tests/test_backup.py::test_backup_apaga_o_que_tem_7_dias_ou_mais_e_so_isso`,
`::test_backup_que_falha_avisa_com_o_motivo_resumido`,
`::test_restaurar_para_o_site_antes_e_o_religa_depois`,
`::test_restaurar_mostra_as_contagens_e_a_versao_do_alembic`. No ar: restauração feita em
27/11/2026, com o site fora por cerca de 5 segundos (`docs/deploy.md`).
Requisitos: RNF07.

### US-17 — Investigar um problema sem ver dado de ninguém

**Como** quem mantém o sistema, **quero** seguir uma requisição pelos logs e ver os erros,
**para** achar a causa de um problema sem ler a mensagem de quem usou.

Critérios de aceitação:

- Toda resposta traz um identificador, e todas as linhas de log daquela requisição o repetem.
- De um erro saem o tipo e a pilha, nunca a mensagem dele.
- As métricas só saem com um token, e os logs do servidor são lidos sem SSH.

Testes: `backend/tests/test_logs.py::test_o_request_id_vem_do_contexto`,
`::test_excecao_sai_com_tipo_e_pilha_sem_a_mensagem`;
`backend/tests/test_metricas.py::test_token_errado_responde_401`;
`infra/vm/tests/test_logs.py::test_com_filtro_so_saem_as_linhas_que_o_contem`.
Guia: `docs/observabilidade.md`.

### US-18 — Saber se as regras estão acertando

**Como** autor do trabalho, **quero** medir as regras e a IA contra mensagens rotuladas,
**para** afirmar precisão e recall com número, e não com impressão.

Critérios de aceitação:

- Há um conjunto de mensagens rotuladas, dividido uma vez só em calibração e teste.
- Um comando mede precisão e recall, com intervalo de confiança, e grava um relatório datado.
- O CI reprova uma mudança que piore as regras na calibração.
- Os casos de teste não são usados para ajustar regra nem prompt.

Testes: `backend/tests/test_avaliar_corpus.py` (18 testes),
`backend/tests/test_sortear_divisao.py`, `backend/tests/test_corpus.py`. Relatórios em
`docs/avaliacoes/`.
Requisitos: KPI de precisão (RFC §1.6; errata, item 14).
