"""Lecture sécurisée des fichiers importés (CSV et Excel) vers un tableau pandas."""

import codecs
import csv
import re
import zipfile
from dataclasses import dataclass, field

import pandas as pd
from django.conf import settings

ALLOWED_DELIMITERS = {",", ";", "\t", "|"}
ALLOWED_ENCODINGS = {"utf-8", "utf-8-sig", "cp1252", "latin-1"}
SNIFF_BYTES = 64 * 1024
MAX_UNZIPPED_BYTES = 300 * 1024 * 1024  # garde-fou contre les « bombes » zip


class ReadError(Exception):
    """Fichier refusé. `code` est traduit côté interface."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


@dataclass
class Loaded:
    df: pd.DataFrame
    options: dict
    sheets: list[str] = field(default_factory=list)


def format_from_name(name: str) -> str | None:
    lower = name.lower()
    if lower.endswith((".csv", ".tsv", ".txt")):
        return "csv"
    if lower.endswith(".xlsx"):
        return "xlsx"
    return None


def clean_columns(columns) -> list[str]:
    """Noms propres et uniques : jamais vides, jamais en double."""
    seen: dict[str, int] = {}
    out = []
    for i, raw in enumerate(columns, start=1):
        name = re.sub(r"\s+", " ", str(raw)).strip()
        if not name or name.lower().startswith("unnamed:"):
            name = f"column_{i}"
        base, n = name, seen.get(name, 0)
        seen[base] = n + 1
        out.append(name if n == 0 else f"{base}_{n + 1}")
    return out


def _detect_encoding(sample: bytes) -> str:
    if sample.startswith(codecs.BOM_UTF8):
        return "utf-8-sig"
    try:
        # `final=False` tolère un caractère coupé à la fin de l'échantillon.
        codecs.getincrementaldecoder("utf-8")().decode(sample, final=False)
        return "utf-8"
    except UnicodeDecodeError:
        return "cp1252"


def _detect_delimiter(text: str) -> str:
    lines = [ln for ln in text.splitlines()[:50] if ln.strip()]
    try:
        return csv.Sniffer().sniff("\n".join(lines), delimiters=",;\t|").delimiter
    except csv.Error:
        pass
    # Repli : le séparateur dont le nombre par ligne est le plus régulier.
    best, best_score = ",", 0
    for d in ALLOWED_DELIMITERS:
        counts = [ln.count(d) for ln in lines]
        if counts and min(counts) > 0 and len(set(counts)) == 1 and counts[0] > best_score:
            best, best_score = d, counts[0]
    return best


def _limits(df: pd.DataFrame) -> None:
    if df.shape[1] == 0:
        raise ReadError("empty_file")
    if df.shape[1] > settings.MAX_DATASET_COLUMNS:
        raise ReadError("too_many_columns")
    if df.shape[0] > settings.MAX_DATASET_ROWS:
        raise ReadError("too_many_rows")


def excel_sheets(path: str) -> list[str]:
    from openpyxl import load_workbook

    try:
        wb = load_workbook(path, read_only=True, data_only=True)
        try:
            return list(wb.sheetnames)
        finally:
            wb.close()
    except Exception as exc:  # noqa: BLE001 - tout fichier illisible est refusé de la même façon
        raise ReadError("invalid_file") from exc


def check_container(path: str, fmt: str) -> None:
    """Vérifie que le contenu correspond au format annoncé, avant tout traitement."""
    if fmt == "xlsx":
        if not zipfile.is_zipfile(path):
            raise ReadError("invalid_file")
        with zipfile.ZipFile(path) as z:
            if sum(i.file_size for i in z.infolist()) > MAX_UNZIPPED_BYTES:
                raise ReadError("file_too_complex")
    else:
        with open(path, "rb") as fh:
            if b"\x00" in fh.read(SNIFF_BYTES):
                raise ReadError("invalid_file")


def load(path: str, fmt: str, options: dict | None = None, nrows: int | None = None) -> Loaded:
    """Lit le fichier. `options` (feuille, séparateur, encodage) remplace la détection automatique."""
    options = dict(options or {})
    check_container(path, fmt)
    # +1 pour savoir si la limite de lignes est dépassée sans tout lire.
    limit = settings.MAX_DATASET_ROWS + 1
    read_rows = limit if nrows is None else min(nrows, limit)
    try:
        if fmt == "csv":
            with open(path, "rb") as fh:
                sample = fh.read(SNIFF_BYTES)
            if not sample.strip():
                raise ReadError("empty_file")
            enc = options.get("encoding")
            enc = enc if enc in ALLOWED_ENCODINGS else _detect_encoding(sample)
            delim = options.get("delimiter")
            delim = delim if delim in ALLOWED_DELIMITERS else _detect_delimiter(sample.decode(enc, errors="replace"))
            df = pd.read_csv(path, sep=delim, encoding=enc, nrows=read_rows, on_bad_lines="error", skipinitialspace=True)
            options.update(encoding=enc, delimiter=delim)
            sheets: list[str] = []
        else:
            sheets = excel_sheets(path)
            if not sheets:
                raise ReadError("empty_file")
            sheet = options.get("sheet")
            sheet = sheet if sheet in sheets else sheets[0]
            df = pd.read_excel(path, sheet_name=sheet, engine="openpyxl", nrows=read_rows)
            options["sheet"] = sheet
    except ReadError:
        raise
    except (pd.errors.EmptyDataError, StopIteration):
        raise ReadError("empty_file") from None
    except (pd.errors.ParserError, UnicodeDecodeError, ValueError, csv.Error):
        raise ReadError("malformed_file") from None
    except Exception as exc:  # noqa: BLE001
        raise ReadError("invalid_file") from exc

    df.columns = clean_columns(df.columns)
    df = df.dropna(how="all")
    if nrows is None:
        _limits(df)
    elif df.shape[1] == 0:
        raise ReadError("empty_file")
    return Loaded(df=df, options=options, sheets=sheets)
