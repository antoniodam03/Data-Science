import pandas as pd
from collections import Counter


# PARAMETRI

CSV_PATH = 'Dragonball_Z_fights.csv'
OUTPUT_PATH = 'scontri.csv'


# 1. CARICAMENTO E PULIZIA

NAME_COLS = [f'Name{i}' for i in range(1, 15)]
STATE_COLS = [f'State{i}' for i in range(1, 15)]
colonne = (['id', 'fight', 'charactersGood', 'charactersBad',
            'info', 'subSaga', 'include', 'anime']
           + STATE_COLS + NAME_COLS)

df = pd.read_csv(CSV_PATH)[colonne].copy()

for col in df.columns:                      # spazi iniziali e finali
    if col != 'id':
        df[col] = df[col].map(lambda x: x.strip() if isinstance(x, str) else x)

df.loc[df['id'] == 120, 'Name1'] = 'Gohan'  # il CSV riporta Goku, lo scontro è Gohan
df = df.replace({'Kong Cold': 'King Cold',  # errori
                 'Southern Surpreme Kai': 'Southern Supreme Kai'})


# 2. ASSEGNAZIONE DEI LATI

# Righe corrette a mano.
# 169/195: Good Buu; 177/179: Goku + Vegeta (State "Vegito...") -> nodo Vegito nuovo.
OVERRIDE_LATI = {
    9:   (['Piccolo'], ['Clone Piccolo']),
    14:  (['Krillin'], ['Saibaman'] * 4),
    72:  (['Piccolo'], ['The Spice Boys', 'Master Roshi', 'Chi-Chi', 'Yamcha']),
    128: (['Future Trunks'], ['Future Android 17', 'Future Android 18']),
    169: (['Good (Majin) Buu'], ['Evil Buu']),
    177: (['Vegito'], ['Buu']),
    179: (['Vegito'], ['Buu']),
    195: (['Good (Majin) Buu'], ['Buu']),
}
ID_FUSIONE = {177, 179}   # qui i nomi del CSV sono 1 in più di quelli assegnati

lati_raw = {}
for _, row in df.iterrows():
    fid = row['id']
    nomi_csv = [row[c] for c in NAME_COLS if pd.notna(row[c])]

    if fid in OVERRIDE_LATI:
        good_raw, bad_raw = (list(l) for l in OVERRIDE_LATI[fid])
    else:
        good_str, bad_str = str(row['charactersGood']), str(row['charactersBad'])
        good_raw, bad_raw = [], []
        for nome in nomi_csv:
            in_good, in_bad = nome in good_str, nome in bad_str
            if in_good and not in_bad:
                good_raw.append(nome)
            elif in_bad and not in_good:
                bad_raw.append(nome)
            else:
                raise ValueError(f"Scontro {fid}: impossibile assegnare '{nome}' a un lato")

    atteso = len(nomi_csv) - (1 if fid in ID_FUSIONE else 0)
    if len(good_raw) + len(bad_raw) != atteso:
        raise ValueError(f"Scontro {fid}: nomi assegnati != nomi nel CSV")
    lati_raw[fid] = (good_raw, bad_raw)


# 3. NORMALIZZAZIONE DEI NOMI E TIPO DI NODO
MAPPA_NOMI = {
    'Future Android 17': 'Android 17',
    'Future Android 18': 'Android 18',
    'Future Cell': 'Cell',
    'Evil Buu': 'Buu',
    'Good (Majin) Buu': 'Good Buu',
}
# "The Spice Boys" (scritto come gruppo nel CSV) viene espanso nei 4 membri:
# si assume che partecipino tutti e quattro (righe 67, 70, 72).
SPICE_BOYS = {'The Spice Boys': ['Spice', 'Salt', 'Mustard', 'Vinegar']}

# Gruppi anonimi: un solo nodo, contato una volta per scontro
GRUPPI = {'Saibaman', 'Cell Jr.'}
ANONIMI = {'Namekian', "King Cold's soldier", 'Robbers', 'Other World Warrior'}

def tipo_nodo(nodo):
    return 'gruppo' if nodo in GRUPPI else 'anonimo' if nodo in ANONIMI else 'individuale'

def normalizza(lista_raw):
    nodi = []
    for n in lista_raw:
        if n in SPICE_BOYS:
            nodi += SPICE_BOYS[n]
        else:
            nodi.append(MAPPA_NOMI.get(n, n))
    return list(dict.fromkeys(nodi))        # elimina scontri duplicati 


# 4. CSV PULITO (una riga per partecipazione)

meta = df.set_index('id')[['fight', 'subSaga', 'include', 'info', 'anime']]
righe = []
for fid, (good_raw, bad_raw) in lati_raw.items():
    good, bad = normalizza(good_raw), normalizza(bad_raw)
    if set(good) & set(bad):
        raise ValueError(f"Scontro {fid}: lo stesso nodo compare su entrambi i lati")
    if not good or not bad:
        raise ValueError(f"Scontro {fid}: uno dei due lati è vuoto")
    for lato, nodi in (('good', good), ('bad', bad)):
        for nodo in nodi:
            righe.append({'id': fid, 'fight': meta.loc[fid, 'fight'],
                          'nodo': nodo, 'tipo_nodo': tipo_nodo(nodo), 'lato': lato,
                          'subSaga': meta.loc[fid, 'subSaga'],
                          'include': meta.loc[fid, 'include'],
                          'info': meta.loc[fid, 'info'],
                          'anime': meta.loc[fid, 'anime']})

out = pd.DataFrame(righe)
out.to_csv(OUTPUT_PATH, index=False)
print(f"Creato {OUTPUT_PATH}: {len(out)} righe, {out['id'].nunique()} scontri, {out['nodo'].nunique()} nodi.")