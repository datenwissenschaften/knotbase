import os
import hashlib
import secrets
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from backend.config import JWT_SECRET

def get_encryption_key() -> bytes:
    secret = os.getenv("ENCRYPTION_KEY") or JWT_SECRET
    if os.getenv("ENCRYPTION_KEY"):
        # node version tried hkdfSync then fallback to sha256
        # we can just use sha256 as it was the effective fallback and main logic
        return hashlib.sha256(secret.encode()).digest()
    return hashlib.sha256(secret.encode()).digest()

def encrypt_api_key(plain: str) -> str:
    if not plain:
        return ""
    key = get_encryption_key()
    aesgcm = AESGCM(key)
    iv = secrets.token_bytes(12)
    # encrypt(nonce, data, associated_data)
    # Node's cipher.final() + getAuthTag() corresponds to AESGCM's ciphertext + tag
    # In cryptography, the tag is appended to the ciphertext.
    ct_with_tag = aesgcm.encrypt(iv, plain.encode(), None)
    tag = ct_with_tag[-16:]
    ciphertext = ct_with_tag[:-16]
    return f"{iv.hex()}:{tag.hex()}:{ciphertext.hex()}"

def decrypt_api_key(stored: str) -> str:
    if not stored:
        return ""
    if ":" not in stored:
        return stored
    try:
        parts = stored.split(":")
        if len(parts) != 3:
            return stored
        iv_hex, tag_hex, ct_hex = parts
        key = get_encryption_key()
        aesgcm = AESGCM(key)
        iv = bytes.fromhex(iv_hex)
        tag = bytes.fromhex(tag_hex)
        ct = bytes.fromhex(ct_hex)
        return aesgcm.decrypt(iv, ct + tag, None).decode()
    except Exception:
        return ""
