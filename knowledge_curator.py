#!/usr/bin/env python3
"""Curate local raw notes into Obsidian-compatible knowledge cards."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
import tempfile
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Iterable


ROOT = Path(__file__).resolve().parent
SUPPORTED_SUFFIXES = {
    ".bat",
    ".c",
    ".cc",
    ".cpp",
    ".css",
    ".go",
    ".html",
    ".java",
    ".js",
    ".json",
    ".md",
    ".py",
    ".rst",
    ".rs",
    ".sh",
    ".sql",
    ".toml",
    ".ts",
    ".tsx",
    ".txt",
    ".xml",
    ".yaml",
    ".yml",
}
MAX_SOURCE_BYTES = 1_000_000
MAX_CONNECTIONS = 12
STOP_WORDS = {
    "about", "also", "and", "are", "como", "com", "das", "de", "do", "dos",
    "for", "from", "how", "into", "mais", "nas", "nos", "not", "para", "por",
    "que", "sobre", "the", "this", "uma", "um", "with",
}
CARD_START = "<!-- jarvis-curated-card:start -->"
CARD_END = "<!-- jarvis-curated-card:end -->"

SECRET_ASSIGNMENT_RE = re.compile(
    r"""(?ix)
    (?P<prefix>\b(?:api[_-]?key|client[_-]?secret|password|passwd|secret|token|
       access[_-]?key|private[_-]?key)\b\s*[:=]\s*)
    (?P<quote>["']?)
    (?P<value>[^\s"'`,;]{8,})
    """
)
SECRET_TOKEN_RES = (
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\b(?:ghp|github_pat|sk_live|sk_test)_[A-Za-z0-9_]{12,}\b"),
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    re.compile(r"\bBearer\s+[A-Za-z0-9._~+/=-]{12,}", re.IGNORECASE),
)
PRIVATE_KEY_START_RE = re.compile(
    r"-----BEGIN (?:(?:RSA|EC|OPENSSH) )?PRIVATE KEY-----"
)
PRIVATE_KEY_END_RE = re.compile(
    r"-----END (?:(?:RSA|EC|OPENSSH) )?PRIVATE KEY-----"
)
SECURITY_RULES = (
    (
        "dynamic-eval",
        "high",
        re.compile(r"\beval\s*\("),
        "Chamada a eval pode executar conteúdo não confiável.",
    ),
    (
        "shell-true",
        "high",
        re.compile(r"\bshell\s*=\s*True\b", re.IGNORECASE),
        "shell=True pode permitir injeção de comandos se argumentos forem externos.",
    ),
    (
        "unsafe-yaml-load",
        "medium",
        re.compile(r"\byaml\.load\s*\("),
        "yaml.load pode desserializar objetos não confiáveis; prefira safe_load.",
    ),
    (
        "unsafe-pickle",
        "high",
        re.compile(r"\bpickle\.loads?\s*\("),
        "pickle pode executar código ao desserializar dados não confiáveis.",
    ),
    (
        "insecure-http",
        "low",
        re.compile(r"\bhttp://", re.IGNORECASE),
        "URL HTTP transmite dados sem TLS.",
    ),
)


@dataclass(frozen=True)
class Finding:
    rule: str
    severity: str
    line: int
    message: str


@dataclass
class SourceDocument:
    relative_path: str
    slug: str
    title: str
    text: str
    tags: list[str]
    category: str
    findings: list[Finding] = field(default_factory=list)
    connections: list[str] = field(default_factory=list)


def _inside(path: Path, directory: Path) -> bool:
    try:
        path.relative_to(directory)
        return True
    except ValueError:
        return False


def _resolve_directory(path: Path, *, create: bool = False) -> Path:
    if create:
        path.mkdir(parents=True, exist_ok=True)
    resolved = path.resolve()
    if path.is_symlink() or not resolved.is_dir():
        raise ValueError(f"Diretório inválido ou link simbólico recusado: {path}")
    return resolved


def _slug(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value)
    ascii_value = normalized.encode("ascii", "ignore").decode("ascii").lower()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_value).strip("-")
    return slug or "nota"


def _tags_from(relative_path: str, text: str) -> list[str]:
    candidates = re.findall(r"[A-Za-zÀ-ÿ0-9]{3,}", Path(relative_path).stem.lower())
    candidates += [
        token.lower()
        for heading in re.findall(r"(?m)^\s{0,3}#{1,6}\s+(.+)$", text)
        for token in re.findall(r"[A-Za-zÀ-ÿ0-9]{3,}", heading.lower())
    ]
    tags: list[str] = []
    for candidate in candidates:
        tag = _slug(candidate)
        if tag not in STOP_WORDS and tag not in tags:
            tags.append(tag)
        if len(tags) == 8:
            break
    return tags or ["conhecimento"]


def _category(relative_path: str, text: str) -> str:
    context = f"{relative_path}\n{text[:4000]}".lower()
    if any(word in context for word in ("avsec", "aviation security", "segurança da aviação")):
        return "Avsec"
    if any(word in context for word in ("cibersegurança", "cybersecurity", "vulnerabilidade")):
        return "Cibersegurança"
    if re.search(r"\b(ia|inteligência artificial|machine learning|llm|gemini)\b", context):
        return "IA"
    if Path(relative_path).suffix.lower() in SUPPORTED_SUFFIXES - {".md", ".rst", ".txt"}:
        return "Software"
    return "Conhecimento"


def _scan_line(line: str, number: int) -> tuple[str, list[Finding]]:
    findings: list[Finding] = []
    redacted = line
    if SECRET_ASSIGNMENT_RE.search(line):
        findings.append(
            Finding(
                "possible-credential",
                "high",
                number,
                "Possível credencial literal detectada; o valor foi removido do cartão.",
            )
        )
        redacted = SECRET_ASSIGNMENT_RE.sub(
            lambda match: (
                f"{match.group('prefix')}{match.group('quote')}"
                f"[REDACTED]{match.group('quote')}"
            ),
            redacted,
        )
    for pattern in SECRET_TOKEN_RES:
        if pattern.search(redacted):
            findings.append(
                Finding(
                    "possible-credential",
                    "high",
                    number,
                    "Possível token ou chave privada detectado; o conteúdo foi removido do cartão.",
                )
            )
            redacted = pattern.sub("[REDACTED]", redacted)
    for rule, severity, pattern, message in SECURITY_RULES:
        if pattern.search(redacted):
            findings.append(Finding(rule, severity, number, message))
    return redacted, findings


def _has_unredacted_secret(text: str) -> bool:
    for match in SECRET_ASSIGNMENT_RE.finditer(text):
        if match.group("value").upper() != "[REDACTED]":
            return True
    return any(pattern.search(text) for pattern in SECRET_TOKEN_RES)


def _sanitize(text: str) -> tuple[str, list[Finding]]:
    safe_lines: list[str] = []
    findings: list[Finding] = []
    inside_private_key = False
    for number, line in enumerate(text.splitlines(), start=1):
        if inside_private_key:
            if PRIVATE_KEY_END_RE.search(line):
                safe_lines.append("[REDACTED: private key]")
                inside_private_key = False
            continue
        if PRIVATE_KEY_START_RE.search(line):
            findings.append(
                Finding(
                    "possible-credential",
                    "high",
                    number,
                    "Chave privada detectada; o bloco completo foi removido do cartão.",
                )
            )
            safe_lines.append("[REDACTED: private key]")
            inside_private_key = not bool(PRIVATE_KEY_END_RE.search(line))
            continue
        safe_line, line_findings = _scan_line(line, number)
        safe_lines.append(safe_line)
        findings.extend(line_findings)
    return "\n".join(safe_lines), findings


def _specification_sections(text: str) -> list[tuple[str, int]]:
    lines = text.splitlines()
    sections: list[tuple[str, int]] = []
    section_pattern = re.compile(
        r"(?i)(spec|especifica|requisit|requirement|architecture|arquitetura|"
        r"api|implementa|aceitacao|acceptance|technical|tecnic)"
    )
    for index, line in enumerate(lines):
        if line.lstrip().startswith("#") and section_pattern.search(line):
            excerpt = [line.strip()]
            for following in lines[index + 1 :]:
                if following.lstrip().startswith("#"):
                    break
                if following.strip():
                    excerpt.append(following.strip())
                if sum(len(part) for part in excerpt) >= 500:
                    break
            sections.append(("\n".join(excerpt)[:600], index + 1))
    return sections


def _summary(text: str, title: str) -> str:
    for line in text.splitlines():
        candidate = line.strip()
        if candidate and not candidate.startswith("#"):
            return candidate[:280]
    return f"Arquivo {title}; sem texto introdutório para resumir automaticamente."


def _make_document(
    source: Path, raw_dir: Path, used_slugs: set[str]
) -> SourceDocument:
    resolved = source.resolve(strict=True)
    if not _inside(resolved, raw_dir):
        raise ValueError(f"Arquivo fora de raw/ recusado: {source}")
    if source.is_symlink() or not source.is_file():
        raise ValueError(f"Arquivo não regular recusado: {source}")
    if (
        source.name.lower() == ".env"
        or source.name.lower().startswith(".env.")
        or source.stat().st_size > MAX_SOURCE_BYTES
    ):
        raise ValueError(f"Arquivo sensível ou acima do limite recusado: {source}")

    relative_path = source.relative_to(raw_dir).as_posix()
    title = source.stem.replace("_", " ").replace("-", " ").strip() or source.name
    base_slug = _slug(source.stem)
    slug = base_slug
    if slug in used_slugs:
        suffix = _slug(str(source.relative_to(raw_dir).parent)) or "arquivo"
        slug = f"{base_slug}-{suffix}"
    counter = 2
    while slug in used_slugs:
        slug = f"{base_slug}-{counter}"
        counter += 1
    used_slugs.add(slug)

    try:
        original = source.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as error:
        raise ValueError(f"Arquivo não está em UTF-8: {source}") from error
    safe_text, findings = _sanitize(original)
    return SourceDocument(
        relative_path=relative_path,
        slug=slug,
        title=title,
        text=safe_text,
        tags=_tags_from(relative_path, safe_text),
        category=_category(relative_path, safe_text),
        findings=findings,
    )


def _build_graph(documents: list[SourceDocument]) -> None:
    pairs: list[tuple[int, str, str, str]] = []
    for index, first in enumerate(documents):
        first_tags = set(first.tags)
        for second in documents[index + 1 :]:
            shared = first_tags.intersection(second.tags)
            if shared:
                pairs.append(
                    (-len(shared), first.slug, second.slug, sorted(shared)[0])
                )
    pairs.sort()
    by_slug = {document.slug: document for document in documents}
    for _, first_slug, second_slug, _ in pairs:
        first = by_slug[first_slug]
        second = by_slug[second_slug]
        if (
            len(first.connections) < MAX_CONNECTIONS
            and len(second.connections) < MAX_CONNECTIONS
        ):
            first.connections.append(second.slug)
            second.connections.append(first.slug)
    for document in documents:
        document.connections.sort()


def _yaml_string(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def _card_content(document: SourceDocument) -> str:
    status = "validado" if not document.findings else "revisar"
    frontmatter = [
        "---",
        f"data_criacao: {date.today().isoformat()}",
        f"categoria: {_yaml_string(document.category)}",
        "tags: [" + ", ".join(_yaml_string(tag) for tag in document.tags) + "]",
        f"status: {status}",
        f"origem: {_yaml_string(document.relative_path)}",
        "---",
    ]
    findings = (
        "\n".join(
            f"- **{finding.severity.upper()}** ({finding.rule}, linha "
            f"{finding.line}): {finding.message}"
            for finding in document.findings
        )
        if document.findings
        else "Nenhum padrão de risco conhecido foi identificado pela análise estática."
    )
    sections = _specification_sections(document.text)
    specification = (
        "\n".join(f"- Linha {line}: {excerpt}" for excerpt, line in sections)
        if sections
        else "Nenhuma seção técnica reconhecida automaticamente; consulte o conteúdo de origem."
    )
    connections = (
        "\n".join(f"- [[{slug}]]" for slug in document.connections)
        if document.connections
        else "Nenhuma conexão por tags encontrada."
    )
    fence = "`" * max(3, max((len(match) for match in re.findall(r"`+", document.text)), default=0) + 1)
    return "\n".join(
        [
            *frontmatter,
            "",
            CARD_START,
            "",
            f"# {document.title}",
            "",
            "## Resumo",
            _summary(document.text, document.title),
            "",
            "## Análise de especificação técnica",
            specification,
            "",
            "## Validação de segurança",
            findings,
            "",
            "## Conexões",
            connections,
            "",
            f"## Conteúdo de origem (`{document.relative_path}`)",
            "",
            fence + "text",
            document.text,
            fence,
            CARD_END,
            "",
        ]
    )


def _write_card(wiki_dir: Path, document: SourceDocument) -> Path:
    target = wiki_dir / f"{document.slug}.md"
    if target.exists() and target.is_symlink():
        raise ValueError(f"Destino link simbólico recusado: {target}")
    if target.exists():
        existing = target.read_text(encoding="utf-8")
        if CARD_START not in existing or CARD_END not in existing:
            raise ValueError(f"Recusando sobrescrever nota não gerenciada: {target}")
    resolved_parent = target.parent.resolve()
    if not _inside(resolved_parent, wiki_dir):
        raise ValueError(f"Destino fora de wiki/ recusado: {target}")
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            prefix=".jarvis-card-",
            suffix=".tmp",
            dir=wiki_dir,
            delete=False,
        ) as temporary:
            temporary_path = Path(temporary.name)
            temporary.write(_card_content(document))
        temporary_path.replace(target)
    finally:
        if temporary_path is not None and temporary_path.exists():
            temporary_path.unlink()
    return target


def ingest(raw_path: Path, wiki_path: Path) -> tuple[int, int]:
    raw_dir = _resolve_directory(raw_path, create=True)
    wiki_dir = _resolve_directory(wiki_path, create=True)
    documents: list[SourceDocument] = []
    used_slugs: set[str] = set()
    skipped = 0
    for source in sorted(raw_dir.rglob("*")):
        if not source.is_file() or source.suffix.lower() not in SUPPORTED_SUFFIXES:
            continue
        try:
            documents.append(_make_document(source, raw_dir, used_slugs))
        except ValueError as error:
            print(f"Ignorado: {error}", file=sys.stderr)
            skipped += 1
    _build_graph(documents)
    for document in documents:
        _write_card(wiki_dir, document)
    return len(documents), skipped


def _parse_card(path: Path) -> tuple[dict[str, str], str]:
    content = path.read_text(encoding="utf-8")
    if not content.startswith("---\n"):
        raise ValueError(f"Cartão sem frontmatter YAML: {path.name}")
    frontmatter_end = content.find("\n---\n", 4)
    if frontmatter_end < 0:
        raise ValueError(f"Frontmatter incompleto: {path.name}")
    if CARD_START not in content[frontmatter_end:]:
        raise ValueError(f"Cartão sem marcador esperado: {path.name}")
    metadata: dict[str, str] = {}
    for line in content[4:frontmatter_end].splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            metadata[key.strip()] = value.strip()
    if not {"data_criacao", "categoria", "tags", "status", "origem"}.issubset(metadata):
        raise ValueError(f"Frontmatter incompleto: {path.name}")
    return metadata, content


def _wiki_markdown_files(wiki_dir: Path) -> list[Path]:
    paths: list[Path] = []
    for path in sorted(wiki_dir.glob("*.md")):
        if path.is_symlink():
            raise ValueError(f"Link simbólico recusado em wiki/: {path.name}")
        if path.is_file() and _inside(path.resolve(strict=True), wiki_dir):
            paths.append(path)
    return paths


def validate(wiki_path: Path) -> int:
    wiki_dir = _resolve_directory(wiki_path)
    cards = sorted(
        path
        for path in _wiki_markdown_files(wiki_dir)
        if CARD_START in path.read_text(encoding="utf-8")
    )
    failures = 0
    known = {path.stem for path in cards}
    references: dict[str, set[str]] = {}
    for path in cards:
        try:
            metadata, content = _parse_card(path)
            if metadata["status"] not in {"validado", "revisar"}:
                raise ValueError(f"Status não reconhecido: {path.name}")
            if _has_unredacted_secret(content):
                raise ValueError(f"Possível credencial não removida: {path.name}")
            references[path.stem] = set(re.findall(r"\[\[([a-z0-9-]+)\]\]", content))
            dangling = references[path.stem] - known
            if dangling:
                raise ValueError(
                    f"Links sem destino em {path.name}: {', '.join(sorted(dangling))}"
                )
        except (OSError, UnicodeDecodeError, ValueError) as error:
            print(f"ERRO: {error}", file=sys.stderr)
            failures += 1
    for slug, linked in references.items():
        for target in linked:
            if slug not in references.get(target, set()):
                print(f"ERRO: link não recíproco: {slug} -> {target}", file=sys.stderr)
                failures += 1
    if not failures:
        print(f"Validação concluída: {len(cards)} cartão(ões), sem erros estruturais.")
    return failures


def retrieve(query: str, wiki_path: Path = ROOT / "wiki", limit: int = 5) -> list[str]:
    """Return ranked, local excerpts suitable for grounding an assistant."""
    if limit < 1:
        raise ValueError("O limite de resultados precisa ser maior que zero.")
    wiki_dir = _resolve_directory(wiki_path)
    terms = [_slug(term) for term in re.findall(r"[A-Za-zÀ-ÿ0-9]{2,}", query.lower())]
    if not terms:
        raise ValueError("Informe ao menos um termo de busca.")
    cards: list[tuple[Path, str, str]] = []
    frequencies: Counter[str] = Counter()
    tokenized: dict[str, Counter[str]] = {}
    for path in _wiki_markdown_files(wiki_dir):
        try:
            metadata, content = _parse_card(path)
        except ValueError:
            continue
        body = content.lower()
        tokens = Counter(_slug(token) for token in re.findall(r"[A-Za-zÀ-ÿ0-9]{2,}", body))
        tokenized[path.stem] = tokens
        frequencies.update(set(tokens))
        cards.append((path, metadata.get("origem", ""), body))
    ranked: list[tuple[float, Path, str]] = []
    total = max(len(cards), 1)
    for path, origin, body in cards:
        tokens = tokenized[path.stem]
        score = sum(
            (tokens[term] / (tokens[term] + 1))
            * math.log(1 + total / (1 + frequencies[term]))
            for term in set(terms)
            if tokens[term]
        )
        if score:
            source_content = body.split("## conteúdo de origem", 1)
            preferred_lines = (
                source_content[1].splitlines()[1:] if len(source_content) > 1 else []
            )
            all_lines = preferred_lines + body.splitlines()
            excerpt = next(
                (
                    line.strip()
                    for line in all_lines
                    if line.strip()
                    and not line.lstrip().startswith(("#", "`"))
                    and any(term in _slug(line.lower()) for term in terms)
                ),
                body[:180].replace("\n", " "),
            )
            ranked.append((score, path, f"{origin}: {excerpt[:240]}"))
    ranked.sort(key=lambda item: (-item[0], item[1].name))
    return [
        f"[{path.stem}] (relevância {score:.3f}) — {excerpt}"
        for score, path, excerpt in ranked[:limit]
    ]


def search(wiki_path: Path, query: str, limit: int = 5) -> int:
    results = retrieve(query, wiki_path, limit)
    for result in results:
        print(result)
    if not results:
        print("Nenhum cartão corresponde à consulta.")
    return len(results)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Ingere, valida e pesquisa cartões locais de conhecimento JARVIS."
    )
    parser.add_argument("--raw-dir", type=Path, default=ROOT / "raw")
    parser.add_argument("--wiki-dir", type=Path, default=ROOT / "wiki")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("ingest", help="Curar raw/ para cartões Obsidian em wiki/")
    commands.add_parser("validate", help="Validar cartões, segurança e links recíprocos")
    search_parser = commands.add_parser("search", help="Pesquisar cartões curados localmente")
    search_parser.add_argument("query", help="Texto da consulta")
    search_parser.add_argument("--limit", type=int, default=5)
    return parser


def main(argv: Iterable[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "ingest":
            processed, skipped = ingest(args.raw_dir, args.wiki_dir)
            errors = validate(args.wiki_dir)
            print(f"Ingestão concluída: {processed} arquivo(s), {skipped} ignorado(s).")
            return 1 if errors else 0
        if args.command == "validate":
            return 1 if validate(args.wiki_dir) else 0
        if args.limit < 1:
            raise ValueError("--limit precisa ser maior que zero.")
        search(args.wiki_dir, args.query, args.limit)
        return 0
    except (OSError, ValueError) as error:
        print(f"Erro: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
