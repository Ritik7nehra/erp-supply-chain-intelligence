"""One-time Snowflake setup, run by you: makes a key pair and the SQL that lets it in.

No password is typed or stored. The private key stays in ~/.snowflake/scip/,
outside the repository; Snowflake only gets the public half. The SQL creates a
service user that can touch one database and one small warehouse, nothing else.

    python -m pipeline.snowflake_setup
"""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path
from urllib.parse import urlparse

HOME = Path.home() / ".snowflake" / "scip"
KEY_FILE = HOME / "rsa_key.p8"
ACCOUNT_FILE = HOME / "account"
SQL_FILE = HOME / "setup.sql"

USER = "SCIP_LOADER"
ROLE = "SCIP_ROLE"
WAREHOUSE = "SCIP_WH"
DATABASE = "SCIP"
SCHEMA = "ANALYTICS"


def account_identifier(text: str) -> str:
    """Turn what people copy from Snowflake into what the connector wants."""
    value = text.strip().strip("'\"")
    url = urlparse(value if "://" in value else f"https://{value}")
    host = (url.hostname or "").lower()
    if host == "app.snowflake.com":
        parts = [p for p in url.path.split("/") if p]
        if len(parts) < 2:
            raise ValueError("That address has no account in it. Copy it after you have signed in.")
        first, second = parts[0], parts[1]
        # Older addresses are /<region>/<locator>, newer ones /<organisation>/<account>.
        if re.search(r"-.*\d|\.(aws|azure|gcp)$", first):
            return f"{second}.{first}"
        return f"{first}-{second}"
    if host.endswith(".snowflakecomputing.com"):
        return host.removesuffix(".snowflakecomputing.com")
    if re.fullmatch(r"[A-Za-z0-9_]+\.[A-Za-z0-9_]+", value) and value.split(".")[1].lower() not in (
            "aws", "azure", "gcp"):
        return value.replace(".", "-")
    if re.fullmatch(r"[A-Za-z0-9_]+(-[A-Za-z0-9_]+)+(\.[a-z0-9-]+)*|[A-Za-z0-9]+(\.[a-z0-9-]+)+", value):
        return value
    raise ValueError(f"Not an account address or identifier: {value!r}")


def setup_sql(public_key: str) -> str:
    """public_key is the base64 body, without the BEGIN and END lines."""
    if not re.fullmatch(r"[A-Za-z0-9+/=]+", public_key):
        raise ValueError("Public key must be the base64 body only.")
    return f"""-- Paste into a Snowflake SQL worksheet and choose Run All.
USE ROLE ACCOUNTADMIN;

CREATE WAREHOUSE IF NOT EXISTS {WAREHOUSE}
  WAREHOUSE_SIZE = 'XSMALL' AUTO_SUSPEND = 60 AUTO_RESUME = TRUE
  INITIALLY_SUSPENDED = TRUE STATEMENT_TIMEOUT_IN_SECONDS = 1800;
CREATE DATABASE IF NOT EXISTS {DATABASE};
CREATE ROLE IF NOT EXISTS {ROLE};
GRANT USAGE ON WAREHOUSE {WAREHOUSE} TO ROLE {ROLE};
GRANT ALL PRIVILEGES ON DATABASE {DATABASE} TO ROLE {ROLE};
GRANT ROLE {ROLE} TO ROLE SYSADMIN;  -- so you can see what gets built

CREATE USER IF NOT EXISTS {USER}
  TYPE = SERVICE DEFAULT_ROLE = {ROLE} DEFAULT_WAREHOUSE = {WAREHOUSE};
ALTER USER {USER} SET RSA_PUBLIC_KEY = '{public_key}';
GRANT ROLE {ROLE} TO USER {USER};

-- To remove all of it later:
-- DROP USER {USER}; DROP ROLE {ROLE}; DROP DATABASE {DATABASE}; DROP WAREHOUSE {WAREHOUSE};
"""


def public_key_body(private_pem: bytes) -> str:
    from cryptography.hazmat.primitives import serialization

    key = serialization.load_pem_private_key(private_pem, password=None)
    pem = key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()
    return "".join(line for line in pem.splitlines() if not line.startswith("-----"))


def make_key() -> None:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                            serialization.NoEncryption())
    KEY_FILE.touch(mode=0o600, exist_ok=False)
    KEY_FILE.write_bytes(pem)


def main() -> None:
    HOME.mkdir(parents=True, exist_ok=True)
    HOME.chmod(0o700)
    if not KEY_FILE.exists():
        make_key()
        print(f"Made a new private key in {KEY_FILE}")
    sql = setup_sql(public_key_body(KEY_FILE.read_bytes()))
    SQL_FILE.write_text(sql)

    copied = bool(shutil.which("pbcopy")) and subprocess.run(["pbcopy"], input=sql, text=True).returncode == 0
    print("\n1. In Snowflake, open a new SQL worksheet.")
    print("   Paste (the SQL is on your clipboard) and choose Run All." if copied
          else f"   Paste in the contents of {SQL_FILE} and choose Run All.")
    print("2. Then copy the address from your browser's address bar and paste it below.\n")
    while True:
        try:
            account = account_identifier(input("Snowflake address: "))
            break
        except ValueError as problem:
            print(problem)
    ACCOUNT_FILE.write_text(account + "\n")
    print(f"\nSaved account '{account}'. Now run:  make snowflake")


if __name__ == "__main__":
    main()
