# Univpm Piano Bot

Bot Telegram realizzato con Rasa per consultare il piano di studi LM-32.

## Avvio manuale

Servono tre finestre del Terminale. In tutte, entra nella cartella del progetto e attiva l'ambiente Conda:

```bash
cd /Users/antonio/Desktop/Univpm_Bot
conda activate rasa
```

### 1. Avvia ngrok

Nel primo Terminale:

```bash
ngrok http 5005
```

Lascia ngrok aperto. L'indirizzo HTTPS mostrato da ngrok deve corrispondere al dominio `webhook_url` in `credentials.yml`.

### 2. Avvia il server delle action

Nel secondo Terminale, carica il token dal file `.env` e avvia le action:

```bash
cd /Users/antonio/Desktop/Univpm_Bot
conda activate rasa
set -a
source .env
set +a
rasa run actions
```

### 3. Avvia Rasa

Nel terzo Terminale, carica la stessa variabile e avvia il bot:

```bash
cd /Users/antonio/Desktop/Univpm_Bot
conda activate rasa
set -a
source .env
set +a
rasa run --credentials credentials.yml --endpoints endpoints.yml --port 5005
```

Quando i tre servizi sono avviati, apri Telegram e scrivi al bot. I log di ciascun servizio restano visibili nel rispettivo Terminale.

## Configurazione del token Telegram

Il file `.env` deve trovarsi nella cartella del progetto e contenere il token, senza virgolette:

```dotenv
TELEGRAM_ACCESS_TOKEN=incolla_qui_il_token_del_bot
```

`credentials.yml` legge il token tramite `${TELEGRAM_ACCESS_TOKEN}`. Il file `.env` è escluso da Git: non condividere né caricare il token nel repository.

## Addestramento

Se modifichi i dati di training o la configurazione NLU/dialogo, riaddestra il modello dalla cartella del progetto:

```bash
conda activate rasa
rasa train
```

Poi riavvia i tre servizi.

## Arresto

Premi `Ctrl+C` in ciascuna delle tre finestre del Terminale per fermare ngrok, l'action server e Rasa.
