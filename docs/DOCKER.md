# Docker runtime
Author: Ethan

Docker is a supported runtime alongside Podman, in one configuration: Docker
Engine with user-namespace remapping (or rootless Docker). It uses the same
container flags, the same check, start and recovery journey, and the same
cleanup. `abl check`, `abl start`, `abl run` and batches all refuse a Docker
engine that runs containers without remapping.

Qualified on 2026-12-07: macOS Apple Silicon, Colima 0.10.3 (profile
`abl-docker`, 2 CPU, 2 GiB, 12 GiB), Docker Engine 29.5.2 with `userns-remap:
default`, Docker CLI 29.10.1, Python 3.12.14. Docker Desktop and rootless Docker
were not tested. Evidence: evidence/docker-20261207/.

## Set up

```sh
brew install docker colima
colima start -p abl-docker --cpu 2 --memory 2 --disk 12 --runtime docker
colima stop -p abl-docker
```

Edit `~/.colima/abl-docker/colima.yaml` so its `docker:` entry reads:

```yaml
docker:
  userns-remap: default
  features:
    containerd-snapshotter: false
```

Docker cannot combine remapping with the containerd snapshotter that Colima
enables by default; without the second setting the daemon fails to start. Then:

```sh
colima start -p abl-docker
docker pull docker.io/library/python:3.12-slim
abl check --runtime docker
```

`colima start` makes `colima-abl-docker` the current Docker context. A remapped
engine keeps separate image storage, so pull the image after enabling remapping.
`abl check` reports a credential helper that the Docker config names but this Mac
cannot run, such as `docker-credential-desktop` after Docker Desktop was removed. It
prints a pull command that uses an empty temporary config. It does not edit the config. Use `runtime: docker` in a config or batch
file, or `abl run --runtime docker`.

Recovery mirrors Podman: inspect with `docker context ls` and
`colima status -p abl-docker`, restart with `colima stop -p abl-docker` and
`colima start -p abl-docker` when no other work uses it. Do not prune, reset or
delete to troubleshoot.

## Isolation guarantees compared

| Guarantee | Rootless Podman machine | Docker with userns-remap |
|---|---|---|
| Candidate code UID/GID 65534, all capabilities dropped, no-new-privileges | Same flags | Same flags |
| No network, read-only root, 32 MiB noexec /tmp | Same | Same |
| 256 MiB memory with no extra swap, 64 processes, 1 CPU | Same | Same (engine reports swap and PID limit support) |
| 128 MiB / 16,384-inode tmpfs workspace, no host bind mounts | Same | Same, after the setup fix below |
| Private, root-only verifier volume never attached to the agent | Same | Same |
| Container root (trusted setup, keeper, verifier) is unprivileged in the VM | Mapped to the rootless user's range | Mapped to `dockremap` (UID 100000+) |
| Engine process privilege inside the VM | No daemon; runs as an unprivileged VM user | **Not equivalent:** `dockerd` runs as root in the VM |
| Separation from macOS | Linux VM | Linux VM |

The one guarantee Docker does not match is the last engine row. Podman has no
daemon and runs as an unprivileged user in its VM. Docker's daemon runs as root
in the Colima VM even with remapping, so a compromise of the daemon itself,
rather than of a container, would be root in that VM. Both remain inside a VM
with no access to the Mac beyond what the VM is given. Rootless Docker would
close this gap but was not tested. Docker Desktop was not tested; it qualifies
only if `abl check --runtime docker` reports remapping enabled.

## Fix found during qualification

Docker copies the mount point's mode (755, root) onto an empty named volume the
first time it is mounted, overriding the tmpfs `mode=0777` option. Candidate code
could then not create new files, so every task that writes a new output failed
under Docker. Trusted setup now restores 0777 on the workspace root when it is
not already 777. Rootless Podman already reports 777 and forbids the chmod, so the
step is skipped there.

## Comparability

Docker and Podman report the same image digest in different formats: Docker as
`sha256:f5eb…`, Podman as bare `f5eb…` in this qualification. Matched and batch
comparisons require the saved image ID strings to be equal, so Docker and Podman
results never pool, even for the same image. Runs also store the configured
runtime. This keeps engine differences out of model comparisons; it also means a
deliberate Docker-versus-Podman comparison is not offered.
