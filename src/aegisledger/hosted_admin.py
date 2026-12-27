"""Out-of-band operator provisioning: individual random bearer credentials."""
import argparse
import os
import secrets
from uuid import UUID,uuid4
from .hosted_store import token_digest

def main(argv=None):
    p=argparse.ArgumentParser(description="Provision or revoke individual hosted principals using admin DB access")
    s=p.add_subparsers(dest="command",required=True)
    new=s.add_parser("create");new.add_argument("--tenant",type=UUID,required=True);new.add_argument("--role",choices=["reader","reviewer"],required=True)
    revoke=s.add_parser("revoke");revoke.add_argument("--principal",type=UUID,required=True)
    args=p.parse_args(argv)
    dsn=os.environ.get("AEGIS_ADMIN_DATABASE_URL")
    if not dsn:p.error("AEGIS_ADMIN_DATABASE_URL is required")
    import psycopg
    if args.command=="create":
        token=secrets.token_urlsafe(32);principal=uuid4()
        with psycopg.connect(dsn,connect_timeout=5) as db:
            db.execute("INSERT INTO aegis_tenants(tenant_id) VALUES(%s) ON CONFLICT DO NOTHING",(args.tenant,))
            db.execute("INSERT INTO aegis_principals(principal_id,tenant_id,token_sha256,role) VALUES(%s,%s,%s,%s)",(principal,args.tenant,token_digest(token),args.role))
        # Print once to the authorized operator; never recorded in database as plaintext.
        print("Principal:",principal);print("Individual credential:",token)
    else:
        with psycopg.connect(dsn,connect_timeout=5) as db:
            count=db.execute("UPDATE aegis_principals SET active=false WHERE principal_id=%s",(args.principal,)).rowcount
        print("Revoked principals:",count)
