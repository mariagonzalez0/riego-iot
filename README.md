# Sistema de riego automático IoT (ESP32 + MQTT + SQLite + Streamlit)

Proyecto final de IoT. Una ESP32 mide la humedad de la tierra, riega con una mini bomba cuando está seca, publica los datos por MQTT, un servicio los guarda en SQLite, un panel Streamlit muestra el histórico y se envían alertas a un canal de mensajería (Discord, ntfy u otros).

> **Historia del Proyecto** (qué es, problema, usuarios, alcance): [docs/historia_del_proyecto.md](docs/historia_del_proyecto.md)

## Arquitectura

```mermaid
flowchart LR
    S[Sensor capacitivo] --> E[ESP32]
    E -->|señales digitales| D[L9110S] --> B[Bomba DC]
    E -- "MQTT JSON" --> M[(Mosquitto<br/>broker)]
    M --> A[servidor/almacenamiento.py]
    A --> DB[(SQLite<br/>data/riego.db)]
    A -- alerta --> T[Discord / ntfy]
    DB --> P[panel/app.py<br/>Streamlit]
    P -- "comando regar" --> M
    M -- "riego/esp32-01/cmd" --> E
```

Ruta base: **ESP32 → broker MQTT → servicio de almacenamiento → base de datos → panel**.

Diagrama de conexiones eléctricas: [docs/diagrama_conexiones.svg](docs/diagrama_conexiones.svg)

## Estructura del repositorio

```
firmware/     Código de la ESP32 (PlatformIO, C++/Arduino)
servidor/     Servicio de almacenamiento + alertas (Python) y config del broker
panel/        Panel Streamlit
docs/         Historia del Proyecto y diagrama de conexiones
data/         Base de datos SQLite (se genera sola, no se sube)
```

## Hardware usado
ESP32 NodeMCU-32S, sensor capacitivo de humedad v1.2, driver L9110S (canal B), mini bomba DC sumergible, protoboard, LED verde con resistencia de 220 Ω, interruptor deslizante y cables dupont.

| Conexión | Pin |
|---|---|
| Sensor AOUT / VCC / GND | P34 / 3V3 / GND |
| L9110S B-1A / B-2A | P26 / P27 |
| L9110S VCC | 5V del ESP32, a través del interruptor |
| L9110S GND | GND del ESP32 |
| LED verde (con 220 Ω) | P33 |
| Bomba | Borne MOTOR B del L9110S |

## MQTT: topics, payloads y unidades

| Topic | Dirección | Payload | Unidad |
|---|---|---|---|
| `riego/esp32-01/humedad` | ESP32 → broker | `{"dispositivo":"esp32-01","variable":"humedad_suelo","valor":42.5,"unidad":"%"}` | % |
| `riego/esp32-01/bomba` | ESP32 → broker | `{"dispositivo":"esp32-01","variable":"bomba","valor":1,"unidad":"estado"}` | 1 = encendida, 0 = apagada |
| `riego/esp32-01/cmd` | panel → ESP32 | `regar` o `detener` (texto) | — |

La ESP32 publica la humedad cada 5 s y la bomba solo cuando cambia de estado. El timestamp lo añade el servidor al guardar.

## Base de datos (SQLite)

```sql
lecturas(id, dispositivo, timestamp, variable, valor, unidad)
alertas(id, dispositivo, timestamp, mensaje, enviada)
```

## Pasos para ejecutarlo

### 1. Broker Mosquitto
Instala Mosquitto (mosquitto.org/download) y arráncalo con la configuración del repo:

```bash
mosquitto -c servidor/mosquitto.conf -v
```

En Windows, permite el puerto **1883** en el firewall (Seguridad de Windows → Firewall → Reglas de entrada → Nueva regla → Puerto TCP 1883). Averigua la IP del computador con `ipconfig` (IPv4 de la red WiFi).

### 2. Entorno Python

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -r requirements.txt
copy .env.example .env          # y rellena los valores
```

### 3. Alertas (elige un canal)
El servicio envía la alerta por **todos los canales que tengan datos en `.env`**. Todas las alertas, enviadas o no, quedan en la tabla `alertas`. Recomendado: Discord.

**Opción A: Discord (webhook)**
1. Instala Discord en el celular y en el PC y crea una cuenta gratuita.
2. Crea un servidor propio (botón **+** → *Crear el mío*). En un canal de texto: ⚙ **Editar canal → Integraciones → Webhooks → Nuevo webhook → Copiar URL del webhook**.
3. Pega la URL en `.env`: `DISCORD_WEBHOOK_URL=https://discord.com/api/webhooks/...`
4. Activa las notificaciones del servidor en el celular.

**Opción B: ntfy (notificación push, sin cuenta)**
1. Instala la app **ntfy** (Android / iOS) y pulsa **+** para suscribirte a un tema con un nombre único, por ejemplo `riego-tunombre-7f3k`.
2. En `.env`: `NTFY_TOPIC=riego-tunombre-7f3k` (cualquiera que conozca el nombre puede leer el tema: no uses datos personales).

**Opción C: WhatsApp (CallMeBot)**, correo o Telegram: variables en `.env.example`. CallMeBot tiene cupo limitado y a veces rechaza altas nuevas.

**Prueba:** `python servidor/almacenamiento.py --test-alerta`. Debe llegar el mensaje al canal elegido.

### 4. Servicio de almacenamiento y panel
En dos terminales distintas, desde la raíz del repositorio:

```bash
python servidor/almacenamiento.py
streamlit run panel/app.py
```

### 5. Firmware de la ESP32
1. Copia `firmware/include/secrets.h.example` a `firmware/include/secrets.h` y escribe tu WiFi y la IP del computador.
2. Calibra el sensor: sube el firmware, abre el monitor serie y anota el valor `crudo` con el sensor al aire y en agua. Cámbialos en `firmware/include/config.h` (`VALOR_SECO`, `VALOR_MOJADO`).
3. Compila y sube con PlatformIO (`Upload`). Si no conecta, mantén pulsado el botón `IO0` durante la subida.

La ESP32 y el computador deben estar en la **misma red WiFi**. Algunas redes (universidades, WiFi de invitados) aíslan a los dispositivos entre sí y bloquean la conexión; si pasa, usa el hotspot de un celular.

## Prueba de la solución
1. Con el sensor en tierra seca (o al aire) la humedad baja del 30 %: la bomba se enciende unos segundos y el LED verde se ilumina.
2. El panel muestra el dato, el histórico y el evento de la bomba.
3. Si la humedad baja del 25 %, llega la alerta a tu canal (guarda la captura como evidencia).
4. El botón **Regar ahora** del panel envía `regar` a `riego/esp32-01/cmd` y la bomba se activa.

## Seguridad y credenciales
Ninguna credencial está en el repositorio: la WiFi va en `firmware/include/secrets.h` y los datos de los canales de alerta en `.env`, ambos ignorados por git. Se incluyen `.env.example` y `secrets.h.example` como plantillas. El broker local permite conexiones anónimas y solo debe usarse en una red de confianza.

## Registro de aportes por integrante

| Integrante | Aportes |
|---|---|
| _Nombre 1_ | _Ej.: montaje del circuito y diagrama de conexiones_ |
| _Nombre 2_ | _Ej.: firmware de la ESP32 y calibración del sensor_ |
| _Nombre 3_ | _Ej.: broker, servicio de almacenamiento y alertas_ |
| _Nombre 4_ | _Ej.: panel Streamlit y documentación_ |
