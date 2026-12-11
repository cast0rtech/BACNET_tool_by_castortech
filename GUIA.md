# Guía de uso — BACnet Local Tool

Esta guía explica cómo iniciar la herramienta, descubrir equipos BACnet/IP, consultar objetos y resolver los problemas de comunicación más frecuentes.

## 1. Requisitos

- Windows 10/11 y Python 3.11 o superior.
- Conexión del ordenador a la red BACnet/IP y permisos para enviar/recibir UDP.
- El adaptador de red correcto y su dirección IPv4/CIDR.
- Para investigación de protocolos en internet: una clave de Brave Search configurada en `BRAVE_SEARCH_API_KEY`.

Los lanzadores preparan el entorno virtual `.venv` e instalan `bacpypes3` y `httpx` cuando hace falta.

## 2. Abrir la interfaz gráfica

Haz doble clic en `run-bacnet-gui.cmd`. También puedes ejecutarlo desde PowerShell:

```powershell
cd C:\ruta\BACNET
.\run-bacnet-gui.cmd
```

La ventana incluye:

- **Local interface (IPv4/CIDR):** IP local del adaptador conectado a la red de control; puede incluir prefijo, por ejemplo `10.62.0.3/24`.
- **Broadcast address (optional):** dirección broadcast de la subred si se quiere forzar; normalmente se deja vacía para derivarla del CIDR.
- **UDP port:** puerto BACnet/IP, normalmente `47808` (`0xBAC0`).
- **Discovery wait:** tiempo durante el que la herramienta escucha respuestas `I-Am`.
- **Research protocols online:** investigación opcional del fabricante/modelo. Necesita `BRAVE_SEARCH_API_KEY`.

Pulsa **Discover devices**, selecciona un dispositivo en la tabla superior y abre **Object directory**. La lista muestra el tipo, instancia, nombre del objeto, valor actual, resumen de flags y una posible referencia del fabricante. Los nombres y valores se consultan secuencialmente con timeouts limitados para moderar la carga de controladores antiguos. Pulsa **Refresh object list** para consultarlos otra vez. Al seleccionar una fila se leen más propiedades en el panel de detalle. Si una propiedad no existe o no responde, se muestra como no disponible o con el error de lectura.

La pestaña **Live state** permite iniciar y detener polling continuo de los puntos definidos en un inventario JSON. La interfaz actual usa polling BACnet; no configura suscripciones COV automáticamente.

## 3. Descubrimiento desde CLI

```powershell
.\run-bacnet.cmd --interface 10.62.0.3/24 --timeout 6
```

Forzar broadcast y puerto:

```powershell
.\run-bacnet.cmd --interface 10.62.0.3/24 --broadcast 10.62.0.255 --port 47808 --timeout 8
```

Obtener las opciones completas:

```powershell
.\run-bacnet.cmd --help
```

La salida de descubrimiento es JSON e incluye los dispositivos encontrados y propiedades estándar del objeto Device cuando son legibles. Los resultados de investigación de protocolos incluyen fuentes para revisar.

## 4. Lectura periódica de puntos

La CLI necesita que se indiquen los objetos que se desean leer. Crea un archivo, por ejemplo `points.json`, usando el Device ID como clave:

```json
{
  "77000": [
    {"type": "analogInput", "instance": 30},
    {"type": "binaryInput", "instance": 7}
  ]
}
```

Inicia el polling y emite una línea JSON por lectura:

```powershell
.\run-bacnet.cmd --interface 10.62.0.3/24 --watch --points .\points.json --interval 10 --read-timeout 3 --retries 1 --concurrency 2
```

Detén el proceso con `Ctrl+C`. Los valores incluyen estado online, timestamp, calidad y fiabilidad/error cuando estén disponibles. Ajusta el intervalo, concurrencia y reintentos con cuidado para evitar demasiadas peticiones.

## 5. Referencias de puntos por fabricante

Las reglas siguientes proceden de tablas aportadas para esta herramienta. Son **pistas de mapeo**, no una detección automática del significado real del punto. El fabricante, firmware, configuración del controlador y proyecto de ingeniería pueden cambiar las asignaciones.

### CAREL

| Tipo BACnet / instancia | Referencia propuesta | Interpretación indicada |
| --- | --- | --- |
| `binaryValue`, 1–207 | `D001`–`D207` | Flags digitales; leer `presentValue`. |
| `analogValue`, 1–207 | `A001`–`A207` | Valores analógicos; leer `presentValue`, `units` y `statusFlags.inAlarm`. |
| `analogValue` o `multiStateValue`, 1001–1207 | `I001`–`I207` | Código de alarma o estado; interpretar con documentación CAREL y `stateText` si existe. |

### Saia PCD

- `binaryValue` / `binaryInput`: posible flag `F`; la instancia puede ser secuencial o corresponder a la dirección PCD. La tabla indica `presentValue=1` como activo y `0` como normal cuando así se haya configurado.
- `analogInput` / `analogValue`: posible registro `R`; leer valor y unidades. `eventState` solo aporta límites/alarma cuando el reporte intrínseco está configurado; revisar también `statusFlags.inAlarm`.
- `multiStateValue` / `multiStateInput`: leer el entero `presentValue` y consultar `stateText`. Los códigos de ejemplo (1 normal, 2 aviso, 3 alarma) dependen del proyecto.
- `eventEnrollment` / `notificationClass`: revisar configuración en PG5 BACnet Configurator.

### Riello UPS / RPS con NetMan 204, 208 o 208C

- `binaryInput:7`: alarma de temperatura; la tabla define `1` como sobretemperatura activa y `0` como normal.
- `analogInput:30`: temperatura interna del UPS en °C.
- `analogInput:33` (opcional): palabra de estado tipo bitmask; la tabla identifica Bit 1 como alarma de temperatura. Confirma la numeración de bits en el manual de la tarjeta/firmware.

La herramienta muestra una nota si `Model_Name` menciona una tarjeta NetMan, pero ese texto por sí solo no confirma la tarjeta instalada.

### WAGO

- I/O físico nativo: `binaryInput` para entradas digitales y `analogInput` para entradas analógicas, RTD o termopar. La tabla propone índices secuenciales empezando en 0, de izquierda a derecha en el carril DIN; confírmalo en la configuración real. Para BI, leer `presentValue`; para AI, revisar `statusFlags.fault` y `statusFlags.inAlarm` si hay límites intrínsecos habilitados.
- Variables del programa PLC: `binaryValue` / `multiStateValue`. La asignación es definida por el usuario en CODESYS/e!COCKPIT y vinculada en WAGO BACnet Configurator. Leer `presentValue` y `stateText` para estados múltiples.

## 6. Red y solución de problemas

### No aparecen dispositivos

1. Comprueba la IPv4/CIDR y selecciona la tarjeta conectada a la VLAN BACnet.
2. Comprueba el broadcast de esa subred. Un broadcast local normalmente no atraviesa routers.
3. Permite UDP entrante y saliente en el puerto BACnet configurado (por defecto 47808) en Windows Firewall y en firewalls intermedios.
4. Comprueba que el controlador y el PC comparten segmento de difusión o que hay BBMD/Foreign Device correctamente configurado para redes enrutadas.
5. Verifica que el dispositivo tenga BACnet/IP habilitado y que no filtre `Who-Is`.

### No se puede leer `objectList` o propiedades

Un equipo puede responder a `Who-Is` pero filtrar lecturas unicast por ACL, ruta de retorno, firewall o configuración BACnet. Revisa el error indicado, permisos de lectura y soporte de la propiedad en el equipo. Algunos controladores antiguos limitan el tamaño de las respuestas; la herramienta prueba lecturas indexadas de `objectList` y utiliza un fallback de array completo si expira la lectura inicial.

### Cambios de IP o equipos fuera de línea

Ejecuta de nuevo **Discover devices** para actualizar las direcciones anunciadas. Un timeout de polling marca el punto como sin respuesta/calidad deficiente; comprueba la ruta, DHCP, VLAN y disponibilidad del dispositivo. El `Device ID` BACnet identifica el dispositivo lógico, pero una dirección IP puede cambiar.

## 7. Buenas prácticas operativas

- Empieza con intervalos de 10 segundos o más y concurrencia baja.
- Consulta solo los puntos necesarios; no sondees miles de objetos con intervalos cortos.
- Usa timeouts moderados y pocos reintentos para evitar tormentas de tráfico cuando un controlador no responde.
- No interpretes una referencia de fabricante como una dirección confirmada: valida en la herramienta de ingeniería y documentación del modelo/firmware.
- La investigación online es auxiliar. Confirma protocolo, puertos, opciones de autenticación y habilitación con documentación oficial del modelo concreto.
- Evita escribir propiedades de control; esta herramienta está diseñada para descubrimiento y lectura.

## 8. Crear el instalador Windows

Desde PowerShell en Windows, instala las herramientas de compilación fijadas y ejecuta el script:

```powershell
.\.venv\Scripts\python.exe -m pip install -r packaging\requirements-build.txt
.\packaging\build_windows.ps1
```

El instalador se crea en `dist\Bacnet_CT_Tool_Setup.exe`, junto con su suma SHA-256. La carpeta de la aplicación empaquetada incluye `SBOM.spdx.json` (SPDX 2.3), guía, licencia y política de seguridad. La instalación es por usuario, dentro de `%LOCALAPPDATA%\Programs`, sin servicio residente ni apertura automática del firewall. También registra el desinstalador en Apps & Features y ofrece acceso directo al escritorio. El binario no está firmado digitalmente; para publicar una versión distribuida ampliamente, firma el EXE y el instalador con un certificado Authenticode de confianza y publica la firma/checksum por un canal autenticado.

## 9. Seguridad y marco europeo

Consulta [`SECURITY.md`](SECURITY.md) para reportar vulnerabilidades y [`SECURITY_ASSESSMENT.md`](SECURITY_ASSESSMENT.md) para el registro de riesgos, controles existentes y tareas pendientes. El diseño incorpora valores seguros por defecto (sin escrituras BACnet, investigación online opt-in, instalación sin elevación), pero eso no equivale a certificación, declaración de conformidad ni marcado CE. El Cyber Resilience Act puede aplicar según la función exacta del producto y cómo se comercialice; completa la evaluación legal/técnica y el proceso de gestión de vulnerabilidades antes de distribuirlo comercialmente en la UE.
