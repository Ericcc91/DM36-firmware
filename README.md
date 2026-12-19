# XE1POC DM36 Firmware

Port experimental del firmware multimodo de **lyra XE1POC** para el **Baofeng DM-36**. Usa el soporte de placa desarrollado por Joshua Fuller y los colaboradores de RadioFoundry.

- [Flasher web](https://donttellmeimcute.github.io/dm32-web-cps-flasher/flash/). Selecciona **Instalar → Baofeng DM-36 · Experimental**. El flasher identifica el radio y guarda las dos memorias antes de escribir.
- [Binario de banco y manifiesto](https://github.com/donttellmeimcute/dm32-web-cps-flasher/tree/main/firmware/dm36). GitHub Actions también conserva los paquetes de cada compilación exitosa.
- [Notas de compilación, revisión de placa y pruebas](docs/dm36.md).
- [Bluetooth para datos y CPS; estado de audio y PTT](docs/dm36-bluetooth.md).
- [Modo experimental P25 Phase 2 para canales P25T](docs/p25-phase2.md).
- [RX de datos en P25 fase 2](docs/data-rx.md). ACARS, VDL2 beta y POCSAG en Herramientas → RX de datos. Solo recepción, pendiente de validación en radio.
- [Avisos de licencia y créditos de RadioFoundry](integration/dm36).
- [Documentación original del DM-32UV](https://github.com/donttellmeimcute/DM32-nxdn-p25).

## Motorola Capacity Plus · experimental

El editor reutiliza la ficha de **DMR Tier III** para guardar un sistema **Capacity Plus** de un solo sitio. Cada sistema conserva su propia configuración. Esta opción sigue llamadas de grupo y permite probar el PTT en redes propias o autorizadas. La interoperabilidad por radio sigue pendiente de una prueba con repetidor real.

1. Crea un sistema nuevo y activa **Motorola Capacity Plus** en la sección de radio. Desactiva la marcación ETSI de grupos. No uses itinerancia ni registro de Tier III.
2. Añade una fila por repetidor con su LCN físico (1–8), frecuencia de recepción y código de color. Marca al menos una fila como control. El radio busca el canal de reposo en las frecuencias programadas y sigue sus cambios.
3. Asocia el canal al sistema, selecciona un contacto de grupo (1–255) y configura la lista de grupos de recepción. Prueba primero en solo recepción.
4. Para probar transmisión, programa el ID asignado por el administrador (1–65535) y la frecuencia TX de cada repetidor. Habilita TX en el sistema y el canal, además de **Permitir PTT de grupo en Capacity Plus**. Espera un anuncio reciente del canal de reposo libre. Si ya hay una llamada, suelta el PTT y espera otro anuncio.

Se han probado tramas sintéticas, audio simulado, selección del slot y bloqueo de PTT. Quedan fuera de esta versión Linked Capacity Plus, acceso restringido RAS, llamadas privadas, datos, emergencia y entrada por PTT a una llamada en curso. Conserva una copia del codeplug y usa un firmware y un editor compatibles.


## Siseo durante las pausas de recepción digital

El DM36 silencia el amplificador del altavoz tras 160 ms de audio digital muy bajo.
La primera sílaba o tono que supere el umbral lo reactiva antes de salir por el altavoz.
La entrada del módem permanece activa. El ajuste es automático y conserva el silencio
con el volumen a cero. Puede quedar siseo mientras se escucha la voz. Falta comprobar
en el equipo la reducción de ruido y la reproducción de voces muy suaves.

## Recepción P25 en redes simulcast

La compensación experimental de ecos viene activada en el receptor P25 Fase 1, tanto en canales convencionales como en el canal de control y la voz FDMA de sistemas troncales. No requiere editar el codeplug. El módem estima el efecto de los símbolos vecinos durante la sincronización y solo aplica la corrección si reduce el error. Al perder la sincronización o cambiar de frecuencia descarta esos coeficientes.

Se probó con audio de discriminador a 8 kHz y ecos simulados. La entrada del módem carece de muestras I/Q, así que esta mejora tiene límites frente a distorsión LSM intensa. Falta validarla en redes reales. La transmisión no cambia.

En la imagen experimental `-p25p2`, el receptor de voz TDMA también puede sincronizarse desde cualquiera de las dos cabeceras de una pareja fuerte. Sigue verificando la ranura, el grupo y el estado de cifrado antes de abrir el audio.

## Talk Around y acceso directo al VFO

En **Ajustes → Teclas**, puedes asignar **Modo directo (Talk Around)** a la pulsación corta
o larga de una tecla programable. En un canal convencional FM o DMR con desplazamiento,
transmite en la frecuencia de recepción. Pulsa la tecla otra vez para recuperar el desplazamiento.

Mantén pulsado **Back** para ir al VFO que ya tienes configurado en el radio.
La pulsación corta sigue retrocediendo en los menús.

## Escaneo cercano y Morse

Los perfiles estándar **Full, Multimode y DMR + FM** incluyen **Tools → Frequency Scan**
(**Herramientas → Escaneo cercano** en español) y **Tools → Morse**. También se encuentran desde
la búsqueda de Home y desde **Quick → Signals**.

Frequency Scan busca señales por pasos de frecuencia y RSSI, prueba los decodificadores disponibles
y permite mantener una frecuencia para escucharla, continuar o guardar una referencia RX Only.
Con **RX past bands** activo usa los intervalos RX habilitados, incluida la cobertura experimental
de 16 a 1120 MHz. El tiempo de detección depende del paso y de la duración de la señal; esta ruta
es un barrido del receptor, no un contador instantáneo de banda ancha.

Morse decodifica tonos sobre una portadora FM continua con **RX source → FM audio**
(**Entrada RX → Audio FM**), la fuente predeterminada. Acepta tonos de **400 a 1000 Hz**;
configura **Speed** (**Velocidad**) a la misma velocidad del transmisor, entre **5 y 40 WPM**.
La velocidad no se detecta automáticamente. Selecciona **RF envelope** (**Envolvente RF**)
para una portadora que se encienda y apague con los puntos y rayas. La herramienta también
incluye práctica en el altavoz y envío explícito de tonos sobre FM en canales que permitan TX.
Consulta el [procedimiento para recibir Morse](docs/cw-envelope.md).

La corrección no se ha probado en un DM36 físico. Sensibilidad, temporización RF y niveles
de audio siguen pendientes de medición. Consulta las [notas del DM36](docs/dm36.md).

Menú Morse generado por el simulador del firmware:

![Morse](docs/ui/morse.png)

## Tono D-STAR y pantalla

**Burbujas rosa** es el estilo visual predeterminado. En **Ajustes › Pantalla › Estilo visual** hay nueve
paletas de burbujas más y se pueden elegir los diseños anteriores. RadioFoundry y Factory Classic usan rosa
con el tema predeterminado. Noche, Alto contraste y Negro/naranja siguen disponibles como temas de pantalla.

En **Settings → Talk & listen → D-STAR TX tone**, **Treble (Agudos)** reduce los graves profundos y
realza la voz. Es el nuevo ajuste inicial. Si antes tenías **Normal**, selecciona **Normal** de nuevo
para desactivar la ecualización. **Low cut** y **Bright** conservan su ajuste. El cambio se guarda y
se aplica en la siguiente pulsación de PTT.

Adaptación del [audio D-STAR de Jeff Gustafson (jeffgus)](https://github.com/jeffgus/DM32-nxdn-p25/releases/tag/v2026.12.13-b50da3a8).
El preamplificador digital de D-STAR usa +30 dB con limitador de picos. **Mic gain** sigue ajustando el nivel.
El codificador realza los armónicos de la voz cuando distingue el habla del ruido de fondo.
La calidad de este cambio queda pendiente de escucha en un receptor físico.

En **Settings → Display → Theme → Night Shift Green** (en español, **Noche (verde)**),
el texto y los indicadores aparecen en verde sobre negro. Al cambiar de tema se recuperan
los colores personalizados.

En **Settings → Display → Theme → Black/orange**, la pantalla usa fondo negro y texto y números
naranjas. El tema también está disponible en la imagen DMR/FM. Los estados de alarma conservan
sus indicadores de atención. Ambas opciones son voluntarias y conservan los valores anteriores
al actualizar.

En D‑STAR se recupera el indicativo al incorporarse tarde a una llamada. **Ajustes → Mi radio**
permite configurar el sufijo de hasta cuatro caracteres. Gracias a **9V1BF** por las pruebas de interoperabilidad.

## Bluetooth

**Settings → Connections → Host port → Bluetooth** activa el enlace de datos del módulo ET25SE.
El editor web ofrece **DM36 Bluetooth (experimental)** para leer y escribir el codeplug en navegadores compatibles con
Web Bluetooth. El estado del módulo aparece en Connections. Para regresar al cable, selecciona **Cable**;
el radio también arranca siempre con Cable. La instalación de firmware usa el cable.

El controlador está basado en la implementación MIT de Joshua Fuller y RadioFoundry, con sus licencias y créditos
conservados. Esta revisión incluye pruebas de software; la comprobación en tu unidad sigue pendiente.
El audio del auricular, su micrófono y el PTT Bluetooth necesitan completar la integración de hardware y no están
habilitados en esta versión. Consulta [los detalles y las pruebas pendientes](docs/dm36-bluetooth.md).

## Pantalla de actualización

Al entrar en **PC Loader** desde el firmware, la foto del gato aparece en todos
los temas junto con el estado de conexión y la indicación para salir. La pantalla
la dibuja la versión instalada, así que el cambio se verá al volver a entrar en
PC Loader después de instalar esta versión. El cargador de fábrica queda intacto.

### FM fuera de banda nominal en la imagen experimental

Para transmitir en **todos los modos disponibles** en 200–350 MHz, usa
`python3 tools/build_current.py --board dm36 --extended-tx`. La imagen **-xtx** permite FM, DMR, P25, NXDN,
YSF, M17 y D-STAR en el VFO y en memorias con TX autorizado. Conserva los límites de
excitación del amplificador durante las ráfagas digitales. Los canales de solo recepción,
AM y AUTO siguen sin transmitir. Esta opción es experimental y requiere validación de RF en banco.

La opción `python3 tools/build_current.py --board dm36 --extended-fm` genera una imagen separada con el sufijo
`-xfm`. Habilita 200–350 MHz para recepción y PTT manual en FM estrecha (12,5 kHz), incluso con
**RX past bands** desactivado. Elige FM en el VFO o una memoria autorizada para TX. Se conservan los bloqueos
de los canales de solo recepción, de los modos digitales y del hotspot en ese intervalo. La compilación
normal conserva sus límites anteriores.

El equipo requiere datos de calibración válidos y limita la excitación del amplificador. La potencia indicada
en pantalla no es una medida de salida en este intervalo. La sensibilidad, la potencia y las emisiones
espurias están pendientes de medición. Verifica el equipo en banco con carga de 50 Ω y analizador antes
de usar una antena. Transmite únicamente en las frecuencias y condiciones autorizadas.

## WIRES-X

En un canal o VFO YSF, abre **Menú rápido › 9 WX › Buscar nodo**. Usa **Conectar por ID** con los cinco dígitos
de la sala o **Desconectar** para cerrar el enlace. El nodo tiene que admitir WIRES-X por radio.

**Salas** pide al nodo una página de hasta 20 salas. **Buscar salas** permite escribir hasta 16 caracteres
del nombre. Usa **Página siguiente** o **Página anterior** para recorrer los resultados. Al pulsar **OK**
sobre una sala, el radio solicita la conexión. Espera a que aparezca **Conectado** antes de usar el PTT.

**Buscar nodo** reconoce la respuesta de 127 bytes con subcódigo `1` y estado `5` como una sala enlazada.
Si el nodo responde en un formato desconocido y no llega otra respuesta válida antes de que termine la espera,
el radio muestra **Formato de respuesta no compatible**. Las listas incompletas o con suma de verificación
incorrecta se descartan. Gracias a **9V1BF** por los cambios de compatibilidad, las capturas SDR y las pruebas
por radio de la versión aportada, y a **Jeff Gustafson** por la implementación de referencia del directorio.

**Conectar** y **Desconectar** aceptan el prefijo `5D 41 5F` con cualquier cuarto byte.
Si la respuesta pasa la suma de verificación y no confirma lo solicitado, baja hasta **Motivo**,
**Bytes de resp.** y **Sec/Est/ETX** en **9 WX**. La secuencia y el estado se muestran en hexadecimal
y la posición de ETX en decimal. `--` indica que faltaba el estado. Si ves **Sin confirmar**,
**Sala incorrecta** indica que el nodo informó otra sala y **Sigue conectado** indica que el enlace
seguía activo tras pedir la desconexión.
El radio puede consultar el estado una vez antes de mostrar el diagnóstico, sin repetir la orden.

Si el radio indica **RX** y después aparece **Sin respuesta**, revisa la fila **RX**.
**Data FR 1/4** indica que llegó en orden el primer fragmento de los cuatro esperados.
Con **4/4**, aún se exige que la respuesta corresponda a la consulta y pase la suma de verificación.
**DG-ID** indica que el filtro rechazó tráfico. **DN**, **VW** o **V/D-1** indican un modo de voz.
El receptor vuelve a decodificar los bloques dañados usando el nivel de cada símbolo y conserva
las comprobaciones de CRC. Esta segunda pasada se realiza en recepción, sin volver a transmitir.

El equipo envía la orden de conectar o desconectar una vez. Acepta el acuse del nodo o un informe
de estado que confirme la sala solicitada o la desconexión. Si a los seis segundos de terminar la transmisión
falta la confirmación y el equipo sigue libre en la misma frecuencia, envía una sola consulta **Buscar nodo**.
**Sin confirmar** significa que el nodo pudo aplicar la orden, pero el equipo no recibió una confirmación válida.
**Sin respuesta** queda reservado para una consulta manual sin respuesta válida.

Si aparece **Desconectado** junto con el
nombre del nodo, la consulta tuvo éxito y el nodo está libre. Si aparece **Sin respuesta**, verifica el indicativo
YSF, las frecuencias y la desviación del nodo. El DG-ID de recepción 00 acepta respuestas de cualquier DG-ID.
La interoperabilidad con nodos físicos sigue pendiente de prueba.

## Compilar

```sh
python3 tools/build_current.py --board dm36
```

La imagen completa compila FM, DMR, P25, NXDN48/96, YSF, M17 y D-STAR. El puerto actual está dirigido a la placa **DM36-C7000-V2.0**. El primer arranque y la interoperabilidad por RF de esta compilación requieren pruebas en un DM-36 físico.

La imagen de banco se genera sin el códec AMBE. Se aceptan los códecs de **DM36.NRFB.01.015**, **DM36.NRFB.01.020** y **DM36.NRFB.01.026** desde un respaldo completo de la memoria de programa del equipo. Cada versión tiene su propio perfil y se comprueban los hashes del código y sus tablas antes de incorporarlos. La .015 conserva su identificación `dm36-015`; no necesita instalar primero el firmware de fábrica .020. Para la .026, las herramientas y el flasher reubican las referencias a tablas dentro de la memoria reservada y comprueban también el hash del código resultante.

La compatibilidad de extracción y carga del códec .015 se ha comprobado con el respaldo proporcionado y con el validador de slots del firmware. Las pruebas de software cubren los tres perfiles; en esta revisión no se dispuso de los respaldos originales .020 y .026 para repetir la extracción con sus bytes reales. El encendido, audio y funcionamiento por RF de un DM-36 físico con estos perfiles aún requieren una prueba de banco. El primer arranque usa el perfil DM36 del cargador ROM y requiere respaldos verificados de ambas memorias.

## AUTO digital reception

Select **AUTO** in the VFO mode tile or the memory channel editor, then tune to a digital voice or control frequency. AUTO probes the decoders included in the installed build. In **Tools → Frequency Scan**, the held signal shows the detected mode, signaling identifiers and the control or voice frequency when available. **Save RX Only** stores the frequency as an AUTO memory. Add that memory through the zone editor.

AUTO uses the radio's receive-only interlock. The DMR Tier III follower can use a matching programmed control channel and its logical channel table. It can also follow an absolute frequency grant. P25 Phase 1 uses its identifier tables. NXDN Type-C uses site broadcasts where frequency assignments are available. An unresolved grant stays on the control frequency. A saved AUTO memory reacquires the system when selected. PTT and subscriber access are disabled while AUTO owns the receiver.

The host simulator exercises invalid control CRCs, an unlisted talkgroup, a missing mapping, an absolute grant on another frequency, PTT during a call, loss of signal, and return to the original VFO. Phase 2 TDMA voice is unavailable in this decoder. Field checks are still needed for acquisition time, weak signals, audio and grant following on each board and modem revision. A single receiver probes modes sequentially and may miss short transmissions.

### Entering a missing grant channel

Open **Tools → Frequency Scan** while AUTO is receiving a control channel, then select **Missing channel**. In **Map channel**, press OK, enter the voice frequency in MHz and press OK again. The radio stores up to eight receive mappings per control frequency, keyed by protocol and by the complete grant channel number. Selecting the same control frequency in the VFO or a saved AUTO memory uses the same entries. Existing programmed plans and broadcast identifiers still work. P25 overrides are for Phase 1 FDMA. An advertised TDMA grant remains unsupported.

### DM36 con dmrtc

Si una red convierte el TG 314946 en 215695, activa **Marcación ETSI de grupos (DM36)** en la sección Radio del sistema Tier III del editor compatible. Conserva el TG decimal en el contacto y en la lista RX. La opción se guarda en el bit `0x2000` de opciones de ese sistema. Los codeplugs anteriores mantienen los IDs directos.

Mantén la pareja RX y TX del abonado en la tabla de cada LCN. Con el aprendizaje activo, si el sitio anuncia exactamente esa pareja al revés, el radio mantiene la dirección programada. Una pareja nueva se sigue aprendiendo.

En FM, el audio se silencia después de cuatro lecturas consecutivas sin el tono configurado. Falta comprobar la respuesta del detector de la radio ante los cierres PL y DCS en repetidores reales.

### P25 ADP (ARC4-40)

En el CPS, crea una clave **P25 ADP (ARC4-40)** de diez dígitos hexadecimales, selecciónala en **Encryption** del canal P25 y escribe el codeplug. Usa el mismo ID y la misma clave en ambos equipos. Los canales convencionales transmiten y reciben. En sistemas troncalizados, la clave se usa para recibir voz de fase 1.
