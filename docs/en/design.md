# Design

[Home](../../README.md) > Design

English | [日本語](../ja/design.md)

This document describes the internal design of the migration tool. It is for developers who change the tool and administrators who want to know how it works in detail. For how to use the tool, see the [user guide](guide.md).

## Contents

- [1. Roles and modules](#1-roles-and-modules)
- [2. Screens](#2-screens)
- [3. Restriction of vCenter operations](#3-restriction-of-vcenter-operations)
- [4. Generating the VM definition](#4-generating-the-vm-definition)
- [5. Conversion pod](#5-conversion-pod)
- [6. State management and records](#6-state-management-and-records)
- [7. Locking](#7-locking)
- [8. Cleanup](#8-cleanup)

## 1. Roles and modules

![System architecture and data flow](../images/en/overview.svg)

![The nine migration stages](../images/en/stages.svg)

The migration tool calls the functions of each product in order and checks the results. virt-v2v converts and writes the disks, and Harvester creates the PVCs and VMs.

The following table lists the modules in `src/vm_migrate/`.

| Module | Role |
|---|---|
| `main.py` | Entry point, argument parsing |
| `screens.py`, `console.py` | Screens and input, colored output, logs |
| `flows.py`, `stages.py` | Flow of the migration and the two cleanups, the nine stages |
| `envcheck.py`, `checks.py` | Checks of the environment, decision whether a migration can start |
| `source.py` | Reading the settings of the source |
| `manifest.py` | Generating and comparing the manifests of PVCs, pods, and VMs |
| `resources.py` | Cleanup. All deletion is in this module |
| `job.py` | Records of each migration, locks, determining the state |
| `runner.py` | Running govc, kubectl, and tar, and restricting the permitted operations |
| `report.py`, `excel.py` | Showing the results and writing the Excel files |
| `config.py` | Configuration |
| `versions.py` | Supported versions and pinned components |
| `common.py` | Common functions |
| `messages.py`, `ja.json` | Language of the messages, and the Japanese translations |
| `stop_option.py` | Checking the permission to stop the source VM |

## 2. Screens

![Screen flow](../images/en/screens.svg)

The screens form a hierarchy with the main menu at the top. The first line shows the current position.

| Screen | How to go back |
|---|---|
| Input and selection | Enter 0 to return to the previous screen. |
| Confirmation | Enter a number to re-enter only that item. Enter 0 to return to the main menu. |
| Running | You cannot go back. Press Ctrl+C to cancel. |
| Result, or reason why the operation cannot start | Press Enter to return to the main menu. |

- Nothing is created or deleted until you enter `yes` on the confirmation screen.
- You select VMs by name so that a mistyped number cannot select the wrong VM. You select other items by number.
- If the password is rejected, the tool does not retry automatically. This prevents the vCenter account from being locked.
- If you change the address of vCenter or the user name, the tool asks for the password again. This prevents credentials from being sent to a different server.

### Checks of the environment

Each time it shows the main menu, the tool checks the following items. You can start a migration only if all of them are OK.

| Item | What is checked | What the screen tells you to do if there is a problem |
|---|---|---|
| vCenter | Connection, authentication, version, and the connection state and maintenance mode of the ESXi hosts | Check port 443, the address and password, and the state of the ESXi hosts |
| Destination cluster | Connection, Harvester version, number of Ready nodes, and state of KubeVirt | Check port 6443, the kubeconfig, and the state of the nodes |
| Supported version | Whether the Harvester version is supported, and the hash of `harvester-vmspec` | Use a cluster with a supported version, or extract the package again |
| Destination settings | Whether the namespace, a usable StorageClass, and a network exist | Correct the settings, or create the resources in the cluster |
| Migration server | Writing to the folders, free space, and response of the NFS server | Run the initial setup, or start the NFS server |

### Input items

| Item | How to enter it | Default for the next migration |
|---|---|---|
| Address of vCenter, user name | Enter text. | The values of the last successful connection. |
| Password for vCenter | Enter text. It is not shown on the screen. | Not saved. |
| Source VM | Enter the folder name and the VM name. Only names that exactly match the list are accepted. | None, so that the previous VM is not selected by mistake. |
| StorageClass | Select it by number. It applies to all disks. | The last choice. |
| Network | Select one by number for each port group. | The last choice, if both the name of the port group and the VLAN ID match. |
| NIC name | Use up to 63 lowercase letters, digits, and hyphens. The default has the form `nic-0`. | The last name, for each position in the order of NICs. |
| UTC offset, for Windows VMs only | Shown on the confirmation screen. To change it, enter it in the form `+09:00`. | None. The current UTC offset of the migration server is used every time. |
| `yes` on the confirmation screen, VM to clean up | Enter it every time. | None. |

The NIC name identifies the NIC in the VM definition. It does not affect the MAC address, the connected network, or the name of the NIC in the guest OS.

### List of VMs

| Item | Details |
|---|---|
| VMs shown | All VMs that the connected account can see. Templates are not shown. |
| Information shown | Folder, VM name, power state, and state of the migration with this tool. |
| When it is read | From vCenter, each time you select the list or start a migration. |

### Language

- `language` in the configuration file selects the language of the screens, the Excel files, the logs, and the explanations of errors. The values are `en` and `ja`. The default is `en`.
- The messages in the code are in English. The Japanese translations are all in `ja.json`. A message without a translation is shown in English, and processing continues.
- Records are stored in a form that does not depend on the language, so records made before a change of language can still be used.
- Names of files, folders, and items in the records are in English in both languages.
- Error messages from virt-v2v, govc, and kubectl are shown and recorded unchanged.

### Colors

| Color | Used for |
|---|---|
| Yellow | Requests for input |
| Orange | Next steps, notes, needs review |
| Red | Failures, problems |
| Green | Completed, OK |
| Light blue | Headings, current stage, running |
| Gray | Progress |

No colors are used if the output is not a terminal or if the environment variable `NO_COLOR` is set.

## 3. Restriction of vCenter operations

`runner.py` permits only the following five operations on vCenter. Any other operation causes an error before it runs.

| Operation | Purpose |
|---|---|
| `vm.info`, `object.collect`, `find`, `datastore.ls` | Reading settings, power state, lists, and used space |
| `export.ovf` | Exporting the disks of a stopped VM |

The tool waits for an administrator to stop the source VM. There is one exception: if the user places `stop_source.py` in the folder `allow-stop`, the tool requests a shutdown of the guest OS once. It never forces the power off. The file is not in that folder by default.

Every operation is recorded with its start and end time and written to the sheet "vCenter operations" of the Excel file.

## 4. Generating the VM definition

![Sources of the VM definition](../images/en/definition.svg)

1. The tool calls the public function `GenerateVirtualMachine` of vm-import-controller to generate the base definition. The program `src/vmspec/main.go` calls the function without modification. It runs in a temporary, unprivileged pod on Harvester.
2. The tool takes the CPU, memory, and disk bus from the definition that virt-v2v writes during the conversion. It places all vCPUs in one socket.
3. The tool sets the NIC names, the connected networks, and the created PVCs.
4. For Windows VMs, the tool sets the UTC offset in `spec.template.spec.domain.clock.utc.offsetSeconds`.
5. The tool compares the definition with the settings of the source. If they differ, it exits without creating the VM.

For the items that are replaced, see [section 4 of Supported scope and limitations](limitations.md#4-items-replaced-by-the-tool). For the items added to the VM, see [Design decisions](decisions.md).

### Clock of Windows VMs

Windows reads the hardware clock as local time. VMs in Harvester start with a hardware clock in UTC unless the VM definition contains an offset. vm-import-controller does not set this offset, so the tool adds it.

| Item | Behavior |
|---|---|
| Source of the value | The current UTC offset of Windows on the migration server, including daylight saving time. The tool reads it for every migration. |
| What is read | Only the UTC offset. The time itself is not read or passed to the VM. |
| Changing the value | Enter 5 on the confirmation screen. The range is from `-12:00` to `+14:00`. The value applies only to that migration. |
| Running from the command line | The tool uses the UTC offset of the migration server. |
| Record | The value and where it came from are written to the run log and the Excel report. |
| Linux VMs | No offset is set. Linux normally uses a hardware clock in UTC. |

The tool cannot read the time zone of the source Windows VM from vCenter. For this reason, the migration server must be in the same time zone as the Windows VMs, or an administrator must change the value on the confirmation screen.

### Supported versions

The tool migrates only to the Harvester versions defined in `SAME` in `versions.py`. A version is supported if the Go code in the `pkg` directory of its vm-import-controller is identical to that of v1.9.1, the version built into the tool. All files of v1.8.2 are identical to v1.9.1.

To add a supported version, follow these steps.

1. Compare the `pkg` directory of vm-import-controller for the new version with v1.9.1.
2. If they are identical, add the version to `SAME`.
3. If they differ, change `VER` in `src/vmspec/build.sh`, rebuild `harvester-vmspec`, and update `PART`, `SAME`, and `SHA256` in `versions.py`. Set `SHA256` to the hash shown by `build.sh`. Until you update `SHA256`, `build.sh` shows `NG` and exits.
4. Test a migration on a real system, and add the version to `TESTED`.

Components are pinned as follows.

| Component | How it is pinned |
|---|---|
| `harvester-vmspec` | By SHA-256. If it does not match, the migration does not start. |
| virt-v2v container image | By a digest in the form `@sha256:`. A tag alone is not accepted. |
| govc, kubectl, Python | By the versions and SHA-256 values defined in `tools/package.py`. |

## 5. Conversion pod

- The tool creates one pod for each migration. It runs as a privileged container with the PVCs attached as block devices. virt-v2v writes directly to the devices while converting.
- The pod reads the OVA from the NFS share of the migration server. The share is read-only.
- Before writing, the pod compares the order of the disks in the OVF with the order of the PVCs. If they differ, it exits.
- The pod is deleted after the conversion.

## 6. State management and records

![Order of operations and the three migration results](../images/en/states.svg)

The following files are in the folder `results\` (Results).

| Location | Contents | How it is written |
|---|---|---|
| `<VM folder>\<number>_<time>\details\state.json` | Stages of one migration, UIDs of the created resources, and the result | Written to a temporary file, then replaced atomically. |
| `internal\last-id.json` (Migration number) | Next migration number | Read again under the shared lock, then replaced. |
| `internal\last-choices.json` (Last choices) | Previous input used as defaults | Read again under the shared lock, then replaced. |
| `internal\history.jsonl` (Operation history) | History of operations, one line for each | Appended under a lock. |
| `list.xlsx` (List of all migrations) | State of all migrations | Created again from the above records each time. |

States such as "running" and "failed" are not saved in a file. The tool determines them from `state.json` and the locks each time it shows them. This prevents a "running" state from remaining after an abnormal end.

The following table shows what the logs record.

| Item | How it is recorded |
|---|---|
| Screen output and input | Everything, with times and without color codes. |
| Executed commands | All of them. Identical checks repeated while waiting are combined into one line with a count. |
| Passwords | Masked. |

## 7. Locking

![What happens when several VMs are migrated at the same time](../images/en/concurrent.svg)

The tool uses file locks of the OS. The OS releases a lock when the process ends, even if the process is killed.

| Lock | Protects | If it cannot be acquired |
|---|---|---|
| Source | Migration and cleanup of the same VM. One lock for each VM ID. | Shows "running", the migration number, and the stage, and refuses to start. |
| Destination | Creation of a VM with the same name. One lock for each VM name. | Shows "running", the migration number, and the stage, and refuses to start. |
| Shared | Migration number, last choices, and the check and reservation of free space | Waits up to 60 seconds. |
| List | Excel file with the list of all migrations | Waits up to 60 seconds. |

- The tool uses the identifier in vCenter to decide whether two VMs are the same. It recognizes the same VM even if the destination name or the way the vCenter address is written is different.
- The free-space check subtracts the space that other running migrations are expected to use.
- The tool checks twice whether a VM is being migrated: when you select it, and just after you enter `yes`.
- The design assumes one migration server that runs the tool from one folder. The "running" state is not shared with other servers.

### Data protection

| Item | How it is protected |
|---|---|
| Source VM | The tool only reads and exports. |
| Exported data and OVA | Written to a separate folder and file for each VM. If a file with the same name exists, the tool refuses to start instead of overwriting it. |
| Destination PVCs and VM | Newly created. If a resource with the same name exists, the tool does not write to it. |
| Records of each migration | Written to a separate folder for each migration number. Numbers are never reused. |
| Shared records | Only the one process that holds the lock writes to them. |
| IP addresses of the destination VM | Just before starting the VM, the tool checks again that the source VM is stopped. |
| Initial setup | Refuses to start while a migration or cleanup is running. |

## 8. Cleanup

![What each of the two cleanups deletes](../images/en/cleanup.svg)

The cleanup deletes only resources whose kind, name, and UID all match the records of the migration.

![How the cleanup identifies what to delete](../images/en/uid.svg)

- If the response to a creation request was lost and the UID is unknown, the tool does not delete the resource and asks an administrator to check.
- After the destination VM has been created, the cleanup after a failed migration no longer applies.
- The tool does not delete a PVC that another VM or pod is using.

The tool has no function for resuming a migration. Its behavior would depend on the previous state, which would create more combinations that are difficult to test.

---

Previous: [Output files](outputs.md) | Next: [Design decisions](decisions.md) | [All documents](../../README.md#documentation) | [Back to top of page](#design)
