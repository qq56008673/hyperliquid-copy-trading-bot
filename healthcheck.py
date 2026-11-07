"""Offline deployment preflight. Never connects wallets or sends orders."""
import argparse
import json
import sqlite3
from pathlib import Path
from config import SETTINGS

def check(root='paper_wallets'):
    path = Path(root)
    result = {'mode': 'PAPER', 'risk_parameters_ok': bool(
        SETTINGS.paper and SETTINGS.starting_balance == 1000 and
        SETTINGS.risk_per_trade == 0.01 and SETTINGS.max_leverage == 3 and
        SETTINGS.stop_pct == 0.02 and SETTINGS.daily_loss_limit == 0.03),
        'registry_exists': (path / 'registry.db').is_file(),
        'registered_wallets': 0, 'ledger_files': 0, 'database_errors': []}
    if result['registry_exists']:
        try:
            db = sqlite3.connect(f'file:{(path / "registry.db").resolve()}?mode=ro', uri=True)
            try:
                result['registered_wallets'] = db.execute('SELECT COUNT(*) FROM registry').fetchone()[0]
                if db.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                    result['database_errors'].append('registry integrity check failed')
            finally:
                db.close()
        except sqlite3.Error as exc:
            result['database_errors'].append(f'registry: {exc}')
    for file in path.glob('*.db'):
        if file.name == 'registry.db':
            continue
        result['ledger_files'] += 1
        try:
            db = sqlite3.connect(f'file:{file.resolve()}?mode=ro', uri=True)
            try:
                if db.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                    result['database_errors'].append(f'{file.name}: integrity check failed')
            finally:
                db.close()
        except sqlite3.Error as exc:
            result['database_errors'].append(f'{file.name}: {exc}')
    return result

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', default='paper_wallets')
    args = parser.parse_args()
    report = check(args.root)
    print(json.dumps(report, indent=2, ensure_ascii=False))
    raise SystemExit(0 if report['risk_parameters_ok'] and not report['database_errors'] else 1)
