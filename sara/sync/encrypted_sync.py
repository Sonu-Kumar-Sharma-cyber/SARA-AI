"""SARA v7.0 Optional End-to-End Encrypted Mobile Sync (Cloudflare Free-Tier Compatible).

Security guarantees:
- Encrypts task/note payloads with PBKDF2-HMAC-SHA256 key derivation + SHA-256 CTR
  keystream + Encrypt-then-MAC (HMAC-SHA256) using Python stdlib only.
- The relay server (e.g. Cloudflare Worker) never sees plaintext or the pairing key.
- Strict inbound allowlist: remote mobile messages can ONLY add/complete tasks or
  leave notes — they can NEVER trigger PC control, shell commands, or settings edits.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
from dataclasses import dataclass
from typing import Any


ALLOWED_MOBILE_ACTIONS = frozenset({"task.add", "task.complete", "note.add"})


@dataclass(frozen=True)
class EncryptedEnvelope:
    version: int
    salt_b64: str
    nonce_b64: str
    ciphertext_b64: str
    mac_b64: str

    def to_json(self) -> str:
        return json.dumps(
            {
                "v": self.version,
                "salt": self.salt_b64,
                "nonce": self.nonce_b64,
                "ct": self.ciphertext_b64,
                "mac": self.mac_b64,
            },
            separators=(",", ":"),
        )

    @classmethod
    def from_json(cls, raw: str) -> "EncryptedEnvelope":
        d = json.loads(raw)
        return cls(
            version=int(d["v"]),
            salt_b64=d["salt"],
            nonce_b64=d["nonce"],
            ciphertext_b64=d["ct"],
            mac_b64=d["mac"],
        )


def _derive_keys(pairing_secret: str, salt: bytes) -> tuple[bytes, bytes]:
    master = hashlib.pbkdf2_hmac("sha256", pairing_secret.encode("utf-8"), salt, 100_000, dklen=64)
    return master[:32], master[32:]


def _keystream(enc_key: bytes, nonce: bytes, length: int) -> bytes:
    out = bytearray()
    counter = 0
    while len(out) < length:
        block = hashlib.sha256(enc_key + nonce + counter.to_bytes(4, "big")).digest()
        out.extend(block)
        counter += 1
    return bytes(out[:length])


class EncryptedMobileSync:
    """End-to-end authenticated encryption and strict action filter for mobile sync."""

    def __init__(self, pairing_secret: str) -> None:
        if not pairing_secret or len(pairing_secret) < 12:
            raise ValueError("Pairing secret must be at least 12 characters.")
        self._secret = pairing_secret

    def seal(self, payload: dict[str, Any]) -> EncryptedEnvelope:
        salt = secrets.token_bytes(16)
        nonce = secrets.token_bytes(16)
        enc_key, mac_key = _derive_keys(self._secret, salt)
        plain = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        ks = _keystream(enc_key, nonce, len(plain))
        ct = bytes(a ^ b for a, b in zip(plain, ks))
        mac = hmac.new(mac_key, b"sara.sync.v1" + salt + nonce + ct, hashlib.sha256).digest()
        return EncryptedEnvelope(
            version=1,
            salt_b64=base64.b64encode(salt).decode("ascii"),
            nonce_b64=base64.b64encode(nonce).decode("ascii"),
            ciphertext_b64=base64.b64encode(ct).decode("ascii"),
            mac_b64=base64.b64encode(mac).decode("ascii"),
        )

    def open(self, envelope: EncryptedEnvelope) -> dict[str, Any]:
        salt = base64.b64decode(envelope.salt_b64)
        nonce = base64.b64decode(envelope.nonce_b64)
        ct = base64.b64decode(envelope.ciphertext_b64)
        mac = base64.b64decode(envelope.mac_b64)
        enc_key, mac_key = _derive_keys(self._secret, salt)
        expected = hmac.new(mac_key, b"sara.sync.v1" + salt + nonce + ct, hashlib.sha256).digest()
        if not hmac.compare_digest(mac, expected):
            raise ValueError("Encrypted sync envelope failed MAC authentication (tampered or wrong key).")
        ks = _keystream(enc_key, nonce, len(ct))
        plain = bytes(a ^ b for a, b in zip(ct, ks))
        return json.loads(plain.decode("utf-8"))

    def open_and_validate_mobile_command(self, envelope: EncryptedEnvelope) -> dict[str, Any]:
        """Decrypt and enforce strict allowlist so phone can ONLY add/complete tasks or notes."""
        msg = self.open(envelope)
        action = str(msg.get("action", "")).strip().lower()
        if action not in ALLOWED_MOBILE_ACTIONS:
            raise PermissionError(f"Disallowed mobile sync action '{action}'. Phone cannot control PC.")
        return msg
