// Scan relay for Gear Deals (a Cloudflare Worker).
// The public page can't hold a GitHub key, so it asks this worker, which holds one (the GITHUB_TOKEN secret,
// a fine-grained token limited to this repo with "Actions: read and write").
//   GET  /status -> {scanning, started, last_started, last_finished}
//   POST /scan   -> starts the "Scan deals" workflow, unless a scan is running or one finished within the cooldown.

const REPO = "wasatchwildflour/gear-deals";
const WORKFLOW = "scan.yml";
const COOLDOWN_MINUTES = 60; // at most one button scan an hour after the last finished scan

function reply(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: {
      "content-type": "application/json",
      "access-control-allow-origin": "*",
      "access-control-allow-methods": "GET, POST, OPTIONS",
      "cache-control": "no-store",
    },
  });
}

function github(env, path, init = {}) {
  return fetch(`https://api.github.com/repos/${REPO}${path}`, {
    ...init,
    headers: {
      authorization: `Bearer ${env.GITHUB_TOKEN}`,
      accept: "application/vnd.github+json",
      "x-github-api-version": "2022-11-28",
      "user-agent": "gear-deals-scan-button",
      ...(init.headers || {}),
    },
  });
}

async function runs(env) {
  const r = await github(env, `/actions/workflows/${WORKFLOW}/runs?per_page=15`);
  if (!r.ok) throw new Error(`GitHub said ${r.status}`);
  const list = (await r.json()).workflow_runs || [];
  const active = list.find((x) => x.status !== "completed");
  // The last run that really scanned. Scheduled runs that the gate skipped finish in seconds, so they don't count.
  const done = list.find((x) => x.status === "completed" && x.conclusion === "success" &&
    Date.parse(x.updated_at) - Date.parse(x.run_started_at || x.created_at) > 3 * 60e3);
  return {
    scanning: !!active,
    started: active ? active.run_started_at || active.created_at : null,
    last_started: done ? done.run_started_at || done.created_at : null,
    last_finished: done ? done.updated_at : null,
  };
}

export default {
  async fetch(request, env) {
    const { pathname } = new URL(request.url);
    if (request.method === "OPTIONS") return reply({});
    try {
      if (pathname === "/status" && request.method === "GET") return reply(await runs(env));
      if (pathname === "/scan" && request.method === "POST") {
        const s = await runs(env);
        if (s.scanning) return reply({ ...s, started_now: false });
        const next = s.last_finished ? Date.parse(s.last_finished) + COOLDOWN_MINUTES * 60e3 : 0;
        if (Date.now() < next) return reply({ ...s, started_now: false, next_allowed: new Date(next).toISOString() }, 429);
        const r = await github(env, `/actions/workflows/${WORKFLOW}/dispatches`, {
          method: "POST",
          headers: { "content-type": "application/json" },
          body: JSON.stringify({ ref: "main" }),
        });
        if (r.status !== 204) return reply({ error: `GitHub said ${r.status}` }, 502);
        return reply({ ...s, scanning: true, started: new Date().toISOString(), started_now: true });
      }
      return reply({ error: "not found" }, 404);
    } catch (e) {
      return reply({ error: String((e && e.message) || e) }, 502);
    }
  },
};
