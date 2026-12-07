# 0010. Telemetría de onnxruntime

- Estado: propuesta (pendiente de la aprobación de Alejandro)
- Fecha: 2026-12-07
- Decide: Alejandro Dueñas
- Desarrolla: ADR 0001 (todo local) y ADR 0006 (descarga de modelos)

## Contexto

Los modelos locales (Silero ahora, Parakeet en `transcripcion`) se ejecutan con onnxruntime, de Microsoft, con
licencia MIT. Su `Privacy.md`, que viene dentro del paquete, dice:

- las versiones oficiales recogen eventos de uso, con la telemetría **activada por defecto**;
- en Windows usan dos mecanismos:
  - el ETW del sistema (TraceLogging): los eventos los recoge Windows y los envía a Microsoft según la configuración
    de datos de diagnóstico de Windows;
  - una librería propia, 1DS, que los envía por HTTPS a Microsoft desde el propio proceso. El `Privacy.md` actual dice
    que la usan las versiones oficiales para Windows.

Si la aplicación enviara datos por su cuenta, rompería el ADR 0001. Y `pytest-socket` no lo vería, porque las
conexiones del código nativo no pasan por el `socket` de Python.

**Lo comprobado en onnxruntime 1.32.0**, la versión que resuelve `uv.lock`, el 7-dic-2026, leyendo los binarios
`onnxruntime.dll` y `onnxruntime_pybind11_state.pyd`:

- **Telemetría por ETW:** está (`WindowsTelemetry`, `TraceLogging`, `DisableTelemetryEvents`).
- **Red:** ningún cliente enlazado. No hay `winhttp.dll`, `wininet.dll` ni `ws2_32.dll`, ni curl, mbedTLS u OpenSSL,
  ni direcciones de recogida (`events.data.microsoft.com`). Las URL que aparecen son de documentación.
- **Python:** el paquete expone `onnxruntime.disable_telemetry_events()`.

Es decir, esta versión no abre conexiones por su cuenta. Sí deja eventos que Windows puede enviar según su
configuración.

## Decisión

1. **onnxruntime de PyPI, con la versión fijada en `uv.lock`.** Subir de versión es un PR que repite la comprobación
   del punto 3.
2. **Apagar lo que se pueda desde la aplicación:**
   - `bootstrap` fija `ORT_DISABLE_TELEMETRY=1` antes de importar onnxruntime. Según su documentación, eso impide
     crear la librería 1DS si una versión futura la trae;
   - el adaptador llama a `onnxruntime.disable_telemetry_events()` al cargar el modelo, lo que suprime los eventos que
     no son esenciales.
3. **Una barrera que falla cerrada:** una prueba de `tests/test_local_only.py` lee los binarios de onnxruntime
   instalados. Falla si enlazan un cliente de red (`winhttp`, `wininet`, `ws2_32`, curl, mbedTLS u OpenSSL) o si
   traen 1DS. Una actualización que meta envío propio rompe `just check` antes de llegar a `main`.
4. **Lo que queda se dice:** el README y `docs/licencias.md` explican que onnxruntime puede dejar eventos de uso a
   Windows, que nunca llevan audio ni texto de la reunión (son datos del motor: versión, proveedor, tiempos), y que se
   apagan desde la configuración de datos de diagnóstico de Windows.

## Consecuencias

- La aplicación sigue sin abrir ninguna conexión hacia fuera, y ahora hay una prueba que lo vigila también en el
  código nativo de onnxruntime.
- Puede quedar un evento mínimo de inicio en el ETW de Windows. Su destino lo decide la configuración de Windows del
  usuario, no la aplicación.
- Cada subida de onnxruntime pasa por la barrera.

## Alternativas descartadas

- **Compilar onnxruntime sin telemetría (`--no_telemetry`):** elimina todo, pero obliga a compilar y mantener una
  versión propia de un proyecto C++ grande en cada actualización.
- **El paquete `silero-vad` con PyTorch:** cientos de MB y su propio código nativo, sin ventaja de privacidad.
- **Detección de voz sin modelo (energía o webrtcvad):** falla con ruido, que es justo lo que el banco mide.
- **Solo un bloqueo en el cortafuegos:** depende de que el usuario lo configure. Se puede recomendar, pero no
  sustituye a la barrera.
