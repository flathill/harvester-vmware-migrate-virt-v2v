# Security

[Home](README.md) > Security

English | [日本語](SECURITY.ja.md)

## Reporting a vulnerability

Do not describe vulnerabilities in public issues. Report them privately with "Report a vulnerability" on the "Security" tab of the GitHub repository.

## Supported versions

Only the latest release receives fixes.

## Security notes

- **Administrator rights on the destination cluster are required.** The disk conversion uses a pod with a privileged container. The kubeconfig has administrator rights, so delete it from the migration server after the migrations are complete.
- **The vCenter password is not saved.** The value you enter is kept only in memory. When the VM definition is generated, it is passed to a temporary pod in the cluster through standard input. It is not written to manifests or logs.
- **Give the vCenter account only the rights it needs.** It must be able to read VM settings and export OVF.
- **`D:\migration` temporarily holds the disk data of VMs.** The NFS share is read-only and limited to the nodes of the cluster. NFS traffic is not encrypted, so use it on a trusted network.
- **Verify the certificate if possible.** If you choose not to verify it in the initial setup, the tool cannot detect a server that impersonates vCenter.
- **The results contain VM names, IP addresses, and MAC addresses.** Mask them before you attach files to an issue.

---

[All documents](README.md#documentation) | [Back to top of page](#security)
