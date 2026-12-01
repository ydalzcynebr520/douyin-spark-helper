"""安全工具：pbkdf2 密码哈希、敏感配置混淆。"""

import base64
import hashlib
import secrets

_PBKDF2_ITER = 200_000


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _PBKDF2_ITER)
    return f"pbkdf2${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, salt_hex, dk_hex = stored.split("$")
        if algo != "pbkdf2":
            return False
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), _PBKDF2_ITER)
        return secrets.compare_digest(dk.hex(), dk_hex)
    except Exception:
        return False


def obfuscate(text: str, key: bytes) -> str:
    """轻量混淆（非加密，仅防明文存放），用于 SMTP 授权码等本地配置。"""
    if not text:
        return ""
    data = text.encode("utf-8")
    k = key[:32]
    out = bytes(b ^ k[i % len(k)] for i, b in enumerate(data))
    return "obf:" + base64.urlsafe_b64encode(out).decode("ascii")


def deobfuscate(text: str, key: bytes) -> str:
    if not text:
        return ""
    if not text.startswith("obf:"):
        return text
    try:
        data = base64.urlsafe_b64decode(text[4:])
        k = key[:32]
        out = bytes(b ^ k[i % len(k)] for i, b in enumerate(data))
        return out.decode("utf-8")
    except Exception:
        return ""
