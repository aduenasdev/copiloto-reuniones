# idiomas Specification

## Purpose

Cómo habla el panel con el usuario: textos tipados en `ui/i18n/`, un módulo por idioma, inglés por defecto y el
idioma de Windows si hay traducción; `core` y `app` dan códigos y la interfaz los convierte en texto (ADR 0008).

## Requirements

### Requirement: Idioma de la interfaz
La interfaz SHALL mostrarse en el idioma elegido en la configuración. Con «Como el sistema», SHALL usar el primer
idioma de Windows que tenga traducción, comparando el código de idioma (`es-ES` usa `es`). Si ninguno la tiene,
SHALL usar inglés. Debe haber, al menos, inglés y español.

#### Scenario: Windows en español
- **WHEN** Windows tiene `es-ES` como primer idioma y el panel abre con «Como el sistema»
- **THEN** la interfaz sale en español

#### Scenario: Windows en un idioma sin traducción
- **WHEN** Windows tiene `de-DE` como único idioma
- **THEN** la interfaz sale en inglés

### Requirement: Textos tipados y completos
Cada texto visible SHALL estar en la dataclass `Texts`. Cada idioma SHALL ser un módulo de `ui/i18n/` con una
constante `TEXTS` que da todos sus campos. La interfaz SHALL NOT escribir textos visibles a mano. `just check` SHALL
fallar si a un idioma le falta un texto, si un texto está vacío o si sus parámetros no son los del inglés.

#### Scenario: Texto que falta
- **WHEN** se añade un campo a `Texts` y no se añade a `es.py`
- **THEN** `just check` falla en pyright y nombra el campo

#### Scenario: Parámetro distinto
- **WHEN** el texto español de `transcribing` usa `{segundos}` y el inglés usa `{seconds}`
- **THEN** `just check` falla y nombra el campo y el idioma

#### Scenario: Texto escrito a mano
- **WHEN** un widget de `ui/` llama a `setText("Start")` con una cadena escrita en el código
- **THEN** `just check` falla y nombra el fichero y la línea

### Requirement: Un idioma nuevo es un fichero
Añadir un idioma SHALL bastar con añadir su módulo a `ui/i18n/`. El idioma SHALL aparecer en el selector con su
propio nombre, sin tocar ninguna lista ni otro código.

#### Scenario: Francés
- **WHEN** se añade `ui/i18n/fr.py` con todos los textos y `language_name="Français"`
- **THEN** el selector de idioma ofrece «Français» y, con Windows en francés, la interfaz sale en francés

### Requirement: Cambio de idioma en vivo
Al guardar otro idioma en la configuración, todas las vistas abiertas, el menú de la bandeja y los avisos visibles
SHALL pasar al idioma nuevo sin reiniciar. Las fechas y horas SHALL escribirse según ese idioma.

#### Scenario: De inglés a español
- **WHEN** el panel está en inglés con una reunión en marcha y se elige español
- **THEN** botones, menú y estado pasan a español y la reunión sigue sin perder frases

### Requirement: Avisos con código
Los avisos y errores que `core` y `app` dan a la interfaz SHALL llevar un código (`NoticeCode`) y sus parámetros, no
un texto. La interfaz SHALL convertirlos con `Texts`, y cada código SHALL tener su texto en todos los idiomas. Los
logs SHALL seguir en español y sin datos de la reunión.

#### Scenario: Fuente silenciada en inglés
- **WHEN** la sesión avisa con `SOURCE_SILENT` y hablante Otros, y la interfaz está en inglés
- **THEN** la franja muestra el texto inglés de ese aviso, con «Others»

#### Scenario: Código sin texto
- **WHEN** se añade un código a `NoticeCode` sin su texto en `ui/i18n/notices.py`
- **THEN** `just check` falla y nombra el código
