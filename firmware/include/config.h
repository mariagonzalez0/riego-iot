#pragma once

// ---------- Identidad del dispositivo ----------
#define DEVICE_ID "esp32-01"

// ---------- Pines (ver docs/diagrama_conexiones.svg) ----------
const int PIN_SENSOR = 34;     // AOUT del sensor capacitivo (ADC1, solo entrada)
const int PIN_LED_VERDE = 33;  // LED indicador: encendido = bomba regando
const int PIN_BOMBA_1 = 26;    // L9110S B-1A
const int PIN_BOMBA_2 = 27;    // L9110S B-2A

// ---------- Calibracion del sensor ----------
// Lee el valor "crudo" por el monitor serie con el sensor al aire y en agua
// y ajusta estos dos numeros.
const int VALOR_SECO = 2550;     // sensor al aire  -> 0 %
const int VALOR_MOJADO = 980;    // sensor en agua  -> 100 %

// ---------- Regla de riego ---------
const float UMBRAL_RIEGO_PCT = 30.0;             // si humedad < 30 % -> regar
const unsigned long DURACION_RIEGO_MS = 4000;    // la bomba funciona 4 s
const unsigned long PAUSA_ENTRE_RIEGOS_MS = 60000;  // espera minima entre riegos (60 s)
const unsigned long LECTURA_INTERVALO_MS = 5000;    // lectura y publicacion cada 5 s

// ---------- MQTT ----------
const int MQTT_PORT = 1883;
