import os, json, re, csv
from datetime import datetime

BASE_DIR = r"J:\SUCOL\Apps\Tabela de Horários\04 - Publicado"
OUTPUT_CSV = os.path.join(os.path.dirname(__file__), "resultado_tabelas.csv")

FOLDER_PATTERN = re.compile(r'^(\d{4}[A-Za-z])')

MESES = {
    'janeiro': '01', 'fevereiro': '02', 'marco': '03', 'março': '03',
    'abril': '04', 'maio': '05', 'junho': '06', 'julho': '07',
    'agosto': '08', 'setembro': '09', 'outubro': '10',
    'novembro': '11', 'dezembro': '12'
}


def get_most_recent_txt(folder_path):
    files = [
        os.path.join(folder_path, f) for f in os.listdir(folder_path)
        if f.lower().endswith('.txt') and os.path.isfile(os.path.join(folder_path, f))
    ]
    if not files:
        return None
    return sorted(files, key=os.path.getmtime, reverse=True)


def fmt_date(date_str):
    try:
        return datetime.strptime(date_str, '%Y-%m-%d').strftime('%d/%m/%Y')
    except Exception:
        return date_str


def extract_par_date(text):
    m = re.search(r'DOE de (\d{1,2}) de (\w+) de (\d{4})', text, re.IGNORECASE)
    if m:
        d, mes, y = m.groups()
        mes_norm = mes.lower().replace('ç', 'c').replace('á', 'a').replace('é', 'e')
        return f"{d.zfill(2)}/{MESES.get(mes_norm, '??')}/{y}"
    m = re.search(r'DOE de (\d{2}/\d{2}/\d{4})', text)
    if m:
        return m.group(1)
    return None


rows = []
erros = []

for entry in sorted(os.scandir(BASE_DIR), key=lambda e: e.name):
    if not entry.is_dir():
        continue
    m = FOLDER_PATTERN.match(entry.name)
    if not m:
        continue

    n_autos = m.group(1).upper()
    txt_list = get_most_recent_txt(entry.path)

    if not txt_list:
        rows.append([n_autos, 'SEM TXT', 'SEM TXT', 'SEM TXT', 'SEM TXT'])
        continue

    data = None
    txt = None
    last_err = None
    for candidate in txt_list:
        for enc in ('utf-8-sig', 'utf-8', 'latin-1'):
            try:
                with open(candidate, 'r', encoding=enc) as f:
                    data = json.load(f)
                txt = candidate
                break
            except Exception as e:
                last_err = e
        if data is not None:
            break

    if data is None:
        erros.append(f"{n_autos}: nenhum TXT válido — último erro: {last_err}")
        rows.append([n_autos, 'ERRO LEITURA', 'ERRO LEITURA', 'ERRO LEITURA', 'ERRO LEITURA'])
        continue

    info = data.get('Info', {})
    autos_num = str(info.get('Autos', '') or '').zfill(4)
    letra = str(info.get('LetraItinerario', '') or '')
    origem = str(info.get('Origem', '') or '')
    ano = str(info.get('AnoOrigem', '') or '')
    nome = f"{autos_num}/{origem}/{ano}"
    pub = fmt_date(info.get('DataPublicacao', ''))
    tipo_tabela = str(info.get('TipoTabela', '') or '')
    obs = str(info.get('ObservacaoRodapeTabela', '') or '')

    is_paralisado = (tipo_tabela == '4') or ('paralisad' in obs.lower())

    if is_paralisado:
        par_dt = extract_par_date(obs) or pub
        rows.append([n_autos, nome, letra, 'PARALISADO', par_dt])
    else:
        rows.append([n_autos, nome, letra, 'CONSTA_OPERAÇÃO', pub])

with open(OUTPUT_CSV, 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.writer(f, delimiter=';')
    w.writerow(['N_AUTOS', 'NOME_AUTOS', 'ITINERARIO', 'STATUS_TABELA', 'DATA_APROVACAO'])
    w.writerows(rows)

print(f"CSV gerado: {OUTPUT_CSV}")
print(f"Total de linhas: {len(rows)}")
print(f"  Consta operação: {sum(1 for r in rows if r[3] == 'CONSTA_OPERAÇÃO')}")
print(f"  Paralisadas:     {sum(1 for r in rows if r[3] == 'PARALISADO')}")
print(f"  Sem TXT:         {sum(1 for r in rows if r[3] == 'SEM TXT')}")

if erros:
    print(f"\nErros encontrados ({len(erros)}):")
    for e in erros:
        print(f"  {e}")
