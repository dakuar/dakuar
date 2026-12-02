import test from "node:test";
import assert from "node:assert/strict";
import { dispatch } from "./worker.mjs";

const EXPECTED_URL =
  "https://api.github.com/repos/dakuar/dakuar/actions/workflows/update.yml/dispatches";
const TOKEN = "tok-prueba-123";

function makeLog() {
  const entries = [];
  return {
    entries,
    log: (...args) => entries.push(args.map(String).join(" ")),
  };
}

test("204 ok ejecuta un solo fetch con cabeceras y body correctos", async () => {
  const calls = [];
  const sleeps = [];
  const logger = makeLog();

  await dispatch(
    { GH_DISPATCH_TOKEN: TOKEN },
    {
      fetch: async (url, init) => {
        calls.push({ url, init });
        return new Response(null, { status: 204 });
      },
      sleep: async (ms) => sleeps.push(ms),
      log: logger,
    },
  );

  assert.equal(calls.length, 1);
  assert.equal(calls[0].url, EXPECTED_URL);
  assert.equal(calls[0].init.method, "POST");
  assert.equal(calls[0].init.body, '{"ref":"main"}');
  assert.deepEqual(calls[0].init.headers, {
    Authorization: `Bearer ${TOKEN}`,
    Accept: "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
    "User-Agent": "dakuar-disparador",
    "Content-Type": "application/json",
  });
  assert.deepEqual(sleeps, []);
  assert.deepEqual(logger.entries, ["dispatch ok"]);
  assert.ok(!logger.entries.join("\n").includes(TOKEN));
});

test("401 y 404 fallan sin reintento y sin filtrar el token", async () => {
  for (const status of [401, 404]) {
    let fetchCount = 0;
    const sleeps = [];
    const logger = makeLog();

    await assert.rejects(
      () =>
        dispatch(
          { GH_DISPATCH_TOKEN: TOKEN },
          {
            fetch: async () => {
              fetchCount += 1;
              return new Response(null, { status });
            },
            sleep: async (ms) => sleeps.push(ms),
            log: logger,
          },
        ),
      (err) => {
        assert.match(err.message, new RegExp(String(status)));
        assert.ok(!err.message.includes(TOKEN));
        return true;
      },
    );

    assert.equal(fetchCount, 1);
    assert.deepEqual(sleeps, []);
    assert.ok(!logger.entries.join("\n").includes(TOKEN));
  }
});

test("500 reintenta exactamente 2 veces con 1000 y 2000 ms y falla", async () => {
  let fetchCount = 0;
  const sleeps = [];
  const logger = makeLog();

  await assert.rejects(
    () =>
      dispatch(
        { GH_DISPATCH_TOKEN: TOKEN },
        {
          fetch: async () => {
            fetchCount += 1;
            return new Response(null, { status: 500 });
          },
          sleep: async (ms) => sleeps.push(ms),
          log: logger,
        },
      ),
    (err) => {
      assert.match(err.message, /500/);
      assert.ok(!err.message.includes(TOKEN));
      return true;
    },
  );

  assert.equal(fetchCount, 3);
  assert.deepEqual(sleeps, [1000, 2000]);
  assert.ok(!logger.entries.join("\n").includes(TOKEN));
});

test("500 seguido de 204 termina bien tras un reintento", async () => {
  const statuses = [500, 204];
  let fetchCount = 0;
  const sleeps = [];
  const logger = makeLog();

  await dispatch(
    { GH_DISPATCH_TOKEN: TOKEN },
    {
      fetch: async () => {
        const status = statuses[fetchCount++];
        return new Response(null, { status });
      },
      sleep: async (ms) => sleeps.push(ms),
      log: logger,
    },
  );

  assert.equal(fetchCount, 2);
  assert.deepEqual(sleeps, [1000]);
  assert.deepEqual(logger.entries, ["dispatch ok"]);
});

test("fallo de red reintenta 2 veces y si luego hay 204 se recupera", async () => {
  let fetchCount = 0;
  const sleeps = [];
  const logger = makeLog();

  await assert.rejects(
    () =>
      dispatch(
        { GH_DISPATCH_TOKEN: TOKEN },
        {
          fetch: async () => {
            fetchCount += 1;
            throw new TypeError(`network down ${TOKEN}`);
          },
          sleep: async (ms) => sleeps.push(ms),
          log: logger,
        },
      ),
    (err) => {
      assert.match(err.message, /Error de red/);
      assert.ok(!err.message.includes(TOKEN));
      return true;
    },
  );

  assert.equal(fetchCount, 3);
  assert.deepEqual(sleeps, [1000, 2000]);

  let recoveredCount = 0;
  const recoveredSleeps = [];
  await dispatch(
    { GH_DISPATCH_TOKEN: TOKEN },
    {
      fetch: async () => {
        recoveredCount += 1;
        if (recoveredCount === 1) {
          throw new TypeError("transient");
        }
        return new Response(null, { status: 204 });
      },
      sleep: async (ms) => recoveredSleeps.push(ms),
      log: logger,
    },
  );

  assert.equal(recoveredCount, 2);
  assert.deepEqual(recoveredSleeps, [1000]);
});

test("200 y 301 fallan sin reintento ni sleep", async () => {
  for (const status of [200, 301]) {
    let fetchCount = 0;
    const sleeps = [];
    const logger = makeLog();

    await assert.rejects(
      () =>
        dispatch(
          { GH_DISPATCH_TOKEN: TOKEN },
          {
            fetch: async () => {
              fetchCount += 1;
              return new Response(null, { status });
            },
            sleep: async (ms) => sleeps.push(ms),
            log: logger,
          },
        ),
      (err) => {
        assert.match(err.message, new RegExp(String(status)));
        assert.ok(!err.message.includes(TOKEN));
        return true;
      },
    );

    assert.equal(fetchCount, 1);
    assert.deepEqual(sleeps, []);
    assert.ok(!logger.entries.join("\n").includes(TOKEN));
  }
});

test("fetch recibe un AbortSignal nuevo en cada intento", async () => {
  const signals = [];
  await dispatch(
    { GH_DISPATCH_TOKEN: TOKEN },
    {
      fetch: async (_url, init) => {
        signals.push(init.signal);
        return new Response(null, { status: 204 });
      },
      sleep: async () => {},
      log: makeLog(),
    },
  );
  assert.equal(signals.length, 1);
  assert.ok(signals[0] !== undefined);
  assert.ok(signals[0] instanceof AbortSignal);

  const retrySignals = [];
  const statuses = [500, 204];
  let idx = 0;
  await dispatch(
    { GH_DISPATCH_TOKEN: TOKEN },
    {
      fetch: async (_url, init) => {
        retrySignals.push(init.signal);
        return new Response(null, { status: statuses[idx++] });
      },
      sleep: async () => {},
      log: makeLog(),
    },
  );
  assert.equal(retrySignals.length, 2);
  assert.ok(retrySignals[0] instanceof AbortSignal);
  assert.ok(retrySignals[1] instanceof AbortSignal);
  assert.notEqual(retrySignals[0], retrySignals[1]);
});

test("sin token falla sin llamar a fetch", async () => {
  for (const env of [{}, { GH_DISPATCH_TOKEN: "" }]) {
    let fetchCount = 0;
    await assert.rejects(
      () =>
        dispatch(env, {
          fetch: async () => {
            fetchCount += 1;
            return new Response(null, { status: 204 });
          },
        }),
      /GH_DISPATCH_TOKEN/,
    );
    assert.equal(fetchCount, 0);
  }
});
