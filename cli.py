"""Local commands. Updates are reviewed diffs; no automatic rule activation."""
import argparse
from datetime import date
from pathlib import Path
import json, os, shutil, subprocess, sys
from api.rules import load_pack, ROOT, PACKS
from api.vault import MAGIC


def rule_diff(old,new):
    changes=[]
    for key in sorted(set(old['rules'])|set(new['rules'])):
        before=old['rules'].get(key); after=new['rules'].get(key)
        if before!=after:
            changes.append({'rule_id':key,'before':before,'after':after,'review_status':'pending'})
    return {'from':old['manifest']['id'],'to':new['manifest']['id'],'changes':changes,'activated':False}


def run_update(args):
    before,after=load_pack(args.old),load_pack(args.new)
    report=rule_diff(before,after)
    encoded=json.dumps(report,indent=2,ensure_ascii=False)
    if args.output: Path(args.output).write_text(encoded,encoding='utf-8'); print(f'{len(report["changes"])} changes written to {args.output}')
    else: print(encoded)
    print('Running complete suite, including both period packs. No pack will be marked verified.')
    outcome=subprocess.run([sys.executable,'-m','pytest','-q'],cwd=ROOT)
    return outcome.returncode


def update_main():
    parser=argparse.ArgumentParser(description='Show a structured rules diff and run the full test suite.')
    parser.add_argument('old',choices=PACKS); parser.add_argument('new',choices=PACKS); parser.add_argument('--output')
    return run_update(parser.parse_args())


def rules_update_cmd(args):
    from api import rules_update as ru
    if args.action in ('undo','history'):
        if args.action=='history':
            for e in ru.history(args.target): print(e['applied_at'],e['action'],'-',e['title'])
            return 0
        print('Undid:',ru.undo(args.target)['undone']); return 0
    update=ru.RulesUpdate(**json.loads(Path(args.target).read_text(encoding='utf-8')))
    pv=ru.preview(update)
    official='' if pv['official_source'] else '  (NOT an official site)'
    print(pv['title'])
    print(f"Pack {pv['pack']} - source {pv['source_url']}{official}")
    print()
    for c in pv['changes']: print(f"  {c['id']}: {json.dumps(c['before'])}  ->  {json.dumps(c['after'])}")
    for w in pv['warnings']+pv['errors']: print('  !',w)
    print()
    print(f"Golden cases: {len(pv['golden_changed'])} of {pv['golden_cases']} change their tax.")
    for g in pv['golden_changed']: print(f"  {g['case']}: new regime {g['new_before']} -> {g['new_after']}, old regime {g['old_before']} -> {g['old_after']}")
    if args.action=='preview' or not pv['can_apply']: return 0 if pv['can_apply'] else 1
    if not args.yes and input('Type APPLY to change the rules: ')!='APPLY': print('Cancelled.'); return 1
    out=ru.apply(update); print('Applied. Pack version',out['version'],'- backup',out['backup']); return 0


def main():
    parser=argparse.ArgumentParser(description='TaxoraX — private, local income-tax workspace')
    sub=parser.add_subparsers(dest='command',required=True)
    run=sub.add_parser('run'); run.add_argument('--port',type=int,default=8765)
    backup=sub.add_parser('backup'); backup.add_argument('--out',required=True)
    restore=sub.add_parser('restore'); restore.add_argument('source')
    sub.add_parser('wipe')
    update=sub.add_parser('update-rules'); update.add_argument('old',choices=PACKS); update.add_argument('new',choices=PACKS); update.add_argument('--output')
    sub.add_parser('test')
    ny=sub.add_parser('rules-new-year',help='Start the next year rules pack by copying an existing one')
    ny.add_argument('source',help='existing pack, for example ty2026-27')
    ny.add_argument('target',help='new pack, for example ty2027-28')
    ins=sub.add_parser('inspect-document',help='Save a redacted layout of a Form 16 / AIS PDF (no personal identifiers) to help support a new layout')
    ins.add_argument('pdf'); ins.add_argument('--out',default='document-layout.txt')
    ap=sub.add_parser('rules-approve',help='Record a human review: mark rules verified (and approve the pack when all are)')
    ap.add_argument('pack'); ap.add_argument('--reviewer',required=True); ap.add_argument('--evidence',required=True)
    ap.add_argument('--rules',help='comma-separated rule ids (default: every unverified rule)')
    ru=sub.add_parser('rules-update',help='Preview, apply or undo a government rules update file')
    ru.add_argument('action',choices=['preview','apply','undo','history'])
    ru.add_argument('target',help='update .json file (preview/apply) or pack id such as ay2026-27 (undo/history)')
    ru.add_argument('--yes',action='store_true',help='apply without asking for confirmation')
    args=parser.parse_args()
    vault=Path(os.environ.get('ITR_VAULT_PATH',str(ROOT/'data'/'local.vault'))).resolve()
    if args.command=='run':
        import uvicorn
        uvicorn.run('api.app:app',host='127.0.0.1',port=args.port,access_log=False,log_level='warning')
    elif args.command=='test':
        return subprocess.run([sys.executable,'-m','pytest','-q'],cwd=ROOT).returncode
    elif args.command=='update-rules': return run_update(args)
    elif args.command=='rules-update': return rules_update_cmd(args)
    elif args.command=='inspect-document':
        import getpass
        from parsers.tax_documents import read_lines, redacted_layout, ParseFailure
        body=Path(args.pdf).read_bytes()
        try: lines=read_lines(body,'')
        except ParseFailure:
            password=getpass.getpass('PDF password (not shown, not saved): ')
            lines=read_lines(body,password); password=''
        out=Path(args.out).resolve()
        out.write_text(chr(10).join(redacted_layout(lines))+chr(10),encoding='utf-8')
        print(f'Saved a redacted layout ({len(lines)} lines) to {out}')
        print('Open it and check you are happy to share it: names, PAN, TAN, account numbers, address and contact details are removed.')
        return 0
    elif args.command=='rules-approve':
        from api.rules_update import approve
        ids=[x.strip() for x in args.rules.split(',')] if args.rules else None
        out=approve(args.pack,args.reviewer,args.evidence,ids)
        print('Verified:',', '.join(out['verified_rules']) or 'nothing new'); print('Pack status:',out['pack_status']); return 0
    elif args.command=='rules-new-year':
        from api.new_year import new_year
        out=new_year(args.source,args.target)
        print(f"Created {out['period']} ({out['income_start']} to {out['income_end']}) in {out['folder']}")
        print(f"{out['rules']} rules copied and marked unverified. Moved forward:")
        for k,v in out['shifted'].items(): print(f'  {k}: {v}')
        print('Golden cases copied for re-derivation.' if out['golden_copied'] else 'No golden cases copied.')
        print('Next: apply the Finance Act changes with `cli.py rules-update preview/apply <file>` and review every rule.')
        return 0
    elif args.command=='backup':
        dest=Path(args.out).resolve()
        if dest==vault or dest.exists(): parser.error('Backup destination must be a new, different file.')
        if not vault.exists(): parser.error('No vault exists.')
        dest.parent.mkdir(parents=True,exist_ok=True)
        # Saving is atomic in the app; the copied snapshot is always encrypted.
        with dest.open('xb') as stream: stream.write(vault.read_bytes())
        print('Encrypted backup written:',dest)
    elif args.command=='restore':
        source=Path(args.source).resolve()
        if vault.exists(): parser.error('Refusing to overwrite an existing vault. Choose a fresh ITR_VAULT_PATH.')
        raw=source.read_bytes()
        if not raw.startswith(MAGIC): parser.error('Not a TaxoraX encrypted backup.')
        vault.parent.mkdir(parents=True,exist_ok=True)
        with vault.open('xb') as stream: stream.write(raw)
        print('Encrypted vault restored. Unlock with its original passphrase.')
    elif args.command=='wipe':
        print('Stop the server first. This deletes only:',vault)
        if input('Type WIPE VAULT to continue: ')!='WIPE VAULT': print('Cancelled.'); return 1
        if vault.exists(): vault.unlink()
        print('Encrypted local vault deleted. Backups, exports and filesystem snapshots are unaffected.')
    return 0


if __name__=='__main__': raise SystemExit(main())

