#!/usr/bin/env python
"""Целевой аудит реестра конвертов API.

Проверяет, совпадает ли форма ответа бэкенда с записью в ENVELOPE_MAP на
фронтенде. Класс ошибок, найденный в World Development и World Explorer:
маршрут отдаёт конверт {ok, data}, но не внесён в реестр — фронтенд
получает сырой конверт вместо данных, без единой ошибки в консоли.

Использование::

    python scripts/envelope_audit.py            # перечень дефектов
    python scripts/envelope_audit.py --live     # + живое подтверждение (GET)

Скрипт **ничего не исправляет**: он только готовит перечень.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.error
import urllib.request
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
BACKEND = "http://127.0.0.1:8642"
PROXY = "http://localhost:3000/api"
FRONT_API = REPO / "arkaim-web" / "src" / "shared" / "api"


# ── реестр конвертов ────────────────────────────────────────────────
def load_registry() -> dict[str, str]:
    text = (FRONT_API / "envelope.ts").read_text(encoding="utf-8")
    return {
        m.group(1): m.group(4)
        for m in re.finditer(r"'((GET|POST|DELETE|PUT|PATCH) ([^']+))':\s*'(\w+)'", text)
    }


# ── контракты фронтенда ────────────────────────────────────────────
def read_literal(src: str, start: int) -> str | None:
    """Читает строковый литерал, начиная с открывающей кавычки."""
    quote = src[start]
    if quote == "'":
        end = src.find("'", start + 1)
        return src[start + 1:end] if end > 0 else None
    if quote != "`":
        return None
    i, depth, out = start + 1, 0, []
    while i < len(src):
        ch = src[i]
        if depth == 0:
            if ch == "`":
                return "".join(out)
            out.append(ch)
            i += 1
            continue
        if src.startswith("${", i):
            depth += 1
            out.append("${")
            i += 2
            continue
        if ch == "}" and depth:
            depth -= 1
        out.append(ch)
        i += 1
    return None


def path_only(literal: str) -> str:
    """Путь без query-части; параметры пути заменены образцом.

    Подстановка верхнего уровня, содержащая '?', — это query (отбрасывается);
    любая другая — параметр пути.
    """
    out: list[str] = []
    i = 0
    while i < len(literal):
        if literal.startswith("${", i):
            depth, j = 1, i + 2
            while j < len(literal) and depth:
                if literal.startswith("${", j):
                    depth += 1
                    j += 2
                    continue
                if literal[j] == "}":
                    depth -= 1
                    j += 1
                    continue
                j += 1
            body = literal[i + 2:j - 1]
            out.append("" if "?" in body else "sample")
            i = j
            continue
        if literal[i] == "?":
            break
        out.append(literal[i])
        i += 1
    return "".join(out)


def load_contract_calls() -> list[tuple[str, str, str]]:
    calls: list[tuple[str, str, str]] = []
    for f in sorted((FRONT_API / "contracts").glob("*.ts")):
        src = f.read_text(encoding="utf-8")
        for m in re.finditer(r"apiCall(?:<.*?>)?\(\s*'(\w+)',\s*", src):
            pos = m.end()
            if pos >= len(src) or src[pos] not in "'`":
                continue
            literal = read_literal(src, pos)
            if literal is None:
                continue
            calls.append((f.name, m.group(1).upper(), path_only(literal)))
    return calls


# ── исходники роутеров ──────────────────────────────────────────────
def router_prefix(text: str) -> str:
    for m in re.finditer(r"APIRouter\(", text):
        depth, i = 1, m.end()
        while i < len(text) and depth:
            if text[i] == "(":
                depth += 1
            elif text[i] == ")":
                depth -= 1
                if depth == 0:
                    break
            i += 1
        found = re.search(r'prefix\s*=\s*"([^"]+)"', text[m.end():i])
        if found:
            return found.group(1)
    return ""


def load_route_meta() -> dict[tuple[str, str], dict]:
    meta: dict[tuple[str, str], dict] = {}
    roots = [REPO / "runtime", REPO / "core" / "CORE"]
    files = [p for root in roots for p in root.rglob("*.py")]
    for src_path in files:
        try:
            text = src_path.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        if "@router." not in text:
            continue
        prefix = router_prefix(text)
        lines = text.splitlines()
        for i, ln in enumerate(lines):
            m = re.search(r'@router\.(get|post|delete|put|patch)\(\s*"([^"]*)"', ln)
            if not m:
                continue
            method, raw = m.group(1).upper(), m.group(2)
            body = []
            for j in range(i + 1, min(i + 200, len(lines))):
                if re.match(r"^@router\.", lines[j]):
                    break
                body.append(lines[j])
            chunk = "\n".join(body)
            has_ok = bool(re.search(r'"ok"\s*:\s*True', chunk))
            has_data = '"data"' in chunk
            roles = re.findall(r"require_role\(([^)]*)\)", chunk)
            meta[(method, (prefix + raw).replace("//", "/"))] = {
                "enveloped": has_ok and has_data,
                "ok_without_data": has_ok and not has_data,
                "role": roles[0].strip() if roles else "",
                "file": str(src_path.relative_to(REPO)).replace("\\", "/"),
                "line": i + 1,
            }
    return meta


# ── OpenAPI ─────────────────────────────────────────────────────────
def load_openapi() -> dict[tuple[str, str], dict]:
    with urllib.request.urlopen(f"{BACKEND}/openapi.json", timeout=120) as r:
        spec = json.loads(r.read().decode("utf-8"))
    routes: dict[tuple[str, str], dict] = {}
    for path, ops in spec.get("paths", {}).items():
        for method, op in ops.items():
            if method.upper() in ("GET", "POST", "PUT", "PATCH", "DELETE"):
                routes[(method.upper(), path)] = op
    return routes


# ── живое подтверждение ─────────────────────────────────────────────
def login() -> str:
    body = json.dumps({
        "telegram_user_id": "envelope-audit",
        "username": "envelope_audit",
        "display_name": "Envelope Audit",
        "role": "editor",
    }).encode("utf-8")
    req = urllib.request.Request(
        f"{BACKEND}/auth/dev/generate-token", data=body,
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=60) as r:
        data = json.loads(r.read().decode("utf-8"))
    req = urllib.request.Request(
        f"{BACKEND}/auth/telegram/login",
        data=json.dumps({"token": data["token"]}).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.headers.get("set-cookie").split(";")[0]


def probe(path: str, cookie: str) -> tuple[int, str]:
    req = urllib.request.Request(PROXY + path)
    req.add_header("Cookie", cookie)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, r.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", errors="replace")
    except Exception as exc:
        return 0, str(exc)


def live_shape(status: int, body: str) -> str:
    if status == 0:
        return "недоступен"
    try:
        parsed = json.loads(body)
    except Exception:
        return f"не JSON ({status})"
    if isinstance(parsed, dict) and parsed.get("ok") is True and "data" in parsed:
        return "enveloped"
    if isinstance(parsed, dict) and parsed.get("ok") is True:
        return "ok_без_data"
    if isinstance(parsed, dict) and parsed.get("ok") is False:
        return "ошибка прав"
    if isinstance(parsed, dict) and "detail" in parsed:
        return f"ошибка {status}"
    return "direct"


# ── сопоставление ───────────────────────────────────────────────────
def path_pattern(p: str) -> re.Pattern:
    segs = ["[^/]+" if s.startswith("{") else re.escape(s) for s in p.split("/")]
    return re.compile("^" + "/".join(segs) + "$")


def registry_lookup(registry: dict[str, str], method: str, path: str) -> tuple[str, str]:
    key = f"{method} {path}"
    if key in registry:
        return registry[key], key
    for k, v in registry.items():
        m2, p2 = k.split(" ", 1)
        if m2 == method and "{" in p2 and path_pattern(p2).match(path):
            return v, k
    return "НЕТ В КАРТЕ", ""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="подтверждать форму живым запросом")
    args = parser.parse_args()

    registry = load_registry()
    calls = load_contract_calls()
    routes = load_openapi()
    route_meta = load_route_meta()

    print("=" * 92)
    print("АУДИТ РЕЕСТРА КОНВЕРТОВ")
    print("=" * 92)
    print(f"  маршрутов в OpenAPI: {len(routes)}")
    print(f"  записей в реестре: {len(registry)}")
    print(f"  вызовов в контрактах: {len(calls)}")
    print()

    cookie = login() if args.live else None

    mismatch: list[tuple] = []
    missing: list[tuple] = []
    no_route: list[tuple] = []
    ok_count = 0

    for fname, method, path in calls:
        backend_path = next(
            (p for (m, p) in routes if m == method and path_pattern(p).match(path)),
            None,
        )
        if backend_path is None:
            no_route.append((fname, method, path))
            continue
        info = next(
            (
                (p, route_meta[(m, p)])
                for (m, p), entry in route_meta.items()
                if m == method and p and backend_path.endswith(p)
            ),
            (None, None),
        )
        src_path, src_meta = info
        if src_meta is None:
            continue
        shape = (
            "enveloped" if src_meta["enveloped"]
            else "ok_без_data" if src_meta["ok_without_data"]
            else "direct"
        )
        reg, reg_key = registry_lookup(registry, method, path)
        if args.live and method == "GET":
            status, body = probe(path, cookie)
            live = live_shape(status, body)
            if live in ("enveloped", "direct", "ok_без_data"):
                shape = live
        if reg == "НЕТ В КАРТЕ":
            missing.append((fname, method, path, backend_path, shape, src_meta))
            continue
        expected = "enveloped" if shape == "enveloped" else "direct"
        if reg != expected:
            mismatch.append((fname, method, path, backend_path, shape, reg, reg_key, src_meta))
        else:
            ok_count += 1

    print(f"--- СООТВЕТСТВИЕ ФОРМЫ ОТВЕТА И РЕЕСТРА ---")
    print(f"  соответствуют: {ok_count}")
    print(f"  расхождение: {len(mismatch)}")
    for fname, method, path, bp, shape, reg, key, sm in mismatch:
        print(f"    {method} {path}")
        print(f"      маршрут: {bp} | фактически: {shape} | в реестре: {reg}")
        print(f"      исходник: {sm['file']}:{sm['line']} | роль: {sm['role'] or '—'}")
    print()
    print(f"--- НЕ ЗАРЕГИСТРИРОВАНЫ В РЕЕСТРЕ ---")
    print(f"  всего: {len(missing)}")
    for fname, method, path, bp, shape, sm in missing:
        flag = "!! ОПАСНО" if shape == "enveloped" else "   безопасно"
        print(f"  {flag} {method} {path}")
        print(f"      маршрут: {bp} | фактически: {shape}")
        print(f"      исходник: {sm['file']}:{sm['line']} | роль: {sm['role'] or '—'}")
    print()
    print(f"--- ВЫЗОВЫ БЕЗ МАРШРУТА В BACKEND ---")
    print(f"  всего: {len(no_route)}")
    for fname, method, path in no_route:
        print(f"    {method} {path}  ({fname})")
    print()

    print("=" * 92)
    print("ИТОГ")
    print("=" * 92)
    print(f"  вызовов проверено: {len(calls)}")
    print(f"  соответствуют реестру: {ok_count}")
    print(f"  расхождение формы ответа: {len(mismatch)}")
    print(f"  не зарегистрированы: {len(missing)} (опасных: {sum(1 for m in missing if m[4] == 'enveloped')})")
    print(f"  без маршрута в backend: {len(no_route)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
