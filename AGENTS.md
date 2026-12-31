# AGENTS.md

This repository is public. Never commit secrets, home network details, device names or details about people. Pushing publishes.

- Read `README.md` for the layout and the checks. Run the checks before you push.
- Read `docs/decisions/` before proposing a design. If you settle a lasting question, add a record.
- The cluster holds no state. Do not add persistent volumes or anything that needs them.
- Change production by changing Git. Never apply to the cluster from here.
- You may merge a pull request in this repository when `factory/autonomy.yaml` allows its change class there, every check is
  green on the latest commit and every review conversation is resolved. Leave the others to the owner.
- Merging is not approval for production. Production runs the commit in `delivery/production/release.yaml`, so a merge changes the live
  cluster only if it touches `delivery/production/`. Never merge such a pull request: it is a promotion, and the owner's to merge.
- Pin GitHub Actions to a full commit SHA with the version in a comment. Pin images by digest.
- Give each workflow `permissions: contents: read` at the top, and widen it per job only.
- Seal secrets with `kubeseal`, as in `docs/runbooks/cluster.md`. The sealing key never enters this repository or a cloud session.
- Name tests `test_*.py`, with a unique file name, next to what they test or in `tests/`. CI finds them anywhere.
- Never loosen a check to get a pull request through.
- A new job in `.github/workflows/check.yml` is a required check: add it to `.github/rulesets/main.json` too.
- When something surprises you, add a file to `docs/learnings/`. When you build something planned, update its status in the `README.md` table. The teaching site is generated from both.
