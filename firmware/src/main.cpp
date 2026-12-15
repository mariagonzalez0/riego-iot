// Sistema de riego automatico con ESP32
// Sensor capacitivo -> regla de riego -> bomba (L9110S) -> MQTT
//
// Topics (ver README):
//   riego/<DEVICE_ID>/humedad  (publica) {"dispositivo","variable","valor","unidad"}
//   riego/<DEVICE_ID>/bomba    (publica) estado de la bomba 1/0
//   riego/<DEVICE_ID>/cmd      (suscrito) "regar" o "detener"

#include <Arduino.h>
#include <WiFi.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include "config.h"
#include "secrets.h"

WiFiClient wifiClient;
PubSubClient mqtt(wifiClient);

char topicHumedad[64];
char topicBomba[64];
char topicCmd[64];

bool bombaEncendida = false;
bool hayRiegoPrevio = false;
unsigned long bombaInicio = 0;
unsigned long ultimoRiego = 0;
unsigned long ultimaLectura = 0;
unsigned long ultimoIntentoWifi = 0;
unsigned long ultimoIntentoMqtt = 0;

// ---------------------------------------------------------------- MQTT

void publicar(const char* topic, const char* variable, float valor, const char* unidad) {
  if (!mqtt.connected()) return;
  JsonDocument doc;
  doc["dispositivo"] = DEVICE_ID;
  doc["variable"] = variable;
  doc["valor"] = roundf(valor * 10.0f) / 10.0f;
  doc["unidad"] = unidad;
  char buf[160];
  serializeJson(doc, buf, sizeof(buf));
  mqtt.publish(topic, buf);
}

// ---------------------------------------------------------------- Bomba

void bombaOn() {
  if (bombaEncendida) return;
  digitalWrite(PIN_BOMBA_1, HIGH);
  digitalWrite(PIN_BOMBA_2, LOW);
  digitalWrite(PIN_LED_VERDE, HIGH);
  bombaEncendida = true;
  bombaInicio = millis();
  Serial.println(">> Bomba ON");
  publicar(topicBomba, "bomba", 1, "estado");
}

void bombaOff() {
  digitalWrite(PIN_BOMBA_1, LOW);
  digitalWrite(PIN_BOMBA_2, LOW);
  digitalWrite(PIN_LED_VERDE, LOW);
  if (bombaEncendida) {
    bombaEncendida = false;
    ultimoRiego = millis();
    hayRiegoPrevio = true;
    Serial.println(">> Bomba OFF");
    publicar(topicBomba, "bomba", 0, "estado");
  }
}

// Comandos que llegan desde el panel (camino de retorno)
void onMensaje(char* topic, byte* payload, unsigned int len) {
  String msg;
  for (unsigned int i = 0; i < len; i++) msg += (char)payload[i];
  msg.toLowerCase();
  Serial.printf("Comando recibido: %s\n", msg.c_str());
  if (msg.indexOf("regar") >= 0) {
    bombaOn();
  } else if (msg.indexOf("detener") >= 0) {
    bombaOff();
  }
}

// ---------------------------------------------------------------- Sensor

float leerHumedadPct(int &crudo) {
  long suma = 0;
  for (int i = 0; i < 10; i++) {
    suma += analogRead(PIN_SENSOR);
    delay(5);
  }
  crudo = suma / 10;
  float pct = (float)(crudo - VALOR_SECO) * 100.0f / (float)(VALOR_MOJADO - VALOR_SECO);
  return constrain(pct, 0.0f, 100.0f);
}

// ---------------------------------------------------------------- Conexion

void mantenerConexion() {
  unsigned long ahora = millis();

  if (WiFi.status() != WL_CONNECTED) {
    if (ahora - ultimoIntentoWifi > 10000) {
      ultimoIntentoWifi = ahora;
      Serial.println("WiFi desconectado, reconectando...");
      WiFi.disconnect();
      WiFi.begin(WIFI_SSID, WIFI_PASS);
    }
    return;
  }

  if (!mqtt.connected()) {
    if (ahora - ultimoIntentoMqtt > 5000) {
      ultimoIntentoMqtt = ahora;
      Serial.print("Conectando a MQTT... ");
      if (mqtt.connect(DEVICE_ID)) {
        Serial.println("OK");
        mqtt.subscribe(topicCmd);
      } else {
        Serial.printf("fallo (rc=%d) ESP32=%s router=%s broker=%s\n", mqtt.state(),
                      WiFi.localIP().toString().c_str(),
                      WiFi.gatewayIP().toString().c_str(), MQTT_HOST);
      }
    }
  }
}

// ---------------------------------------------------------------- Arduino

void setup() {
  Serial.begin(115200);
  pinMode(PIN_LED_VERDE, OUTPUT);
  pinMode(PIN_BOMBA_1, OUTPUT);
  pinMode(PIN_BOMBA_2, OUTPUT);
  bombaOff();

  analogReadResolution(12);
  analogSetPinAttenuation(PIN_SENSOR, ADC_11db);

  snprintf(topicHumedad, sizeof(topicHumedad), "riego/%s/humedad", DEVICE_ID);
  snprintf(topicBomba, sizeof(topicBomba), "riego/%s/bomba", DEVICE_ID);
  snprintf(topicCmd, sizeof(topicCmd), "riego/%s/cmd", DEVICE_ID);

  WiFi.mode(WIFI_STA);
  WiFi.setSleep(false);          // evita cortes por ahorro de energia del WiFi
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  mqtt.setServer(MQTT_HOST, MQTT_PORT);
  mqtt.setSocketTimeout(4);      // no bloquear mas de 4 s al conectar
  mqtt.setKeepAlive(30);
  mqtt.setCallback(onMensaje);
  Serial.println("Sistema de riego iniciado");
}

void loop() {
  mantenerConexion();
  if (mqtt.connected()) mqtt.loop();

  unsigned long ahora = millis();

  // Seguridad: la bomba nunca funciona mas de DURACION_RIEGO_MS
  if (bombaEncendida && ahora - bombaInicio >= DURACION_RIEGO_MS) {
    bombaOff();
  }

  if (ahora - ultimaLectura >= LECTURA_INTERVALO_MS) {
    ultimaLectura = ahora;

    int crudo;
    float humedad = leerHumedadPct(crudo);
    Serial.printf("Humedad: %.1f %% (crudo %d)\n", humedad, crudo);
    publicar(topicHumedad, "humedad_suelo", humedad, "%");

    // Regla automatica: tierra seca y pausa minima cumplida
    bool pausaCumplida = !hayRiegoPrevio || (ahora - ultimoRiego >= PAUSA_ENTRE_RIEGOS_MS);
    if (humedad < UMBRAL_RIEGO_PCT && !bombaEncendida && pausaCumplida) {
      bombaOn();
    }
  }
}
