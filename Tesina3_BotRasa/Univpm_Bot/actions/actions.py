"""Azioni custom del bot UNIVPM LM-32.

Tutte le risposte vengono costruite leggendo dati/piano_lm32.yml: per
aggiornare un docente, un semestre o un programma basta modificare quel file
(il file viene riletto da solo quando cambia, senza riavviare l'action server).
"""
import difflib
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Text, Tuple

import yaml
from rasa_sdk import Action, Tracker
from rasa_sdk.events import SlotSet
from rasa_sdk.executor import CollectingDispatcher

# ---------------------------------------------------------------------------
# Caricamento dati
# ---------------------------------------------------------------------------
PIANO_PATH = Path(
    os.environ.get(
        "PIANO_PATH",
    Path(__file__).resolve().parent.parent / "data" / "piano_lm32.yml",
    )
)
_cache: Dict[str, Any] = {"mtime": None, "data": None}


def carica_piano() -> Dict[str, Any]:
    """Legge il YAML e lo riusa finché il file non cambia."""
    mtime = PIANO_PATH.stat().st_mtime
    if _cache["mtime"] != mtime:
        with open(PIANO_PATH, encoding="utf-8") as f:
            _cache["data"] = yaml.safe_load(f)
        _cache["mtime"] = mtime
    return _cache["data"]


def insegnamenti() -> Dict[str, Dict[str, Any]]:
    return carica_piano()["insegnamenti"]


def gruppi() -> Dict[str, Dict[str, Any]]:
    return carica_piano()["gruppi"]


# ---------------------------------------------------------------------------
# Utilità di formattazione
# ---------------------------------------------------------------------------
EMOJI_CORSO = {
    "Project Management e Business Intelligence": "📊",
    "Ricerca Operativa 2": "📐",
    "Organizzazione dell'Impresa": "🏢",
    "Lingua Straniera Livello Avanzato": "🌍",
    "Controllo non Lineare": "🎛️",
    "Dynamics and Control of Intelligent Robots and Vehicles": "🤖",
    "Intelligenza Artificiale": "🧠",
    "Software Security and Blockchain": "🔐",
    "Filtraggio e Controllo Ottimi di Sistemi Stocastici": "📈",
    "Big Data Analytics e Machine Learning": "📊",
    "Programmazione Avanzata": "💻",
    "Meccanica delle Macchine Automatiche": "⚙️",
    "Computer Vision e Deep Learning": "👁️",
    "Ethical Hacking": "🛡️",
    "Fisica Moderna per l'Ingegneria": "⚛️",
    "Digital Adaptive Circuits and Learning Systems": "📡",
    "Cybersecurity for Networks": "🌐",
    "Manutenzione Preventiva per la Robotica e l'Automazione Intelligente": "🦾",
    "Prova Finale": "🎓",
    "Tirocinio": "🧰",
    "Linguaggi di Programmazione": "🧩",
    "Sistemi Operativi Dedicati": "🖥️",
    "Controllo Avanzato, Ottimizzazione e Analisi di Processi": "⚙️",
    "Laboratorio di Meccatronica e Sistemi Cyber-Physical": "🦾",
    "Natural Language Processing e Generative AI": "✨",
    "Sistemi di Azionamento per l'Automazione e la Robotica": "⚡",
    "Advanced Cybersecurity for IT": "🔒",
    "Computer Graphics e Multimedia": "🎨",
    "New Generation Databases": "🗄️",
}


def nome_corso(v: Dict[str, Any]) -> str:
    nome = v["nome"]
    return f"{EMOJI_CORSO.get(nome, '📘')} {nome}"


def sem(ciclo: Optional[int]) -> str:
    return {1: "1° semestre", 2: "2° semestre"}.get(ciclo, "semestre non indicato")


def riga(v: Dict[str, Any], con_anno: bool = False) -> str:
    extra = f", {v['anno']}° anno" if con_anno else ""
    flag = " *" if not v.get("dati_completi", True) else ""
    return f"• {nome_corso(v)} ({v['cfu']} CFU, {sem(v.get('ciclo'))}{extra}){flag}"


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.lower().strip())


def trova_esame(valore: Optional[str]) -> Optional[str]:
    """Porta il valore estratto da Rasa alla chiave del YAML (anche con piccoli errori)."""
    if not valore:
        return None
    ins = insegnamenti()
    if valore in ins:
        return valore
    mappa = {}
    for k, v in ins.items():
        for s in [v["nome"]] + list(v.get("alias", [])):
            mappa[norm(s)] = k
    n = norm(valore)
    if n in mappa:
        return mappa[n]
    close = difflib.get_close_matches(n, list(mappa), n=1, cutoff=0.75)
    return mappa[close[0]] if close else None


def esami_nel_messaggio(tracker: Tracker) -> Tuple[List[str], List[str]]:
    """Chiavi riconosciute e testi non riconosciuti nell'ultimo messaggio."""
    chiavi, ignoti = [], []
    for val in tracker.get_latest_entity_values("esame"):
        k = trova_esame(val)
        if k and k not in chiavi:
            chiavi.append(k)
        elif not k:
            ignoti.append(val)
    return chiavi, ignoti


def elenco(lista: List[str]) -> str:
    return "\n".join(lista)


def bottoni_menu() -> List[Dict[str, str]]:
    return [
        {"title": "Piano primo anno", "payload": '/chiedi_piano_anno{"anno":"1"}'},
        {"title": "Piano secondo anno", "payload": '/chiedi_piano_anno{"anno":"2"}'},
        {"title": "Consigliami gli esami", "payload": "/chiedi_consiglio"},
    ]


def avviso_incompleti(testo_righe: List[str]) -> str:
    return "\n* dati del corso ancora incompleti" if any(r.endswith("*") for r in testo_righe) else ""


# ---------------------------------------------------------------------------
# 1. Piano di un anno
# ---------------------------------------------------------------------------
class ActionPianoAnno(Action):
    def name(self) -> Text:
        return "action_piano_anno"

    def run(self, dispatcher, tracker, domain):
        valori = list(tracker.get_latest_entity_values("anno"))
        anno = valori[0] if valori else tracker.get_slot("anno")
        if anno not in ("1", "2"):
            dispatcher.utter_message(
                text="Di quale anno vuoi vedere il piano?",
                buttons=[
                    {"title": "Primo anno", "payload": '/chiedi_piano_anno{"anno":"1"}'},
                    {"title": "Secondo anno", "payload": '/chiedi_piano_anno{"anno":"2"}'},
                ],
                button_type="vertical",
            )
            return []

        n = int(anno)
        ins = insegnamenti()
        parti = [f"PIANO DEL {n}° ANNO"]
        totale = 0
        righe_tutte: List[str] = []
        for g, info in gruppi().items():
            if info["anno"] != n:
                continue
            corsi = [v for v in ins.values() if v.get("gruppo") == g]
            if info["tipo"] == "fisso":
                cfu = sum(v["cfu"] for v in corsi)
                totale += cfu
                righe = [riga(v) for v in corsi]
                righe_tutte += righe
                parti.append(f"\nOBBLIGATORI ({cfu} CFU):\n{elenco(righe)}")
            elif len(corsi) == 1 and corsi[0].get("opzioni_lingua"):
                v = corsi[0]
                totale += info["cfu_totali"]
                parti.append(
                    f"\nLINGUA STRANIERA ({info['cfu_totali']} CFU, {sem(v.get('ciclo'))}): "
                    f"scegli tra {', '.join(v['opzioni_lingua'])}."
                )
            else:
                totale += info["cfu_totali"]
                righe = [riga(v) for v in corsi]
                righe_tutte += righe
                parti.append(
                    f"\nA SCELTA — {info['descrizione']} ({len(corsi)} opzioni):\n{elenco(righe)}"
                )
                if info.get("nota"):
                    parti.append(f"({info['nota']})")
        parti.append(f"\nTotale: {totale} CFU")
        testo = "\n".join(parti) + avviso_incompleti(righe_tutte)
        dispatcher.utter_message(text=testo)
        dispatcher.utter_message(
            text="Vuoi altro?",
            buttons=[
                {"title": "Piano secondo anno" if n == 1 else "Piano primo anno",
                 "payload": f'/chiedi_piano_anno{{"anno":"{2 if n == 1 else 1}"}}'},
                {"title": "Consigliami gli esami", "payload": "/chiedi_consiglio"},
                {"title": "Menu", "payload": "/torna_menu"},
            ],
            button_type="vertical",
        )
        dispatcher.utter_message(response="utter_disclaimer")
        return [SlotSet("anno", anno)]


# ---------------------------------------------------------------------------
# 2. Scheda e dettagli di un esame
# ---------------------------------------------------------------------------
ASPETTI = {
    "chiedi_info_esame": "scheda",
    "chiedi_docente": "docente",
    "chiedi_modalita_esame": "modalita",
    "chiedi_prerequisiti": "prerequisiti",
    "chiedi_programma": "programma",
    "chiedi_periodo": "periodo",
    "chiedi_testi": "testi",
}


def descrizione_flags(v: Dict[str, Any]) -> str:
    e = v.get("esame") or {}
    parti = []
    if e.get("scritto"):
        parti.append("scritto")
    if e.get("orale"):
        parti.append("orale")
    if e.get("progetto_gruppo"):
        dim = e.get("progetto_gruppo_dimensione")
        parti.append(f"progetto di gruppo ({dim})" if dim else "progetto di gruppo")
    elif e.get("progetto"):
        parti.append("progetto")
    if e.get("tesi"):
        parti.append("elaborato di tesi")
    return " + ".join(parti)


def esame_breve(v: Dict[str, Any]) -> str:
    """Descrizione corta dell'esame, es. 'orale + progetto di gruppo (4-5 persone)'."""
    e = v.get("esame") or {}
    tipo = e.get("tipo") or descrizione_flags(v)
    dim = e.get("progetto_gruppo_dimensione")
    if tipo and dim and dim not in tipo:
        tipo += f" ({dim})"
    return tipo


def testo_aspetto(aspetto: str, v: Dict[str, Any]) -> str:
    nome = nome_corso(v)
    incompleto = not v.get("dati_completi", True)
    nota = "\n\nPer questo corso non ho ancora tutti i dettagli: controlla il sito dell'ateneo." if incompleto else ""

    if aspetto == "docente":
        d = v.get("docente")
        if d:
            return f"Il docente di {nome} è {d}."
        return f"Per {nome} non ho il nome del docente titolare." + nota

    if aspetto == "periodo":
        p = v.get("periodo")
        base = f"{nome} è previsto al {v['anno']}° anno"
        if p:
            return f"{base}, {p[0].lower() + p[1:]}."
        if v.get("ciclo"):
            return f"{base}, {sem(v['ciclo'])}."
        return f"{base}, ma non ho il semestre." + nota

    if aspetto == "prerequisiti":
        pr = v.get("prerequisiti")
        if not pr:
            return f"Per {nome} non ho i prerequisiti." + nota
        return f"Prerequisiti di {nome}:\n" + elenco([f"• {p}" for p in pr])

    if aspetto == "programma":
        prog = v.get("programma")
        if not prog:
            return f"Per {nome} non ho il programma." + nota
        testo = f"{nome}"
        if v.get("obiettivo"):
            testo += f"\n{v['obiettivo']}"
        testo += "\n\nArgomenti principali:\n" + elenco([f"• {p}" for p in prog])
        if v.get("strumenti"):
            testo += "\n\nStrumenti: " + ", ".join(v["strumenti"])
        return testo

    if aspetto == "testi":
        t = v.get("testi")
        if not t:
            return f"Per {nome} non ho i testi consigliati." + nota
        return f"Testi di {nome}:\n" + elenco([f"• {x}" for x in t])

    if aspetto == "modalita":
        e = v.get("esame") or {}
        if not e.get("descrizione"):
            sintesi = descrizione_flags(v)
            extra = f" Nel piano risulta: {sintesi}." if sintesi else ""
            return f"Per {nome} non ho i dettagli sulla modalità d'esame.{extra}" + nota
        testo = f"Esame di {nome}: {esame_breve(v)}.\n\n{e['descrizione']}"
        if e.get("voto"):
            testo += f"\n\nVoto: {e['voto']}"
        if e.get("lingua_inglese"):
            testo += f"\n\n{e['lingua_inglese']}"
        return testo

    # scheda
    righe = [
        nome_corso(v),
        f"• Anno: {v['anno']}° — {v['periodo'] if v.get('periodo') else sem(v.get('ciclo'))}",
        f"• CFU: {v['cfu']}" + (f" ({v['ore']} ore)" if v.get("ore") else ""),
        f"• Docente: {v.get('docente') or 'non indicato'}",
    ]
    breve = esame_breve(v)
    if breve:
        righe.append(f"• Esame: {breve}")
    if v.get("obiettivo"):
        righe.append(f"\n{v['obiettivo']}")
    return "\n".join(righe) + nota


class ActionInfoEsame(Action):
    def name(self) -> Text:
        return "action_info_esame"

    def run(self, dispatcher, tracker, domain):
        chiavi, ignoti = esami_nel_messaggio(tracker)
        chiave = chiavi[0] if chiavi else trova_esame(tracker.get_slot("esame"))
        if not chiave:
            if ignoti:
                dispatcher.utter_message(
                    text=f"Non trovo nessun esame chiamato \"{ignoti[0]}\" nel piano. "
                         "Prova con il nome completo."
                )
            dispatcher.utter_message(response="utter_ask_esame")
            return []

        v = insegnamenti()[chiave]
        intent = tracker.latest_message.get("intent", {}).get("name", "chiedi_info_esame")
        aspetto = ASPETTI.get(intent, "scheda")
        bottoni = [
            {"title": "Programma", "payload": "/chiedi_programma"},
            {"title": "Modalità d'esame", "payload": "/chiedi_modalita_esame"},
            {"title": "Prerequisiti", "payload": "/chiedi_prerequisiti"},
            {"title": "Docente", "payload": "/chiedi_docente"},
        ]
        dispatcher.utter_message(
            text=testo_aspetto(aspetto, v), buttons=bottoni, button_type="vertical"
        )
        return [SlotSet("esame", chiave)]


# ---------------------------------------------------------------------------
# 3. Scelte obbligate e struttura delle scelte
# ---------------------------------------------------------------------------
class ActionScelteObbligate(Action):
    def name(self) -> Text:
        return "action_scelte_obbligate"

    def run(self, dispatcher, tracker, domain):
        ins = insegnamenti()
        parti = ["QUANTI ESAMI DEVI SCEGLIERE"]
        for n in (1, 2):
            parti.append(f"\n{n}° ANNO")
            for g, info in gruppi().items():
                if info["anno"] != n:
                    continue
                corsi = [v for v in ins.values() if v.get("gruppo") == g]
                if info["tipo"] == "fisso":
                    cfu = sum(v["cfu"] for v in corsi)
                    nomi = ", ".join(nome_corso(v) for v in corsi)
                    parti.append(f"• Obbligatori ({cfu} CFU): {nomi}")
                elif len(corsi) == 1 and corsi[0].get("opzioni_lingua"):
                    parti.append(f"• Lingua straniera ({info['cfu_totali']} CFU): una tra "
                                 f"{', '.join(corsi[0]['opzioni_lingua'])}")
                else:
                    n_sc = info["n_da_scegliere"]
                    esami = "esame" if n_sc == 1 else "esami"
                    tipo = "a scelta libera" if "libera" in g else "a scelta"
                    parti.append(f"• {n_sc} {esami} {tipo} su {len(corsi)} ({info['cfu_totali']} CFU)")
        dispatcher.utter_message(
            text="\n".join(parti),
            buttons=[
                {"title": "Elenco esami primo anno", "payload": '/chiedi_piano_anno{"anno":"1"}'},
                {"title": "Elenco esami secondo anno", "payload": '/chiedi_piano_anno{"anno":"2"}'},
                {"title": "Consigliami gli esami", "payload": "/chiedi_consiglio"},
            ],
            button_type="vertical",
        )
        return []


# ---------------------------------------------------------------------------
# 4. Esami a scelta libera
# ---------------------------------------------------------------------------
class ActionEsamiSceltaLibera(Action):
    def name(self) -> Text:
        return "action_esami_scelta_libera"

    def run(self, dispatcher, tracker, domain):
        info = gruppi()["anno1_scelta_libera"]
        corsi = [v for v in insegnamenti().values() if v.get("gruppo") == "anno1_scelta_libera"]
        proprio = [v for v in corsi if not v.get("corso_esterno")]
        esterni = [v for v in corsi if v.get("corso_esterno")]
        testo = (f"ESAMI A SCELTA LIBERA (devi sceglierne {info['n_da_scegliere']}, "
                 f"{info['cfu_totali']} CFU)\n\n"
                 f"Del tuo corso di laurea:\n{elenco([riga(v) for v in proprio])}")
        if esterni:
            testo += (f"\n\nDi altri corsi di laurea:\n{elenco([riga(v) for v in esterni])}\n"
                      f"{info.get('nota', '')}")
        dispatcher.utter_message(
            text=testo,
            buttons=[{"title": "Consigliami gli esami", "payload": "/chiedi_consiglio"},
                     {"title": "Menu", "payload": "/torna_menu"}],
            button_type="vertical",
        )
        return []


# ---------------------------------------------------------------------------
# 5. Tirocinio e prova finale
# ---------------------------------------------------------------------------
class ActionTirocinioTesi(Action):
    def name(self) -> Text:
        return "action_tirocinio_tesi"

    def run(self, dispatcher, tracker, domain):
        ins = insegnamenti()
        t, p = ins["tirocinio"], ins["prova_finale"]
        dispatcher.utter_message(text=(
            f"TIROCINIO ({t['cfu']} CFU, {t['ore']} ore, {t['anno']}° anno)\n"
            f"{t['obiettivo']}\n"
            f"Esame: {t['esame']['descrizione']}\n"
            f"Voto: {t['esame']['voto']}\n"
            f"Informazioni sui tirocini: {t.get('link', '')}"
        ))
        dispatcher.utter_message(text=(
            f"PROVA FINALE ({p['cfu']} CFU, {p['ore']} ore, {p['anno']}° anno)\n"
            f"{p['obiettivo']}\n"
            f"Per accedere: {p['prerequisiti'][0]}.\n"
            f"Voto: {p['esame']['voto']}\n"
            f"{p['esame'].get('lingua_inglese', '')}"
        ), buttons=[{"title": "Menu", "payload": "/torna_menu"}], button_type="vertical")
        return []


# ---------------------------------------------------------------------------
# 6. Filtri sugli esami
# ---------------------------------------------------------------------------
ETICHETTE_CARATTERISTICA = {
    "progetto": "con un progetto",
    "gruppo": "con progetto di gruppo",
    "scritto": "con una prova scritta",
    "orale": "solo orali (senza scritto né progetto)",
    "laboratorio": "con laboratorio",
}


def soddisfa(v: Dict[str, Any], caratteristica: str) -> bool:
    e = v.get("esame") or {}
    tags = set(v.get("tag", []))
    if caratteristica == "progetto":
        return bool(e.get("progetto"))
    if caratteristica == "gruppo":
        return e.get("progetto_gruppo") is True
    if caratteristica == "scritto":
        return bool(e.get("scritto"))
    if caratteristica == "orale":
        return bool(e.get("orale")) and not e.get("scritto") and not e.get("progetto")
    if caratteristica == "laboratorio":
        did = v.get("didattica") or {}
        return "laboratorio" in tags or any("lab" in k for k in did)
    return False


class ActionFiltraEsami(Action):
    def name(self) -> Text:
        return "action_filtra_esami"

    def run(self, dispatcher, tracker, domain):
        car = [c for c in dict.fromkeys(tracker.get_latest_entity_values("caratteristica"))
               if c in ETICHETTE_CARATTERISTICA]
        cicli = [c for c in tracker.get_latest_entity_values("ciclo") if c in ("primo", "secondo")]
        ciclo = {"primo": 1, "secondo": 2}.get(cicli[0]) if cicli else None

        if not car and ciclo is None:
            dispatcher.utter_message(
                text="Posso filtrare gli esami per semestre e per tipo di prova. Ad esempio: "
                     "\"esami con progetto di gruppo\", \"esami solo orali\" o \"esami del secondo semestre\"."
            )
            return []

        risultati = []
        for v in insegnamenti().values():
            if v.get("tipo") == "altro":
                continue
            if ciclo is not None and v.get("ciclo") != ciclo:
                continue
            if all(soddisfa(v, c) for c in car):
                risultati.append(v)

        criteri = [ETICHETTE_CARATTERISTICA[c] for c in car]
        if ciclo is not None:
            criteri.append(f"del {sem(ciclo)}")
        titolo = "Esami " + " ".join(criteri)

        if not risultati:
            dispatcher.utter_message(text=f"{titolo}: non ne ho trovati.")
            return []

        righe = []
        for n in (1, 2):
            gruppo = [riga(v, con_anno=False) for v in risultati if v["anno"] == n]
            if gruppo:
                righe.append(f"\n{n}° anno:\n{elenco(gruppo)}")
        testo = f"{titolo}:" + "".join(righe) + avviso_incompleti(
            [riga(v) for v in risultati]
        )
        dispatcher.utter_message(
            text=testo,
            buttons=[{"title": "Consigliami gli esami", "payload": "/chiedi_consiglio"},
                     {"title": "Menu", "payload": "/torna_menu"}],
            button_type="vertical",
        )
        return []


# ---------------------------------------------------------------------------
# 7. Confronto tra due esami
# ---------------------------------------------------------------------------
def blocco_confronto(v: Dict[str, Any]) -> str:
    e = v.get("esame") or {}
    righe = [
        nome_corso(v),
        f"• {v['anno']}° anno, {sem(v.get('ciclo'))}, {v['cfu']} CFU",
        f"• Docente: {v.get('docente') or 'non indicato'}",
        f"• Esame: {esame_breve(v) or 'non indicato'}",
    ]
    if v.get("tag"):
        righe.append("• Temi: " + ", ".join(t.replace("_", " ") for t in v["tag"][:5]))
    return "\n".join(righe)


def differenze(a: Dict[str, Any], b: Dict[str, Any]) -> List[str]:
    out = []
    na, nb = nome_corso(a), nome_corso(b)
    if a.get("ciclo") and b.get("ciclo") and a["ciclo"] != b["ciclo"]:
        out.append(f"{na} è al {sem(a['ciclo'])}, {nb} al {sem(b['ciclo'])}.")
    ea, eb = a.get("esame") or {}, b.get("esame") or {}
    if bool(ea.get("progetto")) != bool(eb.get("progetto")):
        solo = na if ea.get("progetto") else nb
        out.append(f"Il progetto c'è solo in {solo}.")
    elif ea.get("progetto_gruppo") is True and eb.get("progetto_gruppo") is not True:
        out.append(f"Il progetto di {na} è di gruppo.")
    elif eb.get("progetto_gruppo") is True and ea.get("progetto_gruppo") is not True:
        out.append(f"Il progetto di {nb} è di gruppo.")
    if bool(ea.get("scritto")) != bool(eb.get("scritto")):
        solo = na if ea.get("scritto") else nb
        out.append(f"La prova scritta c'è solo in {solo}.")
    if a.get("ambito") != b.get("ambito"):
        out.append(f"{na} è più vicino a {a.get('ambito')}, {nb} a {b.get('ambito')}.")
    return out


class ActionConfrontaEsami(Action):
    def name(self) -> Text:
        return "action_confronta_esami"

    def run(self, dispatcher, tracker, domain):
        chiavi, _ = esami_nel_messaggio(tracker)
        if len(chiavi) < 2:
            dispatcher.utter_message(
                text="Per confrontare due esami scrivili entrambi, ad esempio: "
                     "\"confronta Intelligenza Artificiale e Big Data Analytics\"."
            )
            return []
        ins = insegnamenti()
        a, b = ins[chiavi[0]], ins[chiavi[1]]
        testo = f"{blocco_confronto(a)}\n\n{blocco_confronto(b)}"
        diff = differenze(a, b)
        if diff:
            testo += "\n\nIn breve:\n" + elenco([f"• {d}" for d in diff])
        dispatcher.utter_message(text=testo, buttons=[
            {"title": "Consigliami gli esami", "payload": "/chiedi_consiglio"},
            {"title": "Menu", "payload": "/torna_menu"},
        ], button_type="vertical")
        return [SlotSet("esame", chiavi[0])]


# ---------------------------------------------------------------------------
# 8. Consiglio personalizzato (dopo il form)
# ---------------------------------------------------------------------------
AMBITO_TAGS = {
    "ai_dati": {"ai", "dati", "machine_learning", "data_mining", "data_science", "deep_learning",
                "computer_vision", "nlp", "generative_ai", "database", "data_warehouse", "immagini"},
    "controllo_robotica": {"controllo", "robotica", "automazione", "meccatronica", "veicoli_autonomi",
                           "azionamenti", "manutenzione", "cyber_physical", "mpc", "motori_elettrici",
                           "stocastico", "diagnosi", "prognosi"},
    "sicurezza": {"sicurezza", "cybersecurity", "blockchain", "hacking", "crittografia", "rischio"},
    "software": {"software", "programmazione", "web", "devops", "linguaggi", "sistemi_operativi",
                 "embedded", "tempo_reale", "logica", "prolog", "paradigmi"},
}
ETICHETTA_AMBITO = {
    "ai_dati": "AI e dati",
    "controllo_robotica": "controllo e robotica",
    "sicurezza": "sicurezza",
    "software": "software e programmazione",
}


def punteggio(v: Dict[str, Any], ambito: Optional[str], stile: Optional[str],
              semestre: Optional[str]) -> Tuple[float, List[str], bool]:
    tags = set(v.get("tag", []))
    e = v.get("esame") or {}
    score, motivi, tematico = 0.0, [], False

    match = sorted(tags & AMBITO_TAGS.get(ambito, set()))
    if match:
        tematico = True
        score += 3 + 0.5 * min(len(match) - 1, 2)
        motivi.append("temi: " + ", ".join(t.replace("_", " ") for t in match[:3]))

    descrizione_esame = f"{e.get('tipo', '')} {e.get('descrizione', '')}".lower()
    progetto_facoltativo = bool(e.get("progetto")) and "facoltativ" in descrizione_esame
    pratico = (
        "laboratorio" in tags
        or "pratico" in tags
        or bool(e.get("progetto_gruppo"))
        or (bool(e.get("progetto")) and not progetto_facoltativo)
    )
    if stile == "pratico" and pratico:
        score += 1
        motivi.append("include attività pratiche, laboratorio o progetto di gruppo")
    elif stile == "pratico" and progetto_facoltativo:
        score += 0.25
        motivi.append("prevede un progetto facoltativo")
    if stile == "teorico" and "teorico" in tags and not e.get("progetto"):
        score += 1
        motivi.append("impostazione teorica")

    ciclo = {"primo": 1, "secondo": 2}.get(semestre)
    if ciclo and v.get("ciclo") == ciclo:
        score += 1
        motivi.append(f"è nel {sem(ciclo)}")
    return score, motivi, tematico


def classifica(gruppo: str, ambito, stile, semestre, n: int, solo_semestre: bool = False):
    cand = [v for v in insegnamenti().values() if v.get("gruppo") == gruppo]
    ciclo = {"primo": 1, "secondo": 2}.get(semestre)
    if solo_semestre and ciclo:
        cand = [v for v in cand if v.get("ciclo") == ciclo]
    valutati = [(punteggio(v, ambito, stile, semestre), v) for v in cand]
    valutati.sort(key=lambda x: (-x[0][0], x[1]["nome"]))
    return valutati[:n]


def blocco_consigli(titolo: str, scelti, ambito: Optional[str] = None) -> str:
    righe = [titolo]
    for i, ((score, motivi, tematico), v) in enumerate(scelti, 1):
        esame = esame_breve(v)
        righe.append(f"{i}. {nome_corso(v)} — {v['cfu']} CFU, {sem(v.get('ciclo'))}")
        righe.append(f"   Perché: {'; '.join(motivi) if motivi else 'completa il piano (nessun altro esame è più vicino ai tuoi interessi)'}")
        if ambito and not tematico:
            righe.append(
                f"   Nota: è un'alternativa per completare la scelta, ma non è specifica per {ETICHETTA_AMBITO.get(ambito, ambito)}."
            )
        righe.append(f"   Esame: {esame}")
    return "\n".join(righe)


class ActionConsigliaEsami(Action):
    def name(self) -> Text:
        return "action_consiglia_esami"

    def run(self, dispatcher, tracker, domain):
        ambito = tracker.get_slot("ambito_interesse")
        stile = tracker.get_slot("stile_preferito")
        semestre = tracker.get_slot("semestre_preferito")
        if ambito not in AMBITO_TAGS:
            ambito = None

        preferenze = [ETICHETTA_AMBITO.get(ambito, "nessun tema")]
        if stile in ("teorico", "pratico"):
            preferenze.append(f"più {stile}" if stile == "pratico" else "più teorici")
        if semestre in ("primo", "secondo"):
            preferenze.append(f"{semestre} semestre")
        elif semestre == "indifferente":
            preferenze.append("piano completo")
        dispatcher.utter_message(text="Ecco cosa ti consiglio, in base a: " + ", ".join(preferenze) + ".")

        ins = insegnamenti()
        if semestre in ("primo", "secondo"):
            ciclo = {"primo": 1, "secondo": 2}[semestre]

            def esami_del_semestre(gruppo, titolo):
                scelti = classifica(gruppo, ambito, stile, semestre, 100, solo_semestre=True)
                if scelti:
                    dispatcher.utter_message(text=blocco_consigli(titolo, scelti, ambito))
                else:
                    dispatcher.utter_message(text=f"{titolo}\nNessuna opzione disponibile in questo semestre.")

            for anno, gruppo_fissi in ((1, "anno1_fissi"), (2, "anno2_fissi")):
                fissi = [v for v in ins.values()
                         if v.get("gruppo") == gruppo_fissi and v.get("ciclo") == ciclo]
                dispatcher.utter_message(text=(
                    f"ANNO {anno} — insegnamenti obbligatori del {sem(ciclo)}:\n"
                    + (elenco([riga(v) for v in fissi]) if fissi else "Nessun insegnamento obbligatorio indicato.")
                ))

                if anno == 1:
                    corso_lingua = next(v for v in ins.values() if v.get("gruppo") == "anno1_lingua")
                    if corso_lingua.get("ciclo") == ciclo:
                        lingua_gruppo = gruppi()["anno1_lingua"]
                        dispatcher.utter_message(text=(
                            f"LINGUA STRANIERA ({lingua_gruppo['cfu_totali']} CFU): scegli tra "
                            f"{', '.join(corso_lingua['opzioni_lingua'])}."
                        ))
                    esami_del_semestre(
                        "anno1_scelta_3_su_7",
                        f"ANNO 1 — opzioni del {sem(ciclo)} per la scelta 3 su 7:"
                    )
                    esami_del_semestre(
                        "anno1_scelta_libera",
                        f"ANNO 1 — opzioni del {sem(ciclo)} per la scelta libera:"
                    )
                else:
                    esami_del_semestre(
                        "anno2_scelta_3_su_7",
                        f"ANNO 2 — opzioni del {sem(ciclo)} per la scelta 3 su 7:"
                    )
                    esami_del_semestre(
                        "anno2_scelta_1_su_2",
                        f"ANNO 2 — opzioni del {sem(ciclo)} per la scelta 1 su 2:"
                    )

            dispatcher.utter_message(
                text=(f"Elenco limitato al {sem(ciclo)}. Le opzioni mostrate non costituiscono da sole "
                      "il piano completo annuale. Gli esami senza semestre indicato non compaiono in questo elenco.")
            )
        else:
            corsi_fissi1 = [v for v in ins.values() if v.get("gruppo") == "anno1_fissi"]
            cfu_fissi1 = sum(v.get("cfu", 0) for v in corsi_fissi1)
            dispatcher.utter_message(text=(
                f"PRIMO ANNO — insegnamenti obbligatori ({cfu_fissi1} CFU):\n"
                + elenco([riga(v) for v in corsi_fissi1])
            ))
            lingua_gruppo = gruppi()["anno1_lingua"]
            corso_lingua = next(v for v in ins.values() if v.get("gruppo") == "anno1_lingua")
            dispatcher.utter_message(text=(
                f"LINGUA STRANIERA ({lingua_gruppo['cfu_totali']} CFU, "
                f"{sem(corso_lingua.get('ciclo'))}): scegli tra "
                f"{', '.join(corso_lingua['opzioni_lingua'])}."
            ))

            sc3 = classifica("anno1_scelta_3_su_7", ambito, stile, semestre, 3)
            dispatcher.utter_message(text=blocco_consigli(
                "PRIMO ANNO — 3 esami a scelta (su 7):", sc3, ambito))
            libera = classifica("anno1_scelta_libera", ambito, stile, semestre, 1)
            extra = ""
            if any(v.get("corso_esterno") for _, v in libera):
                extra = "\n(Un corso di altro CdS: la non sovrapposizione delle lezioni non è garantita.)"
            dispatcher.utter_message(text=blocco_consigli(
                "PRIMO ANNO — esame a scelta libera (ne scegli 1):", libera, ambito) + extra)

            corsi_fissi2 = [v for v in ins.values() if v.get("gruppo") == "anno2_fissi"]
            cfu_fissi2 = sum(v.get("cfu", 0) for v in corsi_fissi2)
            dispatcher.utter_message(text=(
                f"SECONDO ANNO — insegnamenti obbligatori ({cfu_fissi2} CFU):\n"
                + elenco([riga(v) for v in corsi_fissi2])
            ))
            a2 = classifica("anno2_scelta_3_su_7", ambito, stile, semestre, 3)
            a2b = classifica("anno2_scelta_1_su_2", ambito, stile, semestre, 1)
            dispatcher.utter_message(text=blocco_consigli(
                "SECONDO ANNO — 3 esami a scelta (su 7):", a2, ambito) + "\n\n" +
                blocco_consigli("SECONDO ANNO — 1 esame a scelta (su 2):", a2b, ambito))
            dispatcher.utter_message(
                text="Piano completo: 60 CFU al primo anno + 60 CFU al secondo anno = 120 CFU."
            )

        dispatcher.utter_message(
            text="Sono suggerimenti basati su temi, tipo di esame e semestre, non una valutazione "
                 "della difficoltà. Vuoi approfondire un esame o rifare il consiglio?",
            buttons=[
                {"title": "Rifai il consiglio", "payload": "/chiedi_consiglio"},
                {"title": "Info su un esame", "payload": "/chiedi_info_esame"},
                {"title": "Menu", "payload": "/torna_menu"},
            ],
            button_type="vertical",
        )
        dispatcher.utter_message(response="utter_disclaimer")
        return [
            SlotSet("ambito_interesse", None),
            SlotSet("stile_preferito", None),
            SlotSet("semestre_preferito", None),
        ]
