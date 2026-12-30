# Output files

[Home](../../README.md) > Output files

English | [日本語](../ja/outputs.md)

In normal operation, you check `list.xlsx` and the three files directly under the folder of each migration.

See the [sample migration results](../../examples/README.md). They were created with mock versions of the vCenter and Harvester APIs. The VM names and addresses are fictitious. Processing times and sizes are close to 0, unlike in a real migration.

The contents of the files are in the language that you chose in the initial setup. Names of files and folders are the same in both languages. Error messages from virt-v2v, govc, and kubectl stay in English.

## Contents

- [1. Folder structure](#1-folder-structure)
- [2. Files for administrators](#2-files-for-administrators)
- [3. Files for investigating problems](#3-files-for-investigating-problems)
- [4. Files and resources other than the records](#4-files-and-resources-other-than-the-records)
- [5. Handling the files](#5-handling-the-files)

## 1. Folder structure

Each migration creates one folder inside the folder of the VM. Check the three files directly under it in numerical order. Use the folder `details` to investigate problems.

```
D:\vm-migrate\results\
├─ list.xlsx                                  Status of every VM. Check this first
├─ Datacenter_Production_app-server01\        vCenter folder name and VM name
│  └─ M0002_<start time>\                     Migration number and start time
│     ├─ 1_report_app-server01_M0002.xlsx     Migration report
│     ├─ 2_vm-manifest_app-server01.yaml      Definition of the created VM
│     ├─ 3_run.log                            Run log. Check it after "Failed" or "Needs review"
│     └─ details\                             For investigating problems
└─ internal\                                  Internal data. Do not edit. Not in the samples
```

![Structure of the results folder](../images/en/output-folders.svg)

You can find the records of past migrations as follows.

| What you know | How to find it |
|---|---|
| VM name or folder name | Search for the folder name in the folder `results`. VMs with the same name in different vCenter folders are saved in different folders. |
| Migration number | A number given to each migration, starting with `M0001`. The screen, Excel files, and folder names use the same number. |
| Date, state, or destination | Use the filters in `list.xlsx`. The links in each row open the corresponding records. |

If a migration fails partway, the files `1_` and `2_` may not be created. In that case, check `3_run.log`. The samples include the [log of a migration that failed during conversion](../../examples/en/Datacenter_Production_db-server01/M0001_20260101-090000/3_run.log).

## 2. Files for administrators

| File | Contents | Sample |
|---|---|---|
| List of all migrations | Migration number, VM name, state, next step, source and destination, and links to the records. | [list.xlsx](../../examples/en/list.xlsx) |
| Migration report | Input values, values corrected by the tool, comparison with the source, and the component that performed each stage. It includes a form for the acceptance check. | [1_report](../../examples/en/Datacenter_Production_app-server01/M0002_20260101-090000/1_report_app-server01_M0002.xlsx) |
| VM manifest | Definition of the VM created in the destination. It includes the PVC templates. | [2_vm-manifest](../../examples/en/Datacenter_Production_app-server01/M0002_20260101-090000/2_vm-manifest_app-server01.yaml) |
| Run log | Everything shown and entered on the screen, with times. Cleanup operations are added to the same file. | [3_run.log](../../examples/en/Datacenter_Production_app-server01/M0002_20260101-090000/3_run.log) |

### Sheets in the migration report

| Sheet | Contents |
|---|---|
| Summary | The result, values you entered, and values corrected by the tool. For Windows VMs, it also shows the UTC offset set for the clock, and whether it came from the migration server or from the confirmation screen. |
| Parameter comparison | Comparison of the settings of the source and the destination. |
| All manifest items | Every applied item and where its value came from: manual input, fixed value, naming rule, carried over, added automatically, and so on. |
| Components | The component that performed each stage. |
| Processing time | Time taken by each stage. |
| vCenter operations | Every command run against vCenter, with times. |
| Acceptance check | Form in which an administrator enters the results of the check. |

The cluster assigns the UUID, serial number, machine type, and node conditions automatically. The source has no corresponding values, so they are not included in the number of matching items in the parameter comparison.

## 3. Files for investigating problems

The following files are in the folder `details`.

| File | Contents |
|---|---|
| [commands.log](../../examples/en/Datacenter_Production_app-server01/M0002_20260101-090000/details/commands.log) | Every govc, kubectl, and tar command, with its time and whether it succeeded. |
| [vcenter-operations.jsonl](../../examples/en/Datacenter_Production_app-server01/M0002_20260101-090000/details/vcenter-operations.jsonl) | Only the commands run against vCenter. |
| [export.log](../../examples/en/Datacenter_Production_app-server01/M0002_20260101-090000/details/export.log) | Progress of the OVF export. |
| [tar.log](../../examples/en/Datacenter_Production_app-server01/M0002_20260101-090000/details/tar.log) | Messages from creating the OVA. Empty if it succeeded. |
| [conversion.log](../../examples/en/Datacenter_Production_app-server01/M0002_20260101-090000/details/conversion.log) | All output of virt-v2v. |
| [result.json](../../examples/en/Datacenter_Production_app-server01/M0002_20260101-090000/details/result.json) | The data from which the report is created. |
| [state.json](../../examples/en/Datacenter_Production_app-server01/M0002_20260101-090000/details/state.json) | State of the stages and the UIDs of the created resources. The cleanup and the list use this file, so do not edit it. |
| [manifests\1_pvc.yaml](../../examples/en/Datacenter_Production_app-server01/M0002_20260101-090000/details/manifests/1_pvc.yaml) | Definition of the PVCs applied to the cluster. |
| [manifests\2_conversion-pod.yaml](../../examples/en/Datacenter_Production_app-server01/M0002_20260101-090000/details/manifests/2_conversion-pod.yaml) | Definition of the temporary pod that runs virt-v2v, as applied to the cluster. The pod is deleted automatically after the conversion. |
| [manifests\input_VirtualMachineImport.yaml](../../examples/en/Datacenter_Production_app-server01/M0002_20260101-090000/details/manifests/input_VirtualMachineImport.yaml) | Input passed to the vm-import-controller code. It is not applied to the cluster. |
| [manifests\definition_vm-import-controller.yaml](../../examples/en/Datacenter_Production_app-server01/M0002_20260101-090000/details/manifests/definition_vm-import-controller.yaml) | VM definition generated by the vm-import-controller code. It is not applied to the cluster. |
| [manifests\definition_virt-v2v.yaml](../../examples/en/Datacenter_Production_app-server01/M0002_20260101-090000/details/manifests/definition_virt-v2v.yaml) | VM definition generated by virt-v2v. It is not applied to the cluster. |

## 4. Files and resources other than the records

The sizes are examples from the migration of Linux with 3.1 GiB of used space.

| Location | Type | Size | Cleanup after a completed migration |
|---|---|---|---|
| `D:\migration\work\<VM name>\` | Exported VMDK, OVF, and MF files | 1.4 GiB | Deleted. |
| `D:\migration\<VM name>.ova` | OVA used as input for the conversion | 1.4 GiB | Deleted. |
| Destination cluster | PVCs and the VM | PVCs have the same size as the source disks | Not deleted. |

- The VMDK and OVA files contain all data on the disks of the VM. After you have checked that the VM works, delete them with the cleanup after a completed migration.
- The folder with the results remains after the cleanup.

## 5. Handling the files

- Passwords are not recorded.
- IP addresses, VM names, and MAC addresses are recorded. Before you give the files to anyone else, check their contents and mask this information.

---

Previous: [User guide](guide.md) | Next: [Design](design.md) | [All documents](../../README.md#documentation) | [Back to top of page](#output-files)
