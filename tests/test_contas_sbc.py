"""Testes do tratamento. Os dados abaixo sao SINTETICOS (inventados so para testar o codigo);
nenhum numero aqui representa dado real de Sao Bernardo do Campo.

Rodar:  python -m unittest discover -s tests -v
"""
import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import contas_sbc as c  # noqa: E402


class ParseValor(unittest.TestCase):
    def test_formatos_das_duas_apis(self):
        self.assertEqual(c.parse_valor("27192,00"), 27192.0)      # despesas: sem milhar
        self.assertEqual(c.parse_valor("33.025,68"), 33025.68)    # receitas: milhar com ponto
        self.assertEqual(c.parse_valor("2,78"), 2.78)
        self.assertEqual(c.parse_valor("-1.500,10"), -1500.10)
        self.assertEqual(c.parse_valor(6777310000), 6777310000.0)  # siconfi: numero
        self.assertEqual(c.parse_valor(""), 0.0)


class Eventos(unittest.TestCase):
    def test_normaliza(self):
        self.assertEqual(c.normaliza_evento("Valor Pago"), "pago")
        self.assertEqual(c.normaliza_evento("Valor Liquidado"), "liquidado")
        self.assertEqual(c.normaliza_evento("Empenhado"), "empenhado")
        self.assertEqual(c.normaliza_evento("Anulação"), "anulacao")
        self.assertEqual(c.normaliza_evento("Reforço"), "reforco")


class Tratar(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        raiz = Path(self.tmp.name)
        self.old = (c.BRUTOS, c.TRATADOS)
        c.BRUTOS, c.TRATADOS = raiz / "brutos", raiz / "tratados"
        (c.BRUTOS / "2099").mkdir(parents=True)
        desp = [  # SINTETICO
            {"orgao": "ORGAO A", "mes": "Janeiro", "evento": "Empenhado", "nr_empenho": "1-2099",
             "id_fornecedor": "CNPJ - PESSOA JURÍDICA - 57571275002570", "nm_fornecedor": "FORN X",
             "dt_emissao_despesa": "02/01/2099", "vl_despesa": "1000,50"},
            {"orgao": "ORGAO A", "mes": "Janeiro", "evento": "Valor Pago", "nr_empenho": "1-2099",
             "id_fornecedor": "CNPJ - PESSOA JURÍDICA - 57571275002570", "nm_fornecedor": "FORN X",
             "dt_emissao_despesa": "05/01/2099", "vl_despesa": "400,00"},
            {"orgao": "ORGAO A", "mes": "Janeiro", "evento": "Valor Pago", "nr_empenho": "2-2099",
             "id_fornecedor": "CPF - PESSOA FÍSICA - 123456", "nm_fornecedor": "PESSOA FICTICIA",
             "dt_emissao_despesa": "06/01/2099", "vl_despesa": "10,00"},
            {"orgao": "ORGAO B", "mes": "Janeiro", "evento": "Valor Pago", "nr_empenho": "3-2099",
             "id_fornecedor": "CNPJ - PESSOA JURÍDICA - 11111111000111", "nm_fornecedor": "OUTRA",
             "dt_emissao_despesa": "07/01/2099", "vl_despesa": "5,00"},
        ]
        rec = [  # SINTETICO
            {"orgao": "ORGAO A", "mes": "Janeiro", "ds_fonte_recurso": "01", "ds_cd_aplicacao_fixo": "110",
             "ds_alinea": "11110100 - Imposto X", "ds_subalinea": "", "vl_arrecadacao": "1.234,56"},
            {"orgao": "ORGAO A", "mes": "Janeiro", "ds_fonte_recurso": "01", "ds_cd_aplicacao_fixo": "110",
             "ds_alinea": "", "ds_subalinea": "", "vl_arrecadacao": "0,44"},
        ]
        (c.BRUTOS / "2099" / "despesas_01.json").write_text(json.dumps(desp), encoding="utf-8")
        (c.BRUTOS / "2099" / "receitas_01.json").write_text(json.dumps(rec), encoding="utf-8")
        c.tratar(2099)

    def tearDown(self):
        c.BRUTOS, c.TRATADOS = self.old
        self.tmp.cleanup()

    def le(self, nome):
        with open(c.TRATADOS / "2099" / nome, encoding="utf-8") as f:
            return list(csv.DictReader(f))

    def test_despesa_soma_sem_identificar_fornecedor(self):
        linhas = self.le("despesa_mensal.csv")
        self.assertNotIn("nm_fornecedor", linhas[0])
        a_pago = [r for r in linhas if r["orgao"] == "ORGAO A" and r["evento"] == "pago"][0]
        self.assertEqual(float(a_pago["valor_rs"]), 410.00)   # 400 (CNPJ) + 10 (CPF) somados
        self.assertEqual(a_pago["qtd_lancamentos"], "2")

    def test_fuabc_so_cnpj_e_nunca_cpf(self):
        linhas = self.le("repasses_fuabc.csv")
        self.assertEqual({r["evento"] for r in linhas}, {"empenhado", "pago"})
        self.assertTrue(all("57.571.275/0025-70" in r["cnpj"] for r in linhas))
        self.assertEqual(sum(float(r["valor_rs"]) for r in linhas if r["evento"] == "pago"), 400.00)

    def test_receita_categoria(self):
        linhas = self.le("receita_mensal.csv")
        cat1 = [r for r in linhas if r["categoria_cod"] == "1"][0]
        self.assertEqual(float(cat1["valor_arrecadado_rs"]), 1234.56)
        vazia = [r for r in linhas if r["categoria_cod"] == ""][0]
        self.assertEqual(float(vazia["valor_arrecadado_rs"]), 0.44)

    def test_indice_de_anos(self):
        anos = json.loads((c.TRATADOS / "anos.json").read_text(encoding="utf-8"))
        self.assertEqual(anos["anos"], [2099])


if __name__ == "__main__":
    unittest.main()
