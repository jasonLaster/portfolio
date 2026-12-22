import { httpRouter, httpActionGeneric } from "convex/server";
import { internal } from "./_generated/api";
import page from "./page.js";

const http = httpRouter();
const headers = {
  "Cache-Control": "private, no-store",
  "Referrer-Policy": "no-referrer",
  "X-Content-Type-Options": "nosniff",
  "Content-Security-Policy": "default-src 'none'; connect-src 'self'; style-src 'unsafe-inline'; script-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
};
function reply(body, status = 200, type = "text/plain") {
  return new Response(body, { status, headers: {...headers, "Content-Type": type + "; charset=utf-8"} });
}
http.route({path: "/", method: "GET", handler: httpActionGeneric(async () => reply(page.html, 200, "text/html"))});
http.route({path: "/app.js", method: "GET", handler: httpActionGeneric(async () => reply(page.js, 200, "application/javascript"))});

for (const method of ["GET", "POST"]) {
  http.route({path: "/snapshot", method, handler: httpActionGeneric(async (ctx, req) => {
    const write = method === "POST";
    const expected = write ? process.env.WRITER_HASH : process.env.READER_HASH;
    const auth = req.headers.get("Authorization") || "";
    if (!expected || !/^Bearer [a-f0-9]{64}$/.test(auth)) return reply("Unauthorized", 401);
    const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(auth.slice(7)));
    const hash = Array.from(new Uint8Array(digest), b => b.toString(16).padStart(2,"0")).join("");
    if (hash !== expected) return reply("Unauthorized", 401);
    const block = new URL(req.url).searchParams.get("block");
    if (block !== null) {
      if (!/^[a-f0-9]{64}$/.test(block)) return reply("Invalid",400);
      if (!write) {
        const data = await ctx.runQuery(internal.store.lookup, {version:block});
        return data ? reply(JSON.stringify({data}),200,"application/json") : reply(null,204);
      }
      const {data} = await req.json();
      if (typeof data !== "string" || !data || data.length > 900000) return reply("Invalid",400);
      await ctx.runMutation(internal.store.archive, {version:block,data});
      return reply(null,204);
    }
    if (!write) {
      const known = req.headers.get("If-None-Match") || "";
      const result = await ctx.runQuery(internal.store.read, {known});
      return result ? reply(JSON.stringify(result), 200, "application/json") : reply(null, 204);
    }
    const { data, version, previous } = await req.json();
    if (typeof data !== "string" || !data || data.length > 4000000 ||
        !/^[a-f0-9]{64}$/.test(version) || typeof previous !== "string") return reply("Invalid", 400);
    const ok = await ctx.runMutation(internal.store.replace, {data, version, previous});
    return reply(null, ok ? 204 : 409);
  })});
}
export default http;
