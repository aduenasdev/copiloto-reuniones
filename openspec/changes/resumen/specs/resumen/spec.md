## ADDED Requirements

### Requirement: Resumen al parar
Al parar una reunión con al menos una frase y un modelo de texto elegido, el panel SHALL empezar el resumen en otro
hilo, sin bloquear la interfaz. El resumen SHALL ser Markdown con tres apartados (decisiones, tareas y temas), SHALL
basarse solo en lo dicho y SHALL escribirse en el idioma de la reunión. Con «Ninguno», o sin frases, no SHALL haber
resumen.

#### Scenario: Parar con modelo
- **WHEN** se para una reunión con frases y el modelo de texto falso elegido
- **THEN** la zona del resumen muestra «Resumiendo…», después el texto a trozos y al final «Listo»

#### Scenario: Ninguno
- **WHEN** se para una reunión con «Ninguno» como modelo de texto
- **THEN** no aparece la zona del resumen y no se llama a ningún modelo

#### Scenario: Reunión sin frases
- **WHEN** se para una reunión sin ninguna frase
- **THEN** no se empieza ningún resumen

### Requirement: Cancelar el resumen
Mientras se escribe, el resumen SHALL poder cancelarse con un botón. Empezar otra reunión SHALL cancelarlo. Al
cancelar, el caso de uso SHALL dejar de leer y cerrar la respuesta del modelo.

#### Scenario: Cancelar a mano
- **WHEN** se pulsa Cancelar con el resumen a medias
- **THEN** el generador se cierra, la zona dice «Cancelado» y no se añade más texto

#### Scenario: Otra reunión
- **WHEN** se empieza otra reunión con un resumen en marcha
- **THEN** el resumen se cancela antes de que empiece la nueva

### Requirement: Reuniones largas por partes
Si la transcripción no cabe en el límite de tokens de una petición, el caso de uso SHALL partirla por frases, resumir
cada parte y juntar los resúmenes parciales en uno. SHALL avisar del progreso («parte N de M»). Ninguna frase SHALL
quedar fuera.

#### Scenario: Tres partes
- **WHEN** se resume una transcripción inventada de unos 30 000 tokens estimados con un generador falso
- **THEN** el generador recibe tres peticiones de partes y una de unir, y entre todas las partes están todas las frases

### Requirement: Fallo del modelo
Si el modelo falla o el servidor deja de responder, el resumen SHALL parar con un aviso con código, SHALL conservar
la transcripción intacta y SHALL NOT impedir guardar.

#### Scenario: Ollama se cierra a mitad
- **WHEN** el servidor falso corta la respuesta a la mitad
- **THEN** la zona del resumen muestra el aviso y la reunión se puede guardar sin resumen

### Requirement: Adaptador de Ollama
`adapters/llm/ollama.py` SHALL implementar `TextGenerator` con `/api/chat` de Ollama, con `stream`, `think: false`,
`options.num_ctx` y una temperatura baja, solo por `http.client` y solo hacia `127.0.0.1` (ADR 0012). Con otra
dirección SHALL lanzar `ValueError` sin conectar. SHALL NOT escribir mensajes ni respuestas en los logs.

#### Scenario: Respuesta a trozos
- **WHEN** un servidor falso en `127.0.0.1` responde tres líneas JSON con contenido y una con `done: true`
- **THEN** `stream` entrega los tres trozos en orden y la petición llevaba `think: false` y `num_ctx`

#### Scenario: Otra dirección
- **WHEN** se construye el adaptador con `192.168.1.10`
- **THEN** lanza `ValueError` y no abre ninguna conexión

#### Scenario: Cerrar a mitad
- **WHEN** quien consume deja de leer y llama a `close()`
- **THEN** la conexión se cierra

### Requirement: Disponibilidad del modelo de texto
Cada modelo del registro `GENERATORS` SHALL comprobar su disponibilidad con `/api/tags`, con 1 s de espera como
mucho. Sin servidor SHALL dar el aviso `SERVER_MISSING`; sin el modelo, `MODEL_MISSING` con `ollama pull <modelo>`;
con un modelo remoto («cloud»), `MODEL_REMOTE`, y no SHALL usarse.

#### Scenario: Ollama cerrado
- **WHEN** se abre Configuración sin nada escuchando en el puerto
- **THEN** el modelo sale como no disponible con `SERVER_MISSING`, en menos de 1 s

#### Scenario: Modelo cloud
- **WHEN** `/api/tags` lista el modelo con `remote_host`
- **THEN** sale como no disponible con `MODEL_REMOTE`

### Requirement: Modelo medido
El modelo del registro SHALL ser el que gane la medición entre Qwen3.5 4B y Gemma 4 E4B, con las transcripciones de
prueba de `tests/resumen/`. La medición (velocidad, tiempo, memoria, aciertos e inventos) SHALL quedar en el design.

#### Scenario: Registro
- **WHEN** se leen los registros de `bootstrap`
- **THEN** `GENERATORS` tiene un solo modelo real, el ganador, y el falso al final
