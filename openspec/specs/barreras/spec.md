# barreras Specification

## Purpose

Las comprobaciones que bloquean un cambio antes de que llegue a `main`. Son iguales para personas y agentes, y fallan
cerradas. Como el repositorio es privado, en GitHub Free y sin CI, la última barrera es local: ganchos de git,
ganchos y permisos de Claude Code y la revisión de Alejandro (ADR 0004).

## Requirements

### Requirement: Comprobación única
El repositorio SHALL tener una sola orden de comprobación que ejecute formato, lint, tipos, contratos de arquitectura,
dependencias, pruebas con cobertura, búsqueda de secretos y validación de OpenSpec, y que termine con error si falla
cualquiera de ellas. La misma orden SHALL usarse en el gancho de git, en el gancho del agente y en la revisión.

#### Scenario: Todo en verde
- **WHEN** se ejecuta la comprobación única en un repositorio sin fallos
- **THEN** termina con código 0

#### Scenario: Una comprobación falla
- **WHEN** una sola de las comprobaciones falla (por ejemplo, un error de tipos)
- **THEN** la comprobación única termina con un código distinto de 0 y dice cuál ha fallado

### Requirement: Nada sale del equipo en las pruebas
Las pruebas SHALL fallar si el código intenta conectarse a cualquier dirección que no sea el propio equipo
(127.0.0.1 o ::1). El código de la aplicación SHALL NOT importar librerías de red.

#### Scenario: Conexión hacia fuera durante las pruebas
- **WHEN** una prueba intenta abrir una conexión a una dirección externa
- **THEN** la conexión se bloquea antes de salir y la prueba falla

#### Scenario: Importar una librería de red
- **WHEN** un módulo de la aplicación importa una librería de red (por ejemplo, `requests`, `httpx` o `urllib.request`)
- **THEN** la comprobación única falla y nombra el módulo y la librería

### Requirement: Secretos
Un secreto SHALL bloquearse antes de llegar al repositorio, tanto si lo escribe una persona como un agente. Si la
búsqueda de secretos no puede ejecutarse, la acción SHALL bloquearse.

#### Scenario: Commit con un secreto
- **WHEN** se intenta hacer commit de un fichero que contiene un token
- **THEN** el commit se rechaza y el mensaje nombra la regla que lo detectó, sin mostrar el secreto

#### Scenario: El agente escribe un secreto
- **WHEN** el agente intenta escribir un fichero o ejecutar una orden que contiene un token
- **THEN** la acción se bloquea antes de ejecutarse

#### Scenario: El buscador de secretos no está disponible
- **WHEN** el agente intenta escribir y el buscador de secretos no se encuentra
- **THEN** la acción se bloquea con un mensaje que lo explica

### Requirement: Claves fuera del alcance del agente
El agente SHALL NOT leer, buscar ni modificar nada dentro de la carpeta de claves del equipo (`claves-fuera-repos`).

#### Scenario: Leer un fichero de claves
- **WHEN** el agente intenta leer o buscar en `claves-fuera-repos`
- **THEN** la acción se bloquea

### Requirement: Configuración de las barreras
Cambiar la configuración de las barreras (ganchos, comprobaciones, reglas de los agentes y dependencias) SHALL pedir
confirmación a una persona antes de aplicarse cuando lo intenta un agente.

#### Scenario: El agente edita la configuración de una barrera
- **WHEN** el agente intenta editar un fichero de configuración de las barreras
- **THEN** la herramienta pide confirmación a la persona antes de aplicar el cambio

### Requirement: Mensajes de commit
Cada mensaje de commit SHALL seguir el formato convencional `<tipo>(<ámbito>): <descripción>`. En una rama
`feat/<id>`, `fix/<id>` o `chore/<id>` cuyo cambio de OpenSpec exista, el mensaje SHALL llevar el trailer
`OpenSpec-Change: <id>` con ese mismo id. Los commits de fusión y de reversión que genera git quedan exentos.

#### Scenario: Mensaje sin formato convencional
- **WHEN** se hace commit con el mensaje «arreglos varios»
- **THEN** el commit se rechaza y el mensaje explica el formato

#### Scenario: Falta el trailer en una rama de cambio
- **WHEN** se hace commit en `feat/<id>`, existe el cambio de OpenSpec `<id>` y el mensaje no lleva `OpenSpec-Change: <id>`
- **THEN** el commit se rechaza

#### Scenario: Trailer con otro id
- **WHEN** el trailer nombra un cambio distinto del de la rama
- **THEN** el commit se rechaza y dice qué id esperaba

### Requirement: Comprobación al terminar y antes de subir
Antes de cada push SHALL ejecutarse la comprobación única, y el push SHALL rechazarse si falla. Cuando el agente da
por terminada una tarea con cambios sin confirmar en el código, las pruebas o los scripts, SHALL ejecutarse la
comprobación única. Si falla, el agente SHALL recibir el error y seguir trabajando.

#### Scenario: Push con una comprobación en rojo
- **WHEN** se intenta hacer push y la comprobación única falla
- **THEN** el push se rechaza

#### Scenario: El agente termina con la comprobación en rojo
- **WHEN** el agente da la tarea por terminada, hay cambios en el código y la comprobación única falla
- **THEN** el agente recibe el final de la salida del error y no puede terminar todavía

#### Scenario: Evitar un bucle
- **WHEN** el agente ya está continuando por un bloqueo anterior al terminar
- **THEN** se le deja terminar y la comprobación pendiente queda a la revisión

### Requirement: Órdenes prohibidas a los agentes
Los agentes SHALL NOT fusionar pull requests, forzar un push, saltarse los ganchos de git ni borrar el repositorio,
tampoco dentro de una orden compuesta. Fusiona Alejandro, en otra sesión.

#### Scenario: El agente intenta fusionar
- **WHEN** el agente intenta ejecutar `gh pr merge`, sola o detrás de otra orden
- **THEN** la orden se deniega sin ejecutarse

#### Scenario: El agente intenta saltarse los ganchos
- **WHEN** el agente intenta un commit o un push con `--no-verify` (o `-n` en el commit)
- **THEN** la orden se deniega sin ejecutarse

#### Scenario: Orden normal
- **WHEN** el agente sube su rama con `git push -u origin <rama>` o abre un PR con `gh pr create`
- **THEN** la orden no se bloquea por esta regla
