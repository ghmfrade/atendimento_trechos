import re
import unicodedata
from datetime import datetime
from pathlib import Path

import pandas as pd

BASE_DIR = Path(__file__).parent

# Meses a considerar na análise (None = todos os meses do arquivo)
# Formato: número do mês como inteiro. Ex: [2, 3, 4] = fevereiro, março, abril.
MESES_FILTRO = [2, 3, 4]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def normalize_city(name):
    """Remove acentos e converte para maiúsculas para comparação de nomes."""
    if pd.isna(name):
        return ""
    nfkd = unicodedata.normalize("NFKD", str(name).upper().strip())
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def parse_n_autos(value):
    """'0001A' → (1, 'A')  |  '7847A' → (7847, 'A')"""
    m = re.match(r"^(\d+)([A-Z]+)$", str(value).strip())
    if m:
        return int(m.group(1)), m.group(2)
    return None, None


def parse_itin_letra(num_digito):
    """'A - 1' → 'A'"""
    if pd.isna(num_digito):
        return ""
    return str(num_digito).strip().split("-")[0].strip()


# ---------------------------------------------------------------------------
# Leitura
# ---------------------------------------------------------------------------

def read_csv(filename, **kwargs):
    for enc in ("utf-8-sig", "latin-1"):
        try:
            return pd.read_csv(BASE_DIR / filename, sep=";", encoding=enc,
                               dtype=str, **kwargs)
        except UnicodeDecodeError:
            continue
    raise ValueError(f"Não foi possível ler {filename}")


df_trechos = read_csv("trechos_autos_intermunicipal.csv")
df_qiom = read_csv("qiom trecho 2026.csv")

# Limpar espaços
for df in (df_trechos, df_qiom):
    for col in df.columns:
        if df[col].dtype == object or str(df[col].dtype) == "string":
            df[col] = df[col].str.strip()

# Normalizar espaços duplos em nomes de empresa
df_trechos["EMPRESA"] = df_trechos["EMPRESA"].str.replace(r"\s+", " ", regex=True)

# ---------------------------------------------------------------------------
# Processar trechos
# ---------------------------------------------------------------------------

parsed = df_trechos["N_AUTOS"].apply(
    lambda x: pd.Series(parse_n_autos(x), index=["AUTOS_NUM", "AUTOS_ITIN"])
)
df_trechos = pd.concat([df_trechos, parsed], axis=1)
df_trechos = df_trechos.dropna(subset=["AUTOS_NUM"]).copy()
df_trechos["AUTOS_NUM"] = df_trechos["AUTOS_NUM"].astype(int)

df_trechos["CIDADE_INI_NORM"] = df_trechos["CIDADE_INI"].apply(normalize_city)
df_trechos["CIDADE_FIM_NORM"] = df_trechos["CIDADE_FIM"].apply(normalize_city)

# Deduplicar trechos idênticos (mesmo N_AUTOS, mesma cidade par)
df_trechos = df_trechos.drop_duplicates(subset=["N_AUTOS", "CIDADE_INI", "CIDADE_FIM"])

# ---------------------------------------------------------------------------
# Processar qiom
# ---------------------------------------------------------------------------

# Filtrar por meses selecionados
if MESES_FILTRO:
    df_qiom["DATA_REF"] = pd.to_datetime(
        df_qiom["DATA_REF"].str.strip(), format="%d/%m/%Y %H:%M", errors="coerce"
    )
    df_qiom = df_qiom[df_qiom["DATA_REF"].dt.month.isin(MESES_FILTRO)].copy()
    meses_labels = {1:"jan",2:"fev",3:"mar",4:"abr",5:"mai",6:"jun",
                    7:"jul",8:"ago",9:"set",10:"out",11:"nov",12:"dez"}
    _periodo = "/".join(meses_labels[m] for m in sorted(MESES_FILTRO)) + "/2026"
else:
    _periodo = "ano completo 2026"

df_qiom["ITIN_LETRA"] = df_qiom["NUM_DIGITO"].apply(parse_itin_letra)
df_qiom["NUM_AUTOS"] = pd.to_numeric(df_qiom["NUM_AUTOS"], errors="coerce")

PASS_COLS = [
    "PASS_TRANSP_EFET_IDA",
    "PASS_TRANSP_EFET_VOLTA",
    "PASS_TRANSP_ESCOLAR_IDA_VOLTA",
    "PASS_TRANSP_GRATIS_IDA_VOLTA",
    "PASS_TRANSP_IDOSO_IDA_VOLTA",
]
for col in PASS_COLS:
    df_qiom[col] = (
        pd.to_numeric(df_qiom[col].str.replace(",", ".", regex=False), errors="coerce")
        .fillna(0)
    )

df_qiom["TOTAL_PASS"] = df_qiom[PASS_COLS].sum(axis=1)

df_qiom["MUNIC_INI_NORM"] = df_qiom["MUNICIPIO_SECAO_INI"].apply(normalize_city)
df_qiom["MUNIC_FIM_NORM"] = df_qiom["MUNICIPIO_SECAO_FIM"].apply(normalize_city)

# Par canônico: ordena as cidades alfabeticamente para ignorar direção (IDA/VOLTA).
# O catálogo e o qiom podem ter as cidades em ordem inversa para o mesmo trecho.
df_qiom["PAR_A"] = df_qiom[["MUNIC_INI_NORM", "MUNIC_FIM_NORM"]].min(axis=1)
df_qiom["PAR_B"] = df_qiom[["MUNIC_INI_NORM", "MUNIC_FIM_NORM"]].max(axis=1)

df_trechos["PAR_A"] = df_trechos[["CIDADE_INI_NORM", "CIDADE_FIM_NORM"]].min(axis=1)
df_trechos["PAR_B"] = df_trechos[["CIDADE_INI_NORM", "CIDADE_FIM_NORM"]].max(axis=1)

# Agregar: A-1 e A-2 viram A para o mesmo par canônico de cidades
qiom_agg = (
    df_qiom.groupby(
        ["NUM_AUTOS", "ITIN_LETRA", "PAR_A", "PAR_B"],
        as_index=False,
    )["TOTAL_PASS"]
    .sum()
)

# ---------------------------------------------------------------------------
# Merge: trechos ← qiom_agg (usando par canônico, sem dependência de direção)
# ---------------------------------------------------------------------------

merged = df_trechos.merge(
    qiom_agg,
    left_on=["AUTOS_NUM", "AUTOS_ITIN", "PAR_A", "PAR_B"],
    right_on=["NUM_AUTOS", "ITIN_LETRA", "PAR_A", "PAR_B"],
    how="left",
)
merged["TOTAL_PASS"] = merged["TOTAL_PASS"].fillna(0)
merged["DESATENDIDO"] = merged["TOTAL_PASS"] == 0

# ---------------------------------------------------------------------------
# Classificar autos
# ---------------------------------------------------------------------------

autos_stats = (
    merged.groupby(["EMPRESA", "AUTOS_NUM"])
    .agg(TOTAL=("DESATENDIDO", "count"), DESATENDIDOS=("DESATENDIDO", "sum"))
    .reset_index()
)
autos_stats["COMPLETAMENTE"] = autos_stats["TOTAL"] == autos_stats["DESATENDIDOS"]
autos_stats["PARCIALMENTE"] = (autos_stats["DESATENDIDOS"] > 0) & ~autos_stats["COMPLETAMENTE"]

# ---------------------------------------------------------------------------
# Estruturas para análise de chamamento público
# ---------------------------------------------------------------------------

# Conjunto de todos os autos completamente desatendidos (todas as empresas)
comp_set: set = set(autos_stats[autos_stats["COMPLETAMENTE"]]["AUTOS_NUM"])

# Lookup: par canônico → {autos_num → {empresa, caracteristica, descricao}}
par_to_autos: dict = {}
autos_meta: dict = {}

for _, _row in df_trechos.iterrows():
    _num = int(_row["AUTOS_NUM"])
    _key = (_row["PAR_A"], _row["PAR_B"])
    _meta = {
        "empresa": _row["EMPRESA"],
        "caracteristica": _row["CARACTERISTICA"],
        "descricao": _row["DESCRICAO"],
    }
    par_to_autos.setdefault(_key, {})
    par_to_autos[_key].setdefault(_num, _meta)
    autos_meta.setdefault(_num, _meta)


def run_chamamento_analysis() -> list:
    comp_rows = (
        autos_stats[autos_stats["COMPLETAMENTE"]][["EMPRESA", "AUTOS_NUM"]]
        .sort_values(["EMPRESA", "AUTOS_NUM"])
    )
    results = []
    for _, row in comp_rows.iterrows():
        empresa = row["EMPRESA"]
        num = int(row["AUTOS_NUM"])
        meta = autos_meta.get(num, {"empresa": empresa, "caracteristica": "", "descricao": ""})

        trechos_df = (
            merged[merged["AUTOS_NUM"] == num][["CIDADE_INI", "CIDADE_FIM", "PAR_A", "PAR_B"]]
            .drop_duplicates(subset=["PAR_A", "PAR_B"])
            .sort_values(["CIDADE_INI", "CIDADE_FIM"])
        )

        trecho_results = []
        for _, t in trechos_df.iterrows():
            par_key = (t["PAR_A"], t["PAR_B"])
            outros = {n: m for n, m in par_to_autos.get(par_key, {}).items() if n != num}

            competitors = [(n, m) for n, m in outros.items() if n not in comp_set]
            abandonados = [(n, m) for n, m in outros.items() if n in comp_set]
            status = "concorrencia" if competitors else "sistema"

            trecho_results.append({
                "ini": t["CIDADE_INI"],
                "fim": t["CIDADE_FIM"],
                "status": status,
                "abandonados": abandonados,
                "competitors": competitors,
            })

        adequado = all(t["status"] == "sistema" for t in trecho_results)
        results.append({
            "autos_num": num,
            "empresa": empresa,
            "caracteristica": meta.get("caracteristica", ""),
            "descricao": meta.get("descricao", ""),
            "trechos": trecho_results,
            "adequado": adequado,
        })
    return results


chamamento_results = run_chamamento_analysis()
adequados = [r for r in chamamento_results if r["adequado"]]
inadequados = [r for r in chamamento_results if not r["adequado"]]
total_trechos_adequados = sum(len(r["trechos"]) for r in adequados)

# ---------------------------------------------------------------------------
# Totais para resumo
# ---------------------------------------------------------------------------

total_completamente = int(autos_stats["COMPLETAMENTE"].sum())
total_parcialmente = int(autos_stats["PARCIALMENTE"].sum())
total_trechos_desatendidos = int(merged["DESATENDIDO"].sum())
empresas = sorted(merged["EMPRESA"].unique())


def empresas_com_pendencias():
    return sum(
        1
        for e in empresas
        if not autos_stats[
            (autos_stats["EMPRESA"] == e)
            & (autos_stats["COMPLETAMENTE"] | autos_stats["PARCIALMENTE"])
        ].empty
    )


n_empresas = empresas_com_pendencias()


# ---------------------------------------------------------------------------
# Acesso ao relatório por autos
# ---------------------------------------------------------------------------

def get_itins(empresa, autos_num, only_desatendidos=False):
    """Retorna {itin: [(cidade_ini, cidade_fim), ...]} para um autos."""
    mask = (merged["EMPRESA"] == empresa) & (merged["AUTOS_NUM"] == autos_num)
    if only_desatendidos:
        mask = mask & merged["DESATENDIDO"]
    subset = merged[mask].sort_values(["AUTOS_ITIN", "CIDADE_INI", "CIDADE_FIM"])
    result: dict[str, list[tuple[str, str]]] = {}
    for _, row in subset.iterrows():
        result.setdefault(row["AUTOS_ITIN"], []).append(
            (row["CIDADE_INI"], row["CIDADE_FIM"])
        )
    return result


# ---------------------------------------------------------------------------
# TXT
# ---------------------------------------------------------------------------

def build_txt():
    lines = []
    ts = datetime.now().strftime("%d/%m/%Y %H:%M")
    lines.append(f"RELATÓRIO DE TRECHOS DESATENDIDOS — Período: {_periodo} — Gerado em {ts}")
    lines.append("=" * 70)
    lines.append(f"Empresas com pendências              : {n_empresas}")
    lines.append(f"Autos completamente desatendidos     : {total_completamente}")
    lines.append(f"Autos parcialmente desatendidos      : {total_parcialmente}")
    lines.append(f"Total de trechos desatendidos        : {total_trechos_desatendidos}")
    lines.append("=" * 70)
    lines.append("")

    for empresa in empresas:
        emp = autos_stats[autos_stats["EMPRESA"] == empresa]
        comp = sorted(emp[emp["COMPLETAMENTE"]]["AUTOS_NUM"].tolist())
        parc = sorted(emp[emp["PARCIALMENTE"]]["AUTOS_NUM"].tolist())
        if not comp and not parc:
            continue

        lines.append("=" * 70)
        lines.append(f"EMPRESA: {empresa}")
        lines.append("=" * 70)
        lines.append("")

        if comp:
            lines.append("  --- Autos completamente desatendidos ---")
            lines.append("")
            for num in comp:
                lines.append(f"  {num:04d}")
                for itin, trechos in get_itins(empresa, num).items():
                    lines.append(f"    Itinerário {itin}:")
                    for ini, fim in trechos:
                        lines.append(f"      {ini} X {fim}")
                lines.append("")

        if parc:
            lines.append("  --- Autos parcialmente desatendidos ---")
            lines.append("")
            for num in parc:
                lines.append(f"  AUTOS {num:04d}")
                for itin, trechos in get_itins(empresa, num, only_desatendidos=True).items():
                    lines.append(f"    Trechos desatendidos — Itinerário {itin}:")
                    for ini, fim in trechos:
                        lines.append(f"      {ini} X {fim}")
                lines.append("")

        lines.append("")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# HTML
# ---------------------------------------------------------------------------

CSS = """
@page { size: A4; margin: 2cm; }
* { box-sizing: border-box; margin: 0; padding: 0; }
body {
  font-family: 'Segoe UI', Arial, sans-serif;
  font-size: 10pt;
  color: #222;
  background: #f4f6f9;
  padding: 1.5em;
}
.page-header {
  background: #1a3a5c;
  color: white;
  padding: 1.5em 2em;
  border-radius: 10px;
  margin-bottom: 1.5em;
  break-inside: avoid;
}
.page-header h1 { font-size: 17pt; margin-bottom: 0.3em; }
.page-header .meta { font-size: 8.5pt; opacity: 0.75; }
.summary {
  display: flex;
  gap: 1em;
  margin-bottom: 2em;
  flex-wrap: wrap;
  break-inside: avoid;
}
.summary-card {
  background: white;
  border-radius: 8px;
  padding: 0.9em 1.2em;
  border-left: 4px solid #2563a8;
  box-shadow: 0 1px 5px rgba(0,0,0,0.09);
  flex: 1;
  min-width: 150px;
  break-inside: avoid;
}
.summary-card .label { font-size: 7.5pt; color: #777; text-transform: uppercase; letter-spacing: 0.5px; }
.summary-card .value { font-size: 20pt; font-weight: 700; color: #1a3a5c; }

/* Títulos de seção */
.section-title {
  font-size: 13pt;
  font-weight: 700;
  color: #1a3a5c;
  margin: 1.8em 0 0.4em;
  padding-bottom: 0.4em;
  border-bottom: 3px solid #2563a8;
  break-inside: avoid;
}
.section-title.vermelho { color: #b82020; border-color: #c0392b; }
.section-title.laranja  { color: #a05000; border-color: #e67e22; }
.section-subtitle { font-size: 8pt; color: #888; margin-bottom: 0.8em; }

/* Blocos de empresa no detalhamento */
.empresa-bloco {
  background: white;
  border-radius: 8px;
  padding: 1em 1.3em;
  margin-bottom: 1.5em;
  box-shadow: 0 1px 5px rgba(0,0,0,0.07);
  break-inside: avoid;
}
.empresa-bloco h3 {
  font-size: 11pt;
  color: #1a3a5c;
  border-bottom: 1px solid #dce4ef;
  padding-bottom: 0.4em;
  margin-bottom: 0.8em;
}
.sub-titulo {
  font-size: 8pt;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.5px;
  margin: 0.8em 0 0.3em;
}
.sub-titulo.vermelho { color: #c0392b; }
.sub-titulo.laranja  { color: #c0620a; }

/* Tabelas */
table.dt {
  width: 100%;
  border-collapse: collapse;
  font-size: 8.5pt;
  margin-bottom: 0.5em;
}
table.dt th {
  background: #1a3a5c;
  color: white;
  font-weight: 600;
  text-align: left;
  padding: 0.45em 0.6em;
  font-size: 7.5pt;
  text-transform: uppercase;
  letter-spacing: 0.4px;
}
table.dt td {
  padding: 0.4em 0.6em;
  border-bottom: 1px solid #edf0f5;
  vertical-align: top;
}
table.dt tr:nth-child(even) td { background: #f7f9fc; }
table.dt tr:last-child td { border-bottom: none; }
table.dt td.num { font-weight: 700; color: #1a3a5c; white-space: nowrap; }
table.dt td.tipo { white-space: nowrap; }
@media print {
  body { background: white; padding: 0; }
  .empresa-bloco { box-shadow: none; border: 1px solid #ddd; }
}
"""


def _itin_label(letra: str, caracteristica: str) -> str:
    """Retorna o rótulo correto para a letra do itinerário."""
    if letra == "L":
        return "Serviço Leito"
    if letra == "E":
        carac_upper = caracteristica.upper()
        if "SEMIURBANA" in carac_upper or "SEMI-URBANA" in carac_upper:
            return "Itinerário E"
        return "Serviço Executivo"
    return f"Itinerário {letra}"


def _trechos_cell(empresa, num, only_desatendidos):
    """Gera trechos agrupados por itinerário para célula de tabela."""
    itins = get_itins(empresa, num, only_desatendidos)
    if not itins:
        return "—"
    caracteristica = autos_meta.get(num, {}).get("caracteristica", "")
    partes = []
    for itin, pares in itins.items():
        label = _itin_label(itin, caracteristica)
        pares_txt = ", ".join(f"{ini} &times; {fim}" for ini, fim in pares)
        partes.append(
            f'<span style="font-weight:600;font-size:7.5pt;color:#555;">{label}</span><br>'
            f'{pares_txt}'
        )
    return "<br><br>".join(partes)


def _autos_rows(lista_nums, empresa, only_desatendidos):
    """Gera linhas <tr> para uma lista de autos_num de uma empresa."""
    rows = ""
    for num in sorted(lista_nums):
        tipo = autos_meta.get(num, {}).get("caracteristica", "")
        rows += (
            f'<tr>'
            f'<td class="num">{num:04d}</td>'
            f'<td class="tipo">{tipo}</td>'
            f'<td>{empresa}</td>'
            f'<td>{_trechos_cell(empresa, num, only_desatendidos)}</td>'
            f'</tr>\n'
        )
    return rows


TABLE_HEADER = (
    '<table class="dt"><thead><tr>'
    '<th style="width:6%">N° Autos</th>'
    '<th style="width:18%">Tipo de Serviço</th>'
    '<th style="width:22%">Empresa</th>'
    '<th>Trechos Desatendidos</th>'
    '</tr></thead><tbody>\n'
)


def build_html():
    ts = datetime.now().strftime("%d/%m/%Y às %H:%M")

    # --- Tabelas resumo globais ---
    rows_comp = ""
    rows_parc = ""
    for empresa in empresas:
        emp = autos_stats[autos_stats["EMPRESA"] == empresa]
        comp = emp[emp["COMPLETAMENTE"]]["AUTOS_NUM"].tolist()
        parc = emp[emp["PARCIALMENTE"]]["AUTOS_NUM"].tolist()
        rows_comp += _autos_rows(comp, empresa, only_desatendidos=False)
        rows_parc += _autos_rows(parc, empresa, only_desatendidos=True)

    resumo_comp = (
        f'<div class="section-title vermelho">Autos Completamente Desatendidos</div>\n'
        f'<p class="section-subtitle">Todos os trechos com 0 passageiros transportados no período {_periodo}.</p>\n'
        f'{TABLE_HEADER}{rows_comp}</tbody></table>\n'
    )
    resumo_parc = (
        f'<div class="section-title laranja">Autos Parcialmente Desatendidos</div>\n'
        f'<p class="section-subtitle">Apenas os trechos com 0 passageiros são listados abaixo.</p>\n'
        f'{TABLE_HEADER}{rows_parc}</tbody></table>\n'
    )

    # --- Detalhamento por empresa ---
    det_titulo = (
        f'<div class="section-title">Detalhamento por Empresa</div>\n'
        f'<p class="section-subtitle">Mesmas informações agrupadas por empresa.</p>\n'
    )
    blocos = ""
    for empresa in empresas:
        emp = autos_stats[autos_stats["EMPRESA"] == empresa]
        comp = emp[emp["COMPLETAMENTE"]]["AUTOS_NUM"].tolist()
        parc = emp[emp["PARCIALMENTE"]]["AUTOS_NUM"].tolist()
        if not comp and not parc:
            continue

        bloco = f'<div class="empresa-bloco">\n<h3>{empresa}</h3>\n'
        if comp:
            bloco += (
                f'<div class="sub-titulo vermelho">Autos completamente desatendidos</div>\n'
                f'{TABLE_HEADER}{_autos_rows(comp, empresa, False)}</tbody></table>\n'
            )
        if parc:
            bloco += (
                f'<div class="sub-titulo laranja">Autos parcialmente desatendidos</div>\n'
                f'{TABLE_HEADER}{_autos_rows(parc, empresa, True)}</tbody></table>\n'
            )
        bloco += '</div>\n'
        blocos += bloco

    summary_html = (
        f'<div class="summary">\n'
        f'  <div class="summary-card"><div class="label">Empresas com pendências</div>'
        f'<div class="value">{n_empresas}</div></div>\n'
        f'  <div class="summary-card"><div class="label">Autos completamente desatendidos</div>'
        f'<div class="value" style="color:#c0392b">{total_completamente}</div></div>\n'
        f'  <div class="summary-card"><div class="label">Autos parcialmente desatendidos</div>'
        f'<div class="value" style="color:#c0620a">{total_parcialmente}</div></div>\n'
        f'  <div class="summary-card"><div class="label">Trechos desatendidos no total</div>'
        f'<div class="value">{total_trechos_desatendidos}</div></div>\n'
        f'</div>\n'
    )

    return (
        f'<!DOCTYPE html>\n<html lang="pt-BR">\n<head>\n'
        f'  <meta charset="UTF-8">\n'
        f'  <title>Relatório de Trechos Desatendidos</title>\n'
        f'  <style>{CSS}</style>\n'
        f'</head>\n<body>\n'
        f'<div class="page-header">\n'
        f'  <h1>Relatório de Trechos Desatendidos</h1>\n'
        f'  <div class="meta">Período: {_periodo} &nbsp;|&nbsp; Gerado em {ts}</div>\n'
        f'</div>\n'
        f'{summary_html}'
        f'{resumo_comp}'
        f'{resumo_parc}'
        f'{det_titulo}'
        f'{blocos}'
        f'</body>\n</html>'
    )


# ---------------------------------------------------------------------------
# HTML do Chamamento Público
# ---------------------------------------------------------------------------

CSS_CHAMAMENTO = """
@page { size: A4; margin: 2cm; }
* { box-sizing: border-box; margin: 0; padding: 0; }
body {
  font-family: 'Segoe UI', Arial, sans-serif;
  font-size: 10pt;
  color: #1a1a1a;
  background: #f0f5f1;
  padding: 1.5em;
}
.page-header {
  background: #0f4c2a;
  color: white;
  padding: 1.5em 2em;
  border-radius: 10px;
  margin-bottom: 1.5em;
  break-inside: avoid;
}
.page-header h1 { font-size: 17pt; margin-bottom: 0.3em; }
.page-header .meta { font-size: 8.5pt; opacity: 0.75; }
.summary {
  display: flex;
  gap: 1em;
  margin-bottom: 2em;
  flex-wrap: wrap;
  break-inside: avoid;
}
.summary-card {
  background: white;
  border-radius: 8px;
  padding: 0.9em 1.2em;
  border-left: 4px solid #1a7a45;
  box-shadow: 0 1px 5px rgba(0,0,0,0.09);
  flex: 1;
  min-width: 150px;
  break-inside: avoid;
}
.summary-card .label { font-size: 7.5pt; color: #777; text-transform: uppercase; letter-spacing: 0.5px; }
.summary-card .value { font-size: 20pt; font-weight: 700; color: #0f4c2a; }
.autos-card {
  background: white;
  border-radius: 10px;
  padding: 1.2em 1.5em;
  margin-bottom: 1.5em;
  box-shadow: 0 2px 8px rgba(0,0,0,0.08);
  break-inside: avoid;
}
.autos-card-header {
  border-bottom: 1px solid #e0ebe4;
  padding-bottom: 0.7em;
  margin-bottom: 0.8em;
}
.autos-card-header .num {
  font-size: 13pt;
  font-weight: 700;
  color: #0f3d27;
  display: inline-block;
  margin-right: 0.6em;
}
.autos-card-header .empresa-nome { font-size: 9pt; color: #555; margin-top: 0.2em; }
.autos-card-header .desc { font-size: 8pt; color: #888; margin-top: 0.1em; }
.badge {
  display: inline-block;
  padding: 0.25em 0.7em;
  border-radius: 20px;
  font-size: 7.5pt;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.5px;
  vertical-align: middle;
}
.badge-adequado { background: #d4edda; color: #155724; border: 1px solid #b2dfca; }
.badge-inadequado { background: #f8d7da; color: #721c24; border: 1px solid #f1aeb5; }
table.trechos-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 8.5pt;
  break-inside: avoid;
}
table.trechos-table th {
  background: #f0f5f1;
  color: #2d6a4f;
  font-weight: 600;
  text-align: left;
  padding: 0.4em 0.6em;
  border-bottom: 2px solid #b7dfc7;
  font-size: 7.5pt;
  text-transform: uppercase;
  letter-spacing: 0.4px;
}
table.trechos-table td {
  padding: 0.4em 0.6em;
  border-bottom: 1px solid #edf2ef;
  vertical-align: top;
}
table.trechos-table tr:last-child td { border-bottom: none; }
table.trechos-table td.par { font-weight: 600; white-space: nowrap; color: #1a3a2a; }
.status-s {
  display: inline-block;
  background: #d4edda;
  color: #155724;
  border-radius: 4px;
  padding: 0.1em 0.45em;
  font-size: 7.5pt;
  font-weight: 700;
}
.status-c {
  display: inline-block;
  background: #f8d7da;
  color: #721c24;
  border-radius: 4px;
  padding: 0.1em 0.45em;
  font-size: 7.5pt;
  font-weight: 700;
}
.detalhe-list {
  list-style: none;
  margin-top: 0.25em;
}
.detalhe-list li {
  font-size: 7.5pt;
  color: #555;
  padding: 0.1em 0;
}
.tag-aband { color: #856404; font-weight: 600; }
.tag-conc  { color: #721c24; font-weight: 600; }
.section-title {
  font-size: 13pt;
  font-weight: 700;
  color: #0f3d27;
  margin: 2em 0 0.4em;
  padding-bottom: 0.4em;
  border-bottom: 3px solid #1a7a45;
  break-inside: avoid;
}
.section-subtitle {
  font-size: 8.5pt;
  color: #777;
  margin-bottom: 1em;
}
table.resumo-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 8.5pt;
  break-inside: avoid;
  margin-bottom: 2em;
}
table.resumo-table th {
  background: #0f4c2a;
  color: white;
  font-weight: 600;
  text-align: left;
  padding: 0.5em 0.7em;
  font-size: 7.5pt;
  text-transform: uppercase;
  letter-spacing: 0.4px;
}
table.resumo-table td {
  padding: 0.4em 0.7em;
  border-bottom: 1px solid #e0ebe4;
  vertical-align: top;
}
table.resumo-table tr:nth-child(even) td { background: #f6fbf8; }
table.resumo-table tr:last-child td { border-bottom: none; }
table.resumo-table td.num-cell { font-weight: 700; color: #0f3d27; white-space: nowrap; }
.conc-list { font-size: 8pt; color: #555; }
@media print {
  body { background: white; padding: 0; }
  .autos-card { box-shadow: none; border: 1px solid #c3e6cb; }
}
"""


def _detalhe_items(trecho: dict) -> str:
    items = ""
    for num, meta in sorted(trecho["abandonados"], key=lambda x: x[0]):
        items += (
            f'<li><span class="tag-aband">Autos {num:04d} '
            f'({meta["caracteristica"]} – {meta["empresa"]}) — abandonado</span></li>\n'
        )
    for num, meta in sorted(trecho["competitors"], key=lambda x: x[0]):
        items += (
            f'<li><span class="tag-conc">Autos {num:04d} '
            f'({meta["caracteristica"]} – {meta["empresa"]}) — em operação</span></li>\n'
        )
    return f'<ul class="detalhe-list">\n{items}</ul>' if items else ""


def html_chamamento_card(r: dict) -> str:
    num = r["autos_num"]
    badge_cls = "badge-adequado" if r["adequado"] else "badge-inadequado"
    badge_txt = "Adequado para Chamamento Público" if r["adequado"] else "Inadequado — Com Concorrência"

    rows = ""
    for t in r["trechos"]:
        sbadge = ('<span class="status-s">Desatendido pelo sistema</span>'
                  if t["status"] == "sistema"
                  else '<span class="status-c">Com concorrência</span>')
        detalhe = _detalhe_items(t)
        rows += (
            f'<tr><td class="par">{t["ini"]} &times; {t["fim"]}</td>'
            f"<td>{sbadge}{detalhe}</td></tr>\n"
        )

    return (
        f'<div class="autos-card">\n'
        f'<div class="autos-card-header">\n'
        f'  <span class="num">Autos {num:04d}</span>'
        f'  <span class="badge {badge_cls}">{badge_txt}</span>\n'
        f'  <div class="empresa-nome">{r["empresa"]} &mdash; {r["caracteristica"]}</div>\n'
        f'  <div class="desc">{r["descricao"]}</div>\n'
        f'</div>\n'
        f'<table class="trechos-table">\n'
        f'<thead><tr><th>Par de Cidades</th><th>Status / Detalhes</th></tr></thead>\n'
        f'<tbody>\n{rows}</tbody>\n</table>\n</div>\n'
    )


def build_chamamento_html() -> str:
    ts = datetime.now().strftime("%d/%m/%Y às %H:%M")

    def _inad_metrics(r):
        n_sis = sum(1 for t in r["trechos"] if t["status"] == "sistema")
        n_con = sum(1 for t in r["trechos"] if t["status"] == "concorrencia")
        total = n_sis + n_con
        pct = (n_sis / total * 100) if total else 0
        return n_sis, n_con, total, pct

    # Ordenação: menor % de desatendimento primeiro (mais concorrência), maior % por último
    inadequados_sorted = sorted(inadequados, key=lambda x: _inad_metrics(x)[3])

    cards_adequados = "".join(
        html_chamamento_card(r)
        for r in sorted(adequados, key=lambda x: (x["empresa"], x["autos_num"]))
    )
    cards_inadequados = "".join(html_chamamento_card(r) for r in inadequados_sorted)
    cards = (
        f'<div class="section-title" style="color:#0f4c2a; border-color:#1a7a45;">'
        f'Detalhamento dos Autos Adequados para Chamamento Público</div>\n'
        f'<p class="section-subtitle">{len(adequados)} autos — todos os trechos desatendidos pelo sistema, sem concorrência ativa.</p>\n'
        f'{cards_adequados}'
        f'<div class="section-title" style="color:#721c24; border-color:#c0392b;">'
        f'Detalhamento dos Autos Inadequados para Chamamento Público</div>\n'
        f'<p class="section-subtitle">{len(inadequados)} autos — possuem ao menos um trecho com concorrência de autos em operação.</p>\n'
        f'{cards_inadequados}'
    )

    # Tabela de adequados
    adeq_rows = ""
    for r in sorted(adequados, key=lambda x: (x["empresa"], x["autos_num"])):
        adeq_rows += (
            f'<tr><td class="num-cell">Autos {r["autos_num"]:04d}</td>'
            f'<td>{r["empresa"]}</td><td>{r["caracteristica"]}</td>'
            f'<td>{r["descricao"]}</td>'
            f'<td style="text-align:center">{len(r["trechos"])}</td></tr>\n'
        )

    # Tabela de inadequados com concorrência
    inad_rows = ""
    for r in inadequados_sorted:
        n_sis, n_con, total, pct = _inad_metrics(r)
        conc: dict = {}
        for t in r["trechos"]:
            for n, m in t["competitors"]:
                conc[n] = m
        conc_txt = "; ".join(
            f'Autos {n:04d} ({m["caracteristica"]} – {m["empresa"]} – {m["descricao"]})'
            for n, m in sorted(conc.items())
        )
        inad_rows += (
            f'<tr><td class="num-cell">Autos {r["autos_num"]:04d}</td>'
            f'<td>{r["empresa"]}</td><td>{r["caracteristica"]}</td>'
            f'<td>{r["descricao"]}</td>'
            f'<td style="text-align:center">{n_sis}</td>'
            f'<td style="text-align:center">{n_con}</td>'
            f'<td style="text-align:center">{pct:.0f}%</td>'
            f'<td class="conc-list">{conc_txt}</td></tr>\n'
        )

    adeq_section = (
        f'<div class="section-title">Autos Adequados para Chamamento Público</div>\n'
        f'<p class="section-subtitle">Total: {len(adequados)} autos &nbsp;|&nbsp; {total_trechos_adequados} trechos</p>\n'
        f'<table class="resumo-table">\n'
        f'<thead><tr><th>Autos</th><th>Empresa</th><th>Tipo de Serviço</th><th>Descrição</th><th>Trechos</th></tr></thead>\n'
        f'<tbody>\n{adeq_rows}</tbody>\n</table>\n'
        if adequados else ""
    )

    inad_section = (
        f'<div class="section-title">Autos Inadequados para Chamamento Público</div>\n'
        f'<p class="section-subtitle">Possuem ao menos um trecho com concorrência de autos em operação.</p>\n'
        f'<table class="resumo-table">\n'
        f'<thead><tr><th>Autos</th><th>Empresa</th><th>Tipo de Serviço</th><th>Descrição</th>'
        f'<th style="text-align:center">Trechos Desatendidos pelo Sistema</th>'
        f'<th style="text-align:center">Trechos com Concorrência</th>'
        f'<th style="text-align:center">% Desatendimento</th>'
        f'<th>Concorrência</th></tr></thead>\n'
        f'<tbody>\n{inad_rows}</tbody>\n</table>\n'
        if inadequados else ""
    )

    summary_html = (
        f'<div class="summary">\n'
        f'  <div class="summary-card"><div class="label">Autos analisados</div>'
        f'<div class="value">{len(chamamento_results)}</div></div>\n'
        f'  <div class="summary-card"><div class="label">Adequados para chamamento</div>'
        f'<div class="value" style="color:#0f4c2a">{len(adequados)}</div></div>\n'
        f'  <div class="summary-card"><div class="label">Inadequados (com concorrência)</div>'
        f'<div class="value" style="color:#721c24">{len(inadequados)}</div></div>\n'
        f'  <div class="summary-card"><div class="label">N&deg; de Trechos dos Autos adequados para chamamento</div>'
        f'<div class="value">{total_trechos_adequados}</div></div>\n'
        f'</div>\n'
    )

    return (
        f'<!DOCTYPE html>\n<html lang="pt-BR">\n<head>\n'
        f'  <meta charset="UTF-8">\n'
        f'  <title>Análise de Chamamento Público</title>\n'
        f'  <style>{CSS_CHAMAMENTO}</style>\n'
        f'</head>\n<body>\n'
        f'<div class="page-header">\n'
        f'  <h1>Análise de Chamamento Público</h1>\n'
        f'  <div class="meta">Período: {_periodo} &nbsp;|&nbsp; Gerado em {ts}</div>\n'
        f'</div>\n'
        f'{summary_html}'
        f'{adeq_section}'
        f'{inad_section}'
        f'{cards}'
        f'</body>\n</html>'
    )


# ---------------------------------------------------------------------------
# Salvar arquivos
# ---------------------------------------------------------------------------

txt_content = build_txt()
with open(BASE_DIR / "relatorio_desatendidos.txt", "w", encoding="utf-8") as f:
    f.write(txt_content)
print("[OK] relatorio_desatendidos.txt")

html_content = build_html()
with open(BASE_DIR / "relatorio_desatendidos.html", "w", encoding="utf-8") as f:
    f.write(html_content)
print("[OK] relatorio_desatendidos.html")

pdf_ok = False

# Tenta weasyprint (requer GTK no Windows)
try:
    from weasyprint import HTML as WP_HTML

    WP_HTML(string=html_content, base_url=str(BASE_DIR)).write_pdf(
        str(BASE_DIR / "relatorio_desatendidos.pdf")
    )
    print("[OK] relatorio_desatendidos.pdf (weasyprint)")
    pdf_ok = True
except Exception:
    pass

# Fallback: xhtml2pdf (puro Python, sem dependências de sistema)
if not pdf_ok:
    try:
        from xhtml2pdf import pisa

        with open(BASE_DIR / "relatorio_desatendidos.pdf", "wb") as pdf_file:
            result = pisa.CreatePDF(html_content, dest=pdf_file, encoding="utf-8")
        if not result.err:
            print("[OK] relatorio_desatendidos.pdf (xhtml2pdf)")
        else:
            print(f"[ERRO] xhtml2pdf reportou erros: {result.err}")
        pdf_ok = True
    except ImportError:
        pass

if not pdf_ok:
    print("[AVISO] Nenhuma biblioteca PDF disponivel. Instale: pip install xhtml2pdf")

# Chamamento
chamamento_html = build_chamamento_html()
with open(BASE_DIR / "relatorio_chamamento.html", "w", encoding="utf-8") as f:
    f.write(chamamento_html)
print("[OK] relatorio_chamamento.html")

pdf_ok_ch = False
try:
    from weasyprint import HTML as WP_HTML
    WP_HTML(string=chamamento_html, base_url=str(BASE_DIR)).write_pdf(
        str(BASE_DIR / "relatorio_chamamento.pdf")
    )
    print("[OK] relatorio_chamamento.pdf (weasyprint)")
    pdf_ok_ch = True
except Exception:
    pass

if not pdf_ok_ch:
    try:
        from xhtml2pdf import pisa
        with open(BASE_DIR / "relatorio_chamamento.pdf", "wb") as pdf_file:
            result = pisa.CreatePDF(chamamento_html, dest=pdf_file, encoding="utf-8")
        if not result.err:
            print("[OK] relatorio_chamamento.pdf (xhtml2pdf)")
        pdf_ok_ch = True
    except ImportError:
        pass

if not pdf_ok_ch:
    print("[AVISO] PDF chamamento nao gerado. Instale: pip install xhtml2pdf")

# ---------------------------------------------------------------------------
# Resumo terminal
# ---------------------------------------------------------------------------

print()
print("=" * 55)
print("RESUMO")
print("=" * 55)
print(f"  Empresas com pendencias              : {n_empresas}")
print(f"  Autos completamente desatendidos     : {total_completamente}")
print(f"  Autos parcialmente desatendidos      : {total_parcialmente}")
print(f"  Total de trechos desatendidos        : {total_trechos_desatendidos}")
print(f"  ---")
print(f"  Autos adequados p/ chamamento        : {len(adequados)}")
print(f"  Autos inadequados (com concorrencia) : {len(inadequados)}")
print(f"  Trechos dos autos adequados          : {total_trechos_adequados}")
print("=" * 55)
