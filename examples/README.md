# Sample migration results

[Home](../README.md) > [Output files](../docs/en/outputs.md) > Sample migration results

English | [日本語](README.ja.md)

These are samples of the files that the migration tool creates. The VM names and addresses are fictitious. For a description of each file, see [Output files](../docs/en/outputs.md).

## List of all migrations

| File | Contents |
|---|---|
| [list.xlsx](en/list.xlsx) | State of all migrations, with links to their records |

## Completed migration

| File | Contents |
|---|---|
| [1_report_app-server01_M0002.xlsx](en/Datacenter_Production_app-server01/M0002_20260101-090000/1_report_app-server01_M0002.xlsx) | Migration report |
| [2_vm-manifest_app-server01.yaml](en/Datacenter_Production_app-server01/M0002_20260101-090000/2_vm-manifest_app-server01.yaml) | Definition of the created VM |
| [3_run.log](en/Datacenter_Production_app-server01/M0002_20260101-090000/3_run.log) | Run log |
| [details](en/Datacenter_Production_app-server01/M0002_20260101-090000/details) | Files for troubleshooting |

## Failed migration

This migration failed in the virt-v2v conversion stage. The report and the VM manifest are not created.

| File | Contents |
|---|---|
| [3_run.log](en/Datacenter_Production_db-server01/M0001_20260101-090000/3_run.log) | Run log. It includes the reason for the failure and the next steps. |
| [details/conversion.log](en/Datacenter_Production_db-server01/M0001_20260101-090000/details/conversion.log) | Output of virt-v2v |
| [details](en/Datacenter_Production_db-server01/M0001_20260101-090000/details) | Files for troubleshooting |

---

[Output files](../docs/en/outputs.md) | [All documents](../README.md#documentation) | [Back to top of page](#sample-migration-results)
