import { internalQueryGeneric, internalMutationGeneric } from "convex/server";
import { v } from "convex/values";

export const read = internalQueryGeneric({
  args: { known: v.string() },
  handler: async (ctx, { known }) => {
    const head = await ctx.db.query("head").unique();
    if (!head || head.version === known) return null;
    return { version: head.version, data: (await ctx.db.query("parts").order("asc").collect()).map(p => p.data).join("") };
  }
});

export const replace = internalMutationGeneric({
  args: { version: v.string(), data: v.string(), previous: v.string() },
  handler: async (ctx, {version, data, previous}) => {
    const head = await ctx.db.query("head").unique();
    if ((head?.version ?? "") !== previous) return false;
    for (const part of await ctx.db.query("parts").collect()) await ctx.db.delete(part._id);
    for (let i = 0; i < data.length; i += 700000)
      await ctx.db.insert("parts", { data: data.slice(i, i + 700000) });
    if (head) await ctx.db.patch(head._id, { version });
    else await ctx.db.insert("head", { version });
    return true;
  }
});

function history(ctx, version) {
  return ctx.db.query("history").withIndex("by_version", q => q.eq("version",version)).unique();
}

export const lookup = internalQueryGeneric({
  args: { version: v.string() },
  handler: async (ctx, {version}) => (await history(ctx, version))?.data ?? null
});

export const archive = internalMutationGeneric({
  args: { version: v.string(), data: v.string() },
  handler: async (ctx, block) => {
    if (!(await history(ctx, block.version))) await ctx.db.insert("history", block);
  }
});
