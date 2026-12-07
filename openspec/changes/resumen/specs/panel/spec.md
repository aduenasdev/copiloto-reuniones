## ADDED Requirements

### Requirement: Zona del resumen
Con un resumen en marcha o terminado, el panel SHALL mostrar una zona encima de las frases, que se puede plegar, con
el estado («Resumiendo…», «parte N de M», «Listo», «Cancelado» o el aviso), el texto a medida que llega y el botón
Cancelar mientras trabaja. Sus textos SHALL estar en `Texts`, en todos los idiomas.

#### Scenario: Se escribe en vivo
- **WHEN** el modelo entrega el resumen en cinco trozos
- **THEN** la zona muestra el texto creciendo trozo a trozo, sin congelar la ventana

#### Scenario: Plegar
- **WHEN** se pliega la zona del resumen
- **THEN** solo queda su barra con el estado, y la lista de frases ocupa el resto

### Requirement: Notificación del resumen
Con la ventana escondida, el programa SHALL notificar con la bandeja cuando el resumen termina o falla, sin el texto
ni el título de la reunión.

#### Scenario: Resumen listo en la bandeja
- **WHEN** el resumen termina con la ventana escondida
- **THEN** sale la notificación «Resumen listo», sin el texto
