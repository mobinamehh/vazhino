# fix_words.py
# این اسکریپت همه "آ"های اول کلمات رو به "ا" تبدیل می‌کنه

input_file = "persian-words.txt"
output_file = "persian-words-fixed.txt"

with open(input_file, "r", encoding="utf-8") as f:
    lines = f.readlines()

fixed_lines = []
changed_count = 0

for line in lines:
    stripped = line.strip()
    if stripped and stripped.startswith("آ"):
        # جایگزینی آ اول با ا
        new_line = "ا" + stripped[1:] + "\n"
        fixed_lines.append(new_line)
        changed_count += 1
    else:
        fixed_lines.append(line)

with open(output_file, "w", encoding="utf-8") as f:
    f.writelines(fixed_lines)

print(f"✅ تبدیل انجام شد!")
print(f"📊 {changed_count} کلمه تغییر کرد (آ → ا)")
print(f"📄 فایل جدید: {output_file}")

# جایگزینی فایل اصلی
import os
os.replace(output_file, input_file)
print(f"✅ فایل {input_file} با نسخه اصلاح‌شده جایگزین شد.")