"""Publish a complete verified copy. Withdrawal never replaces an input or discards edits."""

import base64
import os
import subprocess
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

from .governance import canonical, check
from .lifecycle import digest, publish_copy, snapshot
from .reconcile import analyze, grid, unchanged


def engine(raw, p, plan, report):
    probes = []
    for addr, x in p.inputs.items():
        results = {}
        for step in report["steps"]:
            rule = plan.rules[p.targets[step["cell"]].measure]
            results[step["cell"]] = (
                step["expected"]
                + int(x.field in rule.add)
                - int(x.field in rule.subtract)
            )
        probes.append({"input": addr, "results": results})
    task = {
        "data": base64.b64encode(raw).decode(),
        "sheet": p.sheet,
        "steps": report["steps"],
        "probes": probes,
    }
    node = Path(os.environ["MICROMANAGER_NODE"])
    work = Path(os.environ["MICROMANAGER_RUNTIME"])
    check(
        node.is_absolute() and node.is_file() and work.is_absolute() and work.is_dir()
    )
    code = Path(__file__).with_name("recalculate.mjs").read_text(encoding="utf8")
    env = {
        k: v
        for k, v in os.environ.items()
        if k.upper() in {"SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "LANG"}
    }
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        env.update(TEMP=tmp, TMP=tmp, HOME=tmp, USERPROFILE=tmp)
        subprocess.run(
            [str(node), "--max-old-space-size=512", "--input-type=module", "-e", code],
            cwd=tmp,
            env=env,
            input=canonical(task),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=35,
            check=True,
        )
        check(snapshot(tmp, "verified") == str(len(probes)).encode())
        return snapshot(tmp, "checked.xlsx")


def verify_copy(original, copy, p, plan, values, before):
    first = grid(original, p.sheet)
    last = grid(copy, p.sheet)
    unchanged(first, last, set(p.targets))
    for step in before["steps"]:
        desired = (
            step["approved"]
            if step["problem"] in {"wrong references", "missing formula"}
            else step["actual"]
        )
        check(last.formulas.get(step["cell"]) == desired)
    check(analyze(p, plan, last, values)["status"] == "clean")


def directory(root):
    check(
        root.is_absolute()
        and root.resolve(strict=True) == root
        and root.is_dir()
        and not root.is_symlink()
        and not getattr(root, "is_junction", lambda: False)()
    )


@contextmanager
def locked(root):
    """Cooperating processes share a private host-owned output directory."""
    directory(root)
    path = root / ".integrity.lock"
    check(
        not path.is_symlink()
        and (not path.exists() or (path.is_file() and path.stat().st_nlink == 1))
    )
    with path.open("a+b") as fd:
        fd.seek(0)
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(fd.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def read_version(path, owner):
    directory(path)
    check({f.name for f in path.iterdir()} == {"copy.xlsx", "manifest.json"})
    data = snapshot(path, "copy.xlsx")
    check(
        snapshot(path, "manifest.json")
        == canonical({"owner": owner, "sha256": digest(data)})
    )
    return data


def locations(root, p):
    return tuple(
        root / (p.job + "-" + suffix) for suffix in ("active", "withdrawn", "ready")
    )


def move_version(source, target, other, owner, data, recheck):
    """Briefly tolerate Windows directory contention without replaying a write."""
    delays = iter((0.05, 0.15, 0.35))
    while True:
        recheck()
        for path in (target, other):
            check(not os.path.lexists(path))
        check(read_version(source, owner) == data)
        try:
            source.rename(target)
            return
        except OSError as exc:
            pause = next(delays, None)
            if pause is None or getattr(exc, "winerror", None) not in {5, 32, 33}:
                raise
            time.sleep(pause)


def transition(root, p, owner, action, expected, make, verify, recheck):
    """The directory rename is the commit point. Recovery inspects the persisted state."""
    with locked(root):
        recheck()
        active, undone, ready = locations(root, p)
        for d in (active, undone, ready):
            check(not d.is_symlink() and not getattr(d, "is_junction", lambda: False)())
        check(sum(d.exists() for d in (active, undone, ready)) <= 1)
        if action == "rollback":
            check(p.withdraw and expected)
            folder = undone if undone.exists() else active
            data = read_version(folder, owner)
            check(digest(data) == expected)
            verify(data)
            recheck()
            if folder == active:
                move_version(active, undone, ready, owner, data, recheck)
            check(not active.exists() and read_version(undone, owner) == data)
            return "withdrawn", expected
        check(action == "commit" and p.create_copy and not undone.exists())
        if active.exists():
            data = read_version(active, owner)
            verify(data)
            recheck()
            return "published", digest(data)
        if not ready.exists():
            data = make()
            verify(data)
            with tempfile.TemporaryDirectory(dir=root, prefix=".stage-") as tmp:
                staging = Path(tmp) / "version"
                staging.mkdir()
                publish_copy(staging / "copy.xlsx", data, recheck)
                publish_copy(
                    staging / "manifest.json",
                    canonical({"owner": owner, "sha256": digest(data)}),
                    recheck,
                )
                check(read_version(staging, owner) == data)
                check(not ready.exists())
                staging.rename(ready)
        data = read_version(ready, owner)
        verify(data)
        recheck()
        check(not active.exists() and not undone.exists())
        ready.rename(active)
        check(read_version(active, owner) == data)
        return "published", digest(data)
