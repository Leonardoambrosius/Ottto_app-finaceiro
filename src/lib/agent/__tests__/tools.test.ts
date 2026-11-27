import { beforeEach, describe, expect, it } from "vitest";
import { MemoryStore } from "../../store/memory";
import { SAMPLE_PROFILE, sampleTransactions } from "../../store/sample";
import { calculate } from "../calc";
import { API_TOOLS, runTool } from "../tools";

const today = "2026-11-27";
let store: MemoryStore;
const run = (name: string, input: unknown) => runTool(name, input, { store, today });

beforeEach(async () => {
  store = new MemoryStore();
  await store.updateProfile(SAMPLE_PROFILE);
  await store.addTransactions(sampleTransactions(today));
});

describe("esquemas enviados à API", () => {
  it("são estritos e sem listas de tipos", () => {
    for (const t of API_TOOLS) {
      expect(t.strict).toBe(true);
      const json = JSON.stringify(t.input_schema);
      expect(json).not.toContain('"$schema"');
      expect(json).not.toMatch(/"type":\[/);
      expect(t.input_schema).toMatchObject({ type: "object", additionalProperties: false });
    }
    expect(API_TOOLS.map((t) => t.name)).toEqual([
      "registrar_lancamento", "buscar_lancamentos", "resumo_financeiro", "projetar_mes",
      "calcular", "atualizar_perfil", "apagar_lancamento", "memoria", "mostrar_cartao",
    ]);
  });
});

describe("registrar_lancamento", () => {
  const item = { tipo: "gasto", valor_reais: 32, categoria: "Transporte", descricao: "Uber", forma_pagamento: "pix", data: "2026-11-26" };

  it("grava vários itens e devolve o limite atualizado", async () => {
    const before = (await store.listTransactions()).length;
    const r = await run("registrar_lancamento", { lancamentos: [item, { ...item, valor_reais: 58, categoria: "Restaurantes e delivery", descricao: "iFood", data: today }] });
    expect(r.isError).toBe(false);
    expect((await store.listTransactions()).length).toBe(before + 2);
    expect(r.output).toMatchObject({ registrados: [{ valor: "R$ 32" }, { valor: "R$ 58" }], mes_atual: { limite: "R$ 5.000" } });
  });

  it("recusa data futura, valor inválido e categoria trocada", async () => {
    expect((await run("registrar_lancamento", { lancamentos: [{ ...item, data: "2026-12-01" }] })).output).toMatch(/futuro/);
    expect((await run("registrar_lancamento", { lancamentos: [{ ...item, valor_reais: -5 }] })).isError).toBe(true);
    expect((await run("registrar_lancamento", { lancamentos: [{ ...item, categoria: "Salário" }] })).output).toMatch(/não combina/);
  });

  it("recusa entrada fora do esquema", async () => {
    const r = await run("registrar_lancamento", { lancamentos: [{ ...item, categoria: "Inventada" }] });
    expect(r.isError).toBe(true);
    expect(r.output).toMatch(/Entrada inválida/);
  });
});

describe("consultas", () => {
  it("busca por texto e soma", async () => {
    const r = await run("buscar_lancamentos", { data_inicio: "2026-11-01", data_fim: today, tipo: "gasto", categoria: null, texto: "netflix", max_itens: 10 });
    expect(r.output).toMatchObject({ encontrados: 1, soma_gastos: "R$ 44,90" });
  });

  it("resumo traz categorias ordenadas e maior gasto", async () => {
    const r = await run("resumo_financeiro", { data_inicio: "2026-10-01", data_fim: "2026-10-31" });
    const o = r.output as { gastos_por_categoria: { nome: string; valor_reais: number }[]; maior_gasto: { descricao: string } };
    const values = o.gastos_por_categoria.map((c) => c.valor_reais);
    expect(values).toEqual([...values].sort((a, b) => b - a));
    expect(o.maior_gasto.descricao).toBe("Aluguel");
  });

  it("projeção considera gasto extra", async () => {
    const a = (await run("projetar_mes", { gasto_extra_reais: null })).output as { projecao_fim_do_mes: string };
    const b = (await run("projetar_mes", { gasto_extra_reais: 300 })).output as { projecao_fim_do_mes: string; simulacao_gasto_extra: string };
    expect(b.simulacao_gasto_extra).toBe("R$ 300");
    expect(a.projecao_fim_do_mes).not.toBe(b.projecao_fim_do_mes);
  });

  it("o mês passado tem mais gastos que o atual até o mesmo dia (dados de exemplo)", async () => {
    const o = (await run("projetar_mes", { gasto_extra_reais: null })).output as { gasto_ate_hoje: string; mes_passado_ate_o_mesmo_dia: string };
    const n = (s: string) => Number(s.replace(/[R$\s.]/g, "").replace(",", "."));
    expect(n(o.mes_passado_ate_o_mesmo_dia)).toBeGreaterThan(n(o.gasto_ate_hoje));
  });
});

describe("ações com cuidado", () => {
  it("apagar exige confirmação", async () => {
    const [t] = await store.listTransactions({ limit: 1 });
    expect((await run("apagar_lancamento", { id: t.id, confirmado_pelo_usuario: false })).output).toMatch(/bloqueada/);
    expect(await store.listTransactions()).toContainEqual(t);
    expect((await run("apagar_lancamento", { id: t.id, confirmado_pelo_usuario: true })).isError).toBe(false);
    expect(await store.listTransactions()).not.toContainEqual(t);
  });

  it("memória salva e esquece", async () => {
    await run("memoria", { acao: "salvar", fato: "Padaria conta como Mercado e comida" });
    expect((await store.getProfile()).memories).toEqual(["Padaria conta como Mercado e comida"]);
    await run("memoria", { acao: "esquecer", fato: "padaria" });
    expect((await store.getProfile()).memories).toEqual([]);
  });

  it("atualiza limite e meta", async () => {
    const r = await run("atualizar_perfil", { limite_mensal_reais: 3000, meta_nome: null, meta_valor_reais: null, meta_guardado_reais: 9900 });
    expect(r.output).toMatchObject({ limite_mensal: "R$ 3.000", meta_guardado: "R$ 9.900" });
  });

  it("ferramenta desconhecida vira erro para o agente", async () => {
    expect(await run("hackear", {})).toEqual({ output: "Ferramenta desconhecida: hackear", isError: true });
  });
});

describe("calcular", () => {
  it.each([
    ["(15000-9300)/600", 9.5],
    ["2+3*4", 14],
    ["2^10", 1024],
    ["-(3-5)*2", 4],
    ["4500*0.8", 3600],
  ])("%s = %d", (e, v) => expect(calculate(e)).toBe(v));

  it.each(["", "2+", "1/0", "alert(1)", "2**3", "process.exit()"])("rejeita %j", (e) => {
    expect(() => calculate(e)).toThrow();
  });
});
