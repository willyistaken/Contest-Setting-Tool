"""Manifest and archive validation for contest.py."""

from datetime import datetime, timezone
from pathlib import PurePosixPath
import hashlib
import re
import shutil
import stat
import tarfile
import zipfile
from zoneinfo import ZoneInfo

import yaml


CODE = re.compile(r"[A-Za-z0-9_-]+")
LANGUAGES = {
    "C": "C11 / gcc",
    "C++23": "C++23 / g++",
    "Python3": "Python 3 / CPython",
    "Java": "Java / JDK",
    "Rust": "Rust (2024 edition)",
    "Haskell": "Haskell / ghc",
}


class ManifestLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        mapping = super().construct_mapping(node, deep=deep)
        if len(mapping) != len(node.value):
            raise ValueError("Duplicate keys in contest.yaml.")
        return mapping


def asset_path(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_./ -]+", value):
        raise ValueError("Ranking assets need relative file or directory paths.")
    path = PurePosixPath(value)
    if path.is_absolute() or ".." in path.parts or not path.parts:
        raise ValueError(f"Invalid ranking asset path: {value}")
    return path.as_posix()


def local_time(value, zone):
    if isinstance(value, str):
        value = datetime.fromisoformat(value)
    if not isinstance(value, datetime):
        raise ValueError("Contest times must be ISO 8601 date-times.")
    if value.tzinfo is None:
        early = value.replace(tzinfo=zone, fold=0)
        late = value.replace(tzinfo=zone, fold=1)
        if early.utcoffset() != late.utcoffset():
            raise ValueError("Use an explicit UTC offset at daylight saving transitions.")
        value = early
    return value.astimezone(timezone.utc).replace(tzinfo=None)


class Manifest:
    def __init__(self, path, branch):
        data = yaml.load(path.read_text(encoding="utf-8"), Loader=ManifestLoader)
        required = {"name", "description", "timezone", "start", "stop", "languages", "problems"}
        if not isinstance(data, dict) or not required <= data.keys() or data.keys() - required - {"ranking"}:
            raise ValueError("contest.yaml requires name, description, timezone, start, stop, languages and problems, with optional ranking.")
        self.name = data["name"]
        if (
            not isinstance(self.name, str)
            or not CODE.fullmatch(self.name)
            or branch != f"contest/{self.name}"
        ):
            raise ValueError("The branch must be contest/<name> and match contest.yaml.")
        self.description = data["description"]
        if not isinstance(self.description, str) or not self.description.strip():
            raise ValueError("description must be a nonempty string.")
        self.timezone = data["timezone"]
        if not isinstance(self.timezone, str):
            raise ValueError("timezone must be an IANA time zone name.")
        zone = ZoneInfo(self.timezone)
        self.start = local_time(data["start"], zone)
        self.stop = local_time(data["stop"], zone)
        if self.start >= self.stop:
            raise ValueError("start must be earlier than stop.")

        languages = data["languages"]
        if not isinstance(languages, list) or not languages or any(
            not isinstance(language, str) or language not in LANGUAGES for language in languages
        ):
            raise ValueError(f"languages must list one or more of: {', '.join(LANGUAGES)}.")
        if len(set(languages)) != len(languages):
            raise ValueError("languages contains duplicate entries.")
        self.languages = [LANGUAGES[language] for language in languages]

        self.problems = data["problems"]
        if not isinstance(self.problems, list) or any(
            not isinstance(code, str) or not CODE.fullmatch(code) for code in self.problems
        ):
            raise ValueError("problems must be a list of problem codes.")
        if len(set(self.problems)) != len(self.problems):
            raise ValueError("problems contains duplicate codes.")

        self.ranking = data.get("ranking", {})
        if not isinstance(self.ranking, dict) or self.ranking.keys() - {"enabled", "logo", "flags"}:
            raise ValueError("ranking accepts enabled, logo and flags.")
        if type(self.ranking.get("enabled", False)) is not bool:
            raise ValueError("ranking.enabled must be true or false.")
        for key in ("logo", "flags"):
            if key in self.ranking:
                self.ranking[key] = asset_path(self.ranking[key])

    def validate_assets(self, work):
        if "logo" in self.ranking:
            with (work / "logo.png").open("rb") as logo:
                if logo.read(8) != b"\x89PNG\r\n\x1a\n":
                    raise ValueError("ranking.logo must be a PNG file.")
        if "flags" in self.ranking:
            for flag in (work / "flags").iterdir():
                if not flag.is_file() or not re.fullmatch(r"[A-Za-z0-9_.-]+", flag.name):
                    raise ValueError(f"Invalid ranking flag file: {flag.name}")


def archive_path(name):
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts or not path.parts or "\\" in name:
        raise ValueError(f"Invalid archive path: {name}")
    return path


def unpack_bundle(stream, work):
    with tarfile.open(fileobj=stream, mode="r|") as tar:
        seen = set()
        for member in tar:
            name = archive_path(member.name)
            if name in seen:
                raise ValueError(f"Duplicate archive entry: {name}")
            seen.add(name)
            path = work / name
            if member.isdir():
                path.mkdir(parents=True, exist_ok=True)
            elif member.isfile():
                path.parent.mkdir(parents=True, exist_ok=True)
                with tar.extractfile(member) as source, path.open("xb") as destination:
                    shutil.copyfileobj(source, destination)
            else:
                raise ValueError(f"Expected an ordinary file or directory: {name}")


def unpack_task(package, target):
    """Hash sorted package contents independently of ZIP metadata."""
    digest = hashlib.sha256()
    with zipfile.ZipFile(package) as archive:
        seen = set()
        for entry in sorted(archive.infolist(), key=lambda info: info.filename):
            name = archive_path(entry.filename)
            if name in seen:
                raise ValueError(f"Duplicate package entry: {name}")
            seen.add(name)
            mode = stat.S_IFMT(entry.external_attr >> 16)
            if mode not in (0, stat.S_IFREG, stat.S_IFDIR):
                raise ValueError(f"Expected an ordinary file or directory: {name}")
            path = target / name
            if entry.is_dir():
                path.mkdir(parents=True, exist_ok=True)
                continue
            digest.update(f"{name}\0{entry.file_size}\0".encode())
            path.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(entry) as source, path.open("xb") as destination:
                while chunk := source.read(1024 * 1024):
                    digest.update(chunk)
                    destination.write(chunk)
    return f"contest:sha256:{digest.hexdigest()}"
