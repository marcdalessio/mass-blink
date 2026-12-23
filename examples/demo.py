"""Generate synthetic fixtures that exercise both sides of the edit gate."""
from pathlib import Path
from PIL import Image, ImageDraw

SIZE = (800, 480)
OUT = Path(__file__).parent / "generated"


def screenshot(*, button_offset=0, card_color="#ffffff", regress=False):
    image = Image.new("RGB", SIZE, "#edf1f5")
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 185, 479), fill="#1e293b")
    draw.text((24, 28), "STUDIO", fill="white", font_size=26)
    for y, label in ((100, "Overview"), (150, "Projects"), (200, "Settings")):
        draw.text((28, y), label, fill="#e2e8f0", font_size=16)
    draw.text((222, 42), "Project overview", fill="#162233", font_size=31)
    draw.rounded_rectangle((222, 106, 570, 285), radius=12, fill=card_color)
    draw.text((244, 127), "Active projects", fill="#475569", font_size=18)
    draw.text((244, 162), "24", fill="#162233", font_size=48)
    x = 244 + button_offset
    draw.rounded_rectangle((x, 229, x + 120, 263), radius=6, fill="#2563eb")
    draw.text((x + 19, 238), "View projects", fill="white", font_size=13)
    draw.rounded_rectangle((590, 106, 770, 285), radius=12, fill="#ffffff")
    draw.text((610, 127), "Progress", fill="#475569", font_size=18)
    draw.arc((624, 159, 730, 265), start=0, end=280, fill="#2563eb", width=10)
    draw.rounded_rectangle((222, 307, 770, 443), radius=12, fill="#ffffff")
    draw.text((244, 325), "Recent activity", fill="#162233", font_size=19)
    for row in range(3):
        y = 357 + row * 24
        draw.ellipse((246, y, 258, y + 12), fill="#94a3b8")
        draw.line((269, y + 6, 480 + row * 52, y + 6), fill="#cbd5e1", width=5)
    if regress:
        draw.rectangle((735, 433, 759, 457), fill="#ff0018")
    return image


def main():
    OUT.mkdir(exist_ok=True)
    screenshot().save(OUT / "target.png")
    screenshot(button_offset=58, card_color="#d2e0f0").save(OUT / "before.png")
    screenshot(button_offset=12).save(OUT / "after.png")
    screenshot(regress=True).save(OUT / "regression.png")


if __name__ == "__main__":
    main()
