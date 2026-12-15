#!/usr/bin/env python3
"""Servicio de almacenamiento y alertas.

Se suscribe al broker MQTT, guarda cada lectura en SQLite y envia una alerta
cuando la humedad cae por debajo del umbral. Canales (se usan todos los que esten
configurados en .env): Discord (webhook), ntfy (notificacion push), WhatsApp
(CallMeBot), correo (SMTP) y Telegram.

Uso:
    python servidor/almacenamiento.py               # servicio normal
    python servidor/almacenamiento.py --test-alerta   # envia un mensaje de prueba
"""
import json
import os
import re
import smtplib
import sqlite3
import sys
import time
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path

import paho.mqtt.client as mqtt
import requests
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

MQTT_HOST = os.getenv("MQTT_HOST", "localhost")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
DISCORD_WEBHOOK_URL = os.getenv("DISCORD_WEBHOOK_URL", "")
NTFY_TOPIC = os.getenv("NTFY_TOPIC", "")
NTFY_SERVER = os.getenv("NTFY_SERVER", "https://ntfy.sh")
WHATSAPP_PHONE = os.getenv("WHATSAPP_PHONE", "")
WHATSAPP_APIKEY = os.getenv("WHATSAPP_APIKEY", "")
SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASS = os.getenv("SMTP_PASS", "")
ALERTA_DESTINO = os.getenv("ALERTA_DESTINO", "")
TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")
ALERTA_HUMEDAD_PCT = float(os.getenv("ALERTA_HUMEDAD_PCT", "25"))
ALERTA_PAUSA_S = int(os.getenv("ALERTA_PAUSA_S", "300"))

_db = Path(os.getenv("DB_PATH", "data/riego.db"))
DB_PATH = _db if _db.is_absolute() else ROOT / _db

TOPIC_VALIDO = re.compile(r"^riego/[^/]+/(humedad|bomba)$")
ultima_alerta = {}  # dispositivo -> instante de la ultima alerta enviada


def init_db() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute(
        """CREATE TABLE IF NOT EXISTS lecturas (
               id          INTEGER PRIMARY KEY AUTOINCREMENT,
               dispositivo TEXT NOT NULL,
               timestamp   TEXT NOT NULL,
               variable    TEXT NOT NULL,
               valor       REAL NOT NULL,
               unidad      TEXT NOT NULL
           )"""
    )
    con.execute(
        """CREATE TABLE IF NOT EXISTS alertas (
               id          INTEGER PRIMARY KEY AUTOINCREMENT,
               dispositivo TEXT NOT NULL,
               timestamp   TEXT NOT NULL,
               mensaje     TEXT NOT NULL,
               enviada     INTEGER NOT NULL
           )"""
    )
    con.execute("CREATE INDEX IF NOT EXISTS idx_lecturas ON lecturas (dispositivo, variable, timestamp)")
    con.commit()
    return con


def ahora() -> str:
    return datetime.now().isoformat(timespec="seconds")


def guardar_lectura(con, dispositivo, variable, valor, unidad):
    con.execute(
        "INSERT INTO lecturas (dispositivo, timestamp, variable, valor, unidad) VALUES (?,?,?,?,?)",
        (dispositivo, ahora(), variable, float(valor), unidad),
    )
    con.commit()


def enviar_discord(texto: str) -> bool:
    if not DISCORD_WEBHOOK_URL:
        return False
    try:
        r = requests.post(DISCORD_WEBHOOK_URL, json={"content": texto}, timeout=10)
        if not r.ok:
            print(f"[alerta] Discord respondio {r.status_code}: {r.text[:200]}")
        return r.ok
    except requests.RequestException as e:
        print(f"[alerta] Error enviando a Discord: {e}")
        return False


def enviar_ntfy(texto: str) -> bool:
    if not NTFY_TOPIC:
        return False
    try:
        r = requests.post(
            f"{NTFY_SERVER.rstrip('/')}/{NTFY_TOPIC}",
            data=texto.encode("utf-8"),
            headers={"Title": "Alerta de riego", "Priority": "high", "Tags": "warning"},
            timeout=10,
        )
        if not r.ok:
            print(f"[alerta] ntfy respondio {r.status_code}: {r.text[:200]}")
        return r.ok
    except requests.RequestException as e:
        print(f"[alerta] Error enviando a ntfy: {e}")
        return False


def enviar_whatsapp(texto: str) -> bool:
    if not (WHATSAPP_PHONE and WHATSAPP_APIKEY):
        return False
    try:
        r = requests.get(
            "https://api.callmebot.com/whatsapp.php",
            params={"phone": WHATSAPP_PHONE, "text": texto, "apikey": WHATSAPP_APIKEY},
            timeout=20,
        )
        if not r.ok:
            print(f"[alerta] CallMeBot respondio {r.status_code}: {r.text[:200]}")
        return r.ok
    except requests.RequestException as e:
        print(f"[alerta] Error enviando a WhatsApp: {e}")
        return False


def enviar_correo(texto: str) -> bool:
    if not (SMTP_USER and SMTP_PASS and ALERTA_DESTINO):
        return False
    msg = EmailMessage()
    msg["Subject"] = "Alerta del sistema de riego"
    msg["From"] = SMTP_USER
    msg["To"] = ALERTA_DESTINO
    msg.set_content(texto)
    try:
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=15) as smtp:
            smtp.starttls()
            smtp.login(SMTP_USER, SMTP_PASS)
            smtp.send_message(msg)
        return True
    except (smtplib.SMTPException, OSError) as e:
        print(f"[alerta] Error enviando correo: {e}")
        return False


def enviar_telegram(texto: str) -> bool:
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
        return False
    try:
        r = requests.post(
            f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage",
            json={"chat_id": TELEGRAM_CHAT_ID, "text": texto},
            timeout=10,
        )
        if not r.ok:
            print(f"[alerta] Telegram respondio {r.status_code}: {r.text}")
        return r.ok
    except requests.RequestException as e:
        print(f"[alerta] Error enviando a Telegram: {e}")
        return False


def enviar_alerta(texto: str) -> bool:
    """Envia por todos los canales configurados. True si al menos uno funciono."""
    canales = [enviar_discord, enviar_ntfy, enviar_whatsapp, enviar_correo, enviar_telegram]
    resultados = [canal(texto) for canal in canales]
    if not any(resultados):
        print("[alerta] Ningun canal de alerta esta configurado o todos fallaron (revisa .env)")
    return any(resultados)


def revisar_alerta(con, dispositivo, variable, valor):
    if variable != "humedad_suelo" or valor >= ALERTA_HUMEDAD_PCT:
        return
    t = time.time()
    if t - ultima_alerta.get(dispositivo, 0) < ALERTA_PAUSA_S:
        return
    ultima_alerta[dispositivo] = t
    mensaje = (
        f"Alerta de riego: la humedad de la tierra en {dispositivo} es {valor:.1f} % "
        f"(umbral {ALERTA_HUMEDAD_PCT:.0f} %). Hora: {ahora()}"
    )
    enviada = enviar_alerta(mensaje)
    con.execute(
        "INSERT INTO alertas (dispositivo, timestamp, mensaje, enviada) VALUES (?,?,?,?)",
        (dispositivo, ahora(), mensaje, int(enviada)),
    )
    con.commit()
    print(f"[alerta] {'enviada' if enviada else 'NO enviada'}: {mensaje}")


def procesar_mensaje(con, topic: str, payload: bytes):
    if not TOPIC_VALIDO.match(topic):
        return
    try:
        datos = json.loads(payload)
        dispositivo = str(datos["dispositivo"])
        variable = str(datos["variable"])
        valor = float(datos["valor"])
        unidad = str(datos["unidad"])
    except (ValueError, KeyError, TypeError) as e:
        print(f"[aviso] Mensaje invalido en {topic}: {payload!r} ({e})")
        return
    guardar_lectura(con, dispositivo, variable, valor, unidad)
    print(f"[db] {dispositivo} {variable} = {valor} {unidad}")
    revisar_alerta(con, dispositivo, variable, valor)


def main():
    if "--test-alerta" in sys.argv or "--test-telegram" in sys.argv:
        ok = enviar_alerta("Prueba: el sistema de riego puede enviar alertas.")
        print("Mensaje enviado." if ok else "No se pudo enviar el mensaje.")
        sys.exit(0 if ok else 1)

    con = init_db()
    print(f"Base de datos: {DB_PATH}")

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="almacenamiento-riego")

    def on_connect(c, userdata, flags, reason_code, properties):
        print(f"Conectado al broker {MQTT_HOST}:{MQTT_PORT} ({reason_code})")
        c.subscribe("riego/#")

    def on_message(c, userdata, msg):
        procesar_mensaje(con, msg.topic, msg.payload)

    client.on_connect = on_connect
    client.on_message = on_message
    client.reconnect_delay_set(min_delay=1, max_delay=30)
    client.connect_async(MQTT_HOST, MQTT_PORT)
    client.loop_forever(retry_first_connection=True)


if __name__ == "__main__":
    main()
