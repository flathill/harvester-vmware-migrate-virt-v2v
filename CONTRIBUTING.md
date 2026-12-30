# Contributing guide

[Home](README.md) > Contributing guide

English | [日本語](CONTRIBUTING.ja.md)

## Design principles

Open an issue before you propose a change. Changes must follow these principles.

- **Do not change the source.** The only operations permitted on vCenter are the read operations `vm.info`, `find`, `object.collect`, and `datastore.ls`, and `export.ovf`. `src/vm_migrate/runner.py` enforces this restriction.
- **Each function behaves in only one way.** Its behavior does not depend on the previous state. If the conditions are not met, it does nothing and shows the reason and the next steps.
- **Limit what is deleted.** The tool deletes only resources that the migration created and whose UID matches. It shows a list and asks for `yes` before deleting.
- **A migrated VM is in the same state as a VM newly created in the Harvester UI.** The tool adds no labels of its own.
- **Keep features to the minimum that is needed.**

## Tests

The tests replace vCenter and the cluster with mocks. You do not need a real environment.

```
pip install -r requirements.txt
python -X utf8 tests/test_vm_migrate.py
pip install -r test-environment/requirements.txt
python -X utf8 tests/test_test_environment.py
```

There are 101 tests for the migration tool and 6 tests for the test environment scripts. On Windows, 5 tests that run only on Linux are skipped.

The tests run with Japanese messages by default. To run them with English messages, set the environment variable `TEST_LANGUAGE` to `en`. Run them in both languages. One test, which checks that no Japanese remains in the English output, runs only in English.

If you change a screen or an output format, regenerate the screens and samples in the documents as follows.

1. Run `python -X utf8 tests/make_examples.py <new output folder>`.
2. Copy `ja` and `en` in the generated folder `images` to `docs/images`, and `ja` and `en` in the generated folder `examples` to `examples`.
3. Run `python -X utf8 docs/figures.py`. If you changed the text of a figure, also update the translations in `docs/figures_en.py`.

## Messages of the tool

- Write messages in the code in English, in the form `t("… {name}", name=value)`. Do not split a sentence into parts.
- Add the Japanese translation to `src/vm_migrate/ja.json`. For the scripts of the test environment, use `test-environment/ja.json`. For `windows/setup.ps1`, use the table in the script.
- The automated tests report missing translations, unused translations, and differences in the embedded values.
- You may propose a change without a translation. In that case, say so in the pull request.

## Languages of the documents

The documents are available in English and Japanese. If you change one, update both. You may also propose a change in only one language. In that case, say so in the pull request.

- `docs/en` and `docs/ja` contain files with the same names.
- For other documents, the English version is named in the form `README.md` and the Japanese version in the form `README.ja.md`.
- Each document links to documents in the same language.

## Supporting other Harvester versions

See [Supported versions in the design document](docs/en/design.md#supported-versions).

## Issues and pull requests

- Do not include real IP addresses, host names, VM names, user names, kubeconfig files, or passwords. In examples, use `example.com` and `192.0.2.0/24`.
- You can write in English or Japanese.
- Participants must follow the [code of conduct](CODE_OF_CONDUCT.md).
- Contributions are licensed under the Apache License 2.0, the same license as this repository.

## Release procedure

Maintainers follow this procedure.

1. Update the version in `src/vm_migrate/common.py`, and update `CHANGELOG.md` and `CHANGELOG.ja.md`.
2. Check that the automated tests pass on Linux and Windows.
3. If the migration process was changed, test it on a real system and update the [test report](docs/en/test-report.md).
4. Create a tag in the form `v0.10.0`, and publish the changelog entry in GitHub Releases.

Do not attach `vm-migrate.zip` or `harvester-vmspec` to a release. [Third-party software](THIRD_PARTY_NOTICES.md) explains the reason.

---

[All documents](README.md#documentation) | [Back to top of page](#contributing-guide)
