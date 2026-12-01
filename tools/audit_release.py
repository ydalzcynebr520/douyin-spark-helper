"""发布前审计：确认便携包/发行目录不含个人数据与邮箱凭据。

用法：
    python tools\\audit_release.py dist\\续火花助手
    python tools\\audit_release.py dist\\续火花助手-便携版.zip
"""

import argparse
import re
import sys
import zipfile
from pathlib import Path

EMAIL_RE = re.compile(rb"[A-Za-z0-9._%+-]+@qq\.com", re.I)
SMTP_USER_RE = re.compile(rb"smtp_user\s*=\s*[\"'][^\"']+", re.I)
SMTP_RE = re.compile(rb"smtp_password\s*=\s*[\"'][^\"']+", re.I)
OBFUSCATE_RE = re.compile(rb"obfuscate\(\s*[\"'][A-Za-z0-9]{8,}", re.I)
TEXT_SUFFIXES = (".py", ".md", ".txt", ".bat", ".html", ".js", ".css",
                 ".json", ".toml", ".yml", ".yaml", ".ini", ".cfg")


def _entries(target: Path):
    if target.is_file() and target.suffix.lower() == ".zip":
        with zipfile.ZipFile(target) as z:
            for name in z.namelist():
                if name.endswith("/"):
                    continue
                yield name, z.read(name)
    elif target.is_dir():
        for p in sorted(target.rglob("*")):
            if p.is_file():
                yield p.relative_to(target).as_posix(), p.read_bytes()
    else:
        raise SystemExit(f"路径不存在或不是目录/zip：{target}")


def _package_rel(name: str) -> str:
    parts = name.split("/")
    return "/".join(parts[1:]) if len(parts) > 1 else name


def audit(target: Path) -> int:
    problems = []
    checked = 0
    for name, data in _entries(target):
        checked += 1
        rel = _package_rel(name)
        low = rel.lower()
        # data/ 下只要出现文件就说明把运行数据打进去了
        if low.startswith("data/") or "/data/" in low:
            problems.append((name, "运行数据文件"))
            continue
        if low.endswith("secret.key") or low.endswith((".db", ".db-wal", ".db-shm", ".sqlite", ".sqlite3")):
            problems.append((name, "数据库/密钥文件"))
            continue
        if low.endswith(".log"):
            problems.append((name, "日志文件"))
            continue
        if low.endswith(TEXT_SUFFIXES):
            for m in EMAIL_RE.finditer(data):
                value = m.group(0).decode("utf-8", "ignore")
                if value.lower() != "xxx@qq.com":
                    problems.append((name, f"疑似真实 QQ 邮箱 {value}"))
                    break
            if SMTP_USER_RE.search(data):
                problems.append((name, "疑似非空 smtp_user 默认值"))
            if SMTP_RE.search(data):
                problems.append((name, "疑似非空 smtp_password 默认值"))
            if OBFUSCATE_RE.search(data):
                problems.append((name, "疑似硬编码混淆授权码"))

    print(f"审计目标：{target}")
    print(f"扫描文件：{checked}")
    if problems:
        print(f"发现问题：{len(problems)}")
        for name, reason in problems[:30]:
            print(f"  - {name}：{reason}")
        return 1
    print("审计通过：未发现 data 文件、数据库、secret.key、日志或硬编码邮箱凭据。")
    return 0


def main():
    ap = argparse.ArgumentParser(description="审计便携包是否包含私密数据")
    ap.add_argument("target", nargs="?", default="dist/续火花助手-便携版.zip")
    args = ap.parse_args()
    sys.exit(audit(Path(args.target)))


if __name__ == "__main__":
    main()
