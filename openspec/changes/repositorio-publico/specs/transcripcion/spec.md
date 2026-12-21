## MODIFIED Requirements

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
