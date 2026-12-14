from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
import secrets


@dataclass
class PqcEnvelope:
    algorithm: str
    key_id: str
    created_at: str
    nonce_hex: str
    payload_sha3_256: str
    mac_sha3_256: str
    pq_kem_tag_shake256: str

    def to_dict(self) -> dict:
        return asdict(self)


def generate_pq_seed(nbytes: int = 32) -> bytes:
    return secrets.token_bytes(max(16, int(nbytes)))


def derive_subkeys(master_key: bytes, context: str = "jarvis-pqc-v1") -> tuple[bytes, bytes]:
    # Derivacao de subchaves via SHAKE256 (XOF resistente a extensao de comprimento)
    shake = hashlib.shake_256()
    shake.update(b"PQC-KDF|" + context.encode("utf-8") + b"|" + master_key)
    mac_key = shake.digest(32)
    kem_tag_key = shake.digest(32)
    return mac_key, kem_tag_key


def sign_artifact(
    data: bytes | str,
    master_key: bytes,
    *,
    key_id: str = "pqc-local-k1",
    context: str = "jarvis-artifact",
) -> PqcEnvelope:
    raw = data.encode("utf-8") if isinstance(data, str) else bytes(data)
    nonce = secrets.token_bytes(16)
    mac_key, kem_tag_key = derive_subkeys(master_key, context=context)

    payload_digest = hashlib.sha3_256(raw).hexdigest()
    msg_to_auth = nonce + b"|" + payload_digest.encode("ascii") + b"|" + context.encode("utf-8")
    mac_hex = hmac.new(mac_key, msg_to_auth, hashlib.sha3_256).hexdigest()

    shake = hashlib.shake_256()
    shake.update(kem_tag_key + b"|" + nonce + b"|" + payload_digest.encode("ascii"))
    pq_tag_hex = shake.hexdigest(32)

    return PqcEnvelope(
        algorithm="SHA3-256-HMAC+SHAKE256-LATTICE-SIM",
        key_id=key_id,
        created_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        nonce_hex=nonce.hex(),
        payload_sha3_256=payload_digest,
        mac_sha3_256=mac_hex,
        pq_kem_tag_shake256=pq_tag_hex,
    )


def verify_artifact(
    data: bytes | str,
    envelope: PqcEnvelope | dict,
    master_key: bytes,
    *,
    context: str = "jarvis-artifact",
) -> tuple[bool, str]:
    env_dict = envelope.to_dict() if isinstance(envelope, PqcEnvelope) else dict(envelope)
    raw = data.encode("utf-8") if isinstance(data, str) else bytes(data)

    expected_digest = hashlib.sha3_256(raw).hexdigest()
    if not hmac.compare_digest(expected_digest, str(env_dict.get("payload_sha3_256", ""))):
        return False, "Hash SHA3-256 do payload nao confere."

    try:
        nonce = bytes.fromhex(str(env_dict.get("nonce_hex", "")))
    except ValueError:
        return False, "Nonce hexadecimal invalido."

    mac_key, kem_tag_key = derive_subkeys(master_key, context=context)
    msg_to_auth = nonce + b"|" + expected_digest.encode("ascii") + b"|" + context.encode("utf-8")
    expected_mac = hmac.new(mac_key, msg_to_auth, hashlib.sha3_256).hexdigest()
    if not hmac.compare_digest(expected_mac, str(env_dict.get("mac_sha3_256", ""))):
        return False, "Autenticacao MAC SHA3-256 falhou."

    shake = hashlib.shake_256()
    shake.update(kem_tag_key + b"|" + nonce + b"|" + expected_digest.encode("ascii"))
    expected_pq_tag = shake.hexdigest(32)
    if not hmac.compare_digest(expected_pq_tag, str(env_dict.get("pq_kem_tag_shake256", ""))):
        return False, "Tag SHAKE256 falhou."

    return True, "Integridade e autenticidade verificadas."


def get_master_key_from_env(env_var: str = "JARVIS_PQC_KEY_HEX") -> bytes:
    hex_val = os.getenv(env_var, "").strip()
    if hex_val:
        try:
            b = bytes.fromhex(hex_val)
            if len(b) >= 16:
                return b
        except ValueError:
            pass
    return hashlib.sha3_256(b"jarvis-local-default-seed").digest()


def envelope_to_json(envelope: PqcEnvelope) -> str:
    return json.dumps(envelope.to_dict(), ensure_ascii=False, indent=2)
