PostureMonitorFinito

Sistema intelligente di monitoraggio della postura

01 — Nome del progetto e descrizione

PostureMonitorFinito è un sistema intelligente di monitoraggio posturale che utilizza un ESP32 e un sensore MPU6050 per rilevare l'inclinazione del corpo, classificare la postura e mostrare all'utente misurazioni e andamento nel tempo tramite una dashboard web.

02 — Il problema che stiamo risolvendo

Studenti, lavoratori e persone che trascorrono molto tempo seduti possono mantenere posizioni poco ergonomiche senza accorgersene. In assenza di un feedback, queste abitudini possono ripetersi e l'utente può avere difficoltà a riconoscere quando la propria inclinazione cambia o rimane fuori dai parametri impostati. PostureMonitorFinito vuole rendere queste variazioni più visibili e aiutare l'utente a prendere consapevolezza della propria postura; non è uno strumento diagnostico né sostituisce il parere di un professionista sanitario.

03 — Come funziona l'agente

Il sistema segue una sequenza di acquisizione, trasmissione, valutazione e visualizzazione.

Passo 1 — Rileva l'inclinazione

Il sensore MPU6050 rileva accelerazioni e movimento. L'ESP32 utilizza i dati del sensore per ricavare le misure di inclinazione denominate Pitch e Roll.

- Input: misure del sensore.
- Strumenti: MPU6050, ESP32, firmware sviluppato con Arduino IDE.
- Output: valori numerici di Pitch e Roll.

Passo 2 — Invia i dati al server

L'ESP32 invia i valori attraverso Wi-Fi al server online con una richiesta HTTP contenente un payload JSON.

Esempio di payload:

{
  "device_id": "ESP32_01",
  "pitch": 12.5,
  "roll": 4.2
}

- Input: device ID, Pitch, Roll.
- Strumenti: ESP32, Wi-Fi, HTTP, JSON.
- Decisione: il server deve ricevere una richiesta e dati nel formato previsto; dati mancanti o non validi non dovrebbero essere elaborati come una misurazione valida.

Passo 3 — Valuta i dati

Il backend Python/Flask riceve i valori e li confronta con le soglie configurate. La logica considera i valori di inclinazione e la durata della condizione per determinare lo stato posturale.

Configurazione attuale:

- Soglia Pitch: 10°

- Soglia Roll: 10°

- Tempo per confermare una postura scorretta: 5 secondi

- Timeout sensore: 3 secondi

- Strumenti: Python, Flask.

- Decisioni: valutare i valori rispetto alle soglie; distinguere la condizione normale da quella da osservare o scorretta; considerare la durata della condizione; segnalare dati non aggiornati se il dispositivo supera il timeout.

Passo 4 — Assegna uno stato

Il sistema mostra una classificazione:

- Corretta
- In osservazione
- Scorretta
- In attesa, quando non sono disponibili dati recenti o il sensore non risulta raggiungibile.

La classificazione è basata sulle soglie e sulle regole software del prototipo, non su una valutazione medica.

Passo 5 — Registra le misurazioni

Le misurazioni ricevute vengono registrate nel database SQLite, insieme ai dati disponibili come identificativo, valori, stato e timestamp.

- Strumenti: SQLite e SQLAlchemy.
- Output: storico delle misurazioni, interrogabile dal backend.

Nota sulla persistenza: attualmente il database è collocato in "/tmp/posture.db" su Render. Questo percorso è temporaneo e i dati possono andare persi in caso di riavvio o nuovo deployment.

Passo 6 — Mostra i risultati nella dashboard

La pagina web recupera i dati dalle API e li presenta in un'interfaccia. La dashboard include le sezioni Dashboard, Grafici, Storico e Assistente AI; la disponibilità e il comportamento effettivo delle singole funzionalità dipendono dalla versione del codice in deploy.

- Strumenti: HTML, CSS, JavaScript, Chart.js.
- Output: valori attuali, stato, grafici e storico.
- Aggiornamento: la pagina interroga il backend per aggiornare i dati senza richiedere un ricaricamento manuale.

Flusso sintetico

"MPU6050 → ESP32 → Wi-Fi/HTTP → API Flask → classificazione → SQLite → Dashboard"

API del progetto

Endpoint| Metodo| Funzione
"/"| GET| Restituisce la dashboard web.
"/api/postura"| POST| Riceve i dati inviati dall'ESP32.
"/api/stato"| GET| Restituisce l'ultimo stato posturale.
"/api/storico"| GET| Restituisce le ultime 100 misurazioni.
"/api/health"| GET| Controlla lo stato del server.

Tecnologie e strumenti

Tecnologia| Utilizzo
ESP32| Gestione dati e comunicazione Wi-Fi
MPU6050| Sensore di accelerazione e movimento
Arduino IDE| Programmazione del firmware ESP32
Wi-Fi, HTTP, JSON| Trasporto dei dati verso il backend
Python| Logica server
Flask| Server web e API REST
SQLAlchemy| Interazione ORM con il database
SQLite| Archivio misurazioni
HTML, CSS, JavaScript| Interfaccia web
Chart.js| Grafici
Gunicorn| Server applicativo
Render| Hosting del backend

04 — Fonti di dati e API utilizzate

Fonti dei dati

Fonte| Dati| Tipo| Note
MPU6050| Accelerazioni e movimento rilevati| Reali, da sensore fisico| Misura il movimento del dispositivo; non misura direttamente la curvatura anatomica della schiena.
ESP32| Pitch, Roll, identificativo dispositivo| Reali, derivati dai sensori| I valori dipendono dal montaggio, orientamento e calibrazione.
Backend Flask| Stato, descrizione e timestamp| Dati elaborati| Classificazioni prodotte dalla logica software.
Database SQLite| Misurazioni archiviate| Reali, registrate dal prototipo| Database su "/tmp" attualmente temporaneo.
Dashboard| Stato, grafici, storico| Dati reali provenienti dalle API| La dashboard visualizza i dati restituiti dal server.

API e servizi esterni

Il progetto usa API interne sviluppate per PostureMonitorFinito. Non è attualmente dichiarato l'uso di API commerciali esterne per il rilevamento della postura.

API/servizio| Uso| Dati simulati o reali
"POST /api/postura"| Riceve misure dall'ESP32| Reali durante l'uso del dispositivo
"GET /api/stato"| Legge lo stato più recente| Dati del dispositivo/database
"GET /api/storico"| Recupera le ultime 100 misure| Dati registrati
"GET /api/health"| Verifica lo stato del backend| Stato del servizio
Render| Hosting backend| Servizio di hosting; non genera dati posturali

Le API interne non hanno termini di servizio di terze parti. Render è utilizzato secondo i termini e i limiti del suo piano gratuito. Non è previsto l'uso commerciale di API esterne in questa versione.

05 — Limitazioni note e casi limite

- Inclinazione, non curvatura: il sensore rileva l'orientamento del dispositivo e non misura direttamente la curva anatomica della colonna vertebrale o del collo.
- Posizionamento: risultati diversi possono derivare da come il dispositivo viene fissato, dal suo orientamento o da uno spostamento durante l'uso.
- Calibrazione: le soglie fisse non sono necessariamente adatte a ogni persona, corporatura o attività.
- Movimenti dinamici: piegarsi volontariamente, camminare, ruotare il busto o cambiare posizione può produrre valori che non rappresentano una postura mantenuta a lungo.
- Connessione: senza Wi-Fi o con server non raggiungibile, i dati non possono essere visualizzati in tempo reale sul servizio online.
- Timeout: se il dispositivo non invia dati entro il periodo previsto, il sistema può mostrare "In attesa" o indicare che il sensore non è raggiungibile; ciò non significa necessariamente che il dispositivo sia guasto.
- Database temporaneo: SQLite su "/tmp" non garantisce la conservazione dei dati dopo riavvii o deployment.
- Dati non validi: valori mancanti, non numerici o richieste malformate possono essere rifiutati o non elaborati correttamente; la gestione completa va verificata con test.
- Limiti del prototipo: la classificazione è un'indicazione orientativa e non una diagnosi, una certificazione ergonomica o una garanzia di prevenzione dei disturbi.

06 — Revisione etica

Aspetto| Problema considerato| Decisione progettuale
Privacy| Le misurazioni posturali possono rivelare abitudini e routine dell'utente.| Raccogliere solo i dati necessari al funzionamento (ID dispositivo, valori posturali e timestamp); evitare di inserire dati identificativi personali nel payload del dispositivo.
Bias e inclusività| Soglie uguali potrebbero non essere adatte a tutte le persone, corporature, condizioni o attività.| Presentare le classificazioni come indicazioni basate su soglie configurate, non come giudizi universali; riconoscere la necessità di calibrazione e test su utenti e situazioni differenti.
Trasparenza| L'utente potrebbe interpretare "Corretta" o "Scorretta" come valutazione medica.| Esplicitare che lo stato deriva da Pitch/Roll, soglie e durata impostate nel software; il prototipo non effettua diagnosi.
Responsabilità| Un avviso errato o l'assenza di un avviso potrebbe indurre l'utente a fidarsi eccessivamente del sistema.| Non presentare il sistema come sostituto di un professionista sanitario; comunicare i limiti di misurazione e invitare a non basare decisioni mediche sui dati.
Affidabilità| Connessione o sensore possono interrompersi, rendendo i dati vecchi o incompleti.| Mostrare uno stato di attesa/non aggiornato quando i dati non arrivano, anziché far sembrare valido l'ultimo valore all'infinito.
Sicurezza dei dati| Il backend e la cronologia potrebbero essere accessibili se configurati in modo non sicuro.| Evitare dati personali non necessari, mantenere le credenziali fuori dal codice pubblico e verificare la configurazione di accesso e trasporto prima di un uso più ampio.

---

Stato del progetto

PostureMonitorFinito è un prototipo funzionante di monitoraggio dell'inclinazione con acquisizione da sensore, trasmissione Wi-Fi, classificazione software, archiviazione e dashboard web.

Le funzionalità, le soglie e le limitazioni descritte in questo documento devono essere confrontate con il codice e verificate durante i test. Il sistema è progettato per favorire la consapevolezza posturale e non per scopi diagnostici o terapeutici.
