# Ground truth per i manuali di dieci automobili

Il file `data/ground_truth.csv` è in UTF-8, con virgola come separatore. Ogni riga rappresenta una domanda. I percorsi si risolvono dalla radice del progetto.

| ID | Gruppo | Casi | Scopo |
| --- | --- | ---: | --- |
| Q001–Q040 | test | 40 | Quattro domande testuali per auto con risposta nei manuali |
| Q041–Q050 | test | 10 | Una domanda con immagine per auto |
| Q051–Q060 | test | 10 | Una domanda per auto che richiede dati assenti dal manuale |
| Q061–Q067 | development | 7 | Prove già utilizzate durante lo sviluppo |

Per confrontare le versioni del RAG usa i 60 casi di test. Tieni separati i risultati di sviluppo. Le domande sono nuove, ma alcune condividono argomenti o pagine. La suddivisione riguarda le domande, non i modelli di auto.

## Che cosa inviare al RAG

Usa `question` per tutte le righe. Quando `input_type` vale `multimodal`, carica anche il PNG indicato in `input_image` e passa il contenuto dell’immagine al sistema. Il percorso da solo non comunica al modello cosa si vede nella foto. Lascia che il RAG selezioni il manuale e recuperi le fonti. Tieni le altre colonne fuori dal prompt e dai filtri di ricerca durante la prova.

## Come leggere i risultati attesi

- `question_id` identifica la domanda. `brand`, `model`, `category` e `doc_id` identificano la vettura e il relativo manuale in `data/pdf/<doc_id>.pdf`. Nei casi fuori ambito il manuale identifica solo la vettura menzionata.
- `expected_answer` è una risposta di riferimento sintetica, da confrontare per contenuto. Sono ammesse formulazioni equivalenti.
- `expected_pages` contiene le pagine PDF a partire da 1, comprese le eventuali pagine di supporto. La numerazione stampata può essere diversa. Per i blocchi di testo controlla se la pagina cade tra `page` e `page_end` dello stesso documento.
- `expected_figures` contiene gli identificativi delle figure complete in `data/figures/<fig_id>.png`. Un elenco vuoto per una domanda testuale indica che non è richiesto un confronto visivo. Entrambe le colonne di riferimenti sono liste JSON, leggibili con `json.loads`.
- `question_type` distingue fatti, procedure, avvertenze, casi a più passaggi, domande visive e casi fuori ambito. `difficulty` è una stima qualitativa. `split` separa test e sviluppo.
- Se `in_scope` è falso, il manuale non consente di ricavare il dato. Valuta se il sistema lo dichiara senza inventare una risposta. Escludi questi casi dalle metriche sul recupero di pagine e figure.

## Origine e limiti delle immagini

I dieci PNG sono dettagli estratti direttamente dai PDF del progetto, senza didascalie esplicative. Provengono dagli stessi manuali indicizzati. Questa prova misura il riconoscimento su illustrazioni del manuale. Per misurare la capacità di interpretare fotografie reali servirebbe un insieme indipendente di scatti. Tieni `data/query_images` separata da `data/figures` ed escludila dall’indicizzazione.

| ID | Veicolo | Pagina PDF di origine | Dettaglio | Pagina di supporto per la spia |
| --- | --- | ---: | --- | ---: |
| Q041 | Audi A4 | 16 | Avvertimento stanchezza | 167 |
| Q042 | BMW Serie 3 | 301 | Prese USB posteriori | |
| Q043 | Fiat Tipo | 23 | Selettore e regolazione degli specchi | |
| Q044 | Mercedes Classe C | 263 | Ventilazione del sedile | |
| Q045 | Tesla Model 3 | 41 | Console posteriore | |
| Q046 | Audi Q5 | 17 | Livello del liquido lavacristalli | 325 |
| Q047 | BMW X1 | 194 | Interruttore del tergilunotto | |
| Q048 | Fiat 500X | 60 | Luce retronebbia | 30 |
| Q049 | Mercedes GLA | 252 | Memoria delle regolazioni | |
| Q050 | Tesla Model Y | 38 | Pulsante del portellone | |

Per le tre spie, valuta separatamente il recupero della legenda visiva e del testo di supporto. Nell’indice verificato la pagina 60 della Fiat 500X è presente come figura senza un blocco testuale corrispondente. Le legende delle due Audi sono rappresentate solo parzialmente nel testo indicizzato.

## Lettura nel notebook

La cella 13 contiene l’assegnazione di `QA_CSV`. Per caricare il file si può impostare `QA_CSV = BASE_DIR / "data" / "ground_truth.csv"` e rieseguire le celle 13 e 15. La cella 15 legge i dati e mostra un’anteprima. La prova con immagini in ingresso richiede anche il collegamento di `input_image` alla procedura di interrogazione.
