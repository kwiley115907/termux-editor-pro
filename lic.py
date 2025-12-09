#!/usr/bin/env python3
# lic.py — offline license verify (ECDSA/secp256k1) + activation storage

from __future__ import annotations
import base64, json, os, hashlib, datetime as dt
from pathlib import Path
from typing import Tuple
from ecdsa import VerifyingKey, SECP256k1, BadSignatureError

APP_ID = "termux_editor_pro"  # config dir name
APP_DIR = Path(os.getenv("XDG_CONFIG_HOME", Path.home()/".config")) / APP_ID
APP_DIR.mkdir(parents=True, exist_ok=True)
LICENSE_FILE = APP_DIR / "license.json"

# <<< paste your PUBLIC key from `license_tool.py gen-keypair` >>>
PUBLIC_KEY_B64 = "PdA/Ma5T2/TK0uHvgWhUQoy99EqcX1SkXbs2iF2851jjmPDRNg27lgvo3No+QWGq+4HHehxWNe7JPPSRM7xzmQ=="

def verify_license_blob(license_blob_b64: str) -> Tuple[bool, str]:
    try:
        raw = base64.b64decode(license_blob_b64)
        doc = json.loads(raw)
        sig_b64 = doc.pop("sig", "")
        if not sig_b64:
            return False, "Missing signature"

        # canonical JSON bytes
        msg = json.dumps(doc, separators=(",", ":"), ensure_ascii=False).encode()
        sig = base64.b64decode(sig_b64)

        vk = VerifyingKey.from_string(base64.b64decode(PUBLIC_KEY_B64), curve=SECP256k1)
        vk.verify(sig, msg, hashfunc=hashlib.sha256)  # raises BadSignatureError if invalid

        # simple policy checks
        if doc.get("tier") != "pro":
            return False, "Not a pro license"
        exp = dt.datetime.fromisoformat(doc["exp"])
        if exp < dt.datetime.utcnow():
            return False, "License expired"

        # persist for future runs
        LICENSE_FILE.write_text(json.dumps({"blob": license_blob_b64}), encoding="utf-8")
        return True, f"Licensed to {doc.get('name')} (exp {doc.get('exp')})"
    except BadSignatureError:
        return False, "Invalid signature"
    except Exception as e:
        return False, f"Invalid license: {e}"

def has_pro() -> bool:
    try:
        saved = json.loads(LICENSE_FILE.read_text(encoding="utf-8"))
        ok, _ = verify_license_blob(saved["blob"])
        return ok
    except Exception:
        return False
