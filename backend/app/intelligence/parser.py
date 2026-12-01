"""Syntax-aware source parser using Tree-sitter and Python AST for symbol, dependency, and chunk extraction."""

import ast
from dataclasses import dataclass, field
import hashlib
from pathlib import PurePosixPath
import re

from tree_sitter import Language, Parser
import tree_sitter_javascript
import tree_sitter_python
import tree_sitter_typescript

EXTENSION_LANGUAGES: dict[str, str] = {
    ".py": "python",
    ".ts": "typescript",
    ".tsx": "tsx",
    ".js": "javascript",
    ".jsx": "javascript",
    ".json": "json",
    ".yml": "yaml",
    ".yaml": "yaml",
    ".md": "markdown",
    ".sql": "sql",
    ".html": "html",
    ".css": "css",
    ".scss": "scss",
    ".go": "go",
    ".rs": "rust",
    ".java": "java",
    ".sh": "shell",
    ".toml": "toml",
}

_PY_LANG = Language(tree_sitter_python.language())
_JS_LANG = Language(tree_sitter_javascript.language())
_TS_LANG = Language(tree_sitter_typescript.language_typescript())
_TSX_LANG = Language(tree_sitter_typescript.language_tsx())


@dataclass
class ExtractedChunk:
    chunk_type: str
    symbol_name: str | None
    start_line: int
    end_line: int
    content: str
    content_hash: str
    metadata: dict = field(default_factory=dict)


@dataclass
class ParsedFileResult:
    path: str
    language: str | None
    classification: str
    line_count: int
    content_hash: str
    symbols: list[dict]
    imports: list[str]
    api_routes: list[dict]
    db_models: list[str]
    chunks: list[ExtractedChunk]


def detect_language(path: str) -> str | None:
    posix = PurePosixPath(path)
    if posix.name.lower() == "dockerfile":
        return "dockerfile"
    return EXTENSION_LANGUAGES.get(posix.suffix.lower())


def classify_file(path: str) -> str:
    lower = path.lower()
    name = PurePosixPath(lower).name
    if "test" in lower or name.startswith("test_") or name.endswith((".test.ts", ".test.tsx", ".spec.ts")):
        return "test"
    if "alembic" in lower or "migrations" in lower:
        return "migration"
    if name in {"dockerfile", "docker-compose.yml", "docker-compose.yaml"} or ".github/" in lower:
        return "infra"
    if name.endswith((".md", ".rst", ".txt")):
        return "docs"
    if name.endswith((".json", ".yml", ".yaml", ".toml", ".ini", ".cfg")):
        return "config"
    return "source"


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="replace")).hexdigest()


def parse_source_file(path: str, content: str) -> ParsedFileResult:
    """Parse source code with Tree-sitter / Python AST and extract symbols, imports, routes, models, and chunks."""
    language = detect_language(path)
    classification = classify_file(path)
    lines = content.splitlines()
    line_count = len(lines)
    content_hash = _sha256(content)

    symbols: list[dict] = []
    imports: list[str] = []
    api_routes: list[dict] = []
    db_models: list[str] = []
    chunks: list[ExtractedChunk] = []

    if language == "python":
        symbols, imports, api_routes, db_models = _parse_python(content)
        chunks = _build_symbol_chunks(lines, symbols)
    elif language in {"javascript", "typescript", "tsx"}:
        symbols, imports, api_routes = _parse_js_ts_treesitter(content, language)
        chunks = _build_symbol_chunks(lines, symbols)

    # Always include sliding-window chunks if no symbol chunks were found (e.g. scripts/docs/configs)
    if not chunks and lines:
        chunks = _build_sliding_window_chunks(lines, window=80, overlap=15)

    # Store compact full-file chunk when small enough for instant viewer cache
    if len(content) <= 120_000:
        chunks.append(
            ExtractedChunk(
                chunk_type="file_full",
                symbol_name=PurePosixPath(path).name,
                start_line=1,
                end_line=max(1, line_count),
                content=content,
                content_hash=content_hash,
                metadata={"language": language},
            )
        )

    return ParsedFileResult(
        path=path,
        language=language,
        classification=classification,
        line_count=line_count,
        content_hash=content_hash,
        symbols=symbols,
        imports=sorted(set(imports)),
        api_routes=api_routes,
        db_models=sorted(set(db_models)),
        chunks=chunks,
    )


def _parse_python(content: str) -> tuple[list[dict], list[str], list[dict], list[str]]:
    """Combine Tree-sitter structural spans with Python AST inspection."""
    symbols: list[dict] = []
    imports: list[str] = []
    api_routes: list[dict] = []
    db_models: list[str] = []

    # Tree-sitter parse for resilient span extraction even on partial syntax
    parser = Parser(_PY_LANG)
    tree = parser.parse(content.encode("utf-8"))
    _collect_ts_python_symbols(tree.root_node, content.encode("utf-8"), symbols)

    # Python AST for exact imports, FastAPI decorators, and SQLAlchemy Base models
    try:
        module = ast.parse(content)
    except SyntaxError:
        return symbols, imports, api_routes, db_models

    ast_symbols: list[dict] = []
    for node in ast.walk(module):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.append(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.append(node.module)
        elif isinstance(node, ast.ClassDef):
            bases = [_unparse_safe(b) for b in node.bases]
            if any("Base" in b or "Model" in b for b in bases):
                db_models.append(node.name)
            ast_symbols.append(
                {
                    "kind": "class",
                    "name": node.name,
                    "start_line": node.lineno,
                    "end_line": getattr(node, "end_lineno", node.lineno),
                    "bases": bases,
                }
            )
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            decorators = [_unparse_safe(d) for d in node.decorator_list]
            for dec in decorators:
                match = re.search(r"\.(get|post|put|patch|delete|api_route)\(\s*['\"]([^'\"]+)['\"]", dec)
                if match:
                    api_routes.append(
                        {
                            "method": match.group(1).upper(),
                            "path": match.group(2),
                            "handler": node.name,
                            "line": node.lineno,
                        }
                    )
            ast_symbols.append(
                {
                    "kind": "async_function" if isinstance(node, ast.AsyncFunctionDef) else "function",
                    "name": node.name,
                    "start_line": node.lineno,
                    "end_line": getattr(node, "end_lineno", node.lineno),
                }
            )

    if ast_symbols:
        symbols = sorted(ast_symbols, key=lambda s: s["start_line"])
    return symbols, imports, api_routes, db_models


def _collect_ts_python_symbols(node, src_bytes: bytes, out: list[dict]) -> None:
    if node.type in {"function_definition", "class_definition"}:
        name_node = node.child_by_field_name("name")
        name = src_bytes[name_node.start_byte : name_node.end_byte].decode("utf-8", errors="replace") if name_node else "anonymous"
        out.append(
            {
                "kind": "class" if node.type == "class_definition" else "function",
                "name": name,
                "start_line": node.start_point[0] + 1,
                "end_line": node.end_point[0] + 1,
            }
        )
    for child in node.children:
        _collect_ts_python_symbols(child, src_bytes, out)


def _parse_js_ts_treesitter(content: str, language: str) -> tuple[list[dict], list[str], list[dict]]:
    lang = _JS_LANG if language == "javascript" else (_TSX_LANG if language == "tsx" else _TS_LANG)
    parser = Parser(lang)
    src_bytes = content.encode("utf-8")
    tree = parser.parse(src_bytes)

    symbols: list[dict] = []
    imports: list[str] = []
    api_routes: list[dict] = []

    def walk(node) -> None:
        if node.type in {"function_declaration", "class_declaration", "method_definition"}:
            name_node = node.child_by_field_name("name")
            name = (
                src_bytes[name_node.start_byte : name_node.end_byte].decode("utf-8", errors="replace")
                if name_node
                else "anonymous"
            )
            symbols.append(
                {
                    "kind": node.type.replace("_declaration", "").replace("_definition", ""),
                    "name": name,
                    "start_line": node.start_point[0] + 1,
                    "end_line": node.end_point[0] + 1,
                }
            )
        elif node.type == "import_statement":
            source_node = node.child_by_field_name("source")
            if source_node:
                raw = src_bytes[source_node.start_byte : source_node.end_byte].decode("utf-8", errors="replace")
                imports.append(raw.strip("'\""))
        for child in node.children:
            walk(child)

    walk(tree.root_node)

    # Lightweight regex for Express/Fastify route definitions
    for idx, line in enumerate(content.splitlines(), start=1):
        m = re.search(r"\b(?:app|router)\.(get|post|put|patch|delete)\(\s*['\"]([^'\"]+)['\"]", line)
        if m:
            api_routes.append({"method": m.group(1).upper(), "path": m.group(2), "line": idx})

    return symbols, imports, api_routes


def _build_symbol_chunks(lines: list[str], symbols: list[dict]) -> list[ExtractedChunk]:
    chunks: list[ExtractedChunk] = []
    for sym in symbols:
        start = max(1, int(sym["start_line"]))
        end = min(len(lines), int(sym["end_line"]))
        if end < start:
            continue
        snippet = "\n".join(lines[start - 1 : end])
        if not snippet.strip():
            continue
        chunks.append(
            ExtractedChunk(
                chunk_type=sym["kind"],
                symbol_name=sym["name"],
                start_line=start,
                end_line=end,
                content=snippet,
                content_hash=_sha256(snippet),
                metadata={"symbol": sym},
            )
        )
    return chunks


def _build_sliding_window_chunks(lines: list[str], window: int = 80, overlap: int = 15) -> list[ExtractedChunk]:
    chunks: list[ExtractedChunk] = []
    idx = 0
    total = len(lines)
    while idx < total:
        end_idx = min(total, idx + window)
        snippet = "\n".join(lines[idx:end_idx])
        if snippet.strip():
            chunks.append(
                ExtractedChunk(
                    chunk_type="block",
                    symbol_name=None,
                    start_line=idx + 1,
                    end_line=end_idx,
                    content=snippet,
                    content_hash=_sha256(snippet),
                )
            )
        if end_idx >= total:
            break
        idx += max(1, window - overlap)
    return chunks


def _unparse_safe(node: ast.AST) -> str:
    try:
        return ast.unparse(node)
    except Exception:
        return ""
