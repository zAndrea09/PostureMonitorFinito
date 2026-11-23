
from flask import Flask, request, jsonify, render_template
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime, timezone
from pathlib import Path
import math
import time
import os

# ==================================================
# 1. CONFIGURAZIONE FLASK
# ==================================================

app = Flask(__name__)

# ==================================================
# 2. CONFIGURAZIONE DATABASE
# ==================================================

BASE_DIR = Path(__file__).resolve().parent

DATABASE_DIR = BASE_DIR.parent / "DATABASE"
DATABASE_DIR.mkdir(parents=True, exist_ok=True)

DATABASE_PATH = DATABASE_DIR / "posture.db"

app.config["SQLALCHEMY_DATABASE_URI"] = (
    "sqlite:///" + DATABASE_PATH.as_posix()
)

app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db = SQLAlchemy(app)


# ==================================================
# 3. MODELLO DATABASE
# ==================================================

class Postura(db.Model):

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    device_id = db.Column(
        db.String(50),
        nullable=False,
        index=True
    )

    pitch = db.Column(
        db.Float,
        nullable=False
    )

    roll = db.Column(
        db.Float,
        nullable=False
    )

    stato = db.Column(
        db.String(30),
        nullable=False
    )

    descrizione = db.Column(
        db.String(200),
        nullable=False
    )

    timestamp = db.Column(
        db.DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc)
    )


# ==================================================
# 4. CONFIGURAZIONE ANALISI POSTURA
# ==================================================

SOGLIA_PITCH = 10
SOGLIA_ROLL = 10

TEMPO_POSTURA_SCORRETTA = 5

TIMEOUT_SENSORE = 3

# Memoria temporanea dei dispositivi
monitor_dispositivi = {}


# ==================================================
# 5. FUNZIONE ANALISI POSTURA
# ==================================================

def analizza_postura(device_id, pitch, roll):

    adesso = time.monotonic()

    inclinazione = (
        abs(pitch) > SOGLIA_PITCH
        or abs(roll) > SOGLIA_ROLL
    )

    dispositivo = monitor_dispositivi.get(
        device_id,
        {
            "inizio_scorr": None,
            "ultimo_dato": adesso
        }
    )

    # Controllo interruzione sensore
    if adesso - dispositivo["ultimo_dato"] > TIMEOUT_SENSORE:
        dispositivo["inizio_scorr"] = None

    dispositivo["ultimo_dato"] = adesso

    durata = 0

    if inclinazione:

        if dispositivo["inizio_scorr"] is None:
            dispositivo["inizio_scorr"] = adesso

        durata = (
            adesso - dispositivo["inizio_scorr"]
        )

        if durata >= TEMPO_POSTURA_SCORRETTA:

            stato = "Scorretta"

            if abs(pitch) > SOGLIA_PITCH:
                descrizione = (
                    "Possibile inclinazione in avanti o indietro"
                )
            else:
                descrizione = (
                    "Possibile inclinazione laterale"
                )

        else:

            stato = "In osservazione"

            descrizione = (
                "Inclinazione fuori soglia. "
                "Verifica in corso..."
            )

    else:

        dispositivo["inizio_scorr"] = None

        stato = "Corretta"

        descrizione = (
            "Postura nella zona di riferimento"
        )

    monitor_dispositivi[device_id] = dispositivo

    return {
        "stato": stato,
        "descrizione": descrizione,
        "durata": round(durata, 2)
    }


# ==================================================
# 6. API RICEZIONE DATI ESP32
# ==================================================

@app.route("/api/postura", methods=["POST"])
def ricevi_dati():

    dati = request.get_json(silent=True)

    if not isinstance(dati, dict):

        return jsonify({
            "success": False,
            "errore": "JSON non valido"
        }), 400

    try:

        pitch = float(dati["pitch"])
        roll = float(dati["roll"])

        device_id = str(
            dati.get("device_id", "ESP32")
        )[:50]

        if not device_id.strip():
            raise ValueError("Device ID non valido")

        if not math.isfinite(pitch) or not math.isfinite(roll):
            raise ValueError("Valori non validi")

        if abs(pitch) > 180 or abs(roll) > 180:
            raise ValueError("Angoli fuori intervallo")

    except (KeyError, TypeError, ValueError):

        return jsonify({
            "success": False,
            "errore": "Dati mancanti o non validi"
        }), 400

    # Analisi
    risultato = analizza_postura(
        device_id,
        pitch,
        roll
    )

    # Salvataggio database
    record = Postura(
        device_id=device_id,
        pitch=pitch,
        roll=roll,
        stato=risultato["stato"],
        descrizione=risultato["descrizione"]
    )

    try:

        db.session.add(record)
        db.session.commit()

    except Exception:

        db.session.rollback()

        app.logger.exception("Errore salvataggio database")

        return jsonify({
            "success": False,
            "errore": "Errore durante il salvataggio"
        }), 500

    return jsonify({

        "success": True,

        "device_id": device_id,

        "pitch": pitch,

        "roll": roll,

        "postura": risultato["stato"],

        "descrizione": risultato["descrizione"],

        "durata": risultato["durata"]

    }), 200


# ==================================================
# 7. API ULTIMO STATO
# ==================================================

@app.route("/api/stato", methods=["GET"])
def ultimo_stato():

    record = Postura.query.order_by(
        Postura.id.desc()
    ).first()

    if record is None:

        return jsonify({

            "postura": "In attesa",

            "descrizione": "Nessun dato ricevuto",

            "pitch": None,

            "roll": None

        })

    # Controllo se il dispositivo sta ancora trasmettendo
    dispositivo = monitor_dispositivi.get(
        record.device_id
    )

    if dispositivo is None or (
        time.monotonic() - dispositivo["ultimo_dato"]
        > TIMEOUT_SENSORE
    ):

        return jsonify({

            "postura": "In attesa",

            "descrizione": "Sensore non raggiungibile",

            "pitch": record.pitch,

            "roll": record.roll,

            "timestamp": record.timestamp.isoformat()

        })

    return jsonify({

        "device_id": record.device_id,

        "pitch": record.pitch,

        "roll": record.roll,

        "postura": record.stato,

        "descrizione": record.descrizione,

        "timestamp": record.timestamp.isoformat()

    })


# ==================================================
# 8. API STORICO MISURAZIONI
# ==================================================

@app.route("/api/storico", methods=["GET"])
def storico():

    records = Postura.query.order_by(
        Postura.id.desc()
    ).limit(100).all()

    risultati = []

    for record in records:

        risultati.append({

            "id": record.id,

            "device_id": record.device_id,

            "pitch": record.pitch,

            "roll": record.roll,

            "stato": record.stato,

            "descrizione": record.descrizione,

            "timestamp": record.timestamp.isoformat()

        })

    return jsonify(risultati)


# ==================================================
# 9. API VERIFICA SERVER
# ==================================================

@app.route("/api/health", methods=["GET"])
def health():

    return jsonify({

        "server": "online",

        "progetto": "PostureMonitorFinito",

        "database": "SQLite",

        "stato": "Operativo"

    })


# ==================================================
# 10. DASHBOARD WEB
# ==================================================

@app.route("/")
def home():

    return render_template("index.html")


# ==================================================
# 11. AVVIO SERVER
# ==================================================

if __name__ == "__main__":

    with app.app_context():
        db.create_all()

    port = int(os.environ.get("PORT", 5000))

    app.run(
        host="0.0.0.0",
        port=port,
        debug=False
    )