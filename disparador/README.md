# Disparador externo de `update.yml`

Worker de Cloudflare con Cron Trigger. Lanza el workflow `update.yml` de `dakuar/dakuar` con `workflow_dispatch`.

## Por qué existe

El cron `schedule` de GitHub se saltaba corridas. Entre el 18-nov y el 1-dic, 29 de 54 disparos esperados no corrieron. El 1-dic la ficha llevó unas 20 h sin actualizarse. GitHub documenta que `schedule` puede retrasarse o saltarse bajo carga. La causa exacta de cada hueco no se pudo demostrar.

## Qué hace

- Cada 6 h hace `POST https://api.github.com/repos/dakuar/dakuar/actions/workflows/update.yml/dispatches` con `{"ref":"main"}`.
- Espera la respuesta `204`.
- Reintenta 2 veces (a 1 s y a 2 s) solo ante 5xx o fallo de red.
- Los 4xx no se reintentan: el Worker termina con error.
- Lee el token del secreto `GH_DISPATCH_TOKEN`. El token no se escribe en logs.

## Horarios (UTC)

| Quién | Cron |
|---|---|
| Worker de Cloudflare (`wrangler.toml`) | `41 */6 * * *` |
| Respaldo en GitHub (`update.yml`) | `23 5,17 * * *` |

## Watchdog

Es un paso de `update.yml` que corre solo en ejecuciones `schedule`.

1. Busca la última corrida de `update.yml` con evento `workflow_dispatch`.
2. Si no hay ninguna, o tiene más de 12 h (43 200 s), el job termina en rojo.
3. Falla después de regenerar la ficha. GitHub avisa por correo del workflow fallido.

Así, si el Worker o su token dejan de funcionar, se nota en 12 h como máximo.

## Cómo activarlo

Lo hace Dakuar, después del visto de QA y de aprobar el PR. Estos pasos no se ejecutaron: **no verificado**.

1. En GitHub, crear un PAT fine-grained:
   - Acceso solo al repo `dakuar/dakuar`.
   - Permiso `Actions: Read and write` (`Metadata: Read` se añade solo).
   - Caducidad: 90 días.
2. Desde `disparador/`, guardarlo como secreto del Worker (no verificado):
   ```sh
   npx wrangler@4.170.0 secret put GH_DISPATCH_TOKEN
   ```
   Cuando lo pida, pegar `<valor-secreto>`.
3. Desplegar (no verificado):
   ```sh
   npx wrangler@4.170.0 deploy
   ```
4. Prueba de humo (no verificado): lanzar el Worker una vez desde el panel de Cloudflare y comprobar que hay una corrida nueva:
   ```sh
   gh run list --workflow update.yml --event workflow_dispatch --repo dakuar/dakuar
   ```

Nunca pongas el token en el repo, en `wrangler.toml` ni en el chat.

## Renovar el token

El PAT caduca a los 90 días. Renovar antes (recordatorio: día 75):

1. Crear otro PAT con los mismos permisos.
2. Repetir `npx wrangler@4.170.0 secret put GH_DISPATCH_TOKEN` con `<valor-secreto>`.
3. Revocar el PAT anterior.

El código no cambia. Si el token caduca antes, el watchdog lo delata en 12 h como máximo.

## Pruebas locales

```sh
cd disparador
node --test
```

Resultado en esta rama: 6 pruebas, 6 pasan.

## Desactivar

Quitar el Worker con `npx wrangler@4.170.0 delete` (no verificado) y revocar el PAT. El cron de respaldo de GitHub sigue activo, con la fiabilidad limitada de siempre.
