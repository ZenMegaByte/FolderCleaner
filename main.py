"""One-shot Linux cleanup agent. Run with --dry-run to preview deletions."""

import argparse
import http.client
import json
import os
import random
import sys
from collections import Counter
from contextlib import contextmanager
from pathlib import Path

PROJECT = Path(__file__).resolve().parent
TARGET = "FolderShouldBeCleaned"
MAX_STEPS = 12

# Each action covers a batch of entry types and has a simulated effort cost.
TOOLS = {
    "unlink_files": ({"file_or_link"}, 1),
    "remove_empty_dirs": ({"empty_dir"}, 1),
    "remove_trees": ({"empty_dir", "nonempty_dir"}, 3),
}


def train_policy():
    """Learn action values from simulated folder transitions, never real files."""
    rng = random.Random(42)
    kinds = sorted({kind for covered, _ in TOOLS.values() for kind in covered})
    actions = list(TOOLS)
    q = {}
    for _ in range(3000):
        state = frozenset(kind for kind in kinds if rng.choice([True, False]))
        if not state:
            continue
        action = rng.choice(actions)
        covered, cost = TOOLS[action]
        remaining = state - covered
        reward = (10 if not remaining else 0) - cost
        future = max(q.get((remaining, a), 0) for a in TOOLS)
        old = q.get((state, action), 0)
        q[state, action] = old + 0.5 * (reward + 0.9 * future - old)
    return q


def cleanup_prompt(entries, choices):
    """Only counts and tool definitions go to the model."""
    counts = dict(Counter(entries.values()))
    effects = {name: sorted(TOOLS[name][0]) for name in choices}
    return (
        "Empty the folder in as few actions as possible. Prefer a nonrecursive "
        "tool if equally efficient. Choose the next tool. "
        f"Counts: {counts}. Types removed by each tool: {effects}."
    )


def ask_ollama(model, prompt, choices):
    """Request a tool name with a constrained JSON response."""
    body = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "stream": False,
        "format": {
            "type": "object",
            "properties": {"tool": {"type": "string", "enum": choices}},
            "required": ["tool"],
            "additionalProperties": False,
        },
    }
    client = http.client.HTTPConnection("127.0.0.1", 11434, timeout=120)
    try:
        client.request(
            "POST", "/api/chat", json.dumps(body), {"Content-Type": "application/json"}
        )
        response = client.getresponse()
        if response.status != 200:
            raise RuntimeError(f"Ollama returned HTTP {response.status} for {model!r}")
        content = json.load(response)["message"]["content"]
        action = json.loads(content)["tool"]
        if action not in choices:
            raise RuntimeError(f"Rejected tool choice {action!r}")
        return action
    except (KeyError, TypeError, ValueError) as exc:
        raise RuntimeError("Invalid response from Ollama") from exc
    finally:
        client.close()


def mount_id(fd):
    # Comparing device numbers alone misses bind mounts on the same filesystem.
    for line in Path(f"/proc/self/fdinfo/{fd}").read_text().splitlines():
        if line.startswith("mnt_id:"):
            return int(line.split()[1])
    raise RuntimeError("Cannot check the Linux mount ID")


@contextmanager
def directory(name, parent=None):
    fd = os.open(name, os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
    try:
        if parent is not None and mount_id(parent) != mount_id(fd):
            raise OSError(f"Refusing to cross a mount at {name!r}")
        yield fd
    finally:
        os.close(fd)


def observe(root):
    entries = {}
    with os.scandir(root) as items:
        for item in items:
            if item.is_dir(follow_symlinks=False):
                with directory(item.name, root) as child, os.scandir(child) as contents:
                    entries[item.name] = (
                        "nonempty_dir" if next(contents, None) else "empty_dir"
                    )
            else:
                entries[item.name] = "file_or_link"
    return entries


def remove_tree(parent, name):
    with directory(name, parent) as child:
        with os.scandir(child) as items:
            children = list(items)
        for entry in children:
            if entry.is_dir(follow_symlinks=False):
                remove_tree(child, entry.name)
            else:
                os.unlink(entry.name, dir_fd=child)
    os.rmdir(name, dir_fd=parent)


def clean(root, dry_run=False, model=None):
    policy = None if model else train_policy()
    failed = set()
    entries = observe(root)
    for _ in range(MAX_STEPS):
        pending = {name: kind for name, kind in entries.items() if name not in failed}
        if not pending:
            break
        state = frozenset(pending.values())
        choices = [a for a, (types, _) in TOOLS.items() if types & state]
        if model:
            action = ask_ollama(model, cleanup_prompt(pending, choices), choices)
        else:
            action = max(choices, key=lambda a: policy[state, a])
        covered, _ = TOOLS[action]
        batch = sorted(name for name, kind in pending.items() if kind in covered)
        if dry_run:
            for name in batch:
                print(f"Would {action}: {name!r} ({entries.pop(name)})")
            continue

        print(f"{action} (top-level count = {len(batch)})", flush=True)
        for name in batch:
            try:
                if action == "unlink_files":
                    os.unlink(name, dir_fd=root)
                elif action == "remove_empty_dirs":
                    os.rmdir(name, dir_fd=root)
                elif action == "remove_trees":
                    remove_tree(root, name)
            except OSError as exc:
                failed.add(name)
                print(f"Could not remove {name!r}: {exc}", file=sys.stderr)
        entries = observe(root)

    if entries:
        raise RuntimeError(
            f"Cleanup incomplete. {len(entries)} top-level entries remain."
        )


def main():
    parser = argparse.ArgumentParser(
        description=f"Permanently delete everything inside {TARGET}."
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="preview without deleting"
    )
    parser.add_argument(
        "--ollama",
        metavar="MODEL",
        help="use a local Ollama model instead of Q-learning",
    )
    args = parser.parse_args()
    if sys.platform != "linux":
        parser.error("This agent requires Linux with /proc mounted.")
    try:
        with directory(PROJECT) as project, directory(TARGET, project) as root:
            clean(root, args.dry_run, args.ollama)
            current = os.stat(TARGET, dir_fd=project, follow_symlinks=False)
            if not os.path.samestat(current, os.fstat(root)):
                raise RuntimeError("The target directory changed during cleanup.")
    except (OSError, RuntimeError, http.client.HTTPException) as exc:
        print(f"Stopped: {exc}", file=sys.stderr)
        return 1
    if args.dry_run:
        print("Preview complete. Nothing deleted.")
    else:
        print(f"Verified {TARGET} is empty.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
