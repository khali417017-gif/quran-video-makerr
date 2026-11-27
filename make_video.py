
import argparse
import subprocess
from pathlib import Path

import requests
import arabic_reshaper
from bidi.algorithm import get_display
from PIL import Image, ImageDraw, ImageFont

# إعدادات الفيديو
WIDTH = 1080
HEIGHT = 1920
FPS = 8

RECITER = "Alafasy_128kbps"
API = "https://api.alquran.cloud/v1"

FONT_PATH = (
    "/usr/share/fonts/truetype/noto/"
    "NotoNaskhArabic-Regular.ttf"
)


def get_data(url):
    response = requests.get(url, timeout=60)
    response.raise_for_status()

    result = response.json()

    if result.get("code") != 200:
        raise RuntimeError("تعذر جلب بيانات القرآن.")

    return result["data"]


def arabic(text):
    return get_display(arabic_reshaper.reshape(text))


def run(command):
    subprocess.run(command, check=True)


def get_duration(audio):
    result = subprocess.check_output([
        "ffprobe",
        "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(audio)
    ], text=True)

    return float(result.strip())


def create_background():
    image = Image.new("RGB", (WIDTH, HEIGHT))
    pixels = image.load()

    for y in range(HEIGHT):
        t = y / HEIGHT

        color = (
            int(5 + 8 * t),
            int(10 + 12 * t),
            int(24 + 20 * t)
        )

        for x in range(WIDTH):
            pixels[x, y] = color

    draw = ImageDraw.Draw(image, "RGBA")

    # ضوء القمر
    draw.ellipse(
        (340, 250, 740, 650),
        fill=(180, 190, 210, 18)
    )

    # الأفق
    draw.rectangle(
        (0, 1550, WIDTH, HEIGHT),
        fill=(2, 5, 12, 180)
    )

    draw.polygon(
        [
            (0, HEIGHT),
            (0, 1600),
            (250, 1540),
            (500, 1650),
            (800, 1550),
            (WIDTH, 1620),
            (WIDTH, HEIGHT)
        ],
        fill=(1, 3, 8, 230)
    )

    return image


def wrap_words(words, draw, font, max_width):
    lines = []
    current = []

    for word in words:
        trial = current + [word]
        text = arabic(" ".join(trial))

        box = draw.textbbox(
            (0, 0),
            text,
            font=font
        )

        width = box[2] - box[0]

        if current and width > max_width:
            lines.append(current)
            current = [word]
        else:
            current = trial

    if current:
        lines.append(current)

    return lines


def draw_line(draw, words, y, font, active):
    spacing = 22
    widths = []

    for word in words:
        box = draw.textbbox(
            (0, 0),
            arabic(word),
            font=font
        )

        widths.append(box[2] - box[0])

    total = sum(widths) + spacing * (len(words) - 1)

    x = (WIDTH + total) // 2

    for index, (word, word_width) in enumerate(
        zip(words, widths)
    ):
        color = (
            (255, 190, 85, 255)
            if index == active
            else (245, 245, 240, 255)
        )

        x -= word_width

        draw.text(
            (x, y),
            arabic(word),
            font=font,
            fill=color
        )

        x -= spacing


def create_frame(
    background,
    surah_name,
    ayah_number,
    words,
    active_word,
    output
):
    image = background.copy().convert("RGBA")
    draw = ImageDraw.Draw(image)

    title_font = ImageFont.truetype(FONT_PATH, 48)
    verse_font = ImageFont.truetype(FONT_PATH, 72)

    # اسم السورة
    draw.text(
        (WIDTH // 2, 220),
        arabic(surah_name),
        font=title_font,
        fill=(225, 225, 230),
        anchor="mm"
    )

    # رقم الآية
    draw.ellipse(
        (WIDTH // 2 - 55, 290, WIDTH // 2 + 55, 400),
        outline=(205, 170, 105),
        width=3
    )

    draw.text(
        (WIDTH // 2, 345),
        str(ayah_number),
        font=ImageFont.truetype(
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            34
        ),
        fill=(240, 210, 150),
        anchor="mm"
    )

    # تقسيم الآية إلى أسطر
    lines = wrap_words(
        words,
        draw,
        verse_font,
        920
    )

    line_height = 140
    total_height = len(lines) * line_height

    y = int(HEIGHT * 0.50 - total_height / 2)

    word_index = 0

    for line in lines:
        active = -1

        if word_index <= active_word < word_index + len(line):
            active = active_word - word_index

        draw_line(
            draw,
            line,
            y,
            verse_font,
            active
        )

        word_index += len(line)
        y += line_height

    draw.text(
        (WIDTH // 2, HEIGHT - 180),
        arabic("القرآن الكريم"),
        font=title_font,
        fill=(190, 195, 205),
        anchor="mm"
    )

    image.convert("RGB").save(
        output,
        quality=90
    )


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument("--surah", type=int, required=True)
    parser.add_argument("--from-ayah", type=int, default=1)
    parser.add_argument("--to-ayah", type=int, default=999)

    args = parser.parse_args()

    if not 1 <= args.surah <= 114:
        raise ValueError("رقم السورة غير صحيح.")

    if args.from_ayah < 1 or args.to_ayah < args.from_ayah:
        raise ValueError("نطاق الآيات غير صحيح.")

    surah = get_data(
        f"{API}/surah/{args.surah}"
    )

    last_ayah = min(
        args.to_ayah,
        surah["numberOfAyahs"]
    )

    if args.from_ayah > last_ayah:
        raise ValueError("رقم الآية خارج نطاق السورة.")

    surah_name = surah["name"]

    frames = Path("work/frames")
    audio_dir = Path("work/audio")
    output_dir = Path("output")

    for folder in (frames, audio_dir, output_dir):
        folder.mkdir(parents=True, exist_ok=True)

    background = create_background()

    audio_files = []
    frame_number = 0

    for ayah_number in range(
        args.from_ayah,
        last_ayah + 1
    ):

        ayah = get_data(
            f"{API}/ayah/{args.surah}:{ayah_number}"
        )

        words = ayah["text"].split()

        if not words:
            continue

        # تحميل تلاوة مشاري العفاسي
        filename = (
            f"{args.surah:03d}"
            f"{ayah_number:03d}.mp3"
        )

        audio_path = audio_dir / filename

        audio_url = (
            f"https://everyayah.com/data/"
            f"{RECITER}/{filename}"
        )

        response = requests.get(
            audio_url,
            timeout=90
        )

        response.raise_for_status()
        audio_path.write_bytes(response.content)

        duration = get_duration(audio_path)
        audio_files.append(audio_path)

        # توقيت تقريبي للكلمات
        weights = [
            max(1, len(word))
            for word in words
        ]

        total_weight = sum(weights)
        boundaries = []

        current = 0

        for weight in weights:
            start = duration * current / total_weight
            current += weight
            end = duration * current / total_weight

            boundaries.append((start, end))

        number_of_frames = max(
            1,
            round(duration * FPS)
        )

        for frame in range(number_of_frames):

            time_position = frame / FPS

            active_word = len(words) - 1

            for index, (start, end) in enumerate(boundaries):
                if start <= time_position < end:
                    active_word = index
                    break

            frame_path = frames / (
                f"frame_{frame_number:06d}.jpg"
            )

            create_frame(
                background,
                surah_name,
                ayah_number,
                words,
                active_word,
                frame_path
            )

            frame_number += 1

        print(
            f"تم تجهيز الآية {ayah_number}"
        )

    # دمج الصوت
    audio_list = Path("work/audio_list.txt")

    with audio_list.open("w", encoding="utf-8") as file:
        for audio in audio_files:
            file.write(
                f"file '{audio.resolve()}'\n"
            )

    combined_audio = Path("work/combined.mp3")

    run([
        "ffmpeg",
        "-y",
        "-f", "concat",
        "-safe", "0",
        "-i", str(audio_list),
        "-c", "copy",
        str(combined_audio)
    ])

    # إنتاج الفيديو النهائي
    output = output_dir / "quran-video.mp4"

    run([
        "ffmpeg",
        "-y",
        "-framerate", str(FPS),
        "-i", str(frames / "frame_%06d.jpg"),
        "-i", str(combined_audio),
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "23",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "192k",
        "-shortest",
        "-movflags", "+faststart",
        str(output)
    ])

    print("تم إنشاء الفيديو بنجاح:", output)


if __name__ == "__main__":
    main()
