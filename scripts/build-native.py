"""Build only the native CLI in release mode. Run from any working directory."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


def main():
    root = Path(__file__).resolve().parents[1]
    dist = root / 'dist'
    dist.mkdir(exist_ok=True)
    windows = os.name == 'nt'
    output = dist / ('framegate.exe' if windows else 'framegate')
    env = os.environ.copy()
    if windows:
        # Moon discovers VS Build Tools. Avoid picking up MinGW before MSVC.
        env.setdefault('MOON_CC', 'cl.exe')

    # Fresh objects on every run. Only replace a working CLI after a successful
    # link, on the same volume, without disturbing the Node launcher build.
    with TemporaryDirectory(prefix='build-', dir=dist) as stage:
        try:
            result = subprocess.run([
                'moon', 'build', 'cmd/native', '--target', 'native', '--release',
                '--output-json', '--target-dir', stage, '-j', '2',
            ], cwd=root, env=env, stdout=subprocess.PIPE)
        except FileNotFoundError:
            raise SystemExit('Install the MoonBit toolchain and add moon to PATH.')
        artifacts = []
        for line in result.stdout.splitlines():
            try:
                message = json.loads(line)
            except ValueError:
                sys.stderr.buffer.write(line + b'\n')
                continue
            if not isinstance(message, dict):
                sys.stderr.buffer.write(line + b'\n')
                continue
            if (message.get('$message_type') == 'artifact'
                    and message.get('target_backend') == 'native'
                    and message.get('package') == 'MKcorl/framegate/cmd/native'):
                artifacts.append(Path(message['path']).resolve())
            elif message.get('$message_type') == 'diagnostic':
                print(f"{message.get('path', '')}:{message.get('loc', '')} "
                      f"{message.get('message', message)}", file=sys.stderr)
            else:
                sys.stderr.buffer.write(line + b'\n')
        if result.returncode:
            if windows and not result.stdout:
                print('Windows requires MSVC C++ Build Tools and the Windows SDK. '
                      'Try an x64 Native Tools prompt with MOON_CC=cl.exe.', file=sys.stderr)
            raise SystemExit(result.returncode)
        if len(artifacts) != 1 or Path(stage).resolve() not in artifacts[0].parents:
            raise SystemExit('Expected one native CLI artifact in the fresh build directory.')
        artifacts[0].replace(output)
    print(output)


if __name__ == '__main__':
    main()
