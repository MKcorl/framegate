"""Adapt the staged reference only. Keep all pixel and comparison code."""
import hashlib
from pathlib import Path
import re
import subprocess

HERE = Path(__file__).resolve().parent


def build(root):
    src = (root / 'reference.c').read_text('utf8')
    begin = src.index('static void benchmark(')
    end = src.index('#if defined(_MSC_VER)', begin)
    src = src[:begin] + (HERE / 'storage.c.in').read_text('utf8') + '\n' + src[end:]
    head = '    if (argc < 3) fail("expected <split|fused|verify|cold> <path>");'
    assert head in src
    src = src.replace(head, '    if (argc != 4) fail("arguments");\n    choose_storage(argv[1]);')
    begin = src.index('        else if (MODE("check")) {')
    end = src.index('else benchmark(raw', begin)
    src = src[:begin] + '        else if (MODE("check")) check_allocation(raw, n);\n        ' + src[end:]
    (root / 'storage.c').write_text(src, encoding='utf8', newline='\n')
    cc = ['cl', '/nologo', '/std:c11', '/O2', '/MT', '/FA', '/Fastorage.asm',
          '/Fe:storage.exe', 'storage.c']
    subprocess.run(cc, cwd=root, check=True, timeout=90)
    return cc


def assembly(root):
    raw = (root / 'storage.asm').read_bytes()
    text = raw.decode('utf8', 'replace').replace('\r\n', '\n')
    def block(name):
        return text.split(name + ' PROC', 1)[1].split(name + ' ENDP', 1)[0]
    events = []
    for line in block('benchmark').splitlines():
        if re.search(r'\bcall\s+emit\b', line):
            break
        load = re.match(r'\s*mov\s+(\w+), QWORD PTR (invoke|acquire_result|release_result)\b', line)
        if load:
            pending = load.groups()
        call = re.match(r'\s*call\s+(.*)', line)
        if call:
            goal = call.group(1).strip()
            if 'QueryPerformanceFrequency' in goal:
                continue
            if 'QueryPerformanceCounter' in goal:
                events.append('clock')
            elif goal == 'equal':
                events.append('equal')
            else:
                if pending[0] != goal:
                    raise ValueError('indirect call changed')
                events.append(pending[1])
    def lines(name):
        return [x.split(';')[0].strip() for x in block(name).splitlines()
                if x.split(';')[0].strip()]
    result = dict(asm_sha256=hashlib.sha256(raw).hexdigest(),
                  source_sha256=hashlib.sha256((root / 'storage.c').read_bytes()).hexdigest(),
                  wrappers={name: lines('fg_' + name) for name in
                            ('acquire_heap','release_heap','acquire_static','release_static')},
                  call_sequence=events)
    verify(result)
    return result


def verify(evidence):
    if evidence['call_sequence'] != ['invoke','clock','acquire_result','invoke','clock',
                                     'equal','clock','release_result','clock']:
        raise ValueError('timer boundaries differ in generated code')
    w = evidence['wrappers']
    if not ('172848' in ' '.join(w['acquire_heap'])
            and any(x.endswith('malloc') for x in w['acquire_heap'])
            and any(x.endswith('free') for x in w['release_heap'])
            and all('malloc' not in x and 'free' not in x
                    for x in w['acquire_static'] + w['release_static'])):
        raise ValueError('allocation was not emitted as expected')
