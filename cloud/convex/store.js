import { internalQueryGeneric, internalMutationGeneric } from "convex/server";
import { v } from "convex/values";

export const read = internalQueryGeneric({
  args: { known: v.string() },
  handler: async (ctx, { known }) => {
    const head = await ctx.db.query("head").unique();
    if (!head || head.version === known) return null;
    return {
      version: head.version,
      data: (await ctx.db.query("parts").order("asc").collect()).map((p) => p.data).join(""),
    };
  },
});

// Only an administrator can bind a machine. There is no HTTP takeover path.
// Retain retired bindings so that a previous machine key cannot be recycled.
const binding = (ctx) => ctx.db.query("ownership").withIndex("by_epoch").order("desc").first();
const proof = v.optional(
  v.object({ publisherHash: v.string(), epoch: v.number(), sequence: v.number() }),
);
const authorized = (owner, p) =>
  owner ? owner.publisherHash === p?.publisherHash && owner.epoch === p.epoch : !p;

async function position(ctx, owner) {
  const head = await ctx.db.query("head").unique();
  return { epoch: owner?.epoch ?? 0, sequence: owner?.sequence ?? 0, version: head?.version ?? "" };
}

export const status = internalQueryGeneric({
  args: {},
  handler: async (ctx) => position(ctx, await binding(ctx)),
});

export const probe = internalQueryGeneric({
  args: { proof },
  handler: async (ctx, args) => {
    const owner = await binding(ctx);
    return owner && authorized(owner, args.proof) ? position(ctx, owner) : null;
  },
});

export const takeover = internalMutationGeneric({
  args: { epoch: v.number(), sequence: v.number(), version: v.string(), publisherHash: v.string() },
  handler: async (ctx, args) => {
    const current = await position(ctx, await binding(ctx));
    if (
      current.epoch !== args.epoch ||
      current.sequence !== args.sequence ||
      current.version !== args.version
    )
      throw Error("Stale takeover position");
    if (
      !/^[a-f0-9]{64}$/.test(args.publisherHash) ||
      (await ctx.db
        .query("ownership")
        .withIndex("by_key", (q) => q.eq("publisherHash", args.publisherHash))
        .first())
    )
      throw Error("A fresh publisher binding is required");
    const owner = { epoch: args.epoch + 1, sequence: 0, publisherHash: args.publisherHash };
    await ctx.db.insert("ownership", owner);
    return position(ctx, owner);
  },
});

export const replace = internalMutationGeneric({
  args: {
    version: v.string(),
    data: v.string(),
    previous: v.string(),
    proof,
    operation: v.optional(v.string()),
    fingerprint: v.optional(v.string()),
  },
  handler: async (ctx, { version, data, previous, proof: p, operation, fingerprint }) => {
    const owner = await binding(ctx);
    if (!authorized(owner, p)) return false;
    if (owner) {
      if (!operation || !fingerprint) return false;
      const prior = await ctx.db
        .query("operations")
        .withIndex("by_operation", (q) => q.eq("id", operation))
        .unique();
      if (prior)
        return (
          prior.epoch === p.epoch &&
          prior.sequence === p.sequence &&
          prior.previous === previous &&
          prior.version === version &&
          prior.fingerprint === fingerprint
        );
      if (owner.sequence !== p.sequence) return false;
    }
    const head = await ctx.db.query("head").unique();
    if ((head?.version ?? "") !== previous) return false;
    if (owner) {
      await ctx.db.insert("operations", {
        id: operation,
        epoch: p.epoch,
        sequence: p.sequence,
        previous,
        version,
        fingerprint,
      });
      await ctx.db.patch(owner._id, { sequence: owner.sequence + 1 });
    }
    for (const part of await ctx.db.query("parts").collect()) await ctx.db.delete(part._id);
    for (let i = 0; i < data.length; i += 700000)
      await ctx.db.insert("parts", { data: data.slice(i, i + 700000) });
    if (head) await ctx.db.patch(head._id, { version });
    else await ctx.db.insert("head", { version });
    return true;
  },
});

function history(ctx, version) {
  return ctx.db
    .query("history")
    .withIndex("by_version", (q) => q.eq("version", version))
    .unique();
}

export const lookup = internalQueryGeneric({
  args: { version: v.string() },
  handler: async (ctx, { version }) => (await history(ctx, version))?.data ?? null,
});

export const archive = internalMutationGeneric({
  args: { version: v.string(), data: v.string(), proof },
  handler: async (ctx, { proof: p, ...block }) => {
    const owner = await binding(ctx);
    if (!authorized(owner, p) || (owner && owner.sequence !== p.sequence)) return false;
    if (!(await history(ctx, block.version))) await ctx.db.insert("history", block);
    return true;
  },
});

export const readPublic = internalQueryGeneric({
  args: { known: v.string() },
  handler: async (ctx, { known }) => {
    const head = await ctx.db.query("publicHead").unique();
    if (!head || head.version === known) return null;
    return { version: head.version, data: head.data };
  },
});

export const replacePublic = internalMutationGeneric({
  args: { version: v.string(), data: v.string() },
  handler: async (ctx, { version, data }) => {
    const head = await ctx.db.query("publicHead").unique();
    if (head) await ctx.db.patch(head._id, { version, data });
    else await ctx.db.insert("publicHead", { version, data });
    return true;
  },
});
