"""The text on Reel covers (VD-002), read by a small text reader (OCR), no AI service. Run by the Python in the folder of
`scout.repos.reader`, which has rapidocr; Vidur itself never imports it:

    python cover_text.py MODELS_FOLDER picture.jpg [picture.jpg ...]      prints {"picture.jpg": ["line", ...], ...}

The browser's address bar is in the top strip of a cover (2% to 14% of its height), doubled in size: 58 of 58 covers read
right (22 Dec 2026). When that strip holds no address, the whole picture is read once.
"""
import json
import sys


def reader(models: str):
    from rapidocr import LangDet, LangRec, ModelType, OCRVersion, RapidOCR
    return RapidOCR(params={
        "Global.use_cls": False, "Global.model_root_dir": models, "Global.log_level": "error",
        "EngineConfig.onnxruntime.intra_op_num_threads": 1,
        "Det.lang_type": LangDet.EN, "Det.ocr_version": OCRVersion.PPOCRV4, "Det.model_type": ModelType.MOBILE,
        "Det.limit_type": "max", "Det.limit_side_len": 1600,
        "Rec.lang_type": LangRec.EN, "Rec.ocr_version": OCRVersion.PPOCRV5, "Rec.model_type": ModelType.MOBILE})


def main(models: str, paths: list) -> dict:
    import cv2
    read, out = reader(models), {}
    for p in paths:
        img = cv2.imread(p)
        if img is None:
            out[p] = []
            continue
        h = img.shape[0]
        strip = cv2.resize(img[int(h * 0.02):int(h * 0.14)], None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
        lines = []
        for part in (strip, img):
            r = read(part)
            lines += list(r.txts) if r is not None and r.txts else []
            seen = "".join(lines).replace(" ", "").lower()
            if any(site in seen for site in ("github.com/", "github-com.", "huggingface.co/")):
                break
        out[p] = lines
    return out


if __name__ == "__main__":
    print(json.dumps(main(sys.argv[1], sys.argv[2:]), ensure_ascii=False))
