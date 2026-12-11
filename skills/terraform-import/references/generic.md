# Generic providers

Use for any provider without a discovery helper (Cloudflare, GitHub, Datadog,
Kubernetes, …), or to add child resources the cloud helpers miss.

1. Find each resource type's import ID format in the provider docs' **Import** section (registry, or the HashiCorp Docs MCP for HashiCorp providers).
2. List the resources with the provider's own CLI or API (read-only), or ask the user for them.
3. Write a CSV (or JSON array) with `tf_type,import_id,name`:

   ```csv
   tf_type,import_id,name
   cloudflare_zone,023e105f4ecef8ad9ca31a8372d0c353,example-zone
   github_repository,my-repo,
   ```

4. `SKILL_DIR/scripts/tfimport.sh discover generic --input list.csv -o .tmp/inventory.json`, then continue at **Map and review**. Generic records map straight through.

Preflight: check the provider's credentials (environment variables or config) the same way the provider reads them, and never print secret values.
