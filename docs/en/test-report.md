# Test report

[Home](../../README.md) > Test report

English | [日本語](../ja/test-report.md)

All 101 automated tests pass. On real systems, migration to Harvester v1.8.2 and v1.9.1 and storage migration on v1.9.1 passed.

Storage other than Longhorn, VMs with more than about 13 GiB of used space, and four or more concurrent migrations were not tested. For details, see [Items not tested](#10-items-not-tested).

## Contents

- [1. Summary](#1-summary)
- [2. Results of migrations on real systems](#2-results-of-migrations-on-real-systems)
- [3. Concurrent operations on the same VM](#3-concurrent-operations-on-the-same-vm)
- [4. Concurrent migration of different VMs, and records](#4-concurrent-migration-of-different-vms-and-records)
- [5. Abnormal ends](#5-abnormal-ends)
- [6. Screens and input](#6-screens-and-input)
- [7. Records, supported versions, and VM definitions](#7-records-supported-versions-and-vm-definitions)
- [8. Identifying what to clean up](#8-identifying-what-to-clean-up)
- [9. Measured times](#9-measured-times)
- [10. Items not tested](#10-items-not-tested)

## 1. Summary

| Test | Environment | Number or target | Result |
|---|---|---|---|
| Automated tests of the migration tool | Linux | 101 tests in English, 100 in Japanese | Passed |
| Automated tests of the migration tool | Windows | 96 tests in English, 95 in Japanese. Five tests run only on Linux | Passed |
| Automated tests of the test environment scripts | Windows | 6 tests, in English and in Japanese | Passed |
| Migration on a real system | Harvester v1.8.2, one node | Linux, Windows | Passed |
| Migration on a real system | Harvester v1.9.1, three nodes | Linux, Windows | Passed |
| Storage migration on a real system | Harvester v1.9.1, three nodes | Linux | Passed |
| Concurrent migrations and abnormal ends on real systems | Harvester v1.8.2 and v1.9.1 | Three Linux and Windows VMs in total | Passed |

- The automated tests replace vCenter and the cluster with mocks. The tests of concurrency and forced termination start several real processes.
- One test checks that no Japanese remains in the English output. It runs only in English.
- The real systems consist of vCenter 8.0.3, ESXi 8.0.3, a migration server with Windows Server 2022, and Longhorn storage.
- Some tests on real systems were run during development. [Section 10](#10-items-not-tested) lists the main items that were not repeated with the released version.

In the following tables, "—" means that the test was not run in that way.

## 2. Results of migrations on real systems

| Item | Result |
|---|---|
| Comparison with the source | All items matched. |
| Guest OS | Static IP addresses, MAC addresses, and the SHA-256 of the data matched the source, and the guest agent was running. |
| Clock in Windows | No difference. |
| First-boot processing in Windows | Completed in about 9 minutes, with six restarts. |
| PVC templates | Added, and matched the definitions of the PVCs. |
| Dependency on an image | None. |
| Live migration on v1.9.1 | Worked with both Linux and Windows. With Windows, four of five attempts succeeded. |
| Storage migration on v1.9.1 | Completed in 2 minutes 18 seconds without stopping the VM. After a restart, the VM started from the new PVC. |
| Cleanup after a completed migration | Deleted only the temporary files. The VM kept running. |
| Passwords in the records | All records were searched, and none was found. |

### Migration of VMs created with the test environment procedure

VMs created by following [Preparing a test environment](../../test-environment/README.md) were migrated to Harvester v1.8.2 with one node. The migration server was created with the same procedure. Linux and Windows were migrated at the same time.

| Item | Linux | Windows |
|---|---|---|
| Guest OS | Ubuntu 24.04 | Windows Server 2022 |
| Disks | Two | One |
| Firmware | UEFI | UEFI |
| CPU | Two sockets, one core each | Two sockets, one core each |
| Result | Completed | Completed |
| Time | 4 min 52 s | 18 min 2 s |
| Comparison with the source | All 19 items matched | All 17 items matched |
| SHA-256 of the data | Matched on both disks | Matched |
| Static IP address | Matched | Specified in `windowsStaticIPs`, matched |
| Clock | — | No difference |
| Devices with errors | — | One display device |

The display device in Windows is the one that KubeVirt assigns to UEFI VMs. The screen is displayed normally. For details, see [section 6 of Supported scope and limitations](limitations.md#6-items-that-are-not-carried-over-and-items-that-change).

### Migration in English and Japanese

The steps from choosing the language in `setup.cmd` to "Clean up (completed)" were run in both English and Japanese.

| Item | English, Linux | English, Windows | Japanese, Linux |
|---|---|---|---|
| Destination | Harvester v1.9.1, three nodes | Harvester v1.9.1, three nodes | Harvester v1.8.2, one node |
| Firmware | UEFI | UEFI, Secure Boot enabled | UEFI |
| Result | Needs review | Completed | Needs review |
| Comparison with the source | All 16 items matched | All 17 items matched | All 16 items matched |
| Time | 19 min 22 s | 22 min 11 s | 18 min 1 s |
| Language of the output files | No Japanese text | No Japanese text | No descriptions in English, except the output of virt-v2v |

- The two Linux VMs were migrated to a network without access to the package repository. The guest agent cannot be installed there, so the tool waits for 15 minutes and then shows "Needs review".
- The Japanese run for Linux was stopped with Ctrl+C before the conversion started. "Clean up (failed)" returned the environment to the state before the migration, and the migration was run again from the beginning.
- "Clean up (completed)" was run for all three VMs. Only temporary files were deleted, and the VMs kept running.
- For Windows, the incorrect offset `-05:00` was entered on the confirmation screen to check the setting. The clock of Windows, which uses Japan time, was 14 hours behind as expected. After `offsetSeconds` was changed to `32400` as described in [the guide](guide.md#the-clock-in-windows-is-wrong) and the VM was stopped and started, the clock was correct.

## 3. Concurrent operations on the same VM

| No. | Test | Pass criteria | Automated | Real system |
|---|---|---|---|---|
| A1 | Select a VM that is being migrated in another terminal. | The tool shows "running", the migration number, and the stage, and refuses to start. No resource is created. The first migration continues to completion. | Passed | Passed |
| A2 | Select the same VM in two terminals and enter `yes` at the same time. | Only one starts. The other shows "running". | Passed | — |
| A3 | Repeat A1 with a different destination name. | Same as A1. | Passed | — |
| A4 | Repeat A1, entering vCenter as an IP address in one terminal and as an FQDN in the other. | Same as A1. | Passed | — |
| A5 | Migrate different VMs to the same destination name at the same time. | Only one starts. | Passed | — |
| A6 | Select a VM that is being migrated for cleanup. | The tool refuses and deletes nothing. | Passed | Passed |
| A7 | Run the cleanup of the same VM in two terminals at the same time. | Only one runs. The records are not damaged. | Passed | — |

## 4. Concurrent migration of different VMs, and records

| No. | Test | Pass criteria | Automated | Real system |
|---|---|---|---|---|
| B1 | Migrate different VMs in several terminals at the same time. | All complete, and the SHA-256 of the check files on the disks matches the source. | — | Passed |
| B2 | Check the records after B1. | The list contains all VMs. Migration numbers are unique. Each folder contains only the records of its own migration. | Passed | Passed |
| B3 | Issue migration numbers from many processes at the same time. | No duplicates and no gaps. | Passed | — |
| B4 | Write to the operation history from many processes at the same time. | All lines remain, and none is incomplete. | Passed | — |
| B5 | Write the last choices from many processes at the same time. | The file is not damaged. Changes to different items are both saved. | Passed | — |
| B6 | Create the Excel list again from several processes at the same time. | The file opens correctly and contains all migrations. | Passed | — |
| B7 | Complete a migration while the list is open in Excel. | The migration completes. The list is saved under another name, and its location is shown. | — | Passed |
| B8 | Start a second migration without enough free space for it. | The second one is refused. The first one continues. | Passed | — |
| B9 | Make one of several concurrent migrations fail. | The others continue to completion. | Passed | Passed |
| B10 | Run the initial setup during a migration. | It shows the reason and refuses to start. The migration continues. | — | Passed |

B1 used three VMs, and the data was compared on two of them.

## 5. Abnormal ends

| No. | Test | Pass criteria | Automated | Real system |
|---|---|---|---|---|
| C1 | Kill the process during a migration. | "Running" is cleared automatically, and the state becomes "failed". After the cleanup, the migration can be started again from the beginning. | Passed | Passed |
| C2 | Close the terminal during a migration. | Same as C1. | — | Passed |
| C3 | Repeatedly kill the process while it writes records. | The complete contents from before or after the update can be read. | Passed | — |
| C4 | Kill one of two concurrent migrations. | The other continues to completion, and the records are not damaged. | Passed | Passed |
| C5 | Run the cleanup after the conversion pod disappeared during the conversion. | Only resources created by that migration are deleted. Other VMs and data are not affected. | — | Passed |

## 6. Screens and input

| No. | Test | Pass criteria | Automated | Real system |
|---|---|---|---|---|
| D1 | Enter 1 to 4 on the confirmation screen and re-enter the item. | Only the selected item changes. After 1, the following items are also re-entered. | Passed | Passed |
| D2 | Enter 0 on every input, selection, and confirmation screen. | The tool returns to the screen defined in the design. Nothing is created or deleted. | Passed | — |
| D3 | On the confirmation screen, press only Enter or enter other text. | The migration does not start, and the tool asks again. | Passed | — |
| D4 | Cancel with 0, and then start the next migration. | The canceled input is not used as the default. | Passed | — |
| D5 | Migrate with the default NIC names and with changed names. | The entered names are set. The MAC addresses and networks do not change. | Passed | Passed |
| D6 | Enter a NIC name with invalid characters or a duplicate name. | The tool shows the reason and asks again. | Passed | — |
| D7 | Enter a wrong password. | The tool tries to log in only once, and then asks for the password again. | Passed | — |
| D8 | Change the address of vCenter. | The tool asks for the password again. | Passed | — |
| D9 | Show the list of VMs. | The VMs, folders, power states, and migration states are correct. Templates are not shown. | Passed | Passed |
| D10 | With VMs of the same name in two folders, enter the folder and VM names. | Only the VM in the selected folder becomes the source. | Passed | — |
| D11 | Enter a name that is not in the list, or part of a name. | The migration does not start, and the tool asks again. | Passed | — |
| D12 | Rename the VM after the list is shown. | No resource is created, and the tool tells you to read the list again. | Passed | — |
| D13 | Select the list and the migration without a connection to vCenter. | The tool shows the reason and how to re-enter the connection. | Passed | — |
| D14 | For a Windows VM, enter 5 on the confirmation screen, and enter correct and incorrect UTC offsets. | A correct value is set in the VM definition for that migration only. For an incorrect value, the tool shows the reason and asks again. | Passed | Passed |

The real system used for D9 has no templates, so the exclusion of templates was checked in the automated test.

## 7. Records, supported versions, and VM definitions

### Records and storage

| No. | Test | Pass criteria | Automated | Real system |
|---|---|---|---|---|
| E1 | Inspect the run log. | It contains no color codes, and all screen output and input are recorded. | Passed | Passed |
| E2 | Search all records for the password. | It is not found. | Passed | Passed |
| E3 | Compare the executed commands with the command log. | All are recorded. | Passed | — |
| E4 | Check the folders after migrations, failures, and cleanups. | The folder of the VM contains the records of every migration. | Passed | Passed |
| E5 | Open the links in the Excel list. | The correct records open, even with Japanese folder names. | — | Passed |
| E6 | Check the sheet "Components" in the migration report. | It shows the component, result, and time of every stage, and matches the command log. | Passed | Passed |
| E7 | Check the contents of the folder of one migration. | A completed migration has only the three files and the folder `details`. A failed migration has only `3_run.log` and the folder `details`. | Passed | Passed |
| E8 | Check the origins of values and the counts in the Excel file. | Fixed values, naming rules, and values from the source are distinguished. Items added automatically are not counted in the comparison. | Passed | Passed |
| E9 | Classify the automatically added items by the component that added them. | Every item can be classified. | Passed | Passed |
| E10 | Select a StorageClass in the first migration. | The value from the initial setup is marked "value from setup". | Passed | Passed |
| E11 | Run the migration and the cleanups in English. Search the screens, logs, Excel files, and file names for Japanese. | None is found, except in the names given to VMs and other resources by the user. | Passed | Passed |
| E12 | Compare the messages in the code with the Japanese translations. | No translation is missing or unused, and the embedded values match. | Passed | — |

### Supported versions and components

| No. | Test | Pass criteria | Automated | Real system |
|---|---|---|---|---|
| F1 | Run with supported and unsupported Harvester versions. | The migration does not start with unsupported versions. | Passed | — |
| F2 | Run with a modified component file. | The tool exits before the source VM is stopped. | Passed | — |
| F3 | Inspect how the virt-v2v container image is specified. | It is pinned by digest. | Passed | — |
| F4 | Migrate to a v1.9.1 cluster. | The migration completes, and the comparison matches. | — | Passed |
| F5 | Migrate to a v1.8.2 cluster. | The migration completes, and the comparison matches. | — | Passed |
| F6 | Make the container image download slow in the first migration. | The tool shows the reason only once and waits. | Passed | — |

### Networks and guest agent

| No. | Test | Pass criteria | Automated | Real system |
|---|---|---|---|---|
| G1 | Connect the VM to a cluster network other than `mgmt`, the management network. | The comparison uses the conditions for nodes that can use that network. | Passed | Passed |
| G2 | Connect a Linux VM to a network that cannot reach a package repository. | After waiting 15 minutes, the tool shows "needs review" and the reason. The VM is running. | — | Passed |
| G3 | Install the guest agent before migrating the VM of G2. | The result is "completed". | — | Passed |

### VM definitions and labels

| No. | Test | Pass criteria | Automated | Real system |
|---|---|---|---|---|
| H1 | Compare every item of the definition generated by vm-import-controller with the applied definition. | The only differences are those listed in [section 4 of Supported scope and limitations](limitations.md#4-items-replaced-by-the-tool). | Passed | Passed |
| H2 | Migrate with different combinations of sockets and cores. | All vCPUs are in one socket, and the total matches the source. | Passed | — |
| H3 | Migrate a VM with two sockets and one core each to v1.8.2. | A VM with one socket and two cores is created and starts. | — | Passed |
| H4 | Inspect the labels of the migrated VM, PVCs, and pods. | `run-id` and `imported` do not exist. | Passed | Passed |
| H5 | Inspect the PVC templates of the migrated VM. | For every disk, the name, size, StorageClass, access mode, and volume mode match the created disk. | Passed | Passed |
| H6 | Run a storage migration of a VM without PVC templates. | It ends with an error, and the VM is not affected. | — | Passed |
| H7 | Run a storage migration of a VM with PVC templates. | The VM switches to the new PVC without stopping, and the PVC templates are updated to describe the new PVC. | — | Passed |
| H8 | Migrate a Windows VM with the UTC offset of the migration server set to `-05:00`, `+05:30`, and `+00:00`. | The offset is set in the VM definition. It is not set for Linux VMs. | Passed | Passed with `-05:00` |

H2 used four combinations: one socket with one core, two sockets with one core, one socket with four cores, and four sockets with two cores. The number of cores is per socket.

## 8. Identifying what to clean up

| No. | Test | Pass criteria | Automated | Real system |
|---|---|---|---|---|
| J1 | Run the cleanup when a resource with the same name but a different UID exists. | It is not deleted. | Passed | — |
| J2 | Run the cleanup when the response was lost after a resource was created, so that its UID is unknown. | It is not deleted, and the tool asks an administrator to check. | Passed | — |

## 9. Measured times

The following values were measured when migrating one VM at a time.

![Time required when one VM is migrated at a time](../images/en/time.svg)

| VM | Disk size | Used space | Export | Create OVA | Conversion | Copying, within conversion | Boot check | Total |
|---|---|---|---|---|---|---|---|---|
| Linux A | 10 GiB | 3.1 GiB | 1 min 17 s | 7 s | 2 min 36 s | 1 min 17 s | 44 s | 4 min 54 s |
| Linux B | 10 GiB | 2.6 GiB | 1 min 3 s | 5 s | 2 min 25 s | 1 min 5 s | 1 min 27 s | 5 min 11 s |
| Linux C | 35 GiB, three disks in total | About 12.8 GiB | 7 min 38 s | 1 min 1 s | 7 min 41 s | About 4 min 46 s | About 1 min | 17 min 46 s |
| Windows | 40 GiB | 9.6 GiB | 4 min 52 s | 25 s | 9 min 2 s | 4 min 40 s | 4 min 50 s | 19 min 19 s |

- Exporting, creating the OVA, and copying took 50 to 63 seconds in total per GiB of used space. The time depends on the used space, not on the size of the disks.
- The remaining time, for preparation, preprocessing of the conversion, and starting the VM, was 2 to 4 minutes for Linux and about 10 minutes for Windows.
- The first migration needs several more minutes to download the container image.
- The total for Linux C includes the time taken to stop the source VM.

### Three VMs at the same time

The following values were measured when three migrations were started at the same time.

| VM | Disk size | Read settings | Export | Conversion | Boot check | Total |
|---|---|---|---|---|---|---|
| Linux, two NICs | 10 GiB | 4 min 5 s | 1 min 16 s | 3 min 32 s | 1 min 44 s | 10 min 45 s |
| Linux, one NIC | 10 GiB | 1 min 18 s | 1 min 15 s | 3 min 22 s | 1 min 33 s | 7 min 36 s |
| Windows | 40 GiB | 2 min 45 s | 5 min 7 s | 9 min 23 s | 5 min 2 s | 22 min 45 s |

The conversion time for Windows differed by 21 seconds from the migration of a single VM.

## 10. Items not tested

- On real systems with the released version: forced termination, closing the terminal, concurrent migration of the same VM, loss of the conversion pod, live migration, storage migration, and the message shown while waiting for the NFS server
- The clock of Windows in regions with daylight saving time
- CSI drivers other than Longhorn
- v1.8.2 with multiple nodes, and live migration and storage migration on v1.8.2
- Linux distributions other than Ubuntu
- Four or more concurrent migrations, and VMs with more than about 13 GiB of used space
- vCenter and ESXi versions other than 8.0.3

---

Previous: [Design decisions](decisions.md) | [All documents](../../README.md#documentation) | [Back to top of page](#test-report)
