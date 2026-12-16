"""Makes the README's pictures from real output, never mock-ups.

    python3 docs/images/make_media.py POSTS_DIR CHAT_DIR

POSTS_DIR holds pictures Vidur posted (a copy of a few days of the server's media repo: allthings-*.jpg,
gamingthings-*.jpg, meme-*.jpg; carousel slides end in -s2, -s3). CHAT_DIR holds the owner's Telegram screenshots
c1.png to c6.png (1-2 the LinkedIn card, 3 the morning update, 4 the daily report, 5 a Reel card, 6 the night
report), already cropped, with other creators' names blurred. Needs Pillow and ffmpeg.

Writes docs/images/hero.gif (posts and memes, crossfading), chat-day.jpg and chat-tap.jpg (the screenshots in rows).
"""
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent
FONTS = OUT.parents[1] / 'vidur' / 'publish' / 'fonts'
BG, TEXT, DIM, ACCENT = (13, 17, 23), (240, 246, 252), (139, 148, 158), (255, 176, 59)

# The hero: each frame shows three real pictures with a label under each.
FRAMES = [
    [('2026-12-14/allthings-1797222600-19010-3.jpg', 'News post'),
     ('2026-12-15/meme-allthings-1797303600-1809.jpg', 'Meme'),
     ('2026-12-15/gamingthings-1797310800-7208-2.jpg', 'News post')],
    [('2026-12-15/allthings-1797327000-23408.jpg', 'News post'),
     ('2026-12-14/meme-allthings-1797217200-16016.jpg', 'Meme'),
     ('2026-12-15/gamingthings-1797328800-25808.jpg', 'News post')],
    [('2026-12-16/allthings-1797395400-91827-3.jpg', 'News post'),
     ('2026-12-14/meme-allthings-1797264000-62210.jpg', 'Meme'),
     ('2026-12-14/gamingthings-1797242400-38810.jpg', 'News post')],
    [('2026-12-15/gamingthings-1797346800-43220.jpg', 'Carousel · slide 1'),
     ('2026-12-15/gamingthings-1797346800-43220-s2.jpg', 'Slide 2'),
     ('2026-12-15/gamingthings-1797346800-43220-s3.jpg', 'Slide 3')],
    [('2026-12-14/gamingthings-1797224400-21106.jpg', 'News post'),
     ('2026-12-15/meme-gamingthings-1797357600-55999.jpg', 'Meme'),
     ('2026-12-16/meme-allthings-1797390000-88232.jpg', 'Meme')],
]
W, H = 800, 452
CARD_W, CARD_H, GAP, TOP = 248, 310, 12, 58


def font(name, size):
    return ImageFont.truetype(str(FONTS / name), size)


def fit(path, w, h):
    """The picture whole inside w x h, on the page colour."""
    im = Image.open(path).convert('RGB')
    im.thumbnail((w, h), Image.LANCZOS)
    box = Image.new('RGB', (w, h), BG)
    box.paste(im, ((w - im.width) // 2, (h - im.height) // 2))
    return box


def hero_frame(posts_dir, frame):
    img = Image.new('RGB', (W, H), BG)
    d = ImageDraw.Draw(img)
    d.text((W // 2, 26), 'Made and posted by Vidur, by himself', font=font('Montserrat-ExtraBold.otf', 24),
           fill=TEXT, anchor='mm')
    x0 = (W - 3 * CARD_W - 2 * GAP) // 2
    for i, (name, label) in enumerate(frame):
        x = x0 + i * (CARD_W + GAP)
        img.paste(fit(posts_dir / name, CARD_W, CARD_H), (x, TOP))
        d.text((x + CARD_W // 2, TOP + CARD_H + 18), label, font=font('Montserrat-Bold.otf', 15), fill=ACCENT,
               anchor='mm')
    d.text((W // 2, H - 26), 'Real posts from two Instagram pages: news from checked sources, memes, carousels',
           font=font('Montserrat-Medium.otf', 14), fill=DIM, anchor='mm')
    return img


def hero(posts_dir):
    hold, fade, fps = 2.6, 0.5, 12
    with tempfile.TemporaryDirectory() as tmp:
        paths = []
        for n, frame in enumerate(FRAMES):
            p = Path(tmp) / f'f{n}.png'
            hero_frame(posts_dir, frame).save(p)
            paths.append(p)
        inputs, chains, last = [], [], '[0:v]'
        for p in paths + paths[:1]:               # back to the first, so the loop is smooth
            inputs += ['-loop', '1', '-t', str(hold + fade), '-framerate', str(fps), '-i', str(p)]
        for n in range(1, len(paths) + 1):
            out = f'[x{n}]'
            chains.append(f'{last}[{n}:v]xfade=transition=fade:duration={fade}:offset={n * hold}{out}')
            last = out
        total = len(paths) * hold
        chains.append(f'{last}trim=0:{total},fps={fps},split[a][b]')
        chains.append('[a]palettegen=max_colors=160:stats_mode=diff[pal]')
        chains.append('[b][pal]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle')
        subprocess.run(['ffmpeg', '-v', 'error', '-y', *inputs, '-filter_complex', ';'.join(chains),
                        '-loop', '0', str(OUT / 'hero.gif')], check=True)


def chat_row(chat_dir, shots, name, width=1500):
    """Screenshots side by side, each with a label above it."""
    ims = [Image.open(chat_dir / f).convert('RGB') for f, _ in shots]
    gap, head = 28, 64
    w = sum(i.width for i in ims) + gap * (len(ims) + 1)
    h = max(i.height for i in ims) + head + gap
    row = Image.new('RGB', (w, h), BG)
    d = ImageDraw.Draw(row)
    x = gap
    for im, (_, label) in zip(ims, shots):
        d.text((x + im.width // 2, head // 2 + 4), label, font=font('Montserrat-Bold.otf', 30), fill=ACCENT,
               anchor='mm')
        row.paste(im, (x, head))
        x += im.width + gap
    row = row.resize((width, round(h * width / w)), Image.LANCZOS)
    row.save(OUT / name, quality=84, optimize=True, progressive=True)


def main():
    posts_dir, chat_dir = Path(sys.argv[1]), Path(sys.argv[2])
    hero(posts_dir)
    chat_row(chat_dir, [('c3.png', '7 AM · the morning update'), ('c6.png', '8 AM · what he learned'),
                        ('c4.png', '9 AM · the daily report')], 'chat-day.jpg')
    chat_row(chat_dir, [('c1.png', '7 PM · your LinkedIn post'), ('c2.png', 'One tap on Post sends it'),
                        ('c5.png', 'A Reel with a trending song')], 'chat-tap.jpg')
    for f in ('hero.gif', 'chat-day.jpg', 'chat-tap.jpg'):
        print(f, (OUT / f).stat().st_size // 1024, 'KB')


if __name__ == '__main__':
    main()
