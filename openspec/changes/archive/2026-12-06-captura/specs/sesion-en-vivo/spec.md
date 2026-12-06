## ADDED Requirements

### Requirement: Aviso de fuente silenciada
La sesión SHALL avisar a quien escucha (`SessionListener.on_warning`, que no cuenta como error) cuando una fuente
entrega 3 s seguidos de silencio absoluto (todas las muestras a cero), porque es lo que llega de una salida o un
micrófono silenciados. SHALL avisar una vez por tramo de
silencio y SHALL nombrar el hablante de la fuente. El aviso SHALL NOT llevar audio ni texto de la reunión.

#### Scenario: Salida silenciada
- **WHEN** la fuente de Otros entrega 3 s de trozos a cero
- **THEN** quien escucha recibe un solo aviso que nombra a Otros y sugiere mirar si está silenciada

#### Scenario: Silencio que se rompe
- **WHEN** la fuente entrega 2 s a cero, un trozo con sonido y otros 2 s a cero
- **THEN** no hay aviso

#### Scenario: Silencio que vuelve
- **WHEN** después de un aviso llega sonido y luego otros 3 s a cero
- **THEN** quien escucha recibe un segundo aviso

#### Scenario: Loopback sin sonido
- **WHEN** la salida no entrega ningún trozo, porque no suena nada, o entrega trozos vacíos
- **THEN** no hay aviso: que no llegue nada no es silencio absoluto

#### Scenario: Ruido de sala
- **WHEN** el micrófono entrega 5 s de ruido muy bajo, pero distinto de cero
- **THEN** no hay aviso
