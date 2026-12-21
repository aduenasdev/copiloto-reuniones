# barreras Specification

## Purpose

Las comprobaciones que bloquean un cambio antes de que llegue a `main`. Son iguales para personas y agentes, y fallan
cerradas. Sin CI, la última barrera es local aunque GitHub proteja `main` en el repositorio público: ganchos de git,
ganchos y permisos de Claude Code y la revisión de Alejandro (ADR 0004).

Los ganchos del agente analizan órdenes y rutas como texto. Cubren comillas, heredocs, opciones globales, órdenes
compuestas o anidadas y comodines, pero no todas las formas de esconder una orden: una variable o un alias pueden
esquivarlos. Por eso ninguna barrera del agente es la última, y quien fusiona es Alejandro.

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
(127.0.0.1 o ::1). El código de la aplicación SHALL NOT importar librerías de red, tampoco de forma dinámica con un
nombre escrito en el código. La única excepción SHALL ser `meeting_copilot.adapters.models.download`, que puede
importar `urllib.request` y nada más (ADR 0006).

#### Scenario: Conexión hacia fuera durante las pruebas
- **WHEN** una prueba intenta abrir una conexión a una dirección externa
- **THEN** la conexión se bloquea antes de salir y la prueba falla

#### Scenario: Importar una librería de red
- **WHEN** un módulo de la aplicación importa una librería de red (por ejemplo, `requests`, `httpx`, `ssl` o
  `urllib.request`), o la carga con `importlib.import_module("httpx")`
- **THEN** la comprobación única falla y nombra el módulo y la librería

#### Scenario: Red fuera del módulo de descarga
- **WHEN** cualquier módulo distinto de `meeting_copilot.adapters.models.download` importa `urllib.request`, o ese
  módulo importa otra librería de red (por ejemplo, `http.client` o `huggingface_hub`)
- **THEN** la comprobación única falla y nombra el módulo y la librería

### Requirement: Secretos
Un secreto SHALL bloquearse antes de llegar al repositorio, tanto si lo escribe una persona como un agente, con
cualquier herramienta. Si la búsqueda de secretos no puede ejecutarse, la acción SHALL bloquearse.

#### Scenario: Commit con un secreto
- **WHEN** se intenta hacer commit de un fichero que contiene un token
- **THEN** el commit se rechaza y el mensaje nombra la regla que lo detectó, sin mostrar el secreto

#### Scenario: El agente escribe un secreto
- **WHEN** el agente intenta escribir un fichero o ejecutar una orden que contiene un token, también desde PowerShell
  o una herramienta de un servidor MCP
- **THEN** la acción se bloquea antes de ejecutarse

#### Scenario: El buscador de secretos no está disponible
- **WHEN** el agente intenta escribir y el buscador de secretos no se encuentra
- **THEN** la acción se bloquea con un mensaje que lo explica

### Requirement: Claves fuera del alcance del agente
El agente SHALL NOT leer, buscar ni modificar nada dentro de la carpeta de claves del equipo (`claves-fuera-repos`),
con ninguna herramienta, aunque la ruta lleve barras invertidas, mayúsculas, comodines o trozos entre comillas.

#### Scenario: Leer un fichero de claves
- **WHEN** el agente intenta leer o buscar en `claves-fuera-repos`
- **THEN** la acción se bloquea

#### Scenario: Ruta escondida
- **WHEN** el agente usa `cat ../clav*/x.env` o `open('claves-'+'fuera-repos/x')`
- **THEN** la acción se bloquea, y un comodín corto como `ls c*` no se confunde con la carpeta

### Requirement: Configuración de las barreras
Cambiar la configuración de las barreras (ganchos, comprobaciones, reglas de los agentes y dependencias) SHALL pedir
confirmación a una persona antes de aplicarse cuando lo intenta un agente, con una herramienta de escritura (también
de un servidor MCP) o con una orden que parece escribir en esos ficheros.

#### Scenario: El agente edita la configuración de una barrera
- **WHEN** el agente intenta editar un fichero de configuración de las barreras
- **THEN** la herramienta pide confirmación a la persona antes de aplicar el cambio

#### Scenario: Una orden escribe en la configuración
- **WHEN** el agente ejecuta `echo x > justfile` o `rm .git/hooks/pre-push`
- **THEN** la herramienta pide confirmación, y una orden que solo lee (`cat justfile`) no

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
por terminada una tarea con cambios sin confirmar fuera de la documentación (`docs/` y los `.md` de la raíz), SHALL
ejecutarse la comprobación única. Si falla, el agente SHALL recibir el error y seguir trabajando.

#### Scenario: Push con una comprobación en rojo
- **WHEN** se intenta hacer push y la comprobación única falla
- **THEN** el push se rechaza

#### Scenario: El agente termina con la comprobación en rojo
- **WHEN** el agente da la tarea por terminada, hay cambios fuera de la documentación (código, pruebas, scripts,
  configuración o specs) y la comprobación única falla
- **THEN** el agente recibe el final de la salida del error y no puede terminar todavía

#### Scenario: Evitar un bucle
- **WHEN** el agente ya está continuando por un bloqueo anterior al terminar
- **THEN** se le deja terminar y la comprobación pendiente queda a la revisión

### Requirement: Órdenes prohibidas a los agentes
Los agentes SHALL NOT fusionar pull requests (tampoco por la API), forzar un push, borrar ramas remotas, saltarse o
desactivar los ganchos de git (`--no-verify`, `SKIP`, `core.hooksPath` o desinstalarlos) ni borrar el repositorio.
La regla SHALL aplicarse también con opciones globales, dentro de una orden compuesta o anidada y desde PowerShell.
Fusiona Alejandro, en otra sesión.

#### Scenario: El agente intenta fusionar
- **WHEN** el agente intenta `gh pr merge`, sola, detrás de otra orden, con `gh -R <repo>`, dentro de `bash -c` o
  con `gh api … /pulls/<n>/merge`
- **THEN** la orden se deniega sin ejecutarse

#### Scenario: El agente intenta forzar un push
- **WHEN** el agente intenta `git push -f`, `git push -uf`, `git -C . push --force`, `git push origin +main` o
  `git push --mirror`
- **THEN** la orden se deniega sin ejecutarse

#### Scenario: El agente intenta saltarse los ganchos
- **WHEN** el agente intenta un commit o un push con `--no-verify` (o `-n` en el commit), con `SKIP=… git push`, con
  `core.hooksPath` o con `prek uninstall`
- **THEN** la orden se deniega sin ejecutarse

#### Scenario: Orden normal
- **WHEN** el agente sube su rama con `git push -u origin <rama>`, abre un PR con `gh pr create` o hace commit con
  un mensaje que contiene «-n» o «--no-verify» como texto
- **THEN** la orden no se bloquea por esta regla
