"""
Extrai os trechos com venda de passagem permitida de todos os autos de linha.

Uso:
  python extrair_trechos.py                  # processa a pasta publicada completa
  python extrair_trechos.py --teste          # processa apenas os arquivos de exemplo do projeto
"""

import json
import csv
import sys
from pathlib import Path

PUBLISHED_DIR = r"J:\SUCOL\Apps\Tabela de Horários\04 - Publicado"
PROJECT_DIR   = r"c:\Projetos - Python\atendimento_trechos"
OUTPUT_CSV    = r"c:\Projetos - Python\atendimento_trechos\trechos_atendidos.csv"


def load_json(file_path: Path) -> dict:
    for enc in ('utf-8-sig', 'utf-8', 'latin-1'):
        try:
            with open(file_path, encoding=enc) as f:
                return json.load(f)
        except (UnicodeDecodeError, json.JSONDecodeError):
            continue
    raise ValueError(f"Não foi possível parsear {file_path}")


def get_sections(partidas: list) -> list:
    return [p for p in partidas if p.get('Secao') is True]


def extract_valid_pairs(sections: list, tarifas: list) -> list[tuple[str, str]]:
    """
    Mapeia Tarifas para pares de cidades usando ordenação triangular inferior:
    para j de 1..N-1, para i de 0..j-1 → par (sections[i], sections[j])
    Retorna apenas os pares onde a tarifa não é vazia (venda permitida).
    """
    n = len(sections)
    pairs = []
    idx = 0
    for j in range(1, n):
        for i in range(j):
            if idx < len(tarifas) and tarifas[idx].strip():
                pairs.append((sections[i]['Cidade'], sections[j]['Cidade']))
            idx += 1
    return pairs


def get_status(info: dict) -> str:
    tipo_tabela = str(info.get('TipoTabela', '') or '')
    obs         = str(info.get('ObservacaoRodapeTabela', '') or '')
    if tipo_tabela == '4' or 'paralisad' in obs.lower():
        return 'PARALISADO'
    return 'CONSTA_OPERACAO'


def process_file(file_path: Path) -> list[dict]:
    data = load_json(file_path)

    info    = data.get('Info', {})
    autos   = int(info.get('Autos', 0))
    letra   = info.get('LetraItinerario', '')
    origem  = info.get('Origem', '')
    ano     = info.get('AnoOrigem', '')
    c_org   = info.get('CidadeOrigem', '')
    c_dst   = info.get('CidadeDestino', '')

    n_autos    = f"{autos:04d}{letra}"
    nome_autos = f"{autos:04d}/{origem}/{ano}"
    itinerario = letra
    descricao  = f"{c_org} X {c_dst}"
    status     = get_status(info)

    ida      = data.get('Ida', {})
    sections = get_sections(ida.get('Partidas', []))
    tarifas  = ida.get('Tarifas', [])

    rows = []
    for cidade_ini, cidade_fim in extract_valid_pairs(sections, tarifas):
        rows.append({
            'CIDADE_INI': cidade_ini,
            'CIDADE_FIM': cidade_fim,
            'N_AUTOS':    n_autos,
            'NOME_AUTOS': nome_autos,
            'ITINERARIO': itinerario,
            'DESCRICAO':  descricao,
            'STATUS':     status,
        })
    return rows


def process_folder(base_dir: str) -> list[dict]:
    all_rows = []
    errors   = []

    for folder in sorted(Path(base_dir).iterdir()):
        if not folder.is_dir():
            continue

        # Na pasta publicada todos os arquivos são .txt; .json aceito como fallback
        files = sorted(folder.glob('*.txt')) + sorted(folder.glob('*.json'))
        if not files:
            print(f"  AVISO: nenhum arquivo em {folder.name}")
            continue

        file_path = files[-1]
        try:
            rows = process_file(file_path)
            all_rows.extend(rows)
        except Exception as e:
            errors.append(f"{folder.name}: {e}")

    for err in errors:
        print(f"  ERRO: {err}")

    return all_rows


def process_loose_files(base_dir: str) -> list[dict]:
    """Processa arquivos .txt/.json soltos na pasta (modo teste)."""
    all_rows = []
    errors   = []

    candidates = sorted(Path(base_dir).glob('*.txt')) + sorted(Path(base_dir).glob('*.json'))
    for file_path in candidates:
        try:
            rows = process_file(file_path)
            if rows:
                n_autos = rows[0]['N_AUTOS']
                print(f"  {file_path.name}: {len(rows)} pares validos  ({n_autos})")
                all_rows.extend(rows)
        except Exception as e:
            # Silently skip non-JSON files (requirements.txt, reports, etc.)
            if 'Não foi possível parsear' not in str(e):
                errors.append(f"{file_path.name}: {e}")

    for err in errors:
        print(f"  ERRO: {err}")

    return all_rows


def write_csv(rows: list[dict], output: str) -> None:
    fieldnames = ['CIDADE_INI', 'CIDADE_FIM', 'N_AUTOS', 'NOME_AUTOS', 'ITINERARIO', 'DESCRICAO', 'STATUS']
    with open(output, 'w', newline='', encoding='utf-8-sig') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, delimiter=';')
        writer.writeheader()
        writer.writerows(rows)


def print_test_check(rows: list[dict]) -> None:
    print("\n--- Verificação dos casos de teste ---")
    checks = [
        # (n_autos, cidade_ini, cidade_fim, deve_aparecer)
        ('0049A', 'Osasco',          'São Paulo',        False),
        ('0049A', 'Osasco',          'Limeira',          True),
        ('0049A', 'São Paulo',       'Limeira',          True),
        ('0069A', 'Piracicaba',      'Águas de São Pedro', False),
        ('0069A', 'Águas de São Pedro', 'São Pedro',     False),
        ('0069A', 'São Manuel',      'Barra Bonita',     False),
        ('0069A', 'Barra Bonita',    'Jaú',              False),
        ('0069A', 'Piracicaba',      'Santa Maria da Serra', True),
        ('0001A', 'Jundiaí',         'Franco da Rocha',  True),
        ('4262A', 'Assis',           'Echaporã',         False),
        ('4262A', 'Assis',           'Marília',          False),
        ('4262A', 'Echaporã',        'Marília',          False),
        ('4262A', 'Marília',         'Bauru',            False),
        ('4262A', 'Presidente Prudente', 'Assis',        True),
        ('4262A', 'Maracaí',         'Bauru',            True),
    ]
    pair_set = {(r['N_AUTOS'], r['CIDADE_INI'], r['CIDADE_FIM']) for r in rows}

    ok = 0
    fail = 0
    for n_autos, ci, cf, esperado in checks:
        presente = (n_autos, ci, cf) in pair_set
        status = 'OK' if presente == esperado else 'FALHOU'
        if status == 'OK':
            ok += 1
        else:
            fail += 1
        sinal = 'OK' if status == 'OK' else 'XX'
        esperado_str = 'deve aparecer' if esperado else 'NÃO deve aparecer'
        print(f"  [{sinal}] {n_autos}  {ci} x {cf}  ({esperado_str})")

    print(f"\nResultado: {ok} OK, {fail} falha(s)")



def main():
    modo_teste = '--teste' in sys.argv

    if modo_teste:
        print(f"Modo TESTE - processando arquivos soltos em:\n  {PROJECT_DIR}\n")
        rows = process_loose_files(PROJECT_DIR)
    else:
        print(f"Processando pasta publicada:\n  {PUBLISHED_DIR}\n"  )
        rows = process_folder(PUBLISHED_DIR)

    write_csv(rows, OUTPUT_CSV)
    print(f"\nTotal: {len(rows)} pares validos -> {OUTPUT_CSV}")

    if modo_teste:
        print_test_check(rows)


if __name__ == '__main__':
    main()
