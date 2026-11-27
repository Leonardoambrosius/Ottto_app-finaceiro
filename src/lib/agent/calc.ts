/**
 * Calculadora segura para o agente: só números, + - * / ^ %, parênteses.
 * Nada de eval(): um analisador recursivo simples.
 */
export function calculate(expression: string): number {
  const src = expression.replace(/\s+/g, "");
  if (!src || src.length > 200) throw new Error("expressão vazia ou longa demais");
  let i = 0;

  const peek = () => src[i];
  const eat = (c: string) => {
    if (src[i] !== c) throw new Error(`esperava "${c}" na posição ${i + 1}`);
    i++;
  };

  function number(): number {
    const m = /^\d+(\.\d+)?/.exec(src.slice(i));
    if (!m) throw new Error(`número inválido na posição ${i + 1}`);
    i += m[0].length;
    return Number(m[0]);
  }

  function atom(): number {
    if (peek() === "(") {
      eat("(");
      const v = sum();
      eat(")");
      return v;
    }
    if (peek() === "-") {
      i++;
      return -atom();
    }
    return number();
  }

  function power(): number {
    const base = atom();
    if (peek() === "^") {
      i++;
      return base ** power();
    }
    return base;
  }

  function product(): number {
    let v = power();
    while (peek() === "*" || peek() === "/" || peek() === "%") {
      const op = src[i++];
      const r = power();
      if ((op === "/" || op === "%") && r === 0) throw new Error("divisão por zero");
      v = op === "*" ? v * r : op === "/" ? v / r : v % r;
    }
    return v;
  }

  function sum(): number {
    let v = product();
    while (peek() === "+" || peek() === "-") {
      const op = src[i++];
      const r = product();
      v = op === "+" ? v + r : v - r;
    }
    return v;
  }

  const result = sum();
  if (i !== src.length) throw new Error(`caractere inesperado "${src[i]}" na posição ${i + 1}`);
  if (!Number.isFinite(result)) throw new Error("resultado inválido");
  return Math.round(result * 1e6) / 1e6;
}
