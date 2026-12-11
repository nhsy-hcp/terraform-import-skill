# Google Cloud

## Preflight

```bash
gcloud --version
gcloud auth list                                  # active account
gcloud config get-value project
gcloud auth application-default print-access-token >/dev/null   # creds the provider uses
```

The Terraform provider uses Application Default Credentials. If that check fails, ask the user to run `gcloud auth application-default login` themselves.

## Discovery

`gcloud asset search-all-resources --scope=projects/<id>` (helper: `--scope`, `--asset-type`, `--query`).

- Needs the Cloud Asset API (`cloudasset.googleapis.com`) enabled and `cloudasset.assets.searchAllResources` permission. If it is off, ask the user before enabling it, since that is a change; otherwise fall back to per-service lists (`gcloud compute instances list --format=json`, …) as generic records.
- Scope can be `folders/N` or `organizations/N` for broad inventories; filter with `--asset-type` to keep it manageable.
- The search results do not include IAM bindings. Use `gcloud projects get-iam-policy` and decide with the user between `_iam_member` (additive) and `_iam_binding`/`_iam_policy` (authoritative). Authoritative resources can remove access not listed in the config.

## Import ID quirks

- Most resources accept the asset path (`projects/p/zones/z/instances/vm`), which the mapping uses.
- `google_storage_bucket`: the bucket name.
- `google_cloudfunctions_function`: `{{project}}/{{region}}/{{name}}` (the asset path is not an accepted import ID).
- `google_service_account`: `projects/<p>/serviceAccounts/<email>`. Asset names may use the numeric unique ID, so the helper takes the email from `additionalAttributes`; without it the account stays unmapped.
- `google_dns_managed_zone`: asset names use the numeric zone ID; the mapping uses the display name. Check that it is the zone name (`gcloud dns managed-zones list`).
- `google_container_cluster`: zonal asset names (`zones/`) are rewritten to `locations/`, the only form the provider accepts.
- `google_project`: the project ID, not the number shown in asset names. Usually leave projects unmanaged unless the user asks.
- Generated config often contains both `self_link` URLs and IDs; the cleanup turns both into references.
- GKE: `google_container_cluster` generated config includes `node_config` for the default pool. Import node pools separately (`google_container_node_pool`, `projects/p/locations/l/clusters/c/nodePools/n`) and set `remove_default_node_pool` with care.
