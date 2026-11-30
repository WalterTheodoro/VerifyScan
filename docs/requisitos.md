# Requisitos — situação e evidência

A matriz de todos os requisitos do [RFC v1.1](RFC-VerifyScan-v1.1.pdf) (§2.3 e §2.4), mais os
dois que a [errata](errata-rfc-v1.1.md) acrescentou (RF14 e RNF09). Para cada um: o que foi
entregue e onde está a prova. Fechada em 27/11/2026; a linha do RNF02 mudou em 29/11/2026, com
o teste de carga local.

**Como ler a situação:**

| Situação | Quer dizer |
|---|---|
| **Atendido** | implementado como o RFC descreve, com teste |
| **Atendido com desvio** | implementado de outro jeito; o item da errata diz o que mudou e por quê |
| **Parcial** | uma parte foi entregue e outra ficou fora, declarada |
| **Não medido** | o requisito pede um número que ninguém mediu |

**Como ler a evidência:** os caminhos são do repositório. `arquivo::teste` é um teste
automatizado, que roda no CI a cada push. Onde não há teste, está escrito "sem teste
automatizado", com a evidência que existe.

## Requisitos funcionais

| ID | Descrição (RFC) | Situação | Evidência |
|---|---|---|---|
| RF01 | Inserir texto livre descrevendo a situação suspeita | **Atendido** | `POST /api/analises` (`backend/app/api/analises.py`). `backend/tests/test_api_analises.py::test_golpe_de_pix_da_alto_com_os_fatores` e `::test_texto_vazio_e_recusado_com_mensagem_em_portugues`. Tela: `frontend/app/page.tsx` |
| RF02 | Enviar um link ou URL para análise | **Atendido** | O link vai no mesmo campo do texto; não há campo separado. `backend/tests/test_api_analises.py::test_link_sozinho_com_marca_fora_do_oficial_da_medio`. ADR-0022 |
| RF03 | Enviar uma imagem (print) para análise | **Atendido** | `POST /api/analises/imagem`. `backend/tests/test_api_analise_imagem.py::test_print_lido_passa_pelo_mesmo_caminho_do_texto`. No navegador: `frontend/app/_lib/imagem.test.ts` (tamanho, formato, sem metadados). ADR-0023 |
| RF04 | Extrair o texto contido em imagens via OCR | **Atendido com desvio** (errata 19) | A leitura é de um modelo com visão, não de OCR. `backend/tests/test_leitura.py` (10 testes). Medição: `docs/avaliacoes/2026-10-27-prints-teste.md` (20 prints sintéticos: 15 transcritos sem erro, quem mandou cada mensagem certo em 20) |
| RF05 | Identificar e extrair URLs do texto e das imagens | **Atendido** | `backend/tests/test_extrator_urls.py` (18 testes: URL completa, sem protocolo, encurtada, embutida). No print, os links saem da transcrição: `backend/tests/test_api_analise_imagem.py::test_print_lido_passa_pelo_mesmo_caminho_do_texto`. ADR-0009 |
| RF06 | Verificar URLs contra bases de phishing e malware | **Atendido com desvio** (errata 15 e 16) | Implementado, testado e ligado em produção desde 29/11/2026. Só o domínio é consultado. **Em produção:** uma análise com `www.google.com`, em 29/11, saiu sem o aviso de bases indisponíveis, o que só acontece quando as duas chaves valem e as duas bases respondem. É evidência de resposta, não de alerta: um alerta disparado ainda não foi visto em produção, só nos testes, com as bases falsas. No mesmo dia, um link de final `.test` saiu com o aviso (no log: `reputacao_indisponivel`, `virustotal`, `http`); a correção veio no PR #36: nome reservado não é consultado (`backend/tests/test_reputacao.py::test_api_com_link_de_nome_reservado_nao_consulta_nem_avisa`). O arquivo tem 49 testes, entre eles `::test_caminho_query_e_fragmento_nunca_saem_na_requisicao`; `backend/tests/integracao/test_reputacao.py`. ADR-0028, com o adendo de 29/11 |
| RF07 | Analisar padrões heurísticos no texto (urgência, premiação, solicitação de dados, PIX) | **Atendido com desvio** (errata 3 e 23) | `backend/tests/test_analisador_texto.py::test_cada_categoria_dispara_com_seu_padrao`. Pesos e padrões em `backend/app/scoring/regras.yaml`, validados por `backend/tests/test_regras.py`. ADR-0004, ADR-0008 |
| RF08 | Verificar a reputação de domínios via VirusTotal e Google Safe Browsing | **Atendido com desvio** (errata 15 e 16) | A mesma capacidade do RF06, com a mesma evidência, de teste e de produção. `backend/tests/test_reputacao.py::test_virustotal_classifica_pelos_limiares_do_yaml` e `::test_google_aponta_o_host_e_devolve_a_validade` |
| RF09 | Gerar uma pontuação de risco: Baixo, Médio ou Alto | **Atendido** | `backend/tests/test_scoring.py::test_fronteiras_das_faixas` (0–30, 31–60, 61+). Na tela, palavra e ícone, nunca só cor: `frontend/app/_componentes/nivel-risco.test.tsx`. ADR-0010 |
| RF10 | Usar uma LLM para transformar pontuação e fatores numa explicação em linguagem simples | **Atendido com desvio** (errata 13 e 25) | A IA lê a mensagem e escreve o tipo, os sinais e os passos. `backend/tests/test_api_analise_com_ia.py` (14 testes), `backend/tests/test_saida_ia.py` (o que ela escreve é validado e limpo antes da tela). ADR-0020 |
| RF11 | Criar conta e fazer login | **Atendido** | `backend/tests/test_api_autenticacao.py::test_cadastro_eu_logout_eu`; contra o banco real, `backend/tests/integracao/test_api_autenticacao.py`. Trocar senha e excluir a conta: `backend/tests/test_conta.py`. ADR-0013, ADR-0019 |
| RF12 | Armazenar o histórico de análises do usuário autenticado | **Atendido com desvio** (errata 12) | O histórico guarda 7 dias, e o texto só de quem tem conta. `backend/tests/test_historico.py` (19 testes), `backend/tests/integracao/test_historico.py::test_logado_grava_o_texto_e_anonimo_nao`. ADR-0015, ADR-0018 |
| RF13 | A IA recebe só o resultado estruturado, nunca o conteúdo bruto | **Atendido com desvio** (errata 13) | Substituído: a IA lê a mensagem como dado e só pode subir o nível. `backend/tests/test_combinacao.py::test_as_nove_combinacoes`, `backend/tests/test_api_analise_com_ia.py::test_injecao_que_manda_classificar_como_seguro_nao_baixa_o_nivel`. O banco também garante: `backend/tests/integracao/test_analise_com_ia.py::test_banco_garante_que_o_final_e_o_maior`. ADR-0020 |
| RF14 | Colar o conteúdo de um e-mail suspeito para análise (errata 1) | **Parcial** | O e-mail colado é analisado como texto, pelo mesmo caminho. Cabeçalho (SPF, DKIM, Reply-To) e remetente ficaram fora do escopo. **Sem teste automatizado próprio.** Evidência indireta: `backend/tests/test_analisador_texto.py` e `backend/tests/test_extrator_urls.py` valem para qualquer texto colado, e o corpus tem 24 casos com `canal: email` (`corpus/casos/`), medidos pelo `avaliar_corpus` |

## Requisitos não funcionais

| ID | Descrição (RFC) | Situação | Evidência |
|---|---|---|---|
| RNF01 | Tempo de resposta da análise inferior a 30 segundos | **Atendido** (errata 17) | Cada etapa tem um teto que a configuração não deixa subir; somados, o pior caso é ≈ 20,3 s no texto e ≈ 27 s no print. `backend/tests/test_config.py::test_timeout_da_ia_nao_passa_do_orcamento`, `backend/tests/test_api_analise_com_ia.py::test_ia_lenta_responde_com_o_motor`. Medido: 52 análises de texto com IA, a mais lenta em 5,1 s (`docs/avaliacoes/2026-10-27-com-ia-9.md`); em produção, no teste de 27/11/2026, texto em 4,9 s e print em 6,2 s (`docs/diario.md`). ADR-0002 |
| RNF02 | Suportar no mínimo 100 usuários simultâneos sem degradação | **Parcial** (errata 24) | Medido só em máquina local, com a IA desligada e sem as bases de reputação; **a VM de produção não foi medida**. Com 100 usuários simultâneos e 2 000 análises de texto: todas com resposta 200, todas registradas no banco, p95 de 775 ms (com 1 usuário, 14 ms). O critério foi fixado antes de medir. `docs/avaliacoes/2026-11-29-carga.md`. **Sem teste automatizado da carga:** a ferramenta roda fora do CI (`backend/tools/teste_de_carga.py`); o que ela garante antes de medir tem teste, `backend/tests/test_teste_de_carga.py`. ADR-0003 |
| RNF03 | Autenticação segura, com senha criptografada (bcrypt) | **Atendido com desvio** (errata 9 e 10) | Hash Argon2id, e sessão em banco no lugar de JWT. `backend/tests/test_seguranca.py::test_hash_usa_argon2id_com_os_parametros_da_owasp`, `backend/tests/test_api_autenticacao.py::test_cookie_tem_os_atributos_do_adr`, `backend/tests/test_api_limites_login.py`. ADR-0013, ADR-0024 |
| RNF04 | Comunicação entre frontend e backend via HTTPS | **Atendido com desvio** (errata 27) | HTTPS do navegador até o Caddy, com certificado automático e HSTS (`infra/Caddyfile`). Dentro da VM, do Caddy ao backend, HTTP na rede interna. `backend/tests/test_api_autenticacao.py::test_cookie_em_https_leva_o_prefixo_host`. **Sem teste automatizado do HTTPS em si:** conferido no ar em 27/11/2026 (HTTP redireciona com 308, TLS 1.3, HSTS de 1 ano; `docs/diario.md`). ADR-0029 |
| RNF05 | Acessível em dispositivos móveis (design responsivo) | **Atendido** | **Sem teste automatizado.** As telas foram medidas em 320, 375, 390, 640, 768, 1024 e 1280 px durante o desenvolvimento, e os achados corrigidos (`docs/diario.md`, entradas da Fase 8, de 01/10 e 26/10/2026). ADR-0010 |
| RNF06 | As imagens enviadas não devem ser armazenadas após a análise | **Atendido** | A imagem vive só em memória. `backend/tests/test_api_analise_imagem.py::test_a_imagem_nao_toca_o_disco` e `::test_nada_do_print_vai_para_o_log`; `backend/tests/test_imagem.py`. Ela é enviada ao provedor da IA para ser lida (errata 19). ADR-0023 |
| RNF07 | Disponível no mínimo 95% do tempo | **Não medido** (errata 18) | Não há monitor externo. O que mudou: desde 27/11/2026 o serviço roda numa VM que não dorme (`docs/deploy.md`). ADR-0029 |
| RNF08 | Permanecer operacional se a API de LLM estiver indisponível | **Atendido com desvio** (errata 20) | No texto, a resposta sai só do motor: `backend/tests/test_api_analise_com_ia.py::test_falha_da_ia_responde_com_o_motor` e `::test_sem_ia_a_resposta_e_o_plano_b_do_nivel`. No print não há leitura sem a IA: 503 com frase clara, `backend/tests/test_api_analise_imagem.py::test_ia_desligada_responde_503_sem_nivel`. ADR-0020, ADR-0023 |
| RNF09 | Permanecer operacional se as APIs de reputação estiverem indisponíveis (errata 2) | **Atendido** | `backend/tests/test_reputacao.py::test_api_com_as_bases_fora_responde_igual_e_avisa` e `::test_base_lenta_estoura_o_teto_e_a_outra_vale`. Na tela: `frontend/app/_componentes/resultado.test.tsx` ("avisa quando as bases externas não responderam, e só então"). ADR-0003, ADR-0028 |

## Regras de negócio (§2.5)

| Regra (RFC) | Situação | Evidência |
|---|---|---|
| Não autenticados: até 1 análise por sessão | **Atendido com desvio** (errata 21) | Análise livre; o limite é a cota diária de IA. `backend/tests/test_api_analise_cota.py::test_texto_sem_conta_tem_3_com_ia_e_depois_so_o_motor_com_o_aviso` e `::test_cada_ip_tem_a_propria_cota`. ADR-0024 |
| Autenticados: análises ilimitadas e histórico | **Atendido com desvio** (errata 21) | Cota de IA maior (10 análises por dia, contra 3 sem conta) e histórico. `backend/tests/test_api_analise_cota.py::test_conta_e_visitante_no_mesmo_ip_tem_cotas_separadas`, `backend/tests/test_historico.py` |
| O algoritmo roda antes da IA, que recebe só o resultado estruturado | **Atendido com desvio** (errata 13) | O motor roda antes, e o nível dele é o piso. A IA recebe também a mensagem. `backend/tests/test_api_analise_com_ia.py::test_a_ia_recebe_a_mensagem_e_as_pistas_sem_o_endereco` |
| Nenhum conteúdo do usuário é usado para treinar modelos externos | **Atendido** | **Sem teste automatizado:** depende dos termos do provedor, que não usa dados da API para treino. Declarado no aviso de privacidade (`frontend/app/_componentes/aviso-privacidade.tsx`). ADR-0020 |
| Análise sem conteúdo identificável devolve erro informativo | **Atendido** | `backend/tests/test_api_analises.py::test_texto_vazio_e_recusado_com_mensagem_em_portugues` e `::test_texto_so_com_pontuacao_e_recusado`; no print, `backend/tests/test_api_analise_imagem.py::test_print_so_com_mensagens_da_pessoa_e_recusado` |

## Métricas de sucesso (§1.6)

| Métrica (RFC) | Situação | Evidência |
|---|---|---|
| Tempo de resposta < 30 s | **Atendido** | A do RNF01 |
| Precisão > 85% em casos reais | **Atendido no corpus sintético; não atestado em casos reais** (errata 14) | Na divisão de teste (52 casos), motor e IA juntos: precisão 93,3% (28/30; IC 95% de 78,7% a 98,2%) e recall 100% (28/28; IC 95% de 87,9% a 100%). `docs/avaliacoes/2026-10-27-com-ia-9.md`. O corpus é sintético, a medida é de 27/10/2026 (regras na versão 4; hoje, versão 6) e o limite de baixo do intervalo da precisão fica abaixo de 85%. ADR-0005, ADR-0021 |
| 100 usuários simultâneos | **Parcial** (errata 24) | A do RNF02: só em máquina local, sem a IA |
| NPS > 40 | **Não medido** (errata 24) | Não houve pesquisa com usuários |

## Resumo

| | Atendido | Atendido com desvio | Parcial | Não medido |
|---|---|---|---|---|
| Funcionais (14) | 6 | 7 | 1 | 0 |
| Não funcionais (9) | 4 | 3 | 1 | 1 |

O que fica devendo, sem enfeite: o teste de carga do RNF02 fora da máquina local (na VM de
produção, e com os provedores reais ligados), um monitor que meça o RNF07, a
pesquisa de satisfação, a análise do cabeçalho de e-mail e a medição com mensagens reais.
