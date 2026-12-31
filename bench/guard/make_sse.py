"""Generate an independent SSE2 executable source from guard's staged V2 C control."""
from hashlib import sha256
from pathlib import Path
import sys

PIN = 'fffb0003d38e1c31622e3b6de509970266e28c9485723efd091875961d73fb6a'


def create(directory):
    path = Path(directory)
    source = (path / 'reference.c').read_text(encoding='utf8')
    if sha256(source.encode()).hexdigest() != PIN:
        raise ValueError('expected the frozen V2-normalized guard reference.c')
    helper = Path(__file__).with_name('sse2.c.in').read_text(encoding='utf8')
    anchor = 'static void analyze('
    start = source.index('        for (int y = 0; y < H; y += TH) {')
    end = source.index('        if (fused) track(', start)
    body = """        if (fused) {
            fused_sse2(cur, prev, raw, &total, &distance, &largest);
        } else {
""" + ''.join('    '+s for s in source[start:end].splitlines(True)) + '        }\n'
    output = (source[:start] + body + source[end:]).replace(anchor, helper + '\n' + anchor, 1)
    dest = path / 'sse2.c'
    with dest.open('x', encoding='utf8', newline='\n') as fp:
        fp.write(output)
    return dest


if __name__ == '__main__':
    print(create(Path(sys.argv[1]) if len(sys.argv)>1 else Path.cwd()).name)
