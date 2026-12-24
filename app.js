// Site estatico: lê dados/tratados/AAAA/*.csv e desenha graficos SVG. Sem dependencias.
"use strict";

const MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];
const CORES = { empenhado: "#2b6cb0", liquidado: "#dd8b2b", pago: "#2f8f5b",
                previsao_inicial: "#9aa5b1", previsao_atualizada: "#8a4fbf", arrecadado: "#2b6cb0" };
const NS = "http://www.w3.org/2000/svg";
const $ = (id) => document.getElementById(id);

// ---------- utilitarios ----------
function parseCsv(texto) {
  // CSV simples com aspas ("a,b") — suficiente para os arquivos gerados pelo script.
  const linhas = [];
  let campo = "", linha = [], aspas = false;
  for (let i = 0; i < texto.length; i++) {
    const c = texto[i];
    if (aspas) {
      if (c === '"' && texto[i + 1] === '"') { campo += '"'; i++; }
      else if (c === '"') aspas = false;
      else campo += c;
    } else if (c === '"') aspas = true;
    else if (c === ",") { linha.push(campo); campo = ""; }
    else if (c === "\n") { linha.push(campo); linhas.push(linha); linha = []; campo = ""; }
    else if (c !== "\r") campo += c;
  }
  if (campo !== "" || linha.length) { linha.push(campo); linhas.push(linha); }
  const [cab, ...resto] = linhas;
  return resto.filter((l) => l.length === cab.length)
    .map((l) => Object.fromEntries(cab.map((k, i) => [k, l[i]])));
}

async function carregaCsv(caminho) {
  const r = await fetch(caminho);
  if (!r.ok) return null;                       // arquivo ausente: o grafico mostra aviso
  return parseCsv(await r.text());
}

const milhoes = (v) => (v / 1e6).toLocaleString("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
const reais = (v) => v.toLocaleString("pt-BR", { style: "currency", currency: "BRL" });

function el(nome, attrs = {}, texto) {
  const e = document.createElementNS(NS, nome);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  if (texto !== undefined) e.textContent = texto;
  return e;
}

function legenda(idEl, series) {
  $(idEl).innerHTML = series
    .map((s) => `<span><i style="background:${s.cor}"></i>${s.nome}</span>`).join("");
}

// Grafico de barras agrupadas + linhas horizontais opcionais.
// categorias: ["jan", ...]; series: [{nome, cor, valores:[...]}]; linhas: [{nome, cor, valor}]
function graficoBarras(idEl, categorias, series, linhas = []) {
  const alvo = $(idEl);
  alvo.innerHTML = "";
  const todos = series.flatMap((s) => s.valores).concat(linhas.map((l) => l.valor));
  const max = Math.max(...todos, 1);
  const W = 960, H = 330, m = { t: 24, r: 12, b: 28, l: 64 };
  const iw = W - m.l - m.r, ih = H - m.t - m.b;
  const passo = nice(max / 5);
  const topo = Math.ceil(max / passo) * passo;
  const y = (v) => m.t + ih - (v / topo) * ih;
  const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, role: "img" });
  for (let v = 0; v <= topo + 1e-9; v += passo) {
    svg.append(el("line", { x1: m.l, x2: W - m.r, y1: y(v), y2: y(v), stroke: "#e6e9ed" }));
    svg.append(el("text", { x: m.l - 6, y: y(v) + 4, "text-anchor": "end" }, milhoes(v)));
  }
  svg.append(el("text", { x: 4, y: 10 }, "R$ milhões"));
  const gw = iw / categorias.length;
  const bw = Math.min(26, (gw * 0.8) / series.length);
  categorias.forEach((cat, i) => {
    const x0 = m.l + i * gw + (gw - bw * series.length) / 2;
    series.forEach((s, j) => {
      const v = s.valores[i] || 0;
      const r = el("rect", { x: x0 + j * bw, y: y(Math.max(v, 0)), width: bw - 1,
                             height: Math.max(0, y(0) - y(Math.max(v, 0))), fill: s.cor });
      r.append(el("title", {}, `${cat} · ${s.nome}: ${reais(v)}`));
      svg.append(r);
    });
    svg.append(el("text", { x: m.l + i * gw + gw / 2, y: H - 8, "text-anchor": "middle" }, cat));
  });
  linhas.forEach((l) => {
    const ln = el("line", { x1: m.l, x2: W - m.r, y1: y(l.valor), y2: y(l.valor),
                            stroke: l.cor, "stroke-width": 2, "stroke-dasharray": "6 4" });
    ln.append(el("title", {}, `${l.nome}: ${reais(l.valor)}`));
    svg.append(ln);
  });
  alvo.append(svg);
}

function nice(x) {
  const p = Math.pow(10, Math.floor(Math.log10(x || 1)));
  const f = x / p;
  return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10) * p;
}

function tabela(idEl, cab, linhas) {
  $(idEl).innerHTML = "<table><thead><tr>" + cab.map((c) => `<th>${c}</th>`).join("") +
    "</tr></thead><tbody>" +
    linhas.map((l) => "<tr>" + l.map((c) => `<td>${c}</td>`).join("") + "</tr>").join("") +
    "</tbody></table>";
}

function aviso(idGrafico, msg) {
  $(idGrafico).innerHTML = `<p class="aviso">${msg}</p>`;
}

// ---------- estado ----------
const cache = {};
async function dadosDoAno(ano) {
  if (!cache[ano]) {
    const base = `dados/tratados/${ano}/`;
    cache[ano] = {
      despesa: await carregaCsv(base + "despesa_mensal.csv"),
      fuabc: await carregaCsv(base + "repasses_fuabc.csv"),
      rreo: await carregaCsv(base + "rreo_receita_total.csv"),
    };
  }
  return cache[ano];
}

// ---------- graficos ----------
function desenhaReceita(d, ano) {
  if (!d.rreo || !d.rreo.length) {
    aviso("g-receita", `Sem RREO publicado no Siconfi para ${ano} (ou ainda não coletado).`);
    $("leg-receita").innerHTML = ""; $("t-receita").innerHTML = ""; $("f-receita").textContent = "";
    return;
  }
  const ord = [...d.rreo].sort((a, b) => a.bimestre - b.bimestre);
  const ult = ord[ord.length - 1];
  const cats = ord.map((r) => `${r.bimestre}º bim`);
  const series = [{ nome: "Arrecadado até o bimestre", cor: CORES.arrecadado,
                    valores: ord.map((r) => +r.arrecadado_ate_bimestre_rs) }];
  const linhas = [
    { nome: "Previsão inicial", cor: CORES.previsao_inicial, valor: +ult.previsao_inicial_rs },
    { nome: "Previsão atualizada", cor: CORES.previsao_atualizada, valor: +ult.previsao_atualizada_rs },
  ];
  graficoBarras("g-receita", cats, series, linhas);
  $("leg-receita").innerHTML =
    `<span><i style="background:${CORES.arrecadado}"></i>Arrecadado até o bimestre</span>` +
    `<span><i style="background:${CORES.previsao_inicial}"></i>Previsão inicial (${milhoes(linhas[0].valor)} mi)</span>` +
    `<span><i style="background:${CORES.previsao_atualizada}"></i>Previsão atualizada (${milhoes(linhas[1].valor)} mi, no ${ult.bimestre}º bim)</span>`;
  tabela("t-receita", ["Bimestre", "Prev. inicial", "Prev. atualizada", "Arrec. no bimestre", "Arrec. até o bimestre"],
    ord.map((r) => [`${r.bimestre}º`, milhoes(+r.previsao_inicial_rs), milhoes(+r.previsao_atualizada_rs),
                    milhoes(+r.arrecadado_no_bimestre_rs), milhoes(+r.arrecadado_ate_bimestre_rs)]));
  $("f-receita").textContent = `Fonte: ${ult.fonte}. Linhas tracejadas = previsão anual do último bimestre publicado.`;
}

function agrupaPorMes(linhas, filtro) {
  const out = {};
  for (const r of linhas) {
    if (!filtro(r)) continue;
    const m = +r.mes - 1;
    out[r.evento] = out[r.evento] || Array(12).fill(0);
    out[r.evento][m] += +r.valor_rs;
  }
  return out;
}

function desenhaEventos(prefixo, linhas, filtro, ano, textoFonte) {
  if (!linhas || !linhas.length) {
    aviso("g-" + prefixo, `Sem dados de ${ano} neste arquivo (rode o script de coleta e tratamento).`);
    $("leg-" + prefixo).innerHTML = ""; $("t-" + prefixo).innerHTML = ""; $("f-" + prefixo).textContent = "";
    return;
  }
  const por = agrupaPorMes(linhas, filtro);
  const nomes = { empenhado: "Empenhado", liquidado: "Liquidado", pago: "Pago" };
  const series = ["empenhado", "liquidado", "pago"].map((e) => ({
    nome: nomes[e], cor: CORES[e], valores: por[e] || Array(12).fill(0) }));
  graficoBarras("g-" + prefixo, MESES, series);
  legenda("leg-" + prefixo, series);
  const anul = por.anulacao || Array(12).fill(0);
  tabela("t-" + prefixo, ["Mês", "Empenhado", "Liquidado", "Pago", "Anulação"],
    MESES.map((mes, i) => [mes, milhoes(series[0].valores[i]), milhoes(series[1].valores[i]),
                           milhoes(series[2].valores[i]), milhoes(anul[i])]));
  $("f-" + prefixo).textContent = textoFonte + " Meses sem barra = sem lançamento ou sem coleta.";
}

async function atualiza() {
  const ano = $("ano").value;
  $("status").textContent = "carregando…";
  const d = await dadosDoAno(ano);
  desenhaReceita(d, ano);

  // despesa por orgao
  const orgaos = d.despesa ? [...new Set(d.despesa.map((r) => r.orgao))].sort() : [];
  const sel = $("orgao"), anterior = sel.value;
  sel.innerHTML = `<option value="*">Todos os órgãos</option>` + orgaos.map((o) => `<option>${o}</option>`).join("");
  if (orgaos.includes(anterior)) sel.value = anterior;
  const orgao = sel.value;
  desenhaEventos("despesa", d.despesa, (r) => orgao === "*" || r.orgao === orgao, ano,
    `Fonte: ${d.despesa && d.despesa[0] ? d.despesa[0].fonte : ""}.`);

  // FUABC
  const cnpjs = d.fuabc ? [...new Set(d.fuabc.map((r) => r.cnpj))].sort() : [];
  const sc = $("cnpj"), ant = sc.value;
  sc.innerHTML = `<option value="*">Todos os CNPJs da FUABC</option>` + cnpjs.map((c) => `<option>${c}</option>`).join("");
  if (cnpjs.includes(ant)) sc.value = ant;
  const cnpj = sc.value;
  desenhaEventos("fuabc", d.fuabc, (r) => cnpj === "*" || r.cnpj === cnpj, ano,
    `Fonte: ${d.fuabc && d.fuabc[0] ? d.fuabc[0].fonte : ""}.`);
  $("status").textContent = "";
}

async function inicia() {
  try {
    const r = await fetch("dados/tratados/anos.json");
    if (!r.ok) throw new Error("anos.json ausente");
    const { anos } = await r.json();
    if (!anos.length) throw new Error("nenhum ano tratado");
    $("ano").innerHTML = anos.slice().reverse().map((a) => `<option>${a}</option>`).join("");
    $("ano").addEventListener("change", atualiza);
    $("orgao").addEventListener("change", atualiza);
    $("cnpj").addEventListener("change", atualiza);
    await atualiza();
  } catch (e) {
    $("status").textContent = "Não consegui carregar os dados: " + e.message +
      ". Abra o site por um servidor (python -m http.server), não direto pelo arquivo.";
  }
}
inicia();
