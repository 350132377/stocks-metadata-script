import os
import re
import struct
import exiftool

folder_path = "files"
txt_file = os.path.join(folder_path, "source.txt")

STOP_WORDS = {
    'an', 'for', 'from', 'the', 'as', 'a', 'are', 'to', 'or', 
    'with', 'is', 'of', 'and', 'on', 'which', 'in', 'at'
}

def clean_keywords(raw_text):
    cleaned = re.sub(r'[,\.\-:\(\)\'"`]', ' ', raw_text)
    result = []
    seen = set()
    
    for word in cleaned.split():
        w_lower = word.lower()
        if w_lower not in STOP_WORDS and w_lower not in seen:
            seen.add(w_lower)
            result.append(w_lower)
            
    return result[:50]

def update_eps_title_safely(eps_path, title):
    with open(eps_path, "rb") as f:
        data = f.read()

    # Проверяем, есть ли у EPS бинарный заголовок с превью (магические байты C5 D0 D3 C6)
    if data.startswith(b'\xc5\xd0\xd3\xc6'):
        # Читаем смещения и длины из первых 30 байт заголовка
        magic, ps_offset, ps_length, wmf_offset, wmf_length, tiff_offset, tiff_length, checksum = struct.unpack('<IIIIIIII', data[:32])[:7] + (struct.unpack('<H', data[28:30])[0],)
        
        ps_data = data[ps_offset : ps_offset + ps_length]
        new_ps_data = re.sub(
            rb'^%%Title:.*$',
            f"%%Title: {title}".encode("utf-8"),
            ps_data,
            count=1,
            flags=re.MULTILINE
        )
        
        diff = len(new_ps_data) - len(ps_data)
        new_ps_length = ps_length + diff
        
        # Пересчитываем смещение TIFF-превью, если оно идет после PostScript
        new_tiff_offset = tiff_offset + diff if (tiff_offset > ps_offset and tiff_length > 0) else tiff_offset
        new_wmf_offset = wmf_offset + diff if (wmf_offset > ps_offset and wmf_length > 0) else wmf_offset
        
        # Собираем новый 30-байтный заголовок
        new_header = struct.pack(
            '<IIIIIIIH',
            magic, ps_offset, new_ps_length, new_wmf_offset, wmf_length, new_tiff_offset, tiff_length, 0xFFFF
        )
        
        # Склеиваем обновленный файл
        rest_data = data[ps_offset + ps_length:]
        new_data = new_header + data[30:ps_offset] + new_ps_data + rest_data
    else:
        # Если это обычный текстовый EPS без бинарного превью
        new_data = re.sub(
            rb'^%%Title:.*$',
            f"%%Title: {title}".encode("utf-8"),
            data,
            count=1,
            flags=re.MULTILINE
        )

    with open(eps_path, "wb") as f:
        f.write(new_data)

with open(txt_file, mode="r", encoding="utf-8") as f:
    text = f.read()

blocks = re.split(r'(?m)^(?=\d+\.jpe?g)', text)

with exiftool.ExifToolHelper(executable="exiftool.exe") as et:
    for block in blocks:
        block = block.strip()
        if not block:
            continue
        
        num_match = re.match(r'^(\d+)\.jpe?g', block, re.IGNORECASE)
        title_match = re.search(r'Title:\s*(.+)', block)
        kw_match = re.search(r'Keywords.*?:\s*\n+([^\n]+)', block)
        
        if not (num_match and title_match and kw_match):
            continue
            
        base_name = num_match.group(1)
        title = title_match.group(1).strip()
        keywords = clean_keywords(kw_match.group(1))
        
        pair_files = []
        for ext in [".eps", ".jpg", ".jpeg"]:
            file_path = os.path.join(folder_path, base_name + ext)
            if os.path.exists(file_path):
                pair_files.append(file_path)
                
        if not pair_files:
            print(f"Пропуск: {base_name} не найден.")
            continue
            
        tags = {
            "IPTC:ObjectName": title,
            "XMP-dc:Title": title,
            "XMP-dc:Title-x-default": title,
            "XMP-dc:Description": title,
            "XMP-dc:Description-x-default": title,
            "IPTC:Caption-Abstract": title,
            "EXIF:ImageDescription": title,
            "XMP-dc:Subject": keywords,
            "IPTC:Keywords": keywords
        }
        
        et.set_tags(
            pair_files,
            tags=tags,
            params=["-overwrite_original", "-charset", "utf8", "-m"]
        )
        
        eps_path = os.path.join(folder_path, base_name + ".eps")
        if os.path.exists(eps_path):
            update_eps_title_safely(eps_path, title)
                
        print(f"Готово: {base_name} (тегов записано: {len(keywords)})")

print("Все файлы обработаны!")
