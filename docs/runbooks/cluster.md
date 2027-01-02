# Install, promote, repair and rebuild the cluster

Argo CD runs in the cluster and makes it equal to Git. [Decision 0010](../decisions/0010-production-follows-a-pinned-commit.md)
has the reasons.

| | |
| --- | --- |
| What production runs | The commit in [`delivery/production/release.yaml`](../../delivery/production/release.yaml) |
| Components | One folder each in [`platform/cluster/`](../../platform/cluster), and [`platform/policies/`](../../platform/policies) |
| Applications | Every folder in [`delivery/apps/`](../../delivery/apps) with a `release.yaml` |
| How soon | Argo CD looks at GitHub every few minutes. It reverts a manual edit within seconds |

Only the workstation has cluster access, and every write from it needs the owner's approval first.

## Promote

Open a pull request that changes `commit` in `release.yaml` to a commit of `main`, and nothing else. It brings along
everything merged up to that commit, so list what that is:

```sh
git log --oneline <old commit>..<new commit> -- platform delivery
```

The check `before-release` says whether addresses, images and secrets are ready. [What it catches](live-only-problems.md).

**Merging it is the owner's approval, and changes production.** To roll back, revert that pull request. A version that fails its
release check is withdrawn before that, without anyone's help.

If Argo CD could not apply a promotion, it repeats that one before it looks at a newer one: about five minutes for an application, and
up to half an hour for a platform component.

## Install

Do this on the workstation, with `kubectl` pointing at the cluster. The cluster must run the Kubernetes release in
[`platform/cluster/k3s/version.yaml`](../../platform/cluster/k3s/version.yaml). An older Argo CD has to be removed first.
The tool checks both, and refuses otherwise.

1. **Make the sealing key**, once and never again. It opens every secret in Git.

   ```sh
   platform/bootstrap/bootstrap.py new-key --key ~/sealing.key
   ```

2. **Save the content of `~/sealing.key` in your password manager.** Delete the file, write the saved copy to a new file, and
   prove that it is right:

   ```sh
   platform/bootstrap/bootstrap.py check-key --key ~/copy.key
   ```

3. Commit the new `sealing-cert.pem`, merge it, and [promote](#promote) that commit. The certificate is public.
4. Check, then install. Without `--apply` nothing is written:

   ```sh
   platform/bootstrap/bootstrap.py install --key ~/copy.key
   platform/bootstrap/bootstrap.py install --key ~/copy.key --apply
   ```

   It ends with a list in which everything is `Synced, Healthy`.
5. Delete `~/copy.key`.
6. **Drill.** Delete something that Git holds, and see it come back within a minute:

   ```sh
   kubectl delete validatingadmissionpolicybinding stateless
   kubectl get validatingadmissionpolicybinding stateless --watch
   ```

## Rebuild after losing the cluster

Install Kubernetes, take the sealing key from your password manager, and do steps 4 and 5. There is nothing else to restore: the
cluster holds no data. CI does the same on every pull request, in an empty cluster.

## Seal a secret

Anyone can seal. Only the cluster can open. You need `kubectl`, Go and this repository, and no cluster access. The namespace is the name of
the application's folder. Never put the plain value in the repository, not even for a moment.

```sh
kubectl create secret generic recipes-env --namespace recipes --dry-run=client -o yaml --from-env-file ~/recipes.env |
  (cd tests/harness/tools && go tool kubeseal --cert ../../../platform/cluster/sealed-secrets/sealing-cert.pem --format yaml) \
  >> delivery/apps/recipes/secrets.yaml
```

Separate several secrets in the file with `---`. A changed secret reaches running pods only with the application's next release.

## The sealing key

| What happened | Do this |
| --- | --- |
| The cluster lost it, or `SealedSecret` objects report `no key could decrypt secret` | `bootstrap.py restore-key --key <file>` |
| Your password manager lost it, the cluster still has it | Export it at once: `kubectl -n kube-system get secret -l sealedsecrets.bitnami.com/sealed-secrets-key -o yaml`. The value of `tls.key` is the key in base64 |
| Both lost it | Make a new key with `--replace`, and seal every secret again from its source |
| Someone else has it | Everything ever sealed is readable, because old versions stay in public Git history. Change every secret at its source first. Then replace the key |

To replace the key, use `new-key --replace`, seal every secret again, and put the new certificate and the new files in one pull
request. After promoting it, run `restore-key` with the new key. Applications keep running meanwhile. Then delete the old key's
`Secret` in `kube-system`.

## See what is going on

```sh
kubectl -n argocd get applications
kubectl -n argocd describe application <name>        # what differs, and the last error
kubectl get rollouts --all-namespaces
```

For the Argo CD web page, run `argocd admin dashboard -n argocd` on the workstation. It is not published.

## Pause everything

Self-healing also undoes an emergency repair by hand. Stop it first, with the owner's approval, and put the repair in Git before
starting it again:

```sh
kubectl -n argocd scale statefulset argocd-application-controller --replicas 0
kubectl -n argocd scale statefulset argocd-application-controller --replicas 1
```

## Upgrade or remove a component

Replace `install.yaml` in its folder with the file of the new release, change the digest in `kustomization.yaml`, and promote. This
also works for Argo CD itself. Removing a folder leaves what it installed, so delete that by hand.
