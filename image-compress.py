#!/usr/bin/env python3
"""
compress_image.py — Compressão de imagens com mínima perda de qualidade
Suporta: JPEG, PNG, WebP

Uso:
    python compress_image.py foto.png                        # compressão padrão
    python compress_image.py foto.png --target-kb 5900       # alvo em KB (ex: < 6 MB)
    python compress_image.py foto.png --format webp          # converte para WebP
    python compress_image.py foto.png --quality 85           # qualidade manual
    python compress_image.py pasta/ --recursive              # processa pasta inteira
"""

import argparse
import io
import sys
from pathlib import Path

try:
    from PIL import Image
except ImportError:
    print("❌ Pillow não instalado. Rode: pip install Pillow")
    sys.exit(1)


SUPPORTED_FORMATS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tiff"}


def human_size(bytes_: int) -> str:
    for unit in ["B", "KB", "MB", "GB"]:
        if bytes_ < 1024:
            return f"{bytes_:.1f} {unit}"
        bytes_ /= 1024
    return f"{bytes_:.1f} TB"


def strip_exif(img: Image.Image) -> Image.Image:
    data = list(img.getdata())
    clean = Image.new(img.mode, img.size)
    clean.putdata(data)
    return clean


def compress_to_target(img: Image.Image, fmt: str, target_bytes: int, initial_quality: int = 90):
    """Busca binária para achar a qualidade que fica abaixo de target_bytes."""
    lo, hi = 10, initial_quality
    best_buf = None
    best_q = lo

    while lo <= hi:
        mid = (lo + hi) // 2
        buf = io.BytesIO()
        kwargs = {"quality": mid, "optimize": True}
        if fmt == "JPEG":
            kwargs["progressive"] = True
        elif fmt == "WEBP":
            kwargs["method"] = 6
        img.save(buf, format=fmt, **kwargs)
        size = buf.tell()

        if size <= target_bytes:
            best_buf = buf.getvalue()
            best_q = mid
            lo = mid + 1
        else:
            hi = mid - 1

    return best_buf, best_q


def compress_image(
    input_path,
    output_path=None,
    quality: int = 85,
    output_format=None,
    strip_metadata: bool = True,
    target_kb=None,
) -> dict:
    input_path = Path(input_path)

    if not input_path.exists():
        raise FileNotFoundError(f"Arquivo não encontrado: {input_path}")
    if input_path.suffix.lower() not in SUPPORTED_FORMATS:
        raise ValueError(f"Formato não suportado: {input_path.suffix}")

    out_ext = output_format or input_path.suffix.lstrip(".")
    out_ext = out_ext.lower()
    pil_fmt = "JPEG" if out_ext in ("jpg", "jpeg") else out_ext.upper()

    if output_path is None:
        suffix = f".{out_ext}"
        output_path = input_path.with_stem(input_path.stem + "_compressed").with_suffix(suffix)
    else:
        output_path = Path(output_path)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    original_size = input_path.stat().st_size

    with Image.open(input_path) as img:
        img.load()

        if pil_fmt == "JPEG" and img.mode in ("RGBA", "P", "LA"):
            bg = Image.new("RGB", img.size, (255, 255, 255))
            src = img.convert("RGBA") if img.mode == "P" else img
            bg.paste(src, mask=src.split()[-1])
            img = bg
        elif pil_fmt == "WEBP" and img.mode == "P":
            img = img.convert("RGBA")
        elif img.mode == "P":
            img = img.convert("RGBA")

        if strip_metadata and pil_fmt in ("JPEG", "WEBP"):
            img = strip_exif(img)

        target_bytes = target_kb * 1024 if target_kb else None

        # ── PNG: lossless, usa quantização + resize progressivo ───────────────
        if pil_fmt == "PNG":
            w, h = img.size
            strategies = []

            for scale, label in [(1.0, "100%"), (0.9, "90%"), (0.75, "75%"), (0.6, "60%")]:
                resized = img.resize((int(w * scale), int(h * scale)), Image.LANCZOS) if scale < 1.0 else img
                mode = resized.mode
                if mode == "RGB":
                    quantized = resized.convert("P", palette=Image.ADAPTIVE, colors=256)
                elif mode == "RGBA":
                    quantized = resized  # RGBA quantization is lossy in different ways
                else:
                    quantized = resized
                buf = io.BytesIO()
                quantized.save(buf, format="PNG", optimize=True, compress_level=9)
                strategies.append((f"PNG-8 resize {label}", buf.getvalue()))

            chosen_label, chosen_bytes = strategies[0]
            if target_bytes:
                for label, data in strategies:
                    if len(data) <= target_bytes:
                        chosen_label, chosen_bytes = label, data
                        break

            output_path.write_bytes(chosen_bytes)
            compressed_size = len(chosen_bytes)
            used_quality = f"lossless ({chosen_label})"

        # ── JPEG / WebP ────────────────────────────────────────────────────────
        else:
            if target_bytes:
                data, q = compress_to_target(img, pil_fmt, target_bytes, initial_quality=quality)
                if data is None:
                    raise ValueError(
                        f"Não foi possível atingir {human_size(target_bytes)} mesmo na qualidade mínima. "
                        f"Considere reduzir a resolução com --resize ou mudar para --format webp."
                    )
                output_path.write_bytes(data)
                used_quality = f"{q}%"
            else:
                kwargs = {"quality": quality, "optimize": True}
                if pil_fmt == "JPEG":
                    kwargs["progressive"] = True
                elif pil_fmt == "WEBP":
                    kwargs["method"] = 6
                img.save(output_path, format=pil_fmt, **kwargs)
                used_quality = f"{quality}%"

            compressed_size = output_path.stat().st_size

    savings = original_size - compressed_size
    savings_pct = (savings / original_size * 100) if original_size > 0 else 0

    return {
        "input_path": input_path,
        "output_path": output_path,
        "original_size": original_size,
        "compressed_size": compressed_size,
        "savings": savings,
        "savings_pct": savings_pct,
        "quality_used": used_quality,
    }


def process_directory(directory, recursive, quality, output_format, strip_metadata, target_kb):
    pattern = "**/*" if recursive else "*"
    files = [f for f in Path(directory).glob(pattern) if f.suffix.lower() in SUPPORTED_FORMATS]
    results = []
    for file in files:
        try:
            r = compress_image(file, quality=quality, output_format=output_format,
                               strip_metadata=strip_metadata, target_kb=target_kb)
            results.append(r)
            print(f"  ✅ {file.name} — {human_size(r['original_size'])} → "
                  f"{human_size(r['compressed_size'])} ({r['savings_pct']:.1f}%) [q={r['quality_used']}]")
        except Exception as e:
            print(f"  ⚠️  {file.name} — Erro: {e}")
            results.append({"input_path": file, "error": str(e)})
    return results


def print_summary(results):
    success = [r for r in results if "error" not in r]
    errors = [r for r in results if "error" in r]
    total_orig = sum(r["original_size"] for r in success)
    total_comp = sum(r["compressed_size"] for r in success)
    pct = ((total_orig - total_comp) / total_orig * 100) if total_orig else 0
    print("\n" + "─" * 52)
    print(f"📊 Resumo: {len(success)} ok, {len(errors)} erro(s)")
    if success:
        print(f"   Original:  {human_size(total_orig)}")
        print(f"   Final:     {human_size(total_comp)}")
        print(f"   Economia:  {human_size(total_orig - total_comp)} ({pct:.1f}%)")
    print("─" * 52)


def main():
    parser = argparse.ArgumentParser(description="Comprime imagens com mínima perda de qualidade.")
    parser.add_argument("input", help="Arquivo ou diretório")
    parser.add_argument("-o", "--output", help="Arquivo de saída")
    parser.add_argument("-q", "--quality", type=int, default=85, help="Qualidade JPEG/WebP (default 85)")
    parser.add_argument("-f", "--format", choices=["jpeg", "jpg", "png", "webp"], help="Formato de saída")
    parser.add_argument("-r", "--recursive", action="store_true")
    parser.add_argument("--keep-metadata", action="store_true")
    parser.add_argument("--target-kb", type=int,
                        help="Tamanho máximo desejado em KB (ex: 5900 para ficar abaixo de 6 MB)")

    args = parser.parse_args()
    input_path = Path(args.input)
    strip_metadata = not args.keep_metadata

    hint = f"  |  Alvo: < {human_size(args.target_kb * 1024)}" if args.target_kb else ""
    print(f"\n🗜️  Image Compressor")
    print(f"   Qualidade: {args.quality}%  |  Strip EXIF: {strip_metadata}{hint}\n")

    if input_path.is_dir():
        results = process_directory(input_path, args.recursive, args.quality,
                                    args.format, strip_metadata, args.target_kb)
        print_summary(results)
    elif input_path.is_file():
        try:
            r = compress_image(input_path, output_path=args.output, quality=args.quality,
                               output_format=args.format, strip_metadata=strip_metadata,
                               target_kb=args.target_kb)
            print(f"✅ Concluído!")
            print(f"   Entrada:   {r['input_path']} ({human_size(r['original_size'])})")
            print(f"   Saída:     {r['output_path']} ({human_size(r['compressed_size'])})")
            print(f"   Economia:  {human_size(r['savings'])} ({r['savings_pct']:.1f}%)")
            print(f"   Qualidade: {r['quality_used']}\n")
            if args.target_kb and r["compressed_size"] > args.target_kb * 1024:
                print(f"⚠️  Não atingiu o alvo em PNG lossless.")
                print(f"   💡 Tente: python compress_image.py image.png --format webp --target-kb {args.target_kb}\n")
        except Exception as e:
            print(f"❌ Erro: {e}")
            sys.exit(1)
    else:
        print(f"❌ Caminho inválido: {input_path}")
        sys.exit(1)


if __name__ == "__main__":
    main()