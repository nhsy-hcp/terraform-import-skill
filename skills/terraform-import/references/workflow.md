# Workflow details

## Normalized records

`discover` writes a JSON list. Each record:

| field | meaning |
|-------|---------|
| `cloud` | `aws`, `gcp`, `azure` or `generic` |
| `native_type` | AWS `service:type` from the ARN, GCP asset type, lowercase ARM type, or (generic) the Terraform type |
| `id` | cloud-native ID (ARN resource id, asset path, ARM ID) |
| `name` | Name tag / display name / leaf of the ID, used for the Terraform resource name |
| `region`, `tags` | location and tags/labels |
| `attributes` | extra template fields: `arn`, `account`, `leaf`, `project`, `subscription_id`, `resource_group`, `os_type`, `kind` |

`mapping` adds `tf_type` and `import_id` (or `unmapped_reason`). `gen_imports` adds `tf_name`.

## Mapping entries

```json
{
  "ec2:vpc": {"tf_type": "aws_vpc", "import_id": "{id}"},
  "microsoft.compute/virtualmachines": {
    "tf_type_by": {"attribute": "os_type", "values": {"Linux": "azurerm_linux_virtual_machine"}},
    "import_id": "{id}"
  }
}
```

`import_id` is a Python format string over `id`, `name`, `region` and the record's
string `attributes`. Add `"note"` to warn about caveats. Take the format from the
provider docs' **Import** section, never by guessing.

## Existing configuration

- `gen_imports` reads every `*.tf` in `--dir` for `resource` addresses and `import` blocks (including `module.…` targets, indexed targets and trailing comments). With `--state-json -` (state piped from `terraform -chdir=<dir> show -json`) it also skips resources whose `id`, `arn`, `name` or `self_link` is already in state, and the types whose import ID is none of these (route table and DHCP options associations, default route table, IAM role policy attachments).
- It stops when `--dir` declares root-module resources that are neither in state nor import targets, or has `module` blocks and no state at all, because a second copy would be imported next to them.
- Re-running with `--force` reuses the names in the existing imports file for the same type and ID. It only rewrites a file with its own header, and lists blocks that are gone as `dropped`.
- Config without state: see [existing-config.md](existing-config.md).
- If the user already has hand-written config for a resource, prefer an import block targeting that address (no `-generate-config-out` for it) over generating a duplicate.
- Modules: `-generate-config-out` only generates root-module resources. To import into a module, write `to = module.x.aws_vpc.this` by hand and write the config in the module.

## Large inventories

- Import in batches of about 50 resources, one service or layer at a time (network → IAM → data → compute). This keeps plans readable and failures isolated.
- Terraform >= 1.7: for many same-type resources, consider `import { for_each = ... }` with a `resource` using `for_each` instead of N near-identical blocks.

## Failure triage (plan with -generate-config-out)

| Error | Fix |
|-------|-----|
| `Cannot import non-existent remote object` | wrong ID format or resource deleted; check provider import docs, fix the import block, regenerate |
| `Configuration for import target does not exist` | `generated.tf` was not written: it already existed, or the target is in a module |
| `Value for unconfigurable attribute`, `Invalid or unknown key`, `Argument is computed` on generated.tf | normal; keep generated.tf, `validate -json` + `cleanup --diagnostics` removes them |
| `Conflicting configuration arguments` in generated.tf | `cleanup --diagnostics` drops the empty side; otherwise keep the one matching how the user manages it |
| `Missing required argument` for sensitive values | add a variable, see cleanup rules |
| Provider auth errors | re-check preflight; the provider may use different credentials than the CLI |
