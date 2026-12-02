// Disparador externo para ejecutar update.yml en GitHub Actions mediante Cron Trigger.

const DISPATCH_URL =
  "https://api.github.com/repos/dakuar/dakuar/actions/workflows/update.yml/dispatches";
const RETRY_DELAYS_MS = [1000, 2000];
const FETCH_TIMEOUT_MS = 15000;
const defaultSleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

export async function dispatch(
  env,
  { fetch = globalThis.fetch, sleep = defaultSleep, log = console } = {},
) {
  const token = typeof env?.GH_DISPATCH_TOKEN === "string" ? env.GH_DISPATCH_TOKEN.trim() : "";
  if (!token) {
    throw new Error("Falta el secreto GH_DISPATCH_TOKEN");
  }

  const init = {
    method: "POST",
    headers: {
      Authorization: `Bearer ${token}`,
      Accept: "application/vnd.github+json",
      "X-GitHub-Api-Version": "2022-11-28",
      "User-Agent": "dakuar-disparador",
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ ref: "main" }),
  };

  for (let attempt = 0; attempt <= RETRY_DELAYS_MS.length; attempt++) {
    let response;
    try {
      response = await fetch(DISPATCH_URL, {
        ...init,
        signal: AbortSignal.timeout(FETCH_TIMEOUT_MS),
      });
    } catch (error) {
      const err = new Error(`Error de red al disparar el workflow: ${error?.name || "Error"}`);
      if (attempt < RETRY_DELAYS_MS.length) {
        await sleep(RETRY_DELAYS_MS[attempt]);
        continue;
      }
      throw err;
    }

    if (response.status === 204) {
      log.log("dispatch ok");
      return;
    }

    const err = new Error(`GitHub dispatch falló con status ${response.status}`);
    if (response.status < 500) {
      throw err;
    }
    if (attempt < RETRY_DELAYS_MS.length) {
      await sleep(RETRY_DELAYS_MS[attempt]);
      continue;
    }
    throw err;
  }
}

export default {
  async scheduled(_event, env, _ctx) {
    await dispatch(env);
  },
};
