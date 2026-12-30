"""Audit the published field records offline, including runner order and source hashes."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
R = HERE / 'results'
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / 'scripts'))
from ablate import analyze
import cli_pair
from holdout_cli import compare, expected
from real_contract import exact, lines
from run_pair import need, sha
from verify_pair import check, summarize
from edits import RECIPES, PROFILE, matrix
import sign_probe


def load(name):
    return cli_pair.parse((R / name).read_bytes())


def validate_edits(report, keys):
    all_cases = report['cases']
    need(set(all_cases) == {k+'-'+kind+'.mkv' for k in keys for kind in RECIPES}, 'edit roster')
    need(report['profile'] == PROFILE, 'edit profile')
    for key in keys:
        for kind,(frames, width, label, code) in RECIPES.items():
            row = all_cases[key+'-'+kind+'.mkv']
            delta = width*80/(160*255)
            change = delta if frames else 0
            end = delta if 59 in frames else 0
            second = delta if len(frames)>1 else 0
            need(row['id']==key and row['recipe']==kind and
                 row['expected'] is row['cli'] is row['two'] is label and row['error']==code, kind)
            need(row['peak'] is (change >= .05 and end <= .015) and
                 row['five'] is (bool(set(frames) & {0,14,29,44,59}) and
                                 change >= .05 and end <= .015), 'edit predictions')
            for measure, value in [('motion',change),('seam',end),('second',second)]:
                need(abs(row[measure]-value) <= 1e-12, 'edit '+measure)
    for k in ('five','peak','two','cli'):
        need(exact(report['summary'][k],matrix(all_cases.values(),k)), 'edit rates')


def verify(folder):
    timings, cells = check(R/'kernel.jsonl',folder,True)
    need(exact(summarize(timings,cells),load('summary.json')), 'kernel statistics')
    verify_args = argparse.Namespace(inputs=None,sources=True,report=R/'cli.json')
    cli_pair.verify(verify_args)
    baseline = (R/'results.jsonl').read_bytes()
    data = load('check.json')
    oracle = load('oracle.json')
    need(sha(baseline)==load('cli.json')['inputs']['jsonl_lf_sha256'] and
         sha((R/'profile.json').read_bytes())==load('cli.json')['inputs']['profile_sha256'],
         'baseline identity')
    need(data['count']==17 and data['replayed']==17 and data['native_exit']==2 and
         not data['mismatches'] and exact(data['profile'], load('profile.json')), 'originals')
    need(data['oracle_sha256']==sha((R/'oracle.json').read_bytes()), 'oracle identity')
    for name, row, case in zip(sorted(oracle),lines(baseline),data['cases'],strict=True):
        ref = oracle[name]
        need(ref['sha256']==cli_pair.manifest()[name]['sha256'] and row['file']==name, name)
        recomputed = compare(name,ref,expected(ref,data['profile'])[0],row)
        need(exact(recomputed,case) and not any(case[k] for k in
             ['missing','unexpected','score_diffs']), 'measurements '+name)
    for code, value in data['by_rule'].items():
        count = sum(case['actual']['errors'].count(code) for case in data['cases'])
        need(count==value['expected']==value['actual'] and not value['missing'] and
             not value['unexpected'], 'rules '+code)
    need(exact(analyze(R/'check.json'),load('ablation.json')), 'ablation')
    validate_edits(load('edits.json'),timings['inputs'])
    probe = load('sign.json')
    need(probe['host'] == timings['host'] and probe['cc'] == timings['cc'], 'probe environment')
    sign_probe.verify(probe)
    print('Verified 17 source records, 119 edits, 1140 benchmark processes and 11 CLI pairs')
    print('Verified 510 separate post-hoc implementation probes')


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--folder',type=Path,help='also recompute witnesses from the original raw inputs')
    verify(cli.parse_args().folder)
