# 0003. Interfaz con PySide6

- Estado: aceptada
- Fecha: 2026-12-06
- Decide: Alejandro Dueñas (todo lo recomendado en `docs/decisiones.md`, punto 44)

## Contexto

El panel necesita:
- quedarse siempre encima de las demás ventanas;
- mostrar texto que llega desde otros hilos (captura y transcripción);
- tener selectores de dispositivo y medidores de nivel;
- poder probarse automáticamente.

## Decisión

PySide6 (Qt 6), con pruebas en pytest-qt. La captura y la transcripción corren fuera del hilo de la interfaz y le
pasan los datos con señales de Qt.

## Consecuencias

- La ventana se queda encima con `Qt.WindowStaysOnTopHint`.
- Instalación pesada (unos cientos de MB) y Qt bajo LGPL: se usa como librería, sin modificarla.
- Solo `meeting_copilot.ui` importa PySide6. Un contrato de import-linter lo hará cumplir cuando entre la dependencia.

## Alternativas descartadas

- **CustomTkinter:** más simple, pero se prueba peor y el trabajo entre hilos es manual.
- **pywebview, Flet o NiceGUI:** añaden una capa web o Flutter que no hace falta para un panel.
