# Historia del Proyecto

## Qué es
Un sistema de riego automático con IoT. Una ESP32 mide la humedad de la tierra de una planta con un sensor capacitivo y, cuando está seca, activa una mini bomba de agua. Cada lectura se envía por MQTT a un servidor, se guarda en una base de datos y se muestra en un panel web con su histórico. Si la humedad baja de un umbral, el sistema envía una alerta por Discord.

## Qué problema resuelve
Las plantas se pierden por exceso o por falta de agua, y a veces nadie las revisa: en vacaciones, en una oficina o en una casa con poco tiempo. El proyecto riega solo cuando hace falta y avisa si algo falla, además de dejar un registro para entender cómo se comporta la humedad con el tiempo.

## Quiénes son los usuarios
- Personas con plantas de interior o de balcón que quieren cuidarlas sin estar pendientes.
- Quien administra el sistema, que consulta el panel y recibe las alertas en su celular o pc (Discord).

## Alcance y límites
**Incluye:** un sensor de humedad del suelo, una bomba controlada por la ESP32, comunicación MQTT, almacenamiento en SQLite, panel con gráfico histórico, riego manual desde el panel y alerta por Discord.

**No incluye:** varias plantas o zonas, sensor de nivel del depósito, riego por pronóstico del clima, acceso desde fuera de la red local ni autenticación de usuarios. El broker y el servidor corren en el computador del grupo, dentro de la misma red WiFi que la ESP32.

## Cómo la solución responde al problema
1. **Detecta:** el sensor capacitivo mide la humedad cada 5 segundos.
2. **Actúa:** si la humedad baja del 30 %, la ESP32 enciende la bomba durante unos segundos, con una pausa mínima entre riegos para no encharcar.
3. **Registra:** cada lectura y cada cambio de estado de la bomba viajan por MQTT y se guardan en SQLite.
4. **Muestra:** el panel lee la base de datos y presenta el histórico, el estado actual y las alertas.
5. **Avisa:** si la humedad cae del 25 %, llega una notificación a Discord en su celular o pc.
