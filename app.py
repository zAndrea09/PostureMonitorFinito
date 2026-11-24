from flask import Flask, request, jsonify, render_template
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime, timezone
from pathlib import Path
from pywebpush import webpush, WebPushException
import math
import time
import os
import json

# ==================================================
# 1. CONFIGURAZIONE FLASK
# ==================================================

app = Flask(__name__)

# ==================================================
# 2. DATABASE SQLITE
# ==================================================

DATABASE_PATH = Path(
    os.environ.get("DATABASE_PATH", "/tmp/posture.db")
)

DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)

app.config["SQLALCHEMY_DATABASE_URI"] = (
    "sqlite:///" + str(DATABASE_PATH)
)

app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db = SQLAlchemy(app)

# ==================================================
# 3. CONFIGURAZIONE NOTIFICHE PUSH
# ==================================================

VAPID_PUBLIC_KEY = os.environ.get("VAPID_PUBLIC_KEY")

VAPID_PRIVATE_KEY = os.environ.get("VAPID_PRIVATE_KEY")

VAPID_SUBJECT = os.environ.get(
    "VAPID_SUBJECT",
    "mailto:admin@example.com"
)

VAPID_CLAIMS = {
    "sub": VAPID_SUBJECT
}

# ==================================================
# 4. MODELLO DATABASE POSTURA
# ==================================================

class Postura(db.Model):

    id = db.Column(db.Integer, primary_key=True)

    device_id = db.Column(
        db.String(50),
        nullable=False,
        index=True
    )

    pitch = db.Column(db.Float, nullable=False)

    roll = db.Column(db.Float, nullable=False)

    stato = db.Column(db.String(30), nullable=False)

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
# 5. MODELLO DATABASE SOTTOSCRIZIONI PUSH
# ==================================================

class PushSubscription(db.Model):

    id = db.Column(db.Integer, primary_key=True)

    endpoint = db.Column(
        db.String(1000),
        nullable=False,
        unique=True
    )

    subscription = db.Column(
        db.Text,
        nullable=False
    )

    device_id = db.Column(
        db.String(50),
        nullable=True
    )

    timestamp = db.Column(
        db.DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc)
    )


# ==================================================
# 6. CREAZIONE TABELLE
# ==================================================

with app.app_context():

    db.create_all()


# ==================================================
# 7. CONFIGURAZIONE POSTURA
# ==================================================

SOGLIA_PITCH = 10

SOGLIA_ROLL = 10

TEMPO_POSTURA_SCORRETTA = 5

TIMEOUT_SENSORE = 3

monitor_dispositivi = {}


# ==================================================
# 8. ANALISI POSTURA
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
            "ultimo_dato": adesso,
            "notifica_inviata": False
        }
    )

    if adesso - dispositivo["ultimo_dato"] > TIMEOUT_SENSORE:

        dispositivo["inizio_scorr"] = None

        dispositivo["notifica_inviata"] = False

    dispositivo["ultimo_dato"] = adesso

    durata = 0

    if inclinazione:

        if dispositivo["inizio_scorr"] is None:

            dispositivo["inizio_scorr"] = adesso

        durata = adesso - dispositivo["inizio_scorr"]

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
                "Inclinazione fuori soglia. Verifica in corso..."
            )

    else:

        dispositivo["inizio_scorr"] = None

        dispositivo["notifica_inviata"] = False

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
# 9. INVIO NOTIFICHE PUSH
# ==================================================

def invia_notifica(titolo, messaggio):

    if not VAPID_PUBLIC_KEY or not VAPID_PRIVATE_KEY:

        app.logger.error(
            "Chiavi VAPID non configurate."
        )

        return

    payload = json.dumps({

        "title": titolo,

        "body": messaggio

    })

    sottoscrizioni = PushSubscription.query.all()

    for elemento in sottoscrizioni:

        try:

            subscription = json.loads(
                elemento.subscription
            )

            webpush(

                subscription_info=subscription,

                data=payload,

                vapid_private_key=VAPID_PRIVATE_KEY,

                vapid_claims=VAPID_CLAIMS

            )

            app.logger.info(
                "Notifica inviata: %s",
                elemento.endpoint
            )

        except WebPushException as error:

            app.logger.error(
                "Errore invio notifica: %s",
                error
            )

            if (
                error.response is not None
                and error.response.status_code in (404, 410)
            ):

                db.session.delete(elemento)

                db.session.commit()

        except Exception:

            app.logger.exception(
                "Errore durante l'invio della notifica"
            )


# ==================================================
# 10. CHIAVE PUBBLICA VAPID
# ==================================================

@app.route("/api/vapid-public-key", methods=["GET"])
def vapid_public_key():

    if not VAPID_PUBLIC_KEY:

        return jsonify({
            "success": False,
            "errore": "Chiave VAPID non configurata"
        }), 503

    return jsonify({

        "publicKey": VAPID_PUBLIC_KEY

    })


# ==================================================
# 11. REGISTRAZIONE NOTIFICHE
# ==================================================

@app.route("/api/subscribe", methods=["POST"])
def subscribe():

    dati = request.get_json(silent=True)

    if not isinstance(dati, dict):

        return jsonify({
            "success": False,
            "errore": "JSON non valido"
        }), 400

    endpoint = dati.get("endpoint")

    keys = dati.get("keys")

    if not isinstance(endpoint, str) or not endpoint.startswith("https://"):

        return jsonify({
            "success": False,
            "errore": "Endpoint non valido"
        }), 400

    if not isinstance(keys, dict) or not keys.get("p256dh") or not keys.get("auth"):

        return jsonify({
            "success": False,
            "errore": "Chiavi sottoscrizione mancanti"
        }), 400

    try:

        subscription = PushSubscription.query.filter_by(
            endpoint=endpoint
        ).first()

        if subscription is None:

            subscription = PushSubscription(
                endpoint=endpoint
            )

            db.session.add(subscription)

        subscription.subscription = json.dumps(dati)

        subscription.device_id = str(
            dati.get("device_id", "Browser")
        )[:50]

        db.session.commit()

        return jsonify({

            "success": True,

            "message": "Notifiche attivate correttamente"

        })

    except Exception:

        db.session.rollback()

        app.logger.exception(
            "Errore registrazione notifiche"
        )

        return jsonify({
            "success": False,
            "errore": "Errore registrazione"
        }), 500


# ==================================================
# 12. DISATTIVAZIONE NOTIFICHE
# ==================================================

@app.route("/api/unsubscribe", methods=["POST"])
def unsubscribe():

    dati = request.get_json(silent=True)

    if not isinstance(dati, dict):

        return jsonify({
            "success": False
        }), 400

    endpoint = dati.get("endpoint")

    if not isinstance(endpoint, str):

        return jsonify({
            "success": False
        }), 400

    subscription = PushSubscription.query.filter_by(
        endpoint=endpoint
    ).first()

    if subscription:

        db.session.delete(subscription)

        db.session.commit()

    return jsonify({
        "success": True,
        "message": "Notifiche disattivate"
    })


# ==================================================
# 13. RICEZIONE DATI ESP32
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

            raise ValueError()

        if not math.isfinite(pitch) or not math.isfinite(roll):

            raise ValueError()

        if abs(pitch) > 180 or abs(roll) > 180:

            raise ValueError()

    except (KeyError, TypeError, ValueError):

        return jsonify({

            "success": False,

            "errore": "Dati mancanti o non validi"

        }), 400

    # ANALISI POSTURA

    risultato = analizza_postura(
        device_id,
        pitch,
        roll
    )

    # CONTROLLO NOTIFICA

    dispositivo = monitor_dispositivi[device_id]

    if risultato["stato"] == "Scorretta":

        if not dispositivo["notifica_inviata"]:

            invia_notifica(

                "⚠️ Attenzione: postura scorretta!",

                risultato["descrizione"]

            )

            dispositivo["notifica_inviata"] = True

    # SALVATAGGIO DATABASE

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

        app.logger.exception(
            "Errore salvataggio database"
        )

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
# 14. ULTIMO STATO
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
# 15. STORICO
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

            "postura": record.stato,

            "descrizione": record.descrizione,

            "timestamp": record.timestamp.isoformat()

        })

    return jsonify(risultati)


# ==================================================
# 16. VERIFICA SERVER
# ==================================================

@app.route("/api/health", methods=["GET"])
def health():

    return jsonify({

        "server": "online",

        "progetto": "PostureMonitorFinito",

        "database": "SQLite",

        "notifiche_push": bool(
            VAPID_PUBLIC_KEY and VAPID_PRIVATE_KEY
        ),

        "stato": "Operativo"

    })


# ==================================================
# 17. DASHBOARD
# ==================================================

@app.route("/")
def home():

    return render_template("index.html")


# ==================================================
# 18. SERVICE WORKER
# ==================================================

@app.route("/service-worker.js")
def service_worker():

    from flask import send_from_directory

    response = send_from_directory(
        "static",
        "service-worker.js"
    )

    response.headers["Service-Worker-Allowed"] = "/"

    response.headers["Cache-Control"] = "no-cache"

    return response


# ==================================================
# 19. AVVIO SERVER
# ==================================================

if __name__ == "__main__":

    port = int(os.environ.get("PORT", 5000))

    app.run(

        host="0.0.0.0",

        port=port,

        debug=False

    )
