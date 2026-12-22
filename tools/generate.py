#!/usr/bin/env python3
"""Generate comparable FFmpeg clips outside Unity (Python 3.11+)."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
from dataclasses import dataclass
from fractions import Fraction
from http.client import HTTPException
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / 'catalog/video.toml'
OUTPUT = ROOT / 'generated'
SOURCE = OUTPUT / 'source/Big_Buck_Bunny_Trailer_1080p.ogv'
ORIGINAL = 'https://upload.wikimedia.org/wikipedia/commons/1/18/' + SOURCE.name
MIRROR = 'https://download.blender.org/peach/trailer/trailer_1080p.ogg'
USER_AGENT = 'VRChatVideoLab/1.0 (FFmpeg compatibility generator; Python urllib)'
SOURCE_BYTES = 27_873_937
SOURCE_SHA1 = '34bff04753a95b92a5dc7f2edc5bbc0611f4af52'
START, END, FPS = 8, 23, 25
DURATION = END - START
FRAMES = FPS * DURATION
TITLE = 'Big Buck Bunny Trailer'
CREDIT = '(c) copyright 2008, Blender Foundation / www.bigbuckbunny.org'
LICENSE = 'CC BY 3.0'
ATTRIBUTION = {
    'title': TITLE,
    'author': 'Blender Foundation',
    'url': 'https://commons.wikimedia.org/wiki/File:' + SOURCE.name,
    'credit': CREDIT,
    'license': LICENSE,
    'license_url': 'https://creativecommons.org/licenses/by/3.0/',
    'changes': 'Excerpt 00:08–00:23; frame counter and visual marker added; audio and video transcoded.',
}
NOTICE = '\n'.join(ATTRIBUTION.values()) + '\n'

# Encoder, intermediate extension, fixed encoder options. Never accept flags from TOML.
VIDEO = {
    'h264': ('libx264', 'mp4', '-preset veryfast -crf 21'),
    'hevc': ('libx265', 'mp4', '-preset veryfast -crf 24 -profile:v main'),
    'hevc-10bit': ('libx265', 'mp4', '-preset veryfast -crf 24 -profile:v main10'),
    'av1': ('libsvtav1', 'mp4', '-preset 10 -crf 32'),
    'av1-10bit': ('libsvtav1', 'mp4', '-preset 10 -crf 32'),
    'vp8': ('libvpx', 'webm', '-deadline realtime -cpu-used 6 -b:v 4M'),
    'vp9': ('libvpx-vp9', 'webm', '-deadline good -cpu-used 5 -row-mt 1 -crf 31 -b:v 0 -profile:v 0'),
    'vp9-10bit': ('libvpx-vp9', 'webm', '-deadline good -cpu-used 5 -row-mt 1 -crf 31 -b:v 0 -profile:v 2'),
}
AUDIO = {
    'aac': ('aac', 'm4a', '-b:a 160k'),
    'mp3': ('libmp3lame', 'mp3', '-b:a 192k'),
    'opus': ('libopus', 'ogg', '-b:a 128k'),
    'vorbis': ('libvorbis', 'ogg', '-q:a 5'),
    'flac': ('flac', 'flac', ''),
    'pcm': ('pcm_s16le', 'wav', ''),
    'ac3': ('ac3', 'mka', '-b:a 192k'),
    'eac3': ('eac3', 'mka', '-b:a 192k'),
}
MUXERS = {'mp4': 'mp4', 'mkv': 'matroska', 'webm': 'webm'}


@dataclass(frozen=True)
class Case:
    video: str
    audio: str
    container: str
    smoke: bool = False

    @property
    def id(self):
        return f'{self.video}-{self.audio}-{self.container}'

    @property
    def path(self):
        return f'media/{self.id}.{self.container}'

    @property
    def codec(self):
        return self.video.removesuffix('-10bit')

    def compatible(self):
        if self.container == 'mp4':
            return self.codec in ('h264', 'hevc', 'av1') and self.audio == 'aac'
        if self.container == 'webm':
            return self.codec in ('vp8', 'vp9', 'av1') and self.audio in ('opus', 'vorbis')
        return self.container == 'mkv'


def arguments():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--suite', choices=('smoke', 'matrix'), default='smoke')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--list', action='store_true', help='print IDs without generating media')
    mode.add_argument('--force', action='store_true', help='replace an existing generated suite')
    return parser.parse_args()


def load_cases(suite):
    with CATALOG.open('rb') as f:
        data = tomllib.load(f)
    if set(data) != {'case'} or not isinstance(data['case'], list):
        raise ValueError(f'expected only [[case]] entries, got {list(data)}')
    cases = []
    seen = set()
    for i, row in enumerate(data['case'], 1):
        label = f'case {i}'
        if not isinstance(row, dict):
            raise ValueError(f'{label}: expected a table')
        extra = row.keys() - {'video', 'audio', 'container', 'smoke'}
        if extra:
            raise ValueError(f'{label}: unknown fields {sorted(extra)}')
        for field, allowed in [('video', VIDEO), ('audio', AUDIO), ('container', MUXERS)]:
            value = row.get(field)
            if not isinstance(value, str) or value not in allowed:
                raise ValueError(f'{label}: invalid {field} {value!r}, expected one of {list(allowed)}')
        if not isinstance(row.get('smoke', False), bool):
            raise ValueError(f'{label}: smoke must be boolean')
        case = Case(**row)
        if not case.compatible():
            raise ValueError(f'{label}: incompatible streams for {case.id}')
        if case.id in seen:
            raise ValueError(f'{label}: duplicate ID {case.id}')
        seen.add(case.id)
        if suite == 'matrix' or case.smoke:
            cases.append(case)
    if not cases:
        raise ValueError(f'empty suite: {suite}')
    return cases


def run(*args):
    try:
        result = subprocess.run(args, check=True, capture_output=True, text=True)
    except subprocess.CalledProcessError as exc:
        raise ValueError(f'{args[0]} exited {exc.returncode}: {exc.stderr.strip()}') from exc
    return result.stdout


def preflight(cases):
    font = os.getenv('VIDEOLAB_FONT')
    if not font or not Path(font).is_file() or not os.access(font, os.R_OK):
        raise ValueError(f'VIDEOLAB_FONT missing or unreadable ({font}); run in nix develop ./dev')
    run('ffprobe', '-version')
    version = run('ffmpeg', '-version').splitlines()[0]
    encoders = {VIDEO[c.video][0] for c in cases} | {AUDIO[c.audio][0] for c in cases}
    for option, required in [('-encoders', encoders), ('-filters', {'drawtext', 'drawbox'})]:
        lines = run('ffmpeg', '-hide_banner', option).splitlines()
        available = {parts[1] for line in lines if len(parts := line.split()) >= 2}
        if missing := required - available:
            raise ValueError(f'ffmpeg {option} missing: {sorted(missing)}; run in nix develop ./dev')
    return version, font


def expect(label, actual, expected):
    if actual != expected:
        raise ValueError(f'{label}: expected {expected!r}, got {actual!r}')


def sha256(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def verify_original(path):
    expect('source bytes', path.stat().st_size, SOURCE_BYTES)
    with path.open('rb') as f:
        expect('source SHA-1', hashlib.file_digest(f, 'sha1').hexdigest(), SOURCE_SHA1)


def download(url, path):
    request = Request(url, headers={'User-Agent': USER_AGENT})
    with urlopen(request, timeout=60) as response, path.open('xb') as f:
        if not response.url.startswith('https://'):
            raise ValueError('insecure redirect')
        remaining = SOURCE_BYTES
        while block := response.read(min(262144, remaining + 1)):
            if len(block) > remaining:
                raise ValueError(f'download exceeds {SOURCE_BYTES} bytes')
            f.write(block)
            remaining -= len(block)
    verify_original(path)


def ensure_source():
    if SOURCE.parent.is_symlink() or SOURCE.is_symlink():
        raise ValueError(f'refusing a symlink in {SOURCE}')
    if SOURCE.exists():
        try:
            verify_original(SOURCE)
        except ValueError as exc:
            raise ValueError(f'{exc}; remove {SOURCE} or replace it with {ORIGINAL}') from exc
        return
    SOURCE.parent.mkdir(parents=True, exist_ok=True)
    errors = []
    for url in (ORIGINAL, MIRROR):
        print(f'Download: {url}', flush=True)
        with tempfile.TemporaryDirectory(dir=SOURCE.parent) as tmp:
            part = Path(tmp) / SOURCE.name
            try:
                download(url, part)
            except (OSError, HTTPException, ValueError) as exc:
                errors.append(f'{url}: {exc}')
                continue
            # Atomic publication without replacing a cache created during download.
            SOURCE.hardlink_to(part)
            return
    raise ValueError('; '.join(errors) + f'; place {ORIGINAL} manually at {SOURCE}')


def probe(path, *options):
    return json.loads(run('ffprobe', '-v', 'error', *options, '-of', 'json', path))


def streams(info):
    tracks = info['streams']
    expect('stream types', sorted(t['codec_type'] for t in tracks), ['audio', 'video'])
    video, audio = tracks if tracks[0]['codec_type'] == 'video' else reversed(tracks)
    expect('width', video['width'], 1920)
    expect('height', video['height'], 1080)
    expect('average frame rate', Fraction(video['avg_frame_rate']), FPS)
    expect('channels', audio['channels'], 2)
    expect('sample rate', int(audio['sample_rate']), 48000)
    return video, audio


def source_info():
    ensure_source()
    info = probe(SOURCE, '-show_streams', '-show_format')
    video, audio = streams(info)
    expect('container', info['format']['format_name'], 'ogg')
    expect('video codec', video['codec_name'], 'theora')
    expect('audio codec', audio['codec_name'], 'vorbis')
    duration = float(info['format']['duration'])
    if duration < END:
        raise ValueError(f'expected at least {END}s, got {duration}s')
    return {**ATTRIBUTION, 'sha256': sha256(SOURCE), 'start_s': START, 'duration_s': DURATION}


def ffmpeg(*args):
    run('ffmpeg', '-nostdin', '-hide_banner', '-loglevel', 'error', *args)


def pixel_format(profile):
    return 'yuv420p10le' if profile.endswith('-10bit') else 'yuv420p'


def video_filters(font):
    text = f"drawtext=fontfile='{font}':fontcolor=white:box=1:boxcolor=black@0.65:boxborderw=8"
    credit = f'{TITLE} (excerpt) | {CREDIT} | {LICENSE}'
    return ','.join([
        f'trim=start={START}:end={END}', 'setpts=PTS-STARTPTS', 'setsar=1',
        f"{text}:fontsize=42:x=32:y=32:text='FRAME %{{n}} / {FRAMES}'",
        'drawbox=x=1800:y=32:w=88:h=88:color=black:t=fill',
        f"drawbox=x=1808:y=40:w=72:h=72:color=white:t=fill:enable='lt(mod(n,{FPS}),12)'",
        f"{text}:fontsize=24:x=32:y=1020:text='{credit}'",
    ])


def encode_video(work, profile, filters):
    encoder, ext, options = VIDEO[profile]
    path = work / f'{profile}.{ext}'
    fmt = pixel_format(profile)
    ffmpeg('-i', SOURCE, '-map', '0:v:0', '-vf', f'{filters},format={fmt}',
           '-c:v', encoder, *options.split(), '-pix_fmt', fmt, '-g', '50',
           '-fps_mode', 'passthrough', path)
    counts = probe(path, '-select_streams', 'v:0', '-count_frames', '-count_packets',
                   '-show_entries', 'stream=nb_read_frames,nb_read_packets')['streams'][0]
    expect('decoded frames', int(counts['nb_read_frames']), FRAMES)
    return path, int(counts['nb_read_packets'])


def encode_audio(work, profile):
    encoder, ext, options = AUDIO[profile]
    path = work / f'{profile}.{ext}'
    ffmpeg('-i', SOURCE, '-map', '0:a:0',
           '-af', f'atrim=start={START}:end={END},asetpts=PTS-STARTPTS',
           '-ar', '48000', '-ac', '2', '-c:a', encoder, *options.split(), path)
    return path


def mux(case, video, audio, path):
    options = []
    if case.container == 'mp4':
        options.extend(['-movflags', '+faststart'])
        if case.codec == 'hevc':
            options.extend(['-tag:v', 'hvc1'])
    ffmpeg('-i', video, '-i', audio, '-map', '0:v:0', '-map', '1:a:0',
           '-c', 'copy', '-map_metadata', '-1', '-f', MUXERS[case.container], *options, path)


def check_container(path, container, family):
    formats = family.split(',')
    if container == 'mp4':
        if 'mp4' not in formats:
            raise ValueError(f'expected MP4 family, got {family}')
        return
    if not {'matroska', 'webm'}.intersection(formats):
        raise ValueError(f'expected Matroska/WebM family, got {family}')
    # FFmpeg writes a short EBML header and a one-byte size for DocType (0x4282).
    with path.open('rb') as f:
        header = f.read(5)
        expect('EBML header', header[:4], b'\x1a\x45\xdf\xa3')
        body = f.read(header[4] & 0x7f)
    _, marker, value = body.partition(b'\x42\x82')
    if not marker or not value:
        raise ValueError(f'expected DocType {MUXERS[container]}, got no DocType')
    expect('EBML DocType', value[1:1 + (value[0] & 0x7f)], MUXERS[container].encode())


def inspect(case, path, packets):
    info = probe(path, '-count_packets', '-show_streams', '-show_format')
    video, audio = streams(info)
    check_container(path, case.container, info['format']['format_name'])
    expect('video codec', video['codec_name'], case.codec)
    expect('pixel format', video['pix_fmt'], pixel_format(case.video))
    expect('video packets', int(video['nb_read_packets']), packets)
    expect('audio codec', audio['codec_name'], 'pcm_s16le' if case.audio == 'pcm' else case.audio)
    if int(audio.get('nb_read_packets', 0)) <= 0:
        raise ValueError('expected audio packets, got none')
    duration = float(info['format']['duration'])
    if not DURATION - 0.15 <= duration <= DURATION + 0.15:
        raise ValueError(f'expected {DURATION} ± 0.15s, got {duration}s')
    return {
        'id': case.id, 'path': case.path, 'container': case.container,
        'video': video['codec_name'], 'audio': audio['codec_name'],
        'width': video['width'], 'height': video['height'], 'fps': video['avg_frame_rate'],
        'pix_fmt': video['pix_fmt'], 'bit_depth': 10 if video['pix_fmt'] == 'yuv420p10le' else 8,
        'sample_rate': int(audio['sample_rate']), 'channels': audio['channels'],
        'duration_s': duration, 'bytes': path.stat().st_size, 'sha256': sha256(path),
    }


def check_files(directory, names):
    entries = list(directory.iterdir())
    expect(str(directory), {p.name for p in entries}, names)
    for path in entries:
        if path.is_symlink() or not (path.is_dir() if path.name == 'media' else path.is_file()):
            raise ValueError(f'unexpected file type or symlink: {path}')


def check_target(target, force):
    if OUTPUT.is_symlink() or target.is_symlink():
        raise ValueError(f'refusing a symlink in {target}')
    if not target.exists():
        return
    if not force:
        raise ValueError(f'{target} already exists; use --force to replace generated files')
    check_files(target, {'manifest.json', 'ATTRIBUTION.txt', 'media'})
    manifest = json.loads((target / 'manifest.json').read_text(encoding='utf-8'))
    expect('schema', manifest['schema'], 1)
    expect('suite', manifest['suite'], target.name)
    if (target / 'ATTRIBUTION.txt').read_text(encoding='utf-8') != NOTICE:
        raise ValueError('unrecognized ATTRIBUTION.txt')
    tests = manifest['tests']
    if not isinstance(tests, list) or not tests:
        raise ValueError('invalid tests list in manifest')
    files = {}
    for test in tests:
        if not isinstance(test['id'], str):
            raise ValueError('invalid test ID in manifest')
        video, audio, container = test['id'].rsplit('-', 2)
        case = Case(video, audio, container)
        if video not in VIDEO or audio not in AUDIO or not case.compatible() or case.path in files:
            raise ValueError(f'unrecognized or duplicate test: {case.id}')
        expect('media path', test['path'], case.path)
        files[case.path] = test['sha256']
    check_files(target / 'media', {Path(name).name for name in files})
    for name, digest in files.items():
        expect(name, sha256(target / name), digest)


def publish(staged, target, force):
    # Recheck after encoding: a user may have added files in the meantime.
    check_target(target, force)
    if not target.exists():
        staged.rename(target)
        return
    # Keep the backup outside the auto-cleaned work area, even if rollback fails.
    backup = Path(tempfile.mkdtemp(dir=OUTPUT, prefix='.backup-'))
    old = backup / target.name
    target.rename(old)
    try:
        staged.rename(target)
    except OSError as exc:
        try:
            old.rename(target)
        except OSError as rollback:
            raise OSError(f'{exc}; rollback failed: {rollback}; previous suite kept at {old}') from rollback
        backup.rmdir()
        raise
    shutil.rmtree(backup)


def main():
    args = arguments()
    target = OUTPUT / args.suite
    stage = str(CATALOG)
    try:
        cases = load_cases(args.suite)
        if args.list:
            for case in cases:
                print(case.id)
            return 0
        stage = f'output {target}'
        check_target(target, args.force)
        stage = 'preflight'
        version, font = preflight(cases)
        stage = f'source {SOURCE}'
        source = source_info()
        filters = video_filters(font)
        with tempfile.TemporaryDirectory(dir=OUTPUT, prefix='.work-') as tmp:
            work = Path(tmp)
            staged = work / args.suite
            (staged / 'media').mkdir(parents=True)
            videos = {}
            for profile in dict.fromkeys(c.video for c in cases):
                stage = f'video: {profile}'
                print(stage, flush=True)
                videos[profile] = encode_video(work, profile, filters)
            audios = {}
            for profile in dict.fromkeys(c.audio for c in cases):
                stage = f'audio: {profile}'
                print(stage, flush=True)
                audios[profile] = encode_audio(work, profile)
            tests = []
            for i, case in enumerate(cases, 1):
                stage = f'[{i}/{len(cases)}] {case.id}'
                print(stage, flush=True)
                video, packets = videos[case.video]
                path = staged / case.path
                mux(case, video, audios[case.audio], path)
                tests.append(inspect(case, path, packets))
            stage = f'publish {target}'
            manifest = {
                'schema': 1, 'suite': args.suite, 'source': source,
                'ffmpeg_version': version, 'tests': tests,
            }
            (staged / 'ATTRIBUTION.txt').write_text(NOTICE, encoding='utf-8')
            (staged / 'manifest.json').write_text(
                json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
            publish(staged, target, args.force)
        print(f'{len(tests)} files: {target / "manifest.json"}')
        return 0
    except (OSError, ValueError, KeyError, TypeError, IndexError, ZeroDivisionError) as exc:
        print(f'{stage}: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
