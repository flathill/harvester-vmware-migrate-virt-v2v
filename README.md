# harvester-vmware-migrate-virt-v2v

English | [日本語](README.ja.md)

An unofficial tool that migrates VMware vSphere VMs to SUSE Virtualization (Harvester), one VM at a time. It converts disks with virt-v2v and generates VM definitions with the code of vm-import-controller. You select a VM and a destination on the screen. The tool then exports the disks, converts them, creates and starts the VM, compares it with the source, and writes the results to Excel files.

`harvester-vmware-migrate-virt-v2v` is the name of this repository. The tool is named `vm-migrate`: the distribution package is `vm-migrate.zip`, and the file that starts the tool is `vm-migrate.cmd`.

All documents are listed under [Documentation](#documentation). Links at the top and bottom of each document bring you back to this page.

> [!IMPORTANT]
> This is an unofficial tool. It is not affiliated with SUSE or Broadcom, and neither company supports it. It is provided without warranty under the [license](LICENSE).
> Before you use it, read [Supported scope and limitations](docs/en/limitations.md) and try it with a test VM.

> [!NOTE]
> The screens, Excel files, and logs are available in English and Japanese. You choose the language in the initial setup. The default is English. Names of files and folders are in English in both cases.

## Demo

![From the main menu to a completed migration](docs/images/en/demo.svg)

*The main menu, input, confirmation, and completion screens change automatically. All values are sample data.*

## System architecture

![System architecture and data flow](docs/images/en/overview.svg)

## Features

- **The source VM is not changed.** The tool only reads settings from vCenter and exports the disks of a stopped VM. An administrator stops the VM.
- **Destination disks do not depend on an image.** [virt-v2v](https://github.com/libguestfs/virt-v2v) writes directly to the destination PVCs.
- **The result is compared with the source.** The tool compares CPU, memory, MAC addresses, and other settings before and after it creates the VM. If it finds a difference before creation, it does not create the VM.
- **Every operation is recorded.** Input values, replaced values, and executed commands are saved to Excel files and logs.
- **Failures come with instructions.** The screen shows what happened, the current state, and what to do next.

## Supported environments

| Item | Tested with |
|---|---|
| Destination | Harvester v1.8.2 and v1.9.1 |
| Storage | Longhorn |
| Source | vCenter 8.0.3 and ESXi 8.0.3 |
| Guest OS | Ubuntu and Windows Server 2022, with BIOS or UEFI firmware |
| Migration server | Windows Server 2022 |

The tool does not start a migration to any other Harvester version. For details, see [Supported scope and limitations](docs/en/limitations.md). For what was tested, see the [test report](docs/en/test-report.md).

## Usage

If you do not have a test environment, follow [Preparing a test environment](test-environment/README.md) to create sample source VMs and a migration server.

### 1. Build the package

This repository contains source code only. You build the package that runs on the migration server. You need to do this only once.

Run the following commands on Linux or WSL with Internet access. Go 1.21 or later and Python 3.12 or later are required.

```bash
bash src/vmspec/build.sh dist
pip install -r requirements.txt
python3 tools/package.py dist/harvester-vmspec dist/windows
```

- `build.sh` builds `harvester-vmspec`, a program that calls the functions of vm-import-controller. If the output line starts with `OK`, your build is identical to the one made by the developer.
- `package.py` downloads govc, kubectl, and Python from their publishers, verifies their hashes, and creates `dist/windows/vm-migrate.zip`.

> [!WARNING]
> Before you give the zip file to anyone else, read [Third-party software](THIRD_PARTY_NOTICES.md).

### 2. Install it on the migration server

Extract `vm-migrate.zip` to drive D of a Windows Server. Place the Harvester kubeconfig in the same folder, and run `setup.cmd`.

If you migrate Windows VMs, set the migration server to the same time zone as those VMs. The tool sets the clock of each Windows VM from the UTC offset of the migration server. You can change the offset for each VM on the confirmation screen. For the other requirements, see [Requirements](docs/en/guide.md#2-requirements) in the guide.

### 3. Run a migration

Start `vm-migrate.cmd`, and select a VM and a destination. For details, see the [user guide](docs/en/guide.md).

## Documentation

![The documents and the order in which to read them](docs/images/en/documents.svg)

| Document | Contents |
|---|---|
| [Overview and architecture](docs/en/overview.md) | System architecture, migration stages, and why this method was chosen |
| [Supported scope and limitations](docs/en/limitations.md) | What was tested, what cannot be migrated, and differences from vm-import-controller |
| [Preparing a test environment](test-environment/README.md) | Diagram of the test environment, Harvester setup, and automatic creation of the sample VMs and migration server |
| [User guide](docs/en/guide.md) | Requirements, initial setup, migration, cleanup, and troubleshooting |
| [Output files](docs/en/outputs.md) | Description and samples of the Excel, YAML, and log files |
| [Design](docs/en/design.md) | Modules, locking, state management, and cleanup |
| [Design decisions](docs/en/decisions.md) | Labels and annotations on migrated VMs, and the reasons |
| [Test report](docs/en/test-report.md) | Automated tests and tests on real systems, with results |
| [Changelog](CHANGELOG.md) | Changes in each version |

### Samples

| Sample | Contents | Described in |
|---|---|---|
| [Settings file of the migration tool](config.example.yaml) | Normally created by the initial setup | [Changing settings](docs/en/guide.md#changing-settings) in the user guide |
| [Settings file of the test environment](test-environment/config.example.yaml) | Settings for the scripts that create the test environment | [Preparing a test environment](test-environment/README.md#2-steps) |
| [Migration results](examples/README.md) | Excel, YAML, and log files | [Output files](docs/en/outputs.md) |

## Directory structure

```
src/vm_migrate/   The migration tool (Python)
src/vmspec/       Program that calls the functions of vm-import-controller (Go)
src/optional/     Script that asks the source VM to shut down. Disabled by default
windows/          Batch file for starting the tool, and server setup for Windows
tools/package.py  Builds the package for the migration server
test-environment/ Scripts and instructions for preparing a test environment
tests/            Automated tests. No real environment is needed
docs/en/          Documents in English
docs/ja/          Documents in Japanese
examples/         Sample migration results with fictitious data
```

## Contributing and license

- Questions: [Support](SUPPORT.md)
- Proposing changes and taking part in development: [Contributing guide](CONTRIBUTING.md) and [Code of conduct](CODE_OF_CONDUCT.md)
- Reporting a vulnerability: [Security](SECURITY.md)
- License: [Apache License 2.0](LICENSE)
- Licenses of the software used: [Third-party software](THIRD_PARTY_NOTICES.md)
