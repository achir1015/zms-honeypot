"""產生程式圖示（網址列小圖示、建立捷徑、安裝檔、手機主畫面都用這一組）：

* icons/icon-512.png、icon-192.png、maskable-512.png、apple-touch-icon.png、favicon-32.png
* favicon.ico（網頁）、packaging/icon.ico（Windows 執行檔與捷徑，含 16～256）

資料助秘系列的深藍到紫色圓角方塊；改成深藍到藍綠色；中間是琥珀色蜂蜜罐（蜂巢花紋、流下來的蜂蜜），
右下角觀測雷達徽章（紅點是入侵者），上方小字「蜜罐觀測」，左下角「資料助秘」標籤。字型 tools/fonts/NotoSansTC-VF.ttf（思源黑體，OFL）。
用法：python tools/make_icon.py
"""
import os

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S = 1024


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def font(size, weight="Black"):
    for p in (os.path.join(HERE, "tools", "fonts", "NotoSansTC-VF.ttf"), r"C:\Windows\Fonts\msjhbd.ttc"):
        try:
            f = ImageFont.truetype(p, size)
            try:
                f.set_variation_by_name(weight)
            except Exception:
                pass
            return f
        except Exception:
            continue
    return ImageFont.load_default()


def keycap(img, x, y, w, ch, size, top=(255, 255, 255), side=(150, 165, 190), ink=(22, 70, 140)):
    """立體鍵帽：底部側面（厚度）＋頂面漸層＋文字。"""
    depth = int(w * 0.13)
    r = int(w * 0.2)
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([x + 10, y + depth + 24, x + w + 10, y + w + depth + 24], radius=r, fill=(0, 0, 0, 130))
    img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(18)))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([x, y + depth, x + w, y + w + depth], radius=r, fill=side + (255,))
    face = Image.new("RGBA", (w, w))
    fd = ImageDraw.Draw(face)
    for yy in range(w):
        fd.line([(0, yy), (w, yy)], fill=lerp(top, lerp(top, (205, 214, 228), 0.9), yy / w) + (255,))
    m = Image.new("L", (w, w), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w - 1, w - 1], radius=r, fill=255)
    img.paste(face, (x, y), m)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([x + 6, y + 6, x + w - 6, y + w * 0.45], radius=r - 6, outline=(255, 255, 255, 120), width=4)
    d.text((x + w / 2, y + w / 2 + 4), ch, font=font(size), fill=ink + (255,), anchor="mm")


def draw(size_px=S, maskable=False, tag=True):
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    grad = Image.new("RGBA", (S, S))
    gd = ImageDraw.Draw(grad)
    for y in range(S):
        gd.line([(0, y), (S, y)], fill=lerp((11, 31, 58), (18, 88, 120), y / S) + (255,))
    mask = Image.new("L", (S, S), 0)
    if maskable:
        ImageDraw.Draw(mask).rectangle([0, 0, S, S], fill=255)
    else:
        ImageDraw.Draw(mask).rounded_rectangle([40, 40, S - 40, S - 40], radius=220, fill=255)
    img.paste(grad, (0, 0), mask)
    gloss = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(gloss).ellipse([-200, -560, S + 200, 380], fill=(255, 255, 255, 30))
    img = Image.alpha_composite(img, Image.composite(gloss, Image.new("RGBA", (S, S)), mask))
    k = 0.8 if maskable else 1.0

    def T(v):
        return int(S / 2 + (v - S / 2) * k)
    # 蜜罐：琥珀色玻璃罐（漸層＋反光）＋深色蓋子＋流下來的蜂蜜＋罐身蜂巢六角形
    jx0, jw = T(250), int(420 * k)
    jy0, jh = T(330), int(430 * k)
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([jx0 + 16, jy0 + 34, jx0 + jw + 16, jy0 + jh + 34], radius=int(150 * k), fill=(0, 0, 0, 150))
    img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(26)))
    jar = Image.new("RGBA", (jw, jh))
    jd = ImageDraw.Draw(jar)
    for yy in range(jh):
        jd.line([(0, yy), (jw, yy)], fill=lerp((255, 200, 70), (205, 110, 15), yy / jh) + (255,))
    jm = Image.new("L", (jw, jh), 0)
    ImageDraw.Draw(jm).rounded_rectangle([0, 0, jw - 1, jh - 1], radius=int(150 * k), fill=255)
    img.paste(jar, (jx0, jy0), jm)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([jx0 + int(50 * k), jy0 + int(60 * k), jx0 + int(110 * k), jy0 + jh - int(90 * k)], radius=int(30 * k), fill=(255, 255, 255, 70))
    # 蜂巢六角形
    import math
    def hexa(cx, cy, r, fill):
        d.polygon([(cx + r * math.cos(math.radians(60 * i + 30)), cy + r * math.sin(math.radians(60 * i + 30))) for i in range(6)], fill=fill)
    hr = int(48 * k)
    for i, (dx, dy) in enumerate(((0, 0), (1, 0), (0.5, 0.87), (-0.5, 0.87), (1.5, 0.87))):
        hexa(T(470) + dx * hr * 1.8, T(520) + dy * hr * 1.8, hr * 0.82, (255, 236, 170, 200 if i else 235))
    # 瓶口與蓋子
    nx0, nw = jx0 + int(70 * k), jw - int(140 * k)
    d.rounded_rectangle([nx0, jy0 - int(40 * k), nx0 + nw, jy0 + int(30 * k)], radius=int(18 * k), fill=(236, 160, 40, 255))
    lx0, lw2 = jx0 + int(40 * k), jw - int(80 * k)
    ly0 = jy0 - int(120 * k)
    d.rounded_rectangle([lx0, ly0, lx0 + lw2, ly0 + int(95 * k)], radius=int(26 * k), fill=(92, 52, 20, 255))
    for i in range(1, 6):
        xx = lx0 + lw2 * i / 6
        d.line([(xx, ly0 + int(14 * k)), (xx, ly0 + int(80 * k))], fill=(120, 72, 32, 255), width=int(8 * k))
    # 流下來的蜂蜜
    hy = jy0 - int(30 * k)
    d.rounded_rectangle([nx0 - int(10 * k), hy, nx0 + nw + int(10 * k), hy + int(50 * k)], radius=int(25 * k), fill=(255, 186, 40, 255))
    for dx, ln in ((0.12, 120), (0.38, 70), (0.62, 150), (0.86, 90)):
        x = nx0 + nw * dx
        d.rounded_rectangle([x - int(16 * k), hy + int(20 * k), x + int(16 * k), hy + int(ln * k)], radius=int(16 * k), fill=(255, 186, 40, 255))
        d.ellipse([x - int(20 * k), hy + int((ln - 24) * k), x + int(20 * k), hy + int((ln + 14) * k)], fill=(255, 186, 40, 255))
    # 觀測雷達徽章（右下）：深藍圓＋掃描扇形＋準星＋紅色入侵者亮點
    cx, cy, r = T(760), T(700), int(150 * k)
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([cx - r + 8, cy - r + 18, cx + r + 8, cy + r + 18], fill=(0, 0, 0, 140))
    img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(16)))
    d = ImageDraw.Draw(img)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(8, 36, 66, 255), outline=(255, 255, 255, 255), width=int(14 * k))
    sweep = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(sweep).pieslice([cx - r + 16, cy - r + 16, cx + r - 16, cy + r - 16], 210, 290, fill=(61, 220, 151, 120))
    img.alpha_composite(sweep)
    d = ImageDraw.Draw(img)
    for rr in (0.62, 0.32):
        q = int(r * rr)
        d.ellipse([cx - q, cy - q, cx + q, cy + q], outline=(61, 220, 151, 255), width=int(6 * k))
    d.line([(cx - r + 24, cy), (cx + r - 24, cy)], fill=(61, 220, 151, 200), width=int(5 * k))
    d.line([(cx, cy - r + 24), (cx, cy + r - 24)], fill=(61, 220, 151, 200), width=int(5 * k))
    d.ellipse([cx - int(70 * k), cy - int(78 * k), cx - int(38 * k), cy - int(46 * k)], fill=(255, 80, 100, 255))
    if not maskable:
        d.text((S / 2, 105), "蜜罐觀測", font=font(72, "Bold"), fill=(255, 255, 255, 235), anchor="mm")
    if tag:
        d.rounded_rectangle([T(90), T(836), T(460), T(944)], radius=int(40 * k), fill=(255, 255, 255, 240))
        d.text((T(275), T(890)), "資料助秘", font=font(int(82 * k)), fill=(22, 70, 140, 255), anchor="mm")
    return img.resize((size_px, size_px), Image.LANCZOS)


def main():
    icons = os.path.join(HERE, "icons")
    os.makedirs(icons, exist_ok=True)
    os.makedirs(os.path.join(HERE, "packaging"), exist_ok=True)
    big = draw(1024)
    big.resize((512, 512), Image.LANCZOS).save(os.path.join(icons, "icon-512.png"))
    big.resize((192, 192), Image.LANCZOS).save(os.path.join(icons, "icon-192.png"))
    draw(512, maskable=True).save(os.path.join(icons, "maskable-512.png"))
    a = Image.new("RGBA", (180, 180), (22, 70, 140, 255))
    a.alpha_composite(big.resize((180, 180), Image.LANCZOS))
    a.convert("RGB").save(os.path.join(icons, "apple-touch-icon.png"))
    small = draw(1024, tag=False)                 # 小尺寸不放「資料助秘」字（太小看不清）
    small.resize((32, 32), Image.LANCZOS).save(os.path.join(icons, "favicon-32.png"))
    ico_big = [big.resize((s, s), Image.LANCZOS) for s in (256, 128, 64, 48)]
    ico_small = [small.resize((s, s), Image.LANCZOS) for s in (32, 24, 16)]
    ico_big[0].save(os.path.join(HERE, "packaging", "icon.ico"), sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (24, 24), (16, 16)],
                    append_images=ico_big[1:] + ico_small)
    small.resize((48, 48), Image.LANCZOS).save(os.path.join(HERE, "favicon.ico"), sizes=[(16, 16), (32, 32), (48, 48)])
    # 手機 App：iOS 圖示不可透明（底色填滿）、Android 各密度、iPhone 線上安裝頁
    def opaque(n):
        bg = Image.new("RGBA", (n, n), (22, 70, 140, 255))
        bg.alpha_composite(big.resize((n, n), Image.LANCZOS))
        return bg.convert("RGB")
    ios_set = os.path.join(HERE, "apps", "ios", "ZMSHoneypot", "Assets.xcassets", "AppIcon.appiconset")
    if os.path.isdir(ios_set):
        opaque(1024).save(os.path.join(ios_set, "icon-1024.png"))
    for d, n in (("mdpi", 48), ("hdpi", 72), ("xhdpi", 96), ("xxhdpi", 144), ("xxxhdpi", 192)):
        out = os.path.join(HERE, "apps", "android", "res", "mipmap-" + d)
        if os.path.isdir(out):
            big.resize((n, n), Image.LANCZOS).save(os.path.join(out, "ic_launcher.png"))
    page = os.path.join(HERE, "ios")
    os.makedirs(page, exist_ok=True)
    for n in (57, 180, 512):
        opaque(n).save(os.path.join(page, "icon-%d.png" % n))
    print("完成")


if __name__ == "__main__":
    main()
