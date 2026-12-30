# Overview and architecture

[Home](../../README.md) > Overview and architecture

English | [日本語](../ja/overview.md)

vm-migrate moves VMs from vCenter to SUSE Virtualization (Harvester), one VM at a time. You select a VM and a destination on the screen. The tool then exports the disks, converts them, creates and starts the VM, compares it with the source, and writes the results to Excel files.

**The source VM is not changed.** The tool only reads its settings and exports its disks while it is stopped.

## Contents

- [1. Terms](#1-terms)
- [2. System architecture](#2-system-architecture)
- [3. Migration stages](#3-migration-stages)
- [4. Why this method was chosen](#4-why-this-method-was-chosen)
- [5. How the VM definition is generated](#5-how-the-vm-definition-is-generated)
- [6. State of a migrated VM](#6-state-of-a-migrated-vm)
- [7. Results and next steps](#7-results-and-next-steps)
- [8. Cleanup](#8-cleanup)

## 1. Terms

| Term | Meaning |
|---|---|
| Harvester | The open source virtualization platform on which SUSE Virtualization is based. It is the destination of this tool. |
| PVC | PersistentVolumeClaim. A storage allocation in Kubernetes. In Harvester, it corresponds to the actual disk of a VM. |
| StorageClass | Defines the storage in which PVCs are created, and its settings. |
| OVA | An archive format that holds the VM configuration file (OVF) and the disks (VMDK) in a single file. |
| virt-v2v | Open source software that converts VMs from VMware and other platforms so that they run on KVM. |
| vm-import-controller | The add-on that provides the VM import feature of Harvester. |
| Pod | The unit in which Kubernetes runs containers. |
| Manifest | A YAML file that defines Kubernetes resources. |
| Annotation | Additional information attached to a Kubernetes resource as a key and a value. |

## 2. System architecture

![System architecture and data flow](../images/en/overview.svg)

*System architecture and data flow. The numbers show the order of processing.*

1. The migration tool reads the settings of the source VM from vCenter.
2. It exports the disks of the stopped VM to drive D of the migration server and creates an OVA.
3. It asks Harvester to create empty PVCs and a conversion pod.
4. virt-v2v, running in the conversion pod, reads the OVA over NFS.
5. virt-v2v converts the data and writes it directly to the PVCs. The tool then creates and starts the VM and compares it with the settings of the source.

You need one Windows Server. Drive C holds the system, and drive D holds the data.

## 3. Migration stages

![The nine migration stages](../images/en/stages.svg)

*The nine migration stages. Colors show which component does the work.*

The migration tool calls the functions of each product and checks the results. Harvester creates all destination PVCs and VMs.

| Stage | What happens | Done by |
|---|---|---|
| 1 Read settings | Reads the settings, checks whether the VM can be migrated, and generates the base of the VM definition. | vCenter, vm-import-controller code |
| 2 Shutdown | Waits until the source VM stops. An administrator stops it. | Administrator |
| 3 OVF export | Exports the disks to drive D. | vCenter, ESXi |
| 4 Create OVA | Combines the exported files into one archive. | tar |
| 5 Create PVCs | Creates empty PVCs of the same size as the source disks. | Harvester, storage |
| 6 virt-v2v conversion | Converts the disks, installs drivers, and writes to the PVCs. This step also [changes the guest OS](limitations.md#changes-that-virt-v2v-makes-in-the-guest-os). | virt-v2v |
| 7 Generate the manifest | Builds the VM definition and compares it with the source. If they differ, the tool stops without creating the VM. | Migration tool |
| 8 Start the VM | Creates the VM and checks that it starts. | Harvester |
| 9 Verify | Compares the settings of the created VM with the source. | Migration tool |

### Time required

The following values were measured in a test environment, migrating one VM at a time.

![Time required when one VM is migrated at a time](../images/en/time.svg)

| VM | Used space | Export | Conversion | Boot check | Other | Total |
|---|---|---|---|---|---|---|
| Linux A | 3.1 GiB | 1 min 17 s | 2 min 36 s | 44 s | 17 s | 4 min 54 s |
| Linux B | 2.6 GiB | 1 min 3 s | 2 min 25 s | 1 min 27 s | 16 s | 5 min 11 s |
| Linux C | About 12.8 GiB | 7 min 38 s | 7 min 41 s | About 1 min | 1 min 27 s | 17 min 46 s |
| Windows | 9.6 GiB | 4 min 52 s | 9 min 2 s | 4 min 50 s | 35 s | 19 min 19 s |

- As a guide, allow about 1 minute per GiB of used space, plus 2 to 4 minutes for Linux or about 10 minutes for Windows. The time depends on the used space, not on the size of the disks.
- The time varies with the performance of the storage, network, and ESXi host. Measure it in your own environment before you plan a migration.

## 4. Why this method was chosen

![Comparison of the disk migration methods](../images/en/disk.svg)

vm-import-controller creates a VM image from each source disk, and then creates the destination disk from that image. The disk still depends on the image after the migration, so the image must not be deleted.

This tool uses virt-v2v to write directly to the destination PVCs. It creates no image, so no dependency exists.

## 5. How the VM definition is generated

![Sources of the VM definition](../images/en/definition.svg)

- The base definition comes from a public function of vm-import-controller, called without modification. The tool does not use the vm-import-controller installed in the cluster. It runs a program that calls the same function in a temporary pod on Harvester.
- CPU and memory are replaced with the values from virt-v2v, because a defect in vm-import-controller makes them differ from the source. All CPUs are placed in one socket.
- The results Excel file records where the value of each parameter came from.

## 6. State of a migrated VM

A migrated VM is in the same state as a VM newly created in the Harvester UI. The tool adds no labels of its own. As with a VM created in the Harvester UI, the tool adds PVC templates in the `volumeClaimTemplates` annotation.

![PVC templates](../images/en/claim-templates.svg)

A VM without PVC templates starts and runs normally. However, storage migration, which moves the disks of a running VM to another StorageClass, does not work.

![Storage migration with and without PVC templates](../images/en/storage-migration.svg)

For the detailed reasons, see [Design decisions](decisions.md).

## 7. Results and next steps

![The three migration results](../images/en/states.svg)

Whatever the result, the data and settings of the source VM are not changed.

## 8. Cleanup

![What each of the two cleanups deletes](../images/en/cleanup.svg)

Both cleanups show a list of what will be deleted, and delete it only after you enter `yes`.

---

Next: [Supported scope and limitations](limitations.md) | [All documents](../../README.md#documentation) | [Back to top of page](#overview-and-architecture)
