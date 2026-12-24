import { httpRouter, httpActionGeneric } from "convex/server";
import { internal } from "./_generated/api";
import page from "./page.js";

const http = httpRouter();
const headers = {
  "Cache-Control": "private, no-store",
  "Referrer-Policy": "no-referrer",
  "X-Content-Type-Options": "nosniff",
  "Content-Security-Policy":
    "default-src 'none'; connect-src 'self'; style-src 'unsafe-inline'; script-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
};
function reply(body, status = 200, type = "text/plain") {
  return new Response(body, {
    status,
    headers: { ...headers, "Content-Type": type + "; charset=utf-8" },
  });
}
http.route({
  path: "/",
  method: "GET",
  handler: httpActionGeneric(async () => reply(page.html, 200, "text/html")),
});
http.route({
  pathPrefix: "/",
  method: "GET",
  handler: httpActionGeneric(async (_ctx, req) => {
    const pathname = new URL(req.url).pathname;
    if (/^\/(?:portfolio|schedule|report|changelog|design|ws-[a-z0-9_-]+)\.html$|^\/design$/.test(pathname)) {
      return reply(page.html, 200, "text/html");
    }
    return reply("Not found", 404);
  }),
});
http.route({
  path: "/app.js",
  method: "GET",
  handler: httpActionGeneric(async () => reply(page.js, 200, "application/javascript")),
});
http.route({
  path: "/public",
  method: "GET",
  handler: httpActionGeneric(async (ctx, req) => {
    const known = req.headers.get("If-None-Match") || "";
    const result = await ctx.runQuery(internal.store.readPublic, { known });
    if (!result) return reply(null, 204);
    return new Response(result.data, {
      status: 200,
      headers: {
        ...headers,
        "Cache-Control": "public, max-age=15",
        ETag: result.version,
        "Content-Type": "application/json; charset=utf-8",
      },
    });
  }),
});
http.route({
  path: "/public",
  method: "POST",
  handler: httpActionGeneric(async (ctx, req) => {
    const expected = process.env.WRITER_HASH;
    const auth = req.headers.get("Authorization") || "";
    if (!expected || !/^Bearer [a-f0-9]{64}$/.test(auth)) return reply("Unauthorized", 401);
    if ((await sha(auth.slice(7))) !== expected) return reply("Unauthorized", 401);
    const { data, version } = await req.json();
    if (
      typeof data !== "string" ||
      !data ||
      data.length > 900000 ||
      !/^[a-f0-9]{64}$/.test(version)
    )
      return reply("Invalid", 400);
    await ctx.runMutation(internal.store.replacePublic, { version, data });
    return reply(null, 204);
  }),
});

async function sha(value) {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(value));
  return Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, "0")).join("");
}

for (const method of ["GET", "POST"]) {
  http.route({
    path: "/snapshot",
    method,
    handler: httpActionGeneric(async (ctx, req) => {
      const write = method === "POST";
      const expected = write ? process.env.WRITER_HASH : process.env.READER_HASH;
      const auth = req.headers.get("Authorization") || "";
      if (!expected || !/^Bearer [a-f0-9]{64}$/.test(auth)) return reply("Unauthorized", 401);
      if ((await sha(auth.slice(7))) !== expected) return reply("Unauthorized", 401);
      const params = new URL(req.url).searchParams;
      const block = params.get("block");
      const publisher = req.headers.get("X-Portfolio-Publisher");
      let proof;
      if (write && publisher !== null) {
        const epoch = Number(req.headers.get("X-Portfolio-Epoch"));
        const sequence = Number(req.headers.get("X-Portfolio-Sequence") ?? -1);
        if (
          !/^[a-f0-9]{64}$/.test(publisher) ||
          !Number.isSafeInteger(epoch) ||
          epoch < 1 ||
          !Number.isSafeInteger(sequence) ||
          sequence < 0
        )
          return reply("Invalid proof", 400);
        proof = { publisherHash: await sha(publisher), epoch, sequence };
      }
      if (write && params.has("probe")) {
        const status = await ctx.runQuery(internal.store.probe, proof ? { proof } : {});
        return status ? reply(JSON.stringify(status), 200, "application/json") : reply(null, 409);
      }
      if (block !== null) {
        if (!/^[a-f0-9]{64}$/.test(block)) return reply("Invalid", 400);
        if (!write) {
          const data = await ctx.runQuery(internal.store.lookup, { version: block });
          return data ? reply(JSON.stringify({ data }), 200, "application/json") : reply(null, 204);
        }
        const { data } = await req.json();
        if (typeof data !== "string" || !data || data.length > 900000) return reply("Invalid", 400);
        const ok = await ctx.runMutation(internal.store.archive, {
          version: block,
          data,
          ...(proof ? { proof } : {}),
        });
        return reply(null, ok ? 204 : 409);
      }
      if (!write) {
        const known = req.headers.get("If-None-Match") || "";
        const result = await ctx.runQuery(internal.store.read, { known });
        return result ? reply(JSON.stringify(result), 200, "application/json") : reply(null, 204);
      }
      const { data, version, previous, operation } = await req.json();
      if (
        typeof data !== "string" ||
        !data ||
        data.length > 4000000 ||
        !/^[a-f0-9]{64}$/.test(version) ||
        typeof previous !== "string"
      )
        return reply("Invalid", 400);
      if (proof && (typeof operation !== "string" || !/^[a-f0-9]{64}$/.test(operation)))
        return reply("Invalid operation", 400);
      const fields = proof ? { proof, operation, fingerprint: await sha(data) } : {};
      const ok = await ctx.runMutation(internal.store.replace, { data, version, previous, ...fields });
      return reply(null, ok ? 204 : 409);
    }),
  });
}
export default http;
