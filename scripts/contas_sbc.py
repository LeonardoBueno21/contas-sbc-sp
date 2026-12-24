#!/usr/bin/env python3
"""Coleta e trata dados publicos de Sao Bernardo do Campo (SP).

Fontes (todas publicas, sem login):
  - TCE-SP, Portal da Transparencia Municipal (API):
      https://transparencia.tce.sp.gov.br/apis
      despesas e receitas mensais, dados informados pelo proprio municipio.
  - Tesouro Nacional, Siconfi (API de dados abertos):
      https://apidatalake.tesouro.gov.br/docs/siconfi/
      RREO Anexo 01 (balanco orcamentario da receita), por bimestre.

Uso (so biblioteca padrao do Python 3.9+):
  python scripts/contas_sbc.py coletar --ano 2024     # baixa o bruto (fica FORA do git)
  python scripts/contas_sbc.py tratar  --ano 2024     # gera dados/tratados/2024/*.csv
  python scripts/contas_sbc.py siconfi --ano 2024     # gera rreo_receita_total.csv
  python scripts/contas_sbc.py tudo    --ano 2024     # os tres passos

Funciona para qualquer ano que a API tenha. Mes sem dados (ex.: futuro) e ignorado.

Privacidade: o bruto traz nome e CPF parcial de pessoas fisicas. Por isso o bruto
nao e versionado (ver .gitignore) e os CSVs tratados nao carregam fornecedor, exceto
as linhas da FUABC (pessoa juridica), filtradas pela raiz do CNPJ.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
BRUTOS = RAIZ / "dados" / "brutos"
TRATADOS = RAIZ / "dados" / "tratados"

MUNICIPIO_TCE = "sao-bernardo-do-campo"
IBGE_SBC = 3548708
TCE_BASE = "https://transparencia.tce.sp.gov.br/api/json"
SICONFI_URL = "https://apidatalake.tesouro.gov.br/ords/siconfi/tt/rreo"
UA = {"User-Agent": "contas-sbc-sp (dados publicos; github.com/LeonardoBueno21/contas-sbc-sp)"}

# Raiz do CNPJ da Fundacao do ABC (8 primeiros digitos). Cobre matriz e filiais.
FUABC_RAIZ = "57571275"
FUABC_ROTULOS = {
    "57571275000100": "57.571.275/0001-00 (FUABC matriz)",
    "57571275002570": "57.571.275/0025-70 (FUABC - Complexo de Saude de SBC)",
}

FONTE_DESPESA = "TCE-SP /api/json/despesas/" + MUNICIPIO_TCE
FONTE_RECEITA = "TCE-SP /api/json/receitas/" + MUNICIPIO_TCE
FONTE_SICONFI = "Siconfi RREO Anexo 01, id_ente=%d" % IBGE_SBC


# ----------------------------------------------------------------- utilitarios
def parse_valor(s) -> float:
    """Converte valor da API para float.

    As duas APIs misturam formatos: '27192,00', '33.025,68', '2,78'. Se ha virgula,
    ela e o separador decimal e o ponto e milhar.
    """
    if isinstance(s, (int, float)):
        return float(s)
    s = str(s).strip()
    if not s:
        return 0.0
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    return float(s)


def slug(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return "_".join(s.split())


EVENTOS = {
    "empenhado": "empenhado",
    "valor liquidado": "liquidado",
    "liquidacao": "liquidado",
    "valor pago": "pago",
    "pagamento": "pago",
    "anulacao": "anulacao",
    "reforco": "reforco",
    "emissao": "empenhado",
}


def normaliza_evento(ev: str) -> str:
    k = " ".join(unicodedata.normalize("NFKD", ev).encode("ascii", "ignore").decode().lower().split())
    return EVENTOS.get(k, slug(ev))


def digitos(s: str) -> str:
    return "".join(c for c in s if c.isdigit())


def formata_cnpj(d: str) -> str:
    return FUABC_ROTULOS.get(d, d)


def baixa_json(url: str, tentativas: int = 5):
    """GET com espera educada. Em 429 (limite de requisicoes) respeita Retry-After
    ou espera 60 s x tentativa. Nao ha troca de IP, de agente ou qualquer desvio."""
    ultimo = None
    for i in range(tentativas):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=180) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            ultimo = e
            if e.code == 429:
                ra = e.headers.get("Retry-After", "")
                espera = int(ra) if ra.isdigit() else 60 * (i + 1)
                print(f"  429 do servidor; aguardando {espera}s antes de tentar de novo", flush=True)
            else:
                espera = 5 * (i + 1)
            time.sleep(espera)
        except Exception as e:  # rede instavel
            ultimo = e
            time.sleep(5 * (i + 1))
    raise RuntimeError(f"falha ao baixar {url}: {ultimo}")


def grava_csv(caminho: Path, cabecalho: list[str], linhas: list[list]):
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with open(caminho, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(cabecalho)
        w.writerows(linhas)


# --------------------------------------------------------------------- coletar
def coletar(ano: int, forcar: bool = False, pausa: float = 2.0) -> None:
    pasta = BRUTOS / str(ano)
    pasta.mkdir(parents=True, exist_ok=True)
    for tipo in ("despesas", "receitas"):
        for mes in range(1, 13):
            destino = pasta / f"{tipo}_{mes:02d}.json"
            if destino.exists() and not forcar:
                print(f"{ano}-{mes:02d} {tipo}: ja existe, pulando")
                continue
            url = f"{TCE_BASE}/{tipo}/{MUNICIPIO_TCE}/{ano}/{mes}"
            dados = baixa_json(url)
            if not dados:
                print(f"{ano}-{mes:02d} {tipo}: sem dados na API")
                continue
            destino.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
            print(f"{ano}-{mes:02d} {tipo}: {len(dados)} lancamentos")
            time.sleep(pausa)


# ---------------------------------------------------------------------- tratar
def _arquivos(ano: int, tipo: str):
    for mes in range(1, 13):
        p = BRUTOS / str(ano) / f"{tipo}_{mes:02d}.json"
        if p.exists():
            yield mes, json.loads(p.read_text(encoding="utf-8"))


def tratar(ano: int) -> None:
    if not (BRUTOS / str(ano)).exists():
        sys.exit(f"Sem bruto para {ano}. Rode: python scripts/contas_sbc.py coletar --ano {ano}")

    # Despesa mensal por orgao e evento (todos os fornecedores somados, sem identificar ninguem).
    desp = defaultdict(lambda: [0.0, 0])
    fuabc = defaultdict(lambda: [0.0, 0])
    for mes, dados in _arquivos(ano, "despesas"):
        for x in dados:
            ev = normaliza_evento(x["evento"])
            v = parse_valor(x["vl_despesa"])
            k = (mes, x["orgao"], ev)
            desp[k][0] += v
            desp[k][1] += 1
            d = digitos(x.get("id_fornecedor", ""))
            if d.startswith(FUABC_RAIZ):  # so pessoa juridica: CPF parcial nunca casa com a raiz de CNPJ de 14 digitos
                if len(d) == 14:
                    kf = (mes, d, ev)
                    fuabc[kf][0] += v
                    fuabc[kf][1] += 1
    grava_csv(
        TRATADOS / str(ano) / "despesa_mensal.csv",
        ["ano", "mes", "orgao", "evento", "valor_rs", "qtd_lancamentos", "fonte"],
        [[ano, m, o, e, f"{v:.2f}", n, FONTE_DESPESA] for (m, o, e), (v, n) in sorted(desp.items())],
    )
    grava_csv(
        TRATADOS / str(ano) / "repasses_fuabc.csv",
        ["ano", "mes", "cnpj", "evento", "valor_rs", "qtd_lancamentos", "fonte"],
        [[ano, m, formata_cnpj(c), e, f"{v:.2f}", n, FONTE_DESPESA] for (m, c, e), (v, n) in sorted(fuabc.items())],
    )

    # Receita arrecadada por mes, orgao e categoria (1o digito do codigo da alinea).
    rec = defaultdict(float)
    for mes, dados in _arquivos(ano, "receitas"):
        for x in dados:
            cod = x.get("ds_alinea", "").split(" - ")[0].strip()
            cat = cod[:1] if cod[:1].isdigit() else ""
            rec[(mes, x["orgao"], cat)] += parse_valor(x["vl_arrecadacao"])
    grava_csv(
        TRATADOS / str(ano) / "receita_mensal.csv",
        ["ano", "mes", "orgao", "categoria_cod", "valor_arrecadado_rs", "fonte"],
        [[ano, m, o, c, f"{v:.2f}", FONTE_RECEITA] for (m, o, c), v in sorted(rec.items())],
    )
    atualiza_indice()
    print(f"{ano}: despesa_mensal.csv, repasses_fuabc.csv, receita_mensal.csv em dados/tratados/{ano}/")


# --------------------------------------------------------------------- siconfi
COLUNAS_RREO = {
    "PREVISÃO INICIAL": "previsao_inicial_rs",
    "PREVISÃO ATUALIZADA (a)": "previsao_atualizada_rs",
    "No Bimestre (b)": "arrecadado_no_bimestre_rs",
    "Até o Bimestre (c)": "arrecadado_ate_bimestre_rs",
}


def siconfi(ano: int) -> None:
    linhas = []
    for bim in range(1, 7):
        q = urllib.parse.urlencode({
            "an_exercicio": ano, "nr_periodo": bim, "co_tipo_demonstrativo": "RREO",
            "no_anexo": "RREO-Anexo 01", "id_ente": IBGE_SBC,
        })
        dados = baixa_json(SICONFI_URL + "?" + q)
        itens = [i for i in dados.get("items", []) if i.get("cod_conta") == "TotalReceitas"]
        if not itens:
            print(f"{ano} bimestre {bim}: sem RREO publicado")
            continue
        vals = {COLUNAS_RREO[i["coluna"]]: i["valor"] for i in itens if i["coluna"] in COLUNAS_RREO}
        linhas.append([ano, bim] + [f"{float(vals.get(c, 0) or 0):.2f}" for c in COLUNAS_RREO.values()] + [FONTE_SICONFI])
        time.sleep(0.4)
    if not linhas:
        print(f"{ano}: Siconfi sem dados; arquivo nao gerado")
        return
    grava_csv(
        TRATADOS / str(ano) / "rreo_receita_total.csv",
        ["ano", "bimestre"] + list(COLUNAS_RREO.values()) + ["fonte"],
        linhas,
    )
    atualiza_indice()
    print(f"{ano}: rreo_receita_total.csv ({len(linhas)} bimestres)")


# ---------------------------------------------------------------------- indice
def atualiza_indice() -> None:
    """Lista os anos tratados para o site saber o que carregar."""
    anos = sorted(int(p.name) for p in TRATADOS.glob("[0-9]*") if p.is_dir())
    (TRATADOS / "anos.json").write_text(
        json.dumps({"anos": anos, "gerado_em": date.today().isoformat()}, ensure_ascii=False, indent=1) + "\n",
        encoding="utf-8",
    )


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("comando", choices=["coletar", "tratar", "siconfi", "tudo"])
    ap.add_argument("--ano", type=int, required=True)
    ap.add_argument("--forcar", action="store_true", help="rebaixa mesmo se o arquivo bruto ja existe")
    a = ap.parse_args(argv)
    if a.comando in ("coletar", "tudo"):
        coletar(a.ano, a.forcar)
    if a.comando in ("tratar", "tudo"):
        tratar(a.ano)
    if a.comando in ("siconfi", "tudo"):
        siconfi(a.ano)


if __name__ == "__main__":
    main()
