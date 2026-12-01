"""Controlled privacy maintenance. Run from the project root."""
import argparse
import os
from app.store import transaction, encrypt_existing, purge_expired
from dotenv import load_dotenv

load_dotenv()

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=('encrypt-existing', 'purge-expired'))
    parser.add_argument('--days', type=int, default=int(os.getenv('DATA_RETENTION_DAYS', '30')))
    args = parser.parse_args()
    if args.action == 'purge-expired' and not 1 <= args.days <= 3650:
        raise SystemExit('--days must be between 1 and 3650')
    with transaction() as db:
        count = encrypt_existing(db) if args.action == 'encrypt-existing' else purge_expired(db, args.days)
    print(f'{args.action}: {count} record(s) changed')


if __name__ == '__main__':
    main()
