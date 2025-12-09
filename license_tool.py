#!/usr/bin/env python3
"""
license_tool.py  — pure-Python ECDSA (secp256k1) keygen & license signer

USAGE:
  python license_tool.py gen-keypair
  python license_tool.py sign --name "Alice" --tier pro --exp 2027-12-31 --private-key <PRIVATE_KEY_B64>
"""
import argparse, base64, json, sys, hashlib, datetime as dt
from ecdsa import SigningKey, VerifyingKey, SECP256k1, BadSignatureError

def gen_keypair():
    sk = SigningKey.generate(curve=SECP256k1)
    vk = sk.get_verifying_key()
    # raw key bytes (32B priv, 64B pub). Keep priv secret.
    print("PRIVATE_KEY_B64=" + base64.b64encode(sk.to_string()).decode())
    print("PUBLIC_KEY_B64="  + base64.b64encode(vk.to_string()).decode())
    print("\n!! KEEP PRIVATE_KEY_B64 SECRET. Put PUBLIC_KEY_B64 into lic.py !!")

def sign(name: str, tier: str, exp: str, private_key_b64: str):
    try:
        sk = SigningKey.from_string(base64.b64decode(private_key_b64), curve=SECP256k1)
    except Exception as e:
        print("Invalid PRIVATE_KEY_B64:", e); sys.exit(1)

    # license payload
    doc = {"name": name, "tier": tier, "exp": exp}
    # stable JSON
    msg = json.dumps(doc, separators=(",", ":"), ensure_ascii=False).encode()
    sig = sk.sign(msg, hashfunc=hashlib.sha256)
    blob = {**doc, "sig": base64.b64encode(sig).decode()}
    blob_b64 = base64.b64encode(json.dumps(blob, separators=(",", ":"), ensure_ascii=False).encode()).decode()
    print(blob_b64)

def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("gen-keypair")

    s = sub.add_parser("sign")
    s.add_argument("--name", required=True)
    s.add_argument("--tier", default="pro", choices=["pro"])
    s.add_argument("--exp",  required=True, help="YYYY-MM-DD (UTC)")
    s.add_argument("--private-key", required=True, dest="pk")

    a = p.parse_args()
    if a.cmd == "gen-keypair":
        gen_keypair()
    else:
        try: dt.datetime.fromisoformat(a.exp)
        except Exception: print("exp must be YYYY-MM-DD"); sys.exit(1)
        sign(a.name, a.tier, a.exp, a.pk)

if __name__ == "__main__":
    main()
