// @vitest-environment jsdom
// O histórico (RF12): cada botão "Apagar" tem um nome acessível só dele. Quem usa leitor de tela
// ou comando de voz escolhe o botão pelo nome, e duas análises do mesmo minuto não podem ter o
// mesmo.
//
//   npm test

import assert from "node:assert/strict";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, test, vi } from "vitest";

import type { AnaliseDoHistorico } from "../../_lib/historico";
import { lerComRepeticao } from "../../_lib/servidor";
import { ListaDoHistorico } from "./lista";

// Só a rede é falsa: a lista, a carga e as datas são as de verdade.
vi.mock("../../_lib/servidor", () => ({ enviarUmaVez: vi.fn(), lerComRepeticao: vi.fn() }));
// A carga importa o prazo do aviso de `use-envio-conta`, que importa o roteador do Next.
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }) }));

afterEach(cleanup);

function analise(id: string, created_at: string): AnaliseDoHistorico {
  return {
    id,
    created_at,
    nivel_risco: "ALTO",
    score_risco: 70,
    fatores: [{ categoria: "urgencia", descricao: "A mensagem cria urgência.", peso: 20 }],
    texto: "Seu pacote foi retido. Pague a taxa hoje.",
  };
}

function responderCom(analises: AnaliseDoHistorico[]) {
  vi.mocked(lerComRepeticao).mockResolvedValue({
    doBackend: true,
    status: 200,
    corpo: { dias: 7, analises },
  });
}

test("duas análises do mesmo minuto: cada botão Apagar tem o próprio nome", async () => {
  // 17:24:05 e 17:24:41 em São Paulo, com a mesma mensagem e o mesmo nível.
  responderCom([
    analise("a", "2026-11-29T20:24:41Z"),
    analise("b", "2026-11-29T20:24:05Z"),
  ]);
  render(<ListaDoHistorico />);

  const botoes = await screen.findAllByRole("button", { name: /^Apagar a análise de / });

  assert.deepEqual(
    botoes.map((botao) => botao.getAttribute("aria-label")),
    [
      "Apagar a análise de 29/11/2026 às 17:24:41",
      "Apagar a análise de 29/11/2026 às 17:24:05",
    ],
  );
});

test("o nome acessível começa pelo texto visível do botão (WCAG 2.5.3)", async () => {
  responderCom([analise("a", "2026-11-29T20:24:41Z")]);
  render(<ListaDoHistorico />);

  const botao = await screen.findByRole("button", { name: /^Apagar a análise de / });

  assert.equal(botao.textContent, "Apagar");
  assert.ok(botao.getAttribute("aria-label")?.startsWith("Apagar"));
});

test("na tela, a hora continua sem os segundos", async () => {
  responderCom([analise("a", "2026-11-29T20:24:41Z")]);
  render(<ListaDoHistorico />);

  assert.ok(await screen.findByText("29/11/2026 às 17:24"));
});
