import { defineSchema, defineTable } from "convex/server";
import { v } from "convex/values";

export default defineSchema({
  ownership: defineTable({ epoch: v.number(), sequence: v.number(), publisherHash: v.string() })
    .index("by_key", ["publisherHash"])
    .index("by_epoch", ["epoch"]),
  operations: defineTable({
    id: v.string(),
    epoch: v.number(),
    sequence: v.number(),
    previous: v.string(),
    version: v.string(),
    fingerprint: v.string(),
  }).index("by_operation", ["id"]),
  head: defineTable({ version: v.string() }),
  parts: defineTable({ data: v.string() }),
  history: defineTable({ version: v.string(), data: v.string() }).index("by_version", ["version"]),
  publicHead: defineTable({ version: v.string(), data: v.string() }),
});
