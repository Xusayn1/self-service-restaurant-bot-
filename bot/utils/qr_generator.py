import os
import qrcode
from PIL import Image, ImageDraw, ImageFont
from pathlib import Path

# QR kodlar saqlanadigan papka ("qrcodes/")
QR_DIR = Path("qrcodes")
QR_DIR.mkdir(exist_ok=True)

def generate_table_qr_cards(bot_username: str, restaurant_name: str = "GOURMET RESTAURANT"):
    """
    25 ta stol uchun chiroyli bosma kartalar shaklidagi QR kodlarni yaratadi
    va barchasini bitta PDF faylga birlashtiradi.
    """
    images_for_pdf = []
    
    # 1. Tizimdagi standart shriftlarni yuklash (Windows, Linux, macOS uchun xavfsiz yuklash)
    def load_font(font_name, size):
        try:
            return ImageFont.truetype(font_name, size)
        except Exception:
            try:
                # Agar to'g'ridan-to'g'ri topilmasa, Windows papkasidan tekshirish
                return ImageFont.truetype(f"C:\\Windows\\Fonts\\{font_name}", size)
            except Exception:
                # Agar shrift topilmasa, standart terminal shriftiga qaytish
                return ImageFont.load_default()

    font_header = load_font("segoeuib.ttf", 36)  # Restoran nomi (Segoe UI Bold)
    font_table = load_font("segoeuib.ttf", 46)   # Stol raqami
    font_sub = load_font("segoeui.ttf", 22)      # "Skan qiling" yo'riqnomasi

    base_url = f"https://t.me/{bot_username}?start=table_"

    print(f"\n🚀 {restaurant_name} uchun 25 ta stol QR kodlari yaratilmoqda...")
    print(f"🔗 Bot havolasi: https://t.me/{bot_username}?start=table_XX\n")

    for table_num in range(1, 26):
        deep_link = f"{base_url}{table_num}"

        # 2. QR kod tasvirini yaratish
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_H,
            box_size=10,
            border=2,
        )
        qr.add_data(deep_link)
        qr.make(fit=True)
        qr_img = qr.make_image(fill_color="black", back_color="white").convert("RGB")
        # QR kod o'lchamini 400x400 pikselli qilib sozlash
        qr_img = qr_img.resize((400, 400), Image.Resampling.LANCZOS)

        # 3. 600x800 pikselli oq fonli bosma karta (kattaroq format) yaratish
        card = Image.new("RGB", (600, 800), "white")
        draw = ImageDraw.Draw(card)

        # Chiroyli ikki qavatli hoshiya (border) chizish
        draw.rectangle([(20, 20), (580, 780)], outline=(43, 43, 43), width=4)    # Tashqi qalin chiziq
        draw.rectangle([(28, 28), (572, 772)], outline=(220, 220, 220), width=1)  # Ichki ingichka chiziq

        # Matnni gorizontal markazlashtirib chizuvchi yordamchi funksiya
        def draw_centered_text(text, font, y_position, color=(43, 43, 43)):
            bbox = draw.textbbox((0, 0), text, font=font)
            text_width = bbox[2] - bbox[0]
            x_position = (600 - text_width) // 2
            draw.text((x_position, y_position), text, font=font, fill=color)

        # 4. Karta ustiga elementlarni chizish
        # A) Restoranning nomi (Yuqorida, to'q qizil premium rangda)
        draw_centered_text(restaurant_name.upper(), font_header, 65, color=(194, 24, 91))
        
        # B) QR kod tasvirini kartaning o'rtasiga joylashtirish
        card.paste(qr_img, (100, 150))
        
        # C) Stol raqami (Pastda, qora rangda)
        draw_centered_text(f"STOL - {table_num}", font_table, 585, color=(33, 33, 33))
        
        # D) "Buyurtma berish uchun skan qiling" yo'riqnomasi (Eng pastda, kulrangda)
        draw_centered_text("Buyurtma berish uchun skan qiling", font_sub, 675, color=(110, 110, 110))

        # 5. Tayyor kartani PNG shaklida saqlash
        filename = QR_DIR / f"table_{table_num}.png"
        card.save(filename)
        images_for_pdf.append(card)
        print(f"✅ O'rnatildi: {filename.name} ➡️ {deep_link}")

    # 6. Barcha 25 ta rasmni bitta PDF faylga birlashtirish
    pdf_path = QR_DIR / "all_tables_qr.pdf"
    if images_for_pdf:
        # Birinchi rasmni olib, qolganlarini keyingi sahifalar qilib qo'shamiz
        images_for_pdf[0].save(
            pdf_path,
            save_all=True,
            append_images=images_for_pdf[1:]
        )
        print(f"\n🎉 Barcha 25 ta QR kod muvaffaqiyatli '{pdf_path}' PDF fayliga birlashtirildi!")
        print("Siz uni to'g'ridan-to'g'ri chop etishga yuborishingiz mumkin.")

    return pdf_path

if __name__ == "__main__":
    print("==================================================")
    print("   🤖 RESTORAN UCHUN QR KOD GENERATOR SKRIPTI     ")
    print("==================================================")
    
    # Foydalanuvchidan ma'lumotlarni so'rash
    bot_user = input("Telegram bot username kiriting (masalan, WaitressBot): ").strip()
    if not bot_user:
        bot_user = "WaitressBot"
    # Agar username boshida @ bo'lsa olib tashlaymiz
    if bot_user.startswith("@"):
        bot_user = bot_user[1:]

    rest_name = input("Restoran nomini kiriting (masalan, Chef's Table): ").strip()
    if not rest_name:
        rest_name = "GOURMET RESTAURANT"

    # Generatorni ishga tushirish
    generate_table_qr_cards(bot_username=bot_user, restaurant_name=rest_name)