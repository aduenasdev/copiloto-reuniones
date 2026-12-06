## ADDED Requirements

### Requirement: Aviso de voz en proceso
Justo antes de transcribir un trozo de voz, la sesión SHALL avisar a quien escucha con `on_pending` (hablante,
inicio y duración). Cuando el motor termina, con texto, vacío o con un fallo, SHALL avisar con `on_settled`
(hablante e inicio).

#### Scenario: Orden de los avisos
- **WHEN** el motor transcribe un trozo con texto
- **THEN** quien escucha recibe `on_pending`, después la frase y después `on_settled`

#### Scenario: Fallo del motor
- **WHEN** el motor falla con un trozo
- **THEN** quien escucha recibe `on_pending`, el error y `on_settled`

### Requirement: Hora de inicio de la reunión
Al empezar, la sesión SHALL guardar la fecha y hora de inicio con zona horaria, y la transcripción SHALL llevarla,
para que cada frase tenga su hora de reloj.

#### Scenario: Hora de una frase
- **WHEN** una sesión empieza a las 10:30:00 y una frase empieza a los 12 s
- **THEN** la transcripción da 10:30:00 como inicio y la frase sale a las 10:30:12
