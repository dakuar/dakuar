# Changelog

Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/).

## [Sin publicar]

### Añadido

- Disparador externo en `disparador/`: Worker de Cloudflare con cron `41 */6 * * *` que lanza `update.yml` con `workflow_dispatch`. Usa el secreto `GH_DISPATCH_TOKEN` y reintenta 2 veces ante 5xx o fallo de red. Guía de activación en `disparador/README.md`.
- Ficha: filas Hobbies, Repos con `Contributed`, Stars, Followers, Commits (12m), Pull Requests (12m) y Top Languages.
- Watchdog en `update.yml`: en corridas `schedule`, falla si no hubo ninguna `workflow_dispatch` en las últimas 12 h.

### Cambiado

- La escena de la izquierda escala con la altura de la ficha (`s=(H-44)/260`, anclada al suelo). La altura va de 350 a 570 px.
- `update.yml`: el cron de respaldo pasa de `17 */6 * * *` a `23 5,17 * * *`, con `timeout-minutes: 10` y permiso `actions: read`.
- `update.yml`: falla si `PROFILE_TOKEN` está vacío. Ya no cae a `GITHUB_TOKEN`.
- `README.md`: el texto alt de la imagen describe los pasatiempos y las estadísticas de GitHub.
