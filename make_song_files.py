#!/usr/bin/env python3
"""make_song_files.py - fast web copies of the team songs (run after adding or changing a song).

Reads docs/songs/<key>.m4a|.mp3 and docs/songs/songs.json ("start" seconds in, "fade" seconds).
Writes:
    docs/songs/fast/<key>.m4a    the song from its "start", fade-in baked in, AAC 128k, no cover
                                 art, index up front (faststart) so it starts streaming at once
    docs/songs/intro/<key>.m4a   the first 12 seconds of that same file (cut, not re-encoded, so
                                 it lines up exactly). Profiles load it on arrival and play it the
                                 moment you tap, then hand over to the full song.
    docs/songs/fast/index.json   {key: {"dur": seconds, "intro": seconds}}

    python3 make_song_files.py            # only songs whose source changed
    python3 make_song_files.py --all
Needs ffmpeg.
"""
import json, os, subprocess, sys

D = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'docs', 'songs')
FAST, INTRO, INTRO_S = os.path.join(D, 'fast'), os.path.join(D, 'intro'), 12

def dur(f):
    return float(subprocess.check_output(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', f]).strip())

def main():
    os.makedirs(FAST, exist_ok=True); os.makedirs(INTRO, exist_ok=True)
    info = json.load(open(os.path.join(D, 'songs.json')))
    idx_path = os.path.join(FAST, 'index.json')
    idx = json.load(open(idx_path)) if os.path.exists(idx_path) else {}
    for name in sorted(os.listdir(D)):
        key, ext = os.path.splitext(name)
        if ext.lower() not in ('.m4a', '.mp3'): continue
        key = key.lower(); src = os.path.join(D, name)
        e = info.get(key, {}); start = float(e.get('start', 0)); fade = float(e.get('fade', 3 if start else 0))
        fast, intro = os.path.join(FAST, key + '.m4a'), os.path.join(INTRO, key + '.m4a')
        stamp = f'{os.path.getsize(src)}:{start}:{fade}'
        if '--all' not in sys.argv and idx.get(key, {}).get('src') == stamp and os.path.exists(fast) and os.path.exists(intro):
            print('same ', key); continue
        af = ['-af', f'afade=t=in:st=0:d={fade}'] if fade else []
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', str(start), '-i', src, '-vn', '-map_metadata', '-1', *af,
                        '-c:a', 'aac', '-b:a', '128k', '-ar', '44100', '-ac', '2', '-movflags', '+faststart', fast], check=True)
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', fast, '-t', str(INTRO_S), '-c', 'copy', '-movflags', '+faststart', intro], check=True)
        idx[key] = {'dur': round(dur(fast), 2), 'intro': round(dur(intro), 2), 'src': stamp}
        print('made ', key, idx[key]['dur'], 's', os.path.getsize(fast) // 1024, 'KB  intro', os.path.getsize(intro) // 1024, 'KB')
    json.dump(idx, open(idx_path, 'w'), indent=1, sort_keys=True)

main()
