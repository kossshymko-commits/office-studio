#!/usr/bin/env python3
"""Постоянный ключ подписи из секретной фразы.

Ключ не хранится нигде: он каждый раз одинаково выводится из фразы (секрет OS_SIGNING_SEED).
Кто знает фразу — может собрать тот же ключ; без фразы ключ не восстановить.
Вывод: PKCS12-хранилище, его пароль и SHA-256 отпечаток сертификата.
"""
import datetime, hashlib, hmac, os, sys
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import NameOID

SALT = b"office-studio-android/signing/v1"
BITS = 3072

def stream(key: bytes, label: bytes):
    c = 0
    while True:
        yield hmac.new(key, label + c.to_bytes(8, "big"), hashlib.sha512).digest()
        c += 1

def rand_int(gen, bits):
    need = (bits + 7) // 8; buf = b""
    while len(buf) < need: buf += next(gen)
    return int.from_bytes(buf[:need], "big")

SMALL = [p for p in range(3, 2000) if all(p % q for q in range(2, int(p ** 0.5) + 1))]

def is_prime(n, gen):
    if n < 2: return False
    for p in SMALL:
        if n % p == 0: return n == p
    d, s = n - 1, 0
    while d % 2 == 0: d //= 2; s += 1
    for _ in range(40):
        a = 2 + rand_int(gen, n.bit_length()) % (n - 3)
        x = pow(a, d, n)
        if x in (1, n - 1): continue
        for _ in range(s - 1):
            x = pow(x, 2, n)
            if x == n - 1: break
        else: return False
    return True

def prime(gen, bits, e):
    while True:
        n = rand_int(gen, bits) | (3 << (bits - 2)) | 1
        while True:
            if (n - 1) % e and is_prime(n, gen): return n
            n += 2

def main():
    seed = os.environ.get("OS_SIGNING_SEED", "")
    out = sys.argv[1] if len(sys.argv) > 1 else "/tmp/os.jks"
    if len(seed.strip()) < 12:
        sys.exit("фраза слишком короткая (нужно от 12 знаков)")
    master = hashlib.scrypt(seed.strip().encode(), salt=SALT, n=2 ** 15, r=8, p=1, maxmem=2 ** 27, dklen=64)
    e = 65537
    gp, gq = stream(master, b"p"), stream(master, b"q")
    p = prime(gp, BITS // 2, e); q = prime(gq, BITS // 2, e)
    if p < q: p, q = q, p
    n = p * q; phi = (p - 1) * (q - 1); d = pow(e, -1, phi)
    priv = rsa.RSAPrivateNumbers(p, q, d, d % (p - 1), d % (q - 1), pow(q, -1, p),
                                 rsa.RSAPublicNumbers(e, n)).private_key()
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Office Studio"),
                      x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Office Studio"),
                      x509.NameAttribute(NameOID.COUNTRY_NAME, "BY")])
    serial = int.from_bytes(hashlib.sha256(master + b"serial").digest()[:16], "big") >> 1
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(priv.public_key())
            .serial_number(serial)
            .not_valid_before(datetime.datetime(2027, 1, 1, tzinfo=datetime.timezone.utc))
            .not_valid_after(datetime.datetime(2077, 1, 1, tzinfo=datetime.timezone.utc))
            .sign(priv, hashes.SHA256()))
    store_pw = hashlib.sha256(master + b"store").hexdigest()
    data = pkcs12.serialize_key_and_certificates(b"officestudio", priv, cert, None,
                                                 serialization.BestAvailableEncryption(store_pw.encode()))
    open(out, "wb").write(data)
    fp = cert.fingerprint(hashes.SHA256()).hex(":").upper()
    gh = os.environ.get("GITHUB_ENV")
    if gh:
        with open(gh, "a") as f:
            f.write(f"OS_KEYSTORE_PATH={out}\nOS_KEY_ALIAS=officestudio\n")
            f.write(f"OS_KEYSTORE_PASSWORD={store_pw}\nOS_KEY_PASSWORD={store_pw}\n")
        print(f"::add-mask::{store_pw}")
    print("Отпечаток сертификата SHA-256:", fp)

if __name__ == "__main__":
    main()
