"""Panel de administracion IoT (Streamlit).

Lee SIEMPRE de la base de datos SQLite. Muestra el historico de humedad,
el estado de la bomba y las alertas, y permite regar desde el panel (opcional).

Ejecutar:  streamlit run panel/app.py
"""
import os
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
import paho.mqtt.publish as publish
import streamlit as st
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

MQTT_HOST = os.getenv("MQTT_HOST", "localhost")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
_db = Path(os.getenv("DB_PATH", "data/riego.db"))
DB_PATH = _db if _db.is_absolute() else ROOT / _db

st.set_page_config(page_title="Riego automatico", page_icon="🌱", layout="wide")


def consultar(sql: str, params=()) -> pd.DataFrame:
    uri = DB_PATH.as_uri() + "?mode=ro"
    con = sqlite3.connect(uri, uri=True)
    try:
        return pd.read_sql_query(sql, con, params=params)
    finally:
        con.close()


st.title("🌱 Sistema de riego automatico")

if not DB_PATH.exists():
    st.warning(f"Todavia no existe la base de datos ({DB_PATH}). Inicia servidor/almacenamiento.py.")
    st.stop()

dispositivos = consultar("SELECT DISTINCT dispositivo FROM lecturas ORDER BY dispositivo")["dispositivo"].tolist()
if not dispositivos:
    st.info("La base de datos no tiene lecturas todavia. Enciende el ESP32.")
    st.stop()

with st.sidebar:
    st.header("Filtros")
    dispositivo = st.selectbox("Dispositivo", dispositivos)
    horas = st.select_slider("Ventana de tiempo", options=[1, 6, 24, 72, 168], value=6,
                             format_func=lambda h: f"{h} h")
    st.caption("El panel se actualiza solo cada 5 segundos.")
    st.divider()
    st.subheader("Control de la bomba")
    if st.button("💧 Regar ahora"):
        try:
            publish.single(f"riego/{dispositivo}/cmd", "regar", hostname=MQTT_HOST, port=MQTT_PORT)
            st.success("Comando enviado al ESP32.")
        except Exception as e:  # el broker puede no estar disponible
            st.error(f"No se pudo enviar el comando: {e}")


@st.fragment(run_every=5)
def contenido():
    desde = (datetime.now() - timedelta(hours=horas)).isoformat(timespec="seconds")

    hum = consultar(
        "SELECT timestamp, valor FROM lecturas "
        "WHERE dispositivo=? AND variable='humedad_suelo' AND timestamp>=? ORDER BY timestamp",
        (dispositivo, desde),
    )
    bomba = consultar(
        "SELECT timestamp, valor FROM lecturas "
        "WHERE dispositivo=? AND variable='bomba' AND timestamp>=? ORDER BY timestamp DESC",
        (dispositivo, desde),
    )
    alertas = consultar(
        "SELECT timestamp, mensaje, enviada FROM alertas WHERE dispositivo=? ORDER BY timestamp DESC LIMIT 20",
        (dispositivo,),
    )

    c1, c2, c3, c4 = st.columns(4)
    if not hum.empty:
        c1.metric("Humedad actual", f"{hum['valor'].iloc[-1]:.1f} %")
        c2.metric("Ultima lectura", hum["timestamp"].iloc[-1][11:])
        c3.metric("Minima / maxima", f"{hum['valor'].min():.0f} / {hum['valor'].max():.0f} %")
    else:
        c1.metric("Humedad actual", "—")
    estado = "—"
    if not bomba.empty:
        estado = "ENCENDIDA" if bomba["valor"].iloc[0] >= 1 else "apagada"
    c4.metric("Bomba", estado)

    st.subheader("Historico de humedad del suelo")
    if hum.empty:
        st.info("No hay lecturas en la ventana seleccionada.")
    else:
        hum["timestamp"] = pd.to_datetime(hum["timestamp"])
        st.line_chart(hum.set_index("timestamp")["valor"], y_label="Humedad (%)", x_label="Hora")

    col_a, col_b = st.columns(2)
    with col_a:
        st.subheader("Eventos de la bomba")
        if bomba.empty:
            st.caption("Sin eventos en la ventana.")
        else:
            ev = bomba.copy()
            ev["evento"] = ev["valor"].map(lambda v: "Encendida" if v >= 1 else "Apagada")
            st.dataframe(ev[["timestamp", "evento"]].head(15), hide_index=True)
    with col_b:
        st.subheader("Alertas enviadas")
        if alertas.empty:
            st.caption("Sin alertas registradas.")
        else:
            alertas["enviada"] = alertas["enviada"].map(lambda v: "Si" if v else "No")
            st.dataframe(alertas, hide_index=True)


contenido()
