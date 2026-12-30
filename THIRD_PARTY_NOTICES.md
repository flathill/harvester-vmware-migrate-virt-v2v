# Third-party software

[Home](README.md) > Third-party software

English | [日本語](THIRD_PARTY_NOTICES.ja.md)

This repository contains only the source code and documents of the migration tool. It does not contain the software in the following table. That software is downloaded from its publishers when you build the package or run a migration.

| Software | Purpose | License | When it is downloaded |
|---|---|---|---|
| [govc](https://github.com/vmware/govmomi) v0.56.2 | Reading from vCenter and exporting OVF | Apache-2.0 | When you run `tools/package.py` |
| [kubectl](https://github.com/kubernetes/kubernetes) v1.37.2 | Operating Harvester | Apache-2.0 | When you run `tools/package.py` |
| [Python](https://www.python.org/) 3.13 embeddable package | Running the migration tool | PSF-2.0 | When you run `tools/package.py` |
| [PyYAML](https://github.com/yaml/pyyaml) | Reading and writing YAML | MIT | When you run `pip install -r requirements.txt` |
| [openpyxl](https://foss.heptapod.net/openpyxl/openpyxl) | Reading and writing Excel files | MIT | When you run `pip install -r requirements.txt` |
| [et_xmlfile](https://foss.heptapod.net/openpyxl/et_xmlfile) | Writing XML, used by openpyxl | MIT, with parts under PSF | When you run `pip install -r requirements.txt` |
| [pycdlib](https://github.com/clalancette/pycdlib) | Creating ISO images for the test environment | LGPL-2.1 | When you run `pip install -r test-environment/requirements.txt` |
| [virt-v2v](https://github.com/libguestfs/virt-v2v) 2.7.1 | Converting disks | GPL-2.0 or later | During a migration, by the Harvester nodes from quay.io |
| [forklift](https://github.com/kubev2v/forklift) container image | Environment in which virt-v2v runs | Apache-2.0 | During a migration, by the Harvester nodes from quay.io |
| [vm-import-controller](https://github.com/harvester/vm-import-controller) v1.9.1 | Generating VM definitions | Not stated | When you run `src/vmspec/build.sh` |

The Ubuntu image and the Windows Server ISO image for the test environment are not included either. Download them from their publishers and use them under their license terms.

## License of vm-import-controller

As of 2026-12-29, the vm-import-controller repository has no LICENSE file. The headers of its automatically generated files state the Apache License 2.0, but the rest of the code has no such statement.

For this reason, this repository does not contain the following two items.

- The code of vm-import-controller
- The executable file `harvester-vmspec`, which includes that code

Each user must build `harvester-vmspec`. Before you give `harvester-vmspec`, or a `vm-migrate.zip` that contains it, to anyone else, ask the developers of vm-import-controller about its terms of use.

## Trademarks

VMware, vCenter, and ESXi are trademarks or registered trademarks of Broadcom Inc. or its affiliates. SUSE, Harvester, Longhorn, Windows, Kubernetes, Linux, and other names are trademarks or registered trademarks of their respective owners. This project is not affiliated with, endorsed by, or supported by any of these owners.

---

[All documents](README.md#documentation) | [Back to top of page](#third-party-software)
