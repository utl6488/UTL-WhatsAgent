#!/usr/bin/env node
// scripts/gen-api.mjs
import { execSync } from "child_process";
import { writeFileSync } from "fs";

const specUrl =
  process.argv[2] ||
  process.env.OPENAPI_SPEC_URL ||
  "http://localhost:4000/api/v1/openapi.json";
const outputPath = "./lib/api/generated.ts";

try {
  execSync(`npx openapi-typescript "${specUrl}" -o "${outputPath}"`, {
    stdio: "inherit",
  });
  console.log(`✅ Generated types at ${outputPath}`);
} catch {
  console.warn(
    "⚠️  Could not fetch OpenAPI spec. Creating placeholder file."
  );
  // Create a placeholder so builds don't break
  const placeholder = `// Auto-generated from OpenAPI spec. Run \`pnpm gen:api\` to regenerate.
// Placeholder — backend spec not available yet.

export type paths = Record<string, never>;
export type components = Record<string, never>;
export type operations = Record<string, never>;
`;
  writeFileSync(outputPath, placeholder);
  console.log(`✅ Created placeholder at ${outputPath}`);
}
