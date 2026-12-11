# Azure

## Preflight

```bash
az version
az account show            # active subscription and tenant
az extension show --name resource-graph >/dev/null || echo "resource-graph extension missing"
```

The azurerm provider uses the Azure CLI login by default. It needs the subscription in `provider "azurerm" { features {} subscription_id = var.subscription_id }`; provider v4+ requires `subscription_id`. If the resource-graph extension is missing, ask before installing it (`az extension add --name resource-graph`), or use `--source resource-list`.

## Discovery

| Source | Helper flag | Notes |
|--------|-------------|-------|
| Resource Graph (default) | `--source graph` | fast; includes resource groups; the helper follows `skip_token` paging (1000 rows per call) |
| `az resource list` | `--source resource-list` | no extension needed; no resource groups and no VM OS type |

Child resources are not top-level ARM resources, so neither source lists them: subnets, NSG rules, role assignments, private endpoint connections. List them with service CLIs (`az network vnet subnet list -g rg --vnet-name v -o json`) and add them as generic records. Their import ID is their full ARM ID.

## Import ID quirks

- Import IDs are full ARM IDs and **case-sensitive** in segment names (`resourceGroups`, `virtualNetworks`). Discovery fixes `resourcegroups`; for other casing errors, copy the casing from the provider's import docs.
- VMs map to `azurerm_linux_virtual_machine` / `azurerm_windows_virtual_machine` by OS type. Generated config needs `admin_password` (Windows) or `admin_ssh_key` (Linux). Supply them via variables and `ignore_changes` for the secret, with the user's OK.
- Web/function apps map by `kind` (`app`, `app,linux`, `functionapp`, `functionapp,linux`). Other kinds (containers, logic apps) stay unmapped; decide with the user.
- Inline `subnet {}` blocks in `azurerm_virtual_network` and separate `azurerm_subnet` resources conflict. Pick one: separate resources are the norm.
