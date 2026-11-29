"""What happened to every row of every file."""

from dataclasses import dataclass


@dataclass(frozen=True)
class SetAside:
    row: int
    """Line number in the file; the header is line 1."""
    reason: str


@dataclass(frozen=True)
class FileReport:
    file: str
    read: int
    loaded: int
    dropped_identical: int
    set_aside: list[SetAside]

    @property
    def balanced(self) -> bool:
        return self.read == self.loaded + self.dropped_identical + len(self.set_aside)


@dataclass(frozen=True)
class ImportReport:
    files: list[FileReport]

    def file(self, name: str) -> FileReport:
        return next(f for f in self.files if f.file == name)

    def format(self) -> str:
        lines = [f"{'file':<24}{'read':>7}{'loaded':>8}{'identical':>11}{'set aside':>11}"]
        for f in self.files:
            lines.append(f"{f.file:<24}{f.read:>7}{f.loaded:>8}{f.dropped_identical:>11}{len(f.set_aside):>11}")
        for f in self.files:
            for s in f.set_aside:
                lines.append(f"{f.file} row {s.row}: {s.reason}")
        return "\n".join(lines)
