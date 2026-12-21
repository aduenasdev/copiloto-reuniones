# transcripcion Specification

## Purpose

Motor de voz real, Parakeet TDT 0.6B v3 int8 con onnx-asr en la CPU, detrás del puerto `SpeechRecognizer`: convierte
cada trozo de voz en texto con puntuación, carga el modelo solo de su carpeta verificada y nunca descarga nada, porque
onnx-asr va sin `huggingface_hub` (ADR 0011).

## Requirements

### Requirement: Motor de voz Parakeet v3
El adaptador `adapters/asr/parakeet.py` SHALL implementar el puerto `SpeechRecognizer` con onnx-asr y Parakeet TDT
0.6B v3 int8 en la CPU. `transcribe` SHALL devolver el texto del trozo con la puntuación y las mayúsculas del modelo,
o una cadena vacía si no entiende nada. SHALL NOT escribir el texto en ningún log.

#### Scenario: Voz limpia
- **WHEN** se transcribe `limpio-davefx.wav` del banco con el modelo descargado
- **THEN** el texto se parece a la referencia (WER por debajo del umbral de voz limpia)

#### Scenario: Trozo sin voz entendible
- **WHEN** se transcribe un trozo de ruido blanco de 1 s
- **THEN** devuelve una cadena, vacía o corta, sin lanzar excepción

#### Scenario: Logs sin texto
- **WHEN** se transcribe un trozo con voz con los logs a nivel DEBUG
- **THEN** ningún registro contiene palabras del texto devuelto

### Requirement: Modelo de Parakeet solo de su carpeta verificada
`bootstrap` SHALL dar al adaptador la carpeta de Parakeet solo si está completa y cumple el SHA-256 del catálogo
(ADR 0006). Si falta o no cumple, crear el motor SHALL lanzar `EngineUnavailableError` con `MODEL_MISSING` y la orden
`just modelos descargar parakeet-v3`. El modelo SHALL cargarse una vez por proceso. Los SHA-256 SHALL comprobarse
antes de cargarlo; con el modelo ya cargado en el proceso, una reunión nueva SHALL reutilizarlo sin volver a
calcularlos.

#### Scenario: Sin modelo
- **WHEN** se pide el motor `parakeet-v3` y la carpeta de modelos está vacía
- **THEN** se lanza `EngineUnavailableError` con `MODEL_MISSING` y la orden, y no se abre ninguna conexión

#### Scenario: Fichero dañado
- **WHEN** `encoder-model.int8.onnx` no cumple su SHA-256
- **THEN** el motor no se crea y el aviso es el mismo que sin modelo

#### Scenario: Segunda reunión
- **WHEN** se crea el motor dos veces en el mismo proceso
- **THEN** el modelo se carga una sola vez y los SHA-256 se calculan una sola vez

### Requirement: onnx-asr sin descarga
onnx-asr SHALL instalarse sin extras y `huggingface_hub` SHALL NOT estar instalado (ADR 0011). Solo
`meeting_copilot.adapters.asr.parakeet` SHALL importar `onnx_asr`. `bootstrap` SHALL fijar `HF_HUB_OFFLINE=1` al
cargarse. `just check` SHALL fallar si se incumple alguna de las tres cosas.

#### Scenario: Dependencia que trae huggingface_hub
- **WHEN** `huggingface_hub` aparece instalado en el entorno
- **THEN** `just check` falla y nombra la librería y el ADR 0011

#### Scenario: onnx_asr fuera del adaptador
- **WHEN** un módulo de `app`, `ui`, `bootstrap` u otra familia de adaptadores importa `onnx_asr`
- **THEN** `just check` falla y nombra el módulo

#### Scenario: Carpeta que no existe
- **WHEN** el adaptador recibe una carpeta que no existe
- **THEN** lanza `EngineUnavailableError` sin llamar a onnx-asr

### Requirement: Parakeet en la configuración
`parakeet-v3` SHALL estar en el registro `RECOGNIZERS`, antes de `fake`, con la etiqueta «Parakeet v3». Con el modelo
descargado SHALL salir como disponible y SHALL ser el motor de voz por defecto; sin él, SHALL salir como no disponible
con el motivo y la orden.

#### Scenario: Primera vez con el modelo
- **WHEN** no hay configuración guardada y el modelo de Parakeet está descargado y verificado
- **THEN** el motor de voz por defecto es `parakeet-v3`

#### Scenario: Sin modelo
- **WHEN** se abre Configuración sin el modelo de Parakeet
- **THEN** «Parakeet v3» sale como no disponible, con la orden `just modelos descargar parakeet-v3`, y no deja
  guardarlo

### Requirement: Telemetría apagada también con Parakeet
Al cargar Parakeet, `ORT_DISABLE_TELEMETRY` SHALL valer `1` y el adaptador SHALL llamar a
`onnxruntime.disable_telemetry_events()` antes de crear las sesiones (ADR 0010).

#### Scenario: Carga del modelo
- **WHEN** el adaptador carga Parakeet
- **THEN** `ORT_DISABLE_TELEMETRY` vale `1` y los eventos de telemetría están desactivados
