"""Strict directory-discovery test. Requires actual symlink privileges, including on Windows."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile


def require(ok, label):
    if not ok:
        raise AssertionError(label)


def check(exe, root, log):
    def run(*args, code=0):
        p = subprocess.run([exe, *args], cwd=root, stdin=subprocess.DEVNULL,
                           capture_output=True, timeout=60)
        log['last_cli_exit'] = p.returncode
        require(p.returncode == code, 'exit_code')
        return p

    def link(path, target, directory=False, live=True):
        relative = os.path.relpath(target, path.parent)
        path.symlink_to(relative, target_is_directory=directory)
        info = path.lstat()
        require(stat.S_ISLNK(info.st_mode) and path.is_symlink(), 'not_symlink')
        if os.name == 'nt':
            attrs = info.st_file_attributes
            log['reparse_tag'] = f'0x{info.st_reparse_tag:08X}'
            require(attrs & stat.FILE_ATTRIBUTE_REPARSE_POINT and
                    info.st_reparse_tag == 0xA000000C, 'not_windows_symlink')
            require(bool(attrs & stat.FILE_ATTRIBUTE_DIRECTORY) == directory, 'link_kind')
        require(path.readlink() == Path(relative), 'readlink')
        if live:
            require(path.samefile(target) and path.is_dir() == directory and
                    path.is_file() != directory, 'target_kind')
            child = 'loop.mp4' if directory else ''
            require((path / child).read_bytes() == (target / child).read_bytes(), 'target_read')
            key = 'dir_links' if directory else 'file_links'
            log[key] = log.get(key, 0) + 1

    def rows(raw):
        return [json.loads(line) for line in raw.splitlines()]

    log['binary_sha256'] = hashlib.sha256(exe.read_bytes()).hexdigest()
    log['stage'] = 'demo'
    run('--demo')
    demo, = root.glob('FrameGate-demo-*')
    profile = demo / 'demo.json'
    mixed, only = root / '混合 videos', root / '仅 链接'
    for folder in (mixed, only):
        folder.mkdir()
        log['stage'] = 'file_symlink'
        link(folder / '文件 别名.mp4', demo / 'still.mp4')
        log['stage'] = 'directory_symlink'
        link(folder / '目录 别名.MP4', demo, directory=True)
    log['stage'] = 'broken_symlinks'
    missing, cyclic = mixed / '失效 链接.mov', mixed / '循环 链接.mp4'
    link(missing, root / 'absent.mp4', live=False)
    link(cyclic, cyclic, live=False)
    require(not missing.exists(), 'missing_target')
    require(cyclic.parent / cyclic.readlink() == cyclic, 'cyclic_target')
    log['dangling'] = log['self_link'] = True

    log['stage'] = 'links_only'
    dest = root / 'empty'
    rejected = run('--out', dest, '--manifest', '--evidence', dest / 'proof.jsonl',
                   profile, only, code=1)
    require(not rejected.stdout and b'No supported videos in directory' in rejected.stderr
            and not dest.exists() and not dest.with_suffix('.inputs.local.jsonl').exists(),
            'links_only_output')
    log['links_only_exit'] = rejected.returncode

    log['stage'] = 'mixed'
    real = mixed / '正常 视频.mp4'
    shutil.copyfile(demo / 'loop.mp4', real)
    require(stat.S_ISREG(real.lstat().st_mode) and not real.is_symlink(), 'control_kind')
    output = root / '检查 结果'
    proof = output / 'proof.jsonl'
    report = run('--out', output, '--manifest', '--evidence', proof, profile, mixed)
    require(report.stdout == (output / 'report.txt').read_bytes() and
            real.name.encode() in report.stdout, 'summary')
    results = rows((output / 'results.jsonl').read_bytes())
    require(len(results) == 1 and results[0]['file'] == real.name and
            results[0]['passed'] is True and results[0]['scan']['count'] == 30, 'results')
    direct = run('--jsonl', '--scan-motion', profile, mixed)
    require(rows(direct.stdout) == results, 'jsonl')
    log['regular_scanned'] = len(results)

    log['stage'] = 'manifest'
    manifest = rows(output.with_suffix('.inputs.local.jsonl').read_bytes())
    require(manifest == [dict(index=1, file=str(real))], 'manifest')
    log['manifest_rows'] = len(manifest)
    log['stage'] = 'replay'
    records = rows(proof.read_bytes())
    require(len(records) == 1 and records[0]['index'] == 1 and
            records[0]['data']['scan'] == results[0]['scan'], 'evidence')
    log['results_sha256'] = hashlib.sha256((output / 'results.jsonl').read_bytes()).hexdigest()
    log['evidence_sha256'] = hashlib.sha256(proof.read_bytes()).hexdigest()
    replay = rows(run('--replay', proof).stdout)
    require(replay == [dict(index=1, verified=True, passed=True)], 'replay')
    log['replayed'] = len(replay)


if __name__ == '__main__':
    # Keep machine-readable CI logs free of temporary paths, private manifests and tool output.
    summary = dict(platform=sys.platform, status='failed', stage='setup')
    try:
        with tempfile.TemporaryDirectory(prefix='framegate-links-') as tmp:
            check(Path(sys.argv[1]).resolve(strict=True), Path(tmp).resolve(), summary)
            summary['stage'] = 'cleanup'
        summary.update(status='passed', stage='complete')
    except Exception as err:
        summary['error'] = str(err) if isinstance(err, AssertionError) else type(err).__name__
        if isinstance(err, OSError):
            summary.update(errno=err.errno, winerror=getattr(err, 'winerror', None))
    summary['test_exit'] = 0 if summary['status'] == 'passed' else 1
    print('FRAMEGATE_LINKS ' + json.dumps(summary, sort_keys=True))
    sys.exit(summary['test_exit'])
