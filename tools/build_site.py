"""Build the public site without modifying the source suite or a previous failed build."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit

import generate
import hosting
import report

PUBLIC = generate.OUTPUT / 'public'
RECEIPT = generate.OUTPUT / '.public-files.json'


def inventory(root):
    files = {}
    size = 0
    for path in root.rglob('*'):
        name = path.relative_to(root).as_posix()
        if path.is_symlink() or path.name.startswith('.'):
            raise ValueError(f'Unexpected file: {name}')
        if path.is_dir():
            files[name] = None
            continue
        if not path.is_file() or not (name in ('manifest.json', 'ATTRIBUTION.txt') or
                                      path.suffix in ('.html', '.xml', '.css', '.js', '.svg') or
                                      (path.parent == root / 'media' and path.suffix in ('.mp4', '.mkv', '.webm'))):
            raise ValueError(f'Unexpected asset: {name}')
        size += path.stat().st_size
        files[name] = generate.sha256(path)
    if size >= 1_000_000_000:
        raise ValueError('Site exceeds GitHub Pages limit')
    return files


def publish(stage):
    # Keep the ownership receipt outside the artifact. Never delete unrecognized output.
    receipt = stage.parent / 'receipt'
    receipt.write_text(json.dumps(inventory(stage), sort_keys=True), encoding='utf-8')
    if PUBLIC.is_symlink() or RECEIPT.is_symlink():
        raise ValueError('Refusing to replace symlink')
    if PUBLIC.exists():
        if not RECEIPT.is_file() or RECEIPT.read_bytes() != json.dumps(inventory(PUBLIC), sort_keys=True).encode():
            raise ValueError('Refusing to replace unrecognized or modified generated/public')
    elif RECEIPT.exists():
        raise ValueError('Orphaned public receipt; inspect generated/ before rebuilding')
    backup = Path(tempfile.mkdtemp(dir=generate.OUTPUT, prefix='.previous-'))
    old = backup / 'public'
    if PUBLIC.exists():
        PUBLIC.rename(old)
    try:
        stage.rename(PUBLIC)
        try:
            receipt.replace(RECEIPT)
        except OSError:
            PUBLIC.rename(stage)
            raise
    except OSError:
        if old.exists():
            old.rename(PUBLIC)
        raise
    shutil.rmtree(backup)


def build(base):
    parsed = urlsplit(base)
    if (parsed.scheme != 'https' or not parsed.hostname or parsed.username is not None
            or parsed.query or parsed.fragment or not base.endswith('/')):
        raise ValueError('Expected an HTTPS base directory ending in /')
    hosting.check_matrix()
    stats = report.stats(generate.ROOT / 'reports', report.scenarios())
    with tempfile.TemporaryDirectory(dir=generate.OUTPUT, prefix='.site-') as tmp:
        work = Path(tmp)
        data = work / 'data'
        data.mkdir()
        stage = work / 'public'
        shutil.copyfile(hosting.MATRIX / 'manifest.json', data / 'manifest.json')
        shutil.copyfile(hosting.CATALOG, data / 'hosting.json')
        (data / 'stats.json').write_text(json.dumps(stats), encoding='utf-8')
        subprocess.run(['hugo', '--source', 'site', '--noBuildLock', '--minify', '--baseURL', base,
                        '--destination', stage], env={**os.environ, 'HUGO_DATADIR': str(data)}, check=True)
        if not (stage / 'index.html').is_file():
            raise ValueError('Missing home page')
        for name in ('manifest.json', 'ATTRIBUTION.txt', 'media'):
            src = hosting.MATRIX / name
            if src.is_dir():
                shutil.copytree(src, stage / name, symlinks=True)
            else:
                shutil.copyfile(src, stage / name)
        publish(stage)


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit('Usage: tools/build-site.sh BASE_URL')
    try:
        build(sys.argv[1])
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
