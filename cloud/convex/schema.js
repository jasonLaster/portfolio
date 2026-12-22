import { defineSchema, defineTable } from "convex/server";
import { v } from "convex/values";

export default defineSchema({
  head: defineTable({version:v.string()}),
  parts: defineTable({data:v.string()}),
  history: defineTable({version:v.string(), data:v.string()}).index("by_version", ["version"])
});
