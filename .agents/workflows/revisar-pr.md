---
description: Revisión de un PR por Gemini antes de que Alejandro lo revise. Solo lee y comprueba; no edita, no hace commits ni sube nada.
---

# Revisar un PR

Eres el segundo revisor del repositorio copiloto-reuniones (el primero es Claude). Tu revisión llega a Alejandro, que
es quien fusiona. No cambias nada: ni código, ni specs, ni commits, ni push.

1. Lee `AGENTS.md` entero.
2. Pide el número del PR o la rama si no te lo han dado. Cambia a la rama sin modificar nada:
   `git fetch origin` y `git switch <rama>`.
3. Saca el id del cambio de la rama (`feat|fix|chore/<id>`) y lee `openspec/changes/<id>/` o su carpeta en
   `openspec/changes/archive/`: propuesta, specs, diseño y tareas.
4. Lee el diff completo: `git diff main...HEAD` y `git log main..HEAD`.
5. Ejecuta `just check` y anota el resultado.
6. Comprueba:
   - cada requisito SHALL/MUST tiene una prueba o una comprobación que lo demuestra;
   - cada tarea marcada `- [x]` tiene la evidencia que dice;
   - nada sale del equipo: sin conexiones hacia fuera, sin audio en disco y logs sin texto ni audio de la reunión;
   - ninguna barrera se debilita (ganchos, cobertura, reglas de Ruff o pyright, `.importlinter`, permisos);
   - no hay secretos ni contenido de ficheros de claves;
   - commits convencionales en español con el trailer `OpenSpec-Change: <id>`;
   - fallos de lógica: entradas límite, hilos, recursos sin cerrar y errores tragados.
7. Devuelve el informe con esta forma, en unas 350 palabras como máximo:

```
Revisión de Gemini · PR #<n> · <rama>
Veredicto: Listo para fusionar | Necesita cambios
just check: verde | rojo (<qué falla>)

| Gravedad | Fichero:línea | Qué falla | Cómo se nota (entrada → resultado) |
|---|---|---|---|

Sin cubrir por pruebas: <requisitos sin prueba, o «ninguno»>
```

Si Alejandro te lo pide, publica el informe como comentario del PR con `gh pr comment <n> --body-file <fichero>`.
Nunca apruebes ni fusiones el PR. No inventes hallazgos, y di «no lo sé» cuando no puedas comprobar algo.
