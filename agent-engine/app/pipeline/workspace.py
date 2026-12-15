"""On-disk project workspace for one run (the generated application's source tree)."""

from __future__ import annotations

import io
import shutil
import zipfile
from pathlib import Path, PurePosixPath


class WorkspaceError(ValueError):
    pass


class Workspace:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _resolve(self, rel: str) -> Path:
        pure = PurePosixPath(rel.replace("\\", "/"))
        if pure.is_absolute() or ".." in pure.parts:
            raise WorkspaceError(f"illegal path: {rel}")
        target = (self.root / pure).resolve()
        if self.root not in target.parents and target != self.root:
            raise WorkspaceError(f"path escapes workspace: {rel}")
        return target

    def write(self, rel: str, content: str) -> None:
        target = self._resolve(rel)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8", newline="\n")

    def read(self, rel: str) -> str:
        return self._resolve(rel).read_text(encoding="utf-8")

    def exists(self, rel: str) -> bool:
        try:
            return self._resolve(rel).is_file()
        except WorkspaceError:
            return False

    def delete(self, rel: str) -> None:
        self._resolve(rel).unlink(missing_ok=True)

    def files(self) -> list[str]:
        return sorted(
            str(p.relative_to(self.root).as_posix())
            for p in self.root.rglob("*")
            if p.is_file() and "__pycache__" not in p.parts and ".pytest_cache" not in p.parts
        )

    def snapshot(self, paths: list[str] | None = None, max_chars: int = 60_000, *, keep_ends: bool = False) -> str:
        """Concatenate files for model context within a character budget.

        Files are taken in the given order (most important first); a file that does not fit
        completely is truncated, and files that do not fit at all are listed by name.
        With `keep_ends`, a truncated file keeps its beginning and its end (where page footers
        and closing code live) and the middle is left out instead.
        """
        out: list[str] = []
        used = 0
        omitted: list[str] = []
        for rel in paths or self.files():
            try:
                text = self.read(rel)
            except (UnicodeDecodeError, FileNotFoundError, WorkspaceError):
                continue
            header = f"=== FILE: {rel} ===\n"
            footer = "\n=== END FILE ===\n"
            room = max_chars - used - len(header) - len(footer)
            if room < 600:
                omitted.append(rel)
                continue
            limit = min(12_000, room)
            if len(text) > limit and keep_ends:
                head = text[: (limit - 80) * 3 // 5].rsplit("\n", 1)[0]
                tail = text[len(text) - (limit - 80) * 2 // 5 :].split("\n", 1)[-1]
                omitted_lines = text.count("\n") - head.count("\n") - tail.count("\n")
                text = f"{head}\n... [{omitted_lines} lines omitted to fit the context limit] ...\n{tail}"
            elif len(text) > limit:
                text = text[: limit - 40] + "\n... [truncated to fit the context limit]\n"
            block = header + text + footer
            out.append(block)
            used += len(block)
        if omitted:
            out.append(f"(not shown to save space: {', '.join(omitted)})\n")
        return "".join(out)

    def zip_bytes(self) -> bytes:
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for rel in self.files():
                zf.write(self.root / rel, rel)
        return buf.getvalue()

    def tar_bytes(self) -> bytes:
        """Build context for docker build."""
        import tarfile

        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w") as tf:
            for rel in self.files():
                tf.add(self.root / rel, arcname=rel)
        return buf.getvalue()

    def remove(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)
