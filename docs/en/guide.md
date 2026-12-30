# User guide

[Home](../../README.md) > User guide

English | [日本語](../ja/guide.md)

A migration consists of four operations: starting `vm-migrate.cmd`, selecting the VM and the destination, checking the result, and cleaning up.

The tool does not stop the source VM. When the screen asks for it, an administrator stops the VM in vCenter.

## Contents

- [1. Workflow](#1-workflow)
- [2. Requirements](#2-requirements)
- [3. Initial setup](#3-initial-setup)
- [4. Migration](#4-migration)
- [5. Checking the result](#5-checking-the-result)
- [6. Cleanup after a completed migration](#6-cleanup-after-a-completed-migration)
- [7. Migrating several VMs at the same time](#7-migrating-several-vms-at-the-same-time)
- [8. Troubleshooting](#8-troubleshooting)
- [9. Operational notes](#9-operational-notes)
- [10. Running from the command line](#10-running-from-the-command-line)

## 1. Workflow

| Order | Task | When |
|---|---|---|
| 1 | Install the tool on the migration server and run the initial setup. | Once |
| 2 | Start the migration tool and check the state of the environment. | Every migration |
| 3 | Enter 1 to migrate, select the VM and the destination, and start with `yes`. | Every migration |
| 4 | Check that the destination VM works. | Every migration |
| 5 | Enter 2 to delete the temporary files. | After you have checked the VM |

You can create a test environment by following [Preparing a test environment](../../test-environment/README.md).

In the test environment, the automatic processing took about 5 minutes for Linux with 3.1 GiB of used space, and about 19 minutes for Windows with 9.6 GiB.

## 2. Requirements

| Item | Requirement |
|---|---|
| Migration server | One Windows Server. Drive C holds the system, and drive D, formatted with NTFS, holds the data. You must sign in with administrator rights. |
| Time zone of the migration server | **Required when you migrate Windows VMs.** Set the same time zone as the Windows VMs. For each migration, the tool reads the current UTC offset of the migration server and sets it in the VM definition. If the offset is different from the one used by a Windows VM, the clock in that VM is wrong after the migration. For VMs in other time zones, change the offset on the [confirmation screen](#windows-vms-in-other-time-zones). |
| Free space on drive D | About twice the used space of the VM. For concurrent migrations, you need the total for all VMs. |
| Destination | SUSE Virtualization (Harvester) v1.8.2 or v1.9.1. The tool does not start a migration to other versions. |
| Namespace and VM networks | Create them in the destination cluster beforehand. |
| vCenter account | Must be able to read VM settings and export OVF. |

Allow the following connections.

![Required network connections](../images/en/network.svg)

Place the migration server in the same site network as vCenter and the cluster. If it is in a remote location, the disk data travels back and forth over the line between the sites, and the migration takes much longer.

### Preparing the VMs

- If a Linux VM cannot reach a package repository, install the guest agent before the migration. On Ubuntu, run `sudo apt install qemu-guest-agent`. Without the agent, the result becomes "Needs review" even if the OS is running. Windows does not need this step.
- A VM with snapshots cannot be migrated. Delete or consolidate them first.
- In Windows VMs, turn off BitLocker and fast startup. For BitLocker, also check that decryption is complete.
- For VMs that cannot be migrated, see [Supported scope and limitations](limitations.md).

## 3. Initial setup

Run the initial setup only once.

1. Extract the `vm-migrate.zip` that you built by following the [README](../../README.md#usage) to drive D. This creates `D:\vm-migrate`.
2. In the Harvester UI, open the Support page and download the kubeconfig, which contains the connection information for the cluster. Place it in `D:\vm-migrate`.
3. Double-click `setup.cmd` and enter the following six items.

| Item | What to enter |
|---|---|
| Language | The language of the screens, the Excel files, and the logs. Choose English or Japanese. The default is English. You can [change it later](#changing-settings). |
| Destination namespace | The namespace in which to create the VMs. |
| StorageClass | The StorageClass for the PVCs. You can change it for each migration. |
| IP address or FQDN of vCenter | The source vCenter. |
| User name | The vCenter account. You do not enter a password here. |
| Certificate verification | If vCenter uses a self-signed certificate, choose "Do not verify the certificate". |

The initial setup adds the NFS server feature to the server and shares `D:\migration` over NFS. Only the nodes of the cluster can access the share, and it is read-only.

## 4. Migration

The following screens show sample data.

### Step 1: Start the tool

Start `vm-migrate.cmd`. Enter the address of vCenter, the user name, and the password. The main menu appears. The password is not saved.

![Main menu](../images/en/screen-menu.svg)

*The top part shows the state of the environment, the middle part shows the migrations, and the bottom part shows the menu.*

Check that every item in the section "Environment" is "OK", and enter 1. If an item is "Error", the screen shows the reason and what to do next. Fix the problem and enter R to check again.

### Step 2: Select the VM

Enter the folder name and then the VM name, as shown in the lists. You select a VM by name so that a mistyped number cannot select the wrong VM.

![Entering the folder and VM names, and selecting a StorageClass](../images/en/screen-input.svg)

*The screen asks for the folder, the VM, the StorageClass, the network for each port group, and the name of each NIC, in this order.*

### Step 3: Select the destination

| Item | How to enter it |
|---|---|
| StorageClass | Select it by number. The default is your last choice. Press Enter to keep it. |
| Network | Select one by number for each port group that the VM uses. The default is the network you chose last time. |
| NIC name | The default is `nic-0`, `nic-1`, and so on. Press Enter to keep it. |

At every prompt, enter 0 to return to the previous screen.

### Step 4: Confirm and start

![Confirmation screen](../images/en/screen-confirm.svg)

*The screen lists the source VM, the StorageClass, the networks, and the NIC names, with the numbers 1 to 4.*

Check the settings and enter one of the following. Nothing is created or changed until you enter `yes`.

| Input | Action |
|---|---|
| `yes` | Starts the migration. |
| 1 | Selects the source VM again. You then re-enter the StorageClass, networks, and NIC names. |
| 2 | Selects the StorageClass again. |
| 3 | Selects the networks again. |
| 4 | Re-enters the NIC names. |
| 5 | Changes the UTC offset. This item appears only for Windows VMs. |
| 0 | Cancels the migration and returns to the main menu. |

The lines marked "Note" list devices and other items that will not be carried over. You can continue with the migration.

#### Windows VMs in other time zones

For a Windows VM, the confirmation screen shows the line "UTC offset". The initial value is the current UTC offset of the migration server, including daylight saving time. If the time zone of the Windows VM is the same, you do not need to change it.

If the time zone is different, enter 5 and type the UTC offset that Windows currently uses, such as `-05:00` or `+05:30`. For UTC, type `+00:00`. The range is from `-12:00` to `+14:00`. The value applies only to this migration. The next migration starts again from the UTC offset of the migration server.

![Confirmation screen for a Windows VM](../images/en/screen-confirm-windows.svg)

*The line "UTC offset" shows the value and whether it came from the migration server or from your input.*

### Step 5: Stop the source VM

When the screen shows "Waiting for the shutdown", an administrator stops the VM in vCenter. The tool detects that the VM has stopped and continues automatically. If the VM is already stopped, this message does not appear.

### Step 6: Wait for completion

![Completed migration](../images/en/screen-done.svg)

*The screen shows the result of each stage, the overall result, and the location of the files.*

- You can disconnect the remote desktop session. Do not sign out, because that stops the migration.
- In the first migration, the screen shows "A destination node is pulling the virt-v2v container image (about 2.2 GB)". This can take several minutes or longer.
- Just after the initial setup or a restart of the migration server, the screen may show "Waiting for NFS on the migration server" for up to 4 minutes. After it starts, the Windows NFS server holds requests to open files for a certain time. The migration then continues automatically.
- A Windows VM continues its first-boot processing for about 10 minutes after the tool shows "Completed", and restarts several times. Do not stop the VM during this time.

## 5. Checking the result

![Migration results and next steps](../images/en/states.svg)

1. Open `D:\vm-migrate\results\list.xlsx`. Each row shows the state of one migration.
2. Open the results Excel file from the link "Open". Yellow cells contain values you entered, and orange cells contain values corrected by the tool. Check these two kinds of cells carefully.
3. Sign in to the destination VM, and check the IP addresses, the data, and your applications.
4. Enter your findings in the sheet "Acceptance check".

> [!WARNING]
> Do not start the source VM. Its IP addresses and MAC addresses would conflict with those of the destination VM.

For the contents and samples of the output files, see [Output files](outputs.md).

## 6. Cleanup after a completed migration

![What each of the two cleanups deletes](../images/en/cleanup.svg)

1. Enter 2 in the main menu, and select the VM by number.
2. Check the lists of what will be deleted and what will be kept, and enter `yes`.

![Confirmation of the cleanup after a completed migration](../images/en/screen-cleanup.svg)

*The screen lists the files to delete first, and then the items that are kept.*

Deleted temporary files cannot be restored. Run this cleanup only after you have checked that the destination VM works.

## 7. Migrating several VMs at the same time

Start `vm-migrate.cmd` once for each VM that you migrate at the same time. One terminal migrates one VM.

![What happens when several VMs are migrated at the same time](../images/en/concurrent.svg)

- The records of each migration go to a separate folder. Shared records are locked and written one at a time, so concurrent migrations do not damage data.
- If you select the same VM in two terminals, the second one shows "Running" and does not start.
- The free-space check subtracts the space that other running migrations are expected to use. If there is not enough space, the migration does not start.
- Up to three concurrent migrations were tested on real systems. Use only one migration server.

## 8. Troubleshooting

When a problem occurs, the screen shows "What happened", "Current state", and "What to do next". The source VM is not changed.

1. Fix the cause, based on the reason shown on the screen.
2. Enter 3 to run the cleanup after a failed migration. It deletes incomplete disks and temporary files.
3. Enter 1 to migrate again from the beginning. The tool cannot resume a migration.

![Screen after a failed migration](../images/en/screen-failed.svg)

*The screen shows what happened, the state of the source VM and the remaining data, and the next steps in order.*

### The migration does not start

In the following cases, the tool shows the reason and creates no resources. Fix the problem and start the migration again.

| Message | Situation | Solution |
|---|---|---|
| Data from the previous failed migration remains | The previous migration stopped partway and left incomplete data. | Run the cleanup after a failed migration. |
| This VM has already been migrated | A destination VM created by this tool exists. | You do not need to do anything. To migrate again from the beginning, an administrator deletes the destination VM and its disks. Then run the cleanup after a completed migration. |
| A resource or file with the same name already exists | A VM, PVC, pod, or file with the same name exists and is not in the records of this tool. | An administrator checks it and deletes it if it is not needed. |
| Duplicate MAC address | Another VM in the destination uses the same MAC address. | Check the VM shown and remove the conflict. |
| The migration server does not have enough free space | There is not enough free space for the export. | Run the cleanup after a completed migration for other VMs, or extend drive D. |
| The source VM has snapshots or needs disk consolidation | The disks of the source VM cannot be exported correctly in this state. | An administrator deletes the snapshots or consolidates the disks in vCenter. |
| This tool cannot migrate this configuration | The VM uses a virtual TPM, RDM, shared disks, encryption, PCI passthrough, or a similar feature. | Change the configuration, or migrate with another method. |
| The version of the destination cluster is not supported | Support for this Harvester version has not been confirmed. | Use a cluster with a supported version. For details, see [Design](design.md#supported-versions). |
| Another terminal is running "Migrate" for this VM | Another terminal is migrating the same VM. | Wait until it finishes. |

### The migration stops partway

| Stage | Main causes | What to check |
|---|---|---|
| 1/9 Read settings | The cluster cannot reach vCenter, the container image cannot be downloaded, or NFS cannot be reached | Port 443, Internet access, and the state of the NFS server |
| 2/9 Shutdown | The time limit for stopping the VM was exceeded | When the source VM can be stopped |
| 3/9 OVF export | The connection to vCenter or ESXi was lost, rights are missing, or free space is insufficient | Tasks in vCenter, rights of the account, and free space on drive D |
| 4/9 Create OVA | Insufficient free space | Free space on drive D |
| 5/9 Create PVCs | A problem with the StorageClass or the storage | State of the storage in the Harvester UI |
| 6/9 virt-v2v conversion | Unsupported OS, BitLocker or fast startup in Windows, NFS connection failure, or insufficient memory on the node | The last error in `details\conversion.log`, and the settings of the guest OS |
| 7/9 Generate the manifest | The generated VM definition differs from the settings of the source | You cannot solve this by changing settings. Mask the IP addresses and VM names, and report it in an issue. |
| 8/9 Start the VM | Insufficient CPU or memory on the nodes, or the source VM was started | Free resources of the nodes, and the state of the source VM |
| 9/9 Verify | The cluster cannot be reached | State of the VM and its disks in the Harvester UI |

### The clock in Windows is wrong

The UTC offset in the VM definition may not match the time zone of Windows. This happens when the time zone of the migration server was different from that of the VM and the value was not changed on the confirmation screen. The time zone setting of Windows and the data on the disks are not affected.

If you correct the clock with time synchronization, it becomes wrong again when you stop and start the VM. The clock is set from the value that remains in the VM definition. The following table shows the results for a Windows Server 2022 VM in Japan that was started without this value.

| Action | Clock in Windows |
|---|---|
| Start the VM without the value | 9 hours behind |
| Correct the time in Windows | Correct |
| Restart Windows | Still correct |
| Stop and start the VM in Harvester | 9 hours behind again |
| Correct the value in the VM definition, then stop and start the VM | Correct |

While the clock is wrong, the times in logs and the start times of scheduled tasks are also wrong. Active Directory authentication and certificate validation can fail. Correct one value in the VM definition as follows. You do not need to migrate the VM again.

1. In the Harvester UI, open **Virtual Machines**. From the **⋮** menu of the VM, select **Stop**.
2. From the same **⋮** menu, select **Edit YAML**.
3. Under `spec.template.spec.domain`, change `offsetSeconds` in `clock` to the value for the time zone of the VM. If `clock` does not exist, add it as shown in the following example. Do not change other items.

   ```yaml
   spec:
     template:
       spec:
         domain:
           clock:
             utc:
               offsetSeconds: 32400
   ```

4. Select **Save**.
5. From the **⋮** menu, select **Start**. Then check the time in Windows.

`offsetSeconds` is the difference from UTC in hours multiplied by 3600. The value is negative for regions behind UTC.

| Time zone of Windows | Difference from UTC | `offsetSeconds` |
|---|---|---|
| Japan | +09:00 | `32400` |
| India | +05:30 | `19800` |
| Central Europe (standard time) | +01:00 | `3600` |
| Coordinated Universal Time (UTC) | +00:00 | `0` |
| US Eastern (standard time) | -05:00 | `-18000` |

During daylight saving time, add `3600` to the value for standard time.

The value in the VM definition is fixed. In a region that uses daylight saving time, the clock can be wrong by one hour if you stop and start the VM after the clocks change. Correct the time with time synchronization, and change the value in the same way.

### Other messages

| Message or situation | Cause | Solution |
|---|---|---|
| "Needs review", and the OS startup could not be confirmed | The guest agent does not respond. | Open the console in Harvester and check whether the login screen appears. If it does, the migration was successful. |
| "Environment" in the main menu shows "Error" or "Not checked" | There is a problem with a connection or a setting. | Follow the next steps shown on the screen, and enter R to check again. For what is checked, see [Design](design.md#checks-of-the-environment). |
| The terminal was closed, or the server restarted | The migration was interrupted. | The tool shows "Failed" the next time it starts. Run the cleanup after a failed migration. |

## 9. Operational notes

### Protecting information

- `D:\migration` temporarily holds the disk data of your VMs. Allow only administrators to access the migration server.
- The vCenter credentials are also passed to a temporary pod in the cluster. They are used only while it runs and are not saved.
- After all migrations are complete, delete the kubeconfig in `D:\vm-migrate`.
- The records contain host names and IP addresses. They do not contain passwords.

### Changing settings

The configuration file is `bin\settings.yaml`. For a description of each item, see the [sample configuration file](../../config.example.yaml).

| Situation | Setting |
|---|---|
| You migrate a VM with more than 400 GiB of used space | The conversion may reach the time limit of 4 hours. Increase `convertTimeoutMinutes`. |
| You want to change the language | Set `language` to `en` (English) or `ja` (Japanese), and start the tool again. You can continue to use existing records. The Excel list is written in the new language the next time it is updated. Reports of past migrations are not rewritten. |
| You want to carry over static IP addresses in Windows | Specify them for each MAC address in `windowsStaticIPs`. |

### Other notes

- If you want the tool to stop the source VM as well, move `stop_source.py` from the folder `optional` to the folder `allow-stop`. This is disabled by default.
- The included `govc.exe` has no digital signature. If security software blocks it, consult the administrator of the server.
- To update the tool, extract the new version to a different folder and start from the initial setup.

## 10. Running from the command line

You can migrate one VM from start to finish without interaction. Run the cleanup from the screen.

The tool also runs on Linux. On Linux, you prepare an NFS server, govc, kubectl, and tar yourself, and create a configuration file from the [sample configuration file](../../config.example.yaml). Place `harvester-vmspec` in `src/vm_migrate/`.

Pass the vCenter password in the environment variable `GOVC_PASSWORD`. Do not write it in the configuration file.

```bash
export GOVC_PASSWORD
python3 src/vm_migrate/main.py --config settings.yaml \
  --storage-class harvester-longhorn \
  --network "VM Network=example-ns/example-lan" \
  /Datacenter/vm/Production/app-server01
```

For a Windows VM, the tool uses the UTC offset of the migration server. To use a different value, migrate from the screen.

| Exit code | Meaning |
|---|---|
| 0 | The migration completed. |
| 1 | The migration failed, or ended without starting. |
| 2 | An argument or setting is incorrect. |
| 3 | The destination VM was created, but an administrator needs to check it. |

---

Previous: [Preparing a test environment](../../test-environment/README.md) | Next: [Output files](outputs.md) | [All documents](../../README.md#documentation) | [Back to top of page](#user-guide)
