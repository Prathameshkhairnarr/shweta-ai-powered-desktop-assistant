"""Generate one invitation offline; never prints or reads provider credentials."""
import argparse
import hashlib
import json
import secrets


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('user_id')
    args = parser.parse_args()
    token = secrets.token_urlsafe(32)
    print('Give this token only to the intended tester:')
    print(token)
    print('Merge this hash into server SHWETA_BETA_TOKEN_HASHES:')
    print(json.dumps({args.user_id: hashlib.sha256(token.encode()).hexdigest()}))


if __name__ == '__main__':
    main()
