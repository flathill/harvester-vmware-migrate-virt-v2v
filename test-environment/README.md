# Preparing a test environment

[Home](../README.md) > Preparing a test environment

English | [日本語](README.ja.md)

This document describes how to prepare an environment for trying the migration tool from scratch. Scripts create the two sample source VMs and the migration server automatically.

> [!IMPORTANT]
> Use this environment only for testing. Do not run these steps on a production vCenter or Harvester.

## Contents

- [1. Architecture](#1-architecture)
- [2. Steps](#2-steps)
- [3. Troubleshooting](#3-troubleshooting)
- [4. Removing the environment](#4-removing-the-environment)
- [5. Files](#5-files)

## 1. Architecture

![Test environment](../docs/images/en/test-environment.svg)

| Component | Purpose | How to prepare it |
|---|---|---|
| vCenter, ESXi | Source | You provide them. The tested version is 8.0.3. |
| `sample-linux` | Source VM. Ubuntu 24.04 with two disks | Created by a script. |
| `sample-windows` | Source VM. Windows Server 2022 with one disk | Created by a script. |
| `migration01` | Migration server. Windows Server 2022 | Created by a script. |
| Harvester v1.8.2 or v1.9.1 | Destination | You build it in step 2. |
| Workstation | Runs the scripts | You provide it. Linux or WSL with Python 3.12 or later is required. |

The following resources are needed as a guide.

| Component | CPU | Memory | Disk |
|---|---|---|---|
| `sample-linux` | 2 vCPUs | 1 GiB | 10 GiB and 5 GiB |
| `sample-windows` | 2 vCPUs | 4 GiB | 40 GiB |
| `migration01` | 4 vCPUs | 8 GiB | 60 GiB and 100 GiB |
| Total free resources on ESXi | 8 vCPUs | 13 GiB | 60 GiB or more |
| Harvester | 8 cores | 32 GiB | SSD of 250 GiB or more |

The disks are thin provisioned, so ESXi needs less free space than the total size of the disks. The values for Harvester are the official minimum requirements for testing.

You need up to five IP addresses: three for the VMs, one for the Harvester node, and one for the VIP. The VMs can also use DHCP. For the required connections, see [Requirements in the user guide](../docs/en/guide.md#2-requirements).

### Order of preparation

![Order of preparation](../docs/images/en/test-environment-steps.svg)

## 2. Steps

### Step 1: vCenter and ESXi

If you already have a test environment, you can use it as it is. Prepare the following three items.

- A vCenter account that can create VMs
- A port group to which the VMs connect. You can use the default `VM Network`.
- Free space in a datastore

To build a new environment, follow the product documentation of Broadcom. You provide the licenses.

### Step 2: Harvester

1. Get the ISO image. For v1.8.2, see the [GitHub release page](https://github.com/harvester/harvester/releases/tag/v1.8.2). For v1.9.1, see the [SUSE download page](https://scc.suse.com/rancher-docs/rancherprime/latest/en/suse-virtualization/suse-virtualization-downloads.html).
2. Start the server from the ISO image, and install Harvester with the following values. You can use the defaults for other items.

   | Item | What to enter |
   |---|---|
   | Installation mode | Select `Create a new Harvester cluster`. |
   | Node password | Set any value. |
   | Disk | Select the installation target. If there is only one disk, it is also used for data. |
   | Host name | Set any value. |
   | Management network | Select a NIC, choose Static, and enter an IP address and a gateway. |
   | DNS servers | Needed to download container images. |
   | VIP | Choose Static, and enter an IP address different from that of the node. |
   | Cluster token | Set any value. |
   | NTP servers | Specify servers that the node can reach. |

3. After the restart, open `https://<VIP>` in a browser and set the password for `admin`.
4. Download the kubeconfig from the Support page of the UI.
5. On the workstation, run the following command to create the namespace `migration-test` and the VM network `lan`. kubectl is required. `lan` uses the management cluster network `mgmt` without a VLAN tag.

   ```bash
   kubectl --kubeconfig <path to kubeconfig> apply -f harvester.yaml
   ```

> [!NOTE]
> - Harvester is required to be installed on a physical server. The developers do not support running it in a virtual machine, and its performance and stability are not guaranteed there.
> - Start the server in UEFI mode. New installations in BIOS mode are not possible from v1.8.0.
> - With a single node, volumes of `harvester-longhorn` are shown as `Degraded` because there are not enough replicas. You can still run migrations. Live migration is not available.
> - For details, see the official [requirements](https://docs.harvesterhci.io/v1.9/install/requirements), [installation instructions](https://docs.harvesterhci.io/v1.9/install/index), and [single-node limitations](https://docs.harvesterhci.io/v1.9/advanced/singlenodeclusters).

### Step 3: Files and settings

Do this step on the workstation.

1. Install the required software.

   ```bash
   cd test-environment
   python3 -m venv ~/testenv-venv && . ~/testenv-venv/bin/activate
   pip install -r requirements.txt
   ```

   Download [govc](https://github.com/vmware/govmomi/releases) and place it in a folder on your PATH. Run `govc version` and check that it shows a version.

2. Download the OS files.

   | File | Size | Source | Where to place it |
   |---|---|---|---|
   | `ubuntu-24.04-server-cloudimg-amd64.ova` | About 550 MB | [Ubuntu Cloud Images](https://cloud-images.ubuntu.com/releases/24.04/release/) | The folder `test-environment` |
   | ISO image of the English evaluation edition of Windows Server 2022 | About 5 GB | [Microsoft Evaluation Center](https://www.microsoft.com/en-us/evalcenter/download-windows-server-2022). Registration is required. | The folder `iso` in the datastore. Upload it in the vCenter UI. |

3. Create a configuration file, and change the datastore, resource pool, IP addresses, and other values to match your environment.

   ```bash
   cp config.example.yaml config.yaml
   ```

   Set `timeZone` of `sample-windows` and `migration01` to the same Windows time zone. The migration tool sets the clock of the migrated Windows VM from the UTC offset of the migration server.

   You can find the path of the resource pool with `govc find / -type p`. Before you run it, set the vCenter connection in the environment variables `GOVC_URL`, `GOVC_USERNAME`, and `GOVC_PASSWORD`.

> [!NOTE]
> The evaluation edition of Windows Server expires after 180 days. If it is not activated over the Internet within 10 days after installation, it shuts down automatically. This repository does not contain ISO images or product keys.

### Step 4: Create the VMs

Run the following commands one at a time. You can run them at the same time in separate terminals. Enter the address of vCenter, the account, and the password to set in Windows when asked.

```bash
python3 create_vm.py config.yaml sample-linux
python3 create_vm.py config.yaml sample-windows
python3 create_vm.py config.yaml migration01
```

When `Completed: <VM name> is running` appears, the VM has been created. In the test environment, this took about 5 minutes for Linux and about 11 minutes for Windows.

The script does the following.

| Process | `sample-linux` | `sample-windows`, `migration01` |
|---|---|---|
| OS | Deployed from the OVA. | Installed unattended from the ISO image. |
| VMware Tools | Included in the OVA. | Installed automatically. |
| Network | Set to the values in the configuration file. | Set to the values in the configuration file. |
| Data for checking | Creates a 64 MiB file on the root disk and a 256 MiB file on the second disk. | Creates a 64 MiB file on drive C. |
| Guest OS settings | Installs the guest agent if the Internet can be reached. | Disables fast startup. On `migration01`, also creates drive D and enables remote desktop. |

- If a VM with the same name exists, the script stops without changing anything.
- The answer file for Windows, which contains the password, is placed in the datastore temporarily and deleted after the installation.

### Step 5: Install the migration tool

1. Create `vm-migrate.zip` by following the [README](../README.md#usage).
2. Sign in to `migration01` as `Administrator` with remote desktop.
3. Follow [Initial setup in the user guide](../docs/en/guide.md#3-initial-setup): place the zip file and the kubeconfig, and run `setup.cmd`. Enter the following values.

   | Item | Value |
   |---|---|
   | Language | `1` (English) |
   | Destination namespace | `migration-test` |
   | StorageClass | `harvester-longhorn` |

4. If `sample-windows` has a static IP address, specify it in `windowsStaticIPs` in `bin\settings.yaml`. Otherwise, the address is lost in the migration. You can find the MAC address in the VM settings in vCenter.

   ```yaml
   windowsStaticIPs:
     "00:50:56:00:00:01": {ip: 192.0.2.32, prefix: 24, gateway: 192.0.2.1, dns: [192.0.2.53]}
   ```

### Step 6: Migrate and check

Follow [Migration in the user guide](../docs/en/guide.md#4-migration) to migrate `sample-linux` and `sample-windows`, one at a time. Select `migration-test/lan` as the destination network.

After the migration, open the console of the destination VM in the Harvester UI and check that the data matches.

| VM | How to check | Expected result |
|---|---|---|
| `sample-linux` | Look at the screen before signing in. It shows whether the additional disk is mounted and the result of the SHA-256 check of the data. | `testenv data check: OK (2 files on 2 disks)` |
| `sample-windows` | Sign in and run `C:\testenv\verify.cmd`. It also shows the IP address, the time, and the state of the devices. | `data check: OK` |

On `sample-windows`, which uses UEFI, "Video Controller" is shown as a device with an error. You can use the VM normally. For details, see [section 6 of Supported scope and limitations](../docs/en/limitations.md#6-items-that-are-not-carried-over-and-items-that-change).

> [!WARNING]
> Do not run the source and destination of the same VM at the same time. Their IP addresses and MAC addresses would conflict.

## 3. Troubleshooting

| Message or symptom | Solution |
|---|---|
| `A VM with the same name already exists` | A VM that you created before still exists. If you do not need it, delete it in vCenter and run the script again. |
| `Not completed within … minutes: Installation of Windows` | Check the screen in the vCenter console. Also check that the ISO image is the English evaluation edition of Windows Server 2022. |
| `Not completed within … minutes: Initial setup of the OS` | Check in the console whether the VM has started. Also check the IP address and gateway settings. |
| `The initial setup of the OS failed` | Check the reason shown after the message. If it concerns the additional disk, check `dataDiskGiB` in the configuration file and the free space in the datastore. |
| `… could not be deleted` | This appears when the VM is still using the ISO image, for example after you interrupted the script. The ISO image contains the password. Stop or delete the VM, and then delete the ISO image from the datastore in vCenter. |
| Errors about `resourcePool` or `datastore` | Compare the paths in `config.yaml` with the output of `govc find`. |

A VM that failed partway is not deleted automatically. After you find the cause, delete the VM in vCenter and run the script again.

## 4. Removing the environment

1. Run the cleanup after a completed migration in the migration tool to delete the temporary files.
2. In the Harvester UI, delete the destination VMs together with their disks.
3. In vCenter, stop and delete `sample-linux`, `sample-windows`, and `migration01`.
4. Check that the namespace `migration-test` contains nothing that you need, and then run the following command to delete the namespace and the VM network. All resources in the namespace are deleted.

   ```bash
   kubectl --kubeconfig <path to kubeconfig> delete -f harvester.yaml
   ```

## 5. Files

| File | Contents |
|---|---|
| [`create_vm.py`](create_vm.py) | Creates the VMs |
| [`config.example.yaml`](config.example.yaml) | Template for the configuration file |
| [`linux-setup.sh`](linux-setup.sh) | Initial setup of Ubuntu. Runs in the VM at the first boot |
| [`autounattend.xml`](autounattend.xml), [`windows-setup.ps1`](windows-setup.ps1) | Unattended installation and initial setup of Windows. Run in the VM |
| [`harvester.yaml`](harvester.yaml) | Destination namespace and VM network |

---

Previous: [Supported scope and limitations](../docs/en/limitations.md) | Next: [User guide](../docs/en/guide.md) | [All documents](../README.md#documentation) | [Back to top of page](#preparing-a-test-environment)
