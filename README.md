# contas-sbc-sp

Contas públicas de São Bernardo do Campo (SP): receita, despesa e pagamentos à Fundação do ABC (FUABC).

Só dados públicos. Só números e fontes: o site não interpreta causas.

## O que tem aqui

| Caminho | Conteúdo |
|---|---|
| `index.html`, `app.js` | Site estático com 3 gráficos (JS puro, sem biblioteca externa) |
| `scripts/contas_sbc.py` | Coleta e trata os dados (só biblioteca padrão do Python 3.9+) |
| `dados/brutos/AAAA/` | JSON baixado das APIs. **Não vai para o git** (ver "Privacidade") |
| `dados/tratados/AAAA/*.csv` | CSVs padronizados, usados pelo site |
| `dados/tratados/anos.json` | Lista de anos disponíveis (gerada pelo script) |
| `tests/` | Testes do tratamento, com dados sintéticos |

## Fontes

- **TCE-SP, Portal da Transparência Municipal**, API oficial (https://transparencia.tce.sp.gov.br/apis): despesas (empenhado, liquidado, pago, anulação) e receita arrecadada, por mês. Os dados são informados pelo próprio município, e o TCE-SP avisa que serão verificados pela fiscalização ordinária.
- **Tesouro Nacional, Siconfi** (https://apidatalake.tesouro.gov.br/docs/siconfi/): RREO Anexo 01, com previsão inicial, previsão atualizada e arrecadado, por bimestre. É a única fonte de "receita prevista" usada aqui.

## CSVs gerados (por ano, em `dados/tratados/AAAA/`)

| Arquivo | Colunas |
|---|---|
| `despesa_mensal.csv` | ano, mes, orgao, evento, valor_rs, qtd_lancamentos, fonte |
| `receita_mensal.csv` | ano, mes, orgao, categoria_cod, valor_arrecadado_rs, fonte |
| `repasses_fuabc.csv` | ano, mes, cnpj, evento, valor_rs, qtd_lancamentos, fonte |
| `rreo_receita_total.csv` | ano, bimestre, previsao_inicial_rs, previsao_atualizada_rs, arrecadado_no_bimestre_rs, arrecadado_ate_bimestre_rs, fonte |

Notas:
- `evento` é um destes: `empenhado`, `liquidado`, `pago`, `anulacao`, `reforco`.
- `categoria_cod` é o primeiro dígito do código da alínea de receita. Não atribuo significado a ele.
- Valores em reais, com ponto decimal. Mês é o número 1 a 12.
- `repasses_fuabc.csv` filtra pela raiz do CNPJ `57.571.275`, cobrindo a matriz (…/0001-00) e o Complexo de Saúde de SBC (…/0025-70). Soma **todos** os contratos e convênios com esse CNPJ. A API não informa o contrato.

## Como atualizar

Requisito: Python 3.9 ou mais novo. Não precisa instalar nada.

Atualizar o ano corrente ou incluir um ano novo (troque `2026`):

```
python scripts/contas_sbc.py tudo --ano 2026 --forcar
```

`tudo` faz três passos: `coletar` (baixa o bruto), `tratar` (gera os CSVs) e `siconfi` (previsão de receita). Dá para rodar cada um separado. Sem `--forcar`, o script pula os meses já baixados.

Depois confira o resultado e envie por pull request:

```
python -m unittest discover -s tests -v
git checkout -b hermes/atualiza-AAAA-MM
git add dados/tratados
git commit -m "Atualiza dados de AAAA"
git push -u origin hermes/atualiza-AAAA-MM   # e abra o pull request
```

Atenção ao limite da API do TCE-SP: ela responde HTTP 429 se for consultada rápido demais. O script faz pausa de 2 s entre chamadas e, no 429, espera o tempo pedido pelo servidor. Uma coleta de um ano leva alguns minutos. Não reduza a pausa.

O Siconfi só tem o bimestre depois que o município publica o RREO. Um bimestre ainda não publicado é ignorado e o script avisa.

## Ver o site

O site lê os CSVs por `fetch`, então precisa de um servidor local (abrir o arquivo direto não funciona):

```
python -m http.server 8000
```

e abrir http://127.0.0.1:8000/. Para publicar, qualquer hospedagem estática serve, por exemplo o GitHub Pages apontado para a raiz da branch `main`. Eu não publiquei nada.

## Privacidade

O bruto da API de despesas traz nome e CPF parcial de pessoas físicas. Por isso `dados/brutos/**/*.json` está no `.gitignore`. Os CSVs tratados não carregam fornecedor: somam os lançamentos por órgão, mês e evento. A única exceção é o CNPJ da FUABC, que é pessoa jurídica. O teste `test_fuabc_so_cnpj_e_nunca_cpf` cobre isso.

## Conferências feitas

- 2024: a receita total arrecadada pelo TCE-SP (soma dos 12 meses) é igual ao "arrecadado até o 6º bimestre" do Siconfi, R$ 6.590.572.828,56. São fontes independentes.
- 2022: o total pago ao CNPJ …/0025-70 é R$ 1.161.321.157,43, igual ao valor que o Relatório Anual de Gestão 2022 da Secretaria de Saúde cita para o custeio dos Contratos de Gestão 001/2018 e 002/2018.

## O que não consegui fazer

- **Ler XLS.** Você pediu um script que lê XLS; mudamos para a API do TCE-SP e eu não tive nenhum XLS de exemplo. Não inventei layout de colunas. A pasta `dados/brutos/AAAA/` ficou para os JSON da API. Se aparecerem XLS, é um leitor novo a escrever.
- **Receita prevista por mês.** O Siconfi só dá a previsão por bimestre acumulado. O TCE-SP não traz previsão. O gráfico mostra o arrecadado acumulado contra a previsão anual.
- **Pagamentos à FUABC por contrato.** A API não traz o número do contrato. O que aparece é por CNPJ e soma todos os contratos e convênios.
- **Dados do mês corrente e do ano em andamento.** Meses sem lançamento na API ficam sem barra. Nov e dez de 2026 estavam vazios na coleta.
- **Anulações no gráfico.** Elas aparecem só na tabela abaixo de cada gráfico.
- **Valores de contrato e aditamentos.** Os contratos e termos de aditamento são PDFs escaneados que contêm CPF/RG de signatários. Ficaram fora do repositório e fora do site.
- **Auditoria.** Os números são os que as APIs devolvem, com as duas conferências acima. Não foram auditados.
- **Publicação.** O site não está publicado. Ativar o GitHub Pages fica a seu critério.
