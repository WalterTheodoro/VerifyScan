// A cota diária de IA vista pela tela (fatia 10, ADR-0024). Cada análise com IA vale 1, seja texto
// ou print (adendo de 30/11/2026): a frase fala em "análises", como a pessoa pensa, e o número que
// o backend manda já é o de análises que restam.
//
// Sem imports de valor, para o teste rodar no Node direto (type stripping).

/** A frase depois de uma análise, ou `null` quando o backend não mandou o número. Zero aqui é a
 *  análise que acabou de usar a última unidade: quando a cota já tinha acabado, quem fala é o
 *  aviso da cota (`aviso_sem_ia`), e esta frase não aparece. */
export function fraseDoRestante(restantes: number | null | undefined): string | null {
  if (restantes === null || restantes === undefined) {
    return null;
  }
  if (restantes <= 0) {
    return "Esta foi a última análise com IA de hoje.";
  }
  return restantes === 1
    ? "Resta 1 análise com IA hoje."
    : `Restam ${restantes} análises com IA hoje.`;
}
